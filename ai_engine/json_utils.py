import json
import re
from typing import Any

from ai_engine.errors import AIResponseFormatError


def extract_json(text: str) -> Any:
    """Parse JSON from a model reply, tolerating ```json fences and surrounding prose."""
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    starts = [i for i in (cleaned.find("{"), cleaned.find("[")) if i != -1]
    end = max(cleaned.rfind("}"), cleaned.rfind("]"))
    if starts and end > min(starts):
        try:
            return json.loads(cleaned[min(starts): end + 1])
        except json.JSONDecodeError:
            pass
    raise AIResponseFormatError("The model reply did not contain valid JSON.")
