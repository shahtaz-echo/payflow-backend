from contextlib import asynccontextmanager

from fastapi import FastAPI

from core.config import get_settings
from core.database import Database, db_url_from_secret
from core.logging import setup_logging
from core.secrets import SecretStore
from integrations.provider_sim.client import ProviderSimClient
from modules import API_ROUTERS
from modules.health.router import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    secrets = SecretStore(ttl_seconds=settings.secrets_cache_ttl_seconds)

    # Fail fast: without DB credentials the service can't do anything useful.
    db = Database(db_url_from_secret(await secrets.get_json(settings.db_secret_id)))
    provider_sim = ProviderSimClient(
        base_url=settings.provider_base_url,
        timeout=settings.provider_timeout_seconds,
        secrets=secrets,
        api_key_secret_id=settings.provider_api_key_secret_id,
    )

    app.state.secrets = secrets
    app.state.db = db
    app.state.provider_sim = provider_sim
    try:
        yield
    finally:
        await provider_sim.aclose()
        await db.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)

    app = FastAPI(title="payflow", lifespan=lifespan)
    app.include_router(health_router)
    for router in API_ROUTERS:
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
