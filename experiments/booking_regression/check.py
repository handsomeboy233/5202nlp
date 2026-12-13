"""Run against a disposable SQLite database with the release on PYTHONPATH."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import bookings as api
from bookings.dashboard import build
from bookings.server import make_server, page_html

MON, TUE = "2026-11-23", "2026-11-24"


class DashboardTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.db = str(Path(td.name) / "sample.sqlite")
        api.init_db(self.db)
        self.room = api.list_rooms(self.db)[0]["name"]

    def report(self, start=MON, end=TUE):
        return build(self.db, start, end, [self.room])

    def test_filter_and_cancellation_order(self):
        first, second, third = [r["name"] for r in api.list_rooms(self.db)]
        for room in (first, second, third):
            api.book(self.db, room, MON + " 09:00", 60, "active")
        api.book(self.db, first, MON + " 20:00", 180, "evening")
        for i in range(27):
            booking = api.book(self.db, first, MON + " 11:00", 30, "fixture")
            minute = 0 if i == 26 else i
            with patch(
                "bookings.core._now_iso", return_value=f"2026-11-22T18:{minute:02d}:00+08:00"
            ):
                api.cancel(self.db, booking)
        data = {
            ",".join(rooms): build(self.db, MON, TUE, rooms)
            for rooms in ([], [first], [second], [first, second])
        }
        print(
            json.dumps(
                {"html": page_html().decode(), "responses": data, "choices": [first, second, third]}
            )
        )
        self.assertEqual([r["id"] for r in data[""]["cancelled"]], [*range(30, 5, -1), 31, 5])
        self.assertEqual(len(data[first]["rooms"]), 1)
        self.assertEqual(len(data[first]["room_catalog"]), 3)
        self.assertEqual(data[first + "," + second]["totals"]["bookings"], 3)

    def test_http_range_boundaries(self):
        server = make_server(self.db, port=0)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}/api/summary?"
        for query in (
            "start=9999-12-31&end=9999-12-31",
            "end=0001-01-01",
            "start=0001-01-01&end=0001-01-01",
            "start=2026-02-29",
            f"start={TUE}&end={MON}",
            "start=2024-01-01&end=2026-01-01",
            "room=missing",
        ):
            with self.subTest(query=query):
                with self.assertRaises(HTTPError) as caught:
                    urlopen(base + query, timeout=4)
                with caught.exception as error:
                    self.assertEqual(error.code, 400)
                    self.assertTrue(json.load(error)["error"])
        for day in ("2024-02-29", "9999-12-30", "0001-01-02"):
            with urlopen(base + f"start={day}&end={day}", timeout=4) as response:
                self.assertEqual(json.load(response)["range"]["start"], day)
        self.assertEqual(self.report("2024-01-01", "2025-12-31")["range"]["days"], 731)

    def test_invalid_calendar_days_do_not_leave_bookings(self):
        for day in ("9999-12-31", "0001-01-01"):
            with self.subTest(day=day):
                with self.assertRaises(api.BookingError):
                    api.book(self.db, self.room, day + " 23:45", 90, "edge")
                with self.assertRaises(api.BookingError):
                    api.availability(self.db, day, self.room)
        self.assertEqual(api.history(self.db), [])

    def test_carry_in_and_working_hours(self):
        api.book(self.db, self.room, MON + " 22:00", 720, "night")
        monday = self.report(MON, MON)
        tuesday = self.report(TUE, TUE)
        both = self.report()
        self.assertEqual(monday["totals"]["bookings"], 1)
        self.assertEqual(tuesday["totals"]["bookings"], 0)
        self.assertEqual(tuesday["totals"]["minutes"], 120)
        self.assertEqual(tuesday["summary"]["idle_rooms"], [])
        self.assertFalse(any("No bookings" in n for n in tuesday["summary"]["notes"]))
        self.assertEqual(both["totals"]["minutes"], 120)
        self.assertEqual([d["minutes"] for d in both["by_day"]], [0, 120])
        self.assertEqual(both["by_weekday"][1]["minutes"], 120)
        self.assertEqual([h["minutes"] for h in both["by_hour"][:3]], [60, 60, 0])
        self.assertAlmostEqual(tuesday["rooms"][0]["utilisation"], 1 / 6)

    def test_full_duration_is_clipped_to_dates_but_not_opening_hours(self):
        api.book(self.db, self.room, MON + " 22:00", 720, "night")
        api.book(self.db, self.room, TUE + " 19:30", 90, "evening")
        self.assertEqual(self.report(MON, MON)["booked_minutes"], 120)
        self.assertEqual(self.report(TUE, TUE)["booked_minutes"], 690)
        result = self.report()
        self.assertEqual(result["booked_minutes"], 810)
        self.assertEqual(result["totals"]["minutes"], 150)
        self.assertEqual(result["rooms"][0]["booked_minutes"], 810)
        for key in ("by_day", "by_weekday"):
            self.assertEqual(sum(d["booked_minutes"] for d in result[key]), 810)
            self.assertEqual(sum(d["minutes"] for d in result[key]), 150)
        self.assertAlmostEqual(result["rooms"][0]["utilisation"], 150 / 1440)

    def test_cancellation_and_touching_edges(self):
        booking = api.book(self.db, self.room, MON + " 22:00", 720, "night")
        api.cancel(self.db, booking)
        api.book(self.db, self.room, MON + " 20:00", 240, "until midnight")
        api.book(self.db, self.room, TUE + " 08:00", 90, "first")
        api.book(self.db, self.room, TUE + " 09:30", 30, "next")
        day = self.report(TUE, TUE)
        self.assertEqual(day["totals"], {"bookings": 2, "minutes": 120, "cancelled": 0})
        self.assertEqual(self.report()["totals"]["cancelled"], 1)
        self.assertEqual(sum(h["minutes"] for h in day["by_hour"]), 120)
        self.assertEqual(day["cancelled"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
