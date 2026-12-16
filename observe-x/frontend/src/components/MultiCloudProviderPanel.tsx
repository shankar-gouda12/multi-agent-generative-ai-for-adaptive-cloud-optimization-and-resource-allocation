import React, { useState, useEffect } from 'react';
import {
  KeyRound,
  Save,
  ShieldCheck,
  Activity,
  Send,
  Terminal,
  Upload
} from 'lucide-react';
import { api } from '../lib/api';

interface MultiCloudPanelProps {
  provider: 'gcp' | 'azure';
  onTelemetryUpdated: () => void;
}

const PROVIDER_META = {
  gcp: {
    title: 'Google Cloud Platform (Compute Engine / Cloud Run)',
    subtitle: 'Configure GCP Service Account, Zone, VM IP & SSH admin key for paid cloud workloads.',
    scopeLabel: 'GCP Project ID',
    scopePlaceholder: 'my-gcp-project-id',
    zoneLabel: 'GCP Zone',
    zonePlaceholder: 'us-central1-a',
    instancePlaceholder: 'e2-micro',
    secretLabel: 'Service Account JSON Key',
    secretPlaceholder: '{"type": "service_account", "project_id": "...", "client_email": "..."}',
    sshUserPlaceholder: 'ubuntu',
    cliHint: 'gcloud auth activate-service-account --key-file=sa-key.json',
  },
  azure: {
    title: 'Microsoft Azure (Virtual Machines / App Service)',
    subtitle: 'Configure Azure Service Principal, Subscription, Resource Group & SSH admin key for paid cloud workloads.',
    scopeLabel: 'Azure Subscription ID',
    scopePlaceholder: '00000000-0000-0000-0000-000000000000',
    zoneLabel: 'Azure Region',
    zonePlaceholder: 'eastus',
    instancePlaceholder: 'Standard_B1s',
    secretLabel: 'Service Principal Client Secret',
    secretPlaceholder: 'Azure AD Client Secret',
    sshUserPlaceholder: 'azureuser',
    cliHint: 'az login --service-principal -u <CLIENT_ID> -p <SECRET> --tenant <TENANT_ID>',
  },
} as const;

