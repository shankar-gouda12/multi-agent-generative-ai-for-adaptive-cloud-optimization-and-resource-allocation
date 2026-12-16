import React, { useState, useEffect } from 'react';
import {
  Cpu,
  Zap,
  DollarSign,
  ShieldCheck,
  TrendingUp,
  Activity,
  Server,
  RefreshCw,
  Award,
  Database
} from 'lucide-react';
import { api } from '../lib/api';
import { DashboardSummary, NavTab } from '../types';

interface CommandDashboardProps {
  onNavigate: (tab: NavTab) => void;
}

export const CommandDashboardView: React.FC<CommandDashboardProps> = ({ onNavigate }) => {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);

  const loadSummary = async () => {
    setLoading(true);
    try {
      const data = await api.getDashboardSummary();
      setSummary(data);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSummary();
    const timer = setInterval(loadSummary, 15000);
    return () => clearInterval(timer);
  }, []);

  const ts = summary?.recent_timeseries || [];

  const buildLine = (vals: number[], width: number, height: number) => {
    if (vals.length === 0) return '';
    const padY = 12;
    const usableH = height - padY * 2;
    if (vals.length === 1) {
      const y = height - padY - (Math.min(100, Math.max(0, vals[0])) / 100) * usableH;
      return `M 0 ${y} L ${width} ${y}`;
    }
    return vals
      .map((v, i) => {
        const x = (i / (vals.length - 1)) * width;
        const y = height - padY - (Math.min(100, Math.max(0, v)) / 100) * usableH;
        return `${i === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`;
      })
      .join(' ');
  };

  const cpuPath = buildLine(ts.map((t) => t.cpu), 640, 170);
  const ramPath = buildLine(ts.map((t) => t.ram), 640, 170);

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Cloud Resource Overview</h1>
          <p className="text-xs text-zinc-400 mt-0.5">
            Live telemetry across CPU, memory, cloud spend, energy consumption, SLA compliance, and AI predictions.
          </p>
        </div>

        <button
          onClick={loadSummary}
          className="px-3.5 py-1.5 rounded-md panel-card hover:bg-white/[0.04] text-xs font-medium text-zinc-200 flex items-center space-x-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-zinc-400 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {/* Empty Start Notice */}
      {summary?.is_empty && (
        <div className="panel-card rounded-lg p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="space-y-1.5 max-w-2xl">
            <div className="flex items-center space-x-2 text-blue-400 text-xs font-medium">
              <Database className="w-4 h-4" />
              <span>Empty Database</span>
            </div>
            <h2 className="text-base font-semibold text-white">
              No deployed cloud applications connected yet
            </h2>
            <p className="text-xs text-zinc-400 leading-relaxed">
              Connect your active AWS Free-Tier EC2 application (or configure GCP / Azure for future workloads) under Cloud Setup & Apps, or push live metrics to <code className="text-zinc-200 font-mono">POST /api/v1/cloud/ingest</code>.
            </p>
          </div>

          <div className="flex flex-wrap gap-2.5 shrink-0">
            <button
              onClick={() => onNavigate('aws')}
              className="px-4 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium text-xs flex items-center space-x-1.5"
            >
              <Server className="w-3.5 h-3.5" />
              <span>Connect AWS Cloud App</span>
            </button>
            <button
              onClick={() => onNavigate('accuracy')}
              className="px-4 py-2 rounded-md panel-inset hover:bg-white/[0.04] text-zinc-200 font-medium text-xs flex items-center space-x-1.5"
            >
              <Award className="w-3.5 h-3.5" />
              <span>Accuracy & Audit</span>
            </button>
          </div>
        </div>
      )}

      {/* Primary KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="panel-card rounded-lg p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span>CPU & Memory</span>
            <Cpu className="w-4 h-4 text-blue-400" />
          </div>
          <div className="flex items-baseline space-x-2 font-mono">
            <span className="text-2xl font-semibold text-white">{summary?.avg_cpu_percent ?? 0}%</span>
            <span className="text-xs text-zinc-400">CPU</span>
            <span className="text-zinc-600">/</span>
            <span className="text-lg font-semibold text-zinc-200">{summary?.avg_ram_percent ?? 0}%</span>
            <span className="text-xs text-zinc-400">RAM</span>
          </div>
          <div className="text-[11px] text-zinc-500 font-mono">
            Network: {summary?.avg_network_mbps ?? 0} Mbps • {summary?.nodes_count ?? 0} Nodes
          </div>
        </div>

        <div className="panel-card rounded-lg p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span>Estimated Cloud Cost</span>
            <DollarSign className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="flex items-baseline space-x-1.5 font-mono">
            <span className="text-2xl font-semibold text-white">
              ${summary?.estimated_monthly_cost_usd?.toFixed(2) ?? '0.00'}
            </span>
            <span className="text-xs text-zinc-500">/ mo</span>
          </div>
          <div className="text-[11px] text-zinc-500">Based on allocated node rates</div>
        </div>

        <div className="panel-card rounded-lg p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span>Energy Consumption</span>
            <Zap className="w-4 h-4 text-amber-400" />
          </div>
          <div className="flex items-baseline space-x-2 font-mono">
            <span className="text-2xl font-semibold text-white">{summary?.estimated_energy_watts ?? 0} W</span>
            <span className="text-xs text-zinc-400">{summary?.estimated_daily_kwh ?? 0} kWh/d</span>
          </div>
          <div className="text-[11px] text-zinc-500">Estimated active power draw</div>
        </div>

        <div className="panel-card rounded-lg p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-zinc-400">
            <span>SLA Performance</span>
            <ShieldCheck className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="flex items-baseline space-x-2 font-mono">
            <span className="text-2xl font-semibold text-white">{summary?.sla_compliance_percent ?? 100}%</span>
            <span className="text-xs text-emerald-400">Compliant</span>
          </div>
          <div className="text-[11px] text-zinc-500 font-mono">
            Avg Execution: {summary?.avg_execution_time_ms ?? 0} ms
          </div>
        </div>
      </div>

      {/* Telemetry Chart & Predictions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 panel-card rounded-lg p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-sm font-semibold text-white flex items-center space-x-2">
                <Activity className="w-4 h-4 text-blue-400" />
                <span>CPU & Memory Utilization History</span>
              </h3>
              <p className="text-xs text-zinc-500 mt-0.5">Latest {ts.length} database samples</p>
            </div>
            <div className="flex items-center space-x-4 text-xs font-mono">
              <span className="flex items-center space-x-1.5 text-blue-400">
                <span className="w-2.5 h-0.5 bg-blue-500 inline-block" />
                <span>CPU %</span>
              </span>
              <span className="flex items-center space-x-1.5 text-emerald-400">
                <span className="w-2.5 h-0.5 bg-emerald-500 inline-block" />
                <span>RAM %</span>
              </span>
            </div>
          </div>

          {ts.length > 0 ? (
            <div className="panel-inset rounded-md p-3 h-52">
              <svg viewBox="0 0 640 170" className="w-full h-full overflow-visible">
                {[35, 70, 105, 140].map((y) => (
                  <line key={y} x1="0" y1={y} x2="640" y2={y} stroke="#1e2433" strokeDasharray="4 4" />
                ))}
                <line
                  x1="0"
                  y1={170 - 12 - 0.85 * 146}
                  x2="640"
                  y2={170 - 12 - 0.85 * 146}
                  stroke="rgba(239, 68, 68, 0.45)"
                  strokeDasharray="5 3"
                />
                <path d={ramPath} fill="none" stroke="#10b981" strokeWidth="2" />
                <path d={cpuPath} fill="none" stroke="#3b82f6" strokeWidth="2" />
              </svg>
            </div>
          ) : (
            <div className="panel-inset rounded-md h-52 flex items-center justify-center text-xs text-zinc-500">
              No telemetry history yet. Add a node and run a workload or send external metrics.
            </div>
          )}
        </div>

        <div className="panel-card rounded-lg p-5 flex flex-col justify-between space-y-4">
          <div className="space-y-3">
            <h3 className="text-sm font-semibold text-white flex items-center space-x-2">
              <TrendingUp className="w-4 h-4 text-blue-400" />
              <span>Workload Predictions & Actions</span>
            </h3>

            <div className="grid grid-cols-2 gap-3 font-mono">
              <div className="panel-inset rounded-md p-3">
                <span className="text-[11px] font-sans text-zinc-400 block">Pending AI Decisions</span>
                <span className="text-xl font-semibold text-amber-400">{summary?.pending_recommendations_count ?? 0}</span>
              </div>
              <div className="panel-inset rounded-md p-3">
                <span className="text-[11px] font-sans text-zinc-400 block">Applied Scalings</span>
                <span className="text-xl font-semibold text-emerald-400">{summary?.applied_allocations_count ?? 0}</span>
              </div>
            </div>

            <div className="space-y-2">
              {(summary?.latest_predictions || []).length > 0 ? (
                summary!.latest_predictions.map((p, idx) => (
                  <div key={idx} className="panel-inset rounded-md p-2.5 flex items-center justify-between text-xs">
                    <div className="min-w-0">
                      <div className="font-medium text-zinc-200 truncate">{p.node_name}</div>
                      <div className="text-[11px] font-mono text-zinc-400">
                        Forecast: {p.predicted_cpu_next_pct}% CPU
                      </div>
                    </div>
                    <span className="px-2 py-0.5 rounded text-[10px] font-mono font-medium bg-blue-600/15 text-blue-400 border border-blue-500/30">
                      {p.recommended_action}
                    </span>
                  </div>
                ))
              ) : (
                <div className="panel-inset rounded-md p-4 text-center text-xs text-zinc-500">
                  Run the AI Orchestrator to see workload forecasts and allocation advice.
                </div>
              )}
            </div>
          </div>

          <button
            onClick={() => onNavigate('orchestrator')}
            className="w-full py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium transition-colors"
          >
            Open AI Orchestrator
          </button>
        </div>
      </div>
    </div>
  );
};
