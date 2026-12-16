"""
Agent 2: Anomaly Detection Agent
Responsibility: Detect real-time threshold breaches, SLA violations, and statistical Z-score spikes
across actual CPU, RAM, network, and response-latency monitoring data.
"""

import math
from typing import Dict, Any, List


def _mean_std(values: List[float]) -> tuple[float, float]:
    if not values:
        return 0.0, 0.0
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    return mean, math.sqrt(variance)


class AnomalyDetectionAgent:
    AGENT_NAME = "Anomaly Detection Agent"

    @classmethod
    def analyze(cls, node: Dict[str, Any], metrics_history: List[Dict[str, Any]]) -> Dict[str, Any]:
        sla_target_ms = float(node.get("sla_target_ms", 200.0))

        if not metrics_history:
            return {
                "agent": cls.AGENT_NAME,
                "status": "NO_DATA",
                "severity": "UNKNOWN",
                "anomalies": [],
                "sla_target_ms": sla_target_ms,
                "latest_cpu_pct": 0.0,
                "latest_ram_pct": 0.0,
                "latest_network_mbps": 0.0,
                "latest_exec_ms": 0.0,
                "compliance_pct": 100.0,
                "violation_risk": "UNKNOWN",
                "z_score_cpu": 0.0,
                "z_score_latency": 0.0,
                "summary": "Awaiting live monitoring data to run anomaly and SLA checks.",
            }

        cpu_vals = [float(m["cpu_percent"]) for m in metrics_history]
        ram_vals = [float(m["ram_percent"]) for m in metrics_history]
        net_vals = [float(m["network_mbps"]) for m in metrics_history]
        exec_vals = [float(m["execution_time_ms"]) for m in metrics_history]

        latest_cpu = cpu_vals[-1]
        latest_ram = ram_vals[-1]
        latest_net = net_vals[-1]
        latest_ms = exec_vals[-1]

        # If a passive monitor tick (0% idle) ran right after an EC2_TRAFFIC_LOAD burst
        # before the operator clicked Run AI Orchestrator (or Validate & Apply), retain the
        # active burst metrics since the last POST_ALLOCATION.
        latest_wl = str(metrics_history[-1].get("workload_level") or "")
        if latest_wl in ("AWS_AUTO_MONITOR", "AWS_EC2_LIVE") and latest_cpu < 5.0:
            recent_window = metrics_history[-4:]
            last_post_idx = max(
                (i for i, m in enumerate(recent_window) if m.get("workload_level") == "POST_ALLOCATION"),
                default=-1,
            )
            bursts = [
                m
                for m in recent_window[last_post_idx + 1 :]
                if m.get("workload_level") == "EC2_TRAFFIC_LOAD" and float(m.get("cpu_percent", 0.0)) > latest_cpu
            ]
            if bursts:
                peak_burst = max(bursts, key=lambda m: float(m.get("cpu_percent", 0.0)))
                latest_cpu = float(peak_burst["cpu_percent"])
                latest_ram = max(latest_ram, float(peak_burst.get("ram_percent", latest_ram)))
                latest_net = max(latest_net, float(peak_burst.get("network_mbps", latest_net)))
                latest_ms = max(latest_ms, float(peak_burst.get("execution_time_ms", latest_ms)))

        avg_cpu = round(sum(cpu_vals) / len(cpu_vals), 2)
        avg_ram = round(sum(ram_vals) / len(ram_vals), 2)
        avg_ms = round(sum(exec_vals) / len(exec_vals), 2)

        violations = sum(1 for t in exec_vals if t > sla_target_ms)
        compliance_pct = round(((len(exec_vals) - violations) / len(exec_vals)) * 100.0, 2)

        # Statistical Z-score against prior baseline when history >= 3
        z_cpu = 0.0
        z_exec = 0.0
        if len(cpu_vals) >= 3:
            b_cpu_mean, b_cpu_std = _mean_std(cpu_vals[:-1])
            if b_cpu_std > 1e-3:
                z_cpu = round((latest_cpu - b_cpu_mean) / b_cpu_std, 2)
            b_ms_mean, b_ms_std = _mean_std(exec_vals[:-1])
            if b_ms_std > 1e-3:
                z_exec = round((latest_ms - b_ms_mean) / b_ms_std, 2)

        anomalies: List[str] = []
        severity = "NORMAL"

        if latest_cpu > 85.0:
            anomalies.append(f"CPU overload ({latest_cpu:.1f}% > 85% threshold)")
            severity = "CRITICAL"
        if latest_ram > 80.0:
            anomalies.append(f"Memory pressure ({latest_ram:.1f}% > 80% threshold)")
            severity = "CRITICAL"
        if latest_ms > sla_target_ms:
            anomalies.append(f"SLA latency breach ({latest_ms:.1f}ms > {sla_target_ms:.0f}ms ceiling)")
            severity = "CRITICAL"
        if latest_net > 800.0:
            anomalies.append(f"Network saturation ({latest_net:.1f} Mbps > 800 Mbps)")
            if severity == "NORMAL":
                severity = "WARNING"

        if z_cpu >= 2.0 and latest_cpu > 50.0:
            anomalies.append(f"Statistical CPU spike (Z={z_cpu})")
            if severity == "NORMAL":
                severity = "WARNING"
        if z_exec >= 2.0 and latest_ms > sla_target_ms * 0.6:
            anomalies.append(f"Statistical latency spike (Z={z_exec})")
            if severity == "NORMAL":
                severity = "WARNING"

        if latest_ms > sla_target_ms or latest_cpu > 85.0:
            risk = "HIGH_VIOLATION_RISK"
        elif latest_ms > sla_target_ms * 0.75 or severity == "WARNING":
            risk = "MODERATE_RISK"
        else:
            risk = "COMPLIANT"

        if anomalies:
            summary = (
                f"[{severity}] Detected {len(anomalies)} anomaly(ies): {'; '.join(anomalies)}. "
                f"SLA compliance: {compliance_pct}% (latest {latest_ms:.1f}ms / {sla_target_ms:.0f}ms)."
            )
        else:
            summary = (
                f"[NORMAL] Zero anomalies across {len(metrics_history)} sample(s). "
                f"CPU {latest_cpu:.1f}%, RAM {latest_ram:.1f}%, Latency {latest_ms:.1f}ms ({compliance_pct}% SLA compliant)."
            )

        component_analysis = {
            "cpu": {
                "value_pct": round(latest_cpu, 2),
                "avg_pct": avg_cpu,
                "status": "CRITICAL" if latest_cpu > 85.0 else ("WARNING" if latest_cpu > 65.0 else "NORMAL"),
            },
            "ram": {
                "value_pct": round(latest_ram, 2),
                "avg_pct": avg_ram,
                "status": "CRITICAL" if latest_ram > 80.0 else ("WARNING" if latest_ram > 65.0 else "NORMAL"),
            },
            "network": {
                "value_mbps": round(latest_net, 3),
                "status": "WARNING" if latest_net > 800.0 else "NORMAL",
            },
            "latency_sla": {
                "value_ms": round(latest_ms, 2),
                "sla_target_ms": sla_target_ms,
                "compliance_pct": compliance_pct,
                "status": "CRITICAL" if latest_ms > sla_target_ms else ("WARNING" if latest_ms > sla_target_ms * 0.75 else "NORMAL"),
            },
        }

        return {
            "agent": cls.AGENT_NAME,
            "status": "ANALYZED",
            "severity": severity,
            "anomalies": anomalies,
            "anomalies_count": len(anomalies),
            "sla_target_ms": sla_target_ms,
            "latest_cpu_pct": round(latest_cpu, 2),
            "latest_ram_pct": round(latest_ram, 2),
            "latest_network_mbps": round(latest_net, 2),
            "latest_exec_ms": round(latest_ms, 2),
            "avg_cpu_pct": avg_cpu,
            "avg_ram_pct": avg_ram,
            "avg_exec_ms": avg_ms,
            "violations_count": violations,
            "compliance_pct": compliance_pct,
            "violation_risk": risk,
            "z_score_cpu": z_cpu,
            "z_score_latency": z_exec,
            "component_analysis": component_analysis,
            "summary": summary,
        }
