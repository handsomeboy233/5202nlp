# Meeting Room Booking System

A self-contained meeting room booking CLI in a single Python 3 file
(`meeting_room_booking.py`). No third-party packages, no network — standard
library only. Data is stored in a local SQLite file `bookings.db`, created
automatically on first run.

It replaces the shared spreadsheet and fixes its two known problems:
* **Double bookings** — an overlap check on *confirmed* bookings in the same room
  rejects clashes with a clear message. Intervals are half-open `[start, end)`,
  so back-to-back bookings (10:00-11:00 then 11:00-12:00) are allowed.
* **Stale records after cancellation** — `cancel` never deletes; it flips the
  record to `status='cancelled'`, so the freed slot reappears immediately in
  `availability` and the booking history stays auditable.

## Rules enforced
* Working hours 08:00–20:00.
* Times must be on the hour or half hour; `end` must be after `start`.
* Dates must be strict `YYYY-MM-DD` (e.g. `2026-1-02` is rejected, so date
  aliases cannot bypass the conflict check).
* Bad input prints one clear `ERROR: ...` line and exits non-zero.

## Getting started

```bash
# 1. Create the database (add --seed for 3 sample rooms + 2 sample bookings)
python3 meeting_room_booking.py init --seed

# 2. List rooms
python3 meeting_room_booking.py rooms list
# Add only if Aurora does not exist already (init --seed creates it):
# python3 meeting_room_booking.py rooms add --name Aurora --capacity 8 --location HQ-1F

# 3. Check availability for a date (optionally one room)
python3 meeting_room_booking.py availability --date 2026-01-02
python3 meeting_room_booking.py availability --date 2026-01-02 --room Aurora

# 4. Book a slot
python3 meeting_room_booking.py book --room Aurora --date 2026-01-02 \
    --start 10:00 --end 11:00 --by alice --title Standup

# 5. Cancel a booking by id (frees the slot immediately)
python3 meeting_room_booking.py cancel --id 3 --by alice

# 6. List bookings (confirmed by default; --all includes cancelled history)
python3 meeting_room_booking.py bookings list
python3 meeting_room_booking.py bookings list --date 2026-01-02 --room Aurora --all

# 7. Find rooms with a free slot of at least N minutes
python3 meeting_room_booking.py find --date 2026-01-02 --duration 60
```

Every subcommand supports `--help`.

## Usage example

```
$ python3 meeting_room_booking.py book --room Aurora --date 2026-01-02 \
      --start 10:00 --end 11:00 --by alice --title Standup
OK: booked #3 Aurora 2026-01-02 10:00-11:00 for alice (Standup)

$ python3 meeting_room_booking.py book --room Aurora --date 2026-01-02 \
      --start 10:30 --end 11:30 --by bob --title Clash
ERROR: room 'Aurora' is already booked 10:00-11:00 on 2026-01-02 by alice
(Standup) [booking #3]; choose another slot

$ python3 meeting_room_booking.py cancel --id 3
OK: cancelled #3 Aurora 2026-01-02 10:00-11:00 (by alice)
```

## Limits (v1)
* Local, single-machine, single-file database. Not for concurrent multi-user
  network access; concurrent writers are serialized by a `BEGIN IMMEDIATE`
  transaction, but the tool is intended for one shared workstation/checkout.
* No logins — `--by` is free text, so identity is not verified.
* No recurring bookings, no multi-day events, one implicit timezone.
* Times are on a 30-minute grid within 08:00–20:00.

## Usage dashboard (Task 2)

Use the same directory/database with `python3 dashboard.py --serve`, then open
`http://127.0.0.1:8000/`. See [dashboard usage](DASHBOARD.md) and
[technical acceptance](DASHBOARD_ACCEPTANCE.md).
