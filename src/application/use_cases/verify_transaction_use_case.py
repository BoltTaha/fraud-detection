from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from src.application.events.domain_events import ImageCapturedEvent, make_event_meta


class VerifyTransactionUseCase:
    def __init__(self, event_bus: Any) -> None:
        self._event_bus = event_bus

    def execute(self, image: Any) -> None:
        meta = make_event_meta()
        # In an event-driven pipeline, we only kick off the first event here.
        # OCR completion and duplicate checks will drive later stages (including tamper).
        self._event_bus.publish(
            ImageCapturedEvent(
                **meta,
                image=image,
                captured_at=datetime.now(timezone.utc),
            )
        )
