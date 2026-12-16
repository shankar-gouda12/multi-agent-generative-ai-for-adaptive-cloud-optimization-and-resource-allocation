from datetime import datetime, timezone
import re
import socket
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agents.energy_metrics import estimate_power_profile
from app.db.session import get_db
from app.models.entities import AWSConfig, CloudNode, TelemetryMetric
from app.services.alert_mailer import notify_if_telemetry_anomalous
from app.services.auto_monitor import get_or_create_monitor_config, run_monitor_cycle
from app.schemas.domain import (
    AWSConfigUpdate,
    AWSEC2CommandRequest,
    AWSIAMProvisionRequest,
    AWSTrafficRequest,
    MonitorConfigUpdate,
)
from app.services.aws_automation import (
    LEAST_PRIVILEGE_AUTOMATION_POLICY,
    ec2_lifecycle_action,
    fetch_cloudwatch_ec2_metrics,
    list_ec2_instances,
    provision_iam_automation_user,
    replace_url_host,
    resize_ec2_instance,
    resolve_ec2_cloud_node,
    send_traffic_to_endpoint,
    ssh_collect_ec2_telemetry,
    ssh_execute_command,
    sync_ec2_public_ip,
    verify_iam_identity,
)

router = APIRouter(prefix="/aws", tags=["AWS IAM, SSH & EC2 Automation"])


def _aws_cfg_dict(cfg: AWSConfig | None) -> dict:
    if not cfg:
        return {}
    return {
        "aws_region": cfg.aws_region,
        "aws_access_key_id": cfg.aws_access_key_id,
        "aws_secret_access_key": cfg.aws_secret_access_key,
        "aws_session_token": cfg.aws_session_token,
        "use_default_profile": cfg.use_default_profile,
        "iam_role_arn": cfg.iam_role_arn,
        "ec2_instance_id": cfg.ec2_instance_id,
        "ec2_ip_address": cfg.ec2_ip_address,
        "endpoint_url": cfg.endpoint_url,
        "ssh_username": cfg.ssh_username,
        "ssh_port": cfg.ssh_port,
        "ssh_private_key_pem": cfg.ssh_private_key_pem,
        "use_sudo_admin": cfg.use_sudo_admin,
        "automation_enabled": cfg.automation_enabled,
    }


def _mask_secret(val: str) -> str:
    raw = (val or "").strip()
    if not raw:
        return ""
    if len(raw) >= 10:
        return f"{raw[:4]}...{raw[-4:]}"
    return "Configured"


@router.get("/config")
def get_aws_config(db: Session = Depends(get_db)):
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    if not cfg:
        return {
            "aws_region": "us-east-1",
            "has_aws_credentials": False,
            "aws_access_key_masked": "",
            "use_default_profile": False,
            "iam_role_arn": "",
            "ec2_instance_id": "",
            "ec2_ip_address": "",
            "endpoint_url": "",
            "ssh_username": "ubuntu",
            "ssh_port": 22,
            "has_ssh_key": False,
            "use_sudo_admin": True,
            "automation_enabled": False,
            "recommended_iam_policy": LEAST_PRIVILEGE_AUTOMATION_POLICY,
        }

    return {
        "aws_region": cfg.aws_region,
        "has_aws_credentials": bool((cfg.aws_access_key_id and cfg.aws_secret_access_key) or cfg.use_default_profile),
        "aws_access_key_masked": _mask_secret(cfg.aws_access_key_id),
        "use_default_profile": cfg.use_default_profile,
        "iam_role_arn": cfg.iam_role_arn,
        "ec2_instance_id": cfg.ec2_instance_id,
        "ec2_ip_address": cfg.ec2_ip_address,
        "endpoint_url": cfg.endpoint_url,
        "ssh_username": cfg.ssh_username,
        "ssh_port": cfg.ssh_port,
        "has_ssh_key": bool((cfg.ssh_private_key_pem or "").strip()),
        "use_sudo_admin": cfg.use_sudo_admin,
        "automation_enabled": cfg.automation_enabled,
        "recommended_iam_policy": LEAST_PRIVILEGE_AUTOMATION_POLICY,
    }


