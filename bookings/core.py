"""Core booking engine: SQLite storage with shared-safe, atomic booking operations.

Design notes
------------
* One SQLite file is the single source of truth (WAL mode) so concurrent
  processes/threads cannot create double bookings.
* The double-booking guard is the database itself: a UNIQUE index on
  (room_id, slot_start) where slot_start is stored as integer epoch seconds.
  A conflicting insert fails with sqlite3.IntegrityError even if two requests
  arrive at the exact same moment -- there is no read-then-write race.
* Cancellation is soft: the row keeps `cancelled_at`, so history is preserved.
  The UNIQUE index is *partial* (WHERE cancelled_at IS NULL) so a cancelled
  booking no longer blocks the slot and the slot can be re-booked.
* Slots are [start, start+duration). Because the guard key is slot_start,
  adjacent slots (14:00-15:00 then 15:00-16:00) never collide, while an
  overlap that shares a start second is blocked. Overlaps with a different
  start are additionally rejected by an explicit range check executed inside
  the same IMMEDIATE transaction as the insert.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

HKT = timezone(timedelta(hours=8), name="HKT")
DEFAULT_DB = os.environ.get("BOOKING_DB", "bookings.sqlite3")

SCHEMA = """
CREATE TABLE IF NOT EXISTS rooms (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT    NOT NULL UNIQUE,
    capacity INTEGER NOT NULL DEFAULT 0,
    active   INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS bookings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    room_id      INTEGER NOT NULL REFERENCES rooms(id),
    booker       TEXT    NOT NULL,
    title        TEXT    NOT NULL DEFAULT '',
    slot_start   INTEGER NOT NULL,
    slot_end     INTEGER NOT NULL,
    duration_min INTEGER NOT NULL,
    created_at   TEXT    NOT NULL,
    cancelled_at TEXT,
    cancelled_by TEXT,
    CONSTRAINT slot_positive CHECK (slot_end > slot_start)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_live_slot
    ON bookings(room_id, slot_start) WHERE cancelled_at IS NULL;
CREATE INDEX IF NOT EXISTS ix_live_range
    ON bookings(room_id, slot_start, slot_end) WHERE cancelled_at IS NULL;
"""


class BookingError(Exception):
    """Raised for user-facing problems (bad input, conflict, not found)."""


def _now_iso() -> str:
    return datetime.now(HKT).isoformat(timespec="seconds")


def connect(db_path: str = DEFAULT_DB) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, timeout=15.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session(db_path: str = DEFAULT_DB):
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def init_db(db_path: str = DEFAULT_DB, seed: bool = True) -> None:
    with session(db_path) as conn:
        conn.executescript(SCHEMA)
        if seed and conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO rooms(name, capacity) VALUES (?,?)",
                [("Boardroom", 12), ("Harbour", 6), ("Focus", 4)],
            )


# ---------------------------------------------------------------- time helpers
def parse_dt(text: str) -> datetime:
    """Parse 'YYYY-MM-DD HH:MM' (Hong Kong time) into an aware datetime."""
    text = (text or "").strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H%M"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=HKT)
        except ValueError:
            continue
    raise BookingError(f"Invalid date/time {text!r}; expected YYYY-MM-DD HH:MM (HK time)")


def fmt_ts(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, HKT).strftime("%Y-%m-%d %H:%M")


def fmt_hhmm(epoch: int) -> str:
    return datetime.fromtimestamp(epoch, HKT).strftime("%H:%M")


def day_bounds(day: str) -> tuple:
    start = parse_dt(f"{day.strip()} 00:00")
    return int(start.timestamp()), int((start + timedelta(days=1)).timestamp())


def resolve_room(conn: sqlite3.Connection, ref: str) -> sqlite3.Row:
    """Resolve a room by numeric id or case-insensitive name."""
    ref = (ref or "").strip()
    if not ref:
        raise BookingError("Room is required (use a room id or name).")
    row = None
    if ref.isdigit():
        row = conn.execute("SELECT * FROM rooms WHERE id = ?", (int(ref),)).fetchone()
    if row is None:
        row = conn.execute(
            "SELECT * FROM rooms WHERE lower(name) = lower(?)", (ref,)
        ).fetchone()
    if row is None:
        raise BookingError(f"Unknown room {ref!r}. Try: list_rooms().")
    if not row["active"]:
        raise BookingError(f"Room {row['name']!r} is inactive.")
    return row


# ---------------------------------------------------------------- booking ops
def _validate(start: datetime, duration_min: int) -> tuple:
    if not isinstance(duration_min, int) or duration_min <= 0:
        raise BookingError("Duration must be a positive number of minutes.")
    if duration_min > 12 * 60:
        raise BookingError("Duration must be 12 hours or less.")
    if start.minute % 5 != 0 or start.second:
        raise BookingError("Start time must be on a 5-minute boundary.")
    s = int(start.timestamp())
    return s, s + duration_min * 60


def find_conflicts(conn, room_id: int, s: int, e: int):
    """Live bookings for room overlapping [s, e). Adjacent slots do not overlap."""
    return conn.execute(
        """SELECT id, booker, title, slot_start, slot_end FROM bookings
           WHERE room_id = ? AND cancelled_at IS NULL
             AND slot_start < ? AND slot_end > ?
           ORDER BY slot_start""",
        (room_id, e, s),
    ).fetchall()


def book(db_path: str, room: str, start: str, duration_min: int,
         booker: str, title: str = "") -> int:
    """Create a booking atomically. Returns the new booking id.

    Raises BookingError on conflict/validation failure. Two callers racing for
    the same slot: exactly one insert commits, the other gets a BookingError.
    """
    booker = (booker or "").strip()
    if not booker:
        raise BookingError("Booker name is required.")
    dt = parse_dt(start)
    s, e = _validate(dt, duration_min)
    with session(db_path) as conn:
        r = resolve_room(conn, room)
        try:
            conn.execute("BEGIN IMMEDIATE")
            clash = find_conflicts(conn, r["id"], s, e)
            if clash:
                conn.execute("ROLLBACK")
                c = clash[0]
                raise BookingError(
                    f"SLOT CONFLICT: {r['name']} is already booked "
                    f"{fmt_hhmm(c['slot_start'])}-{fmt_hhmm(c['slot_end'])} by "
                    f"{c['booker']}. Overlaps requested {fmt_hhmm(s)}-{fmt_hhmm(e)}."
                )
            cur = conn.execute(
                """INSERT INTO bookings
                   (room_id, booker, title, slot_start, slot_end, duration_min, created_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (r["id"], booker, (title or "").strip(), s, e, duration_min, _now_iso()),
            )
            conn.execute("COMMIT")
            return int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if "ux_live_slot" in str(exc) or "UNIQUE" in str(exc).upper():
                raise BookingError(
                    f"SLOT CONFLICT: {r['name']} was just booked for a slot "
                    f"starting {fmt_hhmm(s)} by someone else. Please retry."
                ) from exc
            raise BookingError(f"Database rejected the booking: {exc}") from exc


def cancel(db_path: str, booking_id: int, cancelled_by: str = "") -> dict:
    """Soft-cancel a live booking. Idempotency-safe: second cancel is rejected."""
    with session(db_path) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT * FROM bookings WHERE id = ?", (int(booking_id),)
            ).fetchone()
            if row is None:
                conn.execute("ROLLBACK")
                raise BookingError(f"No booking with id {booking_id}.")
            if row["cancelled_at"]:
                conn.execute("ROLLBACK")
                raise BookingError(
                    f"Booking {booking_id} is already cancelled at {row['cancelled_at']}."
                )
            conn.execute(
                "UPDATE bookings SET cancelled_at = ?, cancelled_by = ? WHERE id = ?",
                (_now_iso(), (cancelled_by or row["booker"]).strip(), int(booking_id)),
            )
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            raise BookingError(f"Could not cancel booking {booking_id}: {exc}") from exc
        return get_booking(conn, int(booking_id))


