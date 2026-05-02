from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Secrets(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    telegram_api_id: int = Field(..., alias="TELEGRAM_API_ID")
    telegram_api_hash: str = Field(..., alias="TELEGRAM_API_HASH")
    telegram_bot_token: str = Field(..., alias="TELEGRAM_BOT_TOKEN")
    telegram_session_string: str = Field("", alias="TELEGRAM_SESSION_STRING")

    anthropic_api_key: str = Field("", alias="ANTHROPIC_API_KEY")
    openai_api_key: str = Field("", alias="OPENAI_API_KEY")

    admin_user_ids_raw: str = Field("", alias="ADMIN_USER_IDS")

    @property
    def admin_user_ids(self) -> list[int]:
        return [int(x) for x in self.admin_user_ids_raw.split(",") if x.strip()]


class AppCfg(BaseModel):
    db_path: str
    freshness_window_days: int


class LLMCfg(BaseModel):
    provider: Literal["anthropic", "openai"]
    extractor_model: str
    agent_model: str
    temperature: float = 0.2
    max_tokens: int = 1024


class SourceCfg(BaseModel):
    type: str
    name: str
    enabled: bool = True
    fetch_limit_per_channel: int = 5
    channels: list[str] = []


class IngestorCfg(BaseModel):
    interval_minutes: int
    jitter_seconds: int = 0


class ScoringWeights(BaseModel):
    company_prestige: float
    recency: float
    yoe_fit: float
    ctc_bonus: float


class ScoringCfg(BaseModel):
    weights: ScoringWeights
    max_yoe: int
    recency_decay_days: int
    company_tiers: dict[str, int]
    company_tier_lists: dict[str, list[str]]
    diversify: bool = True


class PostFormatCfg(BaseModel):
    template: str
    # Used by the "Random 5" feature — one post combining 5 jobs.
    # Receives `jobs` (list of Job pydantic models) instead of single fields.
    template_combined: str = (
        "🚀 5 Hidden Hiring Opportunities Today!\n"
        "\n"
        "{% for job in jobs -%}\n"
        "{{ loop.index }}. {{ job.company_name | unibold }} — {{ job.job_title }}\n"
        "   💼 {{ job.yoe_text or 'Open' }} | 💰 {{ job.ctc or 'N/A' }} | 📍 {{ job.location or 'N/A' }}\n"
        "   🔗 {{ job.job_link or job.source_url or '(see original)' }}\n"
        "\n"
        "{% endfor %}"
        "#hiring #freshers #jobs #placements\n"
    )


class PosterThemeCfg(BaseModel):
    name: str
    template: str | None = None
    enabled: bool = True


class DayCounterCfg(BaseModel):
    start_date: str = "2026-04-28"
    label: str = "Day {n} of Hidden Jobs"


class PosterCfg(BaseModel):
    rotation: Literal["random", "round_robin"]
    output_dir: str
    themes: list[PosterThemeCfg]
    palette: list[str]
    fonts: dict[str, str]
    day_counter: DayCounterCfg = DayCounterCfg()


class Config(BaseModel):
    app: AppCfg
    llm: LLMCfg
    sources: list[SourceCfg]
    ingestor: IngestorCfg
    scoring: ScoringCfg
    post_format: PostFormatCfg
    poster: PosterCfg

    @classmethod
    def load(cls, path: Path | str | None = None) -> "Config":
        path = Path(path) if path else REPO_ROOT / "config.yaml"
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        return cls.model_validate(data)


@lru_cache(maxsize=1)
def get_secrets() -> Secrets:
    return Secrets()


@lru_cache(maxsize=1)
def get_config() -> Config:
    return Config.load()
