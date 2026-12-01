from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service configuration, read from env vars prefixed `GTMLAB_`."""

    model_config = SettingsConfigDict(env_prefix="GTMLAB_")

    database_url: str = "postgresql://gtmlab:gtmlab@localhost:5433/gtmlab"
    jwt_secret: str
    # fake: scripted model, no network (default for dev and tests). bedrock: real calls (T-05).
    llm_backend: Literal["fake", "bedrock"] = "fake"
    # AGENT_ENABLED=0 boots only the platform routers (design §4.4, FR-19).
    agent_enabled: bool = True
    cors_origins: list[str] = ["http://localhost:3000"]
