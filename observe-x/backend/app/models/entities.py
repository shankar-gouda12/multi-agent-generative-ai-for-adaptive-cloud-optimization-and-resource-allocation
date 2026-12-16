from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, JSON, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
import uuid
from app.db.session import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class CloudNode(Base):
    """Phase 1 & 5: Virtual Machines or Docker Containers monitored in the cloud environment."""
    __tablename__ = "cloud_nodes"

    id = Column(String, primary_key=True, default=generate_uuid)
    name = Column(String, nullable=False, unique=True, index=True)
    node_type = Column(String, default="VM")  # VM | CONTAINER
    provider = Column(String, default="AWS")  # AWS | GCP | AZURE | DOCKER | EXTERNAL
    region = Column(String, default="us-east-1")
    instance_type = Column(String, default="compute-medium")
    allocated_vcpus = Column(Integer, default=4)
    allocated_ram_gb = Column(Float, default=8.0)
    hourly_cost_usd = Column(Float, default=0.17)
    sla_target_ms = Column(Float, default=200.0)
    status = Column(String, default="RUNNING")  # RUNNING | SCALED | STOPPED
    container_id = Column(String, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    metrics = relationship("TelemetryMetric", back_populates="node", cascade="all, delete-orphan")
    decisions = relationship("OrchestratorDecision", back_populates="node", cascade="all, delete-orphan")
    allocations = relationship("AllocationHistory", back_populates="node", cascade="all, delete-orphan")


class TelemetryMetric(Base):
    """Phase 1: Collected CPU, RAM, Network, Execution-time, Cost, Energy, and SLA metrics."""
    __tablename__ = "telemetry_metrics"

    id = Column(String, primary_key=True, default=generate_uuid)
    node_id = Column(String, ForeignKey("cloud_nodes.id"), nullable=False, index=True)
    workload_level = Column(String, default="MEDIUM")  # LOW | MEDIUM | HIGH | EXTERNAL
    cpu_percent = Column(Float, nullable=False)
    ram_percent = Column(Float, nullable=False)
    network_mbps = Column(Float, nullable=False)
    execution_time_ms = Column(Float, nullable=False)
    energy_watts = Column(Float, default=0.0)
    estimated_hourly_cost_usd = Column(Float, default=0.0)
    sla_violated = Column(Boolean, default=False)
    recorded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)

    node = relationship("CloudNode", back_populates="metrics")


class OrchestratorDecision(Base):
    """Assessments from 4 specialist agents + Orchestrator coordination layer decision."""
    __tablename__ = "orchestrator_decisions"

    id = Column(String, primary_key=True, default=generate_uuid)
    node_id = Column(String, ForeignKey("cloud_nodes.id"), nullable=False, index=True)
    workload_summary = Column(JSON, default=dict)
    agent_reports = Column(JSON, default=dict)  # Outputs from all 4 specialist agents + provenance
    conflicts_resolved = Column(JSON, default=list)
    recommended_action = Column(String, nullable=False)  # SCALE_UP | SCALE_DOWN | INCREASE_RAM | OPTIMIZE_COST | MAINTAIN
    target_vcpus = Column(Integer, nullable=False)
    target_ram_gb = Column(Float, nullable=False)
    target_hourly_cost_usd = Column(Float, nullable=False)
    explanation = Column(Text, nullable=False)
    llm_provider = Column(String, default="rule_coordinator")
    llm_used = Column(Boolean, default=False)
    status = Column(String, default="PENDING")  # PENDING | APPLIED | REJECTED
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    node = relationship("CloudNode", back_populates="decisions")


class AllocationHistory(Base):
    """Phase 4 & 5: Validated adaptive resource allocation history & before/after comparisons."""
    __tablename__ = "allocation_history"

    id = Column(String, primary_key=True, default=generate_uuid)
    node_id = Column(String, ForeignKey("cloud_nodes.id"), nullable=False, index=True)
    decision_id = Column(String, nullable=True)
    action = Column(String, nullable=False)
    rule_triggered = Column(String, nullable=False)
    previous_vcpus = Column(Integer, nullable=False)
    new_vcpus = Column(Integer, nullable=False)
    previous_ram_gb = Column(Float, nullable=False)
    new_ram_gb = Column(Float, nullable=False)
    previous_hourly_cost = Column(Float, nullable=False)
    new_hourly_cost = Column(Float, nullable=False)
    before_metrics = Column(JSON, default=dict)
    after_metrics = Column(JSON, default=dict)
    applied_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    node = relationship("CloudNode", back_populates="allocations")


