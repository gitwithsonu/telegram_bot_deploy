from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Iterable, Optional

from sqlalchemy import create_engine, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from src.domain.job import Job, utc_now

from .models import Base, JobORM


def _orm_to_domain(o: JobORM) -> Job:
    return Job(
        source_type=o.source_type,
        source_name=o.source_name,
        source_msg_id=o.source_msg_id,
        source_url=o.source_url,
        raw_text=o.raw_text,
        fetched_at=o.fetched_at,
        content_hash=o.content_hash,
        company_name=o.company_name,
        job_title=o.job_title,
        yoe_text=o.yoe_text,
        min_yoe=o.min_yoe,
        max_yoe=o.max_yoe,
        ctc=o.ctc,
        location=o.location,
        job_link=o.job_link,
        apply_deadline=o.apply_deadline,
        expires_at=o.expires_at,
        score=o.score,
        seen=o.seen,
    )


def _domain_to_orm(j: Job) -> JobORM:
    return JobORM(
        source_type=j.source_type,
        source_name=j.source_name,
        source_msg_id=j.source_msg_id,
        source_url=j.source_url,
        raw_text=j.raw_text,
        fetched_at=j.fetched_at,
        content_hash=j.content_hash,
        company_name=j.company_name,
        job_title=j.job_title,
        yoe_text=j.yoe_text,
        min_yoe=j.min_yoe,
        max_yoe=j.max_yoe,
        ctc=j.ctc,
        location=j.location,
        job_link=j.job_link,
        apply_deadline=j.apply_deadline,
        expires_at=j.expires_at,
        score=j.score,
        seen=j.seen,
    )


class JobRepository:
    """Sync SQLite repository. Call from async via `asyncio.to_thread` when
    you need to keep the event loop responsive (Telethon, LangGraph)."""

    def __init__(self, db_path: str | Path):
        db_path = Path(db_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite:///{db_path}"
        self._engine: Engine = create_engine(url, echo=False, future=True)
        self._Session = sessionmaker(self._engine, expire_on_commit=False)
        Base.metadata.create_all(self._engine)

    # ----- writes -----

    def add_if_new(self, job: Job) -> bool:
        """Insert if `content_hash` not already stored. Returns True if added."""
        with self._Session() as s:
            existing = s.scalar(
                select(JobORM.id).where(JobORM.content_hash == job.content_hash)
            )
            if existing is not None:
                return False
            s.add(_domain_to_orm(job))
            s.commit()
            return True

    def add_many_if_new(self, jobs: Iterable[Job]) -> int:
        """Bulk-add. Returns number actually inserted."""
        added = 0
        for job in jobs:
            if self.add_if_new(job):
                added += 1
        return added

    def mark_seen(self, content_hash: str) -> None:
        with self._Session() as s:
            row = s.scalar(select(JobORM).where(JobORM.content_hash == content_hash))
            if row is not None:
                row.seen = True
                s.commit()

    def update_score(self, content_hash: str, score: float) -> None:
        with self._Session() as s:
            row = s.scalar(select(JobORM).where(JobORM.content_hash == content_hash))
            if row is not None:
                row.score = score
                s.commit()

    # ----- reads -----

    def exists_by_hash(self, content_hash: str) -> bool:
        with self._Session() as s:
            return s.scalar(
                select(JobORM.id).where(JobORM.content_hash == content_hash)
            ) is not None

    def get_by_hash(self, content_hash: str) -> Optional[Job]:
        with self._Session() as s:
            row = s.scalar(select(JobORM).where(JobORM.content_hash == content_hash))
            return _orm_to_domain(row) if row else None

    def find_by_hash_prefix(self, prefix: str) -> Optional[Job]:
        """Resolve a hash prefix (>=6 chars) to a single job. Returns None if
        no match or ambiguous (multiple matches)."""
        prefix = (prefix or "").strip().lower()
        if len(prefix) < 6:
            return None
        with self._Session() as s:
            rows = s.scalars(
                select(JobORM).where(JobORM.content_hash.startswith(prefix)).limit(2)
            ).all()
        if len(rows) != 1:
            return None
        return _orm_to_domain(rows[0])

    def top_n_today(
        self,
        n: int = 6,
        freshness_days: int = 5,
        include_seen: bool = False,
    ) -> list[Job]:
        """Top scored, non-expired, fresh jobs. Skips already-seen by default."""
        cutoff = utc_now() - timedelta(days=freshness_days)
        now = utc_now()
        with self._Session() as s:
            stmt = (
                select(JobORM)
                .where(JobORM.fetched_at >= cutoff)
                .where(
                    (JobORM.expires_at.is_(None)) | (JobORM.expires_at > now)
                )
                .order_by(JobORM.score.desc().nulls_last(), JobORM.fetched_at.desc())
                .limit(n)
            )
            if not include_seen:
                stmt = stmt.where(JobORM.seen.is_(False))
            rows = s.scalars(stmt).all()
            return [_orm_to_domain(r) for r in rows]

    def count(self) -> int:
        with self._Session() as s:
            return s.scalar(select(func.count(JobORM.id))) or 0

    def count_since(self, since) -> int:
        """Count jobs fetched at or after `since` (a timezone-aware datetime)."""
        with self._Session() as s:
            return s.scalar(
                select(func.count(JobORM.id)).where(JobORM.fetched_at >= since)
            ) or 0
