from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from src.domain.services.interfaces import OcrExtractor, ParsedOcrResult


class MockOcrExtractor(OcrExtractor):
    def extract(self, image: Any) -> ParsedOcrResult:
        now = datetime.now(timezone.utc)
        return ParsedOcrResult(
            raw_text="TX ID: MOCK123456\nREF ID: REF998877\nRS: 550.00\n2026-03-03 12:00:00",
            transaction_id="MOCK123456",
            amount=550.0,
            timestamp=now - timedelta(minutes=1),
            metadata={"source": "mock"},
            reference_id="REF998877",
        )
