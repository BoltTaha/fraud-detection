from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


@dataclass(frozen=True)
class TimeValidationResult:
    is_suspicious: bool
    delta_seconds: Optional[float]


class TimeValidationService:
    def __init__(self, freshness_minutes: int) -> None:
        self._freshness_seconds = max(int(freshness_minutes) * 60, 1)

    def is_suspicious(self, extracted_time: Optional[datetime], now: datetime) -> bool:
        if extracted_time is None:
            return True
        extracted = extracted_time if extracted_time.tzinfo else extracted_time.replace(tzinfo=timezone.utc)
        delta = abs((now - extracted).total_seconds())
        return delta > self._freshness_seconds

    def time_decay(self, extracted_time: Optional[datetime], now: Optional[datetime] = None) -> float:
        """
        Convert time delta into a normalized penalty in [0, 1].
        0 means fresh, 1 means very old/unknown.
        """
        if extracted_time is None:
            return 1.0
        now = now or datetime.now(timezone.utc)
        extracted = extracted_time if extracted_time.tzinfo else extracted_time.replace(tzinfo=timezone.utc)
        delta = abs((now - extracted).total_seconds())
        if delta <= self._freshness_seconds:
            return 0.0
        cap = 15 * 60
        return min(1.0, (delta - self._freshness_seconds) / max(cap - self._freshness_seconds, 1))

