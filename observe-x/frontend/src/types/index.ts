export type NavTab =
  | 'dashboard'
  | 'aws'
  | 'gcp'
  | 'azure'
  | 'orchestrator'
  | 'allocation'
  | 'accuracy';

export interface LatestMetrics {
  workload_level: string;
  cpu_percent: number;
  ram_percent: number;
  network_mbps: number;
  execution_time_ms: number;
  energy_watts: number;
  sla_violated: boolean;
  recorded_at: string;
}

export interface CloudNode {
  id: string;
  name: string;
  node_type: string;
  provider: string;
  region: string;
  instance_type: string;
  allocated_vcpus: number;
  allocated_ram_gb: number;
  hourly_cost_usd: number;
  sla_target_ms: number;
  status: string;
  container_id?: string | null;
  created_at: string;
  latest_metrics?: LatestMetrics | null;
}

export interface TelemetryMetric {
  id: string;
  node_id: string;
  workload_level: string;
  cpu_percent: number;
  ram_percent: number;
  network_mbps: number;
  execution_time_ms: number;
  energy_watts: number;
  estimated_hourly_cost_usd: number;
  sla_violated: boolean;
  recorded_at: string;
}

export interface OrchestratorDecision {
  id: string;
  node_id: string;
  node_name: string;
  workload_summary: Record<string, any>;
  agent_reports: Record<string, any>;
  conflicts_resolved: Array<{ conflict: string; agents_involved: string; resolution: string }>;
  recommended_action: string;
  target_vcpus: number;
  target_ram_gb: number;
  target_hourly_cost_usd: number;
  explanation: string;
  llm_provider: string;
  llm_used: boolean;
  status: string;
  created_at: string;
}

export interface AllocationHistoryItem {
  id: string;
  node_id: string;
  node_name: string;
  action: string;
  rule_triggered: string;
  previous_vcpus: number;
  new_vcpus: number;
  previous_ram_gb: number;
  new_ram_gb: number;
  previous_hourly_cost: number;
  new_hourly_cost: number;
  before_metrics: Record<string, number>;
  after_metrics: Record<string, number>;
  applied_at: string;
}

export interface DashboardSummary {
  is_empty: boolean;
  nodes_count: number;
  metrics_count: number;
  avg_cpu_percent: number;
  avg_ram_percent: number;
  avg_network_mbps: number;
  avg_execution_time_ms: number;
  estimated_monthly_cost_usd: number;
  estimated_energy_watts: number;
  estimated_daily_kwh: number;
  sla_compliance_percent: number;
  pending_recommendations_count: number;
  applied_allocations_count: number;
  recent_timeseries: Array<{
    timestamp: string;
    cpu: number;
    ram: number;
    network: number;
    latency: number;
    watts: number;
    workload_level: string;
  }>;
  latest_predictions: Array<{
    node_name: string;
    predicted_cpu_next_pct: number;
    demand_trend: string;
    recommended_action: string;
    status: string;
  }>;
}

export interface AccuracyAudit {
  has_data: boolean;
  decisions_count: number;
  allocations_count: number;
  overall_credibility_pct: number;
  forecast_accuracy_pct: number;
  optimization_success_pct: number;
  sla_protection_pct: number;
  formula_grounding_pct: number;
  avg_cpu_relief_pct: number;
  avg_latency_reduction_pct: number;
  verified_monthly_savings_usd: number;
  verified_billing_savings_usd?: number;
  estimated_monthly_savings_usd?: number;
  model_breakdown: Array<{
    model: string;
    runs: number;
    wins?: number;
    accuracy_pct: number;
    avg_mae: number;
    avg_rmse: number;
    avg_wape?: number;
  }>;
  sla_breakdown_by_workload?: Array<{
    workload_level: string;
    samples: number;
    violations: number;
    compliance_pct: number;
    avg_ms: number;
    max_ms: number;
  }>;
  sla_before_after?: {
    before_violations: number;
    after_violations: number;
    resolved_violations: number;
    total_evaluated: number;
  };
  pricing_provenance?: {
    catalog_source: string;
    cost_formula: string;
    energy_formula: string;
    audited_at: string;
  } | null;
  audit_rows: Array<{
    id: string;
    node_name: string;
    action: string;
    execution_mode?: string;
    workload_comparable?: boolean;
    previous_instance_type?: string;
    new_instance_type?: string;
    previous_vcpus?: number;
    new_vcpus?: number;
    previous_ram_gb?: number;
    new_ram_gb?: number;
    previous_hourly_cost?: number;
    new_hourly_cost?: number;
    before_cpu_pct: number;
    after_cpu_pct: number;
    before_ram_pct?: number;
    after_ram_pct?: number;
    before_ms: number;
    after_ms: number;
    cpu_relief_pct: number;
    latency_reduction_pct: number;
    monthly_savings_usd: number;
    cpu_verified?: boolean;
    ram_verified?: boolean;
    latency_verified?: boolean;
    cost_verified?: boolean;
    sla_before_violated?: boolean;
    sla_after_violated?: boolean;
    verified_effective: boolean;
    outcome_note?: string;
    applied_at: string;
  }>;
}
