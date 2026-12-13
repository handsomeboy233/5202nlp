"""Post-review edition of the 41 original QA cases, aligned with the release API.

Retains the original checks for persistence, overlap, cancellation and races.
See README.md for changes to fixtures and assumptions. Standard library only.
"""

import multiprocessing
import os
import shutil
import sqlite3
import tempfile
import threading
import unittest
from datetime import UTC, datetime

import bookings
from bookings import (
    BookingError,
    availability,
    book,
    cancel,
    get_booking,
    history,
    init_db,
)


class BookingTestBase(unittest.TestCase):
    """Gives each test a brand-new database in a private temp directory."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="booking-test-")
        self.db = os.path.join(self.tmpdir, "bookings.db")
        init_db(self.db)
        self.room = bookings.list_rooms(self.db)[0]["name"]

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    # -- helpers -------------------------------------------------------
    def live_rows(self, room=None, start=None):
        """Rows still live in the raw table, bypassing the library API."""
        conn = sqlite3.connect(self.db)
        try:
            conn.row_factory = sqlite3.Row
            sql = "SELECT * FROM bookings WHERE cancelled_at IS NULL"
            params = []
            if room is not None:
                sql += " AND room_id = (SELECT id FROM rooms WHERE name = ?)"
                params.append(room)
            if start is not None:
                sql += " AND slot_start = ?"
                params.append(int(bookings.parse_dt(start).timestamp()))
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
        finally:
            conn.close()

    def all_rooms(self):
        conn = sqlite3.connect(self.db)
        try:
            rows = conn.execute("SELECT * FROM rooms").fetchall()
            return rows
        finally:
            conn.close()


class TestInitDb(BookingTestBase):
    def test_creates_file_and_seeds_three_rooms(self):
        self.assertTrue(os.path.exists(self.db), "init_db did not create the db file")
        rooms = self.all_rooms()
        self.assertEqual(len(rooms), 3, f"expected exactly 3 seeded rooms, got {rooms!r}")

    def test_init_db_is_idempotent(self):
        init_db(self.db)
        init_db(self.db)
        self.assertEqual(
            len(self.all_rooms()), 3, "re-running init_db must not duplicate the seeded rooms"
        )

    def test_fresh_db_has_no_bookings(self):
        self.assertEqual(history(self.db, include_cancelled=True), [])


class TestBookingBasics(BookingTestBase):
    def test_book_returns_int_id_and_persists(self):
        bid = book(self.db, self.room, "2025-06-02 14:00", 60, "alice", "standup")
        self.assertIsInstance(bid, int, "book() must return an int booking id")
        with bookings.session(self.db) as conn:
            row = get_booking(conn, bid)
        self.assertIsNotNone(row, "get_booking must find the booking just made")

    def test_room_accepts_id_name_and_case_insensitive(self):
        # Seeded rooms are addressed by id or name, case-insensitively.
        first = self.all_rooms()[0]
        room_id = str(first[0])
        room_name = first[1] if isinstance(first, (tuple, list)) else first["name"]
        a = book(self.db, room_id, "2025-06-02 09:00", 30, "alice")
        b = book(self.db, room_name.upper(), "2025-06-02 10:00", 30, "bob")
        c = book(self.db, room_name.lower(), "2025-06-02 11:00", 30, "carol")
        self.assertEqual(len({a, b, c}), 3)
        self.assertEqual(len(self.live_rows()), 3)

    def test_duration_may_be_any_five_minute_multiple(self):
        for day, mins in enumerate((5, 15, 30, 45, 90, 120), 1):
            start = f"2025-06-{day:02d} 09:00"
            bid = book(self.db, self.room, start, mins, "alice")
            self.assertIsInstance(bid, int)

    def test_hong_kong_time_is_utc_plus_8(self):
        # 2025-06-02 10:00 HK == 2025-06-02 02:00 UTC. Stored/interpreted time
        # must reflect HK, i.e. availability for that HK day shows it busy.
        book(self.db, self.room, "2025-06-02 10:00", 60, "alice")
        avail = availability(self.db, "2025-06-02", room=self.room)[0]
        busy = avail["bookings"]
        self.assertEqual(busy[0][0], int(datetime(2025, 6, 2, 2, tzinfo=UTC).timestamp()))
        self.assertTrue(busy, "slot booked at 10:00 HK must appear busy for HK day 2025-06-02")


class TestValidation(BookingTestBase):
    def assert_invalid(self, *args, **kwargs):
        with self.assertRaises(BookingError, msg=f"expected BookingError for {args!r} {kwargs!r}"):
            book(*args, **kwargs)

    def test_empty_booker_rejected(self):
        self.assert_invalid(self.db, self.room, "2025-06-02 14:00", 60, "")
        self.assert_invalid(self.db, self.room, "2025-06-02 14:00", 60, "   ")

    def test_non_positive_duration_rejected(self):
        self.assert_invalid(self.db, self.room, "2025-06-02 14:00", 0, "alice")
        self.assert_invalid(self.db, self.room, "2025-06-02 14:00", -30, "alice")

    def test_bad_date_strings_rejected(self):
        for bad in (
            "not-a-date",
            "2025-13-01 10:00",
            "2025-02-30 10:00",
            "2025-06-02",
            "2025-06-02T25:00",
            "02/06/2025 10:00",
            "",
        ):
            self.assert_invalid(self.db, self.room, bad, 60, "alice")

        bid = book(self.db, self.room, "2025-06-02T10:00", 30, "valid")
        self.assertIsInstance(bid, int)

    def test_unknown_room_rejected(self):
        for bad in ("Room Z", "9999", "Nonexistent Meeting Room"):
            self.assert_invalid(self.db, bad, "2025-06-02 14:00", 60, "alice")

    def test_non_five_minute_start_rejected(self):
        for bad in ("2025-06-02 14:01", "2025-06-02 14:07", "2025-06-02 14:59"):
            self.assert_invalid(self.db, self.room, bad, 60, "alice")

    def test_invalid_booking_leaves_no_row(self):
        with self.assertRaises(BookingError):
            book(self.db, self.room, "2025-06-02 14:03", 60, "alice")
        self.assertEqual(self.live_rows(), [], "a rejected booking must not be stored")


class TestOverlapConflicts(BookingTestBase):
    def assert_conflict(self, room, start, dur):
        with self.assertRaises(BookingError) as ctx:
            book(self.db, room, start, dur, "someone")
        msg = str(ctx.exception)
        self.assertTrue(
            msg.startswith("SLOT CONFLICT:"),
            f"conflict message must start with 'SLOT CONFLICT:', got {msg!r}",
        )

    def test_identical_slot_is_rejected(self):
        book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        self.assert_conflict(self.room, "2025-06-02 14:00", 60)

    def test_overlap_starting_inside_existing(self):
        book(self.db, self.room, "2025-06-02 14:00", 60, "alice")  # 14:00-15:00
        self.assert_conflict(self.room, "2025-06-02 14:30", 60)  # 14:30-15:30

    def test_overlap_starting_before_existing(self):
        book(self.db, self.room, "2025-06-02 14:00", 60, "alice")  # 14:00-15:00
        self.assert_conflict(self.room, "2025-06-02 13:30", 60)  # 13:30-14:30

    def test_overlap_fully_containing_existing(self):
        book(self.db, self.room, "2025-06-02 14:00", 60, "alice")  # 14:00-15:00
        self.assert_conflict(self.room, "2025-06-02 13:00", 180)  # 13:00-16:00

    def test_overlap_fully_inside_existing(self):
        book(self.db, self.room, "2025-06-02 14:00", 120, "alice")  # 14:00-16:00
        self.assert_conflict(self.room, "2025-06-02 14:30", 30)

    def test_overlap_ending_exactly_at_existing_end(self):
        book(self.db, self.room, "2025-06-02 14:00", 60, "alice")  # 14:00-15:00
        # A touching slot is valid. A true overlap with the same end must fail.
        book(self.db, self.room, "2025-06-02 13:00", 60, "before")
        book(self.db, self.room, "2025-06-02 15:00", 60, "after")
        self.assert_conflict(self.room, "2025-06-02 14:30", 30)
        self.assertEqual(len(self.live_rows()), 3)

    def test_same_slot_different_rooms_allowed(self):
        rooms = self.all_rooms()
        name = rooms[0][1] if isinstance(rooms[0], (tuple, list)) else rooms[0]["name"]
        name2 = rooms[1][1] if isinstance(rooms[1], (tuple, list)) else rooms[1]["name"]
        a = book(self.db, name, "2025-06-02 14:00", 60, "alice")
        b = book(self.db, name2, "2025-06-02 14:00", 60, "bob")
        self.assertNotEqual(a, b)
        self.assertEqual(len(self.live_rows()), 2)

    def test_overlap_on_a_different_day_is_allowed(self):
        book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        bid = book(self.db, self.room, "2025-06-03 14:00", 60, "alice")
        self.assertIsInstance(bid, int)


class TestAdjacentSlotsAllowed(BookingTestBase):
    """Adjacent (touching, zero-length-shared-interval) bookings MUST succeed."""

    def test_one_hour_adjacent(self):
        a = book(self.db, self.room, "2025-06-02 14:00", 60, "alice")  # 14:00-15:00
        b = book(self.db, self.room, "2025-06-02 15:00", 60, "bob")  # 15:00-16:00
        self.assertIsInstance(a, int)
        self.assertIsInstance(b, int, "adjacent 14:00-15:00 + 15:00-16:00 must both succeed")
        self.assertEqual(len(self.live_rows()), 2)

    def test_thirty_minute_adjacent(self):
        book(self.db, self.room, "2025-06-02 14:00", 30, "alice")  # 14:00-14:30
        book(self.db, self.room, "2025-06-02 14:30", 30, "bob")  # 14:30-15:00
        self.assertEqual(len(self.live_rows()), 2)

    def test_adjacent_both_directions(self):
        # book the later one first, then the earlier one
        book(self.db, self.room, "2025-06-02 11:00", 60, "alice")  # 11:00-12:00
        book(self.db, self.room, "2025-06-02 10:00", 60, "bob")  # 10:00-11:00
        book(self.db, self.room, "2025-06-02 12:00", 60, "carol")  # 12:00-13:00
        self.assertEqual(len(self.live_rows()), 3, "back-to-back chain of 3 must all succeed")

    def test_full_back_to_back_day(self):
        # 08:00 to 20:00 in one-hour blocks: 12 adjacent bookings, all must succeed.
        for hour in range(8, 20):
            book(self.db, self.room, f"2025-06-02 {hour:02d}:00", 60, "alice")
        self.assertEqual(
            len(self.live_rows()),
            12,
            "the whole day booked in adjacent hourly blocks must hold 12 bookings",
        )

    def test_adjacent_via_availability_free_windows(self):
        book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        book(self.db, self.room, "2025-06-02 15:00", 60, "bob")
        avail = availability(self.db, "2025-06-02", room=self.room)[0]
        free = avail["free"]
        self.assertEqual(free, [("08:00", "14:00"), ("16:00", "20:00")])


class TestCancellation(BookingTestBase):
    def test_cancel_soft_deletes_and_keeps_history(self):
        bid = book(self.db, self.room, "2025-06-02 14:00", 60, "alice", "design review")
        cancel(self.db, bid, cancelled_by="manager")
        conn = sqlite3.connect(self.db)
        try:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM bookings WHERE id = ?", (bid,)).fetchone()
        finally:
            conn.close()
        self.assertIsNotNone(row, "cancelled row must be RETAINED in the table, not deleted")
        self.assertIsNotNone(row["cancelled_at"], "cancelled_at must be non-null after cancel")
        self.assertEqual(row["cancelled_by"], "manager")

    def test_cancelled_booking_visible_in_history_and_get_booking(self):
        bid = book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        cancel(self.db, bid, cancelled_by="alice")
        hist = history(self.db, include_cancelled=True)
        match = [h for h in hist if h["id"] == bid]
        self.assertEqual(
            len(match), 1, "cancelled booking must appear in history(include_cancelled=True)"
        )
        self.assertIsNotNone(match[0]["cancelled_at"])
        self.assertEqual(match[0]["cancelled_by"], "alice")
        with bookings.session(self.db) as conn:
            self.assertIsNotNone(get_booking(conn, bid)["cancelled_at"])

    def test_history_includes_cancelled_until_filtered(self):
        keep = book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        gone = book(self.db, self.room, "2025-06-02 15:00", 60, "bob")
        cancel(self.db, gone)
        self.assertEqual({row["id"] for row in history(self.db)}, {keep, gone})
        live = history(self.db, include_cancelled=False)
        ids = [h["id"] for h in live]
        self.assertIn(keep, ids)
        self.assertNotIn(gone, ids, "live-only history must exclude cancelled bookings")

    def test_double_cancel_raises(self):
        bid = book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        cancel(self.db, bid)
        with self.assertRaises(
            BookingError, msg="cancelling an already-cancelled booking must raise"
        ):
            cancel(self.db, bid)

    def test_cancel_unknown_id_raises(self):
        with self.assertRaises(
            BookingError, msg="cancelling an unknown id must raise BookingError"
        ):
            cancel(self.db, 999999)

    def test_slot_rebookable_after_cancel(self):
        bid = book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        cancel(self.db, bid)
        new = book(self.db, self.room, "2025-06-02 14:00", 60, "bob")
        self.assertIsInstance(new, int, "the same slot must be bookable again after cancellation")
        self.assertNotEqual(new, bid)
        self.assertEqual(
            len(self.live_rows()),
            1,
            "unique constraint must be live-only, not applied to cancelled rows",
        )


class TestAvailability(BookingTestBase):
    def test_free_is_full_window_when_empty(self):
        avail = availability(self.db, "2025-06-02", room=self.room)[0]
        free = avail["free"]
        self.assertIn(
            ("08:00", "20:00"),
            free,
            f"an empty day must offer the whole 08:00-20:00 window free, got {free!r}",
        )

    def test_busy_and_free_after_booking(self):
        book(self.db, self.room, "2025-06-02 10:00", 60, "alice")
        avail = availability(self.db, "2025-06-02", room=self.room)[0]
        free = avail["free"]
        for win in free:
            self.assertTrue(
                win[0] < win[1], f"free window must be (start, end) with start < end: {win!r}"
            )
        # 10:00-11:00 must not be inside any free window
        for start, end in free:
            self.assertFalse(
                start <= "10:00" and "11:00" <= end,
                f"booked slot 10:00-11:00 must not appear free; free={free!r}",
            )
        self.assertEqual(
            free,
            [("08:00", "10:00"), ("11:00", "20:00")],
            f"free windows must split around the booking; got {free!r}",
        )

    def test_cancelled_booking_returns_to_free(self):
        bid = book(self.db, self.room, "2025-06-02 10:00", 60, "alice")
        before = availability(self.db, "2025-06-02", room=self.room)[0]["free"]
        cancel(self.db, bid)
        after = availability(self.db, "2025-06-02", room=self.room)[0]["free"]
        self.assertNotEqual(before, after, "cancelling must change availability")
        self.assertIn(
            ("08:00", "20:00"),
            after,
            f"after cancelling the only booking the day must be fully free again, got {after!r}",
        )

    def test_availability_is_per_room(self):
        rooms = self.all_rooms()
        n0 = rooms[0][1] if isinstance(rooms[0], (tuple, list)) else rooms[0]["name"]
        n1 = rooms[1][1] if isinstance(rooms[1], (tuple, list)) else rooms[1]["name"]
        book(self.db, n0, "2025-06-02 10:00", 60, "alice")
        free1 = availability(self.db, "2025-06-02", room=n1)[0]["free"]
        self.assertIn(
            ("08:00", "20:00"), free1, f"another room must stay fully free; got {free1!r}"
        )

    def test_availability_all_rooms_when_room_omitted(self):
        book(self.db, self.room, "2025-06-02 10:00", 60, "alice")
        avail = availability(self.db, "2025-06-02")
        self.assertEqual(len(avail), 3)
        self.assertTrue(all("free" in entry for entry in avail))


class TestPersistence(BookingTestBase):
    def test_fresh_session_sees_previous_booking(self):
        bid = book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        with bookings.session(self.db) as conn:
            row = get_booking(conn, bid)
        self.assertIsNotNone(row, "a brand-new session must see the previously written booking")

    def test_survives_reopening_the_file(self):
        bid = book(self.db, self.room, "2025-06-02 14:00", 60, "alice")
        # Simulate a restart: same file, brand-new connection via the public API.
        self.assertEqual([h["id"] for h in history(self.db)], [bid])
        self.assertEqual(len(self.live_rows()), 1)


N_THREADS = 16
N_PROCS = 20
RACE_START = "2025-06-02 14:00"
RACE_DUR = 60


def _proc_worker(db_path, room, start_evt, q):
    """Runs in a child process: wait for the go signal, then race to book."""
    start_evt.wait(timeout=20)
    try:
        from bookings import BookingError, book
    except ImportError as exc:
        q.put(("import-fail", repr(exc)))
        return
    try:
        book(db_path, room, RACE_START, RACE_DUR, f"proc-{os.getpid()}")
        q.put(("ok", None))
    except BookingError as exc:
        q.put(("conflict", None) if str(exc).startswith("SLOT CONFLICT:") else ("crash", str(exc)))
    except Exception as exc:  # noqa: BLE001 - report every worker failure to the parent
        q.put(("crash", f"{type(exc).__name__}: {exc}"))


class TestThreadConcurrency(BookingTestBase):
    def test_threads_racing_the_same_slot(self):
        barrier = threading.Barrier(N_THREADS)
        results = []
        lock = threading.Lock()

        def worker(i):
            try:
                barrier.wait(timeout=30)
            except threading.BrokenBarrierError:
                with lock:
                    results.append(("crash", "broken barrier"))
                return
            try:
                book(self.db, self.room, RACE_START, RACE_DUR, f"thread-{i}")
                with lock:
                    results.append(("ok", None))
            except BookingError as exc:
                with lock:
                    results.append(
                        ("conflict", None)
                        if str(exc).startswith("SLOT CONFLICT:")
                        else ("crash", str(exc))
                    )
            except Exception as exc:  # noqa: BLE001 - report every worker failure to the parent
                with lock:
                    results.append(("crash", f"{type(exc).__name__}: {exc}"))

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(N_THREADS)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=90)

        self.assertFalse(
            any(t.is_alive() for t in threads),
            "deadlock: some threads never finished (possible 'database is locked')",
        )
        self.assertEqual(len(results), N_THREADS)
        crashes = [r for r in results if r[0] == "crash"]
        self.assertEqual(
            crashes, [], f"no thread may fail with a non-BookingError exception: {crashes!r}"
        )
        self.assertEqual(sum(r[0] == "conflict" for r in results), len(results) - 1)
        oks = [r for r in results if r[0] == "ok"]
        self.assertEqual(
            len(oks),
            1,
            f"Expected one winner among {N_THREADS} threads, got {len(oks)}",
        )
        live = self.live_rows(room=self.room, start="2025-06-02 14:00")
        self.assertEqual(
            len(live),
            1,
            f"Expected one live row for the raced slot, got {len(live)}",
        )


class TestMultiprocessConcurrency(BookingTestBase):
    def test_processes_racing_the_same_slot(self):
        sample = book(self.db, self.room, RACE_START, RACE_DUR, "preflight")
        cancel(self.db, sample)
        ctx = multiprocessing.get_context("spawn")
        start_evt = ctx.Barrier(N_PROCS + 1)
        q = ctx.Queue()
        procs = [
            ctx.Process(target=_proc_worker, args=(self.db, self.room, start_evt, q))
            for _ in range(N_PROCS)
        ]
        for p in procs:
            p.start()
        # Give children time to import and reach the barrier, then release them together.
        start_evt.wait(timeout=20)
        for p in procs:
            p.join(timeout=120)

        alive = [p.pid for p in procs if p.is_alive()]
        for p in procs:
            if p.is_alive():
                p.terminate()
        self.assertEqual(alive, [], f"processes hung (possible 'database is locked'): {alive!r}")

        results = [q.get(timeout=5) for _ in range(N_PROCS)]
        q.close()
        self.assertEqual([p.exitcode for p in procs], [0] * N_PROCS)

        crashes = [r for r in results if r[0] in ("crash", "import-fail")]
        self.assertEqual(
            crashes, [], f"no process may fail with a non-BookingError exception: {crashes!r}"
        )
        self.assertEqual(
            len(results),
            N_PROCS,
            f"Expected {N_PROCS} child results, got {len(results)} with {results!r}",
        )
        self.assertEqual(sum(r[0] == "conflict" for r in results), len(results) - 1)
        oks = [r for r in results if r[0] == "ok"]
        self.assertEqual(
            len(oks),
            1,
            f"Expected one winner among {N_PROCS} processes, got {len(oks)}",
        )
        live = self.live_rows(room=self.room, start="2025-06-02 14:00")
        self.assertEqual(
            len(live),
            1,
            f"Expected one live row for the raced slot, got {len(live)}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
