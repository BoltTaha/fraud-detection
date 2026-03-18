from __future__ import annotations

from enum import Enum


class Decision(str, Enum):
    APPROVE = "approve"
    MANUAL_REVIEW = "manual_review"
    REJECT = "reject"
