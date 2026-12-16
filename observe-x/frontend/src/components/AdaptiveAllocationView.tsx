import React, { useState, useEffect } from 'react';
import {
  CheckCircle2,
  XCircle,
  ShieldAlert,
  History,
  RefreshCw
} from 'lucide-react';
import { api } from '../lib/api';
import { OrchestratorDecision, AllocationHistoryItem } from '../types';

export const AdaptiveAllocationView: React.FC = () => {
  const [decisions, setDecisions] = useState<OrchestratorDecision[]>([]);
  const [history, setHistory] = useState<AllocationHistoryItem[]>([]);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const [dList, hList] = await Promise.all([api.getDecisions(), api.getAllocationHistory()]);
      if (Array.isArray(dList)) setDecisions(dList);
      if (Array.isArray(hList)) setHistory(hList);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleAction = async (decisionId: string, mode: 'APPLY' | 'REJECT') => {
    setStatusMsg(null);
    try {
      await api.applyAllocation(decisionId, mode);
      setStatusMsg(
        mode === 'APPLY'
          ? 'Resource allocation applied and before/after impact saved.'
          : 'Proposal rejected.'
      );
      loadData();
    } catch (e: any) {
      setStatusMsg(`Error: ${e.message}`);
    }
  };

  const pendingDecisions = decisions.filter((d) => d.status === 'PENDING');

  const thresholdRules = [
    { cond: 'CPU > 85%', act: 'Scale up resources' },
    { cond: 'CPU < 25%', act: 'Consider scaling down' },
    { cond: 'Memory > 80%', act: 'Increase RAM capacity' },
    { cond: 'High cloud cost', act: 'Evaluate cheaper tier' },
    { cond: 'SLA violation risk', act: 'Prioritize performance' },
  ];

  return (
    <div className="p-6 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">Adaptive Resource Scaling & History</h1>
          <p className="text-xs text-zinc-400 mt-0.5">
            Validate and apply orchestrator recommendations, and compare node performance before and after scaling.
          </p>
        </div>

        <button
          onClick={loadData}
          className="px-3.5 py-1.5 rounded-md panel-card hover:bg-white/[0.04] text-xs font-medium text-zinc-200 flex items-center space-x-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 text-zinc-400 ${loading ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      {statusMsg && (
        <div className="px-4 py-2.5 rounded-md bg-emerald-500/10 border border-emerald-500/25 text-emerald-400 text-xs">
          {statusMsg}
        </div>
      )}

      {/* Threshold Rules */}
      <div className="panel-card rounded-lg p-4 space-y-3">
        <div className="text-xs font-semibold text-zinc-300 flex items-center space-x-2">
          <ShieldAlert className="w-4 h-4 text-amber-400" />
          <span>Threshold Allocation Rules</span>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          {thresholdRules.map((r, i) => (
            <div key={i} className="panel-inset rounded-md p-3 space-y-1">
              <div className="text-xs font-mono font-medium text-white">{r.cond}</div>
              <div className="text-[11px] text-zinc-400">{r.act}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Pending Proposals */}
      <div className="space-y-3">
        <h2 className="text-sm font-semibold text-white">
          Pending Recommendations ({pendingDecisions.length})
        </h2>

        {pendingDecisions.length > 0 ? (
          <div className="grid grid-cols-1 gap-4">
            {pendingDecisions.map((d) => (
              <div key={d.id} className="panel-card rounded-lg p-5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#1e2433]">
                  <div className="flex items-center space-x-2.5">
                    <span className="px-2 py-0.5 rounded text-xs font-mono font-semibold bg-amber-500/15 text-amber-400 border border-amber-500/30">
                      {d.recommended_action}
                    </span>
                    <span className="text-sm font-semibold text-white">{d.node_name}</span>
                  </div>
                  <span className="font-mono text-xs text-zinc-300">
                    Target: {d.target_vcpus} vCPU • {d.target_ram_gb} GB • ${d.target_hourly_cost_usd.toFixed(3)}/hr
                  </span>
                </div>

                <p className="text-xs text-zinc-300 leading-relaxed">{d.explanation}</p>

                <div className="flex justify-end space-x-2.5 pt-1">
                  <button
                    onClick={() => handleAction(d.id, 'REJECT')}
                    className="px-3.5 py-1.5 rounded-md panel-inset hover:bg-white/[0.04] text-zinc-300 text-xs font-medium flex items-center space-x-1.5"
                  >
                    <XCircle className="w-3.5 h-3.5 text-red-400" />
                    <span>Reject</span>
                  </button>
                  <button
                    onClick={() => handleAction(d.id, 'APPLY')}
                    className="px-4 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white font-medium text-xs flex items-center space-x-1.5"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Validate & Apply</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="panel-card rounded-lg p-6 text-center text-xs text-zinc-500">
            No pending recommendations. Run the AI Orchestrator to generate scaling proposals.
          </div>
        )}
      </div>

      {/* Allocation History */}
      <div className="panel-card rounded-lg overflow-hidden">
        <div className="px-5 py-3 border-b border-[#1e2433] flex items-center space-x-2">
          <History className="w-4 h-4 text-blue-400" />
          <span className="text-sm font-semibold text-white">
            Allocation History — Before vs After ({history.length})
          </span>
        </div>

        {history.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#0f131c] text-zinc-400 uppercase text-[10px] font-mono">
                <tr>
                  <th className="py-2.5 px-5">Node</th>
                  <th className="py-2.5 px-4">Action</th>
                  <th className="py-2.5 px-4">Capacity Change</th>
                  <th className="py-2.5 px-4">CPU (Before → After)</th>
                  <th className="py-2.5 px-4">Latency (Before → After)</th>
                  <th className="py-2.5 px-5 text-right">Hourly Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2433] font-mono">
                {history.map((h) => (
                  <tr key={h.id} className="hover:bg-white/[0.02]">
                    <td className="py-3 px-5 font-sans font-medium text-white">{h.node_name}</td>
                    <td className="py-3 px-4">
                      <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 text-[10px]">
                        {h.action}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-zinc-300">
                      {h.previous_vcpus} vCPU/{h.previous_ram_gb}G → {h.new_vcpus} vCPU/{h.new_ram_gb}G
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-red-400">{h.before_metrics?.cpu_percent ?? 0}%</span>
                      <span className="text-zinc-500 mx-1">→</span>
                      <span className="text-emerald-400">{h.after_metrics?.cpu_percent ?? 0}%</span>
                    </td>
                    <td className="py-3 px-4">
                      <span className="text-amber-400">{h.before_metrics?.execution_time_ms ?? 0}ms</span>
                      <span className="text-zinc-500 mx-1">→</span>
                      <span className="text-emerald-400">{h.after_metrics?.execution_time_ms ?? 0}ms</span>
                    </td>
                    <td className="py-3 px-5 text-right text-zinc-300">
                      ${h.previous_hourly_cost.toFixed(3)} → ${h.new_hourly_cost.toFixed(3)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-8 text-center text-xs text-zinc-500">No scaling allocations applied yet.</div>
        )}
      </div>
    </div>
  );
};
