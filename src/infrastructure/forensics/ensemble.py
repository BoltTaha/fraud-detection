from __future__ import annotations

from typing import Any, Dict, Iterable, Tuple

import numpy as np

from src.domain.services.interfaces import TamperDetector


class TamperEnsemble:
    def __init__(self, detectors: Iterable[TamperDetector]) -> None:
        self._detectors = list(detectors)

    def detect(self, image: Any) -> Tuple[float, Dict[str, Any]]:
        if not self._detectors:
            return 0.0, {"detectors": {}}

        scores = []
        details: Dict[str, Any] = {"detectors": {}}
        for detector in self._detectors:
            score, meta = detector.detect(image)
            bounded = float(np.clip(score, 0.0, 1.0))
            scores.append(bounded)
            details["detectors"][detector.name] = {
                "score": bounded,
                "meta": meta,
            }

        probability = float(np.mean(scores))
        details["ensemble"] = {"method": "mean", "count": len(scores)}
        return probability, details
