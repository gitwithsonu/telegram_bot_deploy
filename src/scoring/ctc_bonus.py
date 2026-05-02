from __future__ import annotations

from src.domain.job import Job

from .base import Scorer


class CTCBonusScorer(Scorer):
    """1.0 if CTC is mentioned in the post, else 0.0. Followers respond more
    when the salary is visible — keep this as a small bonus weight, not a
    hard filter (most channel posts omit CTC)."""

    def score(self, job: Job) -> float:
        return 1.0 if job.ctc_known else 0.0