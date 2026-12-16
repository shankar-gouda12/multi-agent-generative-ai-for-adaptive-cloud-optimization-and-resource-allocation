from datetime import datetime, timezone
import json
import shutil
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from agents.energy_metrics import estimate_power_profile
from agents.pricing_catalog import find_catalog_entry
from app.db.session import get_db
from app.models.entities import CloudNode, MultiCloudConfig, TelemetryMetric
from app.services.alert_mailer import notify_if_telemetry_anomalous
from app.schemas.domain import AWSEC2CommandRequest, AWSTrafficRequest, MultiCloudConfigUpdate
from app.services.aws_automation import (
    send_traffic_to_endpoint,
    ssh_collect_ec2_telemetry,
    ssh_execute_command,
)

router = APIRouter(prefix="/providers", tags=["Multi-Cloud GCP & Azure Configuration"])

PROVIDER_DEFAULTS = {
    "GCP": {
        "region_or_zone": "us-central1-a",
        "instance_type": "e2-micro",
        "ssh_username": "ubuntu",
        "recommended_roles": [
            "roles/compute.instanceAdmin.v1",
            "roles/monitoring.viewer",
            "roles/iam.serviceAccountUser",
        ],
    },
    "AZURE": {
        "region_or_zone": "eastus",
        "instance_type": "Standard_B1s",
        "ssh_username": "azureuser",
        "recommended_roles": [
            "Virtual Machine Contributor",
            "Monitoring Reader",
        ],
    },
}


def _normalize_provider(provider: str) -> str:
    p = (provider or "").strip().upper()
    if p not in ("GCP", "AZURE"):
        raise HTTPException(status_code=400, detail="Provider must be 'gcp' or 'azure'")
    return p


def _mask_secret(val: str) -> str:
    raw = (val or "").strip()
    if not raw:
        return ""
    if len(raw) >= 12:
        return f"{raw[:4]}...{raw[-4:]}"
    return "Configured"


@router.get("/{provider}/config")
def get_multicloud_config(provider: str, db: Session = Depends(get_db)):
    p = _normalize_provider(provider)
    defaults = PROVIDER_DEFAULTS[p]
    cfg = db.query(MultiCloudConfig).filter(MultiCloudConfig.provider == p).first()
    if not cfg:
        return {
            "provider": p,
            "region_or_zone": defaults["region_or_zone"],
            "account_scope_id": "",
            "resource_group": "",
            "instance_name": "",
            "instance_type": defaults["instance_type"],
            "ip_address": "",
            "endpoint_url": "",
            "tenant_id": "",
            "client_id": "",
            "has_credentials": False,
            "credentials_masked": "",
            "ssh_username": defaults["ssh_username"],
            "ssh_port": 22,
            "has_ssh_key": False,
            "use_sudo_admin": True,
            "automation_enabled": False,
            "recommended_roles": defaults["recommended_roles"],
        }

    has_creds = (
        bool((cfg.secret_credentials or "").strip())
        if p == "GCP"
        else bool((cfg.tenant_id and cfg.client_id and cfg.secret_credentials))
    )
    return {
        "provider": p,
        "region_or_zone": cfg.region_or_zone or defaults["region_or_zone"],
        "account_scope_id": cfg.account_scope_id,
        "resource_group": cfg.resource_group,
        "instance_name": cfg.instance_name,
        "instance_type": cfg.instance_type or defaults["instance_type"],
        "ip_address": cfg.ip_address,
        "endpoint_url": cfg.endpoint_url,
        "tenant_id": cfg.tenant_id,
        "client_id": cfg.client_id,
        "has_credentials": has_creds,
        "credentials_masked": _mask_secret(cfg.secret_credentials),
        "ssh_username": cfg.ssh_username or defaults["ssh_username"],
        "ssh_port": cfg.ssh_port,
        "has_ssh_key": bool((cfg.ssh_private_key_pem or "").strip()),
        "use_sudo_admin": cfg.use_sudo_admin,
        "automation_enabled": cfg.automation_enabled,
        "recommended_roles": defaults["recommended_roles"],
    }


@router.put("/{provider}/config")
def update_multicloud_config(provider: str, payload: MultiCloudConfigUpdate, db: Session = Depends(get_db)):
    p = _normalize_provider(provider)
    defaults = PROVIDER_DEFAULTS[p]
    cfg = db.query(MultiCloudConfig).filter(MultiCloudConfig.provider == p).first()
    if not cfg:
        cfg = MultiCloudConfig(provider=p)
        db.add(cfg)

    cfg.region_or_zone = (payload.region_or_zone or defaults["region_or_zone"]).strip()
    cfg.account_scope_id = payload.account_scope_id.strip()
    cfg.resource_group = payload.resource_group.strip()
    cfg.instance_name = payload.instance_name.strip()
    cfg.instance_type = (payload.instance_type or defaults["instance_type"]).strip()
    cfg.ip_address = payload.ip_address.strip()
    cfg.endpoint_url = payload.endpoint_url.strip()
    cfg.tenant_id = payload.tenant_id.strip()
    cfg.client_id = payload.client_id.strip()
    if payload.secret_credentials.strip():
        cfg.secret_credentials = payload.secret_credentials.strip()
    cfg.ssh_username = (payload.ssh_username or defaults["ssh_username"]).strip()
    cfg.ssh_port = int(payload.ssh_port or 22)
    if payload.ssh_private_key_pem.strip():
        cfg.ssh_private_key_pem = payload.ssh_private_key_pem.strip()
    cfg.use_sudo_admin = payload.use_sudo_admin
    cfg.automation_enabled = payload.automation_enabled
    cfg.updated_at = datetime.now(timezone.utc)

    db.commit()
    return {
        "status": "SAVED",
        "provider": p,
        "account_scope_id": cfg.account_scope_id,
        "ip_address": cfg.ip_address,
        "has_ssh_key": bool((cfg.ssh_private_key_pem or "").strip()),
    }


