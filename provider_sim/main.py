"""provider-sim: a fake MFS (mobile financial service) provider.

A separate service with its own database. payflow reaches it over real HTTP,
so latency, duplicates, timeouts and failures can be simulated (see chaos/).
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from core.config import get_settings
from core.database import Database, db_url_from_secret
from core.logging import setup_logging
from core.secrets import SecretStore
from core.security import ApiKeyVerifier
from routes import health, v1


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    secrets = SecretStore(ttl_seconds=settings.secrets_cache_ttl_seconds)

    db = Database(db_url_from_secret(await secrets.get_json(settings.db_secret_id)))

    app.state.secrets = secrets
    app.state.db = db
    app.state.verifier = ApiKeyVerifier(secrets, settings.api_key_secret_id)
    try:
        yield
    finally:
        await db.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)

    app = FastAPI(title="provider-sim", lifespan=lifespan)
    app.include_router(health.router)
    app.include_router(v1.router)
    return app


app = create_app()
