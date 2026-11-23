from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All config comes from the environment (`.env` via docker compose)."""

    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    app_env: str = "dev"
    secret_key: str = "change-me"
    database_url: str = "postgresql+psycopg://delve:delve@localhost:5433/delve"
    minio_endpoint: str = "localhost:9010"
    minio_access_key: str = "delve"
    minio_secret_key: str = "delve-secret"
    web_origin: str = "http://localhost:8080,http://localhost:5173"

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.web_origin.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
