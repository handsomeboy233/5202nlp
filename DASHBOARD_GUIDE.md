# Room Booking Dashboard — Usage Guide

An interactive, local-only view of the booking records, for whoever manages the
rooms. It reads the same `bookings.json` the booking CLI writes — it never
changes a booking.

## Start it

```
python3 dashboard.py                      # reads bookings.json next to the scripts
python3 dashboard.py --data team.json --port 8765
```

Then open <http://127.0.0.1:8765/> in a browser. It listens on `127.0.0.1`
only (this machine), needs no login and no internet, and uses only the Python
standard library — nothing to install.

Stop it with `Ctrl+C`.

## Use it

1. **Pick a date range** with the two date fields, or use a quick button
   (*Last 7 days*, *Last 30 days*, *This month*, *All records*).
2. **Optionally filter to one room** with the room dropdown.
3. Charts and numbers update immediately — no page reload.

## What you see

- **Summary cards** — confirmed bookings, total reserved time, cancellation
  rate, and the busiest weekday in the selected range.
- **Bookings per room** — bar chart of how often each room is booked.
- **Utilisation per room** — reserved time as a share of available office hours
  (09:00–18:00) in the range. Rooms above ~70% are shown as heavily used and
  below ~30% as underused, with a legend, so you can judge reallocation.
- **Busiest days** — per-weekday counts plus the peak dates.
- **Busiest times** — bookings by starting hour, 09:00 through 17:00.
- **Insights** — a short generated sentence comparing the most and least used
  rooms, based on the current filter.

## How the numbers are counted

- Only bookings whose date falls **inside the selected range** (inclusive).
- **Confirmed** bookings drive "bookings", "reserved time" and utilisation.
- **Cancelled** bookings never occupy a room: they count only towards the
  cancellation rate and the cancelled column. They are still in the records as
  the audit trail.
- Reserved time comes from each booking's start and end times (a 10:00–11:00
  booking is 60 minutes). Times are Hong Kong time (UTC+8).

## Reading it well

A room with a low booking count but high utilisation is used for long meetings;
a high count with low utilisation means lots of short ones. Compare counts and
utilisation together before moving a team, and check the busiest day/time peaks
for clashes.

## Troubleshooting

- **Blank page or no charts** — the range has no records; widen the dates and
  press *All records*.
- **Numbers look stale** — the dashboard re-reads the JSON on every request.
  If a colleague booked from another machine, copy the updated `bookings.json`
  across first; there is no live sync between machines.
- **Port already in use** — choose another: `python3 dashboard.py --port 8770`.
- **`ERROR: ...` in the terminal** — a bad `--data` path or malformed JSON; the
  dashboard never overwrites the store, so your records are safe.

## Limits

Read-only prototype: no logins, no editing, no scheduled reports or exports, and
no automatic refresh in an open tab. It reflects one shared JSON file at a time.
