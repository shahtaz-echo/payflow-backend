import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from core.config import get_settings
from core.database import Base, db_url_from_secret
from core.secrets import SecretStore

# Import every models module so autogenerate can see its tables, e.g.:
# import modules.payments.models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


async def get_url() -> URL:
    secret = await SecretStore().get_json(get_settings().db_secret_id)
    return db_url_from_secret(secret)


def run_offline(url: URL) -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def _run(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_online(url: URL) -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


async def main() -> None:
    url = await get_url()
    if context.is_offline_mode():
        run_offline(url)
    else:
        await run_online(url)


asyncio.run(main())