@router.post("/{provider}/test")
def validate_multicloud_setup(provider: str, db: Session = Depends(get_db)):
    p = _normalize_provider(provider)
    cfg = db.query(MultiCloudConfig).filter(MultiCloudConfig.provider == p).first()
    if not cfg:
        raise HTTPException(status_code=400, detail=f"Save {p} configuration first.")

    if p == "GCP":
        cli_available = shutil.which("gcloud") is not None
        sa_email = None
        if (cfg.secret_credentials or "").strip():
            try:
                sa = json.loads(cfg.secret_credentials)
                sa_email = sa.get("client_email")
                if not sa_email or "private_key" not in sa:
                    raise ValueError("Missing client_email or private_key in Service Account JSON.")
            except Exception as exc:
                raise HTTPException(status_code=400, detail=f"Invalid GCP Service Account JSON: {exc}")

        return {
            "provider": "GCP",
            "validated": True,
            "project_id": cfg.account_scope_id,
            "zone": cfg.region_or_zone,
            "service_account_email": sa_email,
            "gcloud_cli_installed": cli_available,
            "ssh_ready": bool(cfg.ip_address and (cfg.ssh_private_key_pem or "").strip()),
            "message": (
                f"GCP setup validated ({sa_email or 'JSON pending'}, project={cfg.account_scope_id or 'unset'}). "
                "Ready for live SSH telemetry and endpoint traffic testing once VM IP/billing are active."
            ),
        }

    # AZURE
    cli_available = shutil.which("az") is not None
    sp_complete = bool(cfg.tenant_id and cfg.client_id and (cfg.secret_credentials or "").strip() and cfg.account_scope_id)
    return {
        "provider": "AZURE",
        "validated": True,
        "subscription_id": cfg.account_scope_id,
        "resource_group": cfg.resource_group,
        "service_principal_configured": sp_complete,
        "az_cli_installed": cli_available,
        "ssh_ready": bool(cfg.ip_address and (cfg.ssh_private_key_pem or "").strip()),
        "message": (
            f"Azure setup validated (subscription={cfg.account_scope_id or 'unset'}, "
            f"SP={'configured' if sp_complete else 'pending'}). "
            "Ready for live SSH telemetry and endpoint traffic testing once VM IP/subscription are active."
        ),
    }


@router.post("/{provider}/collect")
def collect_multicloud_vm_ssh(provider: str, db: Session = Depends(get_db)):
    p = _normalize_provider(provider)
    cfg = db.query(MultiCloudConfig).filter(MultiCloudConfig.provider == p).first()
    if not cfg or not cfg.ip_address or not (cfg.ssh_private_key_pem or "").strip():
        raise HTTPException(
            status_code=400,
            detail=f"Configure {p} VM Public IP Address and SSH Private Key (.pem) first.",
        )

    try:
        ssh_info = ssh_collect_ec2_telemetry(
            {
                "ec2_ip_address": cfg.ip_address,
                "ssh_username": cfg.ssh_username,
                "ssh_port": cfg.ssh_port,
                "ssh_private_key_pem": cfg.ssh_private_key_pem,
                "use_sudo_admin": cfg.use_sudo_admin,
            }
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"{p} SSH telemetry failed: {exc}")

    defaults = PROVIDER_DEFAULTS[p]
    inst_type = cfg.instance_type or defaults["instance_type"]
    cat = find_catalog_entry(p, inst_type)
    hourly_cost = cat["hourly_usd"] if cat else 0.0104
    node_name = cfg.instance_name or f"{p.lower()}-{cfg.ip_address}"

    node = db.query(CloudNode).filter(CloudNode.name == node_name).first()
    if not node:
        node = CloudNode(
            name=node_name,
            node_type="VM",
            provider=p,
            region=cfg.region_or_zone or defaults["region_or_zone"],
            instance_type=inst_type,
            allocated_vcpus=int(ssh_info["vcpus"]),
            allocated_ram_gb=float(ssh_info["ram_total_gb"]),
            hourly_cost_usd=hourly_cost,
            sla_target_ms=250.0,
            container_id=cfg.instance_name or cfg.account_scope_id,
            status="RUNNING",
        )
        db.add(node)
        db.flush()
    else:
        node.allocated_vcpus = int(ssh_info["vcpus"])
        node.allocated_ram_gb = float(ssh_info["ram_total_gb"])
        node.instance_type = inst_type
        node.hourly_cost_usd = hourly_cost

    watts = estimate_power_profile(node.allocated_vcpus, ssh_info["cpu_percent"])["estimated_watts"]
    m = TelemetryMetric(
        node_id=node.id,
        workload_level=f"{p}_VM_LIVE",
        cpu_percent=ssh_info["cpu_percent"],
        ram_percent=ssh_info["ram_percent"],
        network_mbps=0.0,
        execution_time_ms=ssh_info["execution_time_ms"],
        energy_watts=watts,
        estimated_hourly_cost_usd=node.hourly_cost_usd,
        sla_violated=ssh_info["execution_time_ms"] > node.sla_target_ms,
    )
    db.add(m)
    db.commit()
    notify_if_telemetry_anomalous(
        db, node.name, m.cpu_percent, m.ram_percent, m.execution_time_ms, node.sla_target_ms, m.sla_violated
    )

    return {
        "status": "COLLECTED",
        "provider": p,
        "node_id": node.id,
        "node_name": node.name,
        "cpu_percent": m.cpu_percent,
        "ram_percent": m.ram_percent,
        "execution_time_ms": m.execution_time_ms,
    }


