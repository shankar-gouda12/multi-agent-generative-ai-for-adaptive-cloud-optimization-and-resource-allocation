from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.entities import CloudNode, TelemetryMetric, OrchestratorDecision, AllocationHistory

router = APIRouter(prefix="/dashboard", tags=["Overview & Accuracy Audit"])


@router.get("/summary")
def get_dashboard_summary(db: Session = Depends(get_db)):
    """
    Phase 6 Dashboard Aggregation:
    Returns CPU/RAM utilization, workload predictions, agent recommendations, allocation history,
    estimated cloud cost, energy consumption estimates, and SLA performance.
    Returns clean zeros/empty arrays when DB is empty!
    """
    nodes = db.query(CloudNode).all()
    metrics = db.query(TelemetryMetric).order_by(TelemetryMetric.recorded_at.desc()).limit(100).all()
    decisions = db.query(OrchestratorDecision).order_by(OrchestratorDecision.created_at.desc()).all()
    allocations = db.query(AllocationHistory).order_by(AllocationHistory.applied_at.desc()).all()

    if not nodes and not metrics:
        return {
            "is_empty": True,
            "nodes_count": 0,
            "metrics_count": 0,
            "avg_cpu_percent": 0.0,
            "avg_ram_percent": 0.0,
            "avg_network_mbps": 0.0,
            "avg_execution_time_ms": 0.0,
            "estimated_monthly_cost_usd": 0.0,
            "estimated_energy_watts": 0.0,
            "estimated_daily_kwh": 0.0,
            "sla_compliance_percent": 100.0,
            "pending_recommendations_count": 0,
            "applied_allocations_count": 0,
            "recent_timeseries": [],
            "latest_predictions": [],
        }

    # Latest reading per node for accurate current cost/energy
    latest_per_node = []
    for n in nodes:
        lm = (
            db.query(TelemetryMetric)
            .filter(TelemetryMetric.node_id == n.id)
            .order_by(TelemetryMetric.recorded_at.desc())
            .first()
        )
        if lm:
            latest_per_node.append(lm)

    avg_cpu = round(sum(m.cpu_percent for m in latest_per_node) / len(latest_per_node), 1) if latest_per_node else 0.0
    avg_ram = round(sum(m.ram_percent for m in latest_per_node) / len(latest_per_node), 1) if latest_per_node else 0.0
    avg_net = round(sum(m.network_mbps for m in latest_per_node) / len(latest_per_node), 1) if latest_per_node else 0.0
    avg_exec = round(sum(m.execution_time_ms for m in latest_per_node) / len(latest_per_node), 1) if latest_per_node else 0.0

    total_hourly = sum(n.hourly_cost_usd for n in nodes)
    est_monthly_cost = round(total_hourly * 730.0, 2)
    total_watts = round(sum(m.energy_watts for m in latest_per_node), 2)
    daily_kwh = round((total_watts * 24.0) / 1000.0, 3)

    sla_ok = sum(1 for m in metrics if not m.sla_violated)
    sla_compliance = round((sla_ok / len(metrics)) * 100.0, 1) if metrics else 100.0

    timeseries = [
        {
            "timestamp": m.recorded_at.isoformat(),
            "cpu": m.cpu_percent,
            "ram": m.ram_percent,
            "network": m.network_mbps,
            "latency": m.execution_time_ms,
            "watts": m.energy_watts,
            "workload_level": m.workload_level,
        }
        for m in reversed(metrics[:30])
    ]

    latest_predictions = [
        {
            "node_name": (db.query(CloudNode).filter(CloudNode.id == d.node_id).first() or type("X", (), {"name": d.node_id})).name,
            "predicted_cpu_next_pct": d.workload_summary.get("predicted_cpu_next_pct", 0.0),
            "demand_trend": d.workload_summary.get("demand_trend", "STABLE"),
            "recommended_action": d.recommended_action,
            "status": d.status,
        }
        for d in decisions[:5]
    ]

    return {
        "is_empty": False,
        "nodes_count": len(nodes),
        "metrics_count": len(metrics),
        "avg_cpu_percent": avg_cpu,
        "avg_ram_percent": avg_ram,
        "avg_network_mbps": avg_net,
        "avg_execution_time_ms": avg_exec,
        "estimated_monthly_cost_usd": est_monthly_cost,
        "estimated_energy_watts": total_watts,
        "estimated_daily_kwh": daily_kwh,
        "sla_compliance_percent": sla_compliance,
        "pending_recommendations_count": sum(1 for d in decisions if d.status == "PENDING"),
        "applied_allocations_count": len(allocations),
        "recent_timeseries": timeseries,
        "latest_predictions": latest_predictions,
    }


