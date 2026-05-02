from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field, computed_field


def utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def make_content_hash(text: str) -> str:
    """Stable dedup key derived from raw text. Strip-normalised so trivial
    whitespace differences don't produce duplicate rows."""
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()


class RawJob(BaseModel):
    """A job posting fetched from a source, before LLM extraction.

    Every JobSource adapter returns a list of these. The pipeline then runs
    an LLMExtractor on each to produce a fully-populated `Job`.
    """

    source_type: str                       # e.g. "telegram_channel"
    source_name: str                       # human label from config
    source_msg_id: str                     # source-specific id (for traceback)
    source_url: Optional[str] = None       # link back to the original post
    raw_text: str
    fetched_at: datetime = Field(default_factory=utc_now)

    @computed_field  # type: ignore[misc]
    @property
    def content_hash(self) -> str:
        return make_content_hash(self.raw_text)


class Job(BaseModel):
    """Canonical, fully-extracted job posting. Stored in the repository and
    surfaced to the chat agent.
    """

    # provenance (carried from RawJob)
    source_type: str
    source_name: str
    source_msg_id: str
    source_url: Optional[str] = None
    raw_text: str
    fetched_at: datetime
    content_hash: str

    # extracted fields
    company_name: str
    job_title: str
    yoe_text: Optional[str] = None         # original "0-3 years" string
    min_yoe: Optional[int] = None          # parsed lower bound
    max_yoe: Optional[int] = None          # parsed upper bound
    ctc: Optional[str] = None
    location: Optional[str] = None
    job_link: Optional[str] = None
    apply_deadline: Optional[datetime] = None

    # derived / pipeline state
    expires_at: Optional[datetime] = None
    score: Optional[float] = None
    seen: bool = False

    @property
    def ctc_known(self) -> bool:
        return bool(self.ctc and self.ctc.strip())
