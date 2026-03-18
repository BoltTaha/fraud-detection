from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Tuple

import cv2
import numpy as np

from src.domain.services.interfaces import TamperDetector


@dataclass(frozen=True)
class EdgeTamperDetector(TamperDetector):
    name: str = "edges"

    def detect(self, image: Any) -> Tuple[float, Dict[str, Any]]:
        arr = np.asarray(image)
        if arr.ndim == 2:
            gray = np.asarray(arr, dtype=np.uint8)
        elif arr.ndim == 3 and arr.shape[2] == 3:
            gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
        else:
            return 0.5, {"reason": "invalid_image_shape"}
        edges = cv2.Canny(gray, 100, 200)
        density = float(np.mean(edges > 0))
        score = float(np.clip((density - 0.02) / 0.08, 0.0, 1.0))
        return score, {"edge_density": density}

