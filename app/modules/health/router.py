import logging
from collections.abc import Awaitable

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from core.database import DbSession
from integrations.provider_sim.client import ProviderSim

log = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health")
async def liveness() -> dict[str, str]:
    """The process is up. Used by Docker; touches no dependency."""
    return {"status": "ok"}


@router.get("/health/ready")
async def readiness(db: DbSession, provider_sim: ProviderSim) -> JSONResponse:
    """Every dependency is reachable."""
    checks = {
        "database": await _check("database", db.execute(text("SELECT 1"))),
        "provider_sim": await _check("provider_sim", provider_sim.ping()),
    }
    healthy = all(checks.values())
    return JSONResponse(
        status_code=200 if healthy else 503,
        content={"status": "ok" if healthy else "degraded", "checks": checks},
    )


async def _check(name: str, probe: Awaitable[object]) -> bool:
    try:
        await probe
        return True
    except Exception:
        log.warning("readiness check %s failed", name, exc_info=True)
        return False
