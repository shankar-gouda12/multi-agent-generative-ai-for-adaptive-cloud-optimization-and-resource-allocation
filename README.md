# AetherCloud AI — Multi-Agent Adaptive Cloud Resource Optimization Platform

A full-stack **Cloud FinOps, Observability, and Adaptive Resource Optimization** platform powered by **four specialist autonomous agents** coordinated through a grounded **Generative AI Orchestrator**. Built with **FastAPI**, **SQLAlchemy (SQLite)**, **scikit-learn**, **Boto3**, **Paramiko**, and **React 19 + TypeScript + Tailwind CSS v4**, and empirically validated on live **AWS EC2 Linux** infrastructure with multi-cloud configuration support for **GCP** and **Azure**.

---

## Key Highlights & Architecture

Instead of relying on single-metric reactive alarms or ungrounded LLM guesses, AetherCloud separates decision intelligence into strictly **four bounded specialist agents** coordinated by `GenerativeAIOrchestrator`:

1. **Workload Prediction Agent (`agents/workload_prediction_agent.py`)**
   - Benchmarks **4 forecasting models** on identical **80/20 chronological walk-forward test windows** (`ml/forecasting/models.py`):
     - `Persistence`
     - `MovingAverage` (`window=4`)
     - `Ridge(alpha=5.0, fit_intercept=False)` over 8 engineered features (4 lags, rolling mean, rolling std, ramp momentum, exponentially weighted mean) — eliminating idle-plateau intercept drift
     - `RandomForestRegressor` (`60` trees, `max_depth=5`)
   - Scores predictions using **MAE**, **RMSE**, **WAPE**, and zero-safe **damped sMAPE** (`Accuracy = 100 - damped sMAPE`).
2. **Anomaly Detection Agent (`agents/anomaly_detection_agent.py`)**
   - Combines static threshold guards (`CPU > 85%`, `RAM > 80%`, `Network > 800 Mbps`, `Latency > SLA`), rolling statistical **Z-score (`Z >= 2.0`)**, and a **10-minute burst carryover window**, outputting per-component diagnostics (`cpu`, `ram`, `network`, `latency_sla`).
3. **Resource Optimization Agent (`agents/resource_optimization_agent.py`)**
   - Recommends proactive sizing actions (`SCALE_UP`, `SCALE_DOWN`, `INCREASE_RAM`, `OPTIMIZE_COST`, `MAINTAIN`) paired with deterministic **Beloglazov linear power (`Watts`, `kWh/day`) and monthly `CO2` (`kg/mo`)** estimates (`agents/energy_metrics.py`).
4. **Cost Optimization Agent (`agents/cost_optimization_agent.py`)**
   - Audits monthly expenditure over a **730-hour standard billing month** using deterministic AWS/GCP/Azure pricing tables (`agents/pricing_catalog.py`), explicitly honoring **AWS 750-hour Free Tier** (`t2.micro` / `t3.micro`) rules.
5. **Central Coordination & Empirical Credibility Audit (`agents/orchestrator/pipeline.py`)**
   - Mediates explicit trade-offs (e.g., SLA protection vs. monthly cost savings), attaches deterministic mathematical provenance, supports optional LLM narration (**Gemini, Groq, OpenRouter, Ollama**) with **zero-crash deterministic fallback**, and audits **Before-vs-After** scaling snapshots alongside **verified live billing vs. simulated projections**.

---

## Live AWS EC2 Automation & Telemetry Engineering

- **Multi-Window Kernel SSH Sampler**: Executes 4 × 200 ms `/proc/stat` deltas + `/stats` checks via Paramiko (`backend/app/services/aws_automation.py`) to avoid coarse 5-minute hypervisor smoothing and quantized `0%/50%/100%` readings.
- **Least-Privilege IAM Policy**: Built-in scoped `LEAST_PRIVILEGE_AUTOMATION_POLICY` (`sts:GetCallerIdentity`, `ec2:DescribeInstances`, `ec2:Start/Stop/RebootInstances`, `ec2:ModifyInstanceAttribute`, read-only CloudWatch/SSM).
- **Dynamic Public IP Sync**: `sync_ec2_public_ip()` keeps endpoints updated automatically across EC2 Stop/Start transitions when no Elastic IP is attached.
- **Dual-Mode Validate & Apply**: Safely defaults to **Free Tier Demo Simulation** (`SIMULATED`), while supporting genuine **boto3 `Stop → ModifyInstanceAttribute → Start`** EC2 vertical scaling (`LIVE_AWS`) when enabled.
- **Separated Monitor vs. Alert Cooldowns**: Autonomous background polling keeps dashboard charts live while `auto_run_agents` and database-tracked SMTP cooldowns (`alert_mailer.py`) prevent admin email storms.
- **Zero-Seed Startup & Masked Credentials**: Starts completely empty without mock seed rows; masks all AWS, GCP, Azure, SMTP, and SSH secrets across API reads; exposes Prometheus gauges at `GET /metrics`.

---

## Empirical Validation Summary (AWS EC2 `t3.micro`, `ap-southeast-2`)

| Audit Metric / Benchmark | Verified Outcome |
| :--- | :--- |
| **Overall Platform Credibility** | **95.65% – 96.18%** |
| **ML Forecast Accuracy (80/20 Walk-Forward)** | **88.41%** (`MovingAverage 85.95%`, `Persistence 84.31%`, `Ridge 83.05%`, `RandomForest 80.30%`) |
| **Optimization Action Accuracy (Before vs. After)** | **100.0%** |
| **SLA Protection Rate** | **94.19%** |
| **Deterministic Formula Grounding** | **100.0%** |
| **Automated Integration Test Suite (`pytest`)** | **8/8 Passed** (`tests/test_backend.py`) |

---

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, Uvicorn, SQLAlchemy 2.x (SQLite — 10 relational tables), Pydantic v2, scikit-learn, Boto3, Paramiko, httpx
- **Frontend**: React 19, TypeScript, Tailwind CSS v4, Vite, lucide-react
- **Observability & Alerting**: Prometheus OpenMetrics (`/metrics`), `/healthz`, Gmail SMTPS cooldown alerts

---

## Repository Structure

```text
observe-x/
├── agents/                 # 4 Specialist Agents + GenerativeAIOrchestrator + Energy & Pricing Math
├── ml/forecasting/         # Walk-forward forecasting suite (Persistence, MA, Ridge, Random Forest)
├── backend/app/            # FastAPI routers (/cloud, /orchestrator, /dashboard, /aws, /providers)
├── frontend/src/           # React 19 + TypeScript operational UI (6 interactive views)
├── tests/test_backend.py   # End-to-end API & agent contract integration test suite
├── docker-compose.yml      # Container orchestration setup
└── start-all.ps1           # Local controller launch script
```

---

## Quick Start

### 1. Backend (FastAPI)
```bash
cd observe-x/backend
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2. Frontend (React + Vite)
```bash
cd observe-x/frontend
npm install
npm run dev
```

### 3. Run Automated Tests
```bash
cd observe-x
pytest tests/test_backend.py -v
```