@router.put("/config")
def update_aws_config(payload: AWSConfigUpdate, db: Session = Depends(get_db)):
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    if not cfg:
        cfg = AWSConfig(id="default")
        db.add(cfg)

    cfg.aws_region = (payload.aws_region or "us-east-1").strip()
    if payload.aws_access_key_id.strip():
        cfg.aws_access_key_id = payload.aws_access_key_id.strip()
    if payload.aws_secret_access_key.strip():
        cfg.aws_secret_access_key = payload.aws_secret_access_key.strip()
    if payload.aws_session_token.strip():
        cfg.aws_session_token = payload.aws_session_token.strip()
    cfg.use_default_profile = payload.use_default_profile
    cfg.iam_role_arn = payload.iam_role_arn.strip()
    cfg.ec2_instance_id = payload.ec2_instance_id.strip()
    cfg.ec2_ip_address = payload.ec2_ip_address.strip()
    cfg.endpoint_url = payload.endpoint_url.strip()
    cfg.ssh_username = (payload.ssh_username or "ubuntu").strip()
    cfg.ssh_port = int(payload.ssh_port or 22)
    if payload.ssh_private_key_pem.strip():
        cfg.ssh_private_key_pem = payload.ssh_private_key_pem.strip()
    cfg.use_sudo_admin = payload.use_sudo_admin
    cfg.automation_enabled = payload.automation_enabled
    cfg.updated_at = datetime.now(timezone.utc)

    db.commit()
    return {
        "status": "SAVED",
        "aws_region": cfg.aws_region,
        "ec2_instance_id": cfg.ec2_instance_id,
        "ec2_ip_address": cfg.ec2_ip_address,
        "has_ssh_key": bool((cfg.ssh_private_key_pem or "").strip()),
    }


@router.post("/iam/test")
def test_aws_iam_connection(db: Session = Depends(get_db)):
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    if not cfg:
        raise HTTPException(status_code=400, detail="Save AWS configuration first.")
    res = verify_iam_identity(_aws_cfg_dict(cfg))
    if not res.get("connected"):
        raise HTTPException(status_code=400, detail=res.get("error", "IAM verification failed"))
    return res


@router.post("/iam/provision")
def provision_iam_user(payload: AWSIAMProvisionRequest, db: Session = Depends(get_db)):
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    if not cfg:
        raise HTTPException(status_code=400, detail="Save AWS IAM admin credentials first.")
    try:
        res = provision_iam_automation_user(
            _aws_cfg_dict(cfg),
            iam_user_name=payload.iam_user_name.strip(),
            policy_name=payload.policy_name.strip(),
            create_access_key=payload.create_access_key,
        )
        return res
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/ec2/instances")
def get_aws_ec2_instances(db: Session = Depends(get_db)):
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    if not cfg:
        raise HTTPException(status_code=400, detail="Save AWS configuration first.")
    try:
        cfg_dict = _aws_cfg_dict(cfg)
        instances = list_ec2_instances(cfg_dict)
        if cfg.ec2_instance_id:
            matched = next((i for i in instances if i.get("instance_id") == cfg.ec2_instance_id), None)
            if matched:
                sync_ec2_public_ip(cfg, cfg_dict, db=db, ec2_info=matched)
        return {"instances": instances}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/ec2/collect")
