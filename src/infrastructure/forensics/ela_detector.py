from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Any, Dict, Tuple

import numpy as np
from PIL import Image

from src.domain.services.interfaces import TamperDetector


@dataclass(frozen=True)
class ElaTamperDetector(TamperDetector):
    name: str = "ela"
    jpeg_quality: int = 90

    def detect(self, image: Any) -> Tuple[float, Dict[str, Any]]:
        arr = np.asarray(image)
        if arr.ndim != 3 or arr.shape[2] != 3:
            return 0.5, {"reason": "invalid_image_shape"}

        rgb = arr[:, :, ::-1]
        im = Image.fromarray(rgb.astype(np.uint8))
        buff = BytesIO()
        im.save(buff, format="JPEG", quality=int(self.jpeg_quality))
        buff.seek(0)
        recompressed = Image.open(buff).convert("RGB")

        diff = np.abs(np.asarray(im, dtype=np.int16) - np.asarray(recompressed, dtype=np.int16))
        mean_diff = float(diff.mean())
        score = float(np.clip(mean_diff / 25.0, 0.0, 1.0))
        return score, {"mean_diff": mean_diff, "quality": self.jpeg_quality}

