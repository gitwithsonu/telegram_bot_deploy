from __future__ import annotations

from src.domain.job import Job

from .base import Scorer


class YoEFitScorer(Scorer):
    """Score after the hard YoE filter has already passed. Jobs with stated
    YoE that fits the target window get 1.0; jobs without stated YoE get 0.7
    (slight penalty since we can't verify fit)."""

    def score(self, job: Job) -> float:
        if job.min_yoe is None:
            return 0.7
        return 1.0