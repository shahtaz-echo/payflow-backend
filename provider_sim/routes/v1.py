"""Merchant-facing MFS API. Every route here requires an API key."""

from fastapi import APIRouter, Depends

from core.security import require_api_key

router = APIRouter(prefix="/v1", tags=["v1"], dependencies=[Depends(require_api_key)])


@router.get("/ping")
async def ping() -> dict[str, str]:
    """Authenticated no-op: used by payflow's readiness check and the key rotator."""
    return {"status": "ok"}
