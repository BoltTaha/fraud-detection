from __future__ import annotations

from src.infrastructure.persistence.sqlite_transaction_repository import SqliteTransactionRepository


def test_sqlite_repository_duplicate_detection(tmp_path) -> None:
    db_path = tmp_path / "fraud.db"
    repo = SqliteTransactionRepository(db_path)

    assert repo.mark_and_check_duplicate("hash-1") is False
    assert repo.mark_and_check_duplicate("hash-1") is True

    repo.write_audit("hash-1", "reject", 1.0, {"reason": "duplicate"})
