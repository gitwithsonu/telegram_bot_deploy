from __future__ import annotations

from src.config.settings import ScoringCfg

from .company_prestige import CompanyPrestigeScorer
from .composite import CompositeScorer
from .ctc_bonus import CTCBonusScorer
from .diversifier import NoOpDiversifier, TierDiversifier
from .recency import RecencyScorer
from .yoe_fit import YoEFitScorer


def build_scorer(cfg: ScoringCfg) -> CompositeScorer:
    return CompositeScorer(
        weights=cfg.weights,
        recency=RecencyScorer(cfg.recency_decay_days),
        prestige=CompanyPrestigeScorer(cfg.company_tiers, cfg.company_tier_lists),
        yoe_fit=YoEFitScorer(),
        ctc_bonus=CTCBonusScorer(),
        max_yoe=cfg.max_yoe,
    )


def build_diversifier(cfg: ScoringCfg, scorer: CompositeScorer):
    """Returns TierDiversifier if cfg.diversify, else NoOpDiversifier."""
    if cfg.diversify:
        return TierDiversifier(scorer.prestige)
    return NoOpDiversifier()