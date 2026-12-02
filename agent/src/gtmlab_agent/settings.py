from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service configuration, read from env vars prefixed `GTMLAB_`."""

    model_config = SettingsConfigDict(env_prefix="GTMLAB_")

    database_url: str = "postgresql://gtmlab:gtmlab@localhost:5433/gtmlab"
    jwt_secret: str = Field(min_length=32)  # HS256 needs >= 32 bytes (RFC 7518 §3.2)
    # fake: scripted model, no network (default for dev and tests). bedrock: real calls (T-05).
    llm_backend: Literal["fake", "bedrock"] = "fake"
    aws_region: str = "sa-east-1"  # ADR-0009
    # Kill switch trips at this LLM spend (design §7): USD 20 for dev/evals, USD 25 on event night,
    # counted from meter_since (unset = all time).
    spend_cap_usd: Decimal = Decimal("20")
    meter_since: datetime | None = None
    # AGENT_ENABLED=0 boots only the platform routers (design §4.4, FR-19).
    agent_enabled: bool = True
    # local/dev convenience; in the cloud migrations run as a deploy step
    auto_migrate: bool = True
    chat_rate_per_min: int = 6  # per team (NFR-07)
    checkpoints_path: str = "../config/checkpoints.yaml"
    cors_origins: list[str] = ["http://localhost:3000"]
