from __future__ import annotations

from config.settings import Settings
from src.domain.services.interfaces import TamperDetector
from src.infrastructure.forensics.cnn_detector import CnnTamperDetector
from src.infrastructure.forensics.edge_detector import EdgeTamperDetector
from src.infrastructure.forensics.ela_detector import ElaTamperDetector
from src.infrastructure.forensics.noise_detector import NoiseTamperDetector


class TamperDetectorFactory:
    @staticmethod
    def build(settings: Settings) -> list[TamperDetector]:
        detectors: list[TamperDetector] = [
            ElaTamperDetector(),
            EdgeTamperDetector(),
            NoiseTamperDetector(),
        ]
        detectors.append(CnnTamperDetector(settings.tamper_model_path))
        return detectors
