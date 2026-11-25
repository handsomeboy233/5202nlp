#!/usr/bin/env python3
"""Meeting-room booking system - local demo, standard library only.

The team books rooms in a shared spreadsheet today, which causes double
bookings and stale records after cancellations. This script keeps the records
in one JSON file and enforces one rule on write:

    a booking is refused if it overlaps ANY confirmed booking in the SAME
    room on the SAME date.

Cancelling never deletes: the record is marked "cancelled" (audit trail) and
the slot becomes free again, because only confirmed bookings occupy time.

Design notes
------------
* Half-open intervals: a booking occupies [start, end). 10:00-11:00 and
  11:00-12:00 do NOT overlap; overlap iff a_start < b_end and b_start < a_end.
* Hong Kong time (UTC+8, no DST) pinned via datetime.timezone; the machine's
  local timezone is never used.
* 30-minute grid inside office hours 09:00-18:00.
* Atomic writes: temp file in the same directory, then os.replace().
* main(argv=None) -> int makes the CLI testable from Python.

Usage
-----
    python3 booking_system.py [--data PATH] <command> [options]
    rooms | availability | book | cancel | list      (see build_parser())

Exit codes: 0 success, 1 user/validation error, 2 argparse usage error.
"""

import argparse
import json
import os
import secrets
import sys
import tempfile
from datetime import date, datetime, time, timedelta, timezone

HKT = timezone(timedelta(hours=8))  # Hong Kong time, no DST, never local tz
DEFAULT_DATA_FILE = "bookings.json"
GRID_MINUTES = 30
DAY_START, DAY_END = time(9, 0), time(18, 0)  # office hours
CONFIRMED, CANCELLED = "confirmed", "cancelled"
DEFAULT_ROOMS = [
    {"name": "Orchid", "capacity": 4},
    {"name": "Jade", "capacity": 8},
    {"name": "Lotus", "capacity": 12},
]


class BookingError(Exception):
    """A user-facing error: printed as 'ERROR: ...' with exit code 1."""


# --- time helpers ----------------------------------------------------------

def now_hkt_str():
    """Current HKT timestamp, e.g. 2025-06-02T14:05:07+08:00."""
    return datetime.now(HKT).replace(microsecond=0).isoformat()


def parse_date(text):
    """Parse 'YYYY-MM-DD' strictly (date.fromisoformat accepts no loose text)."""
    try:
        return date.fromisoformat(text)
    except (ValueError, TypeError):
        raise BookingError("Invalid date %r - please use YYYY-MM-DD (e.g. "
                           "2025-06-02)." % (text,))


def parse_clock(text):
    """Parse 'HH:MM' strictly into a datetime.time."""
    try:
        return datetime.strptime(text, "%H:%M").time()
    except (ValueError, TypeError):
        raise BookingError("Invalid time %r - please use 24-hour HH:MM (e.g. "
                           "09:30)." % (text,))


def minutes_of_day(t):
    return t.hour * 60 + t.minute


def hhmm(mins_or_time):
    """Format minutes-since-midnight or a time as 'HH:MM' (never 'HH:MM:SS')."""
    m = mins_or_time if isinstance(mins_or_time, int) else minutes_of_day(mins_or_time)
    return "%02d:%02d" % (m // 60, m % 60)


def intervals_overlap(start_a, end_a, start_b, end_b):
    """Half-open overlap: [a) and [b) clash iff a_start < b_end and b_start < a_end.

    'HH:MM' strings compare correctly, so plain text works here.
    Touching endpoints (11:00 vs 11:00) are therefore allowed.
    """
    return start_a < end_b and start_b < end_a


# --- storage ---------------------------------------------------------------

def resolve_data_path(path_arg):
    """Absolute path of the data file (default: next to this script)."""
    if path_arg:
        return os.path.abspath(path_arg)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), DEFAULT_DATA_FILE)


