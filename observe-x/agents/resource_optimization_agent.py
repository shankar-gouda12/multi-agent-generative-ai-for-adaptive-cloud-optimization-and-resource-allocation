"""
Agent 3: Resource Optimization Agent
Responsibility: Recommend optimal compute & memory allocation (vCPUs, RAM, target cloud instance tier)
by combining real-time telemetry, workload predictions, and detected anomalies.
"""

from typing import Dict, Any
from agents.energy_metrics import estimate_power_profile
from agents.pricing_catalog import recommend_catalog_instance


class ResourceOptimizationAgent:
    AGENT_NAME = "Resource Optimization Agent"

    @classmethod
    def analyze(
        cls,
        node: Dict[str, Any],
        workload_report: Dict[str, Any],
        anomaly_report: Dict[str, Any],
    ) -> Dict[str, Any]:
        curr_vcpus = int(node.get("allocated_vcpus", 2))
        curr_ram = float(node.get("allocated_ram_gb", 1.0))
        curr_hourly = float(node.get("hourly_cost_usd", 0.0104))
        provider = str(node.get("provider", "AWS")).upper()
        instance_type = str(node.get("instance_type", "t3.micro"))

        cpu = float(anomaly_report.get("latest_cpu_pct", 0.0))
        ram = float(anomaly_report.get("latest_ram_pct", 0.0))
        pred_cpu = float(workload_report.get("predicted_cpu_next_pct", cpu))
        pred_exec_ms = float(workload_report.get("predicted_exec_next_ms", 0.0))
        sla_target_ms = float(node.get("sla_target_ms", 250.0))
        trend = str(workload_report.get("demand_trend", "STABLE_DEMAND"))
        risk = anomaly_report.get("violation_risk", "COMPLIANT")
        severity = anomaly_report.get("severity", "NORMAL")

        proactive_sla_risk = (pred_exec_ms > sla_target_ms) or (pred_cpu > 75.0 and trend == "INCREASING_DEMAND")

        # Note: HTTP endpoint / traffic probes record cpu=0 & ram=0 while measuring real latency
        has_host_cpu = any(k > 0.0 for k in (cpu, ram, pred_cpu))

        rules_triggered = []
        if cpu > 85.0 or pred_cpu > 85.0:
            rules_triggered.append("CPU utilization above 85% -> Scale up compute")
        if ram > 80.0:
            rules_triggered.append("Memory utilization above 80% -> Increase RAM capacity")
        if risk == "HIGH_VIOLATION_RISK" or severity == "CRITICAL":
            rules_triggered.append("SLA violation / anomaly detected -> Prioritize performance")
        if proactive_sla_risk and risk != "HIGH_VIOLATION_RISK":
            rules_triggered.append(f"Proactive SLA forecast ({pred_exec_ms}ms / {pred_cpu}% trend={trend}) -> Scale before breach")
        if has_host_cpu and cpu < 25.0 and pred_cpu < 30.0:
            rules_triggered.append("CPU utilization below 25% -> Eligible for rightsizing")

        target_catalog_tier = instance_type
        if cpu > 85.0 or pred_cpu > 85.0 or risk == "HIGH_VIOLATION_RISK" or proactive_sla_risk:
            action = "SCALE_UP"
            target_vcpus = min(64, curr_vcpus * 2)
            target_ram = min(256.0, round(curr_ram * 2 if ram > 75.0 else max(curr_ram * 1.5, 2.0), 1))
            cat = recommend_catalog_instance(provider, target_vcpus, target_ram) if provider in ("AWS", "GCP", "AZURE") else None
            if cat and (cat["vcpus"] > curr_vcpus or cat["ram_gb"] > curr_ram):
                target_hourly = cat["hourly_usd"]
                target_catalog_tier = cat["instance_type"]
                target_vcpus = cat["vcpus"]
                target_ram = cat["ram_gb"]
                reason = (
                    f"Overload or SLA breach ({cpu:.1f}% CPU / {anomaly_report.get('latest_exec_ms')}ms latency) -> "
                    f"scale up to {target_catalog_tier} ({target_vcpus} vCPU / {target_ram} GB)."
                )
            elif not cat and target_vcpus > curr_vcpus:
                target_hourly = round(curr_hourly * (target_vcpus / max(curr_vcpus, 1)), 4)
                reason = (
                    f"Overload or SLA breach ({cpu:.1f}% CPU / {anomaly_report.get('latest_exec_ms')}ms latency) -> "
                    f"scale up to {target_catalog_tier} ({target_vcpus} vCPU / {target_ram} GB)."
                )
            else:
                action = "MAINTAIN"
                target_vcpus = curr_vcpus
                target_ram = curr_ram
                target_hourly = curr_hourly
                reason = f"Already at maximum catalog tier ({instance_type}: {curr_vcpus} vCPU / {curr_ram} GB); maintaining capacity."
        elif ram > 80.0:
            action = "INCREASE_RAM"
            target_vcpus = curr_vcpus
            target_ram = min(256.0, round(curr_ram * 2.0, 1))
            cat = recommend_catalog_instance(provider, target_vcpus, target_ram) if provider in ("AWS", "GCP", "AZURE") else None
            if cat:
                target_hourly = cat["hourly_usd"]
                target_catalog_tier = cat["instance_type"]
                target_vcpus = cat["vcpus"]
                target_ram = cat["ram_gb"]
            else:
                target_hourly = round(curr_hourly * 1.25, 4)
            reason = f"Memory pressure ({ram:.1f}% > 80%) requires expanding RAM to {target_catalog_tier} ({target_ram} GB)."
        elif has_host_cpu and cpu < 25.0 and ram < 60.0 and curr_vcpus > 1 and pred_cpu < 35.0 and curr_hourly > 0.015:
            target_vcpus = max(1, curr_vcpus // 2)
            target_ram = max(1.0, round(curr_ram / 2.0, 1))
            cat = recommend_catalog_instance(provider, target_vcpus, target_ram) if provider in ("AWS", "GCP", "AZURE") else None
            if cat and cat["hourly_usd"] < curr_hourly:
                action = "SCALE_DOWN"
                target_hourly = cat["hourly_usd"]
                target_catalog_tier = cat["instance_type"]
                target_vcpus = cat["vcpus"]
                target_ram = cat["ram_gb"]
                reason = (
                    f"Low utilization (CPU {cpu:.1f}%, RAM {ram:.1f}%) allows rightsizing "
                    f"to {target_catalog_tier} ({target_vcpus} vCPU / {target_ram} GB)."
                )
            elif not cat and target_vcpus < curr_vcpus:
                action = "SCALE_DOWN"
                target_hourly = round(curr_hourly * (target_vcpus / max(curr_vcpus, 1)), 4)
                reason = (
                    f"Low utilization (CPU {cpu:.1f}%, RAM {ram:.1f}%) allows rightsizing "
                    f"to {target_catalog_tier} ({target_vcpus} vCPU / {target_ram} GB)."
                )
            else:
                action = "MAINTAIN"
                target_vcpus = curr_vcpus
                target_ram = curr_ram
                target_hourly = curr_hourly
                reason = f"Current {instance_type} (${curr_hourly:.4f}/hr) is already the lowest viable tier."
        else:
            action = "MAINTAIN"
            target_vcpus = curr_vcpus
            target_ram = curr_ram
            target_hourly = curr_hourly
            reason = f"Current {instance_type} capacity ({curr_vcpus} vCPU / {curr_ram} GB) matches active workload."

        power_curr = estimate_power_profile(curr_vcpus, cpu)
        power_target = estimate_power_profile(target_vcpus, cpu * (curr_vcpus / max(target_vcpus, 1)))

        return {
            "agent": cls.AGENT_NAME,
            "status": "ANALYZED",
            "recommended_action": action,
            "rules_triggered": rules_triggered or ["Operating within optimal capacity thresholds"],
            "current_vcpus": curr_vcpus,
            "target_vcpus": target_vcpus,
            "current_ram_gb": curr_ram,
            "target_ram_gb": target_ram,
            "current_instance_type": instance_type,
            "target_instance_type": target_catalog_tier,
            "current_hourly_cost_usd": round(curr_hourly, 4),
            "target_hourly_cost_usd": round(target_hourly, 4),
            "estimated_watts": power_curr["estimated_watts"],
            "target_estimated_watts": power_target["estimated_watts"],
            "daily_kwh": power_curr["daily_kwh"],
            "monthly_carbon_kg": power_curr["monthly_carbon_kg"],
            "energy_formula": power_curr["formula"],
            "summary": reason,
        }
