"""Scoring rubric. The AI judges each criterion 0-10 with a one-sentence rationale; the overall score is computed
HERE from fixed weights, so the model never picks the final number and the arithmetic is auditable."""
from __future__ import annotations

RUBRIC: dict[str, dict] = {
    "technical_correctness": {"label": "Technical correctness", "weight": 0.40,
                              "description": "Are the facts, concepts and code ideas correct? Wrong statements lower this even if the answer sounds confident."},
    "reasoning_problem_solving": {"label": "Reasoning and problem solving", "weight": 0.25,
                                  "description": "Does the answer show why, compare trade-offs, handle edge cases, or break the problem into steps?"},
    "clarity_explanation": {"label": "Clarity and explanation", "weight": 0.20,
                            "description": "Is it organised, precise and understandable to an interviewer, with sensible terminology?"},
    "depth_completeness": {"label": "Depth and completeness", "weight": 0.15,
                           "description": "Does it cover the key points the question asks for, with a concrete example where useful?"},
}
assert abs(sum(c["weight"] for c in RUBRIC.values()) - 1.0) < 1e-9

LEVELS = ["beginner", "intermediate", "advanced"]
BANDS = [(85, "Excellent"), (70, "Good"), (50, "Fair"), (0, "Needs work")]


def overall(scores: dict[str, float]) -> float:
    """Weighted sum of 0-10 criterion scores, scaled to 0-100 (one decimal)."""
    return round(sum(RUBRIC[k]["weight"] * scores[k] for k in RUBRIC) * 10, 1)


def band(score: float) -> str:
    return next(name for floor, name in BANDS if score >= floor)


def next_difficulty(current: str, score: float) -> str:
    """>= 75 moves up one level, <= 40 moves down one level, otherwise stays."""
    i = LEVELS.index(current) if current in LEVELS else 1
    if score >= 75:
        i = min(i + 1, len(LEVELS) - 1)
    elif score <= 40:
        i = max(i - 1, 0)
    return LEVELS[i]


def rubric_for_display() -> list[dict]:
    return [{"key": k, "label": v["label"], "weight_percent": int(v["weight"] * 100), "description": v["description"]} for k, v in RUBRIC.items()]
