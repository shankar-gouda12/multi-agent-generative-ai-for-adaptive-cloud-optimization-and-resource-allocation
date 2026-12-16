from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import Optional
from datetime import datetime, timezone
import socket
import ssl
import time
from urllib.parse import urlparse
import httpx
from app.db.session import get_db
from app.models.entities import AWSConfig, CloudNode, TelemetryMetric, OrchestratorDecision, AllocationHistory, AlertHistory
from app.schemas.domain import CloudNodeCreate, MetricIngestRequest, WebsiteProbeRequest
from app.services.alert_mailer import notify_if_telemetry_anomalous
from app.services.aws_automation import ssh_collect_ec2_telemetry
from agents.energy_metrics import estimate_power_profile
from agents.pricing_catalog import PUBLIC_INSTANCE_CATALOG

router = APIRouter(prefix="/cloud", tags=["Cloud Applications & Telemetry"])


@router.get("/pricing-catalog")
def get_pricing_catalog():
    return {
        "source": "Public Cloud On-Demand & AWS Free-Tier Reference Rates (USD/hr)",
        "instances": PUBLIC_INSTANCE_CATALOG,
    }


@router.get("/nodes")
def list_nodes(db: Session = Depends(get_db)):
    nodes = db.query(CloudNode).order_by(CloudNode.created_at.desc()).all()
    results = []
    for n in nodes:
        latest_m = (
            db.query(TelemetryMetric)
            .filter(TelemetryMetric.node_id == n.id)
            .order_by(TelemetryMetric.recorded_at.desc())
            .first()
        )
        results.append({
            "id": n.id,
            "name": n.name,
            "node_type": n.node_type,
            "provider": n.provider,
            "region": n.region,
            "instance_type": n.instance_type,
            "allocated_vcpus": n.allocated_vcpus,
            "allocated_ram_gb": n.allocated_ram_gb,
            "hourly_cost_usd": n.hourly_cost_usd,
            "sla_target_ms": n.sla_target_ms,
            "status": n.status,
            "container_id": n.container_id,
            "created_at": n.created_at,
            "latest_metrics": {
                "workload_level": latest_m.workload_level,
                "cpu_percent": latest_m.cpu_percent,
                "ram_percent": latest_m.ram_percent,
                "network_mbps": latest_m.network_mbps,
                "execution_time_ms": latest_m.execution_time_ms,
                "energy_watts": latest_m.energy_watts,
                "sla_violated": latest_m.sla_violated,
                "recorded_at": latest_m.recorded_at,
            } if latest_m else None,
        })
    return results


@router.post("/nodes")
def create_node(payload: CloudNodeCreate, db: Session = Depends(get_db)):
    existing = db.query(CloudNode).filter(CloudNode.name == payload.name).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Application '{payload.name}' already exists.")

    node = CloudNode(
        name=payload.name,
        node_type=payload.node_type.upper(),
        provider=payload.provider.upper(),
        region=payload.region,
        instance_type=payload.instance_type,
        allocated_vcpus=payload.allocated_vcpus,
        allocated_ram_gb=payload.allocated_ram_gb,
        hourly_cost_usd=payload.hourly_cost_usd,
        sla_target_ms=payload.sla_target_ms,
        container_id=payload.container_id,
        status="RUNNING",
    )
    db.add(node)
    db.commit()
    db.refresh(node)
    return node


