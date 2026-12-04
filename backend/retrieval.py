"""Rank evidence using the existing lexical overlap and stable tie order."""

import re

from .config import Limits
from .models import AnalysisResult, DatabaseObject, Evidence


def select_objects(analysis: AnalysisResult, question: str, limits: Limits) -> list[DatabaseObject]:
    words = {word for word in re.findall(r"\w+", question.lower()) if len(word) > 2}

    def score(obj: DatabaseObject) -> int:
        source = obj["sql"].lower()
        return sum(5 if word in obj["name"] else int(word in source) for word in words)

    # Never surface zero-relevance schema objects as supporting evidence.
    # Sorting is stable: objects with equal positive scores retain source order.
    ranked = sorted(
        ((score(obj), obj) for obj in analysis["objects"]),
        key=lambda candidate: candidate[0], reverse=True,
    )
    return [obj for value, obj in ranked if value > 0][:limits.evidence_count]


def local_evidence(selected: list[DatabaseObject], limits: Limits) -> list[Evidence]:
    return [{"id": obj["id"], "sql": obj["sql"][:limits.evidence_chars]} for obj in selected]
