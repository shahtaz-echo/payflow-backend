from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Non-secret configuration from environment variables (set in compose.yaml).

    Secrets are never configured here, only the IDs to look them up in
    Secrets Manager (see core/secrets.py).
    """

    model_config = SettingsConfigDict(extra="ignore")

    environment: str = "local"
    log_level: str = "INFO"

    secrets_cache_ttl_seconds: float = 30
    db_secret_id: str = "payflow/db"

    provider_base_url: str = "http://localhost:8022"
    provider_api_key_secret_id: str = "provider-sim/api-keys/payflow"
    provider_timeout_seconds: float = 5


@lru_cache
def get_settings() -> Settings:
    return Settings()
