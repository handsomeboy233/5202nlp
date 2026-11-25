"""Command-line interface for the meeting room booking system.

Usage:
    python3 -m bookings <subcommand> [options]
    python3 -m bookings.cli <subcommand> [options]

All times are Hong Kong time. The database path comes from --db, else the
BOOKING_DB environment variable, else the default file bookings.sqlite3.
Standard library only.
"""

import argparse
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

from . import (
    BookingError,
    DEFAULT_DB,
    availability,
    book,
    cancel,
    fmt_ts,
    history,
    init_db,
    list_rooms,
    parse_dt,
)

HKT = timezone(timedelta(hours=8))


def today_hkt() -> str:
    return datetime.now(HKT).strftime("%Y-%m-%d")


def db_arg(args) -> str:
    return getattr(args, "db", None) or DEFAULT_DB


def norm_day(text: str) -> str:
    """Validate/normalise a YYYY-MM-DD date string."""
    try:
        return datetime.strptime((text or "").strip(), "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise BookingError(f"Invalid date {text!r}; expected YYYY-MM-DD") from None


def room_label(db_path: str, ref: str) -> str:
    """Canonical room name for a room id or (case-insensitive) name."""
    key = (ref or "").strip().lower()
    for r in list_rooms(db_path):
        if key in (str(r["id"]), r["name"].lower()):
            return r["name"]
    return ref


def table(rows, headers):
    """Render aligned columns; plain ASCII, readable in a narrow terminal."""
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(str(cell)))
    fmt = "  ".join("{:<%d}" % w for w in widths)
    lines = [fmt.format(*headers).rstrip(), "-" * len(fmt.format(*headers))]
    lines += [fmt.format(*[str(c) for c in row]).rstrip() for row in rows]
    return "\n".join(lines)


# ------------------------------------------------------------------ commands
def cmd_init(args) -> int:
    path = db_arg(args)
    init_db(path, seed=not args.no_seed)
    names = [r["name"] for r in list_rooms(path)]
    print(f"Initialised database: {path}")
    print(f"Rooms available ({len(names)}): " + (", ".join(names) or "none"))
    return 0


def cmd_rooms(args) -> int:
    rooms = list_rooms(db_arg(args))
    if not rooms:
        print("No rooms yet. Run: python3 -m bookings init")
        return 0
    print(table([[r["id"], r["name"], r["capacity"]] for r in rooms],
                ["ID", "NAME", "CAPACITY"]))
    return 0


def cmd_avail(args) -> int:
    day = norm_day(args.date or today_hkt())
    rooms = availability(db_arg(args), day, args.room)
    if not rooms:
        print(f"No rooms to show for {day}.")
        return 0
    print(f"Availability {day} (Hong Kong time, working hours 08:00-20:00)")
    for r in rooms:
        print()
        print(f"[{r['room_id']}] {r['room']}  (capacity {r['capacity']})")
        if r["bookings"]:
            print("  Booked:")
            for start, end, booker, bid in r["bookings"]:
                print(f"    #{bid:<4} {fmt_ts(start)[11:]}-{fmt_ts(end)[11:]}  {booker}")
        else:
            print("  Booked: none")
        free = ", ".join(f"{a}-{b}" for a, b in r["free"]) or "none"
        print(f"  Free:   {free}")
    return 0


def cmd_book(args) -> int:
    path = db_arg(args)
    if args.minutes <= 0:
        raise BookingError("--minutes must be a positive number of minutes")
    if not (args.who or "").strip():
        raise BookingError("--who (booker name) must not be empty")
    bid = book(path, args.room, args.start, args.minutes, args.who, args.title)
    start = parse_dt(args.start)
    end_hhmm = fmt_ts(int(start.timestamp()) + args.minutes * 60)[11:]
    print(f"Booked id={bid}  {room_label(path, args.room)}  "
          f"{start.strftime('%Y-%m-%d %H:%M')}-{end_hhmm}  for {args.who.strip()}")
    print(f"Keep the id: cancel with  python3 -m bookings cancel --id {bid}")
    return 0


