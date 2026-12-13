"""Numeric limits shared by the session, model and external services."""

from sys import float_info


def valid_positive_float(value: object) -> bool:
    """Require a positive finite number before converting even very large integers."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and 0 < value <= float_info.max
    )
