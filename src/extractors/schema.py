from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class JobExtraction(BaseModel):
    """Schema the LLM is asked to fill via structured output. Kept separate
    from the domain `Job` so the LLM never sees provenance/persistence fields.
    """

    is_job_posting: bool = Field(
        description="True only if the text is an actual job posting. Set False "
                    "for memes, news, channel announcements, study material, etc."
    )
    company_name: str = Field(
        default="",
        description="Hiring company. Strip phrases like 'is hiring' / 'wants to hire'."
    )
    job_title: str = Field(
        default="",
        description="Role title, e.g. 'Software Engineer', 'SDE-1', 'Data Analyst'."
    )
    yoe_text: Optional[str] = Field(
        default=None,
        description="Experience string verbatim if present (e.g. '0-3 years', 'Freshers')."
    )
    min_yoe: Optional[int] = Field(
        default=None,
        description="Minimum years of experience. 'Freshers' = 0. '3+ yrs' = 3."
    )
    max_yoe: Optional[int] = Field(
        default=None,
        description="Maximum years of experience. '0-3 years' = 3. '3+ yrs' = 3."
    )
    ctc: Optional[str] = Field(
        default=None,
        description="Salary string verbatim if mentioned (e.g. '12 LPA', '₹8-10 LPA')."
    )
    location: Optional[str] = Field(
        default=None,
        description="City, 'Remote', or 'Hybrid - Bangalore'. Comma-separated if multiple."
    )
    job_link: Optional[str] = Field(
        default=None,
        description="Application URL if present in the text."
    )
    apply_deadline_iso: Optional[str] = Field(
        default=None,
        description="Deadline as ISO date (YYYY-MM-DD). Resolve relative dates "
                    "using today's date provided in the system prompt."
    )