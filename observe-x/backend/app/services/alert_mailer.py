"""
Admin Email Notification Service (Default Recipient: oxyshankar@gmail.com)
Sends real SMTP alerts (Gmail SMTP SSL/STARTTLS) when:
1. Monitoring detects overload / SLA anomalies -> prompts admin to run the 4 AI agents.
2. Orchestrator produces a scaling decision -> prompts admin to Validate & Apply.
Safely records AlertHistory in SQLite even before an SMTP App Password is set.
"""

from datetime import datetime, timezone
from email.message import EmailMessage
import os
import smtplib
import ssl
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from app.models.entities import AlertConfig, AlertHistory, MonitorConfig

DEFAULT_ADMIN_EMAIL = os.getenv("ALERT_RECIPIENT_EMAIL", "oxyshankar@gmail.com")


def get_or_create_alert_config(db: Session) -> AlertConfig:
    cfg = db.query(AlertConfig).filter(AlertConfig.id == "default").first()
    if not cfg:
        cfg = AlertConfig(
            id="default",
            recipient_email=DEFAULT_ADMIN_EMAIL,
            sender_email=os.getenv("SMTP_SENDER_EMAIL", DEFAULT_ADMIN_EMAIL),
            smtp_host=os.getenv("SMTP_HOST", "smtp.gmail.com"),
            smtp_port=int(os.getenv("SMTP_PORT", "465")),
            smtp_password=os.getenv("SMTP_APP_PASSWORD", ""),
            enabled=True,
            alert_on_anomaly=True,
            alert_on_decision=True,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def send_admin_alert(
    db: Session,
    alert_type: str,
    node_name: str,
    subject: str,
    body: str,
    force: bool = False,
) -> Dict[str, Any]:
    cfg = get_or_create_alert_config(db)

    if not force:
        if not cfg.enabled:
            return {"status": "DISABLED", "delivery_status": "SKIPPED"}
        if alert_type == "ANOMALY_RUN_AGENTS" and not cfg.alert_on_anomaly:
            return {"status": "MUTED_ANOMALY", "delivery_status": "SKIPPED"}
        if alert_type == "DECISION_VALIDATE_APPLY" and not cfg.alert_on_decision:
            return {"status": "MUTED_DECISION", "delivery_status": "SKIPPED"}

        mon = db.query(MonitorConfig).filter(MonitorConfig.id == "default").first()
        cooldown_s = max(180, int(mon.cooldown_seconds or 300)) if mon else 300
        recent = (
            db.query(AlertHistory)
            .filter(
                AlertHistory.node_name == node_name,
                AlertHistory.alert_type == alert_type,
                AlertHistory.delivery_status.in_(["SENT", "QUEUED_NO_SMTP"]),
            )
            .order_by(AlertHistory.created_at.desc())
            .first()
        )
        if recent and recent.created_at:
            sent_at = recent.created_at
            if sent_at.tzinfo is None:
                sent_at = sent_at.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - sent_at).total_seconds() < cooldown_s:
                return {
                    "status": "COOLDOWN_SKIPPED",
                    "delivery_status": "COOLDOWN_SKIPPED",
                    "recipient_email": cfg.recipient_email,
                }

    recipient = (cfg.recipient_email or DEFAULT_ADMIN_EMAIL).strip()
    sender = (cfg.sender_email or recipient).strip()
    password = (cfg.smtp_password or "").strip()

    delivery_status = "QUEUED_NO_SMTP"
    error_detail: Optional[str] = None

    if password:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient
        msg.set_content(body)
        try:
            port = int(cfg.smtp_port or 465)
            host = (cfg.smtp_host or "smtp.gmail.com").strip()
            if port == 465:
                ctx = ssl.create_default_context()
                with smtplib.SMTP_SSL(host, port, context=ctx, timeout=12) as server:
                    server.login(sender, password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=12) as server:
                    server.starttls(context=ssl.create_default_context())
                    server.login(sender, password)
                    server.send_message(msg)
            delivery_status = "SENT"
        except Exception as exc:
            delivery_status = "FAILED"
            error_detail = f"{type(exc).__name__}: {exc}"
    else:
        error_detail = "SMTP App Password not set yet; alert logged cleanly in dashboard history."

    entry = AlertHistory(
        node_name=node_name,
        alert_type=alert_type,
        recipient_email=recipient,
        subject=subject,
        body_preview=body[:1200],
        delivery_status=delivery_status,
        error_detail=error_detail,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)

    return {
        "id": entry.id,
        "alert_type": alert_type,
        "recipient_email": recipient,
        "delivery_status": delivery_status,
        "error_detail": error_detail,
    }


def notify_if_telemetry_anomalous(
    db: Session,
    node_name: str,
    cpu_pct: float,
    ram_pct: float,
    exec_ms: float,
    sla_target_ms: float,
    sla_violated: bool,
) -> Optional[Dict[str, Any]]:
    reasons = []
    if cpu_pct > 85.0:
        reasons.append(f"CPU {cpu_pct}% > 85%")
    if ram_pct > 80.0:
        reasons.append(f"RAM {ram_pct}% > 80%")
    if sla_violated or exec_ms > sla_target_ms:
        reasons.append(f"Latency {exec_ms}ms > {sla_target_ms}ms SLA")

    if not reasons:
        return None

    subject = f"[AetherCloud Alert] Action Required: Run 4 AI Agents on {node_name}"
    body = (
        f"AetherCloud Monitoring detected threshold breach(es) on '{node_name}':\n"
        f"- Triggers: {', '.join(reasons)}\n"
        f"- Metrics: CPU {cpu_pct}%, RAM {ram_pct}%, Latency {exec_ms}ms (SLA {sla_target_ms}ms)\n\n"
        "Next Step for Admin:\n"
        "1. Open http://localhost:3000 -> AI Orchestrator\n"
        f"2. Select '{node_name}' and click 'Run AI Orchestrator' to coordinate the 4 specialist agents.\n"
        "3. Review the recommendation in Resource Scaling and click 'Validate & Apply'.\n"
    )
    return send_admin_alert(db, "ANOMALY_RUN_AGENTS", node_name, subject, body)
