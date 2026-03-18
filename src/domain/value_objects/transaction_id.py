from __future__ import annotations

import hashlib
from dataclasses import dataclass


@dataclass(frozen=True)
class TransactionId:
    raw: str

    @property
    def normalized(self) -> str:
        return "".join(self.raw.split()).upper()

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.normalized.encode("utf-8")).hexdigest()

