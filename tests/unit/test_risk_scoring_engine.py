from __future__ import annotations

from config.settings import Settings
from src.domain.entities.decision import Decision
from src.domain.services.risk_scoring_engine import RiskFactors, RiskScoringEngine


def test_risk_engine_auto_reject_on_duplicate() -> None:
    engine = RiskScoringEngine(Settings())
    result = engine.score(
        RiskFactors(
            tamper_probability=0.1,
            time_decay=0.1,
            duplicate_flag=1,
            amount_mismatch_flag=0,
        )
    )
    assert result.decision == Decision.REJECT
    assert result.score >= 999.0


def test_risk_engine_manual_review_range() -> None:
    engine = RiskScoringEngine(Settings())
    result = engine.score(
        RiskFactors(
            tamper_probability=0.7,
            time_decay=0.4,
            duplicate_flag=0,
            amount_mismatch_flag=0,
        )
    )
    assert result.decision == Decision.MANUAL_REVIEW
    assert 0.35 <= result.score < 0.7
