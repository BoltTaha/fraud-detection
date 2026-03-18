from __future__ import annotations

from typing import Any, Dict, Optional

from src.domain.services.interfaces import TransactionRepository


class InMemoryTransactionRepository(TransactionRepository):
    def __init__(self) -> None:
        self._seen_hashes: set[str] = set()
        self._audit_log: list[dict[str, Any]] = []

    def ensure_tables(self) -> None:
        return None

    def mark_and_check_duplicate(self, transaction_id: str) -> bool:
        if transaction_id in self._seen_hashes:
            return True
        self._seen_hashes.add(transaction_id)
        return False

    def write_audit(
        self,
        transaction_id_hash: Optional[str],
        decision: str,
        risk_score: float,
        breakdown: Dict[str, Any],
    ) -> None:
        self._audit_log.append(
            {
                "tx_hash": transaction_id_hash,
                "decision": decision,
                "risk_score": risk_score,
                "breakdown": breakdown,
            }
        )
