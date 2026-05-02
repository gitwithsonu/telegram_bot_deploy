from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.job import Job


class Scorer(ABC):
    """Strategy pattern. Each scorer returns a float in [0.0, 1.0]. The
    composite scorer combines them via weighted sum.
    """

    @abstractmethod
    def score(self, job: Job) -> float:
        raise NotImplementedError