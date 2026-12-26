"""CLI entrypoint for daily-desk."""

from __future__ import annotations

import argparse
import sys

from PySide6.QtWidgets import QApplication

from .database import Database, default_db_path
from .ui import MainWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="daily-desk", description="Offline desktop organizer (SQLite + PySide6).")
    parser.add_argument("--db", help="Optional custom path to the SQLite database file.")
    args = parser.parse_args(argv)

    db_path = args.db or default_db_path()
    db = Database(db_path)

    app = QApplication(sys.argv)
    app.setApplicationName("Daily Desk")
    window = MainWindow(db)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
