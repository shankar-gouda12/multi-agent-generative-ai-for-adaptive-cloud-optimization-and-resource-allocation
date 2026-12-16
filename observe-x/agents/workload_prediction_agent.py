"""
Agent 1: Workload Prediction Agent
Responsibility: Predict future CPU, RAM, and workload demand trajectories from actual monitoring history.
"""

from typing import Dict, Any, List
from ml.forecasting.models import WorkloadForecastingSuite


class WorkloadPredictionAgent:
    AGENT_NAME = "Workload Prediction Agent"

    @classmethod
    def analyze(cls, metrics_history: List[Dict[str, Any]], custom_note: str = "") -> Dict[str, Any]:
        cpu_series = [float(m["cpu_percent"]) for m in metrics_history]
        ram_series = [float(m["ram_percent"]) for m in metrics_history]
        net_series = [float(m.get("network_mbps", 0.0)) for m in metrics_history]
        exec_series = [float(m["execution_time_ms"]) for m in metrics_history]

        if not cpu_series:
            return {
                "agent": cls.AGENT_NAME,
                "status": "NO_DATA",
                "samples_analyzed": 0,
                "current_cpu_pct": 0.0,
                "predicted_cpu_next_pct": 0.0,
                "predicted_ram_next_pct": 0.0,
                "predicted_exec_next_ms": 0.0,
                "demand_trend": "UNKNOWN",
                "best_model": "N/A",
                "summary": "No monitoring telemetry recorded yet for this resource.",
            }

        eval_cpu = WorkloadForecastingSuite.evaluate_all_models(cpu_series, horizon_steps=3)
        best_model = eval_cpu["best_model"]
        forecast_cpu = eval_cpu["models"][best_model]["forecast"]
        next_cpu = float(forecast_cpu[-1]) if forecast_cpu else cpu_series[-1]

        recent_ram = ram_series[-1]
        prev_ram = sum(ram_series[:-1]) / max(len(ram_series[:-1]), 1) if len(ram_series) > 1 else recent_ram
        next_ram = round(max(0.0, min(100.0, recent_ram + (recent_ram - prev_ram) * 0.4)), 2)

        recent_exec = exec_series[-1]
        prev_exec = sum(exec_series[:-1]) / max(len(exec_series[:-1]), 1) if len(exec_series) > 1 else recent_exec
        next_exec = round(max(1.0, recent_exec + (recent_exec - prev_exec) * 0.35), 2)

        curr_cpu = cpu_series[-1]
        delta_cpu = next_cpu - curr_cpu
        delta_exec = next_exec - recent_exec

        if (
            delta_cpu > 5.0
            or delta_exec > 25.0
            or (len(cpu_series) >= 3 and cpu_series[-1] > cpu_series[-2] > cpu_series[-3])
            or (len(exec_series) >= 3 and exec_series[-1] > exec_series[-2] > exec_series[-3])
        ):
            trend = "INCREASING_DEMAND"
        elif delta_cpu < -5.0 and delta_exec <= 0.0:
            trend = "DECREASING_DEMAND"
        else:
            trend = "STABLE_DEMAND"

        if custom_note and ("increas" in custom_note.lower() or "spike" in custom_note.lower() or "traffic" in custom_note.lower()):
            trend = "INCREASING_DEMAND"
            next_cpu = round(min(100.0, max(next_cpu, curr_cpu + 6.0)), 2)

        return {
            "agent": cls.AGENT_NAME,
            "status": "ANALYZED",
            "samples_analyzed": len(cpu_series),
            "current_cpu_pct": round(curr_cpu, 2),
            "predicted_cpu_horizon": forecast_cpu,
            "predicted_cpu_next_pct": round(next_cpu, 2),
            "predicted_ram_next_pct": next_ram,
            "predicted_exec_next_ms": next_exec,
            "latest_network_mbps": round(net_series[-1], 3) if net_series else 0.0,
            "demand_trend": trend,
            "best_model": best_model,
            "validation_metrics": eval_cpu["models"][best_model]["metrics"],
            "all_models": eval_cpu["models"],
            "summary": (
                f"Forecast via {best_model} ({len(cpu_series)} samples): CPU {round(curr_cpu, 1)}% -> {round(next_cpu, 1)}%, "
                f"RAM -> {next_ram}%, Net {round(net_series[-1], 2) if net_series else 0.0} Mbps, Latency -> {next_exec}ms ({trend.replace('_', ' ').title()})."
            ),
        }
