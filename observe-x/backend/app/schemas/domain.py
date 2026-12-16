from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, Dict, Any, List


class CloudNodeCreate(BaseModel):
    name: str
    node_type: str = "VM"  # VM | CONTAINER
    provider: str = "AWS"
    region: str = "us-east-1"
    instance_type: str = "compute-medium"
    allocated_vcpus: int = 4
    allocated_ram_gb: float = 8.0
    hourly_cost_usd: float = 0.17
    sla_target_ms: float = 200.0
    container_id: Optional[str] = None


class SimulationRunRequest(BaseModel):
    node_id: Optional[str] = None  # If None, simulates across all existing nodes
    workload_level: str = "MEDIUM"  # LOW | MEDIUM | HIGH
    samples_count: int = 5


class MetricIngestRequest(BaseModel):
    node_name: str
    node_type: str = "EXTERNAL"
    provider: str = "EXTERNAL"
    workload_level: str = "EXTERNAL"
    cpu_percent: float
    ram_percent: float
    network_mbps: float
    execution_time_ms: float
    allocated_vcpus: Optional[int] = 4
    allocated_ram_gb: Optional[float] = 8.0
    hourly_cost_usd: Optional[float] = 0.17
    sla_target_ms: Optional[float] = 200.0


class OrchestratorRunRequest(BaseModel):
    node_id: str
    custom_input_note: Optional[str] = None


class AllocationActionRequest(BaseModel):
    decision_id: str
    action_mode: str = "APPLY"  # APPLY | REJECT


class WebsiteProbeRequest(BaseModel):
    url: str
    name: Optional[str] = None
    provider: str = "AWS"
    sla_target_ms: float = 400.0
    hourly_cost_usd: float = 0.02


class LLMConfigUpdate(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    provider: str  # none | gemini | groq | openrouter | openai | ollama
    api_key: str = ""
    model_name: str = "gemini-2.0-flash"
    base_url: str = ""


class AWSConfigUpdate(BaseModel):
    aws_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_session_token: str = ""
    use_default_profile: bool = False
    iam_role_arn: str = ""
    ec2_instance_id: str = ""
    ec2_ip_address: str = ""
    endpoint_url: str = ""
    ssh_username: str = "ubuntu"
    ssh_port: int = 22
    ssh_private_key_pem: str = ""
    use_sudo_admin: bool = True
    automation_enabled: bool = False


class AWSTrafficRequest(BaseModel):
    target_url: Optional[str] = None
    requests_count: int = Field(default=25, ge=1, le=500)
    concurrency: int = Field(default=5, ge=1, le=30)
    method: str = "GET"
    sla_target_ms: float = 300.0


class AWSIAMProvisionRequest(BaseModel):
    iam_user_name: str = "aethercloud-automation"
    policy_name: str = "AetherCloudAutomationPolicy"
    create_access_key: bool = False


class AWSEC2CommandRequest(BaseModel):
    action: str = "COLLECT"  # COLLECT | START | STOP | REBOOT | RESIZE | SSH_EXEC
    target_instance_type: Optional[str] = None
    ssh_command: Optional[str] = None


class MultiCloudConfigUpdate(BaseModel):
    region_or_zone: str = ""
    account_scope_id: str = ""
    resource_group: str = ""
    instance_name: str = ""
    instance_type: str = ""
    ip_address: str = ""
    endpoint_url: str = ""
    tenant_id: str = ""
    client_id: str = ""
    secret_credentials: str = ""
    ssh_username: str = "ubuntu"
    ssh_port: int = 22
    ssh_private_key_pem: str = ""
    use_sudo_admin: bool = True
    automation_enabled: bool = False


class AlertConfigUpdate(BaseModel):
    recipient_email: str = "oxyshankar@gmail.com"
    sender_email: str = "oxyshankar@gmail.com"
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 465
    smtp_password: str = ""
    enabled: bool = True
    alert_on_anomaly: bool = True
    alert_on_decision: bool = True


class MonitorConfigUpdate(BaseModel):
    enabled: bool = False
    interval_seconds: int = Field(default=30, ge=10, le=300)
    auto_run_agents: bool = True
    cooldown_seconds: int = Field(default=180, ge=30, le=3600)