@router.get("/accuracy")
def get_accuracy_audit(db: Session = Depends(get_db)):
    """
    Computes empirical platform optimization credibility and accuracy percentages
    strictly from stored ML backtest errors, Before-vs-After allocation outcomes,
    SLA protection rates, and deterministic pricing-formula provenance.
    """
    decisions = db.query(OrchestratorDecision).order_by(OrchestratorDecision.created_at.desc()).all()
    allocations = db.query(AllocationHistory).order_by(AllocationHistory.applied_at.desc()).all()
    metrics = db.query(TelemetryMetric).all()
    nodes_map = {n.id: n for n in db.query(CloudNode).all()}

    if not decisions and not allocations and not metrics:
        return {
            "has_data": False,
            "decisions_count": 0,
            "allocations_count": 0,
            "overall_credibility_pct": 0.0,
            "forecast_accuracy_pct": 0.0,
            "optimization_success_pct": 0.0,
            "sla_protection_pct": 0.0,
            "formula_grounding_pct": 0.0,
            "avg_cpu_relief_pct": 0.0,
            "avg_latency_reduction_pct": 0.0,
            "verified_monthly_savings_usd": 0.0,
            "verified_billing_savings_usd": 0.0,
            "estimated_monthly_savings_usd": 0.0,
            "model_breakdown": [],
            "sla_breakdown_by_workload": [],
            "sla_before_after": {"before_violations": 0, "after_violations": 0, "resolved_violations": 0, "total_evaluated": 0},
            "pricing_provenance": None,
            "audit_rows": [],
        }

    # 1. Workload Prediction Accuracy from identical 80/20 walk-forward backtest across ALL models
    forecast_scores = []
    model_stats: dict[str, dict] = {}
    grounded_count = 0

    for d in decisions:
        reports = d.agent_reports or {}
        wp = reports.get("workload_prediction_agent") or reports.get("workload_agent") or {}
        cost_rep = reports.get("cost_optimization_agent") or reports.get("cost_agent") or {}
        if cost_rep.get("formula") and cost_rep.get("cost_source"):
            grounded_count += 1

        def _model_acc(m_val: dict) -> float:
            if "mae" in m_val:
                return round(max(0.0, min(100.0, 100.0 - float(m_val["mae"]))), 2)
            if "smape" in m_val:
                return round(max(0.0, min(100.0, 100.0 - float(m_val["smape"]))), 2)
            return 0.0

        best_mdl = wp.get("best_model")
        best_val = wp.get("validation_metrics") or {}
        if best_mdl and best_mdl != "N/A" and best_val:
            best_acc = _model_acc(best_val)
            forecast_scores.append(best_acc)

        all_models = wp.get("all_models") or {}
        if all_models:
            for m_name, m_data in all_models.items():
                m_val = (m_data or {}).get("metrics") or {}
                if not m_val:
                    continue
                acc = _model_acc(m_val)
                bucket = model_stats.setdefault(
                    m_name,
                    {"model": m_name, "runs": 0, "wins": 0, "accs": [], "maes": [], "rmses": [], "wapes": []},
                )
                bucket["runs"] += 1
                if m_name == best_mdl:
                    bucket["wins"] += 1
                bucket["accs"].append(acc)
                bucket["maes"].append(float(m_val.get("mae", 0.0)))
                bucket["rmses"].append(float(m_val.get("rmse", 0.0)))
                bucket["wapes"].append(float(m_val.get("wape", 0.0)))
        elif best_mdl and best_mdl != "N/A" and best_val:
            acc = _model_acc(best_val)
            bucket = model_stats.setdefault(
                best_mdl,
                {"model": best_mdl, "runs": 0, "wins": 0, "accs": [], "maes": [], "rmses": [], "wapes": []},
            )
            bucket["runs"] += 1
            bucket["wins"] += 1
            bucket["accs"].append(acc)
            bucket["maes"].append(float(best_val.get("mae", 0.0)))
            bucket["rmses"].append(float(best_val.get("rmse", 0.0)))
            bucket["wapes"].append(float(best_val.get("wape", 0.0)))

    forecast_accuracy_pct = round(sum(forecast_scores) / len(forecast_scores), 2) if forecast_scores else 0.0
    formula_grounding_pct = round((grounded_count / len(decisions)) * 100.0, 2) if decisions else 0.0

    model_breakdown = sorted(
        [
            {
                "model": m["model"],
                "runs": m["runs"],
                "wins": m["wins"],
                "accuracy_pct": round(sum(m["accs"]) / len(m["accs"]), 2),
                "avg_mae": round(sum(m["maes"]) / len(m["maes"]), 3),
                "avg_rmse": round(sum(m["rmses"]) / len(m["rmses"]), 3),
                "avg_wape": round(sum(m["wapes"]) / len(m["wapes"]), 2),
            }
            for m in model_stats.values()
        ],
        key=lambda x: (-x["accuracy_pct"], x["avg_rmse"]),
    )

    # 2. Optimization Impact Accuracy & Independent Component Verification
    effective_count = 0
    cpu_reliefs = []
    lat_reductions = []
    verified_billing_savings = 0.0
    estimated_sim_savings = 0.0
    before_sla_viols = 0
    after_sla_viols = 0
    resolved_sla_viols = 0
    audit_rows = []
    decisions_map = {d.id: d for d in decisions}

    for h in allocations:
        before = h.before_metrics or {}
        after = h.after_metrics or {}
        b_cpu = float(before.get("cpu_percent", 0.0))
        a_cpu = float(after.get("cpu_percent", 0.0))
        b_ram = float(before.get("ram_percent", 0.0))
        a_ram = float(after.get("ram_percent", 0.0))
        b_ms = float(before.get("execution_time_ms", 0.0))
        a_ms = float(after.get("execution_time_ms", 0.0))

        rule_str = h.rule_triggered or ""
        exec_mode = after.get("execution_mode") or (
            "AWS_FAILED"
            if "skipped/error" in rule_str
            else ("LIVE_AWS" if "AWS EC2 resized live" in rule_str else "SIMULATED")
        )

        node_obj = nodes_map.get(h.node_id)
        sla_ceil = float(node_obj.sla_target_ms) if node_obj else 250.0
        sla_before_violated = bool(before.get("sla_violated", b_ms > sla_ceil))
        sla_after_violated = bool(after.get("sla_violated", a_ms > sla_ceil))
        if sla_before_violated:
            before_sla_viols += 1
        if sla_after_violated:
            after_sla_viols += 1
        if sla_before_violated and not sla_after_violated:
            resolved_sla_viols += 1

        cpu_drop_pct = round(((b_cpu - a_cpu) / b_cpu) * 100.0, 2) if b_cpu > 0 else 0.0
        lat_drop_pct = round(((b_ms - a_ms) / b_ms) * 100.0, 2) if b_ms > 0 else 0.0
        monthly_delta = round((h.previous_hourly_cost - h.new_hourly_cost) * 730.0, 2)

        cpu_verified = (a_cpu < b_cpu) if b_cpu > 0 else (a_cpu <= 0.0)
        ram_verified = (a_ram <= b_ram)
        latency_verified = (a_ms <= b_ms or (b_ms <= 20.0 and not sla_after_violated)) if b_ms > 0 else True
        cost_verified = (h.new_hourly_cost < h.previous_hourly_cost) if h.action in ("SCALE_DOWN", "OPTIMIZE_COST") else True

        verified = False
        outcome_note = "Verified"
        if exec_mode == "AWS_FAILED":
            verified = False
            outcome_note = "AWS Resize Failed"
        elif h.action == "SCALE_UP":
            verified = cpu_verified and latency_verified and (a_cpu < b_cpu or a_ms < b_ms or h.new_vcpus > h.previous_vcpus)
            if not verified:
                outcome_note = "Mixed/No Latency Relief" if cpu_verified and not latency_verified else "No Measurable Relief"
            if cpu_drop_pct > 0:
                cpu_reliefs.append(cpu_drop_pct)
            if lat_drop_pct > 0:
                lat_reductions.append(lat_drop_pct)
        elif h.action == "INCREASE_RAM":
            verified = ram_verified
            if not verified:
                outcome_note = "RAM Pressure Unresolved"
        elif h.action in ("SCALE_DOWN", "OPTIMIZE_COST"):
            verified = (h.new_hourly_cost < h.previous_hourly_cost) and (a_cpu < 85.0) and (not sla_after_violated or a_ms <= b_ms)
            if not verified:
                outcome_note = "No Cost Reduction" if h.new_hourly_cost >= h.previous_hourly_cost else "Post-Scale SLA/CPU Risk"
            if monthly_delta > 0:
                if exec_mode == "LIVE_AWS":
                    verified_billing_savings += monthly_delta
                else:
                    estimated_sim_savings += monthly_delta
        else:
            verified = (a_cpu < 85.0) and (a_ram < 80.0)
            outcome_note = "Optimal Capacity Maintained" if verified else "Threshold Breached"

        if verified:
            effective_count += 1

        dec_obj = decisions_map.get(h.decision_id)
        res_rep = (dec_obj.agent_reports or {}).get("resource_optimization_agent", {}) if dec_obj else {}
        prev_inst = before.get("instance_type") or res_rep.get("current_instance_type") or (node_obj.instance_type if node_obj else "t3.micro")
        new_inst = after.get("instance_type") or res_rep.get("target_instance_type") or prev_inst

        audit_rows.append({
            "id": h.id,
            "node_name": node_obj.name if node_obj else h.node_id,
            "action": h.action,
            "execution_mode": exec_mode,
            "workload_comparable": bool(after.get("workload_comparable", exec_mode == "LIVE_AWS")),
            "previous_instance_type": prev_inst,
            "new_instance_type": new_inst,
            "previous_vcpus": h.previous_vcpus,
            "new_vcpus": h.new_vcpus,
            "previous_ram_gb": h.previous_ram_gb,
            "new_ram_gb": h.new_ram_gb,
            "previous_hourly_cost": round(h.previous_hourly_cost, 4),
            "new_hourly_cost": round(h.new_hourly_cost, 4),
            "before_cpu_pct": b_cpu,
            "after_cpu_pct": a_cpu,
            "before_ram_pct": b_ram,
            "after_ram_pct": a_ram,
            "before_ms": b_ms,
            "after_ms": a_ms,
            "cpu_relief_pct": cpu_drop_pct,
            "latency_reduction_pct": lat_drop_pct,
            "monthly_savings_usd": monthly_delta,
            "cpu_verified": cpu_verified,
            "ram_verified": ram_verified,
            "latency_verified": latency_verified,
            "cost_verified": cost_verified,
            "sla_before_violated": sla_before_violated,
            "sla_after_violated": sla_after_violated,
            "verified_effective": verified,
            "outcome_note": outcome_note,
            "applied_at": h.applied_at,
        })

    optimization_success_pct = round((effective_count / len(allocations)) * 100.0, 2) if allocations else 0.0

    # 3. SLA Protection Rate & Workload Breakdown
    non_violated = sum(1 for m in metrics if not m.sla_violated)
    sla_protection_pct = round((non_violated / len(metrics)) * 100.0, 2) if metrics else 0.0

    wl_groups: dict[str, dict] = {}
    for m in metrics:
        wl = m.workload_level or "UNKNOWN"
        g = wl_groups.setdefault(wl, {"workload_level": wl, "samples": 0, "violations": 0, "ms_list": []})
        g["samples"] += 1
        if m.sla_violated:
            g["violations"] += 1
        g["ms_list"].append(float(m.execution_time_ms or 0.0))

    sla_breakdown_by_workload = sorted(
        [
            {
                "workload_level": g["workload_level"],
                "samples": g["samples"],
                "violations": g["violations"],
                "compliance_pct": round(((g["samples"] - g["violations"]) / g["samples"]) * 100.0, 2),
                "avg_ms": round(sum(g["ms_list"]) / len(g["ms_list"]), 2),
                "max_ms": round(max(g["ms_list"]), 2),
            }
            for g in wl_groups.values()
        ],
        key=lambda x: (-x["violations"], x["compliance_pct"]),
    )

    # 4. Overall Platform Credibility Score (mean of active empirical dimensions)
    active_dims = []
    if forecast_scores:
        active_dims.append(forecast_accuracy_pct)
    if allocations:
        active_dims.append(optimization_success_pct)
    if metrics:
        active_dims.append(sla_protection_pct)
    if decisions:
        active_dims.append(formula_grounding_pct)

    overall_credibility_pct = round(sum(active_dims) / len(active_dims), 2) if active_dims else 0.0

    return {
        "has_data": True,
        "decisions_count": len(decisions),
        "allocations_count": len(allocations),
        "overall_credibility_pct": overall_credibility_pct,
        "forecast_accuracy_pct": forecast_accuracy_pct,
        "optimization_success_pct": optimization_success_pct,
        "sla_protection_pct": sla_protection_pct,
        "formula_grounding_pct": formula_grounding_pct,
        "avg_cpu_relief_pct": round(sum(cpu_reliefs) / len(cpu_reliefs), 2) if cpu_reliefs else 0.0,
        "avg_latency_reduction_pct": round(sum(lat_reductions) / len(lat_reductions), 2) if lat_reductions else 0.0,
        "verified_monthly_savings_usd": round(verified_billing_savings + estimated_sim_savings, 2),
        "verified_billing_savings_usd": round(verified_billing_savings, 2),
        "estimated_monthly_savings_usd": round(estimated_sim_savings, 2),
        "model_breakdown": model_breakdown,
        "sla_breakdown_by_workload": sla_breakdown_by_workload,
        "sla_before_after": {
            "before_violations": before_sla_viols,
            "after_violations": after_sla_viols,
            "resolved_violations": resolved_sla_viols,
            "total_evaluated": len(allocations),
        },
        "pricing_provenance": {
            "catalog_source": "Public On-Demand Catalog (AWS/GCP/Azure + Free Tier 750h/mo)",
            "cost_formula": "monthly_usd = hourly_rate_usd * 730 hrs/mo",
            "energy_formula": "watts = vCPUs * (12W_base + 22W_dyn * CPU%); CO2 = kWh/mo * 0.42",
            "audited_at": datetime.now(timezone.utc).isoformat(),
        },
        "audit_rows": audit_rows,
    }
