"""
Autonomous Background Cloud Monitor & 4-Agent Orchestrator Loop.
Periodically collects live EC2 / cloud VM telemetry (SSH + CloudWatch + lightweight HTTP health ping)
and automatically runs the 4 specialist agents + admin email alerts on anomaly or cooldown expiry.
"""

import asyncio
from datetime import datetime, timezone
import time
from typing import Dict, Any, Optional
import httpx
from sqlalchemy.orm import Session

from agents.energy_metrics import estimate_power_profile
from agents.orchestrator.pipeline import GenerativeAIOrchestrator
from app.core.config import settings
from app.db.session import SessionLocal
from app.models.entities import (
    AWSConfig,
    CloudNode,
    LLMConfig,
    MonitorConfig,
    OrchestratorDecision,
    TelemetryMetric,
)
from app.services.alert_mailer import notify_if_telemetry_anomalous, send_admin_alert
from app.services.aws_automation import (
    fetch_cloudwatch_ec2_metrics,
    list_ec2_instances,
    resolve_ec2_cloud_node,
    ssh_collect_ec2_telemetry,
    sync_ec2_public_ip,
)

# Per-node last autonomous agent run timestamp to prevent duplicate alert spam
_LAST_AUTO_ORCH_TS: Dict[str, float] = {}


