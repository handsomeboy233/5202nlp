"""Dashboard analytics: aggregate real booking records into manager metrics.

All aggregation happens over the `bookings` table; nothing here renders HTML.
Metric definitions live in `DEFINITIONS` so page, guide and tests share one
source of truth.

Definitions used throughout
---------------------------
* Local day  : calendar day in Hong Kong time (UTC+8).
* Range      : inclusive first day .. inclusive last day, whole local days.
               A booking belongs to the day its start falls on.
* Booking    : one row of `bookings`. Cancelled rows are kept forever, so they
               count towards history but never towards occupied time.
* Bookings   : non-cancelled bookings starting in range.
* Cancelled  : cancelled bookings starting in range.
* Booked time: minutes reserved by non-cancelled bookings, clipped to the
               working window 08:00-20:00 so overnight bookings cannot push
               utilisation above 100%.
* Capacity   : 720 working minutes per room per day (08:00-20:00).
* Utilisation: booked time / capacity of the rooms selected.
* Hour use   : per working hour 08..19, the overlapping minutes of each booking
               (min(slot_end, hour_end) - max(slot_start, hour_start)); the
               minutes across hours add up to booked time.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .core import DEFAULT_DB, HKT, BookingError, session

OPEN_MIN = 8 * 60      # 08:00
CLOSE_MIN = 20 * 60    # 20:00
WORK_MIN_PER_DAY = CLOSE_MIN - OPEN_MIN
DOW_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

DEFINITIONS = [
    ("Range", "Inclusive list of whole local (UTC+8) days. A booking belongs to "
              "the day its start falls on."),
    ("Bookings", "Number of bookings in range that are not cancelled."),
    ("Cancelled", "Number of cancelled bookings in range. Cancelled records are "
                  "kept in history and never count as occupied time."),
    ("Cancel rate", "Cancelled / (Bookings + Cancelled)."),
    ("Booked time", "Minutes reserved by non-cancelled bookings, clipped to the "
                    "08:00-20:00 working window."),
    ("Capacity", "720 working minutes per room per day (08:00-20:00) x days in "
                 "range x rooms selected."),
    ("Utilisation", "Booked time / Capacity. Under 25% is flagged underused, "
                    "over 60% heavily used (rule of thumb, shown as bands)."),
    ("Busiest day", "Local weekday with the most booked minutes inside the range."),
    ("Busiest time", "Working hour with the most minutes booked in range. A "
                     "10:00-11:30 booking adds 60 min to 10:00-11:00 and 30 min "
                     "to 11:00-12:00."),
]


def parse_day(text: str) -> datetime:
    """Parse YYYY-MM-DD into midnight Hong Kong time."""
    try:
        return datetime.strptime((text or "").strip(), "%Y-%m-%d").replace(tzinfo=HKT)
    except ValueError:
        raise BookingError(f"Invalid date {text!r}; expected YYYY-MM-DD") from None


def resolve_range(start=None, end=None, today=None):
    """Return (first_day, last_day); default is the last 28 days including today."""
    today = (today or datetime.now(HKT)).replace(hour=0, minute=0, second=0,
                                                 microsecond=0)
    last = parse_day(end) if end else today
    first = parse_day(start) if start else last - timedelta(days=27)
    if first > last:
        raise BookingError("Range start must not be after range end.")
    if (last - first).days + 1 > 731:
        raise BookingError("Range is too large; choose 731 days or fewer.")
    return first, last


def _local(epoch: int) -> datetime:
    return datetime.fromtimestamp(epoch, HKT)


def clipped_minutes(slot_start: int, slot_end: int):
    """Return (local day key, working minutes) for one booking."""
    day = _local(slot_start).replace(hour=0, minute=0, second=0, microsecond=0)
    day_epoch = int(day.timestamp())
    b_start = (slot_start - day_epoch) // 60
    b_end = (slot_end - day_epoch) // 60
    return day.strftime("%Y-%m-%d"), max(0, min(b_end, CLOSE_MIN) - max(b_start, OPEN_MIN))


def hour_overlap(slot_start: int, slot_end: int):
    """Return [(hour, minutes)] of working-hour overlap for one booking.

    Each touched hour receives min(slot_end, hour_end) - max(slot_start,
    hour_start) minutes, using strict overlap so an hour edge shared with the
    next booking is not double counted. Parts of a booking before 08:00 or
    after 20:00 belong to no bucket and are skipped, so no hour key outside
    08..19 can ever be produced. 10:00-11:30 gives [(10, 60), (11, 30)].
    """
    day = _local(slot_start).replace(hour=0, minute=0, second=0, microsecond=0)
    day_epoch = int(day.timestamp())
    out = []
    for hour in range(OPEN_MIN // 60, CLOSE_MIN // 60):
        h_start = day_epoch + hour * 3600
        overlap = min(slot_end, h_start + 3600) - max(slot_start, h_start)
        if overlap > 0:
            out.append((hour, overlap // 60))
    return out


def _select_rooms(rooms_rows, wanted):
    if not wanted:
        return [dict(r) for r in rooms_rows]
    known = {str(r["id"]) for r in rooms_rows} | {r["name"].lower() for r in rooms_rows}
    unknown = sorted(wanted - known)
    if unknown:
        raise BookingError(f"Unknown room(s): {', '.join(unknown)}")
    return [dict(r) for r in rooms_rows
            if {str(r["id"]), r["name"].lower()} & wanted]


def compute(db_path: str = DEFAULT_DB, start=None, end=None, rooms=None) -> dict:
    """Aggregate the bookings table into the dashboard payload (no rendering)."""
    first, last = resolve_range(start, end)
    rng_start = int(first.timestamp())
    rng_end = int((last + timedelta(days=1)).timestamp())
    days = (last - first).days + 1
    wanted = {(r or "").strip().lower() for r in (rooms or []) if (r or "").strip()}

    with session(db_path) as conn:
        rooms_rows = conn.execute(
            "SELECT id, name, capacity FROM rooms ORDER BY name").fetchall()
        rows = conn.execute(
            """SELECT id, room_id, booker, title, slot_start, slot_end,
                      cancelled_at, cancelled_by
               FROM bookings WHERE slot_start >= ? AND slot_start < ?
               ORDER BY slot_start""",
            (rng_start, rng_end)).fetchall()

    selected = _select_rooms(rooms_rows, wanted)
    per_room = {r["id"]: {"room_id": r["id"], "room": r["name"],
                          "capacity": r["capacity"], "bookings": 0,
                          "cancelled": 0, "minutes": 0, "active_days": set()}
                for r in selected}

    def bucket():
        return {"bookings": 0, "cancelled": 0, "minutes": 0}

    by_day = {(_local(rng_start + i * 86400)).strftime("%Y-%m-%d"): bucket()
              for i in range(days)}
    by_dow = {i: bucket() for i in range(7)}
    by_hour = {i: bucket() for i in range(OPEN_MIN // 60, CLOSE_MIN // 60)}
    cancelled_rows = []
    totals = {"bookings": 0, "cancelled": 0, "minutes": 0}

    for row in rows:
        room = per_room.get(row["room_id"])
        if room is None:
            continue
        day_key, mins = clipped_minutes(row["slot_start"], row["slot_end"])
        start_dt = _local(row["slot_start"])
        if row["cancelled_at"]:
            room["cancelled"] += 1
            totals["cancelled"] += 1
            by_day[day_key]["cancelled"] += 1
            by_dow[start_dt.weekday()]["cancelled"] += 1
            cancelled_rows.append({
                "id": row["id"], "room": room["room"],
                "start": start_dt.strftime("%Y-%m-%d %H:%M"),
                "booker": row["booker"], "title": row["title"] or "",
                "cancelled_at": row["cancelled_at"],
                "cancelled_by": row["cancelled_by"] or ""})
            continue
        room["bookings"] += 1
        room["minutes"] += mins
        room["active_days"].add(day_key)
        totals["bookings"] += 1
        totals["minutes"] += mins
        by_day[day_key]["bookings"] += 1
        by_day[day_key]["minutes"] += mins
        by_dow[start_dt.weekday()]["bookings"] += 1
        by_dow[start_dt.weekday()]["minutes"] += mins
        for hour, hour_mins in hour_overlap(row["slot_start"], row["slot_end"]):
            by_hour[hour]["bookings"] += 1
            by_hour[hour]["minutes"] += hour_mins

    return _finalise(first, last, days, per_room, by_day, by_dow, by_hour,
                     cancelled_rows, totals)


def _band(util: float) -> str:
    if util < 0.25:
        return "underused"
    if util > 0.60:
        return "heavily used"
    return "balanced"


def _finalise(first, last, days, per_room, by_day, by_dow, by_hour,
              cancelled_rows, totals) -> dict:
    """Finish per-room figures, build the payload, then attach the summary."""
    for r in per_room.values():
        r["capacity_minutes"] = WORK_MIN_PER_DAY * days
        r["active_days"] = sorted(r["active_days"])
        r["active_day_count"] = len(r["active_days"])
        r["utilisation"] = (r["minutes"] / r["capacity_minutes"]
                            if r["capacity_minutes"] else 0.0)
        r["band"] = _band(r["utilisation"])

    cancel_base = totals["bookings"] + totals["cancelled"]
    payload = {
        "range": {"start": first.strftime("%Y-%m-%d"),
                  "end": last.strftime("%Y-%m-%d"), "days": days},
        "generated_at": datetime.now(HKT).strftime("%Y-%m-%d %H:%M"),
        "totals": totals,
        "cancel_rate": (totals["cancelled"] / cancel_base) if cancel_base else 0.0,
        "capacity_minutes": WORK_MIN_PER_DAY * days * len(per_room),
        "rooms": sorted(per_room.values(),
                        key=lambda r: (-r["utilisation"], r["room"])),
        "by_day": [{"date": d, **v} for d, v in sorted(by_day.items())],
        "by_weekday": [{"weekday": DOW_NAMES[i], "index": i, **v}
                       for i, v in sorted(by_dow.items())],
        "by_hour": [{"hour": f"{h:02d}:00", "index": h, **v}
                    for h, v in sorted(by_hour.items())],
        "cancelled": cancelled_rows,
        "definitions": DEFINITIONS,
    }
    payload["summary"] = _summarise(payload)
    return payload


def build(db_path: str = DEFAULT_DB, start=None, end=None, rooms=None) -> dict:
    """Public entry point used by the HTTP layer and the tests."""
    return compute(db_path, start, end, rooms)


def _summarise(payload: dict) -> dict:
    """Rankings and plain-language notes. Pure function, returns exactly once."""
    rooms = payload["rooms"]
    dow, hour = payload["by_weekday"], payload["by_hour"]
    busy_day = max(dow, key=lambda d: d["minutes"]) if dow else None
    busy_hour = max(hour, key=lambda h: h["minutes"]) if hour else None
    if busy_day and not busy_day["minutes"]:
        busy_day = None
    if busy_hour and not busy_hour["minutes"]:
        busy_hour = None

    with_use = [r for r in rooms if r["minutes"] > 0]
    busiest = with_use[0] if with_use else None
    quietest = rooms[-1] if rooms else None
    idle = [r["room"] for r in rooms if r["minutes"] == 0]
    notes = []
    if not payload["totals"]["bookings"] and not payload["totals"]["cancelled"]:
        notes.append("No bookings or cancellations in this range. Widen the date "
                     "range to see activity.")
    else:
        if busiest:
            notes.append(f"Most used: {busiest['room']} at "
                         f"{busiest['utilisation']:.0%} of its working hours.")
        if idle:
            notes.append("No live bookings in this range for: " + ", ".join(idle)
                         + ". Consider reallocating or merging these rooms.")
        elif quietest:
            notes.append(f"Least used: {quietest['room']} at "
                         f"{quietest['utilisation']:.0%} - keep or share it.")
        if busy_day:
            notes.append(f"Busiest day: {busy_day['weekday']} "
                         f"({busy_day['minutes'] / 60:.1f} h booked).")
        if busy_hour:
            notes.append(f"Busiest time: {busy_hour['hour']}-"
                         f"{busy_hour['index'] + 1:02d}:00.")
        if payload["cancel_rate"] >= 0.15:
            notes.append(f"Cancel rate {payload['cancel_rate']:.0%} is high; slots "
                         f"may be claimed and released repeatedly.")
    return {"busiest_room": busiest["room"] if busiest else None,
            "quietest_room": quietest["room"] if quietest else None,
            "busiest_day": busy_day, "busiest_hour": busy_hour,
            "idle_rooms": idle, "notes": notes}
