from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4


@dataclass(frozen=True)
class Event:
    """Base class for all domain events."""

    correlation_id: str
    created_at: datetime


def make_event_meta(correlation_id: Optional[str] = None) -> Dict[str, Any]:
    return {
        "correlation_id": correlation_id or str(uuid4()),
        "created_at": datetime.now(timezone.utc),
    }


@dataclass(frozen=True)
class ImageCapturedEvent(Event):
    image: Any  # typically a NumPy ndarray (OpenCV frame)
    captured_at: datetime


@dataclass(frozen=True)
class OCRExtractionCompletedEvent(Event):
    text: str
    transaction_id: Optional[str]
    reference_id: Optional[str]
    amount: Optional[float]
    timestamp: Optional[datetime]
    raw_metadata: Dict[str, Any]


@dataclass(frozen=True)
class TimeSuspiciousEvent(Event):
    extracted_time: Optional[datetime]
    now: datetime


@dataclass(frozen=True)
class DuplicateCheckEvent(Event):
    transaction_id: Optional[str]


@dataclass(frozen=True)
class DuplicateCheckCompletedEvent(Event):
    transaction_id: Optional[str]
    is_duplicate: bool


@dataclass(frozen=True)
class DuplicateTransactionEvent(Event):
    transaction_id: str


@dataclass(frozen=True)
class DuplicateCheckPassedEvent(Event):
    transaction_id: Optional[str]


@dataclass(frozen=True)
class TamperProbabilityCalculatedEvent(Event):
    probability: float
    details: Dict[str, Any]


@dataclass(frozen=True)
class TamperDetectionEvent(Event):
    image: Any
    transaction_id: Optional[str]


@dataclass(frozen=True)
class RiskScoreRequestedEvent(Event):
    transaction_id: Optional[str]
    amount: Optional[float]
    extracted_time: Optional[datetime]
    tamper_probability: float
    duplicate_flag: int
    amount_mismatch_flag: int


@dataclass(frozen=True)
class RiskScoreCalculatedEvent(Event):
    score: float
    details: Dict[str, Any]
    confidence: float
    decision: str
    breakdown: Dict[str, Any]


@dataclass(frozen=True)
class FraudDetectedEvent(Event):
    score: float
    breakdown: Dict[str, Any]


@dataclass(frozen=True)
class TransactionApprovedEvent(Event):
    score: float
    breakdown: Dict[str, Any]


@dataclass(frozen=True)
class AuditLogRecordedEvent(Event):
    transaction_id: Optional[str]
    decision: str
    score: float
    breakdown: Dict[str, Any]

