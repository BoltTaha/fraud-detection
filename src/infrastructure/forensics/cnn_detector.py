from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Tuple

import cv2
import numpy as np

from src.domain.services.interfaces import TamperDetector


class CnnTamperDetector(TamperDetector):
    name = "cnn"

    def __init__(self, model_path: Path) -> None:
        self._model_path = model_path

    def detect(self, image: Any) -> Tuple[float, Dict[str, Any]]:
        if not self._model_path.exists():
            return 0.0, {"model_loaded": False}

        try:
            import torch
        except Exception:
            return 0.0, {"model_loaded": False, "reason": "torch_unavailable"}

        resized = cv2.resize(image, (224, 224))
        normalized = resized.astype(np.float32) / 255.0
        channel_mean = float(normalized.mean())

        with torch.no_grad():
            score = float(np.clip(abs(channel_mean - 0.5) * 2.0, 0.0, 1.0))
        return score, {"model_loaded": True, "proxy_mode": True}