def get_or_create_monitor_config(db: Session) -> MonitorConfig:
    cfg = db.query(MonitorConfig).filter(MonitorConfig.id == "default").first()
    if not cfg:
        cfg = MonitorConfig(
            id="default",
            enabled=False,
            interval_seconds=30,
            auto_run_agents=False,
            cooldown_seconds=300,
            total_cycles=0,
            last_status="IDLE",
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _light_health_ping_ms(endpoint_url: str) -> Optional[float]:
    raw = (endpoint_url or "").strip()
    if not raw:
        return None
    if not raw.startswith(("http://", "https://")):
        raw = f"http://{raw}"
    # Avoid invoking /heavy synthetic CPU endpoints during passive background checks
    if raw.rstrip("/").endswith("/heavy"):
        raw = raw.rstrip("/")[:-6] or raw
    t0 = time.perf_counter()
    try:
        httpx.get(raw, timeout=5.0, follow_redirects=True)
        return round((time.perf_counter() - t0) * 1000.0, 2)
    except Exception:
        return None


def _effective_llm_dict(db: Session) -> dict:
    cfg = db.query(LLMConfig).filter(LLMConfig.id == "default").first()
    if cfg and cfg.provider != "none":
        return {
            "provider": cfg.provider,
            "api_key": cfg.api_key,
            "model_name": cfg.model_name,
            "base_url": cfg.base_url,
        }
    return {
        "provider": settings.LLM_PROVIDER,
        "api_key": settings.LLM_API_KEY,
        "model_name": settings.LLM_MODEL,
        "base_url": settings.LLM_BASE_URL,
    }


def run_monitor_cycle(db: Session) -> Dict[str, Any]:
    """Execute one autonomous collection + 4-agent analysis cycle across active cloud configs."""
    mon = get_or_create_monitor_config(db)
    aws = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    now_dt = datetime.now(timezone.utc)
    now_ts = time.time()

    if not aws or (
        not (aws.ec2_ip_address and (aws.ssh_private_key_pem or "").strip())
        and not (aws.ec2_instance_id and ((aws.aws_access_key_id and aws.aws_secret_access_key) or aws.use_default_profile))
    ):
        mon.last_run_at = now_dt
        mon.last_status = "WAITING_FOR_AWS_CONFIG"
        db.commit()
        return {"status": "SKIPPED", "reason": "No active EC2 IP/SSH or AWS IAM config"}

    aws_dict = {
        "aws_region": aws.aws_region,
        "aws_access_key_id": aws.aws_access_key_id,
        "aws_secret_access_key": aws.aws_secret_access_key,
        "aws_session_token": aws.aws_session_token,
        "use_default_profile": aws.use_default_profile,
        "iam_role_arn": aws.iam_role_arn,
        "ec2_instance_id": aws.ec2_instance_id,
        "ec2_ip_address": aws.ec2_ip_address,
        "endpoint_url": aws.endpoint_url,
        "ssh_username": aws.ssh_username,
        "ssh_port": aws.ssh_port,
        "ssh_private_key_pem": aws.ssh_private_key_pem,
        "use_sudo_admin": aws.use_sudo_admin,
    }

    ec2_info = None
    cw_info = None
    ssh_info = None
    notes = []

    if aws.ec2_instance_id and ((aws.aws_access_key_id and aws.aws_secret_access_key) or aws.use_default_profile):
        try:
            found = list_ec2_instances(aws_dict, instance_id_filter=aws.ec2_instance_id)
            if found:
                ec2_info = found[0]
            ec2_info, _, _ = sync_ec2_public_ip(aws, aws_dict, db=db, ec2_info=ec2_info)
            cw_info = fetch_cloudwatch_ec2_metrics(aws_dict, aws.ec2_instance_id)
        except Exception as exc:
            notes.append(f"AWS: {exc}")

    if aws.ec2_ip_address and (aws.ssh_private_key_pem or "").strip():
        if ec2_info and ec2_info.get("state") and ec2_info.get("state") != "running":
            notes.append(f"EC2 state={ec2_info.get('state')}")
        else:
            try:
                ssh_info = ssh_collect_ec2_telemetry(aws_dict)
            except Exception as exc:
                notes.append(f"SSH: {exc}")

    if not ec2_info and not ssh_info:
        mon.last_run_at = now_dt
        mon.last_status = f"COLLECT_ERROR: {'; '.join(notes)[:180]}"
        db.commit()
        return {"status": "ERROR", "reason": "; ".join(notes)}

    local_app_ms = (ssh_info or {}).get("app_latency_ms")
    app_work_ms = (ssh_info or {}).get("app_avg_work_ms") or 0.0
    app_rps = (ssh_info or {}).get("app_recent_rps") or 0.0
    ping_ms = local_app_ms if local_app_ms is not None else _light_health_ping_ms(
        aws.endpoint_url or (f"http://{aws.ec2_ip_address}:8000" if aws.ec2_ip_address else "")
    )
    if app_rps > 0 and app_work_ms > 0:
        ping_ms = max(float(ping_ms or 0.0), float(app_work_ms))
    node_name = (ec2_info.get("name") if ec2_info else None) or (aws.ec2_instance_id or f"ec2-{aws.ec2_ip_address}")
    instance_type = ec2_info.get("instance_type", "t3.micro") if ec2_info else "t3.micro"
    vcpus = int((ssh_info or {}).get("vcpus") or (ec2_info or {}).get("vcpus") or 2)
    ram_gb = float((ssh_info or {}).get("ram_total_gb") or (ec2_info or {}).get("ram_gb") or 1.0)
    hourly_cost = float((ec2_info or {}).get("hourly_cost_usd") or 0.0104)
    instance_id = aws.ec2_instance_id or (ec2_info or {}).get("instance_id")

    cpu_pct = float(ssh_info["cpu_percent"] if ssh_info is not None else ((cw_info or {}).get("cpu_percent") or 0.0))
    ram_pct = float(ssh_info["ram_percent"] if ssh_info is not None else 0.0)
    net_mbps = float((ssh_info or {}).get("network_mbps") or (cw_info or {}).get("network_mbps") or 0.0)
    exec_ms = float(ping_ms if ping_ms is not None else ((ssh_info or {}).get("execution_time_ms") or 20.0))

    node = resolve_ec2_cloud_node(
        db=db,
        node_cls=CloudNode,
        node_name=node_name,
        region=aws.aws_region,
        instance_id=instance_id,
        instance_type=instance_type,
        vcpus=vcpus,
        ram_gb=ram_gb,
        hourly_cost=hourly_cost,
        sla_target_ms=250.0,
        preserve_scaled=not bool(aws.automation_enabled),
    )

    m = TelemetryMetric(
        node_id=node.id,
        workload_level="AWS_AUTO_MONITOR",
        cpu_percent=round(cpu_pct, 2),
        ram_percent=round(ram_pct, 2),
        network_mbps=round(net_mbps, 4),
        execution_time_ms=round(exec_ms, 2),
        energy_watts=estimate_power_profile(vcpus, cpu_pct)["estimated_watts"],
        estimated_hourly_cost_usd=node.hourly_cost_usd,
        sla_violated=exec_ms > node.sla_target_ms,
    )
    db.add(m)
    db.commit()

    is_anomalous = (cpu_pct > 85.0) or (ram_pct > 80.0) or bool(m.sla_violated)
    last_orch = _LAST_AUTO_ORCH_TS.get(node.id, 0.0)
    cooldown_s = max(60, int(mon.cooldown_seconds or 300))
    if last_orch == 0.0:
        latest_dec = (
            db.query(OrchestratorDecision)
            .filter(OrchestratorDecision.node_id == node.id)
            .order_by(OrchestratorDecision.created_at.desc())
            .first()
        )
        if latest_dec and latest_dec.created_at:
            dt_dec = latest_dec.created_at
            if dt_dec.tzinfo is None:
                dt_dec = dt_dec.replace(tzinfo=timezone.utc)
            last_orch = dt_dec.timestamp()
            _LAST_AUTO_ORCH_TS[node.id] = last_orch

    cooldown_passed = (now_ts - last_orch) >= cooldown_s

    auto_decision_id = None
    if mon.auto_run_agents and cooldown_passed:
        rows = (
            db.query(TelemetryMetric)
            .filter(TelemetryMetric.node_id == node.id)
            .order_by(TelemetryMetric.recorded_at.asc())
            .all()
        )
        history_dicts = [
            {
                "cpu_percent": r.cpu_percent,
                "ram_percent": r.ram_percent,
                "network_mbps": r.network_mbps,
                "execution_time_ms": r.execution_time_ms,
                "workload_level": r.workload_level,
            }
            for r in rows
        ]
        node_dict = {
            "id": node.id,
            "name": node.name,
            "node_type": node.node_type,
            "provider": node.provider,
            "instance_type": node.instance_type,
            "allocated_vcpus": node.allocated_vcpus,
            "allocated_ram_gb": node.allocated_ram_gb,
            "hourly_cost_usd": node.hourly_cost_usd,
            "sla_target_ms": node.sla_target_ms,
        }
        orch_res = GenerativeAIOrchestrator.orchestrate(
            node=node_dict,
            metrics_history=history_dicts,
            llm_config=_effective_llm_dict(db),
            custom_input_note="Autonomous live monitoring cycle",
        )
        dec = OrchestratorDecision(
            node_id=node.id,
            workload_summary=orch_res["workload_summary"],
            agent_reports=orch_res["agent_reports"],
            conflicts_resolved=orch_res["conflicts_resolved"],
            recommended_action=orch_res["recommended_action"],
            target_vcpus=orch_res["target_vcpus"],
            target_ram_gb=orch_res["target_ram_gb"],
            target_hourly_cost_usd=orch_res["target_hourly_cost_usd"],
            explanation=orch_res["explanation"],
            llm_provider=orch_res["llm_provider"],
            llm_used=orch_res["llm_used"],
            status="PENDING",
        )
        db.add(dec)
        db.commit()
        db.refresh(dec)
        auto_decision_id = dec.id
        _LAST_AUTO_ORCH_TS[node.id] = now_ts

        if dec.recommended_action != "MAINTAIN":
            send_admin_alert(
                db,
                "DECISION_VALIDATE_APPLY",
                node.name,
                f"[AetherCloud Auto-Monitor] Validate & Apply {dec.recommended_action} on {node.name}",
                (
                    f"Autonomous monitoring triggered 4-agent analysis on '{node.name}':\n"
                    f"- CPU: {cpu_pct}% | RAM: {ram_pct}% | Latency: {exec_ms}ms\n"
                    f"- Action: {dec.recommended_action} -> {dec.target_vcpus} vCPU / {dec.target_ram_gb} GB\n"
                    f"- Explanation: {dec.explanation}\n\n"
                    "Open http://localhost:3000 -> Resource Scaling -> click 'Validate & Apply'.\n"
                ),
            )

    mon.total_cycles = int(mon.total_cycles or 0) + 1
    mon.last_run_at = now_dt
    mon.last_status = f"OK ({node.name}: CPU {cpu_pct}%, RAM {ram_pct}%, {exec_ms}ms)"
    db.commit()

    return {
        "status": "COLLECTED",
        "node_name": node.name,
        "cpu_percent": cpu_pct,
        "ram_percent": ram_pct,
        "execution_time_ms": exec_ms,
        "anomalous": is_anomalous,
        "auto_decision_id": auto_decision_id,
    }


async def auto_monitor_background_loop():
    """Asynchronous background loop running inside FastAPI lifespan."""
    await asyncio.sleep(3)
    while True:
        sleep_s = 30
        try:
            def _step():
                db = SessionLocal()
                try:
                    mon = get_or_create_monitor_config(db)
                    interval = max(10, min(300, int(mon.interval_seconds or 30)))
                    if mon.enabled:
                        run_monitor_cycle(db)
                    return interval
                finally:
                    db.close()

            sleep_s = await asyncio.to_thread(_step)
        except asyncio.CancelledError:
            raise
        except Exception:
            sleep_s = 30
        await asyncio.sleep(sleep_s)