def cmd_cancel(args) -> int:
    info = cancel(db_arg(args), args.id, args.who or "")
    print(f"Cancelled booking id={info['id']}")
    print(f"  Room:      {info['room_name']}")
    print(f"  Slot:      {fmt_ts(info['slot_start'])} - {fmt_ts(info['slot_end'])[11:]}")
    print(f"  Booked by: {info['booker']}")
    if info.get("title"):
        print(f"  Title:     {info['title']}")
    print(f"  Cancelled: {info['cancelled_at'].replace('T', ' ')} by {info['cancelled_by']}")
    print("  The slot is free again; the cancellation is kept in history.")
    return 0


def cmd_history(args) -> int:
    if args.limit <= 0:
        raise BookingError("--limit must be a positive number")
    rows = history(db_arg(args), include_cancelled=not args.live_only, limit=args.limit)
    if not rows:
        print("No bookings recorded yet.")
        return 0
    out = []
    for r in rows:
        audit = "-"
        if r["cancelled_at"]:
            audit = (f"{r['cancelled_by'] or '-'} @ "
                     f"{r['cancelled_at'][:16].replace('T', ' ')}")
        out.append([r["id"], "CANCELLED" if r["cancelled_at"] else "LIVE",
                    r["room_name"],
                    f"{fmt_ts(r['slot_start'])}-{fmt_ts(r['slot_end'])[11:]}",
                    r["booker"], r["title"] or "", audit])
    print(table(out, ["ID", "STATUS", "ROOM", "SLOT", "BOOKED BY", "TITLE",
                      "CANCELLED BY @ TIME"]))
    return 0


def cmd_dashboard(args) -> int:
    """Start the local read-only dashboard server (imported lazily)."""
    from . import server
    return server._serve(db_arg(args), args.port, not args.no_browser)


# ------------------------------------------------------------------- parsing
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bookings",
        description="Meeting room booking (Hong Kong time, SQLite backed).",
    )
    sub = p.add_subparsers(dest="command", metavar="<subcommand>")

    def add(name, func, help_text):
        sp = sub.add_parser(name, help=help_text, description=help_text)
        sp.set_defaults(func=func)
        sp.add_argument("--db", help="database file "
                                     "(default: $BOOKING_DB or %s)" % DEFAULT_DB)
        return sp

    sp = add("init", cmd_init, "create the database and seed demo rooms")
    sp.add_argument("--no-seed", action="store_true",
                    help="do not add the demo rooms")

    add("rooms", cmd_rooms, "list rooms")

    sp = add("avail", cmd_avail, "show bookings and free windows for a day")
    sp.add_argument("--date", help="day, YYYY-MM-DD (default: today in HK)")
    sp.add_argument("--room", help="only this room (id or name)")

    sp = add("book", cmd_book, "book a room slot")
    sp.add_argument("--room", required=True, help="room id or name")
    sp.add_argument("--start", required=True, help='start "YYYY-MM-DD HH:MM"')
    sp.add_argument("--minutes", type=int, required=True, help="duration in minutes")
    sp.add_argument("--who", required=True, help="booker name")
    sp.add_argument("--title", default="", help="optional meeting title")

    sp = add("cancel", cmd_cancel, "cancel a booking by id (kept in history)")
    sp.add_argument("--id", type=int, required=True, help="booking id")
    sp.add_argument("--who", default="", help="who cancels (default: booker)")

    sp = add("history", cmd_history, "recent bookings including cancellations")
    sp.add_argument("--limit", type=int, default=50, help="max rows (default 50)")
    sp.add_argument("--live-only", action="store_true",
                    help="hide cancelled bookings")

    sp = add("dashboard", cmd_dashboard, "serve the room-usage dashboard locally")
    sp.add_argument("--port", type=int, default=8000,
                    help="port (default 8000; tries 8001-8010 if busy)")
    sp.add_argument("--no-browser", action="store_true",
                    help="do not open a browser window")
    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except BookingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("aborted", file=sys.stderr)
        return 130
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc).lower():
            print("error: database is not initialised yet; "
                  "run: python3 -m bookings init", file=sys.stderr)
        else:
            print(f"error: database problem: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
