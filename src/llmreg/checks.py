# Assertions you can put on a test case. Each takes the reply text (and the
# Reply for latency/tokens) and returns (passed, message).
from __future__ import annotations

import json
import re


def _json(text: str):
    # Models love wrapping JSON in ```json fences even when told not to. Strip them
    # rather than failing every case on formatting alone; there's a separate
    # `raw_json` check if you want to enforce bare JSON.
    t = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", t, re.S)
    return json.loads(m.group(1) if m else t)


def contains(text, arg, reply):
    vals = arg if isinstance(arg, list) else [arg]
    miss = [v for v in vals if v.lower() not in text.lower()]
    return not miss, f"missing {miss}" if miss else "ok"


def not_contains(text, arg, reply):
    vals = arg if isinstance(arg, list) else [arg]
    hit = [v for v in vals if v.lower() in text.lower()]
    return not hit, f"found {hit}" if hit else "ok"


def regex(text, arg, reply):
    return bool(re.search(arg, text, re.S)), f"no match for /{arg}/"


def equals(text, arg, reply):
    return text.strip() == str(arg).strip(), f"got {text.strip()[:60]!r}"


def is_json(text, arg, reply):
    try:
        _json(text)
        return True, "ok"
    except ValueError as e:
        return False, f"invalid JSON ({e})"


def raw_json(text, arg, reply):
    try:
        json.loads(text)
        return True, "ok"
    except ValueError:
        return False, "not bare JSON"


def json_fields(text, arg, reply):
    """arg: {field: expected_value or null to only require presence}"""
    try:
        obj = _json(text)
    except ValueError:
        return False, "invalid JSON"
    if not isinstance(obj, dict):
        return False, "JSON is not an object"
    bad = []
    for k, want in arg.items():
        if k not in obj:
            bad.append(f"{k} missing")
        elif want is not None and str(obj[k]).lower() != str(want).lower():
            bad.append(f"{k}={obj[k]!r} (want {want!r})")
    return not bad, "; ".join(bad) or "ok"


def max_words(text, arg, reply):
    n = len(text.split())
    return n <= arg, f"{n} words (max {arg})"


def max_latency_ms(text, arg, reply):
    return reply.latency_ms <= arg, f"{reply.latency_ms} ms (max {arg})"


CHECKS = {
    "contains": contains, "not_contains": not_contains, "regex": regex, "equals": equals,
    "is_json": is_json, "raw_json": raw_json, "json_fields": json_fields,
    "max_words": max_words, "max_latency_ms": max_latency_ms,
}
