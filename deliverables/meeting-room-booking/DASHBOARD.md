# Room usage dashboard

Reads the SAME booking records as the booking system (no separate store, no
extra dependencies). Put `dashboard.py` next to `meeting_room_booking.py` and
run it from that directory.

## Run

- Interactive web dashboard (recommended):
  `python3 dashboard.py --serve` then open http://127.0.0.1:8000/
  Pick a date range in the form and press Update. Listens on 127.0.0.1 only.
  Optional: `--port 8080`. Invalid dates or a reversed range return HTTP 400
  with a readable error page; valid ranges return 200.
- One-off text report:
  `python3 dashboard.py --from 2030-06-01 --to 2030-06-30`

## What it shows

- Per-room: number of bookings, total reserved time, utilisation %, cancelled
  count. Bar charts for bookings per room.
- Busiest days: number of confirmed bookings per day.
- Busiest hours: reserved MINUTES per clock hour (a 08:00-10:00 booking adds
  60 min to hour 08 and 60 min to hour 09), not just start counts.
- Cancellations: total cancelled bookings and the cancellation rate.
- Summary with busiest/quietest room and a short allocation hint.

## Metric conventions

- Usage uses status = confirmed only. Cancelled bookings add no reserved time.
- Cancellation rate = cancelled / (confirmed + cancelled) in the range, shown
  as 0.0% with zero counts when the range is empty.
- Per-room utilisation denominator = 720 min (08:00-20:00) x days in range.
- Overall utilisation denominator = 720 min x days x number of rooms.
- Empty ranges are shown honestly as 0 / "--".

## Limits

- Working hours are assumed 08:00-20:00 (720 min/day); adjust DAY_START/DAY_END
  in the booking module if that changes.
- Single local user, no accounts or deployment; charts are HTML/CSS bars
  (standard library only).
- Busiest-hour split is per clock hour, not per half hour.
