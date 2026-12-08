import httpx

from integrations.provider_sim.client import API_KEY_HEADER, ProviderSimClient


class FakeSecrets:
    """Returns the old key until invalidated, like a cache that missed a rotation."""

    def __init__(self) -> None:
        self.value = "old-key"
        self.invalidated = False

    async def get(self, secret_id: str, stage: str = "AWSCURRENT") -> str:
        return self.value

    def invalidate(self, secret_id: str | None = None) -> None:
        self.invalidated = True
        self.value = "new-key"


async def test_refreshes_key_and_retries_once_after_401():
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers[API_KEY_HEADER])
        return httpx.Response(200 if request.headers[API_KEY_HEADER] == "new-key" else 401)

    secrets = FakeSecrets()
    client = ProviderSimClient(
        base_url="http://provider",
        timeout=1,
        secrets=secrets,
        api_key_secret_id="id",
        transport=httpx.MockTransport(handler),
    )
    resp = await client.request("GET", "/v1/ping")

    assert resp.status_code == 200
    assert seen == ["old-key", "new-key"]
    assert secrets.invalidated
