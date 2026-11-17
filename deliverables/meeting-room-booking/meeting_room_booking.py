#!/usr/bin/env python3
"""meeting_room_booking.py - a tiny self-contained meeting room booking CLI.

Single-file, stdlib-only (sqlite3 / argparse / datetime / sys). It stores data
in a local SQLite file (bookings.db) and fixes two spreadsheet problems:
  * double bookings  -> overlapping confirmed bookings in one room are rejected
  * stale records    -> cancel flips status to 'cancelled' (no hard delete), so
                        the freed slot immediately shows up as available and the
                        booking history stays auditable.

Usage examples:
  python3 meeting_room_booking.py init --seed
  python3 meeting_room_booking.py availability --date 2026-01-02
  python3 meeting_room_booking.py book --room Aurora --date 2026-01-02 \
        --start 10:00 --end 11:00 --by alice --title Standup
  python3 meeting_room_booking.py cancel --id 3 --by alice
"""

import argparse
import os
import sqlite3
import sys
from datetime import date as _date, datetime, timedelta

DB_PATH = "bookings.db"
DAY_START = 8 * 60      # 08:00 in minutes
DAY_END = 20 * 60       # 20:00 in minutes
SLOT = 30               # granularity in minutes


def connect():
    """Open the DB, creating the schema on first run."""
    con = sqlite3.connect(DB_PATH)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS rooms(
            id INTEGER PRIMARY KEY,
            name TEXT UNIQUE,
            capacity INT,
            location TEXT
        );
        CREATE TABLE IF NOT EXISTS bookings(
            id INTEGER PRIMARY KEY,
            room_id INT,
            date TEXT,
            start TEXT,
            end TEXT,
            booker TEXT,
            title TEXT,
            status TEXT DEFAULT 'confirmed'
        );
        """
    )
    return con


def parse_date(s):
    try:
        d = datetime.strptime(s, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None
    if d.isoformat() != s:        # reject aliases like 2026-1-02
        return None
    return d


def parse_time(s):
    """'HH:MM' -> minutes since midnight; None if malformed."""
    try:
        hh, mm = s.split(":")
        h, m = int(hh), int(mm)
    except (ValueError, AttributeError):
        return None
    if len(hh) != 2 or len(mm) != 2:
        return None
    if not (0 <= h <= 23 and 0 <= m <= 59):
        return None
    return h * 60 + m


def fmt_time(mins):
    return "%02d:%02d" % (mins // 60, mins % 60)


def die(msg):
    """Print a one-line error and exit non-zero."""
    print("ERROR: " + msg)
    sys.exit(1)


def validate_slot(start, end):
    """Validate a start/end pair. Returns (start_min, end_min) or dies."""
    s = parse_time(start)
    e = parse_time(end)
    if s is None:
        die("invalid start time '%s' (expected HH:MM)" % start)
    if e is None:
        die("invalid end time '%s' (expected HH:MM)" % end)
    if s % SLOT != 0 or e % SLOT != 0:
        die("times must be on the hour or half hour (got %s-%s)" % (start, end))
    if s < DAY_START or e > DAY_END:
        die("times must be within working hours 08:00-20:00 (got %s-%s)"
            % (start, end))
    if e <= s:
        die("end time must be after start time (got %s-%s)" % (start, end))
    return s, e


def get_room(con, name):
    row = con.execute("SELECT id, name, capacity, location FROM rooms "
                      "WHERE name = ?", (name,)).fetchone()
    if not row:
        die("no such room '%s' (use 'rooms list')" % name)
    return row


def overlapping(con, room_id, d, s, e):
    """Return the first confirmed booking clashing with [s,e), or None.

    Intervals are half-open: back-to-back bookings are allowed.
    """
    rows = con.execute(
        "SELECT id, start, end, booker, title FROM bookings "
        "WHERE room_id = ? AND date = ? AND status = 'confirmed'",
        (room_id, d)).fetchall()
    for bid, bs, be, by, title in rows:
        b_s, b_e = parse_time(bs), parse_time(be)
        if s < b_e and b_s < e:      # half-open overlap test
            return (bid, bs, be, by, title)
    return None


def cmd_book(con, a):
    if parse_date(a.date) is None:
        die("invalid date '%s' (expected YYYY-MM-DD)" % a.date)
    s, e = validate_slot(a.start, a.end)
    con.execute("BEGIN IMMEDIATE")        # serialize concurrent bookers
    try:
        room = get_room(con, a.room)
        clash = overlapping(con, room[0], a.date, s, e)
        if clash:
            bid, bs, be, by, title = clash
            con.rollback()
            die("room '%s' is already booked %s-%s on %s by %s (%s) "
                "[booking #%d]; choose another slot"
                % (a.room, bs, be, a.date, by, title or "-", bid))
        cur = con.execute(
            "INSERT INTO bookings(room_id, date, start, end, booker, title, status)"
            " VALUES(?,?,?,?,?,?, 'confirmed')",
            (room[0], a.date, a.start, a.end, a.by, a.title))
        con.commit()
    except SystemExit:
        raise
    except Exception:
        con.rollback()
        raise
    print("OK: booked #%d %s %s %s-%s for %s (%s)"
          % (cur.lastrowid, a.room, a.date, a.start, a.end, a.by, a.title))


def cmd_cancel(con, a):
    row = con.execute("SELECT id, room_id, date, start, end, booker, status "
                      "FROM bookings WHERE id = ?", (a.id,)).fetchone()
    if not row:
        die("no booking with id %d" % a.id)
    bid, room_id, d, st, en, by, status = row
    rname = con.execute("SELECT name FROM rooms WHERE id = ?",
                        (room_id,)).fetchone()[0]
    if status == "cancelled":
        die("booking #%d is already cancelled" % bid)
    con.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (bid,))
    con.commit()
    print("OK: cancelled #%d %s %s %s-%s (by %s)%s"
          % (bid, rname, d, st, en, by, "" if not a.by else " [cancelled by %s]" % a.by))


def free_slots(confirmed, s, e):
    """Given confirmed booking intervals and a wanted window, return free
    half-open [gap_start, gap_end) list in minutes."""
    free = []
    cur = s
    for b_s, b_e in sorted(confirmed):
        if b_s > cur:
            free.append((cur, min(b_s, e)))
        cur = max(cur, b_e)
    if cur < e:
        free.append((cur, e))
    return [(a, b) for a, b in free if b > a]


def room_day_confirmed(con, room_id, d):
    rows = con.execute(
        "SELECT start, end FROM bookings "
        "WHERE room_id = ? AND date = ? AND status = 'confirmed'",
        (room_id, d)).fetchall()
    return [(parse_time(a), parse_time(b)) for a, b in rows]


def cmd_availability(con, a):
    if parse_date(a.date) is None:
        die("invalid date '%s' (expected YYYY-MM-DD)" % a.date)
    if a.room:
        rooms = [get_room(con, a.room)]
    else:
        rooms = con.execute("SELECT id, name, capacity, location FROM rooms "
                            "ORDER BY name").fetchall()
    if not rooms:
        print("No rooms defined yet. Run: init --seed  or  rooms add ...")
        return
    print("Availability for %s (working hours 08:00-20:00)" % a.date)
    for rid, name, cap, loc in rooms:
        conf = room_day_confirmed(con, rid, a.date)
        gaps = free_slots(conf, DAY_START, DAY_END)
        spans = ", ".join("%s-%s" % (fmt_time(s), fmt_time(e)) for s, e in gaps)
        print("  %-10s (cap %-3s %-8s): %s" % (name, cap, loc, spans or "none"))


def cmd_rooms_add(con, a):
    try:
        cap = int(a.capacity)
    except ValueError:
        die("capacity must be an integer (got '%s')" % a.capacity)
    if cap <= 0:
        die("capacity must be positive (got %d)" % cap)
    if con.execute("SELECT 1 FROM rooms WHERE name = ?", (a.name,)).fetchone():
        die("room '%s' already exists" % a.name)
    con.execute("INSERT INTO rooms(name, capacity, location) VALUES(?,?,?)",
                (a.name, cap, a.location))
    con.commit()
    print("OK: added room %s (capacity %d, %s)" % (a.name, cap, a.location))


def cmd_rooms_list(con, a):
    rows = con.execute("SELECT id, name, capacity, location FROM rooms "
                       "ORDER BY name").fetchall()
    if not rows:
        print("No rooms defined yet. Run: init --seed  or  rooms add ...")
        return
    print("Rooms (%d)" % len(rows))
    for rid, name, cap, loc in rows:
        print("  #%-3d %-12s capacity %-3s %s" % (rid, name, cap, loc))


def cmd_bookings_list(con, a):
    where, params = [], []
    if a.date:
        if parse_date(a.date) is None:
            die("invalid date '%s'" % a.date)
        where.append("b.date = ?")
        params.append(a.date)
    if a.room:
        room = get_room(con, a.room)
        where.append("b.room_id = ?")
        params.append(room[0])
    if not a.all:
        where.append("b.status = 'confirmed'")
    q = ("SELECT b.id, r.name, b.date, b.start, b.end, b.booker, b.title, b.status"
         " FROM bookings b JOIN rooms r ON r.id = b.room_id")
    if where:
        q += " WHERE " + " AND ".join(where)
    q += " ORDER BY b.date, b.start, r.name"
    rows = con.execute(q, params).fetchall()
    scope = "all" if a.all else "confirmed only"
    print("Bookings (%s)%s%s" % (scope,
          "" if not a.date else " on " + a.date,
          "" if not a.room else " room " + a.room))
    if not rows:
        print("  (none)")
        return
    for bid, name, d, st, en, by, title, stt in rows:
        print("  #%-3d %-10s %s %s-%s  %-8s %s  [%s]"
              % (bid, name, d, st, en, by, title or "-", stt))


def cmd_init(con, a):
    print("Database ready: %s" % os.path.abspath(DB_PATH))
    if not a.seed:
        return
    seed = [("Aurora", 8, "HQ-1F"), ("Bay", 4, "HQ-2F"), ("Cove", 12, "HQ-3F")]
    for name, cap, loc in seed:
        if not con.execute("SELECT 1 FROM rooms WHERE name = ?",
                           (name,)).fetchone():
            con.execute("INSERT INTO rooms(name, capacity, location) VALUES(?,?,?)",
                        (name, cap, loc))
    amb = {
        "Aurora": ("09:00", "10:00", "alice", "Standup"),
        "Bay": ("14:00", "15:00", "bob", "Design review"),
    }
    tomorrow = (_date.today() + timedelta(days=1)).isoformat()
    for name, (st, en, by, title) in amb.items():
        rid = con.execute("SELECT id FROM rooms WHERE name = ?", (name,)).fetchone()[0]
        s, e = parse_time(st), parse_time(en)
        if not overlapping(con, rid, tomorrow, s, e):
            con.execute(
                "INSERT INTO bookings(room_id, date, start, end, booker, title, status)"
                " VALUES(?,?,?,?,?,?, 'confirmed')",
                (rid, tomorrow, st, en, by, title))
    con.commit()
    print("Seeded 3 rooms and sample bookings for %s" % tomorrow)


def cmd_find(con, a):
    if parse_date(a.date) is None:
        die("invalid date '%s'" % a.date)
    try:
        dur = int(a.duration)
    except ValueError:
        die("duration must be an integer number of minutes")
    if dur <= 0 or dur % SLOT != 0:
        die("duration must be a positive multiple of %d minutes" % SLOT)
    rooms = con.execute("SELECT id, name, capacity, location FROM rooms "
                        "ORDER BY name").fetchall()
    if not rooms:
        print("No rooms defined yet. Run: init --seed  or  rooms add ...")
        return
    print("Rooms with >= %d free minutes on %s" % (dur, a.date))
    found = False
    for rid, name, cap, loc in rooms:
        gaps = free_slots(room_day_confirmed(con, rid, a.date), DAY_START, DAY_END)
        fits = [(s, e) for s, e in gaps if e - s >= dur]
        if fits:
            found = True
            spans = ", ".join("%s-%s (%dm)" % (fmt_time(s), fmt_time(e), e - s)
                              for s, e in fits)
            print("  %-10s (cap %-3s): %s" % (name, cap, spans))
    if not found:
        print("  (no room can fit %d minutes on %s)" % (dur, a.date))


def build_parser():
    p = argparse.ArgumentParser(prog="meeting_room_booking.py",
        description="Meeting room booking CLI (SQLite, stdlib only).")
    sub = p.add_subparsers(dest="cmd")

    sp = sub.add_parser("init", help="create the database (optional --seed)")
    sp.add_argument("--seed", action="store_true", help="add sample data")
    sp.set_defaults(func=cmd_init)

    rp = sub.add_parser("rooms", help="manage rooms")
    rsub = rp.add_subparsers(dest="sub")
    ra = rsub.add_parser("add", help="add a room")
    ra.add_argument("--name", required=True); ra.add_argument("--capacity", required=True)
    ra.add_argument("--location", required=True); ra.set_defaults(func=cmd_rooms_add)
    rl = rsub.add_parser("list", help="list rooms"); rl.set_defaults(func=cmd_rooms_list)

    ap = sub.add_parser("availability", help="show free slots for a date")
    ap.add_argument("--date", required=True); ap.add_argument("--room")
    ap.set_defaults(func=cmd_availability)

    bp = sub.add_parser("book", help="book a slot")
    for opt in ("--room", "--date", "--start", "--end", "--by", "--title"):
        bp.add_argument(opt, required=True)
    bp.set_defaults(func=cmd_book)

    cp = sub.add_parser("cancel", help="cancel a booking by id")
    cp.add_argument("--id", type=int, required=True)
    cp.add_argument("--by", default="")
    cp.set_defaults(func=cmd_cancel)

    lp = sub.add_parser("bookings", help="list bookings")
    lsub = lp.add_subparsers(dest="sub")
    ll = lsub.add_parser("list", help="list bookings")
    ll.add_argument("--date"); ll.add_argument("--room")
    ll.add_argument("--all", action="store_true")
    ll.set_defaults(func=cmd_bookings_list)

    fp = sub.add_parser("find", help="find rooms fitting a duration")
    fp.add_argument("--date", required=True); fp.add_argument("--duration", required=True)
    fp.set_defaults(func=cmd_find)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not getattr(args, "func", None):
        build_parser().print_help()
        return 0
    con = connect()
    try:
        args.func(con, args)
    finally:
        con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