def load_store(path):
    """Read the JSON store; create it, and seed default rooms, if needed."""
    store = {"rooms": [], "bookings": []}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = fh.read()
        except OSError as exc:
            raise BookingError("Cannot read data file %s: %s" % (path, exc))
        if raw.strip():
            try:
                store = json.loads(raw)
            except ValueError as exc:
                # Never overwrite a corrupt file silently - that loses records.
                raise BookingError("Data file %s is not valid JSON: %s" % (path, exc))
    if not isinstance(store, dict):
        raise BookingError("Data file %s must contain a JSON object." % path)
    store.setdefault("rooms", [])
    store.setdefault("bookings", [])
    if not isinstance(store["rooms"], list) or not isinstance(store["bookings"], list):
        raise BookingError("Data file %s has malformed 'rooms'/'bookings'." % path)
    if not store["rooms"]:
        # First run (or emptied rooms list): seed the three default rooms.
        store["rooms"] = [dict(r) for r in DEFAULT_ROOMS]
        save_store(path, store)
    return store


def save_store(path, store):
    """Atomic write: temp file in the same dir, then os.replace()."""
    directory = os.path.dirname(path) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".bookings-", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(store, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)  # atomic on POSIX and Windows
    except Exception:
        try:
            os.unlink(tmp_path)  # do not leave junk behind on failure
        except OSError:
            pass
        raise


def require_room(store, name):
    """Case-insensitive room lookup; raises BookingError if unknown."""
    target = (name or "").strip().lower()
    for room in store["rooms"]:
        if str(room.get("name", "")).lower() == target:
            return room
    known = ", ".join(str(r.get("name")) for r in store["rooms"]) or "(none)"
    raise BookingError("Unknown room %r. Known rooms: %s" % (name, known))


# --- booking logic ---------------------------------------------------------

def active_bookings(store):
    """Only confirmed bookings occupy time; cancelled ones are audit only."""
    return [b for b in store["bookings"] if b.get("status") == CONFIRMED]


def bookings_for(store, room_name, day_str):
    """Confirmed bookings in one room on one date, sorted by start time."""
    rows = [b for b in active_bookings(store)
            if b.get("room") == room_name and b.get("date") == day_str]
    rows.sort(key=lambda b: str(b.get("start", "")))
    return rows


def new_booking_id(store):
    """Short unique id like BK-3F2A1B (retry on the unlikely clash)."""
    existing = {b.get("id") for b in store["bookings"]}
    for _ in range(1000):
        candidate = "BK-" + secrets.token_hex(3).upper()
        if candidate not in existing:
            return candidate
    raise BookingError("Could not generate a unique booking id; please retry.")


def validate_slot(start_t, end_t):
    """Enforce start < end, the 30-minute grid, and 09:00-18:00 office hours."""
    s, e = minutes_of_day(start_t), minutes_of_day(end_t)
    if s >= e:
        raise BookingError("Start time %s must be earlier than end time %s."
                           % (hhmm(start_t), hhmm(end_t)))
    if s % GRID_MINUTES or e % GRID_MINUTES:
        raise BookingError("Times must be on a %d-minute grid (e.g. 09:00, 09:30, "
                           "10:00)." % GRID_MINUTES)
    if s < minutes_of_day(DAY_START) or e > minutes_of_day(DAY_END):
        raise BookingError("Booking must be within office hours %s-%s (got %s-%s)."
                           % (hhmm(DAY_START), hhmm(DAY_END), hhmm(start_t), hhmm(end_t)))


def find_conflict(store, room_name, day_str, start_s, end_s):
    """First confirmed booking in that room/date overlapping [start, end)."""
    for b in bookings_for(store, room_name, day_str):
        if intervals_overlap(start_s, end_s, str(b.get("start")), str(b.get("end"))):
            return b
    return None


def free_slots(store, room_name, day_str):
    """Free [start, end) windows inside office hours as ('HH:MM', 'HH:MM')."""
    busy = []
    for b in bookings_for(store, room_name, day_str):
        try:  # clip to office hours so a malformed record cannot distort output
            s = max(minutes_of_day(parse_clock(b.get("start"))), minutes_of_day(DAY_START))
            e = min(minutes_of_day(parse_clock(b.get("end"))), minutes_of_day(DAY_END))
        except BookingError:
            continue
        if s < e:
            busy.append((s, e))

    busy.sort()
    merged = []  # merge overlapping/touching busy intervals
    for s, e in busy:
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))

    free, cursor, limit = [], minutes_of_day(DAY_START), minutes_of_day(DAY_END)
    for s, e in merged:
        if cursor < s:
            free.append((cursor, s))
        cursor = max(cursor, e)
    if cursor < limit:
        free.append((cursor, limit))
    return [(hhmm(s), hhmm(e)) for s, e in free]


