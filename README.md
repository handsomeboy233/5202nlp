# Meeting Room Booking

A small local application that replaces the shared spreadsheet. It keeps every
booking in one SQLite file, refuses double bookings even when several people
book the same second, and keeps cancelled bookings in the history so records
never silently go stale.

All times are **Hong Kong time (UTC+8)**. Python 3.9+ and the standard library
only: nothing to install.

## Setup

```bash
cd <folder containing this README and the bookings/ directory>
python3 -m bookings init                 # creates bookings.sqlite3 with 3 rooms
```

### Where to keep the database (important)

Run the tool on **one host** (for example a small shared team machine or server),
with **one local directory** holding the database file, and let everyone either
log in to that host or run commands there remotely (`ssh`). All users then read
and write the same file, which is what prevents double bookings.

```bash
mkdir -p /srv/meeting-rooms
export BOOKING_DB=/srv/meeting-rooms/bookings.sqlite3
python3 -m bookings init                 # run once, from one machine
```

Add `--db /srv/meeting-rooms/bookings.sqlite3` to any command to be explicit.
`--db` wins over `BOOKING_DB`, which wins over `./bookings.sqlite3`.

**Do not put the database on a network filesystem** — not SMB/CIFS, not NFS, and
not a cloud-synced folder such as OneDrive, Dropbox or iCloud Drive. SQLite's
WAL journal mode (used here) requires all processes to be on the same host, and
file locking over network or sync tools is unreliable; keeping the file remote
that way re-introduces exactly the lost-update problems this tool removes. See
<https://www.sqlite.org/wal.html>.

### Backup

The database is one file plus its `-wal` and `-shm` side files; copy them as a
set, never the `.sqlite3` file alone, or use SQLite's online backup API (for
example `python3 -c "import sqlite3;s=sqlite3.connect('/srv/meeting-rooms/bookings.sqlite3');d=sqlite3.connect('/srv/meeting-rooms/backup.sqlite3');s.backup(d);d.close();s.close()"`).
The simplest consistent backup is taken **after all processes have closed** and
then copying `bookings.sqlite3` together with `bookings.sqlite3-wal` (if
present) and `bookings.sqlite3-shm` to the backup location.

## Daily use

### 1. Check what is free

```bash
python3 -m bookings avail --date 2025-07-01
python3 -m bookings avail --date 2025-07-01 --room Focus   # one room
python3 -m bookings avail                                  # today in HK
```

Each room lists its bookings (`#id`, time, who) and the **free windows** in
working hours 08:00–20:00. This is the answer to "is the boardroom free at 3?".
Rooms are also listed with `python3 -m bookings rooms`.

### 2. Book a slot

```bash
python3 -m bookings book --room Harbour --start "2025-07-01 14:00" \
        --minutes 60 --who Alice --title "Sprint sync"
```

`--room` accepts the room id (`2`) or its name (`harbour`, any case).
`--start` is `"YYYY-MM-DD HH:MM"` in HK time; `--minutes` is the length.
The tool prints the new booking id — note it, because you cancel by id.

If someone already holds an overlapping slot you get a refusal, not a second
booking:

```
error: SLOT CONFLICT: Harbour is already booked 14:00-15:00 by Bob. Overlaps requested 14:30-15:30.
```

**Adjacent slots are allowed.** 14:00–15:00 and 15:00–16:00 coexist, so back-to-
back meetings work; only real overlap is refused.

### 3. Cancel a booking

```bash
python3 -m bookings cancel --id 7 --who Alice
```

The slot becomes free again immediately, and the record is **not deleted**: it
is marked cancelled with who cancelled it and when. Cancelling twice, or
cancelling an id that does not exist, is refused with a clear message.

### 4. Review the record

```bash
python3 -m bookings history               # newest 50, live and cancelled
python3 -m bookings history --live-only   # current bookings only
```

```
ID  STATUS     ROOM   SLOT                    BOOKED BY  TITLE    CANCELLED BY @ TIME
2   LIVE       Focus  2025-07-01 10:00-10:30  Bob                 -
1   CANCELLED  Focus  2025-07-01 09:00-10:00  Alice      Standup  Alice @ 2025-06-30 17:12
```

## Why double bookings cannot happen

The database itself enforces it. A unique index covers `(room, slot start)`
for live bookings only, and each booking runs inside a single `BEGIN IMMEDIATE`
transaction, so two people submitting the same slot at the same moment cannot
both succeed — the slower one gets `SLOT CONFLICT`. This was verified with 16
simultaneous requests for one slot: exactly one booking was created, the other
15 received clean conflict messages. Because the unique index only covers
non-cancelled rows, cancelling frees the slot while history stays intact.

## Commands at a glance

| Command | Purpose |
| --- | --- |
| `init [--no-seed]` | create the database and the demo rooms |
| `rooms` | list room id, name, capacity |
| `avail [--date D] [--room R]` | bookings and free windows for a day |
| `book --room R --start "D HH:MM" --minutes N --who NAME [--title T]` | book a slot |
| `cancel --id N [--who NAME]` | cancel a booking, keep it in history |
| `history [--limit N] [--live-only]` | recent bookings, cancellations included |
| `dashboard [--port N] [--no-browser]` | serve the read-only usage dashboard locally |

Add `--db PATH` to any command to choose the database file. Errors go to stderr
with exit code 1 and never print a traceback, so the tool is safe to run from a
shortcut or a small script.

## Dashboard

```bash
python3 -m bookings dashboard              # prints http://127.0.0.1:8000/ and opens it
python3 -m bookings dashboard --port 8123  # pick the port; Ctrl-C stops it
```

A local, read-only page over the same database: bookings and cancellations per
day, booked time, utilisation per room, busiest weekday and busiest hour, plus
the metric definitions and a sortable room table. It binds to `127.0.0.1` only,
needs no network access, and never writes to the database. See
`dashboard_guide.md` for filters, options and the exact metric definitions.

## Files

```
bookings/__init__.py    public API (init_db, book, cancel, availability, history)
bookings/core.py        SQLite schema, atomic booking/cancel logic
bookings/cli.py         command-line interface
bookings/__main__.py    enables `python3 -m bookings`
bookings/dashboard.py   analytics behind the dashboard (metrics only)
bookings/server.py      local dashboard server (stdlib http.server)
bookings/page*.txt      the dashboard page: HTML/CSS and JS parts
```

The database file (`bookings.sqlite3` plus `-wal`/`-shm` side files) is created
at run time and is not part of the release; back it up as described above.
