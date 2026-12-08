import pytest
from httpx import ASGITransport, AsyncClient

from core.security import get_verifier
from main import app

VALID_KEYS = {"current-key", "previous-key"}


class FakeVerifier:
    async def is_valid(self, presented: str) -> bool:
        return presented in VALID_KEYS


@pytest.fixture
async def client():
    # ASGITransport skips the lifespan, so no Secrets Manager or DB is needed.
    app.dependency_overrides[get_verifier] = FakeVerifier
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
