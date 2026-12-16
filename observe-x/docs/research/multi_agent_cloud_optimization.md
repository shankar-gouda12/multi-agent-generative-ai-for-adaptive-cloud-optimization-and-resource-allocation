# Multi-Agent AI Cloud Optimization Architecture & Research Contribution

## 1. Research Overview
Modern enterprise cloud infrastructures routinely waste between 30% to 55% of cloud expenditure due to static over-provisioning and defensive headroom allocation. Conversely, naive automated downsizing triggers catastrophic SLA violations during unforeseen load bursts.

ObserveX introduces a collaborative **Multi-Agent AI Cloud Optimization Engine** operating directly on empirical observability telemetry without guessing latency or fabricating synthetic savings.

---

## 2. Agent Roles and Algorithms

```mermaid
graph TD
    Tel["Live Telemetry Stream\n(4-Hour Historical Observations)"] --> A1["Agent 1: Workload Prediction Agent\n(Time-Series Feature Extraction & Validation)"]
    A1 -->|Multi-Horizon Forecasts + Error Bounds| A2["Agent 2: Resource Optimization Agent\n(P95 Peak Demand + 25% Safety Headroom)"]
    A2 -->|Ranked Sizing Matrix| A3["Agent 3: Cost Optimization Agent\n(Verified AWS/Azure/GCP Pricing Catalog)"]
    A3 -->|Cost Differential Matrix| A4["Agent 4: Multi-Agent Orchestrator\n(Synthesis & Recommendation Packaging)"]
    A4 --> SRE["SRE Human Operator\n(Approval / Rejection Gate)"]
```

### 2.1 Agent 1: Workload Prediction Agent
- **Telemetry Extraction**: Retrieves sequential metric observations (CPU, memory, request volume) at 5-minute sampling intervals.
- **Models**:
  1. **Persistence Baseline**: $\hat{y}_{t+h} = y_t$ (Standard zero-lookahead baseline)
  2. **Moving Average**: Rolling mean of the prior $k=4$ observation steps.
  3. **Linear Regression**: Ordinary Least Squares with autoregressive lag features: $X = [y_{t-3}, y_{t-2}, y_{t-1}]$.
  4. **Random Forest Regression**: Non-linear ensemble ($n=40$ decision trees, max depth 5) capturing threshold shifts.
- **Validation**: Strict chronological 80/20 train/test split. Random shuffling is strictly prohibited.
- **Empirical Metrics**:
  - Mean Absolute Error (MAE): $\frac{1}{n} \sum |y_i - \hat{y}_i|$
  - Root Mean Squared Error (RMSE): $\sqrt{\frac{1}{n} \sum (y_i - \hat{y}_i)^2}$
  - Weighted Absolute Percentage Error (WAPE): $\frac{\sum |y_i - \hat{y}_i|}{\sum y_i} \times 100\%$
  - Symmetric Mean Absolute Percentage Error (sMAPE): $\frac{100\%}{n} \sum \frac{2 |y_i - \hat{y}_i|}{|y_i| + |\hat{y}_i|}$

### 2.2 Agent 2: Resource Optimization Agent
- Computes empirical P95 peak demand from historical observations and maximum projected horizon values.
- Applies a strict **25% Safety Margin Headroom** ($1.25 \times \text{Peak}$).
- Evaluates candidate machine configurations from the hardware catalog.
- Evaluates estimated peak load on candidate machines:
  $$\text{EstPeak}_{\text{candidate}} = \text{PeakDemand} \times \left(\frac{\text{vCPUs}_{\text{current}}}{\text{vCPUs}_{\text{target}}}\right)$$
- Assigns explicit risk ratings:
  - **LOW Risk**: Projected peak $\le 65\%$. Leaves $\ge 35\%$ safety headroom.
  - **MEDIUM Risk**: Projected peak between $65\%$ and $80\%$.
  - **HIGH Risk**: Projected peak $> 80\%$. Infeasible candidate.

### 2.3 Agent 3: Cost Optimization Agent
- Maps current and proposed machine specifications to public, verified on-demand hourly and monthly rates (730 hours/month baseline).
- Calculates net monthly and annual differential:
  $$\Delta \text{Monthly} = \text{Cost}_{\text{current}} - \text{Cost}_{\text{proposed}}$$
  $$\text{Savings\%} = \frac{\Delta \text{Monthly}}{\text{Cost}_{\text{current}}} \times 100\%$$
- Never estimates arbitrary savings; rates strictly originate from the verified provider pricing catalog.

### 2.4 Agent 4: Multi-Agent Orchestrator
- Manages execution state, duration telemetry, and logs.
- Synthesizes the final **Optimization Card** with full evidence traceability.
- **Safety Policy**: Enforces a strict Human-in-the-Loop review gate (`PENDING_APPROVAL`). No automatic resizing or cloud infrastructure mutations execute without explicit SRE human confirmation.
