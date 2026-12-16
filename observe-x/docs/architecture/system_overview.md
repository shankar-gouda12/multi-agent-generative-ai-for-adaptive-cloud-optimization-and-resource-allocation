# ObserveX System Architecture & Technical Specification

## 1. Executive Summary
ObserveX is an enterprise-grade full-stack observability platform designed to replicate the usability, visual density, information hierarchy, and operational workflows of Datadog, unified with an autonomous multi-agent cloud resource and cost optimization engine.

## 2. Layered Architecture

### 2.1 Presentation Layer (Frontend)
- **Framework**: React 19 + TypeScript + Vite 8
- **Styling**: Tailwind CSS v4, Inter typography, custom high-density scrollbars
- **Icons**: Lucide React
- **Shell**: Sticky top navigation bar with Organization switcher, Environment selector, Global Search (`Ctrl+K`), Time-range selector, Refresh toggle, Traffic simulation pill, Alert bell, and User Profile badge.
- **Navigation**: Collapsible sidebar covering 10 primary operational domains:
  1. Home (Overview, Getting Started, Recently Viewed, Saved Views)
  2. Infrastructure (Overview, Hosts, Containers, Processes, Host Topology Maps, Kubernetes, Cloud Inventory, Network)
  3. APM (Overview, Services, Interactive Service Map, Traces, Endpoints, Errors, Database Monitoring)
  4. Observability (Metrics Explorer, Metrics Catalog, Logs Explorer, Log Pipelines, Trace Search, Events Explorer)
  5. Digital Experience (RUM, User Sessions, Session Replay, Synthetic Tests, Availability)
  6. Reliability (Monitors, Alert History, Alert Rules, SLOs, Error Budgets, Incidents, Incident Timeline)
  7. Dashboards (All Dashboards, Studio, Templates, Shared, Notebooks)
  8. Cloud & Integrations (Catalog, AWS, Azure, GCP, Docker, Kubernetes, PostgreSQL, Redis, OpenTelemetry)
  9. Intelligence Center (Workload Forecasting, Prediction Accuracy, Anomaly Detection, Resource Sizing, Cost Analysis, AI Agents, Recommendations & Approval)
  10. Administration (Organization Settings, Users & RBAC, API Keys, Audit Logs, System Health)

### 2.2 Application & Intelligence Layer (Backend)
- **Engine**: Python 3.13 + FastAPI + Pydantic v2 + SQLAlchemy 2.0
- **Security**: JWT tokens (HS256), SHA-256 hashed API Keys (`obx_...`), Role-Based Access Control (`OWNER`, `ADMIN`, `ENGINEER`, `VIEWER`), automated audit logs.
- **Telemetry Ingestion**: Ingestion endpoints for Prometheus metrics, OpenTelemetry spans, structured logs, and RUM sessions with automated credential/PII redaction.

### 2.3 Storage Layer
- **Metadata**: SQLite / PostgreSQL (Tenants, Users, Monitored Resources, Dashboards, Monitors, Alert Events, SLOs, Incidents, Agent Runs, Recommendations, Audit Logs).
- **Time-Series & Telemetry Buffer**: In-memory ring buffer with range indexing, downsampling step aggregations (`avg`, `sum`, `max`, `min`), trace waterfall graph builder, and log facet indices.

### 2.4 Multi-Agent AI System (Research Contribution)
1. **Agent 1: Workload Prediction Agent**:
   - Trains 4 distinct models on chronological observations: Persistence Baseline, Moving Average (window=4), Linear Regression (autoregressive lag features), and Random Forest Regression (ensemble trees).
   - Validates using 80/20 chronological split (no random shuffling).
   - Measures empirical accuracy: MAE, RMSE, WAPE, and sMAPE.
   - Computes multi-step future horizons (5m, 15m, 30m).
2. **Agent 2: Resource Optimization Agent**:
   - Assesses P95 peak demand from telemetry and future forecast curves.
   - Applies 25% safety headroom.
   - Generates ranked feasible sizing candidates with explicit risk scores (`LOW`, `MEDIUM`, `HIGH`).
3. **Agent 3: Cost Optimization Agent**:
   - Queries an explicit, verified cloud pricing catalog for AWS, Azure, and GCP (hourly and 730-hr monthly baseline).
   - Computes verified dollar savings and 1-year commitments without fabricating figures.
4. **Agent 4: Multi-Agent Orchestrator**:
   - Orchestrates the full pipeline: Telemetry Extraction → Prediction → Resource Optimization → Cost Analysis → Synthesis.
   - Enforces human-in-the-loop safety: generates formal recommendation cards requiring explicit manual approval. No unauthorized cloud mutations.
