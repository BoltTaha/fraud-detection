from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional, Protocol, Tuple


@dataclass(frozen=True)
class ParsedOcrResult:
    raw_text: str
    transaction_id: Optional[str]
    amount: Optional[float]
    timestamp: Optional[datetime]
    metadata: Dict[str, Any]
    reference_id: Optional[str] = None


class OcrExtractor(Protocol):
    def extract(self, image: Any) -> ParsedOcrResult:
        ...


class TransactionRepository(Protocol):
    def ensure_tables(self) -> None:
        ...

    def mark_and_check_duplicate(self, transaction_id: str) -> bool:
        ...

    def write_audit(
        self,
        transaction_id_hash: Optional[str],
        decision: str,
        risk_score: float,
        breakdown: Dict[str, Any],
    ) -> None:
        ...


class TamperDetector(Protocol):
    name: str

    def detect(self, image: Any) -> Tuple[float, Dict[str, Any]]:
        ...