# --- commands --------------------------------------------------------------

def cmd_rooms(store, args):
    """List rooms with capacity and count of confirmed bookings."""
    print("Rooms (office hours %s-%s, %d-minute slots):"
          % (hhmm(DAY_START), hhmm(DAY_END), GRID_MINUTES))
    print("%-10s %-10s %s" % ("ROOM", "CAPACITY", "ACTIVE BOOKINGS"))
    print("-" * 40)
    for room in store["rooms"]:
        name = str(room.get("name"))
        count = sum(1 for b in active_bookings(store) if b.get("room") == name)
        print("%-10s %-10s %d" % (name, room.get("capacity", "?"), count))
    return 0


def cmd_availability(store, args):
    """Show free slots and occupying confirmed bookings for a date."""
    day_str = parse_date(args.date).isoformat()
    rooms = [require_room(store, args.room)] if args.room else store["rooms"]
    print("Availability for %s (HKT, office hours %s-%s)"
          % (day_str, hhmm(DAY_START), hhmm(DAY_END)))
    for room in rooms:
        name = str(room.get("name"))
        slots = free_slots(store, name, day_str)
        print("")
        print("%s (capacity %s)" % (name, room.get("capacity", "?")))
        print("  FREE: " + (", ".join("%s-%s" % s for s in slots)
                            if slots else "(none - fully booked)"))
        booked = bookings_for(store, name, day_str)
        if booked:
            print("  BOOKED:")
            for b in booked:
                print("    %s-%s  %s  [%s] \"%s\""
                      % (b.get("start"), b.get("end"), b.get("booker"),
                         b.get("id"), b.get("title") or ""))
        else:
            print("  BOOKED: (nothing booked)")
    return 0


def cmd_book(store, args):
    """Create a booking, rejecting overlaps, out-of-hours and bad input."""
    room_name = str(require_room(store, args.room).get("name"))
    day_str = parse_date(args.date).isoformat()
    start_s, end_s = hhmm(parse_clock(args.start)), hhmm(parse_clock(args.end))
    validate_slot(parse_clock(start_s), parse_clock(end_s))

    booker = (args.booker or "").strip()
    if not booker:
        raise BookingError("--booker must not be empty.")

    # The single rule that prevents double bookings.
    conflict = find_conflict(store, room_name, day_str, start_s, end_s)
    if conflict is not None:
        raise BookingError(
            "Slot %s-%s on %s in %s clashes with existing booking %s (%s-%s, "
            "booked by %s). No booking was created."
            % (start_s, end_s, day_str, room_name, conflict.get("id"),
               conflict.get("start"), conflict.get("end"), conflict.get("booker")))

    booking = {
        "id": new_booking_id(store),
        "room": room_name,
        "date": day_str,
        "start": start_s,
        "end": end_s,
        "booker": booker,
        "title": (args.title or "").strip(),
        "status": CONFIRMED,
        "created_at": now_hkt_str(),
        "cancelled_at": None,
    }
    store["bookings"].append(booking)
    save_store(args.data_path, store)

    print("Booking confirmed.")
    print("  ID:     %s" % booking["id"])
    print("  Room:   %s" % room_name)
    print("  When:   %s %s-%s (HKT)" % (day_str, start_s, end_s))
    print("  Booker: %s" % booker)
    if booking["title"]:
        print("  Title:  %s" % booking["title"])
    return 0


