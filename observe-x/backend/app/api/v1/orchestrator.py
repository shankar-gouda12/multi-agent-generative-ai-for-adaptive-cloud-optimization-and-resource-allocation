from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from app.db.session import get_db
from app.core.config import settings
from app.models.entities import CloudNode, TelemetryMetric, OrchestratorDecision, AllocationHistory, LLMConfig, AWSConfig, AlertHistory
from app.schemas.domain import OrchestratorRunRequest, AllocationActionRequest, LLMConfigUpdate, AlertConfigUpdate
from app.services.aws_automation import resize_ec2_instance, ssh_collect_ec2_telemetry, sync_ec2_public_ip
from app.services.alert_mailer import get_or_create_alert_config, send_admin_alert
from agents.orchestrator.pipeline import GenerativeAIOrchestrator
from agents.energy_metrics import estimate_power_profile

router = APIRouter(prefix="/orchestrator", tags=["Multi-Agent Orchestrator & Allocation"])


def _get_effective_llm_config(db: Session) -> dict:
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


@router.post("/run")
def run_genai_orchestrator(payload: OrchestratorRunRequest, db: Session = Depends(get_db)):
    """
    Phase 2 & 3: Runs all 6 independent AI agents and coordinates them via the Central Generative AI Orchestrator.
    """
    node = db.query(CloudNode).filter(CloudNode.id == payload.node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Cloud node not found")

    metrics_rows = (
        db.query(TelemetryMetric)
        .filter(TelemetryMetric.node_id == node.id)
        .order_by(TelemetryMetric.recorded_at.asc())
        .all()
    )
    if not metrics_rows:
        raise HTTPException(
            status_code=400,
            detail="No telemetry metrics recorded for this node yet. Simulate a workload or ingest metrics first.",
        )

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
    history_dicts = [
        {
            "cpu_percent": m.cpu_percent,
            "ram_percent": m.ram_percent,
            "network_mbps": m.network_mbps,
            "execution_time_ms": m.execution_time_ms,
            "workload_level": m.workload_level,
        }
        for m in metrics_rows
    ]

    llm_cfg = _get_effective_llm_config(db)
    orch_result = GenerativeAIOrchestrator.orchestrate(
        node=node_dict,
        metrics_history=history_dicts,
        llm_config=llm_cfg,
        custom_input_note=payload.custom_input_note or "",
    )

    decision = OrchestratorDecision(
        node_id=node.id,
        workload_summary=orch_result["workload_summary"],
        agent_reports=orch_result["agent_reports"],
        conflicts_resolved=orch_result["conflicts_resolved"],
        recommended_action=orch_result["recommended_action"],
        target_vcpus=orch_result["target_vcpus"],
        target_ram_gb=orch_result["target_ram_gb"],
        target_hourly_cost_usd=orch_result["target_hourly_cost_usd"],
        explanation=orch_result["explanation"],
        llm_provider=orch_result["llm_provider"],
        llm_used=orch_result["llm_used"],
        status="PENDING",
    )
    db.add(decision)
    db.commit()
    db.refresh(decision)

    if decision.recommended_action != "MAINTAIN":
        subject = f"[AetherCloud Decision] Validate & Apply {decision.recommended_action} on {node.name}"
        body = (
            f"The 4 specialist agents + Orchestrator produced a scaling recommendation for '{node.name}':\n"
            f"- Action: {decision.recommended_action}\n"
            f"- Target Allocation: {decision.target_vcpus} vCPU / {decision.target_ram_gb} GB (${decision.target_hourly_cost_usd:.4f}/hr)\n"
            f"- Summary: {decision.explanation}\n\n"
            "Next Step for Admin:\n"
            "Open http://localhost:3000 -> Resource Scaling -> review the decision and click 'Validate & Apply'.\n"
        )
        send_admin_alert(db, "DECISION_VALIDATE_APPLY", node.name, subject, body)
        db.refresh(decision)

    return decision


@router.get("/decisions")
def list_decisions(db: Session = Depends(get_db)):
    rows = db.query(OrchestratorDecision).order_by(OrchestratorDecision.created_at.desc()).all()
    results = []
    for d in rows:
        node = db.query(CloudNode).filter(CloudNode.id == d.node_id).first()
        results.append({
            "id": d.id,
            "node_id": d.node_id,
            "node_name": node.name if node else "Unknown",
            "workload_summary": d.workload_summary,
            "agent_reports": d.agent_reports,
            "conflicts_resolved": d.conflicts_resolved,
            "recommended_action": d.recommended_action,
            "target_vcpus": d.target_vcpus,
            "target_ram_gb": d.target_ram_gb,
            "target_hourly_cost_usd": d.target_hourly_cost_usd,
            "explanation": d.explanation,
            "llm_provider": d.llm_provider,
            "llm_used": d.llm_used,
            "status": d.status,
            "created_at": d.created_at,
        })
    return results


@router.post("/allocate")
def apply_adaptive_allocation(payload: AllocationActionRequest, db: Session = Depends(get_db)):
    """
    Phase 4 & 5: Validate and apply adaptive resource allocation decision to the VM/Container,
    compare performance before and after optimization, and log in AllocationHistory.
    """
    decision = db.query(OrchestratorDecision).filter(OrchestratorDecision.id == payload.decision_id).first()
    if not decision:
        raise HTTPException(status_code=404, detail="Decision not found")

    if payload.action_mode.upper() == "REJECT":
        decision.status = "REJECTED"
        db.commit()
        return {"status": "REJECTED", "decision_id": decision.id}

    node = db.query(CloudNode).filter(CloudNode.id == decision.node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Target node not found")

    latest_m = (
        db.query(TelemetryMetric)
        .filter(TelemetryMetric.node_id == node.id)
        .order_by(TelemetryMetric.recorded_at.desc())
        .first()
    )

    prev_vcpus = node.allocated_vcpus
    prev_ram = node.allocated_ram_gb
    prev_cost = node.hourly_cost_usd
    prev_instance_type = node.instance_type

    before_cpu = float(latest_m.cpu_percent) if latest_m else 0.0
    before_ram = float(latest_m.ram_percent) if latest_m else 0.0
    dec_cpu = float((decision.workload_summary or {}).get("latest_cpu_pct") or 0.0)
    if before_cpu == 0.0 and dec_cpu > 0.0:
        before_cpu = dec_cpu

    before_metrics = {
        "cpu_percent": before_cpu,
        "ram_percent": before_ram,
        "execution_time_ms": latest_m.execution_time_ms if latest_m else 0.0,
        "energy_watts": latest_m.energy_watts if latest_m else 0.0,
        "instance_type": prev_instance_type,
        "workload_level": latest_m.workload_level if latest_m else "UNKNOWN",
        "sla_violated": bool(latest_m.sla_violated) if latest_m else False,
    }

    # Apply new resource allocation to node
    node.allocated_vcpus = decision.target_vcpus
    node.allocated_ram_gb = decision.target_ram_gb
    node.hourly_cost_usd = decision.target_hourly_cost_usd
    res_report = decision.agent_reports.get("resource_optimization_agent") or decision.agent_reports.get("allocation_agent") or {}
    target_inst = res_report.get("target_instance_type")
    if target_inst:
        node.instance_type = target_inst
    node.status = "SCALED"

    # Optional real AWS EC2 resize automation when enabled in AWSConfig
    aws_cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    aws_exec_note = None
    live_resized = False
    if (
        aws_cfg
        and aws_cfg.automation_enabled
        and node.provider == "AWS"
        and node.container_id
        and str(node.container_id).startswith("i-")
        and target_inst
        and decision.recommended_action != "MAINTAIN"
    ):
        aws_dict = {
            "aws_region": aws_cfg.aws_region,
            "aws_access_key_id": aws_cfg.aws_access_key_id,
            "aws_secret_access_key": aws_cfg.aws_secret_access_key,
            "aws_session_token": aws_cfg.aws_session_token,
            "use_default_profile": aws_cfg.use_default_profile,
            "iam_role_arn": aws_cfg.iam_role_arn,
            "ec2_instance_id": aws_cfg.ec2_instance_id,
            "ec2_ip_address": aws_cfg.ec2_ip_address,
            "endpoint_url": aws_cfg.endpoint_url,
            "ssh_username": aws_cfg.ssh_username,
            "ssh_port": aws_cfg.ssh_port,
            "ssh_private_key_pem": aws_cfg.ssh_private_key_pem,
            "use_sudo_admin": aws_cfg.use_sudo_admin,
        }
        try:
            resize_res = resize_ec2_instance(
                aws_dict,
                node.container_id,
                target_inst,
            )
            sync_ec2_public_ip(aws_cfg, aws_dict, db=db)
            aws_exec_note = f"AWS EC2 resized live to {resize_res['new_instance_type']} (IP: {aws_cfg.ec2_ip_address})"
            live_resized = True
        except Exception as exc:
            aws_exec_note = f"AWS EC2 live resize skipped/error: {exc}"
    elif node.provider == "AWS" and node.container_id and str(node.container_id).startswith("i-") and decision.recommended_action != "MAINTAIN":
        aws_exec_note = "Simulation Only (Enable Real EC2 Resizing in AWS Config to modify live AWS EC2)"

    # Measure live SSH post-resize telemetry if EC2 was actually resized on AWS, else compute projected state
    live_after = None
    if live_resized and aws_cfg and aws_cfg.ec2_ip_address and (aws_cfg.ssh_private_key_pem or "").strip():
        try:
            live_after = ssh_collect_ec2_telemetry(aws_dict)
        except Exception:
            live_after = None

    if live_after is not None:
        after_cpu = round(float(live_after["cpu_percent"]), 2)
        after_ram = round(float(live_after["ram_percent"]), 2)
        after_exec = round(float(live_after["execution_time_ms"]), 2)
        after_watts = estimate_power_profile(decision.target_vcpus, after_cpu)["estimated_watts"]
    else:
        cpu_ratio = prev_vcpus / max(decision.target_vcpus, 1)
        ram_ratio = prev_ram / max(decision.target_ram_gb, 1.0)
        after_cpu = round(min(99.0, before_metrics["cpu_percent"] * cpu_ratio), 2)
        after_ram = round(min(99.0, before_metrics["ram_percent"] * ram_ratio), 2)
        base_ms = float(before_metrics["execution_time_ms"] or 0.0)
        scaled_ms = base_ms * (0.55 if decision.recommended_action == "SCALE_UP" else 1.0)
        after_exec = round(max(min(base_ms, 15.0), scaled_ms), 2) if base_ms > 0 else 0.0
        after_watts = estimate_power_profile(decision.target_vcpus, after_cpu)["estimated_watts"]

    exec_mode = (
        "LIVE_AWS"
        if live_resized
        else ("AWS_FAILED" if (aws_exec_note and "skipped/error" in aws_exec_note) else "SIMULATED")
    )
    after_metrics = {
        "cpu_percent": after_cpu,
        "ram_percent": after_ram,
        "execution_time_ms": after_exec,
        "energy_watts": after_watts,
        "instance_type": target_inst or node.instance_type,
        "execution_mode": exec_mode,
        "sla_violated": after_exec > node.sla_target_ms,
        "workload_comparable": bool(live_after is not None),
    }

    # Record post-scaling telemetry sample so charts reflect the improvement
    post_m = TelemetryMetric(
        node_id=node.id,
        workload_level="POST_ALLOCATION",
        cpu_percent=after_cpu,
        ram_percent=after_ram,
        network_mbps=latest_m.network_mbps if latest_m else 50.0,
        execution_time_ms=after_exec,
        energy_watts=after_watts,
        estimated_hourly_cost_usd=decision.target_hourly_cost_usd,
        sla_violated=after_exec > node.sla_target_ms,
        recorded_at=datetime.now(timezone.utc),
    )
    db.add(post_m)

    alloc_rules = list(
        (decision.agent_reports.get("resource_optimization_agent") or decision.agent_reports.get("allocation_agent") or {}).get(
            "rules_triggered", ["Adaptive Threshold Rule"]
        )
    )
    if aws_exec_note:
        alloc_rules.append(aws_exec_note)
    hist = AllocationHistory(
        node_id=node.id,
        decision_id=decision.id,
        action=decision.recommended_action,
        rule_triggered="; ".join(alloc_rules),
        previous_vcpus=prev_vcpus,
        new_vcpus=decision.target_vcpus,
        previous_ram_gb=prev_ram,
        new_ram_gb=decision.target_ram_gb,
        previous_hourly_cost=prev_cost,
        new_hourly_cost=decision.target_hourly_cost_usd,
        before_metrics=before_metrics,
        after_metrics=after_metrics,
    )
    db.add(hist)
    decision.status = "APPLIED"
    db.commit()
    db.refresh(hist)
    return hist


@router.get("/history")
def list_allocation_history(db: Session = Depends(get_db)):
    rows = db.query(AllocationHistory).order_by(AllocationHistory.applied_at.desc()).all()
    results = []
    for h in rows:
        node = db.query(CloudNode).filter(CloudNode.id == h.node_id).first()
        results.append({
            "id": h.id,
            "node_id": h.node_id,
            "node_name": node.name if node else "Unknown",
            "action": h.action,
            "rule_triggered": h.rule_triggered,
            "previous_vcpus": h.previous_vcpus,
            "new_vcpus": h.new_vcpus,
            "previous_ram_gb": h.previous_ram_gb,
            "new_ram_gb": h.new_ram_gb,
            "previous_hourly_cost": h.previous_hourly_cost,
            "new_hourly_cost": h.new_hourly_cost,
            "before_metrics": h.before_metrics,
            "after_metrics": h.after_metrics,
            "applied_at": h.applied_at,
        })
    return results


@router.get("/llm-config")
def get_llm_config(db: Session = Depends(get_db)):
    cfg = _get_effective_llm_config(db)
    raw_key = cfg.get("api_key") or ""
    masked = f"{raw_key[:4]}...{raw_key[-4:]}" if len(raw_key) >= 10 else ("Configured" if raw_key else "")
    return {
        "provider": cfg["provider"],
        "model_name": cfg["model_name"],
        "base_url": cfg["base_url"],
        "has_api_key": bool(raw_key),
        "api_key_masked": masked,
    }


@router.put("/llm-config")
def update_llm_config(payload: LLMConfigUpdate, db: Session = Depends(get_db)):
    cfg = db.query(LLMConfig).filter(LLMConfig.id == "default").first()
    if not cfg:
        cfg = LLMConfig(id="default")
        db.add(cfg)
    cfg.provider = payload.provider.lower()
    if payload.api_key:
        cfg.api_key = payload.api_key
    cfg.model_name = payload.model_name
    cfg.base_url = payload.base_url
    cfg.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "SAVED", "provider": cfg.provider, "model_name": cfg.model_name}


@router.get("/alert-config")
def get_alert_config(db: Session = Depends(get_db)):
    cfg = get_or_create_alert_config(db)
    recent = db.query(AlertHistory).order_by(AlertHistory.created_at.desc()).limit(15).all()
    return {
        "recipient_email": cfg.recipient_email,
        "sender_email": cfg.sender_email,
        "smtp_host": cfg.smtp_host,
        "smtp_port": cfg.smtp_port,
        "has_smtp_password": bool((cfg.smtp_password or "").strip()),
        "enabled": cfg.enabled,
        "alert_on_anomaly": cfg.alert_on_anomaly,
        "alert_on_decision": cfg.alert_on_decision,
        "recent_alerts": [
            {
                "id": a.id,
                "node_name": a.node_name,
                "alert_type": a.alert_type,
                "recipient_email": a.recipient_email,
                "subject": a.subject,
                "delivery_status": a.delivery_status,
                "error_detail": a.error_detail,
                "created_at": a.created_at,
            }
            for a in recent
        ],
    }


@router.put("/alert-config")
def update_alert_config(payload: AlertConfigUpdate, db: Session = Depends(get_db)):
    cfg = get_or_create_alert_config(db)
    cfg.recipient_email = payload.recipient_email.strip()
    cfg.sender_email = (payload.sender_email or payload.recipient_email).strip()
    cfg.smtp_host = payload.smtp_host.strip()
    cfg.smtp_port = int(payload.smtp_port or 465)
    if payload.smtp_password.strip():
        cfg.smtp_password = payload.smtp_password.strip()
    cfg.enabled = payload.enabled
    cfg.alert_on_anomaly = payload.alert_on_anomaly
    cfg.alert_on_decision = payload.alert_on_decision
    cfg.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "SAVED", "recipient_email": cfg.recipient_email, "has_smtp_password": bool((cfg.smtp_password or "").strip())}


@router.post("/alert-test")
def send_test_admin_alert(db: Session = Depends(get_db)):
    cfg = get_or_create_alert_config(db)
    return send_admin_alert(
        db=db,
        alert_type="TEST_ALERT",
        node_name="system-health-check",
        subject="[AetherCloud Test] Admin Alert Pipeline Active",
        body=(
            "This is a verification email from AetherCloud.\n"
            f"Admin notifications for anomaly detection (run 4 agents) and optimization proposals (Validate & Apply) are routed to {cfg.recipient_email}."
        ),
        force=True,
    )
