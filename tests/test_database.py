"""Unit tests for daily-desk SQLite storage, search, and backup exports."""

from __future__ import annotations

import csv
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from daily_desk.database import Database


class TestDatabase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.db"
        self.db = Database(self.db_path)

    def tearDown(self) -> None:
        self.db.close()
        self.tmp.cleanup()

    def test_tasks_crud_and_filter(self) -> None:
        t1 = self.db.add_task("Buy milk", "2 liters", "2026-12-27", "High")
        t2 = self.db.add_task("Read docs", "", "2026-12-28", "Low")
        self.db.set_task_done(t1, True)

        self.assertEqual(len(self.db.list_tasks("all")), 2)
        self.assertEqual([t["id"] for t in self.db.list_tasks("open")], [t2])
        self.assertEqual([t["id"] for t in self.db.list_tasks("done")], [t1])

        self.db.update_task(t2, "Read Python docs", "sqlite3", "2026-12-29", "Medium", False)
        self.assertEqual(self.db.list_tasks("open")[0]["title"], "Read Python docs")

        self.db.delete_task(t1)
        self.assertEqual(len(self.db.list_tasks("all")), 1)

    def test_reminders_due_logic(self) -> None:
        r_past = self.db.add_reminder("Drink water", "2026-12-26 10:00")
        self.db.add_reminder("Future call", "2026-12-26 18:00")

        due = self.db.due_reminders("2026-12-26 12:00")
        self.assertEqual([r["id"] for r in due], [r_past])

        self.db.set_reminder_done(r_past, True)
        self.assertEqual(self.db.due_reminders("2026-12-26 12:00"), [])

    def test_notes_crud(self) -> None:
        nid = self.db.add_note("Ideas", "Build offline tools", "python,ai")
        self.db.update_note(nid, "Project Ideas", "Build three local tools", "python")
        notes = self.db.list_notes()
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["title"], "Project Ideas")
        self.db.delete_note(nid)
        self.assertEqual(self.db.list_notes(), [])

    def test_expenses_and_summary(self) -> None:
        self.db.add_expense("Lunch", 120.50, "Food", "2026-12-26", "cafe")
        self.db.add_expense("Bus pass", 40.00, "Transport", "2026-12-25")
        self.db.add_expense("Snack", 29.50, "Food", "2026-12-26")

        summary = self.db.expense_summary()
        self.assertAlmostEqual(summary["total"], 190.00)
        self.assertAlmostEqual(summary["by_category"]["Food"], 150.00)
        self.assertAlmostEqual(summary["by_category"]["Transport"], 40.00)

        with self.assertRaises(ValueError):
            self.db.add_expense("Bad", -5.0, "Food")

    def test_search_all_and_sql_injection_safety(self) -> None:
        self.db.add_task("Python study", "Finish sqlite chapter")
        self.db.add_reminder("Python quiz", "2026-12-27 09:00")
        self.db.add_note("Tips", "Use parameterized SQL queries", "python")
        self.db.add_expense("Python book", 350.0, "Study")

        hits = self.db.search_all("python")
        self.assertEqual({h["section"] for h in hits}, {"Task", "Reminder", "Note", "Expense"})

        # Must treat SQL syntax literally and return zero rows (not dump table).
        self.assertEqual(self.db.search_all("' OR 1=1 --"), [])
        self.assertEqual(self.db.search_all("100%"), [])

    def test_exports_json_sqlite_and_csv(self) -> None:
        self.db.add_task("Backup task")
        self.db.add_expense("=SUM(A1:A2)", 10.0, "Other", "2026-12-26", "+formula")

        json_path = Path(self.tmp.name) / "backups" / "dump.json"
        self.db.export_backup_json(json_path)
        data = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(data["app"], "daily-desk")
        self.assertEqual(len(data["tasks"]), 1)

        db_copy = Path(self.tmp.name) / "backups" / "copy.db"
        self.db.export_backup_sqlite(db_copy)
        with self.assertRaises(ValueError):
            self.db.export_backup_sqlite(self.db_path)
        conn = sqlite3.connect(str(db_copy))
        try:
            count = conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(count, 1)

        csv_path = Path(self.tmp.name) / "backups" / "expenses.csv"
        self.db.export_expenses_csv(csv_path)
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[1][1], "'=SUM(A1:A2)")
        self.assertEqual(rows[1][5], "'+formula")


if __name__ == "__main__":
    unittest.main()
