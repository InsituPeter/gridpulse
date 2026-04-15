from contextlib import asynccontextmanager
import structlog
from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings
from app.routers import availability, keys, grid, zone, business, alerts
from app.services.scheduler import start_scheduler, stop_scheduler

settings = get_settings()
log = structlog.get_logger(__name__)

limiter = Limiter(key_func=get_remote_address)


@asynccontextmanager
async def lifespan(app: FastAPI):
    start_scheduler()
    log.info("gridpulse.started", env=settings.app_env)
    yield
    stop_scheduler()
    log.info("gridpulse.stopped")


app = FastAPI(
    title="GridPulse API",
    description=(
        "Real-time and historical Nigerian electricity grid data. "
        "Plant availability, PAF metrics, and grid event history — "
        "sourced from NESO and NERC official reports."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ------------------------------------------------------------------
# Routers
# ------------------------------------------------------------------
API_PREFIX = settings.api_v1_prefix

app.include_router(availability.router, prefix=API_PREFIX)
app.include_router(grid.router, prefix=API_PREFIX)
app.include_router(zone.router, prefix=API_PREFIX)
app.include_router(business.router, prefix=API_PREFIX)
app.include_router(alerts.router, prefix=API_PREFIX)
app.include_router(keys.router, prefix=API_PREFIX)


# ------------------------------------------------------------------
# Health
# ------------------------------------------------------------------
@app.get("/health", tags=["Meta"], include_in_schema=False)
async def health():
    return {"status": "ok"}


@app.get(f"{API_PREFIX}", tags=["Meta"])
async def api_root():
    return {
        "name": "GridPulse API",
        "version": "1.0.0",
        "docs": "/docs",
        "endpoints": {
            "grid_status":       f"{API_PREFIX}/grid/status",
            "grid_history":      f"{API_PREFIX}/grid/status/history",
            "grid_collapses":    f"{API_PREFIX}/grid/collapses",
            "grid_events":       f"{API_PREFIX}/grid/events",
            "grid_plants":       f"{API_PREFIX}/grid/plants",
            "availability":      f"{API_PREFIX}/availability",
            "availability_summary": f"{API_PREFIX}/availability/summary",
            "zone_status":       f"{API_PREFIX}/zone/{{state}}",
            "zone_band":         f"{API_PREFIX}/zone/{{state}}/band",
            "zone_history":      f"{API_PREFIX}/zone/{{state}}/history",
            "zone_report":       f"{API_PREFIX}/zone/report",
            "zone_outages":      f"{API_PREFIX}/zone/outages",
            "business_audit":    f"{API_PREFIX}/business/audit",
            "business_forecast": f"{API_PREFIX}/business/forecast/{{state}}",
            "business_simulate": f"{API_PREFIX}/business/simulate",
            "business_tariff":   f"{API_PREFIX}/business/tariff/{{state}}",
            "business_savings":  f"{API_PREFIX}/business/savings/{{state}}",
            "alerts_subscribe":  f"{API_PREFIX}/alerts/subscribe",
            "alerts_list":       f"{API_PREFIX}/alerts/subscriptions",
            "issue_key":         f"{API_PREFIX}/keys",
        },
    }