@router.post("/{provider}/ssh")
def run_multicloud_ssh(provider: str, payload: AWSEC2CommandRequest, db: Session = Depends(get_db)):
    p = _normalize_provider(provider)
    cfg = db.query(MultiCloudConfig).filter(MultiCloudConfig.provider == p).first()
    if not cfg or not cfg.ip_address or not (cfg.ssh_private_key_pem or "").strip():
        raise HTTPException(status_code=400, detail=f"Configure {p} VM IP and SSH private key first.")
    if not payload.ssh_command:
        raise HTTPException(status_code=400, detail="ssh_command is required.")
    try:
        return ssh_execute_command(
            {
                "ec2_ip_address": cfg.ip_address,
                "ssh_username": cfg.ssh_username,
                "ssh_port": cfg.ssh_port,
                "ssh_private_key_pem": cfg.ssh_private_key_pem,
                "use_sudo_admin": cfg.use_sudo_admin,
            },
            payload.ssh_command,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{provider}/traffic")
def send_multicloud_traffic(provider: str, payload: AWSTrafficRequest, db: Session = Depends(get_db)):
    p = _normalize_provider(provider)
    defaults = PROVIDER_DEFAULTS[p]
    cfg = db.query(MultiCloudConfig).filter(MultiCloudConfig.provider == p).first()
    target = (payload.target_url or (cfg.endpoint_url if cfg else "") or (cfg.ip_address if cfg else "")).strip()
    if not target:
        raise HTTPException(status_code=400, detail=f"Enter a {p} IP Address or Endpoint URL first.")

    try:
        report = send_traffic_to_endpoint(
            target_url=target,
            requests_count=payload.requests_count,
            concurrency=payload.concurrency,
            method=payload.method,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    inst_type = (cfg.instance_type if cfg and cfg.instance_type else None) or defaults["instance_type"]
    cat = find_catalog_entry(p, inst_type)
    hourly_cost = cat["hourly_usd"] if cat else 0.0104
    node_name = (cfg.instance_name if cfg and cfg.instance_name else None) or f"{p.lower()}-{target.replace('http://', '').replace('https://', '').split('/')[0]}"

    node = db.query(CloudNode).filter(CloudNode.name == node_name).first()
    if not node:
        node = CloudNode(
            name=node_name,
            node_type="VM",
            provider=p,
            region=(cfg.region_or_zone if cfg else defaults["region_or_zone"]),
            instance_type=inst_type,
            allocated_vcpus=cat["vcpus"] if cat else 2,
            allocated_ram_gb=cat["ram_gb"] if cat else 1.0,
            hourly_cost_usd=hourly_cost,
            sla_target_ms=payload.sla_target_ms,
            container_id=cfg.account_scope_id if cfg else None,
            status="RUNNING",
        )
        db.add(node)
        db.flush()

    m = TelemetryMetric(
        node_id=node.id,
        workload_level=f"{p}_TRAFFIC_LOAD",
        cpu_percent=0.0,
        ram_percent=0.0,
        network_mbps=report["throughput_mbps"],
        execution_time_ms=report["p95_latency_ms"] or report["avg_latency_ms"],
        energy_watts=estimate_power_profile(node.allocated_vcpus, 0.0)["estimated_watts"],
        estimated_hourly_cost_usd=node.hourly_cost_usd,
        sla_violated=(report["avg_latency_ms"] > node.sla_target_ms) or (report["status_counts"].get("5xx", 0) > 0),
    )
    db.add(m)
    db.commit()
    notify_if_telemetry_anomalous(
        db, node.name, m.cpu_percent, m.ram_percent, m.execution_time_ms, node.sla_target_ms, m.sla_violated
    )

    return {"status": "TRAFFIC_SENT", "provider": p, "node_id": node.id, "node_name": node.name, **report}
