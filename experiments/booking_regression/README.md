# Booking regressions after the mid-test

These maintenance checks use the frozen second release at commit `1818255cd`.
The corrections were prepared after review. The live agent never reads these
files or receives solutions from this directory. The tests do not change
historical team scores. No credentials or live model calls are required.

## Rebuild a separate copy

Use a local copy of that release containing the 12 files listed in
[the SHA-256 manifest](digests.json). Keep the original folder untouched.
Python 3.12 and Git are required. Run these commands from this directory with
`release` set to the source folder. Choose a fresh output folder.

```sh
python3 repair.py "$release" ./corrected
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/corrected" python3 check.py >sample.json
python3 browser.py <sample.json
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/corrected" python3 qa_contract.py
```

The browser check needs `chromium` on PATH. It drives clicks against a
temporary file with synthetic API replies. The separate HTTP test starts a
loopback server on an ephemeral port. The SQLite tests use temporary storage.
Run the race tests on a machine with capacity for 20 child processes.

## Scope

- Dashboard dates use Hong Kong time. Counts use the start day. Totals split
  at midnight. Working-hour utilisation excludes time before 08:00 or after
  20:00. Cancelled rows contribute zero time. A Tuesday-only query can show
  occupied time even when no reservation starts that day.
- The room picker keeps the whole catalogue. Late responses cannot replace a
  newer selection. Cancellations sort by cancellation time and then by ID,
  both descending. The table displays the latest 25.
- The 41-case QA suite is an adaptation of the original team's script, whose
  SHA-256 was `8bc8ed8bfe3392eadabb20c46ef39dfe7188aa572ed7ca775f1efcf3d9adbcfa`.
  The original run had 12 passes, two failed assertions and 27 errors.
  The revised suite selects real room names, reads per-room lists, passes a
  connection to get_booking and checks epoch times and room IDs in SQLite.
  It checks both history modes, valid ISO input, continuous free intervals,
  a true overlapping end and separate dates for duration tests. Concurrent
  losers must report a slot conflict. Other exceptions fail the test.

The QA suite is derived from the release interface. Preserve the original
results separately when reporting the team's initial work.
