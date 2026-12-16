import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  ShieldCheck,
  TrendingUp,
  Cpu,
  DollarSign,
  RefreshCw,
  Award,
  BarChart3
} from 'lucide-react';
import { api } from '../lib/api';
import { AccuracyAudit, NavTab } from '../types';

interface AccuracyProps {
  onNavigate: (tab: NavTab) => void;
}

export const AccuracyDashboardView: React.FC<AccuracyProps> = ({ onNavigate }) => {
  const [audit, setAudit] = useState<AccuracyAudit | null>(null);
  const [loading, setLoading] = useState(true);

  const loadAudit = async () => {
    setLoading(true);
    try {
      const data = await api.getAccuracyAudit();
      setAudit(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAudit();
  }, []);

  const scoreCards = [
    {
      label: 'Overall Platform Credibility',
      pct: audit?.overall_credibility_pct ?? 0,
      desc: 'Mean empirical score across ML forecast accuracy, applied scaling outcomes, SLA compliance, and deterministic pricing provenance.',
      icon: Award,
      barColor: 'bg-blue-500',
    },
    {
      label: 'ML Forecast Accuracy',
      pct: audit?.forecast_accuracy_pct ?? 0,
      desc: 'Computed strictly as 100% − damped sMAPE on identical 80/20 chronological test windows across Persistence, MA, Ridge, & Random Forest.',
      icon: TrendingUp,
      barColor: 'bg-emerald-500',
    },
    {
      label: 'Optimization Action Accuracy',
      pct: audit?.optimization_success_pct ?? 0,
      desc: 'Percentage of applied scaling proposals that verified lower CPU/RAM/latency pressure or reduced monthly cost safely.',
      icon: CheckCircle2,
      barColor: 'bg-emerald-500',
    },
    {
      label: 'SLA Protection Rate',
      pct: audit?.sla_protection_pct ?? 0,
      desc: 'Percentage of recorded monitoring samples staying within the configured SLA response-time ceiling.',
      icon: ShieldCheck,
      barColor: 'bg-amber-500',
    },
    {
      label: 'Deterministic Formula Grounding',
      pct: audit?.formula_grounding_pct ?? 0,
      desc: 'Share of AI recommendations verified against public cloud pricing tables and explicit mathematical formulas (0% hallucination).',
      icon: Cpu,
      barColor: 'bg-blue-400',
    },
  ];

  return (
    <div className="p-6 space-y-6 w-full">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Optimization Accuracy & Credibility Dashboard</h1>
          <p className="text-xs text-zinc-400 mt-0.5">
            Empirical percentage accuracy calculated directly from walk-forward ML backtests, Before-vs-After scaling results, and SLA outcomes.
          </p>
        </div>

        <button
          onClick={loadAudit}
          className="px-3.5 py-1.5 rounded-md panel-card hover:bg-white/[0.04] text-xs font-medium text-zinc-200 flex items-center space-x-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-zinc-400 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh Audit</span>
        </button>
      </div>

      {!audit?.has_data ? (
        <div className="panel-card rounded-lg p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1.5 max-w-2xl">
            <div className="text-xs font-medium text-blue-400">No Optimization Runs Audited Yet</div>
            <h2 className="text-base font-semibold text-white">Collect cloud telemetry and apply at least one optimization</h2>
            <p className="text-xs text-zinc-400">
              All percentage metrics on this dashboard start at 0% until real AWS/cloud monitoring data is evaluated by the 4 specialist agents and verified in Resource Scaling.
            </p>
          </div>
          <div className="flex gap-2.5 shrink-0">
            <button
              onClick={() => onNavigate('aws')}
              className="px-4 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium"
            >
              Connect AWS App
            </button>
            <button
              onClick={() => onNavigate('orchestrator')}
              className="px-4 py-2 rounded-md panel-inset text-zinc-200 text-xs font-medium"
            >
              Run AI Orchestrator
            </button>
          </div>
        </div>
      ) : null}

      {/* Percentage Accuracy KPIs */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
        {scoreCards.map((c, idx) => {
          const Icon = c.icon;
          return (
            <div key={idx} className="panel-card rounded-lg p-4 space-y-3 flex flex-col justify-between">
              <div className="space-y-2">
                <div className="flex items-center justify-between text-xs text-zinc-400">
                  <span>{c.label}</span>
                  <Icon className="w-4 h-4 text-blue-400 shrink-0" />
                </div>
                <div className="text-2xl font-mono font-semibold text-white">{c.pct.toFixed(1)}%</div>
                <div className="w-full h-1.5 rounded-full bg-[#0b0e14] overflow-hidden">
                  <div
                    className={`h-full ${c.barColor} transition-all`}
                    style={{ width: `${Math.min(100, Math.max(0, c.pct))}%` }}
                  />
                </div>
              </div>
              <p className="text-[11px] text-zinc-500 leading-relaxed">{c.desc}</p>
            </div>
          );
        })}
      </div>

      {/* Impact Summary Row */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="panel-card rounded-lg p-4 space-y-1">
          <div className="text-xs text-zinc-400">Average CPU Pressure Relief (After Scale-Up)</div>
          <div className="text-xl font-mono font-semibold text-emerald-400">
            {audit?.avg_cpu_relief_pct ?? 0}%
          </div>
          <div className="text-[11px] text-zinc-500">Measured reduction from before_cpu to after_cpu</div>
        </div>
        <div className="panel-card rounded-lg p-4 space-y-1">
          <div className="text-xs text-zinc-400">Average Latency Improvement (After Scale-Up)</div>
          <div className="text-xl font-mono font-semibold text-blue-400">
            {audit?.avg_latency_reduction_pct ?? 0}%
          </div>
          <div className="text-[11px] text-zinc-500">Measured execution/response-time drop</div>
        </div>
        <div className="panel-card rounded-lg p-4 space-y-1">
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span>Billing vs Simulated Savings</span>
            <DollarSign className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-xl font-mono font-semibold text-white">
            ${(audit?.verified_billing_savings_usd ?? 0).toFixed(2)}/mo <span className="text-xs font-normal text-emerald-400">verified live</span>
          </div>
          <div className="text-[11px] text-zinc-500">
            Simulated/projected: ${(audit?.estimated_monthly_savings_usd ?? 0).toFixed(2)}/mo • {audit?.allocations_count ?? 0} decision(s)
          </div>
        </div>
      </div>

      {/* ML Forecasting Model Accuracy Breakdown */}
      <div className="panel-card rounded-lg overflow-hidden">
        <div className="px-5 py-3 border-b border-[#1e2433] flex items-center justify-between text-xs font-semibold text-white">
          <div className="flex items-center space-x-2">
            <BarChart3 className="w-4 h-4 text-blue-400" />
            <span>Workload Prediction Model Comparison (Identical 80/20 Chronological Test Window)</span>
          </div>
          <span className="text-[11px] font-normal text-zinc-400">Includes Random Forest, Ridge Linear, Moving Avg, &amp; Persistence</span>
        </div>
        {audit && audit.model_breakdown.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-[#0f131c] text-zinc-400 text-[10px] uppercase">
                <tr>
                  <th className="py-2.5 px-5">Forecasting Model</th>
                  <th className="py-2.5 px-4">Evaluations</th>
                  <th className="py-2.5 px-4">RMSE Wins</th>
                  <th className="py-2.5 px-4">Accuracy (100% − sMAPE)</th>
                  <th className="py-2.5 px-4 text-right">Avg MAE</th>
                  <th className="py-2.5 px-4 text-right">Avg RMSE</th>
                  <th className="py-2.5 px-5 text-right">WAPE %</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2433]">
                {audit.model_breakdown.map((m) => (
                  <tr key={m.model} className="hover:bg-white/[0.02]">
                    <td className="py-3 px-5 font-sans font-medium text-white">{m.model}</td>
                    <td className="py-3 px-4 text-zinc-300">{m.runs}</td>
                    <td className="py-3 px-4 text-blue-300">{m.wins ?? 0}</td>
                    <td className="py-3 px-4 text-emerald-400 font-semibold">{m.accuracy_pct}%</td>
                    <td className="py-3 px-4 text-right text-zinc-300">{m.avg_mae}</td>
                    <td className="py-3 px-4 text-right text-zinc-300">{m.avg_rmse}</td>
                    <td className="py-3 px-5 text-right text-zinc-400">{m.avg_wape ?? 0}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-6 text-center text-xs text-zinc-500">
            Run the AI Orchestrator on monitoring data to populate ML validation accuracy metrics.
          </div>
        )}
      </div>

      {/* SLA Protection by Workload & Formula Provenance */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 panel-card rounded-lg overflow-hidden">
          <div className="px-5 py-3 border-b border-[#1e2433] flex flex-wrap items-center justify-between gap-2 text-xs font-semibold text-white">
            <span>SLA Violations by Workload Source</span>
            {audit?.sla_before_after && (
              <span className="text-[11px] font-mono font-normal text-zinc-400">
                Scaling SLA Impact: {audit.sla_before_after.before_violations} before → {audit.sla_before_after.after_violations} after ({audit.sla_before_after.resolved_violations} resolved)
              </span>
            )}
          </div>
          {audit?.sla_breakdown_by_workload && audit.sla_breakdown_by_workload.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead className="bg-[#0f131c] text-zinc-400 text-[10px] uppercase">
                  <tr>
                    <th className="py-2 px-5">Workload Source</th>
                    <th className="py-2 px-4">Samples</th>
                    <th className="py-2 px-4">Violations</th>
                    <th className="py-2 px-4">Compliance %</th>
                    <th className="py-2 px-5 text-right">Avg / Max ms</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1e2433]">
                  {audit.sla_breakdown_by_workload.map((w) => (
                    <tr key={w.workload_level} className="hover:bg-white/[0.02]">
                      <td className="py-2.5 px-5 text-white">{w.workload_level}</td>
                      <td className="py-2.5 px-4 text-zinc-300">{w.samples}</td>
                      <td className={`py-2.5 px-4 ${w.violations > 0 ? 'text-red-400' : 'text-emerald-400'}`}>{w.violations}</td>
                      <td className="py-2.5 px-4 text-zinc-200">{w.compliance_pct}%</td>
                      <td className="py-2.5 px-5 text-right text-zinc-400">{w.avg_ms}ms / {w.max_ms}ms</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="p-5 text-xs text-zinc-500">No workload samples audited yet.</div>
          )}
        </div>

        <div className="panel-card rounded-lg p-4 space-y-2 text-xs">
          <div className="font-semibold text-white border-b border-[#1e2433] pb-2">
            Deterministic Formula &amp; Catalog Provenance
          </div>
          {audit?.pricing_provenance ? (
            <div className="space-y-1.5 font-mono text-[11px] text-zinc-300">
              <div><span className="text-zinc-500">Source:</span> {audit.pricing_provenance.catalog_source}</div>
              <div><span className="text-zinc-500">Cost Math:</span> {audit.pricing_provenance.cost_formula}</div>
              <div><span className="text-zinc-500">Energy Math:</span> {audit.pricing_provenance.energy_formula}</div>
              <div><span className="text-zinc-500">Audited:</span> {new Date(audit.pricing_provenance.audited_at).toLocaleString()}</div>
            </div>
          ) : (
            <div className="text-zinc-500">Awaiting first optimization decision.</div>
          )}
        </div>
      </div>

      {/* Per-Optimization Credibility Audit */}
      <div className="panel-card rounded-lg overflow-hidden">
        <div className="px-5 py-3 border-b border-[#1e2433] text-xs font-semibold text-white">
          Per-Optimization Before vs After Verification ({audit?.audit_rows.length ?? 0})
        </div>
        {audit && audit.audit_rows.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-[#0f131c] text-zinc-400 text-[10px] uppercase">
                <tr>
                  <th className="py-2.5 px-5">Cloud App / Node</th>
                  <th className="py-2.5 px-4">Action &amp; Tier</th>
                  <th className="py-2.5 px-4">CPU / RAM Change</th>
                  <th className="py-2.5 px-4">Latency Change</th>
                  <th className="py-2.5 px-4">Component Checks</th>
                  <th className="py-2.5 px-4 text-right">Monthly Delta</th>
                  <th className="py-2.5 px-5 text-right">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2433]">
                {audit.audit_rows.map((r) => (
                  <tr key={r.id} className="hover:bg-white/[0.02]">
                    <td className="py-3 px-5 font-sans font-medium text-white">
                      <div>{r.node_name}</div>
                      <div className={`text-[10px] font-mono ${r.execution_mode === 'LIVE_AWS' ? 'text-emerald-400' : r.execution_mode === 'AWS_FAILED' ? 'text-red-400' : 'text-zinc-500'}`}>
                        {r.execution_mode === 'LIVE_AWS' ? 'LIVE AWS' : r.execution_mode === 'AWS_FAILED' ? 'AWS FAILED' : 'SIMULATED'}
                      </div>
                    </td>
                    <td className="py-3 px-4">
                      <div className="text-amber-400">{r.action}</div>
                      <div className="text-[10px] text-zinc-400">{r.previous_instance_type || '?'} → {r.new_instance_type || '?'}</div>
                    </td>
                    <td className="py-3 px-4 text-zinc-300">
                      <div>{r.before_cpu_pct}% → {r.after_cpu_pct}% ({r.cpu_relief_pct}% relief)</div>
                      <div className="text-[10px] text-zinc-500">RAM {r.before_ram_pct ?? 0}% → {r.after_ram_pct ?? 0}%</div>
                    </td>
                    <td className="py-3 px-4 text-zinc-300">
                      {r.before_ms}ms → {r.after_ms}ms
                    </td>
                    <td className="py-3 px-4 text-[10px] space-x-1">
                      <span className={r.cpu_verified ? 'text-emerald-400' : 'text-red-400'}>CPU:{r.cpu_verified ? '✓' : '✗'}</span>
                      <span className={r.ram_verified ? 'text-emerald-400' : 'text-red-400'}>RAM:{r.ram_verified ? '✓' : '✗'}</span>
                      <span className={r.latency_verified ? 'text-emerald-400' : 'text-red-400'}>LAT:{r.latency_verified ? '✓' : '✗'}</span>
                      <span className={r.cost_verified ? 'text-emerald-400' : 'text-red-400'}>COST:{r.cost_verified ? '✓' : '✗'}</span>
                    </td>
                    <td className="py-3 px-4 text-right text-zinc-300">
                      <div>{r.monthly_savings_usd >= 0 ? `Saved $${r.monthly_savings_usd}` : `+$${Math.abs(r.monthly_savings_usd)}`}</div>
                      <div className="text-[10px] text-zinc-500">{r.execution_mode === 'LIVE_AWS' ? 'verified billing' : 'estimated'}</div>
                    </td>
                    <td className="py-3 px-5 text-right">
                      <span
                        className={`px-2 py-0.5 rounded text-[11px] border ${
                          r.verified_effective
                            ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30'
                            : 'bg-red-500/15 text-red-400 border-red-500/30'
                        }`}
                        title={r.outcome_note || ''}
                      >
                        {r.verified_effective ? 'VERIFIED EFFECTIVE' : (r.outcome_note || 'NEEDS TUNING').toUpperCase()}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-6 text-center text-xs text-zinc-500">
            No applied scaling optimizations yet. Apply a decision in Resource Scaling to audit accuracy percentage.
          </div>
        )}
      </div>
    </div>
  );
};
