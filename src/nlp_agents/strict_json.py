"""Decode JSON without silently replacing earlier values or losing precision to infinity."""

import json
import math

MAX_JSON_DEPTH = 64


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            # Keys and values may include private configuration.
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def parse_json(text: str) -> object:
    """Require unambiguous, finite data that survives UTF-8 persistence."""
    try:
        value = json.loads(text, object_pairs_hook=_unique_object)
    except RecursionError as exc:
        raise ValueError("JSON is too deeply nested") from exc
    validate_json(value)
    return value


def validate_json(value: object) -> None:
    """Apply the same depth, numeric and encoding limits to saved checkpoints."""
    # The native decoder's recursion limit varies between Python builds.
    pending = [(value, 0)]
    while pending:
        item, depth = pending.pop()
        if isinstance(item, (dict, list, tuple)):
            if depth >= MAX_JSON_DEPTH:
                raise ValueError("JSON is too deeply nested")
            if isinstance(item, dict):
                for key in item:
                    if not isinstance(key, str):
                        raise TypeError("Non-string JSON key")
                    key.encode("utf-8")
                item = item.values()
            pending.extend((child, depth + 1) for child in item)
        elif isinstance(item, str):
            item.encode("utf-8")
        elif isinstance(item, float) and not math.isfinite(item):
            raise ValueError("Non-finite JSON number")
