"""Local scope screening for consumer-finance complaint input.

This is intentionally not a category classifier. It decides only whether the
text should be sent to the model, needs financial context, or is clearly
outside the app's consumer-finance scope.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


class ScopeStatus(StrEnum):
    IN_SCOPE = "in_scope"
    NEEDS_CONTEXT = "needs_context"
    OUT_OF_SCOPE = "out_of_scope"


FINANCIAL_MARKERS = (
    "bank",
    "account",
    "card",
    "fee",
    "interest",
    "apr",
    "payment",
    "transfer",
    "balance",
    "refund",
    "credit",
    "debit",
    "loan",
    "mortgage",
    "collection",
    "credit report",
    "fraud",
    "identity theft",
    "overdraft",
    "statement",
)

UNRELATED_MARKERS = (
    "cat",
    "dog",
    "pet",
    "car",
    "vehicle",
    "motorcycle",
    "doctor",
    "hospital",
    "medical",
    "symptom",
    "school",
    "teacher",
    "landlord",
    "tenant",
)


@dataclass(frozen=True)
class ScopeDecision:
    status: ScopeStatus
    matched_financial_markers: tuple[str, ...]
    matched_unrelated_markers: tuple[str, ...]


def _matched_markers(text: str, markers: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(marker for marker in markers if re.search(rf"(?<!\w){re.escape(marker)}(?!\w)", text, flags=re.IGNORECASE))


def assess_consumer_finance_scope(text: str) -> ScopeDecision:
    """Assess input scope locally, without calling a model or external service."""
    financial = _matched_markers(text, FINANCIAL_MARKERS)
    unrelated = _matched_markers(text, UNRELATED_MARKERS)
    if financial:
        return ScopeDecision(ScopeStatus.IN_SCOPE, financial, unrelated)
    if unrelated:
        return ScopeDecision(ScopeStatus.OUT_OF_SCOPE, financial, unrelated)
    return ScopeDecision(ScopeStatus.NEEDS_CONTEXT, financial, unrelated)
