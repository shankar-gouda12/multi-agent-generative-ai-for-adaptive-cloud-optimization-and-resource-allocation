import React, { useState, useEffect } from 'react';
import {
  KeyRound,
  Save,
  ShieldCheck,
  Server,
  Activity,
  Terminal,
  Send,
  Copy,
  CheckCircle2,
  UserPlus,
  RefreshCw,
  Upload,
  Globe,
  Trash2,
  RotateCcw
} from 'lucide-react';
import { api } from '../lib/api';
import { CloudNode } from '../types';
import { MultiCloudProviderPanel } from './MultiCloudProviderPanel';

export const AWSConfigView: React.FC<{ providerMode?: 'AWS' | 'GCP' | 'AZURE' }> = ({
  providerMode = 'AWS',
}) => {
  const cloudTab = providerMode;
  const [awsRegion, setAwsRegion] = useState('us-east-1');
  const [accessKeyId, setAccessKeyId] = useState('');
  const [secretAccessKey, setSecretAccessKey] = useState('');
  const [sessionToken, setSessionToken] = useState('');
  const [useDefaultProfile, setUseDefaultProfile] = useState(false);
  const [iamRoleArn, setIamRoleArn] = useState('');
  const [ec2InstanceId, setEc2InstanceId] = useState('');
  const [ec2IpAddress, setEc2IpAddress] = useState('');
  const [endpointUrl, setEndpointUrl] = useState('');
  const [sshUsername, setSshUsername] = useState('ubuntu');
  const [sshPort, setSshPort] = useState(22);
  const [sshPrivateKeyPem, setSshPrivateKeyPem] = useState('');
  const [useSudoAdmin, setUseSudoAdmin] = useState(true);
  const [automationEnabled, setAutomationEnabled] = useState(false);

  const [hasCreds, setHasCreds] = useState(false);
  const [maskedKey, setMaskedKey] = useState('');
  const [hasSshKey, setHasSshKey] = useState(false);
  const [policyDoc, setPolicyDoc] = useState<any>(null);

  const [iamUserName, setIamUserName] = useState('aethercloud-automation');
  const [createNewKey, setCreateNewKey] = useState(false);
  const [provisionResult, setProvisionResult] = useState<any>(null);

  const [ec2List, setEc2List] = useState<any[]>([]);
  const [sshCommand, setSshCommand] = useState('uptime && free -m');
  const [sshOutput, setSshOutput] = useState<any>(null);

  const [trafficUrl, setTrafficUrl] = useState('');
  const [trafficRequests, setTrafficRequests] = useState(25);
  const [trafficConcurrency, setTrafficConcurrency] = useState(5);
  const [trafficMethod, setTrafficMethod] = useState('GET');
  const [trafficSlaMs, setTrafficSlaMs] = useState(300);
  const [trafficResult, setTrafficResult] = useState<any>(null);

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lifecycleNotice, setLifecycleNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [copiedPolicy, setCopiedPolicy] = useState(false);
  const [registeredApps, setRegisteredApps] = useState<CloudNode[]>([]);
  const [probeUrl, setProbeUrl] = useState('');
  const [monitorEnabled, setMonitorEnabled] = useState(false);
  const [monitorInterval, setMonitorInterval] = useState(30);
  const [autoRunAgents, setAutoRunAgents] = useState(true);
  const [monitorCycles, setMonitorCycles] = useState(0);
  const [monitorStatusText, setMonitorStatusText] = useState('IDLE');

  const loadConfig = async () => {
    try {
      const [cfg, nodes, mon] = await Promise.all([
        api.getAWSConfig(),
        api.getNodes(),
        api.getMonitorStatus().catch(() => null),
      ]);
      setAwsRegion(cfg.aws_region || 'us-east-1');
      setUseDefaultProfile(Boolean(cfg.use_default_profile));
      setIamRoleArn(cfg.iam_role_arn || '');
      setEc2InstanceId(cfg.ec2_instance_id || '');
      setEc2IpAddress(cfg.ec2_ip_address || '');
      setEndpointUrl(cfg.endpoint_url || '');
      setTrafficUrl(cfg.endpoint_url || (cfg.ec2_ip_address ? `http://${cfg.ec2_ip_address}` : ''));
      setProbeUrl(cfg.endpoint_url || (cfg.ec2_ip_address ? `http://${cfg.ec2_ip_address}` : ''));
      setSshUsername(cfg.ssh_username || 'ubuntu');
      setSshPort(cfg.ssh_port || 22);
      setUseSudoAdmin(cfg.use_sudo_admin !== false);
      setAutomationEnabled(Boolean(cfg.automation_enabled));
      setHasCreds(Boolean(cfg.has_aws_credentials));
      setMaskedKey(cfg.aws_access_key_masked || '');
      setHasSshKey(Boolean(cfg.has_ssh_key));
      setPolicyDoc(cfg.recommended_iam_policy || null);
      if (Array.isArray(nodes)) setRegisteredApps(nodes);
      if (mon) {
        setMonitorEnabled(Boolean(mon.enabled));
        setMonitorInterval(mon.interval_seconds || 30);
        setAutoRunAgents(mon.auto_run_agents !== false);
        setMonitorCycles(mon.total_cycles || 0);
        setMonitorStatusText(mon.last_status || 'IDLE');
      }
    } catch (e: any) {
      setErrorMsg(e.message);
    }
  };

  useEffect(() => {
    loadConfig();
    const timer = setInterval(loadConfig, 15000);
    return () => clearInterval(timer);
  }, []);

  const handleToggleAutoMonitor = async (nextEnabled: boolean, nextInterval = monitorInterval, nextAutoAgents = autoRunAgents) => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.updateMonitorConfig({
        enabled: nextEnabled,
        interval_seconds: Number(nextInterval),
        auto_run_agents: nextAutoAgents,
      });
      setMonitorEnabled(nextEnabled);
      setMonitorInterval(Number(nextInterval));
      setAutoRunAgents(nextAutoAgents);
      setStatusMsg(
        nextEnabled
          ? `Autonomous Live Monitoring enabled (every ${nextInterval}s, auto 4-agent analysis ${nextAutoAgents ? 'ON' : 'OFF'}).`
          : 'Autonomous Live Monitoring paused.'
      );
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRunMonitorNow = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.runMonitorNow();
      setStatusMsg(
        res.status === 'COLLECTED'
          ? `Monitor Cycle Complete: ${res.node_name} -> CPU ${res.cpu_percent}%, RAM ${res.ram_percent}%, Latency ${res.execution_time_ms}ms${res.auto_decision_id ? ' (4 Agents Triggered)' : ''}.`
          : `Monitor Cycle: ${res.reason || res.status}`
      );
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.updateAWSConfig({
        aws_region: awsRegion,
        aws_access_key_id: accessKeyId,
        aws_secret_access_key: secretAccessKey,
        aws_session_token: sessionToken,
        use_default_profile: useDefaultProfile,
        iam_role_arn: iamRoleArn,
        ec2_instance_id: ec2InstanceId,
        ec2_ip_address: ec2IpAddress,
        endpoint_url: endpointUrl || (ec2IpAddress ? `http://${ec2IpAddress}` : ''),
        ssh_username: sshUsername,
        ssh_port: Number(sshPort),
        ssh_private_key_pem: sshPrivateKeyPem,
        use_sudo_admin: useSudoAdmin,
        automation_enabled: automationEnabled,
      });
      setAccessKeyId('');
      setSecretAccessKey('');
      setSessionToken('');
      setSshPrivateKeyPem('');
      setStatusMsg('Saved AWS IAM, SSH key, and EC2 endpoint configuration.');
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handlePemUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setSshPrivateKeyPem(reader.result);
        setStatusMsg(`Loaded SSH key file '${file.name}'. Click Save Configuration to store it.`);
      }
    };
    reader.readAsText(file);
  };

  const handleTestIAM = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.testAWSIAM();
      setStatusMsg(`IAM Connected: ${res.arn} (Account ${res.account_id}, Region ${res.region})`);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleProvisionIAM = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.provisionAWSIAM({
        iam_user_name: iamUserName,
        policy_name: 'AetherCloudAutomationPolicy',
        create_access_key: createNewKey,
      });
      setProvisionResult(res);
      setStatusMsg(`IAM user '${res.iam_user_name}' linked with policy ${res.policy_arn}.`);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDiscoverEC2 = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.listAWSEC2();
      setEc2List(res.instances || []);
      setStatusMsg(`Discovered ${(res.instances || []).length} EC2 instance(s) in ${awsRegion}.`);
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCollectEC2 = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.collectAWSEC2();
      setStatusMsg(
        `Collected EC2 metrics for '${res.node_name}': CPU ${res.cpu_percent}%, RAM ${res.ram_percent}%, Latency ${res.execution_time_ms}ms.`
      );
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleProbeAppUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!probeUrl.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.probeWebsite({ url: probeUrl.trim(), provider: cloudTab, sla_target_ms: Number(trafficSlaMs) });
      setStatusMsg(
        `Probed deployed app ${res.url} -> HTTP ${res.http_status}, Latency ${res.latency_ms} ms, ${res.throughput_mbps} Mbps.`
      );
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteApp = async (id: string) => {
    try {
      await api.deleteNode(id);
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const handleClearAllApps = async () => {
    try {
      await api.resetAllData();
      setStatusMsg('Cleared all registered cloud app telemetry (AWS & LLM credentials kept).');
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    }
  };

  const handleLifecycle = async (action: 'START' | 'STOP' | 'REBOOT') => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    setLifecycleNotice(null);
    try {
      const res = await api.runAWSEC2Action({ action });
      const msg = `EC2 ${res.instance_id} (${res.region}): ${res.status}`;
      setStatusMsg(msg);
      setLifecycleNotice({ ok: true, text: msg });
    } catch (err: any) {
      setErrorMsg(err.message);
      setLifecycleNotice({ ok: false, text: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleRunSSHCommand = async () => {
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await api.runAWSEC2Action({ action: 'SSH_EXEC', ssh_command: sshCommand });
      setSshOutput(res);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSendTraffic = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.sendAWSTraffic({
        target_url: trafficUrl,
        requests_count: Number(trafficRequests),
        concurrency: Number(trafficConcurrency),
        method: trafficMethod,
        sla_target_ms: Number(trafficSlaMs),
      });
      setTrafficResult(res);
      if (res.target_url) {
        setTrafficUrl(res.target_url);
      }
      setStatusMsg(
        `Sent ${res.requests_sent} requests to ${res.target_url} (Avg ${res.avg_latency_ms} ms, P95 ${res.p95_latency_ms} ms, ${res.rps} RPS${
          res.ssh_cpu_percent !== null && res.ssh_cpu_percent !== undefined
            ? `, EC2 CPU ${res.ssh_cpu_percent}% saved to telemetry — run AI Orchestrator directly`
            : ''
        }).`
      );
      loadConfig();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const filteredApps = registeredApps.filter((a) => a.provider === cloudTab);

  const pageMeta = {
    AWS: {
      title: 'AWS Configuration & Free-Tier EC2 Automation',
      subtitle: 'Active demo environment: configure IAM credentials, admin SSH (.pem), EC2 discovery, and endpoint traffic.',
    },
    GCP: {
      title: 'Google Cloud (GCP) Configuration',
      subtitle: 'Configure GCP Project ID, Service Account JSON, Compute Engine IP, and SSH admin key for paid cloud workloads.',
    },
    AZURE: {
      title: 'Microsoft Azure Configuration',
      subtitle: 'Configure Azure Subscription, Service Principal, Resource Group, VM IP, and SSH admin key for paid cloud workloads.',
    },
  }[cloudTab];

  return (
    <div className="p-6 space-y-6 w-full">
      <div>
        <h1 className="text-xl font-semibold text-white">{pageMeta.title}</h1>
        <p className="text-xs text-zinc-400 mt-0.5">{pageMeta.subtitle}</p>
      </div>

      {cloudTab === 'GCP' && (
        <MultiCloudProviderPanel provider="gcp" onTelemetryUpdated={loadConfig} />
      )}

      {cloudTab === 'AZURE' && (
        <MultiCloudProviderPanel provider="azure" onTelemetryUpdated={loadConfig} />
      )}

      {cloudTab === 'AWS' && (
        <>
          {statusMsg && (
            <div className="px-4 py-2.5 rounded-md bg-emerald-500/10 border border-emerald-500/25 text-emerald-400 text-xs">
              {statusMsg}
            </div>
          )}
          {errorMsg && (
            <div className="px-4 py-2.5 rounded-md bg-red-500/10 border border-red-500/25 text-red-400 text-xs">
              {errorMsg}
            </div>
          )}

      {/* Autonomous Continuous Monitor Bar */}
      <div className="panel-card rounded-lg p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center space-x-2">
            <span className={`w-2 h-2 rounded-full ${monitorEnabled ? 'bg-emerald-500' : 'bg-zinc-500'}`} />
            <h2 className="text-sm font-semibold text-white">Autonomous Live Monitoring & Auto-Analysis</h2>
          </div>
          <p className="text-xs text-zinc-400">
            Automates live EC2 metrics collection (SSH CPU/RAM/Net + HTTP health) every {monitorInterval}s. Enable <strong>Auto-Run 4 Agents</strong> to also run the agents automatically &amp; email <code className="font-mono text-zinc-300">oxyshankar@gmail.com</code> (with cooldown protection).
          </p>
          <div className="text-[11px] font-mono text-zinc-500">
            Cycles: {monitorCycles} • Last Status: {monitorStatusText}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs">
          <select
            value={monitorInterval}
            onChange={(e) => handleToggleAutoMonitor(monitorEnabled, Number(e.target.value), autoRunAgents)}
            className="px-2.5 py-1.5 rounded-md panel-inset text-white font-mono"
          >
            <option value={15}>Every 15s</option>
            <option value={30}>Every 30s</option>
            <option value={60}>Every 60s</option>
          </select>

          <label className="flex items-center space-x-1.5 text-zinc-300 cursor-pointer px-2">
            <input
              type="checkbox"
              checked={autoRunAgents}
              onChange={(e) => handleToggleAutoMonitor(monitorEnabled, monitorInterval, e.target.checked)}
            />
            <span>Auto-Run 4 Agents</span>
          </label>

          <button
            type="button"
            disabled={busy}
            onClick={() => handleToggleAutoMonitor(!monitorEnabled)}
            className={`px-3.5 py-1.5 rounded-md font-medium ${
              monitorEnabled
                ? 'bg-emerald-600 hover:bg-emerald-500 text-white'
                : 'bg-blue-600 hover:bg-blue-500 text-white'
            }`}
          >
            {monitorEnabled ? 'Auto-Monitor: ON' : 'Enable Auto-Monitor'}
          </button>

          <button
            type="button"
            disabled={busy}
            onClick={handleRunMonitorNow}
            className="px-3 py-1.5 rounded-md panel-inset hover:bg-white/[0.04] text-zinc-200 font-medium"
          >
            Run Cycle Now
          </button>
        </div>
      </div>

      {/* Main AWS IAM + SSH Configuration Form */}
      <form onSubmit={handleSave} className="panel-card rounded-lg p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#1e2433]">
          <div className="flex items-center space-x-2">
            <KeyRound className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-white">AWS IAM & SSH Credentials</h2>
          </div>
          <div className="flex items-center gap-2 text-[11px] font-mono">
            {hasCreds && (
              <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                IAM Key: {maskedKey || 'Default Profile'}
              </span>
            )}
            {hasSshKey && (
              <span className="px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
                SSH PEM Stored
              </span>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div>
            <label className="text-zinc-400 block mb-1">AWS Region</label>
            <input
              type="text"
              value={awsRegion}
              onChange={(e) => setAwsRegion(e.target.value)}
              placeholder="us-east-1"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">IAM Access Key ID</label>
            <input
              type="password"
              value={accessKeyId}
              onChange={(e) => setAccessKeyId(e.target.value)}
              placeholder={hasCreds ? 'Leave blank to keep stored key' : 'AKIA...'}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">IAM Secret Access Key</label>
            <input
              type="password"
              value={secretAccessKey}
              onChange={(e) => setSecretAccessKey(e.target.value)}
              placeholder={hasCreds ? 'Leave blank to keep secret' : 'Secret key'}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono focus:outline-none focus:border-blue-500"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">Session Token (Optional STS)</label>
            <input
              type="password"
              value={sessionToken}
              onChange={(e) => setSessionToken(e.target.value)}
              placeholder="Optional temporary token"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div className="md:col-span-2">
            <label className="text-zinc-400 block mb-1">IAM Role ARN to Assume (Optional)</label>
            <input
              type="text"
              value={iamRoleArn}
              onChange={(e) => setIamRoleArn(e.target.value)}
              placeholder="arn:aws:iam::123456789012:role/AetherCloudAutomationRole"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
        </div>

        {/* EC2 Target & SSH Config */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs pt-2 border-t border-[#1e2433]">
          <div>
            <label className="text-zinc-400 block mb-1">EC2 Instance ID</label>
            <input
              type="text"
              value={ec2InstanceId}
              onChange={(e) => setEc2InstanceId(e.target.value)}
              placeholder="i-0123456789abcdef0"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">EC2 Public IP Address</label>
            <input
              type="text"
              value={ec2IpAddress}
              onChange={(e) => setEc2IpAddress(e.target.value)}
              placeholder="e.g. 54.210.12.34"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">SSH Username</label>
            <input
              type="text"
              value={sshUsername}
              onChange={(e) => setSshUsername(e.target.value)}
              placeholder="ubuntu"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">SSH Port</label>
            <input
              type="number"
              value={sshPort}
              onChange={(e) => setSshPort(Number(e.target.value))}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div className="md:col-span-4">
            <label className="text-zinc-400 block mb-1">Traffic Endpoint URL (Used to send HTTP load to EC2)</label>
            <input
              type="text"
              value={endpointUrl}
              onChange={(e) => setEndpointUrl(e.target.value)}
              placeholder="http://54.210.12.34:80/health"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
        </div>

        {/* SSH PEM Key Box */}
        <div className="space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="text-zinc-400">SSH Private Key (.pem / OpenSSH)</label>
            <label className="px-2.5 py-1 rounded panel-inset text-zinc-200 hover:border-blue-500 cursor-pointer flex items-center space-x-1.5">
              <Upload className="w-3 h-3 text-blue-400" />
              <span>Upload .pem File</span>
              <input type="file" accept=".pem,.key,.txt" onChange={handlePemUpload} className="hidden" />
            </label>
          </div>
          <textarea
            rows={4}
            value={sshPrivateKeyPem}
            onChange={(e) => setSshPrivateKeyPem(e.target.value)}
            placeholder={hasSshKey ? 'SSH Private Key is securely saved. Paste a new key only if replacing it.' : '-----BEGIN RSA PRIVATE KEY-----\n...'}
            className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono text-[11px] focus:outline-none focus:border-blue-500"
          />
        </div>

        <div className="flex flex-wrap items-center gap-6 text-xs text-zinc-300">
          <label className="flex items-center space-x-2 cursor-pointer">
            <input
              type="checkbox"
              checked={useSudoAdmin}
              onChange={(e) => setUseSudoAdmin(e.target.checked)}
              className="rounded border-zinc-600 bg-[#0b0e14]"
            />
            <span>Use Admin Privileges (<code className="font-mono text-zinc-200">sudo -n</code>) on SSH commands</span>
          </label>
          <label className="flex items-center space-x-2 cursor-pointer">
            <input
              type="checkbox"
              checked={useDefaultProfile}
              onChange={(e) => setUseDefaultProfile(e.target.checked)}
              className="rounded border-zinc-600 bg-[#0b0e14]"
            />
            <span>Fallback to Local AWS CLI Profile</span>
          </label>
          <label className="flex items-center space-x-2 cursor-pointer">
            <input
              type="checkbox"
              checked={automationEnabled}
              onChange={(e) => setAutomationEnabled(e.target.checked)}
              className="rounded border-zinc-600 bg-[#0b0e14]"
            />
            <span>Enable Real EC2 Resizing when clicking Validate & Apply</span>
          </label>
        </div>

        <div className="flex flex-wrap gap-2.5 pt-1">
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium text-xs flex items-center space-x-1.5 disabled:opacity-40"
          >
            <Save className="w-3.5 h-3.5" />
            <span>Save Configuration</span>
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleTestIAM}
            className="px-3.5 py-2 rounded-md panel-inset hover:bg-white/[0.04] text-zinc-200 text-xs font-medium flex items-center space-x-1.5"
          >
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span>Test IAM Connection</span>
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleDiscoverEC2}
            className="px-3.5 py-2 rounded-md panel-inset hover:bg-white/[0.04] text-zinc-200 text-xs font-medium flex items-center space-x-1.5"
          >
            <RefreshCw className="w-3.5 h-3.5 text-blue-400" />
            <span>Discover EC2 Instances</span>
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleCollectEC2}
            className="px-3.5 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium flex items-center space-x-1.5"
          >
            <Activity className="w-3.5 h-3.5" />
            <span>Collect Live EC2 Telemetry</span>
          </button>
        </div>
      </form>

      {/* Discovered EC2 Instances */}
      {ec2List.length > 0 && (
        <div className="panel-card rounded-lg overflow-hidden">
          <div className="px-5 py-3 border-b border-[#1e2433] flex items-center space-x-2 text-xs font-semibold text-white">
            <Server className="w-4 h-4 text-blue-400" />
            <span>AWS EC2 Instances in {awsRegion}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-[#0f131c] text-zinc-400 text-[10px] uppercase">
                <tr>
                  <th className="py-2 px-4">Instance ID</th>
                  <th className="py-2 px-4">Name</th>
                  <th className="py-2 px-4">Type</th>
                  <th className="py-2 px-4">State</th>
                  <th className="py-2 px-4">Public IP</th>
                  <th className="py-2 px-4 text-right">Select</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2433]">
                {ec2List.map((inst) => (
                  <tr key={inst.instance_id} className="hover:bg-white/[0.02]">
                    <td className="py-2.5 px-4 text-white">{inst.instance_id}</td>
                    <td className="py-2.5 px-4 text-zinc-300">{inst.name}</td>
                    <td className="py-2.5 px-4 text-zinc-300">{inst.instance_type}</td>
                    <td className="py-2.5 px-4 text-emerald-400">{inst.state}</td>
                    <td className="py-2.5 px-4 text-zinc-300">{inst.public_ip || '—'}</td>
                    <td className="py-2.5 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => {
                          setEc2InstanceId(inst.instance_id || '');
                          setEc2IpAddress(inst.public_ip || '');
                          if (inst.public_ip) {
                            const existing = (endpointUrl || trafficUrl || '').trim();
                            let nextUrl = `http://${inst.public_ip}`;
                            if (existing) {
                              try {
                                const parsed = new URL(existing.includes('://') ? existing : `http://${existing}`);
                                parsed.hostname = inst.public_ip;
                                nextUrl = parsed.toString().replace(/\/$/, existing.endsWith('/') ? '/' : '');
                              } catch {
                                nextUrl = `http://${inst.public_ip}`;
                              }
                            }
                            setEndpointUrl(nextUrl);
                            setTrafficUrl(nextUrl);
                            setProbeUrl(nextUrl);
                          }
                        }}
                        className="px-2.5 py-1 rounded bg-blue-600/20 text-blue-300 border border-blue-500/40"
                      >
                        Use Target
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Traffic Generator + EC2 Lifecycle / SSH Admin */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form onSubmit={handleSendTraffic} className="panel-card rounded-lg p-5 space-y-4">
          <div className="flex items-center space-x-2 border-b border-[#1e2433] pb-2.5">
            <Send className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-white">Send Traffic to EC2 Endpoint</h2>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs">
            <div className="col-span-2">
              <label className="text-zinc-400 block mb-1">EC2 IP Address or Full URL</label>
              <input
                type="text"
                required
                value={trafficUrl}
                onChange={(e) => setTrafficUrl(e.target.value)}
                placeholder="http://54.210.12.34:80"
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">Requests (1–500)</label>
              <input
                type="number"
                min={1}
                max={500}
                value={trafficRequests}
                onChange={(e) => setTrafficRequests(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">Concurrency (1–30)</label>
              <input
                type="number"
                min={1}
                max={30}
                value={trafficConcurrency}
                onChange={(e) => setTrafficConcurrency(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">HTTP Method</label>
              <select
                value={trafficMethod}
                onChange={(e) => setTrafficMethod(e.target.value)}
                className="w-full px-3 py-2 rounded-md panel-inset text-white"
              >
                <option value="GET">GET</option>
                <option value="POST">POST</option>
                <option value="HEAD">HEAD</option>
              </select>
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">SLA Ceiling (ms)</label>
              <input
                type="number"
                min={20}
                value={trafficSlaMs}
                onChange={(e) => setTrafficSlaMs(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={busy || !trafficUrl.trim()}
            className="w-full py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium text-xs flex items-center justify-center space-x-1.5 disabled:opacity-40"
          >
            <Send className="w-3.5 h-3.5" />
            <span>Send Live Traffic & Save Latency Telemetry</span>
          </button>

          {trafficResult && (
            <div className="panel-inset rounded-md p-3 text-[11px] font-mono space-y-1.5 text-zinc-300">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                <div>Latency Avg: <span className="text-white">{trafficResult.avg_latency_ms}ms</span></div>
                <div>Latency P95: <span className="text-white">{trafficResult.p95_latency_ms}ms</span></div>
                <div>Throughput: <span className="text-white">{trafficResult.throughput_mbps} Mbps</span></div>
                <div>Client RPS: <span className="text-white">{trafficResult.rps}/s</span></div>
              </div>
              {trafficResult.ssh_cpu_percent !== null && trafficResult.ssh_cpu_percent !== undefined && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-blue-300 pt-1 border-t border-[#1e2433]">
                  <div>
                    CPU Avg/Peak:{' '}
                    <span className="text-white">
                      {trafficResult.ssh_cpu_percent}% / {trafficResult.ssh_cpu_peak_percent ?? trafficResult.ssh_cpu_percent}%
                    </span>
                  </div>
                  <div>
                    CPU Split:{' '}
                    <span className="text-zinc-200">
                      usr {trafficResult.ssh_user_cpu_percent ?? 0}% | sys {trafficResult.ssh_system_cpu_percent ?? 0}%
                    </span>
                  </div>
                  <div>
                    RAM / Load:{' '}
                    <span className="text-white">
                      {trafficResult.ssh_ram_percent}% | {trafficResult.ssh_load_avg_1m ?? 0}
                    </span>
                  </div>
                  <div>
                    App RPS / Total:{' '}
                    <span className="text-emerald-300">
                      {trafficResult.app_recent_rps ?? 0}/s ({trafficResult.app_total_requests ?? 0})
                    </span>
                  </div>
                </div>
              )}
              <div>HTTP Statuses: 2xx={trafficResult.status_counts?.['2xx'] || 0}, 4xx={trafficResult.status_counts?.['4xx'] || 0}, 5xx={trafficResult.status_counts?.['5xx'] || 0}, Err={trafficResult.status_counts?.error || 0}</div>
              {trafficResult.sample_error && <div className="text-red-400">Error sample: {trafficResult.sample_error}</div>}
            </div>
          )}
        </form>

        {/* Remote Admin SSH + EC2 Power Controls */}
        <div className="panel-card rounded-lg p-5 space-y-4">
          <div className="flex items-center space-x-2 border-b border-[#1e2433] pb-2.5">
            <Terminal className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-white">EC2 Lifecycle & SSH Admin Execution</h2>
          </div>

          <div className="flex flex-wrap gap-2 text-xs">
            <button
              type="button"
              disabled={busy}
              onClick={() => handleLifecycle('START')}
              className="px-3 py-1.5 rounded bg-emerald-600/20 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-600/30"
            >
              Start EC2
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => handleLifecycle('REBOOT')}
              className="px-3 py-1.5 rounded bg-amber-600/20 text-amber-300 border border-amber-500/30 hover:bg-amber-600/30"
            >
              Reboot EC2
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => handleLifecycle('STOP')}
              className="px-3 py-1.5 rounded bg-red-600/20 text-red-300 border border-red-500/30 hover:bg-red-600/30"
            >
              Stop EC2
            </button>
          </div>

          {lifecycleNotice && (
            <div className={`px-3 py-2 rounded text-xs font-mono border ${lifecycleNotice.ok ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-400' : 'bg-red-500/10 border-red-500/30 text-red-400'}`}>
              {lifecycleNotice.text}
            </div>
          )}

          <div className="space-y-2 text-xs">
            <label className="text-zinc-400 block">Run SSH Command ({useSudoAdmin ? 'with sudo -n' : 'standard user'})</label>
            <div className="flex gap-2">
              <input
                type="text"
                value={sshCommand}
                onChange={(e) => setSshCommand(e.target.value)}
                className="flex-1 px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
              <button
                type="button"
                disabled={busy}
                onClick={handleRunSSHCommand}
                className="px-3.5 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium"
              >
                Run
              </button>
            </div>
          </div>

          {sshOutput && (
            <pre className="panel-inset rounded-md p-3 font-mono text-[11px] text-zinc-200 max-h-40 overflow-y-auto whitespace-pre-wrap">
              $ {sshOutput.command} (exit {sshOutput.exit_code}){'\n'}
              {sshOutput.stdout || sshOutput.stderr}
            </pre>
          )}
        </div>
      </div>

      {/* IAM Automation User Provisioner */}
      <div className="panel-card rounded-lg p-5 space-y-4">
        <div className="flex items-center justify-between border-b border-[#1e2433] pb-2.5">
          <div className="flex items-center space-x-2">
            <UserPlus className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-white">AWS IAM Automation Provisioning & Policy</h2>
          </div>
          {policyDoc && (
            <button
              type="button"
              onClick={() => {
                navigator.clipboard.writeText(JSON.stringify(policyDoc, null, 2));
                setCopiedPolicy(true);
                setTimeout(() => setCopiedPolicy(false), 2000);
              }}
              className="px-2.5 py-1 rounded panel-inset text-xs text-zinc-300 flex items-center space-x-1"
            >
              {copiedPolicy ? <CheckCircle2 className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
              <span>{copiedPolicy ? 'Copied Policy' : 'Copy IAM Policy JSON'}</span>
            </button>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end text-xs">
          <div className="md:col-span-5">
            <label className="text-zinc-400 block mb-1">Dedicated IAM Automation User</label>
            <input
              type="text"
              value={iamUserName}
              onChange={(e) => setIamUserName(e.target.value)}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div className="md:col-span-4 pb-2">
            <label className="flex items-center space-x-2 text-zinc-300 cursor-pointer">
              <input
                type="checkbox"
                checked={createNewKey}
                onChange={(e) => setCreateNewKey(e.target.checked)}
              />
              <span>Create Access Key for new IAM user</span>
            </label>
          </div>
          <div className="md:col-span-3">
            <button
              type="button"
              disabled={busy}
              onClick={handleProvisionIAM}
              className="w-full py-2 px-3 rounded-md panel-inset hover:border-blue-500 text-white font-medium"
            >
              Create & Attach Policy
            </button>
          </div>
        </div>

        {provisionResult?.generated_keys && (
          <div className="p-3 rounded-md bg-amber-500/10 border border-amber-500/30 text-xs font-mono text-amber-300 space-y-1">
            <div>Store these generated IAM credentials securely (shown once):</div>
            <div>AccessKeyId: {provisionResult.generated_keys.aws_access_key_id}</div>
            <div>SecretAccessKey: {provisionResult.generated_keys.aws_secret_access_key}</div>
          </div>
        )}
      </div>
        </>
      )}

      {/* Registered Deployed Cloud Applications & HTTP Endpoint Probe */}
      <div className="panel-card rounded-lg p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1e2433] pb-3">
          <div className="flex items-center space-x-2">
            <Globe className="w-4 h-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-white">Deployed {cloudTab} Applications ({filteredApps.length})</h2>
          </div>
          <button
            type="button"
            onClick={handleClearAllApps}
            className="px-3 py-1.5 rounded-md bg-red-500/10 hover:bg-red-500/20 border border-red-500/30 text-red-400 text-xs font-medium flex items-center space-x-1.5"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>Clear Cloud Data</span>
          </button>
        </div>

        <form onSubmit={handleProbeAppUrl} className="flex flex-col sm:flex-row gap-2.5 text-xs">
          <input
            type="text"
            value={probeUrl}
            onChange={(e) => setProbeUrl(e.target.value)}
            placeholder="https://your-aws-deployed-app.com or http://54.x.x.x"
            className="flex-1 px-3 py-2 rounded-md panel-inset text-white font-mono focus:outline-none focus:border-blue-500"
          />
          <button
            type="submit"
            disabled={busy || !probeUrl.trim()}
            className="px-4 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium disabled:opacity-40"
          >
            Probe Cloud App Health
          </button>
        </form>

        {filteredApps.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead className="bg-[#0f131c] text-zinc-400 text-[10px] uppercase">
                <tr>
                  <th className="py-2 px-4">Application</th>
                  <th className="py-2 px-4">Tier</th>
                  <th className="py-2 px-4">CPU</th>
                  <th className="py-2 px-4">RAM</th>
                  <th className="py-2 px-4 text-right">Latency</th>
                  <th className="py-2 px-4 text-right">Hourly Rate</th>
                  <th className="py-2 px-4 text-right">Remove</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1e2433]">
                {filteredApps.map((app) => (
                  <tr key={app.id} className="hover:bg-white/[0.02]">
                    <td className="py-2.5 px-4 font-sans">
                      <div className="font-medium text-white">{app.name}</div>
                      <div className="text-[11px] font-mono text-zinc-500">
                        {app.provider} • {app.container_id || app.region}
                      </div>
                    </td>
                    <td className="py-2.5 px-4 text-zinc-300">
                      {app.instance_type} ({app.allocated_vcpus} vCPU / {app.allocated_ram_gb} GB)
                    </td>
                    <td className="py-2.5 px-4 text-blue-400">
                      {app.latest_metrics ? `${app.latest_metrics.cpu_percent}%` : '—'}
                    </td>
                    <td className="py-2.5 px-4 text-zinc-200">
                      {app.latest_metrics ? `${app.latest_metrics.ram_percent}%` : '—'}
                    </td>
                    <td className="py-2.5 px-4 text-right text-amber-400">
                      {app.latest_metrics ? `${app.latest_metrics.execution_time_ms} ms` : '—'}
                    </td>
                    <td className="py-2.5 px-4 text-right text-zinc-300">${app.hourly_cost_usd.toFixed(4)}</td>
                    <td className="py-2.5 px-4 text-right">
                      <button
                        type="button"
                        onClick={() => handleDeleteApp(app.id)}
                        className="text-zinc-500 hover:text-red-400 p-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