def collect_ec2_live_telemetry(db: Session = Depends(get_db)):
    """
    Pull live EC2 telemetry into CloudNode + TelemetryMetric using SSH (with optional sudo)
    and/or AWS EC2 DescribeInstances + CloudWatch metrics.
    """
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    if not cfg:
        raise HTTPException(status_code=400, detail="Save AWS configuration first.")

    cfg_dict = _aws_cfg_dict(cfg)
    ec2_info = None
    cw_info = None
    ssh_info = None
    errors = []

    if cfg.ec2_instance_id and ((cfg.aws_access_key_id and cfg.aws_secret_access_key) or cfg.use_default_profile):
        try:
            found = list_ec2_instances(cfg_dict, instance_id_filter=cfg.ec2_instance_id)
            if found:
                ec2_info = found[0]
            ec2_info, _, _ = sync_ec2_public_ip(cfg, cfg_dict, db=db, ec2_info=ec2_info)
            cw_info = fetch_cloudwatch_ec2_metrics(cfg_dict, cfg.ec2_instance_id)
        except Exception as exc:
            errors.append(f"AWS API: {exc}")

    if cfg_dict.get("ec2_ip_address") and (cfg.ssh_private_key_pem or "").strip():
        if ec2_info and ec2_info.get("state") and ec2_info.get("state") != "running":
            errors.append(f"SSH skipped: EC2 instance {cfg.ec2_instance_id} is '{ec2_info.get('state')}'.")
        else:
            try:
                ssh_info = ssh_collect_ec2_telemetry(cfg_dict)
            except Exception as exc:
                errors.append(f"SSH: {exc}")

    if not ec2_info and not ssh_info:
        msg = " | ".join(errors) if errors else "Configure EC2 Instance ID + IAM keys or EC2 IP + SSH private key first."
        raise HTTPException(status_code=400, detail=msg)

    node_name = (
        (ec2_info.get("name") if ec2_info else None)
        or (cfg.ec2_instance_id or f"ec2-{cfg.ec2_ip_address}")
    )
    instance_type = ec2_info.get("instance_type", "ec2-ssh") if ec2_info else "ec2-ssh"
    vcpus = int((ssh_info or {}).get("vcpus") or (ec2_info or {}).get("vcpus") or 2)
    ram_gb = float((ssh_info or {}).get("ram_total_gb") or (ec2_info or {}).get("ram_gb") or 2.0)
    hourly_cost = float((ec2_info or {}).get("hourly_cost_usd") or 0.0416)
    instance_id = cfg.ec2_instance_id or (ec2_info or {}).get("instance_id")

    cpu_pct = float(
        ssh_info["cpu_percent"]
        if ssh_info is not None
        else ((cw_info or {}).get("cpu_percent") or 0.0)
    )
    ram_pct = float(ssh_info["ram_percent"] if ssh_info is not None else 0.0)
    net_mbps = float((ssh_info or {}).get("network_mbps") or (cw_info or {}).get("network_mbps") or 0.0)
    exec_ms = float((ssh_info or {}).get("execution_time_ms") or 20.0)

    node = resolve_ec2_cloud_node(
        db=db,
        node_cls=CloudNode,
        node_name=node_name,
        region=cfg.aws_region,
        instance_id=instance_id,
        instance_type=instance_type,
        vcpus=vcpus,
        ram_gb=ram_gb,
        hourly_cost=hourly_cost,
        sla_target_ms=250.0,
        preserve_scaled=not bool(cfg.automation_enabled),
    )

    watts = estimate_power_profile(vcpus, cpu_pct)["estimated_watts"]
    m = TelemetryMetric(
        node_id=node.id,
        workload_level="AWS_EC2_LIVE",
        cpu_percent=round(cpu_pct, 2),
        ram_percent=round(ram_pct, 2),
        network_mbps=round(net_mbps, 3),
        execution_time_ms=round(exec_ms, 2),
        energy_watts=watts,
        estimated_hourly_cost_usd=node.hourly_cost_usd,
        sla_violated=exec_ms > node.sla_target_ms,
    )
    db.add(m)
    db.commit()

    return {
        "status": "COLLECTED",
        "node_id": node.id,
        "node_name": node.name,
        "instance_id": instance_id,
        "instance_type": instance_type,
        "cpu_percent": m.cpu_percent,
        "ram_percent": m.ram_percent,
        "network_mbps": m.network_mbps,
        "execution_time_ms": m.execution_time_ms,
        "ssh_collected": ssh_info is not None,
        "cloudwatch_collected": cw_info is not None,
        "warnings": errors,
    }


