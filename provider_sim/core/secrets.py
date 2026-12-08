"""AWS Secrets Manager access (LocalStack locally) with a short in-process cache.

Rules this module enforces:
- No secret values in env vars or .env files, only the *IDs* to look them up.
  Where Secrets Manager lives comes from the standard AWS_* env vars
  (AWS_ENDPOINT_URL points at LocalStack; drop it on real AWS).
- Values are cached for `ttl_seconds`, so a rotated secret is picked up
  without a restart.
- `invalidate()` drops a value early, e.g. after the other side answers 401.
- If a refresh fails but an old value is cached, the old value is served:
  a Secrets Manager blip must not take the service down.

Rotation stages (set by Secrets Manager / the rotator):
  AWSCURRENT  - the live value
  AWSPENDING  - a new value being rolled out
  AWSPREVIOUS - the value AWSCURRENT replaced
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

log = logging.getLogger(__name__)

CURRENT = "AWSCURRENT"
PENDING = "AWSPENDING"
PREVIOUS = "AWSPREVIOUS"

# After a failed refresh, wait this long before trying Secrets Manager again.
_FAILURE_BACKOFF_SECONDS = 5.0


class SecretNotFoundError(LookupError):
    pass


class SecretStore:
    def __init__(self, ttl_seconds: float = 30.0, client: Any = None) -> None:
        self._client = client or boto3.client(
            "secretsmanager",
            config=Config(
                connect_timeout=2,
                read_timeout=5,
                retries={"mode": "standard", "max_attempts": 3},
            ),
        )
        self._ttl = ttl_seconds
        # (secret_id, stage) -> (value or None if that stage doesn't exist, expires_at)
        self._cache: dict[tuple[str, str], tuple[str | None, float]] = {}
        self._lock = asyncio.Lock()

    async def get(self, secret_id: str, stage: str = CURRENT) -> str:
        value = await self.get_optional(secret_id, stage)
        if value is None:
            raise SecretNotFoundError(f"secret {secret_id!r} has no {stage} version")
        return value

    async def get_json(self, secret_id: str, stage: str = CURRENT) -> dict[str, Any]:
        return json.loads(await self.get(secret_id, stage))

    async def get_optional(self, secret_id: str, stage: str = CURRENT) -> str | None:
        key = (secret_id, stage)
        if (hit := self._fresh(key)) is not None:
            return hit[0]

        async with self._lock:
            if (hit := self._fresh(key)) is not None:  # filled while we waited
                return hit[0]
            stale = self._cache.get(key)
            try:
                value = await asyncio.to_thread(self._fetch, secret_id, stage)
            except (BotoCoreError, ClientError):
                if stale is None:
                    raise
                log.warning("refreshing %s (%s) failed; serving cached value", secret_id, stage)
                self._cache[key] = (stale[0], time.monotonic() + _FAILURE_BACKOFF_SECONDS)
                return stale[0]
            self._cache[key] = (value, time.monotonic() + self._ttl)
            return value

    def invalidate(self, secret_id: str | None = None) -> None:
        for key in [k for k in self._cache if secret_id is None or k[0] == secret_id]:
            del self._cache[key]

    def _fresh(self, key: tuple[str, str]) -> tuple[str | None, float] | None:
        hit = self._cache.get(key)
        return hit if hit is not None and hit[1] > time.monotonic() else None

    def _fetch(self, secret_id: str, stage: str) -> str | None:
        try:
            resp = self._client.get_secret_value(SecretId=secret_id, VersionStage=stage)
        except ClientError as exc:
            # A missing PENDING/PREVIOUS stage is normal; a missing CURRENT is not.
            if exc.response["Error"]["Code"] == "ResourceNotFoundException" and stage != CURRENT:
                return None
            raise
        return resp["SecretString"]
