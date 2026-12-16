# AetherCloud AI — Multi-Agent Cloud & Website Resource Optimization

AetherCloud AI is a zero-budget ($0), open-source, deterministic-grounded multi-agent optimization platform built around a clean empty-start architecture, six independent specialist agents, a central Generative AI orchestrator, adaptive resource scaling with Before/After auditing, and real OS/website/container collectors.

---

## Core Architecture

1. **Telemetry & Real Collectors (`/api/v1/cloud`)**:
   - **Clean Empty Initial State**: Zero hardcoded fake VMs or synthetic startup data.
   - **Workload Simulator**: Generates `LOW`, `MEDIUM`, or `HIGH` cloud workloads across custom VMs or Containers.
   - **Zero-Cost Real Collectors**:
     - `POST /api/v1/cloud/collect-local`: Real CPU%, RAM%, and Network Mbps via `psutil`.
     - `POST /api/v1/cloud/probe-website`: Real HTTP response latency, throughput Mbps, and TLS certificate expiry days via `httpx` + `ssl`.
     - `POST /api/v1/cloud/scan-docker`: Reads live container telemetry from local `docker stats` when Docker is running.
     - `POST /api/v1/cloud/ingest`: Open REST endpoint for any external script or application.
   - **Prometheus Scrape Exporter (`GET /metrics`)**: Native Prometheus exposition endpoint compatible with Prometheus, Grafana, and OpenCost stacks.

2. **Six Independent Specialist Agents (`agents/`)**:
   - **Workload Agent**: Evaluates Persistence, Moving Average, Linear Regression, and Random Forest via walk-forward chronological 80/20 split (MAE, RMSE, WAPE, sMAPE).
   - **Resource Agent**: Analyzes CPU, RAM, and network saturation.
   - **Cost Agent**: Computes spend (`hourly_usd × 730 hrs/mo`) grounded in `agents/pricing_catalog.py` (public AWS, GCP, and Azure Linux rates).
   - **Energy Agent**: Computes power (`Watts = vCPUs × (12W + 22W × CPU%)`) and CO2 (`0.42 kg/kWh`).
   - **SLA Agent**: Monitors latency/execution-time against `sla_target_ms`.
   - **Allocation Agent**: Enforces deterministic threshold rules (`CPU > 85%`, `CPU < 25%`, `RAM > 80%`, `High Cost`, `SLA Risk`).

3. **Central Generative AI Orchestrator (`agents/orchestrator/pipeline.py`)**:
   - Coordinates all 6 agent reports, resolves Cost/Energy vs SLA/Performance conflicts, integrates free-tier/open-source LLMs (**Google Gemini Free**, **Groq Free**, **OpenRouter `:free`**, or **Ollama Local**) with automatic zero-crash deterministic fallback, and records metric provenance formulas.

4. **Adaptive Allocation (`POST /api/v1/orchestrator/allocate`)**:
   - Validates recommendations, updates target vCPU/RAM/Hourly Cost specs, and logs Before vs After performance metrics.

---

## Quick Start (Windows PowerShell)

### 1. Start Backend API
```powershell
cd observe-x
$env:PYTHONPATH="backend;."
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```
API Docs: `http://localhost:8000/api/v1/docs`  
Prometheus Metrics: `http://localhost:8000/metrics`

### 2. Start Frontend UI
```powershell
cd observe-x\frontend
npm run dev
```
UI URL: `http://localhost:3000`

### 3. Run Automated Tests
```powershell
cd observe-x
$env:PYTHONPATH="backend;."
python -m pytest tests/test_backend.py -v
```

### 4. Docker Deployment
```powershell
cd observe-x
docker compose up --build -d
```
