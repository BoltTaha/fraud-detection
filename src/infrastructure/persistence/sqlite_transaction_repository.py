from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Dict, Optional

from src.domain.services.interfaces import TransactionRepository


class SqliteTransactionRepository(TransactionRepository):
    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ensure_tables()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    def ensure_tables(self) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=FULL;")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS seen_transactions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tx_hash TEXT NOT NULL UNIQUE,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    );
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_log (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tx_hash TEXT,
                        decision TEXT NOT NULL,
                        risk_score REAL NOT NULL,
                        breakdown_json TEXT NOT NULL,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    );
                    """
                )

    def mark_and_check_duplicate(self, transaction_id: str) -> bool:
        """
        Atomically mark and check for duplicates using the UNIQUE constraint.
        Uses closing() so the connection is physically closed after each call (no leak in long-running loops).
        """
        with closing(self._connect()) as conn:
            try:
                with conn:
                    conn.execute(
                        "INSERT INTO seen_transactions (tx_hash) VALUES (?)",
                        (transaction_id,),
                    )
                return False
            except sqlite3.IntegrityError:
                return True

    def write_audit(
        self,
        transaction_id_hash: Optional[str],
        decision: str,
        risk_score: float,
        breakdown: Dict[str, Any],
    ) -> None:
        with closing(self._connect()) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT INTO audit_log (tx_hash, decision, risk_score, breakdown_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        transaction_id_hash,
                        decision,
                        risk_score,
                        json.dumps(breakdown, default=str),
                    ),
                )