export const MultiCloudProviderPanel: React.FC<MultiCloudPanelProps> = ({
  provider,
  onTelemetryUpdated,
}) => {
  const meta = PROVIDER_META[provider];

  const [regionOrZone, setRegionOrZone] = useState('');
  const [accountScopeId, setAccountScopeId] = useState('');
  const [resourceGroup, setResourceGroup] = useState('');
  const [instanceName, setInstanceName] = useState('');
  const [instanceType, setInstanceType] = useState('');
  const [ipAddress, setIpAddress] = useState('');
  const [endpointUrl, setEndpointUrl] = useState('');
  const [tenantId, setTenantId] = useState('');
  const [clientId, setClientId] = useState('');
  const [secretCreds, setSecretCreds] = useState('');
  const [sshUsername, setSshUsername] = useState('');
  const [sshPort, setSshPort] = useState(22);
  const [sshPrivateKeyPem, setSshPrivateKeyPem] = useState('');
  const [useSudoAdmin, setUseSudoAdmin] = useState(true);
  const [automationEnabled, setAutomationEnabled] = useState(false);

  const [hasCreds, setHasCreds] = useState(false);
  const [credsMasked, setCredsMasked] = useState('');
  const [hasSshKey, setHasSshKey] = useState(false);
  const [recommendedRoles, setRecommendedRoles] = useState<string[]>([]);

  const [trafficUrl, setTrafficUrl] = useState('');
  const [trafficRequests, setTrafficRequests] = useState(25);
  const [trafficConcurrency, setTrafficConcurrency] = useState(5);
  const [trafficResult, setTrafficResult] = useState<any>(null);
  const [sshCommand, setSshCommand] = useState('uptime && free -m');
  const [sshOutput, setSshOutput] = useState<any>(null);

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadConfig = async () => {
    setErrorMsg(null);
    try {
      const cfg = await api.getProviderConfig(provider);
      setRegionOrZone(cfg.region_or_zone || '');
      setAccountScopeId(cfg.account_scope_id || '');
      setResourceGroup(cfg.resource_group || '');
      setInstanceName(cfg.instance_name || '');
      setInstanceType(cfg.instance_type || '');
      setIpAddress(cfg.ip_address || '');
      setEndpointUrl(cfg.endpoint_url || '');
      setTrafficUrl(cfg.endpoint_url || (cfg.ip_address ? `http://${cfg.ip_address}` : ''));
      setTenantId(cfg.tenant_id || '');
      setClientId(cfg.client_id || '');
      setSshUsername(cfg.ssh_username || meta.sshUserPlaceholder);
      setSshPort(cfg.ssh_port || 22);
      setUseSudoAdmin(cfg.use_sudo_admin !== false);
      setAutomationEnabled(Boolean(cfg.automation_enabled));
      setHasCreds(Boolean(cfg.has_credentials));
      setCredsMasked(cfg.credentials_masked || '');
      setHasSshKey(Boolean(cfg.has_ssh_key));
      setRecommendedRoles(cfg.recommended_roles || []);
    } catch (e: any) {
      setErrorMsg(e.message);
    }
  };

  useEffect(() => {
    loadConfig();
    setStatusMsg(null);
    setErrorMsg(null);
    setTrafficResult(null);
    setSshOutput(null);
  }, [provider]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      await api.updateProviderConfig(provider, {
        region_or_zone: regionOrZone,
        account_scope_id: accountScopeId,
        resource_group: resourceGroup,
        instance_name: instanceName,
        instance_type: instanceType,
        ip_address: ipAddress,
        endpoint_url: endpointUrl || (ipAddress ? `http://${ipAddress}` : ''),
        tenant_id: tenantId,
        client_id: clientId,
        secret_credentials: secretCreds,
        ssh_username: sshUsername,
        ssh_port: Number(sshPort),
        ssh_private_key_pem: sshPrivateKeyPem,
        use_sudo_admin: useSudoAdmin,
        automation_enabled: automationEnabled,
      });
      setSecretCreds('');
      setSshPrivateKeyPem('');
      setStatusMsg(`Saved ${provider.toUpperCase()} credentials, SSH key, and endpoint configuration.`);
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
        setStatusMsg(`Loaded SSH key '${file.name}'. Click Save Configuration to store it.`);
      }
    };
    reader.readAsText(file);
  };

  const handleValidate = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.testProviderSetup(provider);
      setStatusMsg(res.message);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCollect = async () => {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.collectProviderVM(provider);
      setStatusMsg(
        `Collected ${provider.toUpperCase()} VM metrics for '${res.node_name}': CPU ${res.cpu_percent}%, RAM ${res.ram_percent}%.`
      );
      onTelemetryUpdated();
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
      const res = await api.sendProviderTraffic(provider, {
        target_url: trafficUrl,
        requests_count: Number(trafficRequests),
        concurrency: Number(trafficConcurrency),
        method: 'GET',
        sla_target_ms: 300,
      });
      setTrafficResult(res);
      setStatusMsg(
        `Sent ${res.requests_sent} requests to ${res.target_url} (Avg ${res.avg_latency_ms} ms, P95 ${res.p95_latency_ms} ms).`
      );
      onTelemetryUpdated();
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleRunSSH = async () => {
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await api.runProviderSSH(provider, sshCommand);
      setSshOutput(res);
    } catch (err: any) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5 w-full">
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

      <form onSubmit={handleSave} className="panel-card rounded-lg p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#1e2433]">
          <div>
            <div className="flex items-center space-x-2">
              <KeyRound className="w-4 h-4 text-blue-400" />
              <h2 className="text-sm font-semibold text-white">{meta.title}</h2>
            </div>
            <p className="text-[11px] text-zinc-400 mt-0.5">{meta.subtitle}</p>
          </div>
          <div className="flex items-center gap-2 text-[11px] font-mono">
            {hasCreds && (
              <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
                Credentials: {credsMasked || 'Stored'}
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
            <label className="text-zinc-400 block mb-1">{meta.scopeLabel}</label>
            <input
              type="text"
              value={accountScopeId}
              onChange={(e) => setAccountScopeId(e.target.value)}
              placeholder={meta.scopePlaceholder}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">{meta.zoneLabel}</label>
            <input
              type="text"
              value={regionOrZone}
              onChange={(e) => setRegionOrZone(e.target.value)}
              placeholder={meta.zonePlaceholder}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">Instance Size / SKU</label>
            <input
              type="text"
              value={instanceType}
              onChange={(e) => setInstanceType(e.target.value)}
              placeholder={meta.instancePlaceholder}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>

          {provider === 'azure' && (
            <>
              <div>
                <label className="text-zinc-400 block mb-1">Azure Resource Group</label>
                <input
                  type="text"
                  value={resourceGroup}
                  onChange={(e) => setResourceGroup(e.target.value)}
                  placeholder="my-resource-group"
                  className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
                />
              </div>
              <div>
                <label className="text-zinc-400 block mb-1">Azure Tenant ID</label>
                <input
                  type="text"
                  value={tenantId}
                  onChange={(e) => setTenantId(e.target.value)}
                  placeholder="Tenant UUID"
                  className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
                />
              </div>
              <div>
                <label className="text-zinc-400 block mb-1">Azure Client ID (App ID)</label>
                <input
                  type="text"
                  value={clientId}
                  onChange={(e) => setClientId(e.target.value)}
                  placeholder="Service Principal Client ID"
                  className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
                />
              </div>
            </>
          )}

          <div className="md:col-span-3">
            <label className="text-zinc-400 block mb-1">{meta.secretLabel}</label>
            {provider === 'gcp' ? (
              <textarea
                rows={3}
                value={secretCreds}
                onChange={(e) => setSecretCreds(e.target.value)}
                placeholder={hasCreds ? 'Service Account JSON saved. Paste new JSON only to replace.' : meta.secretPlaceholder}
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono text-[11px]"
              />
            ) : (
              <input
                type="password"
                value={secretCreds}
                onChange={(e) => setSecretCreds(e.target.value)}
                placeholder={hasCreds ? 'Leave blank to keep stored Client Secret' : meta.secretPlaceholder}
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs pt-2 border-t border-[#1e2433]">
          <div>
            <label className="text-zinc-400 block mb-1">VM Name</label>
            <input
              type="text"
              value={instanceName}
              onChange={(e) => setInstanceName(e.target.value)}
              placeholder={`${provider}-web-vm`}
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">VM Public IP Address</label>
            <input
              type="text"
              value={ipAddress}
              onChange={(e) => setIpAddress(e.target.value)}
              placeholder="e.g. 34.120.x.x"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">SSH Username</label>
            <input
              type="text"
              value={sshUsername}
              onChange={(e) => setSshUsername(e.target.value)}
              placeholder={meta.sshUserPlaceholder}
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
            <label className="text-zinc-400 block mb-1">Deployed App Endpoint URL (For HTTP load & health probes)</label>
            <input
              type="text"
              value={endpointUrl}
              onChange={(e) => setEndpointUrl(e.target.value)}
              placeholder="http://34.120.x.x:80"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
        </div>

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
            rows={3}
            value={sshPrivateKeyPem}
            onChange={(e) => setSshPrivateKeyPem(e.target.value)}
            placeholder={hasSshKey ? 'SSH Private Key securely stored. Paste only to replace.' : '-----BEGIN OPENSSH PRIVATE KEY-----'}
            className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono text-[11px]"
          />
        </div>

        <div className="flex flex-wrap items-center gap-6 text-xs text-zinc-300">
          <label className="flex items-center space-x-2 cursor-pointer">
            <input
              type="checkbox"
              checked={useSudoAdmin}
              onChange={(e) => setUseSudoAdmin(e.target.checked)}
            />
            <span>Use Admin Privileges (<code className="font-mono text-zinc-200">sudo -n</code>) on SSH commands</span>
          </label>
          <label className="flex items-center space-x-2 cursor-pointer">
            <input
              type="checkbox"
              checked={automationEnabled}
              onChange={(e) => setAutomationEnabled(e.target.checked)}
            />
            <span>Enable Automated Scaling when paid account is linked</span>
          </label>
        </div>

        <div className="flex flex-wrap gap-2.5 pt-1">
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium text-xs flex items-center space-x-1.5 disabled:opacity-40"
          >
            <Save className="w-3.5 h-3.5" />
            <span>Save {provider.toUpperCase()} Config</span>
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleValidate}
            className="px-3.5 py-2 rounded-md panel-inset hover:bg-white/[0.04] text-zinc-200 text-xs font-medium flex items-center space-x-1.5"
          >
            <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
            <span>Validate Setup</span>
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={handleCollect}
            className="px-3.5 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium flex items-center space-x-1.5"
          >
            <Activity className="w-3.5 h-3.5" />
            <span>Collect Live VM Telemetry (SSH)</span>
          </button>
        </div>
      </form>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form onSubmit={handleSendTraffic} className="panel-card rounded-lg p-5 space-y-3 text-xs">
          <div className="flex items-center space-x-2 border-b border-[#1e2433] pb-2">
            <Send className="w-4 h-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-white">Send Traffic to {provider.toUpperCase()} Endpoint</h3>
          </div>
          <div>
            <label className="text-zinc-400 block mb-1">Endpoint URL / IP</label>
            <input
              type="text"
              required
              value={trafficUrl}
              onChange={(e) => setTrafficUrl(e.target.value)}
              placeholder="http://34.120.x.x:80"
              className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-zinc-400 block mb-1">Requests</label>
              <input
                type="number"
                min={1}
                max={200}
                value={trafficRequests}
                onChange={(e) => setTrafficRequests(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
            </div>
            <div>
              <label className="text-zinc-400 block mb-1">Concurrency</label>
              <input
                type="number"
                min={1}
                max={20}
                value={trafficConcurrency}
                onChange={(e) => setTrafficConcurrency(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-md panel-inset text-white font-mono"
              />
            </div>
          </div>
          <button
            type="submit"
            disabled={busy || !trafficUrl.trim()}
            className="w-full py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium disabled:opacity-40"
          >
            Send Live Traffic
          </button>
          {trafficResult && (
            <div className="panel-inset rounded-md p-2.5 font-mono text-[11px] text-zinc-300">
              Avg {trafficResult.avg_latency_ms}ms | P95 {trafficResult.p95_latency_ms}ms | {trafficResult.rps} RPS
            </div>
          )}
        </form>

        <div className="panel-card rounded-lg p-5 space-y-3 text-xs">
          <div className="flex items-center space-x-2 border-b border-[#1e2433] pb-2">
            <Terminal className="w-4 h-4 text-blue-400" />
            <h3 className="text-sm font-semibold text-white">IAM Roles & Remote SSH Command</h3>
          </div>
          <div className="text-[11px] text-zinc-400 space-y-1">
            <div>Required {provider.toUpperCase()} IAM Roles when paid account is activated:</div>
            <div className="font-mono text-zinc-200">{recommendedRoles.join(', ')}</div>
            <div className="font-mono text-zinc-500">CLI: {meta.cliHint}</div>
          </div>
          <div className="flex gap-2 pt-1">
            <input
              type="text"
              value={sshCommand}
              onChange={(e) => setSshCommand(e.target.value)}
              className="flex-1 px-3 py-2 rounded-md panel-inset text-white font-mono"
            />
            <button
              type="button"
              disabled={busy}
              onClick={handleRunSSH}
              className="px-3.5 py-2 rounded-md bg-blue-600 hover:bg-blue-500 text-white font-medium"
            >
              Run SSH
            </button>
          </div>
          {sshOutput && (
            <pre className="panel-inset rounded-md p-2.5 font-mono text-[11px] text-zinc-200 max-h-28 overflow-y-auto whitespace-pre-wrap">
              {sshOutput.stdout || sshOutput.stderr}
            </pre>
          )}
        </div>
      </div>
    </div>
  );
};