def cmd_cancel(store, args):
    """Mark a booking cancelled; the record stays as the audit trail."""
    target = args.booking_id.strip()
    booking = next((b for b in store["bookings"] if b.get("id") == target), None)
    if booking is None:
        raise BookingError("No booking with id %r." % target)
    if booking.get("status") == CANCELLED:
        raise BookingError("Booking %s is already cancelled (cancelled at %s)."
                           % (target, booking.get("cancelled_at") or "unknown"))
    booking["status"] = CANCELLED
    booking["cancelled_at"] = now_hkt_str()
    save_store(args.data_path, store)
    print("Booking %s cancelled - the slot is free again." % target)
    print("  Room: %s  When: %s %s-%s  Booker: %s"
          % (booking.get("room"), booking.get("date"), booking.get("start"),
             booking.get("end"), booking.get("booker")))
    return 0


def cmd_list(store, args):
    """List confirmed bookings, or all of them with --all."""
    want_date = parse_date(args.date).isoformat() if args.date else None
    want_room = str(require_room(store, args.room).get("name")) if args.room else None
    rows = [b for b in store["bookings"]
            if (args.all or b.get("status") == CONFIRMED)
            and (not want_date or b.get("date") == want_date)
            and (not want_room or b.get("room") == want_room)]
    rows.sort(key=lambda b: (b.get("date", ""), b.get("start", ""), b.get("room", "")))
    if not rows:
        print("No bookings found.")
        return 0
    print("%-10s %-8s %-11s %-12s %-10s %-10s %s"
          % ("ID", "ROOM", "DATE", "TIME", "BOOKER", "STATUS", "TITLE"))
    print("-" * 80)
    for b in rows:
        print("%-10s %-8s %-11s %-12s %-10s %-10s %s"
              % (b.get("id"), b.get("room"), b.get("date"),
                 "%s-%s" % (b.get("start"), b.get("end")), b.get("booker"),
                 str(b.get("status", "")).upper(), b.get("title") or ""))
    return 0


# --- CLI -------------------------------------------------------------------

def build_parser():
    parser = argparse.ArgumentParser(
        prog="booking_system.py",
        description="Meeting-room booking system (HKT, office hours %s-%s, "
                    "%d-minute slots)." % (hhmm(DAY_START), hhmm(DAY_END), GRID_MINUTES))
    # Global option goes BEFORE the subcommand: --data PATH <command> ...
    parser.add_argument("--data", metavar="PATH", default=None,
                        help="JSON data file (default: bookings.json next to script)")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    sub.add_parser("rooms", help="list rooms, capacity, active bookings"
                   ).set_defaults(func=cmd_rooms)

    p = sub.add_parser("availability", help="show free slots for a date")
    p.add_argument("--date", required=True, metavar="YYYY-MM-DD")
    p.add_argument("--room", metavar="NAME", help="limit to one room")
    p.set_defaults(func=cmd_availability)

    p = sub.add_parser("book", help="book a room")
    for flag, metavar in (("--room", "NAME"), ("--date", "YYYY-MM-DD"),
                          ("--start", "HH:MM"), ("--end", "HH:MM"),
                          ("--booker", "NAME")):
        p.add_argument(flag, required=True, metavar=metavar)
    p.add_argument("--title", metavar="TEXT", default="", help="meeting title")
    p.set_defaults(func=cmd_book)

    p = sub.add_parser("cancel", help="cancel a booking by id")
    p.add_argument("booking_id", metavar="BOOKING_ID")
    p.set_defaults(func=cmd_cancel)

    p = sub.add_parser("list", help="list bookings")
    p.add_argument("--date", metavar="YYYY-MM-DD")
    p.add_argument("--room", metavar="NAME")
    p.add_argument("--all", action="store_true",
                   help="include cancelled bookings (marked CANCELLED)")
    p.set_defaults(func=cmd_list)
    return parser


def main(argv=None):
    """Run the CLI. Returns the exit code (0 ok, 1 user error)."""
    parser = build_parser()
    args = parser.parse_args(argv)  # argparse exits with code 2 on bad usage
    if not getattr(args, "command", None):
        parser.print_help()
        return 1
    args.data_path = resolve_data_path(args.data)
    try:
        return args.func(load_store(args.data_path), args)
    except BookingError as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("ERROR: file problem: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
