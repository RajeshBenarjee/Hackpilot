"""Pull the first JSON object out of an LLM reply (code fences, reasoning, prose tolerated)."""

import json
import re
from typing import Any

_THINK = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def extract_json_object(reply: str) -> dict[str, Any] | None:
    text = _THINK.sub("", reply)
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            value, _end = decoder.raw_decode(text, match.start())
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    return None
