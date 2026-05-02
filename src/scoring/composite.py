from __future__ import annotations

from typing import Optional

from src.config.settings import ScoringWeights
from src.domain.job import Job

from .company_prestige import CompanyPrestigeScorer
from .ctc_bonus import CTCBonusScorer
from .recency import RecencyScorer
from .yoe_fit import YoEFitScorer


class CompositeScorer:
    """Weighted composite of the individual strategy scorers, plus a hard
    YoE filter (jobs requiring more experience than `max_yoe` are dropped).

    `score(job)` returns:
      * a float in roughly [0, 1] for kept jobs
      * `None` for jobs that fail the hard filter (caller drops them)
    """

    def __init__(
        self,
        weights: ScoringWeights,
        recency: RecencyScorer,
        prestige: CompanyPrestigeScorer,
        yoe_fit: YoEFitScorer,
        ctc_bonus: CTCBonusScorer,
        max_yoe: int,
    ):
        self._w = weights
        self._recency = recency
        self._prestige = prestige
        self._yoe_fit = yoe_fit
        self._ctc_bonus = ctc_bonus
        self._max_yoe = max_yoe

    @property
    def prestige(self) -> CompanyPrestigeScorer:
        """Exposed so the diversifier can re-bucket jobs by tier without
        instantiating a second copy of the scorer."""
        return self._prestige

    def passes_hard_filter(self, job: Job) -> bool:
        if job.min_yoe is not None and job.min_yoe > self._max_yoe:
            return False
        return True

    def score(self, job: Job) -> Optional[float]:
        if not self.passes_hard_filter(job):
            return None
        return (
            self._w.company_prestige * self._prestige.score(job)
            + self._w.recency * self._recency.score(job)
            + self._w.yoe_fit * self._yoe_fit.score(job)
            + self._w.ctc_bonus * self._ctc_bonus.score(job)
        )