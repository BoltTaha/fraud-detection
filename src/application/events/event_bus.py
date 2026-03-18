from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable, DefaultDict, Dict, List, Type, TypeVar

import structlog

from .domain_events import Event

E = TypeVar("E", bound=Event)
EventHandler = Callable[[E], Any]


class EventBus:
    """Simple in-memory event bus implementing the observer pattern."""

    def __init__(self) -> None:
        self._subscribers: DefaultDict[Type[Event], List[EventHandler[Any]]] = (
            defaultdict(list)
        )
        self._logger = structlog.get_logger(__name__)

    def subscribe(self, event_type: Type[E], handler: EventHandler[E]) -> None:
        if handler not in self._subscribers[event_type]:
            self._subscribers[event_type].append(handler)  # type: ignore[arg-type]

    def publish(self, event: Event) -> None:
        """Synchronously deliver event to all subscribers.

        Handler failures are logged but do not stop delivery to other handlers.
        """
        handlers = self._subscribers.get(type(event), [])
        for handler in handlers:
            try:
                handler(event)  # type: ignore[arg-type]
            except Exception as exc:  # noqa: BLE001
                self._logger.exception(
                    "event_handler_failed",
                    handler=getattr(handler, "__name__", repr(handler)),
                    event_type=type(event).__name__,
                    error=str(exc),
                )

