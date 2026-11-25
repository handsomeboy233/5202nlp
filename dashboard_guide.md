# Meeting Room Dashboard — Usage Guide

A local, offline dashboard for the room manager. It reads the same SQLite
booking records as the CLI, so nothing needs exporting or syncing.

> **Not yet browser-verified by the developer.** Your Chromium run is the first
> visual check of this page.

## Start and stop

```
python3 -m bookings dashboard
python3 -m bookings dashboard --port 8123
```

It prints `Dashboard: http://127.0.0.1:<port>/` and opens your browser.
Stop it with Ctrl-C.

| Option | Meaning |
| --- | --- |
| `--port N` | Preferred port (default 8000; tries 8000–8010 if busy) |
| `--no-browser` | Do not open a browser automatically |
| `--db PATH` | Use a specific SQLite database file |

`BOOKINGS_NO_BROWSER=1` suppresses browser opening. The server binds to
`127.0.0.1` only, so it is **local only**.

## Using the page

Pick a start and end date and press **Apply**, or use the **Last 7 / 28 / 90
days** presets. The default is the last 28 days including today, Hong Kong time
(UTC+8). Toggle rooms with the checkboxes or **All rooms**. Ranges over 731
days are refused. Charts show bookings per room, per day (by ISO week above 62
days), busiest weekday and busiest time. The room table sorts; the cancellations
table lists the 25 most recent.

## Metric definitions

- **Bookings** — non-cancelled bookings starting in the range.
- **Cancel rate** — cancelled ÷ (bookings + cancelled). Cancelled bookings stay
  in history but never count as booked time.
- **Booked time** — clipped to the 08:00–20:00 working window.
- **Capacity** — 720 minutes × days × rooms selected.
- **Utilisation** — booked ÷ capacity: **underused < 25%**, **balanced 25–60%**,
  **heavily used > 60%**.
- **Busiest day / time** — weekday and working hour with the most booked
  minutes, split across the hours each booking touches: 10:00–11:30 adds 60 min
  to 10:00 and 30 min to 11:00, so hourly totals equal booked time.

Use the bands to spot rooms worth reallocating.

## For reference

The page fetches `GET /api/summary?start=YYYY-MM-DD&end=YYYY-MM-DD&room=NAME`
(repeatable `room`); `GET /health` returns `{"ok":true}`.
