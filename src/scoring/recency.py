from __future__ import annotations

from src.domain.job import Job, utc_now

from .base import Scorer


class RecencyScorer(Scorer):
    """Linear decay: 1.0 today, 0.0 at `decay_days`, clamped at the edges."""

    def __init__(self, decay_days: int):
        self.decay_days = max(1, decay_days)

    def score(self, job: Job) -> float:
        age_days = (utc_now() - job.fetched_at).total_seconds() / 86400.0
        if age_days <= 0:
            return 1.0
        if age_days >= self.decay_days:
            return 0.0
        return 1.0 - (age_days / self.decay_days)