from __future__ import annotations

from typing import Any, Dict, Tuple

import cv2
import numpy as np

from src.domain.services.interfaces import TamperDetector


class NoiseTamperDetector(TamperDetector):
    name = "noise"

    def detect(self, image: Any) -> Tuple[float, Dict[str, Any]]:
        arr = np.asarray(image)
        if arr.ndim == 2:
            gray = np.asarray(arr, dtype=np.uint8)
        else:
            gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(gray, cv2.CV_64F)
        variance = float(lap.var())
        score = float(np.clip((80.0 - min(variance, 80.0)) / 80.0, 0.0, 1.0))
        return score, {"laplacian_variance": variance}
