from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "dev"

    # Auth
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 45
    refresh_token_expire_days: int = 7

    # Postgres
    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379

    # Qdrant (not used until Phase 2, kept here so config is centralized)
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_api_key: str | None = None

    # GitHub connector (optional - only needed for private repos, §15)
    github_token: str | None = None

    # LLM (direct Ollama call for Phase 3 - see agent/nodes/generate.py)
    ollama_base_url: str = "http://localhost:11434"

    # Web search fallback (Phase 4)
    searxng_base_url: str = "http://localhost:8080"

    # Token budgets (§10). Generous dev defaults - tune per deployment.
    daily_token_budget_per_user: int = 200_000
    monthly_token_budget_per_user: int = 3_000_000

    # CORS
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def psycopg_database_url(self) -> str:
        """For langgraph's PostgresSaver, which uses psycopg (sync) rather
        than asyncpg - see agent/graph.py's checkpointer setup for why sync,
        not async, on Windows."""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
