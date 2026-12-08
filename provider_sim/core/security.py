import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status

from core.secrets import CURRENT, PENDING, PREVIOUS, SecretStore


class ApiKeyVerifier:
    """Accepts a key in any live rotation stage, which is what makes rotation zero-downtime.

    AWSCURRENT   the active key
    AWSPENDING   a new key mid-rotation, so the rotator can test it before promoting it
    AWSPREVIOUS  the key just replaced, so clients still holding it keep working
                 until their cache refreshes

    Trade-off: an old key stays valid until the next rotation. To revoke a
    leaked key, rotate twice.
    """

    STAGES = (CURRENT, PENDING, PREVIOUS)

    def __init__(self, secrets: SecretStore, secret_id: str) -> None:
        self._secrets = secrets
        self._secret_id = secret_id

    async def is_valid(self, presented: str) -> bool:
        keys = [await self._secrets.get_optional(self._secret_id, s) for s in self.STAGES]
        # Compare against every key (no short-circuit) in constant time.
        matches = [hmac.compare_digest(presented.encode(), k.encode()) for k in keys if k]
        return any(matches)


def get_verifier(request: Request) -> ApiKeyVerifier:
    return request.app.state.verifier


async def require_api_key(
    verifier: Annotated[ApiKeyVerifier, Depends(get_verifier)],
    x_api_key: Annotated[str | None, Header()] = None,
) -> None:
    if not x_api_key or not await verifier.is_valid(x_api_key):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing API key",
            headers={"WWW-Authenticate": "ApiKey"},
        )
