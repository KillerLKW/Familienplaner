"""Exercise the shared SQLite scheduling and the existing request mutations."""
import json
import sqlite3
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 4)


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        server.initialize(self.db)
        self.handler = server.Planner.__new__(server.Planner)
        self.clock = patch.object(server, "date", FixedDate)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.addCleanup(self.db.close)

    def change(self, path, body):
        self.handler.path = "/api/" + path
        with self.db:
            return self.handler.change(self.db, body)

    def test_existing_database_migrates_without_losing_data(self):
        self.db.execute("INSERT INTO member(id,name) VALUES (7,'Altprofil')")
        self.db.execute("INSERT INTO task(id,title,owner,created,finished,revision) VALUES ('old','Alt',7,'2026-12-01','2026-12-03',3)")
        self.db.execute("ALTER TABLE task DROP COLUMN due")
        self.db.execute("ALTER TABLE task DROP COLUMN routine_id")
        self.db.commit()
        server.initialize(self.db)
        row = dict(self.db.execute("SELECT * FROM task").fetchone())
        self.assertEqual((row["owner"], row["finished"], row["revision"], row["due"]), (7, "2026-12-03", 3, None))
        server.initialize(self.db)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM task").fetchone()[0], 1)

    def test_weekly_rotation_and_completion_are_independent(self):
        anna = self.change("members", {"name": "Anna"})[1]["id"]
        ben = self.change("members", {"name": "Ben"})[1]["id"]
        routine_id = "12345678-1234-4234-8234-123456789abc"
        body = {"id": routine_id, "title": "Mülltonne", "owner": anna, "due": "2026-12-10", "repeat": "weekly", "owners": [anna, ben]}
        self.change("tasks", body)
        self.change("tasks", body)
        first = dict(self.db.execute("SELECT * FROM task WHERE due='2026-12-10'").fetchone())
        self.assertEqual(first["owner"], anna)
        self.change("tasks/change", {"id": first["id"], "revision": 0, "action": "complete"})
        second = dict(self.db.execute("SELECT * FROM task WHERE due='2026-12-17'").fetchone())
        self.assertEqual(second["owner"], ben)
        self.assertEqual(self.change("tasks/change", {"id": first["id"], "revision": 0, "action": "reopen"})[0], 409)
        self.change("tasks/change", {"id": first["id"], "revision": 1, "action": "reopen"})
        for _ in range(3):
            server.sync_routines(self.db, FixedDate.today(), date(2026, 12, 24))
        rows = self.db.execute("SELECT due,owner FROM task ORDER BY due").fetchall()
        self.assertEqual([tuple(row) for row in rows], [("2026-12-10", anna), ("2026-12-17", ben), ("2026-12-24", anna)])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM routine").fetchone()[0], 1)

    def test_future_and_unassigned_routines(self):
        self.change("tasks", {"id": "22345678-1234-4234-8234-123456789abc", "title": "Später", "due": "2027-02-11", "repeat": "weekly"})
        row = self.db.execute("SELECT due,owner FROM task").fetchone()
        self.assertEqual(tuple(row), ("2027-02-11", None))

    def test_invalid_date_and_rotation_are_rolled_back(self):
        for extra in ({"due": "2026-02-30"}, {"repeat": "weekly"}, {"repeat": "weekly", "due": "2026-12-10", "owners": [999]}):
            with self.assertRaises(ValueError):
                self.change("tasks", {"id": "32345678-1234-4234-8234-123456789abc", "title": "Test", **extra})
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM task").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM routine").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
