# ObserveX REST API Specification

ObserveX exposes comprehensive versioned REST APIs under `/api/v1`.

## 1. Authentication & API Keys (`/api/v1/auth`)
- `POST /register`: Register user & organization. Returns JWT token.
- `POST /login`: Authenticate email & password. Returns JWT token.
- `GET /me`: Get authenticated user & tenant organization.
- `GET /api-keys`: List organization API keys (Admin/Owner).
- `POST /api-keys`: Generate new API key with prefix and SHA-256 hash.
- `DELETE /api-keys/{id}`: Revoke an API key.

## 2. Telemetry Ingestion (`/api/v1/telemetry`)
- `POST /metrics`: Ingest metric points (`metric`, `value`, `resource_id`, `tags`, `timestamp`).
- `POST /logs`: Ingest structured log entries with automated password, secret, token, and PII masking.
- `POST /traces`: Ingest OpenTelemetry span records with trace parent-child context.
- `POST /rum`: Ingest browser Core Web Vitals (LCP, INP, CLS) and user session telemetry.

## 3. Infrastructure (`/api/v1/infra`)
- `GET /overview`: Cluster health stats (healthy, warning, critical, avg CPU %, avg Memory %).
- `GET /hosts`: Searchable hosts inventory table with filters (`environment`, `provider`, `status`).
- `GET /hosts/{id}`: Host detail with 4-hour CPU/Mem timeseries, running processes, containers.
- `GET /containers`: Container instances list.
- `GET /topology`: Regional topology clustering (AWS, Azure, GCP).

## 4. APM & Distributed Tracing (`/api/v1/apm`)
- `GET /overview`: APM throughput (req/s), latency percentiles (P50/P90/P95/P99), error rate.
- `GET /services`: Monitored services catalog with health statuses and dependencies count.
- `GET /services/{name}`: Service endpoints breakdown, latency distributions, recent traces.
- `GET /service-map`: Interactive graph nodes and edges computed from live span parentage.
- `GET /traces`: Search traces by service, operation, min duration, error status.
- `GET /traces/{id}`: Waterfall span tree hierarchy with correlated logs.

## 5. Observability & Logs (`/api/v1/logs`, `/api/v1/metrics`)
- `GET /logs/search`: Full-text & facet search across structured log streams.
- `GET /logs/stats`: Distribution by severity and service, active redaction policies.
- `GET /metrics/catalog`: Monitored metric catalog with metadata and units.
- `GET /metrics/explore`: PromQL-compatible range queries with aggregations (`avg`, `sum`, `max`, `min`).

## 6. Reliability, Monitors & Incidents (`/api/v1/monitors`, `/api/v1/slos`, `/api/v1/incidents`)
- `GET /monitors`: List configured monitor rules.
- `POST /monitors`: Create metric threshold or anomaly monitor.
- `POST /monitors/{id}/evaluate`: Trigger live metric evaluation and state transition.
- `GET /monitors/alerts`: Historical alert transitions log.
- `GET /slos`: Service Level Objectives and error budgets remaining.
- `POST /slos`: Create new SLO target.
- `GET /incidents`: Active and resolved SRE incidents.
- `POST /incidents`: Declare new incident with severity (`SEV1` to `SEV5`).
- `GET /incidents/{id}`: Incident details and event timeline.
- `POST /incidents/{id}/timeline`: Add investigation finding note.
- `POST /incidents/{id}/resolve`: Mark incident as resolved.

## 7. Dashboards (`/api/v1/dashboards`)
- `GET /dashboards`: List dashboards.
- `POST /dashboards`: Create dashboard with custom widgets.
- `GET /dashboards/{id}`: Get dashboard layout, variables, and widget definitions.
- `PUT /dashboards/{id}`: Update layout or favorite state.
- `DELETE /dashboards/{id}`: Delete dashboard.

## 8. Multi-Agent AI & Cloud Optimization (`/api/v1/intelligence`)
- `GET /forecasting/models`: Multi-model forecast (Persistence, Moving Average, Linear Regression, Random Forest) with empirical validation errors (MAE, RMSE, WAPE, sMAPE).
- `POST /agents/run`: Trigger end-to-end Multi-Agent Orchestration Pipeline.
- `GET /recommendations`: List actionable sizing recommendations.
- `POST /recommendations/{id}/action`: Human approval or rejection with audit logging.
