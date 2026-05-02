from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from src.domain.job import Job, RawJob

from .base import LLMExtractor
from .schema import JobExtraction

log = logging.getLogger(__name__)


SYSTEM_PROMPT = """You are a strict data extractor for Indian job postings shared on Telegram channels.

Given a message, extract structured fields. If the message is not a real job posting (memes, news, channel announcements, study material, generic advice), set `is_job_posting=False` and leave other fields empty.

Rules:
- company_name: the hiring company. Strip phrases like "is hiring", "wants to hire".
- job_title: the role (e.g. "Software Engineer", "SDE-1", "Data Analyst").
- yoe_text: copy the experience string verbatim if present.
- min_yoe / max_yoe: integers parsed from yoe_text. "Freshers" = 0..0. "0-3 years" = 0..3. "3+ yrs" = 3..3.
- ctc: salary string verbatim if mentioned. Null if not mentioned.
- location: city, "Remote", "Hybrid - Bangalore". Comma-separated if multiple.
- job_link: the application URL if one is in the text.
- apply_deadline_iso: if a deadline is mentioned, output ISO date (YYYY-MM-DD). Today's date is {today_iso}; use it to resolve relative dates ("by Friday", "next Monday").
- Do NOT fabricate values. Use null when uncertain.
"""


def _parse_iso_date(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        d = date.fromisoformat(s.strip())
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def _to_job(raw: RawJob, ext: JobExtraction) -> Optional[Job]:
    if not ext.is_job_posting:
        return None
    if not ext.company_name.strip() or not ext.job_title.strip():
        return None

    return Job(
        source_type=raw.source_type,
        source_name=raw.source_name,
        source_msg_id=raw.source_msg_id,
        source_url=raw.source_url,
        raw_text=raw.raw_text,
        fetched_at=raw.fetched_at,
        content_hash=raw.content_hash,
        company_name=ext.company_name.strip(),
        job_title=ext.job_title.strip(),
        yoe_text=ext.yoe_text,
        min_yoe=ext.min_yoe,
        max_yoe=ext.max_yoe,
        ctc=ext.ctc,
        location=ext.location,
        job_link=ext.job_link or raw.source_url,
        apply_deadline=_parse_iso_date(ext.apply_deadline_iso),
        # expires_at, score, seen are filled later by the pipeline / scorer.
    )


class LangChainExtractor(LLMExtractor):
    """One implementation that works with any LangChain BaseChatModel that
    supports `.with_structured_output(PydanticModel)`. The factory wires up
    the concrete provider (Anthropic / OpenAI / etc.).
    """

    def __init__(self, chat: BaseChatModel):
        self._chat = chat.with_structured_output(JobExtraction)

    async def extract(self, raw: RawJob) -> Optional[Job]:
        system = SYSTEM_PROMPT.format(today_iso=date.today().isoformat())
        try:
            result: JobExtraction = await self._chat.ainvoke([
                SystemMessage(content=system),
                HumanMessage(content=raw.raw_text),
            ])
        except Exception as e:
            log.exception("LLM extract failed for msg %s: %s", raw.source_msg_id, e)
            return None

        return _to_job(raw, result)