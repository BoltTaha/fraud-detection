from __future__ import annotations

import structlog

from config.settings import get_settings
from src.application.events.event_bus import EventBus
from src.application.events.event_handlers import VerificationEventHandlers
from src.application.services.time_validation_service import TimeValidationService
from src.application.use_cases.verify_transaction_use_case import VerifyTransactionUseCase
from src.domain.services.risk_scoring_engine import RiskScoringEngine
from src.infrastructure.forensics.detector_factory import TamperDetectorFactory
from src.infrastructure.forensics.ensemble import TamperEnsemble
from src.infrastructure.ocr.easyocr_extractor import EasyOcrExtractor
from src.infrastructure.ocr.mock_ocr_extractor import MockOcrExtractor
from src.infrastructure.persistence.in_memory_transaction_repository import InMemoryTransactionRepository
from src.infrastructure.persistence.sqlite_transaction_repository import SqliteTransactionRepository

logger = structlog.get_logger(__name__)


def build_container(use_mock_ocr: bool = False) -> tuple[VerifyTransactionUseCase, VerificationEventHandlers]:
    settings = get_settings()

    event_bus = EventBus()
    repository = (
        SqliteTransactionRepository(settings.sqlite_path)
        if settings.persistence_backend == "sqlite"
        else InMemoryTransactionRepository()
    )
    ocr = MockOcrExtractor() if use_mock_ocr else EasyOcrExtractor()
    time_service = TimeValidationService(settings.freshness_minutes)
    if settings.enable_forensics:
        tamper = TamperEnsemble(TamperDetectorFactory.build(settings))
    else:
        tamper = TamperEnsemble([])  # V1: no forensics, instant 0.0 tamper score
    risk_engine = RiskScoringEngine(settings)

    handlers = VerificationEventHandlers(
        event_bus=event_bus,
        ocr_extractor=ocr,
        time_validation_service=time_service,
        repository=repository,
        tamper_ensemble=tamper,
        risk_engine=risk_engine,
    )
    handlers.register()

    logger.info(
        "container_built",
        use_mock_ocr=use_mock_ocr,
        persistence_backend=settings.persistence_backend,
        enable_forensics=settings.enable_forensics,
    )
    return VerifyTransactionUseCase(event_bus), handlers
