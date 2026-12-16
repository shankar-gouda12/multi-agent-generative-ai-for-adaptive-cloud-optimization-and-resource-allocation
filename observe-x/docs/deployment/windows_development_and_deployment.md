# Windows Development and Deployment Guide

## 1. Prerequisites on Windows
- **Operating System**: Windows 10/11 (64-bit) with PowerShell 5.1 or PowerShell 7+
- **Python**: Python 3.11+ (FastAPI, SQLAlchemy, scikit-learn, pandas, numpy)
- **Node.js**: Node.js 18+ and npm (Vite, React 19, Tailwind CSS v4)
- **Docker Desktop** (Optional for containerized run): WSL2 backend enabled

---

## 2. Quick Local Development (Native PowerShell)

### Step 1: Start Backend API & Ingestion Engine
Open a PowerShell terminal in the repository root:
```powershell
cd observe-x\backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
The backend initializes the SQLite metadata database (`observex.db`) and seeds default users, monitors, dashboards, and historical telemetry automatically.
- API Documentation: `http://localhost:8000/api/v1/docs`
- Health check: `http://localhost:8000/healthz`

### Step 2: Start Frontend Application
Open a second PowerShell terminal in the repository root:
```powershell
cd observe-x\frontend
npm run dev
```
Open your browser to:
```
http://localhost:3000
```

---

## 3. Running Automated Tests

Run the full pytest suite covering authentication, telemetry ingestion, monitors, PromQL metrics, and multi-agent algorithms:
```powershell
python -m pytest observe-x/tests/test_backend.py -v
```

---

## 4. Docker Compose Deployment

To run the entire ecosystem with Docker Desktop:
```powershell
cd observe-x
docker-compose up --build -d
```

Containers launched:
- `observex-backend`: Port 8000
- `observex-frontend`: Port 3000
- `observex-otel-collector`: Ports 4317 (gRPC), 4318 (HTTP)
- `observex-postgres-db`: Port 5432
- `observex-redis-cache`: Port 6379

---

## 5. Default Credentials

| User Role | Email | Password |
|---|---|---|
| **Owner / Principal Architect** | `admin@observex.local` | `ObserveX2026!` |
| **Engineer / Staff SRE** | `engineer@observex.local` | `ObserveX2026!` |

API Ingestion Key: Pre-generated upon first boot in the Administration → API Keys panel.
