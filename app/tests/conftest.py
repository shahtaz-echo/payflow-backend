import pytest
from httpx import ASGITransport, AsyncClient

from main import app


@pytest.fixture
async def client():
    # ASGITransport skips the lifespan, so no Secrets Manager or DB is needed.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
