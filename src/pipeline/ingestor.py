from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Sequence

from src.config.settings import AppCfg
from src.domain.job import Job
from src.extractors.base import LLMExtractor
from src.repository.job_repo import JobRepository
from src.scoring.composite import CompositeScorer
from src.sources.base import JobSource

log = logging.getLogger(__name__)

EXTRACT_CONCURRENCY = 5  # bounded so we don't burst the LLM API


class Ingestor:
    """End-to-end pipeline: sources -> dedup -> extract -> score -> store.

    Idempotent: safe to re-run. Dedup happens twice — pre-extraction (cheap,
    against the DB by content hash) so we don't spend LLM calls on jobs we
    already have, and post-storage (DB unique constraint on content_hash).
    """

    def __init__(
        self,
        sources: Sequence[JobSource],
        extractor: LLMExtractor,
        scorer: CompositeScorer,
        repo: JobRepository,
        app_cfg: AppCfg,
    ):
        self._sources = list(sources)
        self._extractor = extractor
        self._scorer = scorer
        self._repo = repo
        self._app_cfg = app_cfg

    async def run_once(self) -> dict[str, int]:
        # 1. Fetch from every source. One bad source must not stop the rest.
        all_raw = []
        for src in self._sources:
            try:
                items = await src.fetch()
                log.info("source %s -> %d items", src.name, len(items))
                all_raw.extend(items)
            except Exception:
                log.exception("source %s failed", src.name)
                continue

        # 2. Pre-extraction dedup against the DB (skip LLM for known content).
        new_raw = [r for r in all_raw if not self._repo.exists_by_hash(r.content_hash)]

        # 3. Bounded-concurrency extraction.
        sem = asyncio.Semaphore(EXTRACT_CONCURRENCY)

        async def _extract(r):
            async with sem:
                return await self._extractor.extract(r)

        extract_results = await asyncio.gather(*(_extract(r) for r in new_raw))
        extracted: list[Job] = [j for j in extract_results if j is not None]

        # 4. Score + hard-filter + compute expiry.
        kept: list[Job] = []
        for j in extracted:
            s = self._scorer.score(j)
            if s is None:           # YoE hard filter rejected it
                continue
            j.score = s
            j.expires_at = self._compute_expiry(j)
            kept.append(j)

        # 5. Store. add_many_if_new is idempotent on content_hash.
        stored = self._repo.add_many_if_new(kept)

        stats = {
            "fetched": len(all_raw),
            "new_raw": len(new_raw),
            "extracted": len(extracted),
            "kept_after_filter": len(kept),
            "stored": stored,
        }
        log.info("ingest stats: %s", stats)
        return stats

    def _compute_expiry(self, job: Job):
        if job.apply_deadline:
            return job.apply_deadline
        return job.fetched_at + timedelta(days=self._app_cfg.freshness_window_days)
