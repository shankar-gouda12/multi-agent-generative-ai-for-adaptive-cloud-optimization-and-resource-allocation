import React, { useState, useEffect } from 'react';
import {
  Bot,
  Cpu,
  DollarSign,
  AlertTriangle,
  TrendingUp,
  Play,
  GitMerge,
  ArrowRight,
  Settings,
  Save,
  Mail,
  Send
} from 'lucide-react';
import { api } from '../lib/api';
import { CloudNode, OrchestratorDecision, NavTab } from '../types';

interface MultiAgentProps {
  onNavigate: (tab: NavTab) => void;
}

export const MultiAgentOrchestratorView: React.FC<MultiAgentProps> = ({ onNavigate }) => {
  const [nodes, setNodes] = useState<CloudNode[]>([]);
  const [selectedNodeId, setSelectedNodeId] = useState<string>('');
  const [customNote, setCustomNote] = useState('');
  const [decisions, setDecisions] = useState<OrchestratorDecision[]>([]);
  const [activeDecision, setActiveDecision] = useState<OrchestratorDecision | null>(null);
  const [running, setRunning] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [showLlmSettings, setShowLlmSettings] = useState(false);
  const [llmProvider, setLlmProvider] = useState('groq');
  const [llmModel, setLlmModel] = useState('openai/gpt-oss-20b');
  const [llmKey, setLlmKey] = useState('');
  const [llmBaseUrl, setLlmBaseUrl] = useState('https://api.groq.com/openai/v1');
  const [llmMasked, setLlmMasked] = useState('');
  const [llmSavedMsg, setLlmSavedMsg] = useState<string | null>(null);
  const [showAlertSettings, setShowAlertSettings] = useState(false);
  const [alertRecipient, setAlertRecipient] = useState('oxyshankar@gmail.com');
  const [alertSender, setAlertSender] = useState('oxyshankar@gmail.com');
  const [smtpHost, setSmtpHost] = useState('smtp.gmail.com');
  const [smtpPort, setSmtpPort] = useState(465);
  const [smtpPassword, setSmtpPassword] = useState('');
  const [hasSmtpPass, setHasSmtpPass] = useState(false);
  const [alertEnabled, setAlertEnabled] = useState(true);
  const [alertOnAnomaly, setAlertOnAnomaly] = useState(true);
  const [alertOnDecision, setAlertOnDecision] = useState(true);
  const [recentAlerts, setRecentAlerts] = useState<any[]>([]);
  const [alertMsg, setAlertMsg] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [nList, dList, cfg, alertCfg] = await Promise.all([
        api.getNodes(),
        api.getDecisions(),
        api.getLLMConfig().catch(() => null),
        api.getAlertConfig().catch(() => null),
      ]);
      if (Array.isArray(nList)) {
        setNodes(nList);
        if (nList.length > 0 && !selectedNodeId) setSelectedNodeId(nList[0].id);
      }
      if (Array.isArray(dList)) {
        setDecisions(dList);
        if (dList.length > 0 && !activeDecision) setActiveDecision(dList[0]);
      }
      if (cfg) {
        setLlmProvider(cfg.provider || 'none');
        setLlmModel(cfg.model_name || 'openai/gpt-oss-20b');
        setLlmBaseUrl(cfg.base_url || '');
        setLlmMasked(cfg.api_key_masked || '');
      }
      if (alertCfg) {
        setAlertRecipient(alertCfg.recipient_email || 'oxyshankar@gmail.com');
        setAlertSender(alertCfg.sender_email || 'oxyshankar@gmail.com');
        setSmtpHost(alertCfg.smtp_host || 'smtp.gmail.com');
        setSmtpPort(alertCfg.smtp_port || 465);
        setHasSmtpPass(Boolean(alertCfg.has_smtp_password));
        setAlertEnabled(alertCfg.enabled !== false);
        setAlertOnAnomaly(alertCfg.alert_on_anomaly !== false);
        setAlertOnDecision(alertCfg.alert_on_decision !== false);
        setRecentAlerts(alertCfg.recent_alerts || []);
      }
    } catch (e: any) {
      setErrorMsg(e.message);
    }
  };

  const handleSaveAlerts = async (e: React.FormEvent) => {
    e.preventDefault();
    setAlertMsg(null);
    try {
      await api.updateAlertConfig({
        recipient_email: alertRecipient,
        sender_email: alertSender || alertRecipient,
        smtp_host: smtpHost,
        smtp_port: Number(smtpPort),
        smtp_password: smtpPassword,
        enabled: alertEnabled,
        alert_on_anomaly: alertOnAnomaly,
        alert_on_decision: alertOnDecision,
      });
      setSmtpPassword('');
      setAlertMsg(`Saved admin email alert settings (${alertRecipient}).`);
      loadData();
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const handleSendTestAlert = async () => {
    setAlertMsg(null);
    try {
      const res = await api.sendTestAlert();
      setAlertMsg(
        res.delivery_status === 'SENT'
          ? `Test alert email sent to ${res.recipient_email}.`
          : `Alert logged (${res.delivery_status}): ${res.error_detail || 'Configure Gmail App Password to send real emails.'}`
      );
      loadData();
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const handleSaveLLM = async (e: React.FormEvent) => {
    e.preventDefault();
    setLlmSavedMsg(null);
    try {
      await api.updateLLMConfig({
        provider: llmProvider,
        api_key: llmKey,
        model_name: llmModel,
        base_url: llmBaseUrl,
      });
      setLlmKey('');
      setLlmSavedMsg(`Saved ${llmProvider.toUpperCase()} (${llmModel}).`);
      const refreshed = await api.getLLMConfig();
      setLlmMasked(refreshed.api_key_masked || '');
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 15000);
    return () => clearInterval(timer);
  }, []);

  const handleRunOrchestrator = async () => {
    if (!selectedNodeId) return;
    setRunning(true);
    setErrorMsg(null);
    try {
      const res = await api.runOrchestrator(selectedNodeId, customNote || undefined);
      setActiveDecision(res);
      const dList = await api.getDecisions();
      if (Array.isArray(dList)) setDecisions(dList);
    } catch (e: any) {
      setErrorMsg(e.message);
    } finally {
      setRunning(false);
    }
  };

  const reports = activeDecision?.agent_reports || {};

  const fourAgents = [
    {
      key: 'workload_prediction_agent',
      title: 'Workload Prediction Agent',
      role: 'Forecast future CPU, RAM & demand trends',
      icon: TrendingUp,
      pill: reports.workload_prediction_agent
        ? `${reports.workload_prediction_agent.predicted_cpu_next_pct}% Next`
        : 'Standby',
    },
    {
      key: 'anomaly_detection_agent',
      title: 'Anomaly Detection Agent',
      role: 'Detect overload, SLA breaches & Z-score spikes',
      icon: AlertTriangle,
      pill: reports.anomaly_detection_agent
        ? reports.anomaly_detection_agent.severity
        : 'Standby',
    },
    {
      key: 'resource_optimization_agent',
      title: 'Resource Optimization Agent',
      role: 'Compute optimal vCPU, RAM, tier & wattage',
      icon: Cpu,
      pill: reports.resource_optimization_agent
        ? reports.resource_optimization_agent.recommended_action
        : 'Standby',
    },
    {
      key: 'cost_optimization_agent',
      title: 'Cost Optimization Agent',
      role: 'Analyze Free-Tier status & monthly cloud savings',
      icon: DollarSign,
      pill: reports.cost_optimization_agent
        ? `$${reports.cost_optimization_agent.current_monthly_usd}/mo`
        : 'Standby',
    },
  ];

  return (
    <div className="p-6 space-y-6 w-full">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white">AI Orchestrator Coordination Layer</h1>
          <p className="text-xs text-zinc-400 mt-0.5">
            Four independent specialist agents analyze actual monitoring telemetry and report to the Orchestrator coordination layer to resolve conflicts and explain decisions.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowAlertSettings((v) => !v)}
            className="px-3.5 py-1.5 rounded-md panel-card hover:bg-white/[0.04] text-xs font-medium text-zinc-200 flex items-center space-x-2"
          >
            <Mail className="w-3.5 h-3.5 text-emerald-400" />
            <span>Email Alerts ({alertRecipient})</span>
          </button>
          <button
            type="button"
            onClick={() => setShowLlmSettings((v) => !v)}
            className="px-3.5 py-1.5 rounded-md panel-card hover:bg-white/[0.04] text-xs font-medium text-zinc-200 flex items-center space-x-2"
          >
            <Settings className="w-3.5 h-3.5 text-blue-400" />
            <span>LLM Settings {llmMasked ? `(${llmProvider}: ${llmMasked})` : ''}</span>
          </button>
        </div>
      </div>

      {showAlertSettings && (
        <form onSubmit={handleSaveAlerts} className="panel-card rounded-lg p-4 space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-semibold text-white">Admin Email Notifications (Anomaly & Validate/Apply)</span>
              <p className="text-[11px] text-zinc-400">
                Alerts notify admin when monitoring triggers an anomaly (prompting to run the 4 agents) or when an optimization awaits Validate & Apply.
              </p>
            </div>
            <span className={`text-[11px] font-mono px-2 py-0.5 rounded border ${hasSmtpPass ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30' : 'bg-amber-500/15 text-amber-400 border-amber-500/30'}`}>
              {hasSmtpPass ? 'Gmail SMTP Password Saved' : 'App Password Optional (Logs Locally)'}
            </span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-5 gap-3">
            <div>
              <label className="text-zinc-400 block mb-1">Admin Alert Email</label>
              <input type="email" required value={alertRecipient} onChange={(e) => setAlertRecipient(e.target.value)} className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono" />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">SMTP Sender Gmail</label>
              <input type="email" value={alertSender} onChange={(e) => setAlertSender(e.target.value)} className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono" />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">SMTP Host : Port</label>
              <div className="flex gap-1.5">
                <input type="text" value={smtpHost} onChange={(e) => setSmtpHost(e.target.value)} className="flex-1 px-2.5 py-2 rounded-md panel-inset text-white font-mono" />
                <input type="number" value={smtpPort} onChange={(e) => setSmtpPort(Number(e.target.value))} className="w-16 px-2 py-2 rounded-md panel-inset text-white font-mono" />
              </div>
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">Gmail 16-Char App Password</label>
              <input type="password" value={smtpPassword} onChange={(e) => setSmtpPassword(e.target.value)} placeholder={hasSmtpPass ? 'Saved (leave blank)' : 'xxxx xxxx xxxx xxxx'} className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono" />
            </div>
            <div className="flex items-end gap-2">
              <button type="submit" className="px-3.5 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium flex items-center space-x-1">
                <Save className="w-3.5 h-3.5" />
                <span>Save</span>
              </button>
              <button type="button" onClick={handleSendTestAlert} className="px-3 py-2 rounded-md panel-inset hover:bg-white/[0.04] text-emerald-400 font-medium flex items-center space-x-1">
                <Send className="w-3.5 h-3.5" />
                <span>Test</span>
              </button>
            </div>
          </div>

          <div className="flex flex-wrap gap-5 text-zinc-300">
            <label className="flex items-center space-x-2 cursor-pointer">
              <input type="checkbox" checked={alertEnabled} onChange={(e) => setAlertEnabled(e.target.checked)} />
              <span>Enable Email Alerts</span>
            </label>
            <label className="flex items-center space-x-2 cursor-pointer">
              <input type="checkbox" checked={alertOnAnomaly} onChange={(e) => setAlertOnAnomaly(e.target.checked)} />
              <span>Alert when overload/SLA anomaly detected (Run 4 Agents)</span>
            </label>
            <label className="flex items-center space-x-2 cursor-pointer">
              <input type="checkbox" checked={alertOnDecision} onChange={(e) => setAlertOnDecision(e.target.checked)} />
              <span>Alert when scaling decision ready (Validate & Apply)</span>
            </label>
          </div>

          {alertMsg && <div className="text-emerald-400">{alertMsg}</div>}

          {recentAlerts.length > 0 && (
            <div className="panel-inset rounded-md p-3 space-y-1.5 max-h-36 overflow-y-auto font-mono text-[11px]">
              <div className="text-zinc-400 font-sans font-medium text-xs">Recent Alert Dispatches ({recentAlerts.length})</div>
              {recentAlerts.map((a) => (
                <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 text-zinc-300 border-t border-[#1e2433] pt-1">
                  <span>{a.subject} → {a.recipient_email}</span>
                  <span className={a.delivery_status === 'SENT' ? 'text-emerald-400' : a.delivery_status === 'FAILED' ? 'text-red-400' : 'text-amber-400'}>
                    {a.delivery_status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </form>
      )}

      {showLlmSettings && (
        <form onSubmit={handleSaveLLM} className="panel-card rounded-lg p-4 space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-white">Orchestrator Generative AI Engine</span>
            <div className="flex flex-wrap gap-1.5 text-[11px]">
              <button type="button" onClick={() => { setLlmProvider('groq'); setLlmModel('openai/gpt-oss-20b'); setLlmBaseUrl('https://api.groq.com/openai/v1'); }} className="px-2 py-1 rounded panel-inset text-zinc-200">Groq Free</button>
              <button type="button" onClick={() => { setLlmProvider('gemini'); setLlmModel('gemini-2.0-flash'); setLlmBaseUrl(''); }} className="px-2 py-1 rounded panel-inset text-zinc-200">Gemini Free</button>
              <button type="button" onClick={() => { setLlmProvider('ollama'); setLlmModel('llama3.2'); setLlmBaseUrl('http://localhost:11434'); }} className="px-2 py-1 rounded panel-inset text-zinc-200">Ollama Local</button>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <select value={llmProvider} onChange={(e) => setLlmProvider(e.target.value)} className="px-3 py-2 rounded-md panel-inset text-white">
              <option value="none">Deterministic Coordinator</option>
              <option value="groq">Groq API</option>
              <option value="gemini">Google Gemini API</option>
              <option value="openrouter">OpenRouter (:free)</option>
              <option value="ollama">Ollama Local</option>
            </select>
            <input type="text" value={llmModel} onChange={(e) => setLlmModel(e.target.value)} placeholder="Model Name" className="px-3 py-2 rounded-md panel-inset text-white font-mono" />
            <input type="password" value={llmKey} onChange={(e) => setLlmKey(e.target.value)} placeholder={llmMasked ? 'Leave blank to keep key' : 'API Key'} className="px-3 py-2 rounded-md panel-inset text-white font-mono" />
            <button type="submit" className="px-4 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium flex items-center justify-center space-x-1.5">
              <Save className="w-3.5 h-3.5" />
              <span>Save LLM</span>
            </button>
          </div>
          {llmSavedMsg && <div className="text-emerald-400">{llmSavedMsg}</div>}
        </form>
      )}

      {errorMsg && (
        <div className="px-4 py-2.5 rounded-md bg-red-500/10 border border-red-500/25 text-red-400 text-xs">
          {errorMsg}
        </div>
      )}

      {/* Orchestrator Input Bar */}
      <div className="panel-card rounded-lg p-4 grid grid-cols-1 md:grid-cols-12 gap-3 items-end text-xs">
        <div className="md:col-span-4">
          <label className="text-zinc-400 block mb-1">Target Node</label>
          <select
            value={selectedNodeId}
            onChange={(e) => setSelectedNodeId(e.target.value)}
            className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono focus:outline-none focus:border-blue-500"
          >
            {nodes.length === 0 && <option value="">No nodes registered yet</option>}
            {nodes.map((n) => (
              <option key={n.id} value={n.id}>
                {n.name} ({n.allocated_vcpus} vCPU / {n.allocated_ram_gb} GB)
              </option>
            ))}
          </select>
        </div>

        <div className="md:col-span-5">
          <label className="text-zinc-400 block mb-1">Optional Condition Note</label>
          <input
            type="text"
            value={customNote}
            onChange={(e) => setCustomNote(e.target.value)}
            placeholder="e.g. Incoming traffic is increasing, protect SLA latency"
            className="w-full px-3 py-2 rounded-md panel-inset text-white focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="md:col-span-3">
          <button
            disabled={running || !selectedNodeId}
            onClick={handleRunOrchestrator}
            className="w-full py-2 px-4 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium flex items-center justify-center space-x-1.5 disabled:opacity-40"
          >
            <Play className={`w-3.5 h-3.5 fill-current ${running ? 'animate-spin' : ''}`} />
            <span>{running ? 'Analyzing...' : 'Run AI Orchestrator'}</span>
          </button>
        </div>
      </div>

      {/* Four Specialist Agents Grid */}
      <div className="panel-card rounded-lg p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#1e2433]">
          <div className="flex items-center space-x-2">
            <Bot className="w-4 h-4 text-blue-400" />
            <span className="text-sm font-semibold text-white">4 Specialist Agents (Orchestrator Coordinated)</span>
          </div>
          {activeDecision && (
            <span className="text-[11px] font-mono text-zinc-400">
              Coordinator: {activeDecision.llm_provider} {activeDecision.llm_used ? '(LLM API)' : '(Rule Coordinator)'}
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {fourAgents.map((ag) => {
            const Icon = ag.icon;
            const rep = reports[ag.key];
            return (
              <div key={ag.key} className="panel-inset rounded-md p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2">
                    <Icon className="w-4 h-4 text-blue-400" />
                    <span className="text-sm font-medium text-white">{ag.title}</span>
                  </div>
                  <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#181e2c] text-zinc-300 border border-[#252d40]">
                    {ag.pill}
                  </span>
                </div>
                <div className="text-[11px] text-zinc-500">{ag.role}</div>
                <div className="text-xs text-zinc-300 leading-relaxed pt-2 border-t border-[#1e2433] min-h-[44px]">
                  {rep ? rep.summary : 'Awaiting monitoring telemetry analysis...'}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Central Orchestrator Decision & Explanation */}
      {activeDecision && (
        <div className="panel-card rounded-lg p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#1e2433]">
            <div className="flex items-center space-x-2.5">
              <span className="px-2.5 py-0.5 rounded text-xs font-mono font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                {activeDecision.recommended_action}
              </span>
              <span className="text-sm font-semibold text-white">
                {activeDecision.node_name} → {activeDecision.target_vcpus} vCPU / {activeDecision.target_ram_gb} GB RAM
              </span>
            </div>

            <button
              onClick={() => onNavigate('allocation')}
              className="px-3.5 py-1.5 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium text-xs flex items-center space-x-1.5"
            >
              <span>Review in Resource Scaling</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="panel-inset rounded-md p-4 space-y-1">
            <div className="text-[11px] font-mono uppercase text-zinc-400">Orchestrator Explanation</div>
            <p className="text-xs text-zinc-200 leading-relaxed">{activeDecision.explanation}</p>
          </div>

          {reports.anomaly_detection_agent?.component_analysis && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs font-mono">
              {(() => {
                const ca = reports.anomaly_detection_agent.component_analysis;
                return (
                  <>
                    <div className="panel-inset rounded-md p-3 space-y-1">
                      <div className="text-[10px] text-zinc-400 uppercase">Compute (CPU)</div>
                      <div className="text-sm font-semibold text-white">{ca.cpu?.value_pct ?? 0}% <span className="text-[10px] text-zinc-400 font-normal">(avg {ca.cpu?.avg_pct ?? 0}%)</span></div>
                      <div className={`text-[10px] ${ca.cpu?.status === 'CRITICAL' ? 'text-red-400' : ca.cpu?.status === 'WARNING' ? 'text-amber-400' : 'text-emerald-400'}`}>{ca.cpu?.status}</div>
                    </div>
                    <div className="panel-inset rounded-md p-3 space-y-1">
                      <div className="text-[10px] text-zinc-400 uppercase">Memory (RAM)</div>
                      <div className="text-sm font-semibold text-white">{ca.ram?.value_pct ?? 0}% <span className="text-[10px] text-zinc-400 font-normal">(avg {ca.ram?.avg_pct ?? 0}%)</span></div>
                      <div className={`text-[10px] ${ca.ram?.status === 'CRITICAL' ? 'text-red-400' : ca.ram?.status === 'WARNING' ? 'text-amber-400' : 'text-emerald-400'}`}>{ca.ram?.status}</div>
                    </div>
                    <div className="panel-inset rounded-md p-3 space-y-1">
                      <div className="text-[10px] text-zinc-400 uppercase">Network I/O</div>
                      <div className="text-sm font-semibold text-white">{ca.network?.value_mbps ?? 0} Mbps</div>
                      <div className={`text-[10px] ${ca.network?.status === 'WARNING' ? 'text-amber-400' : 'text-emerald-400'}`}>{ca.network?.status}</div>
                    </div>
                    <div className="panel-inset rounded-md p-3 space-y-1">
                      <div className="text-[10px] text-zinc-400 uppercase">Latency & SLA</div>
                      <div className="text-sm font-semibold text-white">{ca.latency_sla?.value_ms ?? 0}ms <span className="text-[10px] text-zinc-400 font-normal">/ {ca.latency_sla?.sla_target_ms ?? 0}ms</span></div>
                      <div className={`text-[10px] ${ca.latency_sla?.status === 'CRITICAL' ? 'text-red-400' : ca.latency_sla?.status === 'WARNING' ? 'text-amber-400' : 'text-emerald-400'}`}>{ca.latency_sla?.compliance_pct ?? 100}% compliant</div>
                    </div>
                  </>
                );
              })()}
            </div>
          )}

          {reports.provenance && (
            <div className="panel-inset rounded-md p-3.5 space-y-1.5 text-[11px] font-mono">
              <div className="uppercase text-zinc-400 font-sans font-semibold text-xs">
                Metric Provenance & Formulas
              </div>
              <div className="text-zinc-300">Source: {reports.provenance.telemetry_source}</div>
              <div className="text-zinc-400">Cost: {reports.provenance.cost_source} | {reports.provenance.cost_formula}</div>
              <div className="text-zinc-400">Energy: {reports.provenance.energy_formula}</div>
              <div className="text-zinc-400">Forecast: {reports.provenance.forecast_model}</div>
            </div>
          )}

          <div className="space-y-2">
            <div className="text-xs font-medium text-zinc-300 flex items-center space-x-1.5">
              <GitMerge className="w-3.5 h-3.5 text-blue-400" />
              <span>Resolved Agent Conflicts</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {(activeDecision.conflicts_resolved || []).map((c, i) => (
                <div key={i} className="panel-inset rounded-md p-3 space-y-1 text-xs">
                  <div className="font-medium text-white">{c.conflict}</div>
                  <div className="text-[11px] font-mono text-amber-400">{c.agents_involved}</div>
                  <div className="text-zinc-400">{c.resolution}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {decisions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {decisions.map((d) => (
            <button
              key={d.id}
              onClick={() => setActiveDecision(d)}
              className={`px-3 py-1.5 rounded-md text-xs font-mono border ${
                activeDecision?.id === d.id
                  ? 'bg-blue-600/15 border-blue-500 text-blue-300'
                  : 'panel-card text-zinc-400 hover:text-white'
              }`}
            >
              {d.node_name} • {d.recommended_action} [{d.status}]
            </button>
          ))}
        </div>
      )}
    </div>
  );
};
