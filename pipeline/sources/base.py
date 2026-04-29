from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable, List

from pipeline.models import Listing


@dataclass
class SourceConfig:
    source_id: str
    base_url: str


class BaseSource(ABC):
    config: SourceConfig

    def __init__(self, config: SourceConfig) -> None:
        self.config = config

    @abstractmethod
    def fetch(self, models: List[str]) -> str:
        """Return raw payload as text."""

    @abstractmethod
    def parse(self, raw: str, models: List[str]) -> Iterable[Listing]:
        """Parse raw payload into Listing records."""

    def run(self, models: List[str]) -> List[Listing]:
        raw = self.fetch(models)
        return list(self.parse(raw, models))
