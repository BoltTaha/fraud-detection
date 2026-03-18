from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

import cv2
import structlog

from src.application.events.domain_events import (
    AuditLogRecordedEvent,
    DuplicateCheckCompletedEvent,
    DuplicateCheckEvent,
    DuplicateCheckPassedEvent,
    DuplicateTransactionEvent,
    FraudDetectedEvent,
    ImageCapturedEvent,
    OCRExtractionCompletedEvent,
    RiskScoreCalculatedEvent,
    RiskScoreRequestedEvent,
    TamperDetectionEvent,
    TamperProbabilityCalculatedEvent,
    TimeSuspiciousEvent,
    TransactionApprovedEvent,
    make_event_meta,
)
from src.application.services.metrics_service import PerformanceTimer
from src.application.services.time_validation_service import TimeValidationService
from src.domain.entities.decision import Decision
from src.domain.services.interfaces import OcrExtractor, TransactionRepository
from src.domain.services.risk_scoring_engine import RiskFactors, RiskScoringEngine
from src.domain.value_objects.transaction_id import TransactionId
from src.infrastructure.forensics.ensemble import TamperEnsemble

logger = structlog.get_logger(__name__)


class VerificationEventHandlers:
    def __init__(
        self,
        *,
        event_bus: Any,
        ocr_extractor: OcrExtractor,
        time_validation_service: TimeValidationService,
        repository: TransactionRepository,
        tamper_ensemble: TamperEnsemble,
        risk_engine: RiskScoringEngine,
    ) -> None:
        self._event_bus = event_bus
        self._ocr = ocr_extractor
        self._time_validation = time_validation_service
        self._repository = repository
        self._tamper = tamper_ensemble
        self._risk = risk_engine
        self.last_result = None
        self._last_image: Any | None = None

    def register(self) -> None:
        self._event_bus.subscribe(ImageCapturedEvent, self.on_image_captured)
        self._event_bus.subscribe(OCRExtractionCompletedEvent, self.on_ocr_completed)
        self._event_bus.subscribe(DuplicateCheckEvent, self.on_duplicate_check)
        self._event_bus.subscribe(DuplicateCheckCompletedEvent, self.on_duplicate_completed)
        self._event_bus.subscribe(TamperDetectionEvent, self.on_tamper_detection)
        self._event_bus.subscribe(TamperProbabilityCalculatedEvent, self.on_tamper_probability)
        self._event_bus.subscribe(RiskScoreRequestedEvent, self.on_risk_requested)
        self._event_bus.subscribe(RiskScoreCalculatedEvent, self.on_risk_calculated)

    def on_image_captured(self, event: ImageCapturedEvent) -> None:
        # Clear previous scan state so a failed pipeline doesn’t reuse last result (ghost approval).
        self.last_result = None
        self._last_image = event.image  # Full-res RGB for forensics (ELA/CNN); do not resize/grayscale here.

        # Shrink and grayscale only for OCR so forensics still see pristine pixels.
        gray = cv2.cvtColor(event.image, cv2.COLOR_BGR2GRAY)
        fast_image = cv2.resize(gray, (0, 0), fx=0.5, fy=0.5)

        timer = PerformanceTimer("ocr")
        parsed = self._ocr.extract(fast_image)
        metric = timer.stop()
        logger.info("stage_completed", stage=metric.stage, elapsed_ms=metric.elapsed_ms)

        self._event_bus.publish(
            OCRExtractionCompletedEvent(
                **make_event_meta(event.correlation_id),
                text=parsed.raw_text,
                transaction_id=parsed.transaction_id,
                reference_id=parsed.reference_id,
                amount=parsed.amount,
                timestamp=parsed.timestamp,
                raw_metadata=parsed.metadata,
            )
        )

        if self._time_validation.is_suspicious(parsed.timestamp, datetime.now(timezone.utc)):
            self._event_bus.publish(
                TimeSuspiciousEvent(
                    **make_event_meta(event.correlation_id),
                    extracted_time=parsed.timestamp,
                    now=datetime.now(timezone.utc),
                )
            )

    def on_ocr_completed(self, event: OCRExtractionCompletedEvent) -> None:
        # If we couldn't extract a transaction id at all, treat it as an incomplete screenshot.
        if event.transaction_id is None:
            logger.warning(
                "incomplete_screenshot_missing_transaction_id",
                correlation_id=event.correlation_id,
            )
            # Do not proceed with duplicate check or fraud pipeline.
            return

        state = self.last_result if isinstance(self.last_result, dict) else {}
        state.update(
            {
                "transaction_id": event.transaction_id,
                "reference_id": event.reference_id,
                "amount": event.amount,
                "timestamp": event.timestamp,
            }
        )
        self.last_result = state

        self._event_bus.publish(
            DuplicateCheckEvent(
                **make_event_meta(event.correlation_id),
                transaction_id=event.transaction_id,
            )
        )

    def on_duplicate_check(self, event: DuplicateCheckEvent) -> None:
        duplicate = True
        # TESTING MODE: use raw plaintext ID so you can open SQLite and verify OCR (e.g. 0 vs O).
        # For production: use TransactionId(event.transaction_id).sha256 before mark_and_check_duplicate.
        tx_to_check: Optional[str] = None
        if event.transaction_id:
            tx_to_check = event.transaction_id
            duplicate = self._repository.mark_and_check_duplicate(tx_to_check)

        self._event_bus.publish(
            DuplicateCheckCompletedEvent(
                **make_event_meta(event.correlation_id),
                transaction_id=event.transaction_id,
                is_duplicate=duplicate,
            )
        )

        if duplicate and event.transaction_id:
            self._event_bus.publish(
                DuplicateTransactionEvent(
                    **make_event_meta(event.correlation_id),
                    transaction_id=event.transaction_id,
                )
            )
        else:
            self._event_bus.publish(
                DuplicateCheckPassedEvent(
                    **make_event_meta(event.correlation_id),
                    transaction_id=event.transaction_id,
                )
            )

    def on_duplicate_completed(self, event: DuplicateCheckCompletedEvent) -> None:
        state = self.last_result if isinstance(self.last_result, dict) else {}
        state["duplicate_flag"] = int(event.is_duplicate)
        if event.transaction_id:
            state["transaction_id"] = event.transaction_id
        self.last_result = state

        if not event.is_duplicate and self._last_image is not None:
            # Fresh receipt: run image forensics, then risk engine.
            self._event_bus.publish(
                TamperDetectionEvent(
                    **make_event_meta(event.correlation_id),
                    image=self._last_image,
                    transaction_id=event.transaction_id,
                )
            )
        else:
            # Duplicate: skip forensics and go straight to risk engine (instant reject).
            self._event_bus.publish(
                RiskScoreRequestedEvent(
                    **make_event_meta(event.correlation_id),
                    transaction_id=state.get("transaction_id"),
                    amount=state.get("amount"),
                    extracted_time=state.get("timestamp"),
                    tamper_probability=0.0,
                    duplicate_flag=1,
                    amount_mismatch_flag=0,
                )
            )

    def on_tamper_detection(self, event: TamperDetectionEvent) -> None:
        timer = PerformanceTimer("tamper")
        probability, details = self._tamper.detect(event.image)
        metric = timer.stop()
        logger.info("stage_completed", stage=metric.stage, elapsed_ms=metric.elapsed_ms)
        self._event_bus.publish(
            TamperProbabilityCalculatedEvent(
                **make_event_meta(event.correlation_id),
                probability=probability,
                details=details,
            )
        )

    def on_tamper_probability(self, event: TamperProbabilityCalculatedEvent) -> None:
        duplicate_flag = int(self.last_result.get("duplicate_flag", 0)) if self.last_result else 0
        self._event_bus.publish(
            RiskScoreRequestedEvent(
                **make_event_meta(event.correlation_id),
                transaction_id=self.last_result.get("transaction_id") if self.last_result else None,
                amount=self.last_result.get("amount") if self.last_result else None,
                extracted_time=self.last_result.get("timestamp") if self.last_result else None,
                tamper_probability=event.probability,
                duplicate_flag=duplicate_flag,
                amount_mismatch_flag=0,
            )
        )

    def on_risk_requested(self, event: RiskScoreRequestedEvent) -> None:
        assessment = self._risk.score(
            RiskFactors(
                tamper_probability=event.tamper_probability,
                time_decay=self._time_validation.time_decay(event.extracted_time),
                duplicate_flag=event.duplicate_flag,
                amount_mismatch_flag=event.amount_mismatch_flag,
            )
        )

        state = self.last_result if isinstance(self.last_result, dict) else {}
        enriched_breakdown = dict(assessment.breakdown)
        enriched_breakdown.update(
            {
                # TESTING MODE: keep plaintext so you can read the database and verify OCR.
                # For production: use "transaction_hash": TransactionId(t).sha256 if (t := state.get("transaction_id")) else None
                "transaction_id": state.get("transaction_id"),
                "amount": state.get("amount"),
                "timestamp": str(state.get("timestamp")) if state.get("timestamp") else None,
            }
        )

        self._event_bus.publish(
            RiskScoreCalculatedEvent(
                **make_event_meta(event.correlation_id),
                score=assessment.score,
                details={"decision": assessment.decision.value},
                confidence=assessment.confidence,
                decision=assessment.decision.value,
                breakdown=enriched_breakdown,
            )
        )

        # TESTING MODE: pass raw ID so audit_log stores plaintext for debugging.
        # For production: tx_to_save = TransactionId(event.transaction_id).sha256 if event.transaction_id else None
        tx_to_save = event.transaction_id if event.transaction_id else None
        self._repository.write_audit(
            tx_to_save,
            assessment.decision.value,
            assessment.score,
            enriched_breakdown,
        )
        self._event_bus.publish(
            AuditLogRecordedEvent(
                **make_event_meta(event.correlation_id),
                transaction_id=event.transaction_id,
                decision=assessment.decision.value,
                score=assessment.score,
                breakdown=enriched_breakdown,
            )
        )

    def on_risk_calculated(self, event: RiskScoreCalculatedEvent) -> None:
        if event.decision == Decision.APPROVE.value:
            self._event_bus.publish(
                TransactionApprovedEvent(
                    **make_event_meta(event.correlation_id),
                    score=event.score,
                    breakdown=event.breakdown,
                )
            )
        else:
            self._event_bus.publish(
                FraudDetectedEvent(
                    **make_event_meta(event.correlation_id),
                    score=event.score,
                    breakdown=event.breakdown,
                )
            )
        self.last_result = event