class LLMConfig(Base):
    """Phase 3: User-configured Generative AI API settings."""
    __tablename__ = "llm_configs"

    id = Column(String, primary_key=True, default="default")
    provider = Column(String, default="none")  # none | gemini | openai | ollama
    api_key = Column(String, default="")
    model_name = Column(String, default="gemini-2.0-flash")
    base_url = Column(String, default="")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AWSConfig(Base):
    """User-configured AWS IAM credentials, SSH key (with sudo privilege), and EC2 endpoint target."""
    __tablename__ = "aws_configs"

    id = Column(String, primary_key=True, default="default")
    aws_region = Column(String, default="us-east-1")
    aws_access_key_id = Column(String, default="")
    aws_secret_access_key = Column(String, default="")
    aws_session_token = Column(String, default="")
    use_default_profile = Column(Boolean, default=False)
    iam_role_arn = Column(String, default="")
    ec2_instance_id = Column(String, default="")
    ec2_ip_address = Column(String, default="")
    endpoint_url = Column(String, default="")
    ssh_username = Column(String, default="ubuntu")
    ssh_port = Column(Integer, default=22)
    ssh_private_key_pem = Column(Text, default="")
    use_sudo_admin = Column(Boolean, default=True)
    automation_enabled = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class MultiCloudConfig(Base):
    """User-configured GCP and Azure credentials, SSH admin keys, and VM endpoint targets."""
    __tablename__ = "multicloud_configs"

    provider = Column(String, primary_key=True)  # GCP | AZURE
    region_or_zone = Column(String, default="")
    account_scope_id = Column(String, default="")  # GCP Project ID | Azure Subscription ID
    resource_group = Column(String, default="")  # Azure Resource Group
    instance_name = Column(String, default="")
    instance_type = Column(String, default="")
    ip_address = Column(String, default="")
    endpoint_url = Column(String, default="")
    tenant_id = Column(String, default="")  # Azure Tenant ID
    client_id = Column(String, default="")  # Azure Client ID / Service Principal
    secret_credentials = Column(Text, default="")  # GCP Service Account JSON or Azure Client Secret
    ssh_username = Column(String, default="ubuntu")
    ssh_port = Column(Integer, default=22)
    ssh_private_key_pem = Column(Text, default="")
    use_sudo_admin = Column(Boolean, default=True)
    automation_enabled = Column(Boolean, default=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AlertConfig(Base):
    """Admin email notification settings (defaulting to oxyshankar@gmail.com)."""
    __tablename__ = "alert_configs"

    id = Column(String, primary_key=True, default="default")
    recipient_email = Column(String, default="oxyshankar@gmail.com")
    sender_email = Column(String, default="oxyshankar@gmail.com")
    smtp_host = Column(String, default="smtp.gmail.com")
    smtp_port = Column(Integer, default=465)
    smtp_password = Column(String, default="")
    enabled = Column(Boolean, default=True)
    alert_on_anomaly = Column(Boolean, default=True)
    alert_on_decision = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AlertHistory(Base):
    """Log of triggered email alerts for running agents or validating/applying scaling decisions."""
    __tablename__ = "alert_history"

    id = Column(String, primary_key=True, default=generate_uuid)
    node_name = Column(String, nullable=False)
    alert_type = Column(String, nullable=False)  # ANOMALY_RUN_AGENTS | DECISION_VALIDATE_APPLY | TEST_ALERT
    recipient_email = Column(String, nullable=False)
    subject = Column(String, nullable=False)
    body_preview = Column(Text, default="")
    delivery_status = Column(String, default="QUEUED_NO_SMTP")  # SENT | QUEUED_NO_SMTP | FAILED
    error_detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class MonitorConfig(Base):
    """Autonomous background monitoring & 4-agent analysis scheduler settings."""
    __tablename__ = "monitor_configs"

    id = Column(String, primary_key=True, default="default")
    enabled = Column(Boolean, default=False)
    interval_seconds = Column(Integer, default=30)
    auto_run_agents = Column(Boolean, default=True)
    cooldown_seconds = Column(Integer, default=180)
    total_cycles = Column(Integer, default=0)
    last_run_at = Column(DateTime, nullable=True)
    last_status = Column(String, default="IDLE")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
