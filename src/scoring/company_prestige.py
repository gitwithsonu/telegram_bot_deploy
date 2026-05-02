from __future__ import annotations

from src.domain.job import Job

from .base import Scorer


class CompanyPrestigeScorer(Scorer):
    """Tier-based prestige score. Case-insensitive substring match: any tier
    company name appearing inside the extracted company name wins. Unmatched
    companies fall back to the `default` tier score.

    Tier scores in config are 0-100 ints; this scorer normalizes to 0-1.
    """

    def __init__(self, tiers: dict[str, int], tier_lists: dict[str, list[str]]):
        self._default_score = tiers.get("default", 0) / 100.0
        # Precompute lowercase tier_name -> list of lowercased companies
        self._tier_companies: list[tuple[float, list[str]]] = []
        for tier_name, companies in tier_lists.items():
            score = tiers.get(tier_name, 0) / 100.0
            self._tier_companies.append(
                (score, [c.lower() for c in companies])
            )
        # Sort tiers by score descending so we match strongest tier first.
        self._tier_companies.sort(key=lambda t: t[0], reverse=True)

    def score(self, job: Job) -> float:
        name = job.company_name.lower()
        for tier_score, companies in self._tier_companies:
            if any(c in name for c in companies):
                return tier_score
        return self._default_score