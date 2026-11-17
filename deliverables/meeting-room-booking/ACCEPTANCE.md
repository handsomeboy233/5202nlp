# Meeting Room Booking — Technical Acceptance

Date: 2026-11-17. Source SHA-256: `c75eff0604f70505a8cf4956050cf852a6d07f193d4e1c69a41d12cb5b9d30fe`.

This is a runnable Task 1 MVP produced through the HKGAI-backed team. The coordinator supplied defect feedback and independently tested it. These are technical acceptance checks, not a blind benchmark score or a claim that all six mid-test tasks are complete.

| Check | Result |
| --- | --- |
| init_creates_db | PASS |
| add_room | PASS |
| first_booking | PASS |
| overlap_rejected | PASS |
| adjacent_allowed | PASS |
| cancellation_frees_slot | PASS |
| cancelled_history_retained | PASS |
| noncanonical_date_rejected | PASS |
| concurrent_double_booking_rejected | PASS |

The initial version failed database initialization, strict date validation and concurrent overlap checks. Targeted model-generated changes fixed all three defects. The HKGAI-backed team wrote the source incrementally; the coordinator supplied these targeted fixes. QA wrote the tests, but the coordinator rejected incorrect CLI/schema/availability assertions, and the final real-Docker QA run exited 0 with `ALL CORE CHECKS PASSED`. The release role was initialized but had no model turn in Task 1, so this is not a result from four independently contributing agents. Re-verification passed 9/9; the concurrency check synchronizes two overlap reads to expose a stale-check race and verifies that only one booking is confirmed.

Task 1 used 31 HKGAI requests (prompt 202,883; completion 28,284; total 231,167 tokens), including earlier diagnostics, truncations and rejected tests; this is cumulative usage, not an average or monetary cost. The six-task denominator is 6: only Task 1 is technically accepted (1/6), at the Task 1 checkpoint. Task 2 has since started in the same session; the remaining four tasks are not run. This is not an official grade.

## Reproduce in Docker

From this directory, with the official Python image cached:

```sh
docker run --rm --network none --read-only --tmpfs /tmp --user "$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1 --mount "type=bind,source=$PWD,target=/workspace,readonly" python:3.12-slim python /workspace/acceptance_check.py
```

The test script creates temporary databases under /tmp, leaves the supplied source unchanged, and exits nonzero if a check fails. The application itself uses a local SQLite database in the current directory; see README.md for normal usage.

## Recorded evidence

### init_creates_db

```json
{
  "args": [
    "init",
    "--seed"
  ],
  "exit": 0,
  "stdout": "Database ready: /tmp/booking-check-gbe0s1db/bookings.db\nSeeded 3 rooms and sample bookings for 2026-11-18\n",
  "stderr": ""
}
```

### add_room

```json
{
  "args": [
    "rooms",
    "add",
    "--name",
    "ReviewRoom",
    "--capacity",
    "4",
    "--location",
    "Test"
  ],
  "exit": 0,
  "stdout": "OK: added room ReviewRoom (capacity 4, Test)\n",
  "stderr": ""
}
```

### first_booking

```json
{
  "args": [
    "book",
    "--room",
    "ReviewRoom",
    "--date",
    "2026-11-18",
    "--start",
    "10:00",
    "--end",
    "11:00",
    "--by",
    "reviewer",
    "--title",
    "First"
  ],
  "exit": 0,
  "stdout": "OK: booked #3 ReviewRoom 2026-11-18 10:00-11:00 for reviewer (First)\n",
  "stderr": ""
}
```

### overlap_rejected

```json
{
  "args": [
    "book",
    "--room",
    "ReviewRoom",
    "--date",
    "2026-11-18",
    "--start",
    "10:30",
    "--end",
    "11:30",
    "--by",
    "reviewer",
    "--title",
    "Conflict"
  ],
  "exit": 1,
  "stdout": "ERROR: room 'ReviewRoom' is already booked 10:00-11:00 on 2026-11-18 by reviewer (First) [booking #3]; choose another slot\n",
  "stderr": ""
}
```

### adjacent_allowed

```json
{
  "args": [
    "book",
    "--room",
    "ReviewRoom",
    "--date",
    "2026-11-18",
    "--start",
    "11:00",
    "--end",
    "12:00",
    "--by",
    "reviewer",
    "--title",
    "Adjacent"
  ],
  "exit": 0,
  "stdout": "OK: booked #4 ReviewRoom 2026-11-18 11:00-12:00 for reviewer (Adjacent)\n",
  "stderr": ""
}
```

### cancellation_frees_slot

```json
[
  {
    "args": [
      "cancel",
      "--id",
      "3"
    ],
    "exit": 0,
    "stdout": "OK: cancelled #3 ReviewRoom 2026-11-18 10:00-11:00 (by reviewer)\n",
    "stderr": ""
  },
  {
    "args": [
      "availability",
      "--date",
      "2026-11-18",
      "--room",
      "ReviewRoom"
    ],
    "exit": 0,
    "stdout": "Availability for 2026-11-18 (working hours 08:00-20:00)\n  ReviewRoom (cap 4   Test    ): 08:00-11:00, 12:00-20:00\n",
    "stderr": ""
  }
]
```

### cancelled_history_retained

```json
{
  "args": [
    "bookings",
    "list",
    "--all"
  ],
  "exit": 0,
  "stdout": "Bookings (all)\n  #1   Aurora     2026-11-18 09:00-10:00  alice    Standup  [confirmed]\n  #3   ReviewRoom 2026-11-18 10:00-11:00  reviewer First  [cancelled]\n  #4   ReviewRoom 2026-11-18 11:00-12:00  reviewer Adjacent  [confirmed]\n  #2   Bay        2026-11-18 14:00-15:00  bob      Design review  [confirmed]\n",
  "stderr": ""
}
```

### noncanonical_date_rejected

```json
{
  "args": [
    "book",
    "--room",
    "ReviewRoom",
    "--date",
    "2026-1-02",
    "--start",
    "10:00",
    "--end",
    "11:00",
    "--by",
    "reviewer",
    "--title",
    "Noncanonical"
  ],
  "exit": 1,
  "stdout": "ERROR: invalid date '2026-1-02' (expected YYYY-MM-DD)\n",
  "stderr": ""
}
```

### concurrent_double_booking_rejected

```json
{
  "confirmed": 1,
  "outcomes": [
    "success",
    "rejected"
  ],
  "method": "synchronize overlap checks to expose stale-check race"
}
```
