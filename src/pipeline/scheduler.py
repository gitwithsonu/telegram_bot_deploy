from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from .ingestor import Ingestor

log = logging.getLogger(__name__)


class IngestorScheduler:
    """Runs the Ingestor on a fixed interval with optional jitter, plus
    exposes a manual `trigger_now()` for the bot's /ingest_now command.

    Tracks the last successful run + its stats so /stats can report them.
    """

    def __init__(
        self,
        ingestor: Ingestor,
        interval_minutes: int,
        jitter_seconds: int = 0,
    ):
        self._ingestor = ingestor
        self._interval = interval_minutes
        self._jitter = jitter_seconds
        self._scheduler = AsyncIOScheduler()
        self.last_run_at: Optional[datetime] = None
        self.last_run_stats: Optional[dict[str, int]] = None

    def start(self) -> None:
        # First run shortly after startup so the bot has data to show.
        first_run = datetime.now() + timedelta(seconds=15)
        self._scheduler.add_job(
            self._tick,
            trigger="interval",
            minutes=self._interval,
            jitter=self._jitter or None,
            next_run_time=first_run,
            id="ingest",
            coalesce=True,           # if a previous tick is still running, skip
            max_instances=1,
        )
        self._scheduler.start()
        log.info(
            "scheduler started: every %d min (jitter=%ds), first run %s",
            self._interval, self._jitter, first_run.isoformat(timespec="seconds"),
        )

    async def _tick(self) -> None:
        try:
            stats = await self._ingestor.run_once()
            self.last_run_at = datetime.now(tz=timezone.utc)
            self.last_run_stats = stats
        except Exception:
            log.exception("scheduled ingest failed")

    async def trigger_now(self) -> dict[str, int]:
        stats = await self._ingestor.run_once()
        self.last_run_at = datetime.now(tz=timezone.utc)
        self.last_run_stats = stats
        return stats

    def shutdown(self) -> None:
        self._scheduler.shutdown(wait=False)
