"""
Verified Public On-Demand Cloud Instance Pricing Catalog (US-East / Linux On-Demand Reference).
Includes explicit AWS Free Tier metadata (750 hrs/mo eligible for t2.micro / t3.micro).
Used for deterministic, zero-hallucination cost calculation (hourly_usd * 730 hours/month).
"""

from typing import Dict, Any, List, Optional

HOURS_PER_MONTH = 730.0
AWS_FREE_TIER_HOURS = 750.0

PUBLIC_INSTANCE_CATALOG: List[Dict[str, Any]] = [
    # AWS EC2 (Free Tier + Scale-up tiers)
    {"provider": "AWS", "instance_type": "t2.micro", "vcpus": 1, "ram_gb": 1.0, "hourly_usd": 0.0116, "family": "burstable", "free_tier_eligible": True},
    {"provider": "AWS", "instance_type": "t3.micro", "vcpus": 2, "ram_gb": 1.0, "hourly_usd": 0.0104, "family": "burstable", "free_tier_eligible": True},
    {"provider": "AWS", "instance_type": "t3.small", "vcpus": 2, "ram_gb": 2.0, "hourly_usd": 0.0208, "family": "burstable", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "t3.medium", "vcpus": 2, "ram_gb": 4.0, "hourly_usd": 0.0416, "family": "burstable", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "t3.large", "vcpus": 2, "ram_gb": 8.0, "hourly_usd": 0.0832, "family": "burstable", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "c5.large", "vcpus": 2, "ram_gb": 4.0, "hourly_usd": 0.0850, "family": "compute", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "m5.large", "vcpus": 2, "ram_gb": 8.0, "hourly_usd": 0.0960, "family": "general", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "c5.xlarge", "vcpus": 4, "ram_gb": 8.0, "hourly_usd": 0.1700, "family": "compute", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "m5.xlarge", "vcpus": 4, "ram_gb": 16.0, "hourly_usd": 0.1920, "family": "general", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "c5.2xlarge", "vcpus": 8, "ram_gb": 16.0, "hourly_usd": 0.3400, "family": "compute", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "m5.2xlarge", "vcpus": 8, "ram_gb": 32.0, "hourly_usd": 0.3840, "family": "general", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "c5.4xlarge", "vcpus": 16, "ram_gb": 32.0, "hourly_usd": 0.6800, "family": "compute", "free_tier_eligible": False},
    {"provider": "AWS", "instance_type": "m5.4xlarge", "vcpus": 16, "ram_gb": 64.0, "hourly_usd": 0.7680, "family": "general", "free_tier_eligible": False},
    # GCP & Azure (kept for future multi-cloud expansion)
    {"provider": "GCP", "instance_type": "e2-micro", "vcpus": 2, "ram_gb": 1.0, "hourly_usd": 0.0084, "family": "shared", "free_tier_eligible": True},
    {"provider": "GCP", "instance_type": "e2-small", "vcpus": 2, "ram_gb": 2.0, "hourly_usd": 0.0168, "family": "shared", "free_tier_eligible": False},
    {"provider": "GCP", "instance_type": "e2-medium", "vcpus": 2, "ram_gb": 4.0, "hourly_usd": 0.0335, "family": "shared", "free_tier_eligible": False},
    {"provider": "GCP", "instance_type": "e2-standard-2", "vcpus": 2, "ram_gb": 8.0, "hourly_usd": 0.0670, "family": "general", "free_tier_eligible": False},
    {"provider": "GCP", "instance_type": "e2-standard-4", "vcpus": 4, "ram_gb": 16.0, "hourly_usd": 0.1340, "family": "general", "free_tier_eligible": False},
    {"provider": "AZURE", "instance_type": "Standard_B1s", "vcpus": 1, "ram_gb": 1.0, "hourly_usd": 0.0104, "family": "burstable", "free_tier_eligible": True},
    {"provider": "AZURE", "instance_type": "Standard_B2s", "vcpus": 2, "ram_gb": 4.0, "hourly_usd": 0.0416, "family": "burstable", "free_tier_eligible": False},
    {"provider": "AZURE", "instance_type": "Standard_D2s_v5", "vcpus": 2, "ram_gb": 8.0, "hourly_usd": 0.0960, "family": "general", "free_tier_eligible": False},
]


def find_catalog_entry(provider: str, instance_type: str) -> Optional[Dict[str, Any]]:
    p = (provider or "").strip().upper()
    inst = (instance_type or "").strip()
    for row in PUBLIC_INSTANCE_CATALOG:
        if row["instance_type"].lower() == inst.lower() and (not p or row["provider"] == p):
            return row
    return None


def recommend_catalog_instance(
    provider: str,
    target_vcpus: int,
    target_ram_gb: float,
) -> Optional[Dict[str, Any]]:
    """Find the lowest-cost public instance tier matching target vCPUs and RAM."""
    p = (provider or "AWS").strip().upper()
    candidates = [r for r in PUBLIC_INSTANCE_CATALOG if r["provider"] == p]
    if not candidates:
        candidates = [r for r in PUBLIC_INSTANCE_CATALOG if r["provider"] == "AWS"]

    viable = [
        r for r in candidates
        if r["vcpus"] >= target_vcpus and r["ram_gb"] >= target_ram_gb
    ]
    if viable:
        return min(viable, key=lambda r: r["hourly_usd"])

    return min(
        candidates,
        key=lambda r: (abs(r["vcpus"] - target_vcpus), abs(r["ram_gb"] - target_ram_gb), r["hourly_usd"]),
    )
