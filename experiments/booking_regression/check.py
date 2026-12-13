"""Run against a disposable SQLite database with the release on PYTHONPATH."""

import tempfile
import unittest
from pathlib import Path

import bookings as api
from bookings.dashboard import build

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
