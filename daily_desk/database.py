"""SQLite storage, cross-table search, and safe backup export for daily-desk."""

from __future__ import annotations

import csv
import json
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

PRIORITIES = ("Low", "Medium", "High")
EXPENSE_CATEGORIES = ("Food", "Transport", "Bills", "Study", "Health", "Fun", "Other")


def now_iso() -> str:
    """Return local current time formatted as YYYY-MM-DD HH:MM."""
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def today_iso() -> str:
    """Return local current date formatted as YYYY-MM-DD."""
    return datetime.now().strftime("%Y-%m-%d")


def default_db_path() -> Path:
    """Keep user data outside the code repository."""
    override = os.environ.get("DAILY_DESK_DB", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".daily_desk" / "daily_desk.db"


def _csv_safe(value: Any) -> str:
    """Neutralize spreadsheet formula injection when exporting CSV."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


class Database:
    """Simple, parameterized SQLite layer with zero external dependencies."""

    def __init__(self, db_path: str | Path) -> None:
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT '',
                    due_date TEXT NOT NULL DEFAULT '',
                    priority TEXT NOT NULL DEFAULT 'Medium',
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS reminders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    remind_at TEXT NOT NULL,
                    done INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL DEFAULT '',
                    tags TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS expenses (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Other',
                    amount REAL NOT NULL,
                    expense_date TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )

    # ---------------- Tasks ----------------

    def add_task(self, title: str, details: str = "", due_date: str = "", priority: str = "Medium") -> int:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Task title cannot be empty.")
        clean_priority = priority if priority in PRIORITIES else "Medium"
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO tasks (title, details, due_date, priority, done, created_at) VALUES (?, ?, ?, ?, 0, ?)",
                (clean_title, details.strip(), due_date.strip(), clean_priority, now_iso()),
            )
        return int(cur.lastrowid)

    def list_tasks(self, status: str = "all") -> list[dict[str, Any]]:
        if status == "open":
            rows = self.conn.execute(
                "SELECT * FROM tasks WHERE done = 0 ORDER BY due_date = '', due_date ASC, id DESC"
            ).fetchall()
        elif status == "done":
            rows = self.conn.execute(
                "SELECT * FROM tasks WHERE done = 1 ORDER BY id DESC"
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM tasks ORDER BY done ASC, due_date = '', due_date ASC, id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def update_task(
        self, task_id: int, title: str, details: str, due_date: str, priority: str, done: bool
    ) -> None:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Task title cannot be empty.")
        clean_priority = priority if priority in PRIORITIES else "Medium"
        with self.conn:
            self.conn.execute(
                "UPDATE tasks SET title = ?, details = ?, due_date = ?, priority = ?, done = ? WHERE id = ?",
                (clean_title, details.strip(), due_date.strip(), clean_priority, int(done), task_id),
            )

    def set_task_done(self, task_id: int, done: bool) -> None:
        with self.conn:
            self.conn.execute("UPDATE tasks SET done = ? WHERE id = ?", (int(done), task_id))

    def delete_task(self, task_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    # ---------------- Reminders ----------------

    def add_reminder(self, title: str, remind_at: str) -> int:
        clean_title = title.strip()
        clean_time = remind_at.strip()
        if not clean_title:
            raise ValueError("Reminder title cannot be empty.")
        if not clean_time:
            raise ValueError("Reminder time cannot be empty.")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO reminders (title, remind_at, done, created_at) VALUES (?, ?, 0, ?)",
                (clean_title, clean_time, now_iso()),
            )
        return int(cur.lastrowid)

    def list_reminders(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM reminders ORDER BY done ASC, remind_at ASC, id DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def due_reminders(self, current_iso: str | None = None) -> list[dict[str, Any]]:
        cutoff = current_iso or now_iso()
        rows = self.conn.execute(
            "SELECT * FROM reminders WHERE done = 0 AND remind_at <= ? ORDER BY remind_at ASC",
            (cutoff,),
        ).fetchall()
        return [dict(r) for r in rows]

    def set_reminder_done(self, reminder_id: int, done: bool) -> None:
        with self.conn:
            self.conn.execute("UPDATE reminders SET done = ? WHERE id = ?", (int(done), reminder_id))

    def delete_reminder(self, reminder_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))

    # ---------------- Notes ----------------

    def add_note(self, title: str, body: str = "", tags: str = "") -> int:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Note title cannot be empty.")
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO notes (title, body, tags, updated_at) VALUES (?, ?, ?, ?)",
                (clean_title, body, tags.strip(), now_iso()),
            )
        return int(cur.lastrowid)

    def list_notes(self) -> list[dict[str, Any]]:
        rows = self.conn.execute("SELECT * FROM notes ORDER BY updated_at DESC, id DESC").fetchall()
        return [dict(r) for r in rows]

    def update_note(self, note_id: int, title: str, body: str, tags: str = "") -> None:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Note title cannot be empty.")
        with self.conn:
            self.conn.execute(
                "UPDATE notes SET title = ?, body = ?, tags = ?, updated_at = ? WHERE id = ?",
                (clean_title, body, tags.strip(), now_iso(), note_id),
            )

    def delete_note(self, note_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    # ---------------- Expenses ----------------

    def add_expense(
        self, title: str, amount: float, category: str = "Other", expense_date: str = "", note: str = ""
    ) -> int:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Expense title cannot be empty.")
        if amount < 0:
            raise ValueError("Expense amount cannot be negative.")
        clean_category = category.strip() or "Other"
        clean_date = expense_date.strip() or today_iso()
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO expenses (title, category, amount, expense_date, note, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (clean_title, clean_category, round(float(amount), 2), clean_date, note.strip(), now_iso()),
            )
        return int(cur.lastrowid)

    def list_expenses(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM expenses ORDER BY expense_date DESC, id DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def delete_expense(self, expense_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))

    def expense_summary(self) -> dict[str, Any]:
        total_row = self.conn.execute("SELECT COALESCE(SUM(amount), 0) AS total FROM expenses").fetchone()
        cat_rows = self.conn.execute(
            "SELECT category, SUM(amount) AS total FROM expenses GROUP BY category ORDER BY total DESC"
        ).fetchall()
        return {
            "total": round(float(total_row["total"]), 2),
            "by_category": {str(r["category"]): round(float(r["total"]), 2) for r in cat_rows},
        }

    # ---------------- Search ----------------

    def search_all(self, query: str) -> list[dict[str, Any]]:
        """Safe parameterized substring search across all four sections."""
        term = query.strip()
        if not term:
            return []
        escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        results: list[dict[str, Any]] = []

        for r in self.conn.execute(
            "SELECT id, title, details, due_date, done FROM tasks "
            "WHERE title LIKE ? ESCAPE '\\' OR details LIKE ? ESCAPE '\\'",
            (pattern, pattern),
        ):
            status = "Done" if r["done"] else "Open"
            results.append({
                "section": "Task",
                "id": r["id"],
                "title": r["title"],
                "snippet": r["details"] or status,
                "date": r["due_date"],
            })

        for r in self.conn.execute(
            "SELECT id, title, remind_at, done FROM reminders WHERE title LIKE ? ESCAPE '\\'",
            (pattern,),
        ):
            results.append({
                "section": "Reminder",
                "id": r["id"],
                "title": r["title"],
                "snippet": "Done" if r["done"] else "Pending",
                "date": r["remind_at"],
            })

        for r in self.conn.execute(
            "SELECT id, title, body, tags, updated_at FROM notes "
            "WHERE title LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\'",
            (pattern, pattern, pattern),
        ):
            snippet = (r["body"] or "").replace("\n", " ")[:100]
            results.append({
                "section": "Note",
                "id": r["id"],
                "title": r["title"],
                "snippet": snippet or r["tags"],
                "date": r["updated_at"],
            })

        for r in self.conn.execute(
            "SELECT id, title, category, amount, expense_date, note FROM expenses "
            "WHERE title LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\' OR note LIKE ? ESCAPE '\\'",
            (pattern, pattern, pattern),
        ):
            results.append({
                "section": "Expense",
                "id": r["id"],
                "title": f"{r['title']} ({r['amount']:.2f})",
                "snippet": f"{r['category']} - {r['note']}".strip(" -"),
                "date": r["expense_date"],
            })

        return results

    # ---------------- Backup Export ----------------

    def export_backup_json(self, dest_path: str | Path) -> Path:
        """Export every table to a human-readable UTF-8 JSON file."""
        out = Path(dest_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "app": "daily-desk",
            "schema_version": 1,
            "exported_at": now_iso(),
            "tasks": self.list_tasks("all"),
            "reminders": self.list_reminders(),
            "notes": self.list_notes(),
            "expenses": self.list_expenses(),
        }
        out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return out

    def export_backup_sqlite(self, dest_path: str | Path) -> Path:
        """Create a consistent SQLite snapshot using SQLite's online backup API."""
        out = Path(dest_path)
        if out.resolve(strict=False) == self.path.resolve(strict=False):
            raise ValueError("Choose a different backup filename than the active database.")
        out.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(out))
        try:
            self.conn.backup(target)
        finally:
            target.close()
        return out

    def export_expenses_csv(self, dest_path: str | Path) -> Path:
        """Export expenses to CSV with spreadsheet formula-injection protection."""
        out = Path(dest_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        rows = self.list_expenses()
        with out.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["id", "title", "category", "amount", "expense_date", "note", "created_at"])
            for r in rows:
                writer.writerow([
                    r["id"],
                    _csv_safe(r["title"]),
                    _csv_safe(r["category"]),
                    f"{float(r['amount']):.2f}",
                    _csv_safe(r["expense_date"]),
                    _csv_safe(r["note"]),
                    _csv_safe(r["created_at"]),
                ])
        return out
