"""Meeting room booking system (SQLite backed, Hong Kong time)."""

from .core import (  # noqa: F401
    HKT,
    DEFAULT_DB,
    BookingError,
    availability,
    book,
    cancel,
    connect,
    day_bounds,
    find_conflicts,
    fmt_ts,
    get_booking,
    history,
    init_db,
    list_rooms,
    parse_dt,
    purge_expired,
    resolve_room,
    session,
)

__all__ = [
    "HKT", "DEFAULT_DB", "BookingError", "availability", "book", "cancel",
    "connect", "day_bounds", "find_conflicts", "fmt_ts", "get_booking",
    "history", "init_db", "list_rooms", "parse_dt", "purge_expired",
    "resolve_room", "session",
]
__version__ = "1.0.0"
