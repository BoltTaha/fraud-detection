from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter


@dataclass
class MetricsSnapshot:
    stage: str
    elapsed_ms: float


class PerformanceTimer:
    def __init__(self, stage: str) -> None:
        self._stage = stage
        self._start = perf_counter()

    def stop(self) -> MetricsSnapshot:
        elapsed = (perf_counter() - self._start) * 1000
        return MetricsSnapshot(stage=self._stage, elapsed_ms=elapsed)
