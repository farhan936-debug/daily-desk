"""Offscreen UI smoke tests for daily-desk (skipped if PySide6 is absent)."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication
    from daily_desk.database import Database
    from daily_desk.ui import MainWindow
    HAS_PYSIDE = True
except ImportError:
    HAS_PYSIDE = False


@unittest.skipUnless(HAS_PYSIDE, "PySide6 not installed yet.")
class TestUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_add_items_and_search(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "ui.db")
            win = MainWindow(db, enable_popups=False)
            try:
                win.task_title.setText("Practice SQL")
                win.add_task_from_ui()
                self.assertEqual(win.tasks_table.rowCount(), 1)

                win.exp_title.setText("Tea")
                win.exp_amount.setValue(25.0)
                win.add_expense_from_ui()
                self.assertIn("25.00", win.exp_summary_label.text())

                win.note_title.setText("SQL Note")
                win.note_body.setPlainText("Parameterized queries are safe")
                win.save_current_note()
                self.assertEqual(win.notes_list.count(), 1)

                win.search_input.setText("SQL")
                win.run_search()
                self.assertEqual(win.tabs.currentIndex(), 4)
                self.assertEqual(win.search_table.rowCount(), 2)
            finally:
                win.close()


if __name__ == "__main__":
    unittest.main()
