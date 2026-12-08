"""HTTP client for provider-sim, the fake MFS provider (a separate service)."""

import logging
from typing import Annotated

import httpx
from fastapi import Depends, Request

from core.secrets import SecretStore

log = logging.getLogger(__name__)

API_KEY_HEADER = "X-API-Key"


class ProviderSimClient:
    """Authenticates every call with the API key from Secrets Manager.

    Key rotation: the key is read through the SecretStore cache on each call.
    If provider-sim answers 401, our cached key is probably stale (just
    rotated), so it is dropped and the call is retried once with a fresh key.
    Retrying is safe even for writes: a 401 means the request was not processed.
    """

    def __init__(
        self,
        *,
        base_url: str,
        timeout: float,
        secrets: SecretStore,
        api_key_secret_id: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport)
        self._secrets = secrets
        self._api_key_secret_id = api_key_secret_id

    async def request(self, method: str, path: str, **kwargs) -> httpx.Response:
        response = await self._send(method, path, **kwargs)
        if response.status_code == 401:
            log.info("provider-sim rejected our API key; refreshing it and retrying once")
            self._secrets.invalidate(self._api_key_secret_id)
            response = await self._send(method, path, **kwargs)
        return response

    async def ping(self) -> None:
        (await self.request("GET", "/v1/ping")).raise_for_status()

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _send(self, method: str, path: str, **kwargs) -> httpx.Response:
        key = await self._secrets.get(self._api_key_secret_id)
        headers = {**kwargs.pop("headers", {}), API_KEY_HEADER: key}
        return await self._http.request(method, path, headers=headers, **kwargs)


def get_provider_sim(request: Request) -> ProviderSimClient:
    return request.app.state.provider_sim


ProviderSim = Annotated[ProviderSimClient, Depends(get_provider_sim)]