@router.delete("/nodes/{node_id}")
def delete_node(node_id: str, db: Session = Depends(get_db)):
    node = db.query(CloudNode).filter(CloudNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Cloud application not found")
    db.delete(node)
    db.commit()
    return {"status": "DELETED", "id": node_id}


@router.post("/ingest")
def ingest_external_metrics(payload: MetricIngestRequest, db: Session = Depends(get_db)):
    """
    Deployed Cloud Application Ingest Endpoint:
    Allows scripts running inside EC2 / cloud apps to push real CPU, RAM, Network, and response latency metrics.
    """
    node = db.query(CloudNode).filter(CloudNode.name == payload.node_name).first()
    if not node:
        node = CloudNode(
            name=payload.node_name,
            node_type=payload.node_type.upper(),
            provider=payload.provider.upper(),
            instance_type="aws-cloud-app",
            allocated_vcpus=payload.allocated_vcpus or 2,
            allocated_ram_gb=payload.allocated_ram_gb or 1.0,
            hourly_cost_usd=payload.hourly_cost_usd if payload.hourly_cost_usd is not None else 0.0104,
            sla_target_ms=payload.sla_target_ms or 250.0,
            status="RUNNING",
        )
        db.add(node)
        db.flush()

    watts = estimate_power_profile(node.allocated_vcpus, payload.cpu_percent)["estimated_watts"]

    m = TelemetryMetric(
        node_id=node.id,
        workload_level=payload.workload_level.upper(),
        cpu_percent=round(payload.cpu_percent, 2),
        ram_percent=round(payload.ram_percent, 2),
        network_mbps=round(payload.network_mbps, 2),
        execution_time_ms=round(payload.execution_time_ms, 2),
        energy_watts=watts,
        estimated_hourly_cost_usd=node.hourly_cost_usd,
        sla_violated=payload.execution_time_ms > node.sla_target_ms,
    )
    db.add(m)
    db.commit()
    alert = notify_if_telemetry_anomalous(
        db, node.name, m.cpu_percent, m.ram_percent, m.execution_time_ms, node.sla_target_ms, m.sla_violated
    )
    return {"status": "INGESTED", "node_id": node.id, "node_name": node.name, "metric_id": m.id, "alert_triggered": alert}


@router.post("/probe-website")
def probe_website_endpoint(payload: WebsiteProbeRequest, db: Session = Depends(get_db)):
    """
    Cloud Endpoint Probe:
    Measures real HTTP round-trip latency (ms), HTTP status code, payload throughput,
    and TLS certificate days remaining for a deployed cloud web application.
    """
    raw_url = payload.url.strip()
    if not raw_url.startswith(("http://", "https://")):
        raw_url = f"https://{raw_url}"
    parsed = urlparse(raw_url)
    if not parsed.netloc:
        raise HTTPException(status_code=400, detail="Valid http:// or https:// URL required")

    node_name = (payload.name or parsed.netloc).strip()
    t0 = time.perf_counter()
    try:
        resp = httpx.get(raw_url, follow_redirects=True, timeout=10.0)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to reach {raw_url}: {type(exc).__name__}")
    latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    payload_bytes = len(resp.content or b"")
    throughput_mbps = round((payload_bytes * 8.0) / (max(latency_ms / 1000.0, 0.001) * 1_000_000.0), 4)

    ssl_days_remaining: Optional[int] = None
    if parsed.scheme == "https" and parsed.hostname:
        try:
            ctx = ssl.create_default_context()
            with socket.create_connection((parsed.hostname, parsed.port or 443), timeout=5.0) as sock:
                with ctx.wrap_socket(sock, server_hostname=parsed.hostname) as ssock:
                    cert = ssock.getpeercert()
                    not_after = cert.get("notAfter")
                    if not_after:
                        exp_dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                        ssl_days_remaining = max(0, (exp_dt - datetime.now(timezone.utc)).days)
        except Exception:
            ssl_days_remaining = None

    aws_cfg = db.query(AWSConfig).filter(AWSConfig.id == "default").first()
    matched_aws = bool(
        aws_cfg
        and aws_cfg.ec2_ip_address
        and parsed.hostname
        and parsed.hostname.strip() == aws_cfg.ec2_ip_address.strip()
    )

    node = None
    if matched_aws and aws_cfg.ec2_instance_id:
        node = db.query(CloudNode).filter(CloudNode.container_id == aws_cfg.ec2_instance_id).first()
    if not node:
        node = db.query(CloudNode).filter(CloudNode.name == node_name).first()
    if not node:
        prov = (payload.provider or "AWS").strip().upper()
        default_tier = {"GCP": "e2-micro", "AZURE": "Standard_B1s"}.get(prov, "t3.micro")
        node = CloudNode(
            name=node_name,
            node_type="CLOUD_APP",
            provider=prov,
            region=parsed.hostname or f"{prov.lower()}-endpoint",
            instance_type=default_tier,
            allocated_vcpus=2,
            allocated_ram_gb=1.0,
            hourly_cost_usd=0.0104,
            sla_target_ms=payload.sla_target_ms,
            container_id=aws_cfg.ec2_instance_id if matched_aws else None,
            status="RUNNING",
        )
        db.add(node)
        db.flush()

    probe_cpu = 0.0
    probe_ram = 0.0
    if matched_aws and (aws_cfg.ssh_private_key_pem or "").strip():
        try:
            ssh_res = ssh_collect_ec2_telemetry(
                {
                    "ec2_ip_address": aws_cfg.ec2_ip_address,
                    "endpoint_url": aws_cfg.endpoint_url,
                    "ssh_username": aws_cfg.ssh_username,
                    "ssh_port": aws_cfg.ssh_port,
                    "ssh_private_key_pem": aws_cfg.ssh_private_key_pem,
                    "use_sudo_admin": aws_cfg.use_sudo_admin,
                },
                sample_seconds=0.8,
            )
            probe_cpu = float(ssh_res.get("cpu_percent") or 0.0)
            probe_ram = float(ssh_res.get("ram_percent") or 0.0)
        except Exception:
            pass

    m = TelemetryMetric(
        node_id=node.id,
        workload_level="HTTP_PROBE",
        cpu_percent=round(probe_cpu, 2),
        ram_percent=round(probe_ram, 2),
        network_mbps=throughput_mbps,
        execution_time_ms=latency_ms,
        energy_watts=estimate_power_profile(node.allocated_vcpus, probe_cpu)["estimated_watts"],
        estimated_hourly_cost_usd=node.hourly_cost_usd,
        sla_violated=(latency_ms > node.sla_target_ms) or (resp.status_code >= 500),
    )
    db.add(m)
    db.commit()
    return {
        "status": "PROBED",
        "source": "httpx_tls_probe",
        "node_id": node.id,
        "node_name": node.name,
        "url": raw_url,
        "http_status": resp.status_code,
        "latency_ms": latency_ms,
        "throughput_mbps": throughput_mbps,
        "payload_bytes": payload_bytes,
        "ssl_days_remaining": ssl_days_remaining,
        "sla_violated": m.sla_violated,
    }


@router.get("/metrics")
def get_metrics(node_id: Optional[str] = None, limit: int = Query(60, ge=1, le=500), db: Session = Depends(get_db)):
    q = db.query(TelemetryMetric)
    if node_id:
        q = q.filter(TelemetryMetric.node_id == node_id)
    rows = q.order_by(TelemetryMetric.recorded_at.desc()).limit(limit).all()
    rows.reverse()
    return rows


@router.delete("/reset")
def reset_all_data(db: Session = Depends(get_db)):
    """Clears cloud application telemetry & decisions so platform resets cleanly."""
    db.query(AllocationHistory).delete()
    db.query(OrchestratorDecision).delete()
    db.query(TelemetryMetric).delete()
    db.query(CloudNode).delete()
    db.query(AlertHistory).delete()
    db.commit()
    return {"status": "EMPTY_RESET_COMPLETE"}
