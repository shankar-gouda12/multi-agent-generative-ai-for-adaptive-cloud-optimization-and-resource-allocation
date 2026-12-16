import sys
from pathlib import Path

_current_file = Path(__file__).resolve()
_backend_dir = _current_file.parent.parent      # observe-x/backend
_observex_root = _backend_dir.parent            # observe-x

for _p in [str(_observex_root), str(_backend_dir)]:
    if _p not in sys.path:
        sys.path.insert(0, _p)

import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.session import engine, Base, get_db
from app.models.entities import CloudNode, TelemetryMetric
from app.services.auto_monitor import auto_monitor_background_loop

from app.api.v1.cloud import router as cloud_router
from app.api.v1.orchestrator import router as orchestrator_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.aws import router as aws_router
from app.api.v1.providers import router as providers_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create database schema cleanly with ZERO pre-seeded fake data
    Base.metadata.create_all(bind=engine)
    monitor_task = asyncio.create_task(auto_monitor_background_loop())
    try:
        yield
    finally:
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.PROJECT_NAME,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/healthz", tags=["Health"])
def health_check():
    return {"status": "HEALTHY", "product": settings.PRODUCT_NAME, "version": "2.0.0"}


@app.get("/metrics", response_class=PlainTextResponse, tags=["Observability"])
def prometheus_metrics(db: Session = Depends(get_db)):
    """Prometheus-compatible /metrics exposition endpoint for Prometheus, Grafana & OpenCost."""
    lines = [
        "# HELP aethercloud_node_cpu_percent Latest CPU utilization percentage per tracked node",
        "# TYPE aethercloud_node_cpu_percent gauge",
        "# HELP aethercloud_node_ram_percent Latest RAM utilization percentage per tracked node",
        "# TYPE aethercloud_node_ram_percent gauge",
        "# HELP aethercloud_node_energy_watts Estimated node wattage draw",
        "# TYPE aethercloud_node_energy_watts gauge",
        "# HELP aethercloud_node_hourly_cost_usd Node allocated hourly USD rate",
        "# TYPE aethercloud_node_hourly_cost_usd gauge",
        "# HELP aethercloud_node_execution_time_ms Latest measured execution time or probe latency in ms",
        "# TYPE aethercloud_node_execution_time_ms gauge",
    ]
    nodes = db.query(CloudNode).all()
    for n in nodes:
        safe_name = n.name.replace('"', '\\"')
        labels = f'node="{safe_name}",type="{n.node_type}",provider="{n.provider}"'
        lines.append(f"aethercloud_node_hourly_cost_usd{{{labels}}} {n.hourly_cost_usd}")
        latest = (
            db.query(TelemetryMetric)
            .filter(TelemetryMetric.node_id == n.id)
            .order_by(TelemetryMetric.recorded_at.desc())
            .first()
        )
        if latest:
            lines.append(f"aethercloud_node_cpu_percent{{{labels}}} {latest.cpu_percent}")
            lines.append(f"aethercloud_node_ram_percent{{{labels}}} {latest.ram_percent}")
            lines.append(f"aethercloud_node_energy_watts{{{labels}}} {latest.energy_watts}")
            lines.append(f"aethercloud_node_execution_time_ms{{{labels}}} {latest.execution_time_ms}")
    return "\n".join(lines) + "\n"


api_prefix = settings.API_V1_STR
app.include_router(cloud_router, prefix=api_prefix)
app.include_router(orchestrator_router, prefix=api_prefix)
app.include_router(dashboard_router, prefix=api_prefix)
app.include_router(aws_router, prefix=api_prefix)
app.include_router(providers_router, prefix=api_prefix)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