@router.post("/ec2/action")
def run_aws_ec2_action(payload: AWSEC2CommandRequest, db: Session = Depends(get_db)):
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    if not cfg:
        raise HTTPException(status_code=400, detail="Save AWS configuration first.")

    cfg_dict = _aws_cfg_dict(cfg)
    act = payload.action.upper().strip()
    try:
        if act == "SSH_EXEC":
            if not payload.ssh_command:
                raise HTTPException(status_code=400, detail="ssh_command is required for SSH_EXEC")
            return ssh_execute_command(cfg_dict, payload.ssh_command)
        if not cfg.ec2_instance_id:
            raise HTTPException(status_code=400, detail="EC2 Instance ID is required.")
        if act == "RESIZE":
            if not cfg.automation_enabled:
                raise HTTPException(status_code=400, detail="Enable Automated EC2 Scaling in AWS Configuration first.")
            if not payload.target_instance_type:
                raise HTTPException(status_code=400, detail="target_instance_type is required for RESIZE")
            return resize_ec2_instance(cfg_dict, cfg.ec2_instance_id, payload.target_instance_type)
        return ec2_lifecycle_action(cfg_dict, cfg.ec2_instance_id, act)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/traffic/send")
def send_ec2_endpoint_traffic(payload: AWSTrafficRequest, db: Session = Depends(get_db)):
    """
    Send concurrent live HTTP traffic to the configured EC2 IP / endpoint URL and store
    measured latency & throughput directly in DB telemetry.
    """
    cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    target = (payload.target_url or (cfg.endpoint_url if cfg else "") or (cfg.ec2_ip_address if cfg else "")).strip()
    if not target:
        raise HTTPException(status_code=400, detail="Enter an EC2 IP Address or Endpoint URL first.")

    cfg_dict = _aws_cfg_dict(cfg) if cfg else {}
    ec2_info = None
    if cfg and cfg.ec2_instance_id:
        ec2_info, target, _ = sync_ec2_public_ip(cfg, cfg_dict, db=db, target_url=target)
        if ec2_info and ec2_info.get("state") and ec2_info.get("state") != "running":
            raise HTTPException(
                status_code=400,
                detail=f"EC2 instance {cfg.ec2_instance_id} is currently '{ec2_info.get('state')}'. Click 'Start EC2' first, then wait ~30s for it to boot.",
            )

    # Fast pre-flight: if browser state still sent a stale IPv4 after EC2 Stop/Start,
    # swap to the instance's live Public IP immediately when the stale IP is unreachable.
    if ec2_info and ec2_info.get("public_ip"):
        live_ip = str(ec2_info["public_ip"]).strip()
        parsed_req = urlparse(target if "://" in target else f"http://{target}")
        req_host = (parsed_req.hostname or "").strip()
        req_port = parsed_req.port or (443 if parsed_req.scheme == "https" else 80)
        if (
            req_host
            and req_host != live_ip
            and req_host not in ("127.0.0.1", "localhost", "0.0.0.0")
            and re.match(r"^\d+\.\d+\.\d+\.\d+$", req_host)
        ):
            try:
                with socket.create_connection((req_host, req_port), timeout=1.5):
                    pass
            except OSError:
                target = replace_url_host(target, live_ip)

    try:
        report = send_traffic_to_endpoint(
            target_url=target,
            requests_count=payload.requests_count,
            concurrency=payload.concurrency,
            method=payload.method,
            ssh_cfg=cfg_dict if cfg else None,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if report["status_counts"].get("error", 0) >= report["requests_sent"]:
        raise HTTPException(
            status_code=502,
            detail=(
                f"0/{report['requests_sent']} requests reached {report['target_url']} "
                f"({report.get('sample_error') or 'Connection failed'}). Check port (e.g. :8000/heavy) and Security Group."
            ),
        )

    node_name = (
        (ec2_info.get("name") if ec2_info else None)
        or (cfg.ec2_instance_id if cfg and cfg.ec2_instance_id else None)
        or f"ec2-{target.replace('http://', '').replace('https://', '').split('/')[0]}"
    )
    ec2_meta = ec2_info
    if not ec2_meta and cfg and cfg.ec2_instance_id and ((cfg.aws_access_key_id and cfg.aws_secret_access_key) or cfg.use_default_profile):
        try:
            found = list_ec2_instances(_aws_cfg_dict(cfg), instance_id_filter=cfg.ec2_instance_id)
            if found:
                ec2_meta = found[0]
        except Exception:
            ec2_meta = None
    node = resolve_ec2_cloud_node(
        db=db,
        node_cls=CloudNode,
        node_name=node_name,
        region=cfg.aws_region if cfg else "us-east-1",
        instance_id=cfg.ec2_instance_id if cfg else None,
        instance_type=ec2_meta["instance_type"] if ec2_meta else "t3.micro",
        vcpus=ec2_meta["vcpus"] if ec2_meta else 2,
        ram_gb=ec2_meta["ram_gb"] if ec2_meta else 1.0,
        hourly_cost=ec2_meta["hourly_cost_usd"] if ec2_meta else 0.0104,
        sla_target_ms=payload.sla_target_ms,
        preserve_scaled=not bool(cfg.automation_enabled if cfg else False),
    )
    if payload.sla_target_ms:
        node.sla_target_ms = float(payload.sla_target_ms)

    prev_m = (
        db.query(TelemetryMetric)
        .filter(TelemetryMetric.node_id == node.id)
        .order_by(TelemetryMetric.recorded_at.desc())
        .first()
    )
    cpu_pct = (
        float(report["ssh_cpu_percent"])
        if report.get("ssh_cpu_percent") is not None
        else (prev_m.cpu_percent if prev_m else 0.0)
    )
    ram_pct = (
        float(report["ssh_ram_percent"])
        if report.get("ssh_ram_percent") is not None
        else (prev_m.ram_percent if prev_m else 0.0)
    )
    net_mbps = max(float(report["throughput_mbps"]), float(report.get("ssh_net_mbps") or 0.0))

    node_id = node.id
    node_name_val = node.name
    sla_target = node.sla_target_ms
    m = TelemetryMetric(
        node_id=node_id,
        workload_level="EC2_TRAFFIC_LOAD",
        cpu_percent=round(cpu_pct, 2),
        ram_percent=round(ram_pct, 2),
        network_mbps=round(net_mbps, 4),
        execution_time_ms=report["p95_latency_ms"] or report["avg_latency_ms"],
        energy_watts=estimate_power_profile(node.allocated_vcpus, cpu_pct)["estimated_watts"],
        estimated_hourly_cost_usd=node.hourly_cost_usd,
        sla_violated=(report["avg_latency_ms"] > sla_target) or (report["status_counts"].get("5xx", 0) > 0),
    )
    db.add(m)
    db.commit()

    return {
        "status": "TRAFFIC_SENT",
        "node_id": node_id,
        "node_name": node_name_val,
        **report,
    }


@router.get("/monitor/status")
def get_auto_monitor_status(db: Session = Depends(get_db)):
    mon = get_or_create_monitor_config(db)
    return {
        "enabled": mon.enabled,
        "interval_seconds": mon.interval_seconds,
        "auto_run_agents": mon.auto_run_agents,
        "cooldown_seconds": mon.cooldown_seconds,
        "total_cycles": mon.total_cycles,
        "last_run_at": mon.last_run_at,
        "last_status": mon.last_status,
    }


@router.put("/monitor/config")
def update_auto_monitor_config(payload: MonitorConfigUpdate, db: Session = Depends(get_db)):
    mon = get_or_create_monitor_config(db)
    mon.enabled = payload.enabled
    mon.interval_seconds = int(payload.interval_seconds)
    mon.auto_run_agents = payload.auto_run_agents
    mon.cooldown_seconds = int(payload.cooldown_seconds)
    mon.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "status": "SAVED",
        "enabled": mon.enabled,
        "interval_seconds": mon.interval_seconds,
        "auto_run_agents": mon.auto_run_agents,
    }


@router.post("/monitor/run-now")
def trigger_monitor_cycle_now(db: Session = Depends(get_db)):
    return run_monitor_cycle(db)
