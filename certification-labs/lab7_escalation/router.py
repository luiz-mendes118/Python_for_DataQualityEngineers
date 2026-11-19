"""Lab 7b – confidence-based routing for human review, with calibration.

Model "confidence" is only useful once you MEASURE it: bucket labelled historical results by
confidence and check the real accuracy per bucket - overall and *per category* (a 97% overall
rate can hide a 60% sub-category). Then pick thresholds per category that hit your accuracy target.

Routing:  confidence >= auto_threshold      -> auto-approve (but randomly sample some for QA)
          review_threshold <= c < auto      -> human review, normal priority
          c < review_threshold              -> human review, high priority (or reject)
"""
from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass


@dataclass
class Item:
    id: str
    category: str
    confidence: float
    correct: bool | None = None  # known only for labelled calibration data


def calibrate(labelled: list[Item], target_accuracy: float = 0.95, step: float = 0.05) -> dict[str, float]:
    """Per category: the lowest confidence threshold whose auto-approved items hit `target_accuracy`.
    Categories that never reach the target get 1.01 (= always send to a human)."""
    by_cat: dict[str, list[Item]] = defaultdict(list)
    for it in labelled:
        by_cat[it.category].append(it)
    thresholds = {}
    for cat, items in by_cat.items():
        thresholds[cat] = 1.01
        t = 0.0
        while t <= 1.0:
            above = [i for i in items if i.confidence >= t]
            if len(above) >= 5 and sum(i.correct for i in above) / len(above) >= target_accuracy:
                thresholds[cat] = round(t, 2)
                break
            t += step
    return thresholds


def accuracy_by_category(labelled: list[Item]) -> dict[str, float]:
    by_cat: dict[str, list[bool]] = defaultdict(list)
    for it in labelled:
        by_cat[it.category].append(bool(it.correct))
    return {c: sum(v) / len(v) for c, v in by_cat.items()}


def route(item: Item, thresholds: dict[str, float], *, review_floor: float = 0.5,
          qa_sample_rate: float = 0.05, rng: random.Random | None = None) -> str:
    rng = rng or random
    auto_at = thresholds.get(item.category, 1.01)   # unknown category -> never auto-approve
    if item.confidence >= auto_at:
        return "auto_approve_qa_sample" if rng.random() < qa_sample_rate else "auto_approve"
    return "human_review_low_confidence" if item.confidence < review_floor else "human_review"
