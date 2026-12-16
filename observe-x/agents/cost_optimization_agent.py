"""
Agent 4: Cost Optimization Agent
Responsibility: Calculate current & proposed cloud spend grounded in verified AWS/GCP/Azure
public pricing catalogs, AWS Free Tier limits (750 hrs/mo), and deterministic savings math.
"""

from typing import Dict, Any
from agents.pricing_catalog import HOURS_PER_MONTH, find_catalog_entry, recommend_catalog_instance


class CostOptimizationAgent:
    AGENT_NAME = "Cost Optimization Agent"
    HOURS_PER_MONTH = HOURS_PER_MONTH

    @classmethod
    def analyze(
        cls,
        node: Dict[str, Any],
        anomaly_report: Dict[str, Any],
        resource_report: Dict[str, Any],
    ) -> Dict[str, Any]:
        provider = str(node.get("provider", "AWS")).upper()
        instance_type = str(node.get("instance_type", "t3.micro"))
        catalog_hit = find_catalog_entry(provider, instance_type)
        is_free_tier = bool(catalog_hit.get("free_tier_eligible", False)) if catalog_hit else False

        hourly = float(node.get("hourly_cost_usd", catalog_hit["hourly_usd"] if catalog_hit else 0.0104))
        monthly = round(hourly * cls.HOURS_PER_MONTH, 2)

        target_tier = str(resource_report.get("target_instance_type") or instance_type)
        target_hourly = float(resource_report.get("target_hourly_cost_usd", hourly))
        target_monthly = round(target_hourly * cls.HOURS_PER_MONTH, 2)

        cpu_pct = float(anomaly_report.get("latest_cpu_pct", 0.0))
        ram_pct = float(anomaly_report.get("latest_ram_pct", 0.0))
        action = str(resource_report.get("recommended_action", "MAINTAIN"))

        free_tier_note = " | AWS Free Tier eligible (750 hrs/mo -> $0 within allowance)" if is_free_tier else ""
        cost_source = (
            f"Public Catalog ({catalog_hit['provider']} {catalog_hit['instance_type']} @ ${catalog_hit['hourly_usd']:.4f}/hr{free_tier_note})"
            if catalog_hit
            else f"Cloud Node Hourly Rate (${hourly:.4f}/hr)"
        )
        formula = f"monthly_usd = ${hourly:.4f}/hr * 730 hrs/mo = ${monthly}"

        utilization_ratio = max(cpu_pct, ram_pct) / 100.0
        wasted_monthly_usd = (
            round(monthly * max(0.0, 1.0 - utilization_ratio - 0.2), 2)
            if (cpu_pct > 0.0 and cpu_pct < 25.0 and not is_free_tier)
            else 0.0
        )

        monthly_delta = round(target_monthly - monthly, 2)
        if action in ("SCALE_DOWN", "OPTIMIZE_COST"):
            cost_stance = "SAVINGS_OPPORTUNITY"
            potential_monthly_savings = round(max(0.0, monthly - target_monthly), 2)
            summary = (
                f"Moving from {instance_type} (${monthly}/mo) to {target_tier} (${target_monthly}/mo) "
                f"saves ${potential_monthly_savings}/mo."
            )
        elif action in ("SCALE_UP", "INCREASE_RAM"):
            cost_stance = "PERFORMANCE_INVESTMENT"
            potential_monthly_savings = 0.0
            free_tier_warn = " (exceeds AWS Free Tier)" if is_free_tier else ""
            summary = (
                f"Scaling to {target_tier} adds +${max(0.0, monthly_delta)}/mo "
                f"(${monthly}/mo -> ${target_monthly}/mo{free_tier_warn}) to resolve overload/SLA risk."
            )
        elif is_free_tier:
            cost_stance = "FREE_TIER_OPTIMAL"
            potential_monthly_savings = 0.0
            summary = (
                f"Optimal on AWS Free Tier {instance_type} ($0/mo inside 750h quota; "
                f"${monthly}/mo standard on-demand rate)."
            )
        else:
            cheaper = recommend_catalog_instance(provider, int(node.get("allocated_vcpus", 2)), float(node.get("allocated_ram_gb", 1.0)))
            cheaper_savings = round(max(0.0, (hourly - cheaper["hourly_usd"]) * cls.HOURS_PER_MONTH), 2) if cheaper else 0.0
            if cheaper_savings >= 2.0 and cpu_pct < 50.0:
                cost_stance = "OPTIMIZABLE_TIER"
                potential_monthly_savings = cheaper_savings
                summary = (
                    f"Current tier ${hourly:.4f}/hr (${monthly}/mo); switching to {cheaper['instance_type']} "
                    f"could save ${cheaper_savings}/mo."
                )
            else:
                cost_stance = "COST_JUSTIFIED"
                potential_monthly_savings = 0.0
                summary = f"Current spend ${hourly:.4f}/hr (${monthly}/mo) aligns with observed workload."

        return {
            "agent": cls.AGENT_NAME,
            "status": "ANALYZED",
            "free_tier_eligible": is_free_tier,
            "current_hourly_usd": round(hourly, 4),
            "current_monthly_usd": monthly,
            "target_hourly_usd": round(target_hourly, 4),
            "target_monthly_usd": target_monthly,
            "monthly_delta_usd": monthly_delta,
            "wasted_monthly_usd": wasted_monthly_usd,
            "potential_monthly_savings_usd": potential_monthly_savings,
            "recommended_catalog_tier": target_tier,
            "cost_source": cost_source,
            "formula": formula,
            "cost_stance": cost_stance,
            "summary": summary,
        }
