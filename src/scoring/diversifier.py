from __future__ import annotations

from typing import Sequence

from src.domain.job import Job

from .company_prestige import CompanyPrestigeScorer


class TierDiversifier:
    """Spreads the top-N picks across company prestige tiers so MAANG doesn't
    dominate the result. Round-robin picks one job from each tier (highest
    prestige first) until N is reached.

    Within a single tier the input order is preserved — callers should pass
    a pool already sorted by composite score (highest first).
    """

    def __init__(self, prestige_scorer: CompanyPrestigeScorer):
        self._prestige = prestige_scorer

    def diversify(self, jobs: Sequence[Job], n: int) -> list[Job]:
        if n <= 0 or not jobs:
            return []

        # Bucket jobs by their prestige score, rounded so ties (same tier)
        # land in the same bucket.
        buckets: dict[float, list[Job]] = {}
        for j in jobs:
            band = round(self._prestige.score(j), 2)
            buckets.setdefault(band, []).append(j)

        # Walk tiers high-to-low; one pick per tier per pass.
        sorted_bands = sorted(buckets.keys(), reverse=True)
        out: list[Job] = []
        while len(out) < n and any(buckets[b] for b in sorted_bands):
            for b in sorted_bands:
                if not buckets[b]:
                    continue
                out.append(buckets[b].pop(0))
                if len(out) >= n:
                    break
        return out


class NoOpDiversifier:
    """Pass-through: just trims to N. Used when scoring.diversify=false."""

    def diversify(self, jobs: Sequence[Job], n: int) -> list[Job]:
        return list(jobs)[:n]