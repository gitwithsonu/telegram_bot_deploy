from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from src.domain.job import Job, RawJob


class LLMExtractor(ABC):
    """Adapter pattern. Turns a RawJob (free-form source text) into a fully
    populated Job, or returns None if the text isn't a real job posting or
    extraction fails.
    """

    @abstractmethod
    async def extract(self, raw: RawJob) -> Optional[Job]:
        raise NotImplementedError
