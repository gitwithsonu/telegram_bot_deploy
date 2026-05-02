from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from src.domain.job import RawJob


class JobSource(ABC):
    """Adapter pattern. Each concrete source returns RawJob items in a uniform
    shape, regardless of the underlying provider (Telegram channel, LinkedIn
    API, Naukri scrape, etc.). The pipeline doesn't care which is which.
    """

    name: str  # human label set by the factory from config

    @abstractmethod
    async def fetch(self) -> Sequence[RawJob]:
        """Pull a batch of raw postings. Implementations must:
          * be safe to call repeatedly (the repository handles dedup),
          * not raise on transient per-item errors — log and skip,
          * never return more than the source's configured limit.
        """
        raise NotImplementedError
