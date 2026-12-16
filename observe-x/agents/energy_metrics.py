"""
Shared analytical power & carbon estimation helpers for telemetry metrics and resource plans.
(Metric utility module; not a separate AI agent.)
"""

from typing import Dict

BASE_WATTS_PER_VCPU = 12.0
DYNAMIC_WATTS_PER_VCPU = 22.0
CARBON_KG_PER_KWH = 0.42


def estimate_power_profile(vcpus: int, cpu_percent: float) -> Dict[str, float]:
    idle_w = max(1, vcpus) * BASE_WATTS_PER_VCPU
    dyn_w = max(1, vcpus) * DYNAMIC_WATTS_PER_VCPU * (max(0.0, min(100.0, cpu_percent)) / 100.0)
    watts = round(idle_w + dyn_w, 2)
    daily_kwh = round((watts * 24.0) / 1000.0, 3)
    monthly_kwh = round(daily_kwh * 30.0, 2)
    monthly_carbon_kg = round(monthly_kwh * CARBON_KG_PER_KWH, 2)
    return {
        "estimated_watts": watts,
        "daily_kwh": daily_kwh,
        "monthly_kwh": monthly_kwh,
        "monthly_carbon_kg": monthly_carbon_kg,
        "formula": (
            f"watts = {max(1, vcpus)} * (12W_base + 22W_dyn * {round(cpu_percent, 1)}%) = {watts}W; "
            f"CO2 = {monthly_kwh} kWh/mo * 0.42 kg/kWh = {monthly_carbon_kg} kg/mo"
        ),
    }
