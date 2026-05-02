from __future__ import annotations

import logging

from langchain_core.tools import tool

from src.domain.job import Job
from src.posters.poster_engine import PosterEngine
from src.posters.post_text import PostTextFormatter
from src.repository.job_repo import JobRepository

log = logging.getLogger(__name__)

# Sentinel the bot frontend looks for in tool results to know an image
# attachment should be sent. Keep in sync with src/bot/telegram_bot.py.
POSTER_PATH_SENTINEL = "POSTER_PATH::"


def _format_job_one_line(idx: int, j: Job) -> str:
    score_str = f" | Score: {j.score:.2f}" if j.score is not None else ""
    return (
        f"{idx}. [{j.content_hash[:12]}] "
        f"{j.company_name} — {j.job_title} "
        f"| Loc: {j.location or 'N/A'} "
        f"| YoE: {j.yoe_text or 'Open'} "
        f"| CTC: {j.ctc or 'N/A'}"
        f"{score_str}"
    )


def _format_job_full(j: Job) -> str:
    score_line = f"Score: {j.score:.3f}\n" if j.score is not None else ""
    return (
        f"Company: {j.company_name}\n"
        f"Role: {j.job_title}\n"
        f"Experience: {j.yoe_text or 'Open'}\n"
        f"CTC: {j.ctc or 'Not specified'}\n"
        f"Location: {j.location or 'Not specified'}\n"
        f"Apply: {j.job_link or j.source_url or 'See original post'}\n"
        f"Posted: {j.fetched_at.strftime('%d %b %Y')}\n"
        f"{score_line}"
        f"Source: {j.source_type}/{j.source_name}"
    )


def build_agent_tools(
    repo: JobRepository,
    formatter: PostTextFormatter,
    poster_engine: PosterEngine,
    diversifier,
):
    """Closures bind shared services to the LangChain tool functions.

    `diversifier` is either a TierDiversifier (default) or NoOpDiversifier;
    it spreads picks across company prestige tiers so MAANG doesn't dominate.
    """

    @tool
    def get_top_jobs(n: int = 20) -> str:
        """Return up to N best fresh, ranked Indian job postings, spread
        across multiple company prestige tiers (MAANG / top-product /
        Indian-services / well-known / other) rather than all from the top.

        Each line includes a 12-char content_hash in brackets — use that hash
        as the identifier when calling other tools (get_job_details,
        generate_linkedin_post, generate_poster).
        """
        n = max(1, min(n, 30))
        # Pull a larger pool sorted by composite score, then diversify.
        pool = repo.top_n_today(n=n * 5)
        jobs = diversifier.diversify(pool, n=n)
        if not jobs:
            return "No fresh jobs in the database. Ask the user to run /ingest_now."
        lines = ["Top jobs (mixed across tiers):"]
        for i, j in enumerate(jobs, 1):
            lines.append(_format_job_one_line(i, j))
        return "\n".join(lines)

    @tool
    def get_job_details(content_hash_prefix: str) -> str:
        """Full details for one job, identified by its content_hash prefix
        (the 12-char id from get_top_jobs)."""
        job = repo.find_by_hash_prefix(content_hash_prefix)
        if job is None:
            return f"No job found for id {content_hash_prefix!r} (or ambiguous)."
        return _format_job_full(job)

    @tool
    def generate_linkedin_post(content_hash_prefix: str) -> str:
        """Render a LinkedIn-ready text post for a job. Returns the post text."""
        job = repo.find_by_hash_prefix(content_hash_prefix)
        if job is None:
            return f"No job found for id {content_hash_prefix!r}."
        return formatter.render(job)

    @tool
    def generate_poster(content_hash_prefix: str) -> str:
        """Render a unique poster image for a job. Returns a sentinel-prefixed
        file path; the bot frontend attaches the image to the chat."""
        job = repo.find_by_hash_prefix(content_hash_prefix)
        if job is None:
            return f"No job found for id {content_hash_prefix!r}."
        path = poster_engine.render(job)
        repo.mark_seen(job.content_hash)
        return f"{POSTER_PATH_SENTINEL}{path}"

    return [get_top_jobs, get_job_details, generate_linkedin_post, generate_poster]