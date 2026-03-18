from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

from src.application.events.event_bus import EventBus
from src.application.events.event_handlers import VerificationEventHandlers
from src.application.events.domain_events import ImageCapturedEvent, TamperDetectionEvent, make_event_meta
from src.application.services.time_validation_service import TimeValidationService
from config.settings import Settings
from src.domain.services.interfaces import OcrExtractor, ParsedOcrResult, TamperDetector, TransactionRepository
from src.domain.services.risk_scoring_engine import RiskScoringEngine
from src.infrastructure.forensics.ensemble import TamperEnsemble


class FakeOcr(OcrExtractor):
    def extract(self, image: Any) -> ParsedOcrResult:
        return ParsedOcrResult(
            raw_text="TX ID: TX123456 AMOUNT 500 2026-03-03 12:00:00",
            transaction_id="TX123456",
            amount=500.0,
            timestamp=datetime.now(timezone.utc) - timedelta(minutes=1),
            metadata={},
        )


class InMemoryRepo(TransactionRepository):
    def __init__(self) -> None:
        self._seen = set()
        self.audit = []

    def ensure_tables(self) -> None:
        return None

    def mark_and_check_duplicate(self, transaction_id: str) -> bool:
        if transaction_id in self._seen:
            return True
        self._seen.add(transaction_id)
        return False

    def write_audit(
        self,
        transaction_id_hash: Optional[str],
        decision: str,
        risk_score: float,
        breakdown: Dict[str, Any],
    ) -> None:
        self.audit.append((transaction_id_hash, decision, risk_score, breakdown))


class StaticTamper(TamperDetector):
    name = "static"

    def detect(self, image: Any) -> Tuple[float, Dict[str, Any]]:
        return 0.1, {"ok": True}


def test_event_pipeline_emits_final_result() -> None:
    bus = EventBus()
    repo = InMemoryRepo()

    handlers = VerificationEventHandlers(
        event_bus=bus,
        ocr_extractor=FakeOcr(),
        time_validation_service=TimeValidationService(5),
        repository=repo,
        tamper_ensemble=TamperEnsemble([StaticTamper()]),
        risk_engine=RiskScoringEngine(Settings()),
    )
    handlers.register()

    meta = make_event_meta("corr-1")
    bus.publish(
        ImageCapturedEvent(
            **meta,
            image="fake-image",
            captured_at=datetime.now(timezone.utc),
        )
    )
    bus.publish(
        TamperDetectionEvent(
            **meta,
            image="fake-image",
            transaction_id=None,
        )
    )

    assert handlers.last_result is not None
    assert handlers.last_result.decision in {"approve", "manual_review", "reject"}
    assert len(repo.audit) == 1
