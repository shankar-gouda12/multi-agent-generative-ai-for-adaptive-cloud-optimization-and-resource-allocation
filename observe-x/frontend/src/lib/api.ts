const BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';

async function fetchJson(endpoint: string, options: RequestInit = {}) {
  const res = await fetch(`${BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export const api = {
  getDashboardSummary: () => fetchJson('/dashboard/summary'),
  getAccuracyAudit: () => fetchJson('/dashboard/accuracy'),

  // Deployed Cloud Applications & Real Endpoint Probes
  getNodes: () => fetchJson('/cloud/nodes'),
  createNode: (data: any) => fetchJson('/cloud/nodes', { method: 'POST', body: JSON.stringify(data) }),
  deleteNode: (id: string) => fetchJson(`/cloud/nodes/${id}`, { method: 'DELETE' }),
  ingestMetric: (data: any) => fetchJson('/cloud/ingest', { method: 'POST', body: JSON.stringify(data) }),
  probeWebsite: (data: { url: string; name?: string; provider?: string; sla_target_ms?: number }) =>
    fetchJson('/cloud/probe-website', { method: 'POST', body: JSON.stringify(data) }),
  getPricingCatalog: () => fetchJson('/cloud/pricing-catalog'),
  getMetrics: (nodeId?: string, limit = 60) => {
    const q = new URLSearchParams({ limit: String(limit) });
    if (nodeId) q.append('node_id', nodeId);
    return fetchJson(`/cloud/metrics?${q.toString()}`);
  },
  resetAllData: () => fetchJson('/cloud/reset', { method: 'DELETE' }),

  // Multi-Agent Orchestrator & Allocation
  runOrchestrator: (node_id: string, custom_input_note?: string) =>
    fetchJson('/orchestrator/run', { method: 'POST', body: JSON.stringify({ node_id, custom_input_note }) }),
  getDecisions: () => fetchJson('/orchestrator/decisions'),
  applyAllocation: (decision_id: string, action_mode: 'APPLY' | 'REJECT') =>
    fetchJson('/orchestrator/allocate', { method: 'POST', body: JSON.stringify({ decision_id, action_mode }) }),
  getAllocationHistory: () => fetchJson('/orchestrator/history'),
  getLLMConfig: () => fetchJson('/orchestrator/llm-config'),
  updateLLMConfig: (data: any) => fetchJson('/orchestrator/llm-config', { method: 'PUT', body: JSON.stringify(data) }),
  getAlertConfig: () => fetchJson('/orchestrator/alert-config'),
  updateAlertConfig: (data: any) => fetchJson('/orchestrator/alert-config', { method: 'PUT', body: JSON.stringify(data) }),
  sendTestAlert: () => fetchJson('/orchestrator/alert-test', { method: 'POST' }),

  // AWS IAM, SSH & EC2 Automation
  getAWSConfig: () => fetchJson('/aws/config'),
  updateAWSConfig: (data: any) => fetchJson('/aws/config', { method: 'PUT', body: JSON.stringify(data) }),
  testAWSIAM: () => fetchJson('/aws/iam/test', { method: 'POST' }),
  provisionAWSIAM: (data: { iam_user_name: string; policy_name: string; create_access_key: boolean }) =>
    fetchJson('/aws/iam/provision', { method: 'POST', body: JSON.stringify(data) }),
  listAWSEC2: () => fetchJson('/aws/ec2/instances'),
  collectAWSEC2: () => fetchJson('/aws/ec2/collect', { method: 'POST' }),
  runAWSEC2Action: (data: { action: string; target_instance_type?: string; ssh_command?: string }) =>
    fetchJson('/aws/ec2/action', { method: 'POST', body: JSON.stringify(data) }),
  sendAWSTraffic: (data: { target_url?: string; requests_count: number; concurrency: number; method: string; sla_target_ms: number }) =>
    fetchJson('/aws/traffic/send', { method: 'POST', body: JSON.stringify(data) }),
  getMonitorStatus: () => fetchJson('/aws/monitor/status'),
  updateMonitorConfig: (data: { enabled: boolean; interval_seconds: number; auto_run_agents: boolean; cooldown_seconds?: number }) =>
    fetchJson('/aws/monitor/config', { method: 'PUT', body: JSON.stringify(data) }),
  runMonitorNow: () => fetchJson('/aws/monitor/run-now', { method: 'POST' }),

  // Multi-Cloud GCP & Azure Setup (SSH + Endpoint Traffic + Future Cloud Billing)
  getProviderConfig: (provider: 'gcp' | 'azure') => fetchJson(`/providers/${provider}/config`),
  updateProviderConfig: (provider: 'gcp' | 'azure', data: any) =>
    fetchJson(`/providers/${provider}/config`, { method: 'PUT', body: JSON.stringify(data) }),
  testProviderSetup: (provider: 'gcp' | 'azure') =>
    fetchJson(`/providers/${provider}/test`, { method: 'POST' }),
  collectProviderVM: (provider: 'gcp' | 'azure') =>
    fetchJson(`/providers/${provider}/collect`, { method: 'POST' }),
  runProviderSSH: (provider: 'gcp' | 'azure', ssh_command: string) =>
    fetchJson(`/providers/${provider}/ssh`, { method: 'POST', body: JSON.stringify({ action: 'SSH_EXEC', ssh_command }) }),
  sendProviderTraffic: (
    provider: 'gcp' | 'azure',
    data: { target_url?: string; requests_count: number; concurrency: number; method: string; sla_target_ms: number },
  ) => fetchJson(`/providers/${provider}/traffic`, { method: 'POST', body: JSON.stringify(data) }),
};
