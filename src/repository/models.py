from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class JobORM(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # provenance
    source_type: Mapped[str] = mapped_column(String(64), index=True)
    source_name: Mapped[str] = mapped_column(String(128))
    source_msg_id: Mapped[str] = mapped_column(String(128), index=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)

    # extracted
    company_name: Mapped[str] = mapped_column(String(256), index=True)
    job_title: Mapped[str] = mapped_column(String(512))
    yoe_text: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    min_yoe: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_yoe: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ctc: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    job_link: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    apply_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # derived / pipeline state
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    score: Mapped[Optional[float]] = mapped_column(Float, index=True, nullable=True)
    seen: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
