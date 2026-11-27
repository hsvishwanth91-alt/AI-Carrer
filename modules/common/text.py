"""Small text helpers shared by the resume, project-evaluation and internship modules."""
from __future__ import annotations

import re

ACTION_VERBS = {"built", "developed", "designed", "implemented", "created", "led", "improved", "analyzed", "analysed", "deployed",
                "automated", "optimized", "optimised", "launched", "managed", "wrote", "trained", "tested", "integrated", "researched",
                "collaborated", "delivered", "migrated", "reduced", "increased", "engineered", "fine-tuned", "evaluated", "architected",
                "containerized", "containerised", "scraped", "visualized", "visualised", "constructed", "applied", "used"}
METRIC_RE = re.compile(r"\b\d+[\d,.]*\s*(%|x|k|\+|users|requests|records|rows|students|ms|seconds|hours|days|models|apis?|tests?|"
                       r"endpoints|documents|samples|images|accuracy|f1)|\b(accuracy|f1|precision|recall)\b[^.\n]{0,20}\d|\b\d{2,}\b", re.I)
LINK_RE = re.compile(r"https?://|github\.com/|gitlab\.com/|huggingface\.co/|\.streamlit\.app|\.vercel\.app|\.herokuapp\.com", re.I)
BULLETS = ("-", "*", "•", "▪", "◦", "–", "·", "●")
PROBLEM_RE = re.compile(r"\b(problem|challenge|goal|aim|objective|solves?|solving|automates?|to (help|enable|predict|classify|detect|answer|reduce))\b", re.I)


def verbs_in(text: str) -> set[str]:
    low = text.lower()
    return {v for v in ACTION_VERBS if re.search(r"\b" + re.escape(v) + r"\b", low)}


def is_bullet(line: str) -> bool:
    return line.lstrip().startswith(BULLETS)


def split_blocks(text: str) -> list[str]:
    """Split a section into items: blank-line separated blocks, else title + bullet groups, else one block."""
    text = (text or "").strip()
    if not text:
        return []
    if re.search(r"\n\s*\n", text):
        return [b.strip() for b in re.split(r"\n\s*\n", text) if len(b.strip()) > 3]
    lines = [l for l in text.splitlines() if l.strip()]
    if not any(is_bullet(l) for l in lines):
        return [" ".join(l.strip() for l in lines)]
    blocks: list[list[str]] = []
    prev_bullet = True
    for l in lines:
        if not is_bullet(l) and (prev_bullet or not blocks):
            blocks.append([l])
        elif blocks:
            blocks[-1].append(l)
        prev_bullet = is_bullet(l)
    return ["\n".join(b) for b in blocks if len("".join(b)) > 3]
