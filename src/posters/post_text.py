from __future__ import annotations

from datetime import datetime
from typing import Sequence

import jinja2

from src.config.settings import PostFormatCfg
from src.domain.job import Job

from ._helpers import to_unicode_bold


class PostTextFormatter:
    """Renders Job(s) into LinkedIn-ready post text via Jinja.

    - render(job) → single-job post (template_str)
    - render_combined(jobs) → multi-job post (template_combined_str), used by
      the bot's Random-5 flow.

    Available Jinja filters:
      • `unibold` — convert text to Unicode sans-serif bold (renders bold on
        LinkedIn even when pasted as plain text). Use it on company names.
    """

    def __init__(self, template_str: str, template_combined_str: str):
        env = jinja2.Environment(
            undefined=jinja2.ChainableUndefined,
            autoescape=False,
            keep_trailing_newline=True,
        )
        env.filters["unibold"] = to_unicode_bold
        self._template = env.from_string(template_str)
        self._template_combined = env.from_string(template_combined_str)

    def render(self, job: Job) -> str:
        return self._template.render(
            company_name=job.company_name,
            job_title=job.job_title,
            yoe=job.yoe_text or "Not specified",
            ctc=job.ctc or "Not specified",
            location=job.location or "Not specified",
            job_link=job.job_link or "(see original post)",
            today_date=datetime.now().strftime("%d %b %Y"),
        )

    def render_combined(self, jobs: Sequence[Job]) -> str:
        return self._template_combined.render(
            jobs=list(jobs),
            today_date=datetime.now().strftime("%d %b %Y"),
        )


def build_post_text_formatter(cfg: PostFormatCfg) -> PostTextFormatter:
    return PostTextFormatter(cfg.template, cfg.template_combined)
