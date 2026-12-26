# daily-desk

A clean, **100% offline desktop organizer** built with **PySide6** and Python's built-in **SQLite** — **no AI, no cloud, no API keys**.

Manage your **tasks**, **reminders**, **notes**, and **expenses** in one window, with cross-table search and one-click backup export.

## Features
- **Tasks:** Title, details, due date, priority (`Low`/`Medium`/`High`), filter (`all`/`open`/`done`), toggle done, delete.
- **Reminders:** Scheduled date & time with a 30-second local check that shows an in-app banner and popup when due.
- **Notes:** Split-pane editor with title, tags, body, and `Ctrl+S` save shortcut.
- **Expenses:** Amount, category, date, note, plus a live total and per-category breakdown.
- **Global Search (`Ctrl+F`):** Searches across tasks, reminders, notes, and expenses using safe parameterized SQL (`LIKE ... ESCAPE`). Double-click a result to jump to its tab.
- **Backup Export:**
  - Full **JSON** backup
  - Consistent **SQLite `.db` snapshot** (via `sqlite3.Connection.backup`)
  - **Expenses CSV** (with formula-injection neutralization)

## Setup & Run
```powershell
pip install -r requirements.txt
python -m daily_desk.main
```
By default, your database lives outside the repository at `~/.daily_desk/daily_desk.db` (override with `--db path\to\file.db` or `DAILY_DESK_DB`).

## Tests
```powershell
python -m unittest discover -s tests -v
```

## License
MIT — see [LICENSE](LICENSE).
