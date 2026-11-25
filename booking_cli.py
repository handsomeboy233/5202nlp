#!/usr/bin/env python3
"""Locked CLI entry point for the meeting-room booking system.

WHY THIS FILE EXISTS
--------------------
`booking_system.py` reads the JSON store, checks for clashes and then writes.
Writes are atomic, but without a lock two people running `book` at the same
moment could both pass the overlap check and create a double booking.

This wrapper closes that window: it takes an exclusive advisory lock on the
sidecar file `<data>.lock`, and only then calls `booking_system.main(argv)`, so
the entire read-check-write transaction of every command runs under the lock.

PLATFORM
--------
Linux / other POSIX systems with the standard-library `fcntl` module (this is
the deployment target). The lock is an `fcntl.flock()` exclusive lock, released
by the OS when the process exits, so it cannot go stale if a process is killed.
On platforms without `fcntl` (e.g. Windows) the lock degrades to a no-op and
only the atomic-write guarantee remains - see the note printed by `--check-lock`.

USAGE (identical to booking_system.py - just use this file instead)
------------------------------------------------------------------
    python3 booking_cli.py rooms
    python3 booking_cli.py availability --date 2025-06-10 --room Jade
    python3 booking_cli.py book --room Jade --date 2025-06-10 \\
        --start 10:00 --end 11:00 --booker alice --title Standup
    python3 booking_cli.py cancel BK-A50FF8
    python3 booking_cli.py list --all
    python3 booking_cli.py --data team.json list        (global, before command)
    python3 booking_cli.py --check-lock                 (report lock status)

Exit codes are passed through unchanged: 0 success, 1 rejected request,
2 command-line usage error.
"""

import contextlib
import os
import sys

import booking_system

try:
    import fcntl  # POSIX advisory locks (Linux/macOS)
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None

# Global option handled here, before booking_system's own arg parsing.
CHECK_FLAG = "--check-lock"


def find_data_arg(argv):
    """Return the --data value from argv (global option, so before COMMAND)."""
    for i, token in enumerate(argv):
        if token == "--data" and i + 1 < len(argv):
            return argv[i + 1]
        if token.startswith("--data="):
            return token.split("=", 1)[1]
    return None


@contextlib.contextmanager
def data_lock(path):
    """Exclusive inter-process lock for the whole data transaction.

    The lock file is a sidecar (`<data>.lock`) because the data file itself is
    replaced by os.replace() on every write; locking a replaced inode would
    protect nothing after the first save.
    """
    if fcntl is None:  # no locking available: run unlocked (atomic writes only)
        yield False
        return
    lock_path = path + ".lock"
    os.makedirs(os.path.dirname(lock_path) or ".", exist_ok=True)
    with open(lock_path, "a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)   # block until we own it
        try:
            yield True
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def main(argv=None):
    """Take the lock, then delegate to booking_system.main()."""
    argv = list(sys.argv[1:] if argv is None else argv)

    if CHECK_FLAG in argv:  # diagnostics, does not touch the store
        argv.remove(CHECK_FLAG)
        print("platform:            %s" % sys.platform)
        print("fcntl available:     %s" % (fcntl is not None))
        print("serialisation:       %s" % ("flock on <data>.lock (active)"
                                           if fcntl is not None else
                                           "NONE - atomic writes only"))
        if not argv:
            return 0

    data_path = booking_system.resolve_data_path(find_data_arg(argv))
    with data_lock(data_path) as locked:
        if not locked and CHECK_FLAG not in sys.argv[1:]:
            pass  # silent: unlocked only on non-POSIX, documented in USAGE.md
        return booking_system.main(argv)


if __name__ == "__main__":
    sys.exit(main())
