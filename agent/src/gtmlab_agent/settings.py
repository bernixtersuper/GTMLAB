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
    # Fails closed: without GTMLAB_ENV the service runs as production, which refuses the public dev
    # codes of seed_dev.sql and any code shorter than 8 characters (#157). `make dev`, compose,
    # the tests and the dry run set GTMLAB_ENV=local.
    env: Literal["local", "dev", "production"] = "production"
    # Pepper for access-code hashes; defaults to the JWT secret. Changing it invalidates every code.
    code_pepper: str | None = None
    # Failed logins per client IP (IPv6: per /64) per 5 minutes before 429 (#157), then a block of
    # 60 s that doubles each time the same IP trips it again. Only failures count and a right code
    # resets the counter. The limit is high enough for a venue wifi where many people share one
    # public address, but a shared IP that does trip it is locked for the block (they all wait).
    # Blocked attempts are not counted and do not extend the block.
    login_fail_per_ip: int = 30
    # Venue networks (CIDRs, comma-separated; the organizer can also mark one in the Cuentas tab).
    # There the per-IP limit is much higher (300 failures per 5 minutes, a real rate: a block keeps
    # the attempts that caused it) and blocks are short (30 s, doubling to 120 s). See trusted.py.
    # Only ranges of /24 (IPv4) or /48 (IPv6) and narrower are accepted.
    trusted_networks: str = ""
    trusted_fail_per_ip: int = 300
    trusted_block_s: float = 30.0
    # Failed logins in one minute, across all IPs, that raise the flood alert. It never blocks.
    login_fail_per_min_global: int = 120
    # Organizer-shaped codes: wrong guesses per 15 minutes per IP (#157), then a 15 minute block.
    # The right admin code always works, even from a blocked IP.
    organizer_fail_per_window: int = 5
    organizer_token_ttl_s: int = 12 * 3600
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
    # Kill switch trips at this LLM spend (design §7), counted from meter_since (unset = all time).
    # USD 150 since the owner lifted the cap on 17 Dec (ADR-0007: "nothing silly like USD 200"). The
    # organizer panel warns at 80% and 95%. The env value only
    # seeds `app_flag.spend_cap_usd` on first boot; after that the organizer raises it from the panel.
    spend_cap_usd: Decimal = Decimal("150")
    # Hard ceiling for the runtime override (organizer panel "Subir tope", #162).
    spend_cap_max_usd: Decimal = Decimal("400")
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
