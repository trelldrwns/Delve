from functools import lru_cache

from pydantic import model_validator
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
    config_dir: str = "../config"
    access_ttl_minutes: int = 15
    refresh_ttl_days: int = 14

    # ingestion (F4)
    openalex_api_key: str = ""
    semantic_scholar_api_key: str = ""
    contact_email: str = ""
    bronze_bucket: str = "bronze"
    silver_bucket: str = "silver"
    snapshot_dir: str = "../data/snapshots/seed_corpus"
    models_dir: str = "../data/models"  # /models (compose volume) in containers
    embed_model: str = "sentence-transformers/all-MiniLM-L6-v2"

    # synthetic university (phase 3)
    seed_password: str = "change-me"  # every synthetic demo account
    ground_truth_dir: str = "../ground_truth"
    figures_dir: str = "../docs/report/figures"

    # research assistant (phase 8)
    llm_provider_order: str = "gemini,ollama,extractive"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-flash-latest"
    gemini_thinking: str = "low"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    llm_offline: bool = False  # true = skip hosted providers entirely

    # warehouse (phase 9): gold DuckDB file; gold Parquet goes to a `gold/` dir beside it
    warehouse_path: str = "../data/warehouse/delve.duckdb"

    # evaluation (phase 5+)
    eval_dir: str = "../eval"
    git_sha: str = ""  # passed in by `make eval` (containers have no .git)

    @property
    def secrets(self) -> list[str]:
        """Values that must never reach bronze metadata, logs or run errors."""
        keys = (self.openalex_api_key, self.semantic_scholar_api_key, self.gemini_api_key)
        return [s for s in keys if s]

    @model_validator(mode="after")
    def _no_default_secret_outside_dev(self) -> "Settings":
        if self.app_env != "dev" and self.secret_key == "change-me":
            raise ValueError("SECRET_KEY must be set when APP_ENV is not dev")
        return self

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.web_origin.split(",") if o.strip()]

    @property
    def cookie_secure(self) -> bool:
        return self.app_env != "dev"


@lru_cache
def get_settings() -> Settings:
    return Settings()
