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
    # spec 003 FR-18: classify canvases with the LLM even on the fake backend (dev, tests). With
    # bedrock the LLM classifier is always used; it falls back to keywords on any failure.
    classifier_llm: bool = False
    # spec 002 FR-14: word influencer replies with the LLM even on the fake backend (dev, tests).
    # With bedrock it is always on; any failure keeps the deterministic template.
    influencer_llm: bool = False
    # spec 003 FR-13: classify survey options with the LLM even on the fake backend (dev, tests).
    # With bedrock it is always on; any failure falls back to keywords.
    survey_llm: bool = False
    # spec 002 FR-07: rewrite case narratives in a more natural tone with the LLM. Off by default;
    # on any failure the deterministic narrative is shown.
    case_wording_llm: bool = False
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
    cases_path: str = "../config/cases.yaml"  # spec 002 case library and game settings
    rubric_path: str = "../config/rubric.yaml"  # spec 003 FR-02: jury rubric, weights, tie margin
    schedule_path: str = "../config/schedule.yaml"  # spec 002 FR-30: default until staff save one
    # spec 003 FR-17: synthetic market, loaded into `persona` at boot when the table is empty
    market_path: str = "../config/market.yaml"
    market_autoload: bool = True
    social_path: str = "../config/social.yaml"  # spec 003 FR-08, FR-09: post kinds and stickers
    consigna_path: str = "../config/consigna.yaml"  # spec 003 FR-07: "Cómo se juega"
    verticals_path: str = "../config/verticals.yaml"  # spec 004 FR-01
    achievements_path: str = "../config/achievements.yaml"  # spec 004 FR-05
    # Dev and dry run only: start the server clock at this time (e.g. 2026-12-18T22:05:00-03:00)
    # so the event timeline can be reviewed before the night. Unset in the cloud.
    clock_start: datetime | None = None
    upload_dir: str = "../var/uploads"  # decks (FR-18); S3 in the cloud later
    cors_origins: list[str] = ["http://localhost:3000"]
    # Vercel preview URLs change per deployment, so they can't be listed. Full-match regex (ADR-0010).
    cors_origin_regex: str | None = None
