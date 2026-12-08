from fastapi import APIRouter
from sqlalchemy import text

from core.database import DbSession

router = APIRouter(tags=["health"])


@router.get("/health")
async def liveness() -> dict[str, str]:
    """The process is up. Used by Docker; touches no dependency."""
    return {"status": "ok"}


@router.get("/health/ready")
async def readiness(db: DbSession) -> dict[str, str]:
    """The database is reachable."""
    await db.execute(text("SELECT 1"))
    return {"status": "ok"}