def get_booking(conn, booking_id: int) -> dict:
    row = conn.execute(
        """SELECT b.*, r.name AS room_name FROM bookings b
           JOIN rooms r ON r.id = b.room_id WHERE b.id = ?""",
        (booking_id,),
    ).fetchone()
    if row is None:
        raise BookingError(f"No booking with id {booking_id}.")
    return dict(row)


def list_rooms(db_path: str) -> list:
    with session(db_path) as conn:
        rows = conn.execute(
            "SELECT id, name, capacity FROM rooms WHERE active = 1 ORDER BY name"
        ).fetchall()
        return [dict(r) for r in rows]


def availability(db_path: str, day: str, room: str | None = None) -> list:
    """Per-room live bookings + free gaps for a HK calendar day (08:00-20:00)."""
    d_start, _ = day_bounds(day)
    win_start = d_start + 8 * 3600
    win_end = d_start + 20 * 3600
    with session(db_path) as conn:
        rooms = (
            [resolve_room(conn, room)]
            if room
            else conn.execute(
                "SELECT * FROM rooms WHERE active = 1 ORDER BY name"
            ).fetchall()
        )
        out = []
        for r in rooms:
            live = conn.execute(
                """SELECT id, booker, title, slot_start, slot_end FROM bookings
                   WHERE room_id = ? AND cancelled_at IS NULL
                     AND slot_start < ? AND slot_end > ?
                   ORDER BY slot_start""",
                (r["id"], win_end, win_start),
            ).fetchall()
            busy = [(max(b["slot_start"], win_start), min(b["slot_end"], win_end),
                     b["booker"], b["id"]) for b in live]
            free, cursor = [], win_start
            for bs, be, *_ in busy:
                if bs > cursor:
                    free.append((cursor, bs))
                cursor = max(cursor, be)
            if cursor < win_end:
                free.append((cursor, win_end))
            out.append({
                "room_id": r["id"], "room": r["name"], "capacity": r["capacity"],
                "bookings": busy,
                "free": [(fmt_hhmm(a), fmt_hhmm(b)) for a, b in free],
                "free_windows": free,
            })
        return out


def history(db_path: str, include_cancelled: bool = True, limit: int = 50) -> list:
    """Recent bookings incl. cancellation audit fields."""
    sql = """SELECT b.id, r.name AS room_name, b.booker, b.title, b.slot_start,
                    b.slot_end, b.created_at, b.cancelled_at, b.cancelled_by
             FROM bookings b JOIN rooms r ON r.id = b.room_id"""
    if not include_cancelled:
        sql += " WHERE b.cancelled_at IS NULL"
    sql += " ORDER BY b.id DESC LIMIT ?"
    with session(db_path) as conn:
        return [dict(r) for r in conn.execute(sql, (int(limit),)).fetchall()]


def purge_expired(db_path: str, before_day: str) -> int:
    """Optional housekeeping: physically delete bookings older than a day."""
    s, _ = day_bounds(before_day)
    with session(db_path) as conn:
        cur = conn.execute("DELETE FROM bookings WHERE slot_end <= ?", (s,))
        return cur.rowcount
