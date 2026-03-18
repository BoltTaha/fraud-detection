from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, Optional

from config.settings import Settings
from src.domain.entities.decision import Decision


@dataclass(frozen=True)
class RiskFactors:
    tamper_probability: float
    time_decay: float
    duplicate_flag: int
    amount_mismatch_flag: int


@dataclass(frozen=True)
class RiskAssessment:
    score: float
    decision: Decision
    confidence: float
    breakdown: Dict[str, Any]


class RiskScoringEngine:
    def __init__(self, settings: Settings) -> None:
        self._s = settings

    def score(self, factors: RiskFactors) -> RiskAssessment:
        if int(factors.duplicate_flag) == 1:
            # Use a very high finite score to represent "certain fraud" instead of Infinity.
            max_score = 999.0
            breakdown = {
                "auto_reject": "duplicate_transaction_id",
                "D_flag": 1,
                "max_score_used": max_score,
            }
            return RiskAssessment(
                score=max_score,
                decision=Decision.REJECT,
                confidence=1.0,
                breakdown=breakdown,
            )

        F_ELA = float(max(0.0, min(1.0, factors.tamper_probability)))
        T_decay = float(max(0.0, min(1.0, factors.time_decay)))
        D_flag = 1.0 if int(factors.duplicate_flag) else 0.0
        A_mismatch = 1.0 if int(factors.amount_mismatch_flag) else 0.0

        score = (
            self._s.w_ela * F_ELA
            + self._s.w_time_decay * T_decay
            + self._s.w_duplicate_flag * D_flag
            + self._s.w_amount_mismatch * A_mismatch
        )

        if score >= 0.7:
            decision = Decision.REJECT
            confidence = min(1.0, 0.7 + (score - 0.7))
        elif score >= 0.35:
            decision = Decision.MANUAL_REVIEW
            confidence = 0.6
        else:
            decision = Decision.APPROVE
            confidence = 0.7 - score

        breakdown: Dict[str, Any] = {
            "F_ELA": F_ELA,
            "T_decay": T_decay,
            "D_flag": D_flag,
            "A_mismatch": A_mismatch,
            "weights": {
                "w_ela": self._s.w_ela,
                "w_time_decay": self._s.w_time_decay,
                "w_duplicate_flag": self._s.w_duplicate_flag,
                "w_amount_mismatch": self._s.w_amount_mismatch,
            },
        }

        return RiskAssessment(score=float(score), decision=decision, confidence=float(confidence), breakdown=breakdown)

