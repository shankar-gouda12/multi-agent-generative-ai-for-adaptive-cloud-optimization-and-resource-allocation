import os
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

_tests_dir = Path(__file__).resolve().parent
_root_dir = _tests_dir.parent
_backend_dir = _root_dir / "backend"
_test_db_path = _tests_dir / "test_suite.db"
if _test_db_path.exists():
    try:
        _test_db_path.unlink()
    except OSError:
        pass
os.environ["DATABASE_URL"] = f"sqlite:///{_test_db_path.as_posix()}"

for _p in [str(_root_dir), str(_backend_dir)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.main import app
from app.db.session import engine


@pytest.fixture
def client():
    with TestClient(app) as c:
        c.delete("/api/v1/cloud/reset")
        yield c
        c.delete("/api/v1/cloud/reset")


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_db():
    yield
    engine.dispose()
    if _test_db_path.exists():
        try:
            _test_db_path.unlink()
        except OSError:
            pass


def test_empty_startup_state(client):
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json()["status"] == "HEALTHY"

    nodes = client.get("/api/v1/cloud/nodes")
    assert nodes.status_code == 200
    assert nodes.json() == []

    summary = client.get("/api/v1/dashboard/summary")
    assert summary.status_code == 200
    assert summary.json()["is_empty"] is True
    assert summary.json()["nodes_count"] == 0
    assert summary.json()["metrics_count"] == 0

    acc = client.get("/api/v1/dashboard/accuracy")
    assert acc.status_code == 200
    assert acc.json()["has_data"] is False
    assert acc.json()["overall_credibility_pct"] == 0.0


def test_aws_cloud_app_orchestration_and_allocation_pipeline(client):
    # 1. Register AWS Free-Tier Cloud Application & push real high-load metrics via /ingest
    ing = client.post(
        "/api/v1/cloud/ingest",
        json={
            "node_name": "aws-prod-web-app",
            "node_type": "VM",
            "provider": "AWS",
            "cpu_percent": 91.5,
            "ram_percent": 84.0,
            "network_mbps": 145.0,
            "execution_time_ms": 340.0,
            "allocated_vcpus": 2,
            "allocated_ram_gb": 1.0,
            "hourly_cost_usd": 0.0104,
            "sla_target_ms": 200.0,
        },
    )
    assert ing.status_code == 200
    node_id = ing.json()["node_id"]

    # 2. Run 4 Specialist Agents coordinated by the Orchestrator layer
    orch_res = client.post("/api/v1/orchestrator/run", json={"node_id": node_id})
    assert orch_res.status_code == 200
    decision = orch_res.json()
    expected_agents = [
        "workload_prediction_agent",
        "anomaly_detection_agent",
        "resource_optimization_agent",
        "cost_optimization_agent",
    ]
    for ag in expected_agents + ["provenance"]:
        assert ag in decision["agent_reports"]
    # Strictly 4 specialist agents (Orchestrator is coordination layer only)
    agent_keys = [k for k in decision["agent_reports"].keys() if k.endswith("_agent")]
    assert len(agent_keys) == 4
    assert decision["agent_reports"]["anomaly_detection_agent"]["severity"] == "CRITICAL"
    assert "formula" in decision["agent_reports"]["cost_optimization_agent"]
    assert "energy_formula" in decision["agent_reports"]["resource_optimization_agent"]
    assert decision["recommended_action"] == "SCALE_UP"
    assert len(decision["conflicts_resolved"]) >= 1
    assert len(decision["explanation"]) > 20

    # 3. Validate & Apply Adaptive Resource Allocation
    alloc_res = client.post(
        "/api/v1/orchestrator/allocate",
        json={"decision_id": decision["id"], "action_mode": "APPLY"},
    )
    assert alloc_res.status_code == 200
    alloc_data = alloc_res.json()
    assert alloc_data["previous_vcpus"] == 2
    assert alloc_data["new_vcpus"] == 4
    assert alloc_data["after_metrics"]["cpu_percent"] < alloc_data["before_metrics"]["cpu_percent"]

    # 4. Accuracy & Credibility Dashboard verifies real percentages
    acc = client.get("/api/v1/dashboard/accuracy").json()
    assert acc["has_data"] is True
    assert acc["optimization_success_pct"] == 100.0
    assert acc["formula_grounding_pct"] == 100.0
    assert acc["forecast_accuracy_pct"] > 0.0
    assert acc["avg_cpu_relief_pct"] > 0.0
    assert "verified_billing_savings_usd" in acc
    assert "estimated_monthly_savings_usd" in acc
    assert acc["pricing_provenance"]["catalog_source"]
    assert len(acc["sla_breakdown_by_workload"]) >= 1
    assert len(acc["audit_rows"]) == 1
    assert acc["audit_rows"][0]["execution_mode"] == "SIMULATED"

    from ml.forecasting.models import WorkloadForecastingSuite

    spiky = [0.0, 0.5, 0.0, 52.0, 81.0, 0.0, 0.2, 0.0, 48.0, 79.0, 0.0, 0.4, 0.0, 55.0, 84.0, 0.0]
    ev = WorkloadForecastingSuite.evaluate_all_models(spiky, horizon_steps=3)
    assert ev["test_window_size"] == 4
    assert set(ev["models"].keys()) == {"Persistence", "MovingAverage", "LinearRegression", "RandomForest"}
    for m_info in ev["models"].values():
        assert 0.0 <= m_info["metrics"]["smape"] <= 100.0


def test_external_ingest_and_llm_config(client):
    ing = client.post(
        "/api/v1/cloud/ingest",
        json={
            "node_name": "aws-free-tier-api",
            "node_type": "CLOUD_APP",
            "provider": "AWS",
            "cpu_percent": 15.0,
            "ram_percent": 22.0,
            "network_mbps": 18.5,
            "execution_time_ms": 42.0,
            "hourly_cost_usd": 0.0104,
        },
    )
    assert ing.status_code == 200
    assert ing.json()["status"] == "INGESTED"

    # Verify LLM config read/update
    save_cfg = client.put(
        "/api/v1/orchestrator/llm-config",
        json={"provider": "none", "model_name": "openai/gpt-oss-20b", "api_key": "", "base_url": ""},
    )
    assert save_cfg.status_code == 200

    # Verify Prometheus /metrics includes ingested AWS app
    prom = client.get("/metrics")
    assert prom.status_code == 200
    assert "aethercloud_node_cpu_percent" in prom.text
    assert "aws-free-tier-api" in prom.text

    # Reset cleanly back to empty
    rst = client.delete("/api/v1/cloud/reset")
    assert rst.status_code == 200
    assert client.get("/api/v1/cloud/nodes").json() == []


def test_pricing_catalog_free_tier_and_endpoint_validation(client):
    cat = client.get("/api/v1/cloud/pricing-catalog")
    assert cat.status_code == 200
    instances = cat.json()["instances"]
    free_tier = [i for i in instances if i.get("provider") == "AWS" and i.get("free_tier_eligible")]
    assert any(i["instance_type"] in ("t2.micro", "t3.micro") for i in free_tier)

    # Invalid URL probe returns clean 400
    bad_probe = client.post("/api/v1/cloud/probe-website", json={"url": "http://"})
    assert bad_probe.status_code == 400


def test_aws_config_and_validation(client):
    init_cfg = client.get("/api/v1/aws/config")
    assert init_cfg.status_code == 200
    assert init_cfg.json()["has_aws_credentials"] is False
    assert "Statement" in init_cfg.json()["recommended_iam_policy"]

    upd = client.put(
        "/api/v1/aws/config",
        json={
            "aws_region": "ap-south-1",
            "aws_access_key_id": "AKIAEXAMPLEKEY123456",
            "aws_secret_access_key": "secret-example-value-1234",
            "ec2_instance_id": "i-0abc1234567890def",
            "ec2_ip_address": "13.232.10.5",
            "endpoint_url": "http://13.232.10.5:80",
            "ssh_username": "ubuntu",
            "ssh_port": 22,
            "ssh_private_key_pem": "-----BEGIN OPENSSH PRIVATE KEY-----\nTEST\n-----END OPENSSH PRIVATE KEY-----",
            "use_sudo_admin": True,
            "automation_enabled": True,
        },
    )
    assert upd.status_code == 200
    assert upd.json()["has_ssh_key"] is True

    get_after = client.get("/api/v1/aws/config").json()
    assert get_after["has_aws_credentials"] is True
    assert get_after["aws_access_key_masked"] == "AKIA...3456"
    assert get_after["has_ssh_key"] is True
    assert get_after["ec2_ip_address"] == "13.232.10.5"
    assert get_after["use_sudo_admin"] is True
    assert "ssh_private_key_pem" not in get_after

    bad_traffic = client.post("/api/v1/aws/traffic/send", json={"target_url": "http://", "requests_count": 2, "concurrency": 1})
    assert bad_traffic.status_code == 400

    from types import SimpleNamespace
    from app.services.aws_automation import replace_url_host, sync_ec2_public_ip

    assert replace_url_host("http://3.25.62.124:8000/heavy", "16.179.109.74") == "http://16.179.109.74:8000/heavy"
    dummy_cfg = SimpleNamespace(
        ec2_instance_id="i-0abc1234567890def",
        ec2_ip_address="3.25.62.124",
        endpoint_url="http://3.25.62.124:8000/heavy",
    )
    _, resolved, changed = sync_ec2_public_ip(
        dummy_cfg,
        {"ec2_ip_address": "3.25.62.124", "endpoint_url": "http://3.25.62.124:8000/heavy"},
        ec2_info={"public_ip": "16.179.109.74"},
        target_url="http://3.25.62.124:8000/heavy",
    )
    assert changed is True
    assert dummy_cfg.ec2_ip_address == "16.179.109.74"
    assert dummy_cfg.endpoint_url == "http://16.179.109.74:8000/heavy"
    assert resolved == "http://16.179.109.74:8000/heavy"


def test_gcp_and_azure_config_endpoints(client):
    for prov, scope_id, zone, sa_secret in [
        ("gcp", "my-gcp-project", "us-central1-a", '{"type":"service_account","client_email":"sa@proj.iam.gserviceaccount.com","private_key":"k"}'),
        ("azure", "sub-1234-5678", "eastus", "azure-client-secret-value-1234"),
    ]:
        g0 = client.get(f"/api/v1/providers/{prov}/config")
        assert g0.status_code == 200
        assert g0.json()["has_credentials"] is False

        put_res = client.put(
            f"/api/v1/providers/{prov}/config",
            json={
                "region_or_zone": zone,
                "account_scope_id": scope_id,
                "resource_group": "rg-app" if prov == "azure" else "",
                "instance_name": f"{prov}-web-01",
                "ip_address": "34.120.10.20",
                "tenant_id": "tenant-abc" if prov == "azure" else "",
                "client_id": "client-xyz" if prov == "azure" else "",
                "secret_credentials": sa_secret,
                "ssh_private_key_pem": "-----BEGIN OPENSSH PRIVATE KEY-----\nTEST\n-----END OPENSSH PRIVATE KEY-----",
                "use_sudo_admin": True,
            },
        )
        assert put_res.status_code == 200
        assert put_res.json()["has_ssh_key"] is True

        g1 = client.get(f"/api/v1/providers/{prov}/config").json()
        assert g1["has_credentials"] is True
        assert g1["has_ssh_key"] is True
        assert "secret_credentials" not in g1

        chk = client.post(f"/api/v1/providers/{prov}/test")
        assert chk.status_code == 200
        assert chk.json()["validated"] is True


def test_admin_email_alerts_for_anomaly_and_validate_apply(client):
    cfg = client.get("/api/v1/orchestrator/alert-config")
    assert cfg.status_code == 200
    assert cfg.json()["recipient_email"] == "oxyshankar@gmail.com"
    assert cfg.json()["enabled"] is True

    # Test alert dispatch logs cleanly even without SMTP password
    t_res = client.post("/api/v1/orchestrator/alert-test")
    assert t_res.status_code == 200
    assert t_res.json()["recipient_email"] == "oxyshankar@gmail.com"
    assert t_res.json()["alert_type"] == "TEST_ALERT"

    # High CPU telemetry triggers ANOMALY_RUN_AGENTS alert (first time) and skips spam within cooldown
    ing = client.post(
        "/api/v1/cloud/ingest",
        json={
            "node_name": "aws-alert-app",
            "node_type": "VM",
            "provider": "AWS",
            "cpu_percent": 94.0,
            "ram_percent": 65.0,
            "network_mbps": 120.0,
            "execution_time_ms": 280.0,
            "sla_target_ms": 200.0,
        },
    )
    assert ing.status_code == 200
    assert ing.json()["alert_triggered"]["alert_type"] == "ANOMALY_RUN_AGENTS"

    ing_dup = client.post(
        "/api/v1/cloud/ingest",
        json={
            "node_name": "aws-alert-app",
            "node_type": "VM",
            "provider": "AWS",
            "cpu_percent": 95.0,
            "ram_percent": 66.0,
            "network_mbps": 120.0,
            "execution_time_ms": 290.0,
            "sla_target_ms": 200.0,
        },
    )
    assert ing_dup.status_code == 200
    assert ing_dup.json()["alert_triggered"]["delivery_status"] == "COOLDOWN_SKIPPED"

    # Running orchestrator on overload triggers DECISION_VALIDATE_APPLY alert
    orch = client.post("/api/v1/orchestrator/run", json={"node_id": ing.json()["node_id"]})
    assert orch.status_code == 200
    hist = client.get("/api/v1/orchestrator/alert-config").json()["recent_alerts"]
    types = {a["alert_type"] for a in hist}
    assert "ANOMALY_RUN_AGENTS" in types
    assert "DECISION_VALIDATE_APPLY" in types


def test_autonomous_monitor_endpoints(client):
    st = client.get("/api/v1/aws/monitor/status")
    assert st.status_code == 200
    assert st.json()["enabled"] is False
    assert st.json()["interval_seconds"] == 30
    assert st.json()["auto_run_agents"] is False

    upd = client.put(
        "/api/v1/aws/monitor/config",
        json={"enabled": True, "interval_seconds": 15, "auto_run_agents": True, "cooldown_seconds": 120},
    )
    assert upd.status_code == 200
    assert upd.json()["enabled"] is True
    assert upd.json()["interval_seconds"] == 15

    # Disable cleanly after test check
    client.put("/api/v1/aws/monitor/config", json={"enabled": False, "interval_seconds": 30, "auto_run_agents": True})
