"""PySide6 desktop interface for daily-desk (offline, no AI)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QDate, QDateTime, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDateTimeEdit,
    QDoubleSpinBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .database import EXPENSE_CATEGORIES, PRIORITIES, Database, today_iso

APP_STYLE = """
QMainWindow, QWidget {
    background-color: #f4f6f9;
    color: #1f2937;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}
QLabel#AppTitle {
    font-size: 19px;
    font-weight: 700;
    color: #0f172a;
}
QLabel#Subtitle {
    color: #64748b;
    font-size: 12px;
}
QLabel#Banner {
    background-color: #fef3c7;
    color: #92400e;
    border: 1px solid #f59e0b;
    border-radius: 6px;
    padding: 6px 10px;
}
QLabel#SummaryBox {
    background-color: #e0f2fe;
    color: #0c4a6e;
    border: 1px solid #7dd3fc;
    border-radius: 6px;
    padding: 6px 10px;
    font-weight: 600;
}
QLineEdit, QTextEdit, QComboBox, QDateEdit, QDateTimeEdit, QDoubleSpinBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 5px 8px;
}
QLineEdit:focus, QTextEdit:focus {
    border-color: #2563eb;
}
QPushButton {
    background-color: #2563eb;
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1d4ed8;
}
QPushButton#SecondaryBtn {
    background-color: #e2e8f0;
    color: #1e293b;
}
QPushButton#SecondaryBtn:hover {
    background-color: #cbd5e1;
}
QPushButton#DangerBtn {
    background-color: #dc2626;
    color: #ffffff;
}
QPushButton#DangerBtn:hover {
    background-color: #b91c1c;
}
QTableWidget, QListWidget {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    gridline-color: #e2e8f0;
}
QHeaderView::section {
    background-color: #e2e8f0;
    color: #0f172a;
    padding: 5px;
    border: none;
    font-weight: 600;
}
QTabWidget::pane {
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    background-color: #f8fafc;
}
QTabBar::tab {
    background-color: #e2e8f0;
    color: #334155;
    padding: 7px 14px;
    margin-right: 4px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #ffffff;
    color: #2563eb;
}
"""


class MainWindow(QMainWindow):
    """Main desktop window organizing tasks, reminders, notes, and expenses."""

    def __init__(self, db: Database, *, enable_popups: bool = True) -> None:
        super().__init__()
        self.db = db
        self.enable_popups = enable_popups
        self._alerted_reminder_ids: set[int] = set()
        self._current_note_id: int | None = None

        self.setWindowTitle("Daily Desk — Offline Personal Organizer")
        self.resize(980, 640)
        self.setStyleSheet(APP_STYLE)

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        layout.addLayout(self._build_header())

        self.reminder_banner = QLabel("")
        self.reminder_banner.setObjectName("Banner")
        self.reminder_banner.hide()
        layout.addWidget(self.reminder_banner)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_tasks_tab(), "Tasks")
        self.tabs.addTab(self._build_reminders_tab(), "Reminders")
        self.tabs.addTab(self._build_notes_tab(), "Notes")
        self.tabs.addTab(self._build_expenses_tab(), "Expenses")
        self.tabs.addTab(self._build_search_tab(), "Search")
        layout.addWidget(self.tabs)

        self.statusBar().showMessage(f"Offline SQLite DB: {self.db.path}")
        self.setCentralWidget(root)

        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._focus_search)
        QShortcut(QKeySequence("Ctrl+S"), self, activated=self.save_current_note)

        self.refresh_all()

        self.reminder_timer = QTimer(self)
        self.reminder_timer.setInterval(30_000)
        self.reminder_timer.timeout.connect(self.check_due_reminders)
        self.reminder_timer.start()
        self.check_due_reminders()

    # ---------------- Header ----------------

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("Daily Desk")
        title.setObjectName("AppTitle")
        sub = QLabel("Tasks, reminders, notes & expenses — 100% local SQLite (no AI)")
        sub.setObjectName("Subtitle")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        row.addLayout(title_box)
        row.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search everything... (Ctrl+F)")
        self.search_input.setMinimumWidth(260)
        self.search_input.returnPressed.connect(self.run_search)
        row.addWidget(self.search_input)

        search_btn = QPushButton("Search")
        search_btn.setObjectName("SecondaryBtn")
        search_btn.clicked.connect(self.run_search)
        row.addWidget(search_btn)

        export_btn = QPushButton("Export Backup")
        menu = QMenu(export_btn)
        menu.addAction("Export JSON Backup...", self._export_json_dialog)
        menu.addAction("Export SQLite Copy (.db)...", self._export_sqlite_dialog)
        menu.addAction("Export Expenses CSV...", self._export_csv_dialog)
        export_btn.setMenu(menu)
        row.addWidget(export_btn)
        return row

    def _focus_search(self) -> None:
        self.search_input.setFocus()
        self.search_input.selectAll()

    # ---------------- Tasks ----------------

    def _build_tasks_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        form = QHBoxLayout()
        self.task_title = QLineEdit()
        self.task_title.setPlaceholderText("New task title...")
        self.task_details = QLineEdit()
        self.task_details.setPlaceholderText("Optional details...")
        self.task_due = QDateEdit(QDate.currentDate())
        self.task_due.setCalendarPopup(True)
        self.task_due.setDisplayFormat("yyyy-MM-dd")
        self.task_priority = QComboBox()
        self.task_priority.addItems(list(PRIORITIES))
        self.task_priority.setCurrentText("Medium")
        add_btn = QPushButton("Add Task")
        add_btn.clicked.connect(self.add_task_from_ui)

        form.addWidget(self.task_title, 2)
        form.addWidget(self.task_details, 2)
        form.addWidget(self.task_due)
        form.addWidget(self.task_priority)
        form.addWidget(add_btn)
        lay.addLayout(form)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Filter:"))
        self.task_filter = QComboBox()
        self.task_filter.addItems(["all", "open", "done"])
        self.task_filter.currentTextChanged.connect(self.refresh_tasks)
        controls.addWidget(self.task_filter)
        controls.addStretch()
        toggle_btn = QPushButton("Toggle Done")
        toggle_btn.setObjectName("SecondaryBtn")
        toggle_btn.clicked.connect(self.toggle_selected_task)
        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self.delete_selected_task)
        controls.addWidget(toggle_btn)
        controls.addWidget(del_btn)
        lay.addLayout(controls)

        self.tasks_table = QTableWidget(0, 5)
        self.tasks_table.setHorizontalHeaderLabels(["Status", "Title", "Details", "Due", "Priority"])
        self.tasks_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.tasks_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tasks_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tasks_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        lay.addWidget(self.tasks_table)
        return tab

    def add_task_from_ui(self) -> None:
        title = self.task_title.text().strip()
        if not title:
            return
        self.db.add_task(
            title=title,
            details=self.task_details.text(),
            due_date=self.task_due.date().toString("yyyy-MM-dd"),
            priority=self.task_priority.currentText(),
        )
        self.task_title.clear()
        self.task_details.clear()
        self.refresh_tasks()

    def refresh_tasks(self) -> None:
        rows = self.db.list_tasks(self.task_filter.currentText())
        self.tasks_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            status_item = QTableWidgetItem("Done" if r["done"] else "Open")
            status_item.setData(Qt.UserRole, (r["id"], bool(r["done"])))
            self.tasks_table.setItem(i, 0, status_item)
            self.tasks_table.setItem(i, 1, QTableWidgetItem(r["title"]))
            self.tasks_table.setItem(i, 2, QTableWidgetItem(r["details"]))
            self.tasks_table.setItem(i, 3, QTableWidgetItem(r["due_date"]))
            self.tasks_table.setItem(i, 4, QTableWidgetItem(r["priority"]))

    def toggle_selected_task(self) -> None:
        row = self.tasks_table.currentRow()
        if row < 0:
            return
        task_id, is_done = self.tasks_table.item(row, 0).data(Qt.UserRole)
        self.db.set_task_done(task_id, not is_done)
        self.refresh_tasks()

    def delete_selected_task(self) -> None:
        row = self.tasks_table.currentRow()
        if row < 0:
            return
        task_id, _ = self.tasks_table.item(row, 0).data(Qt.UserRole)
        self.db.delete_task(task_id)
        self.refresh_tasks()

    # ---------------- Reminders ----------------

    def _build_reminders_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        form = QHBoxLayout()
        self.rem_title = QLineEdit()
        self.rem_title.setPlaceholderText("Reminder message...")
        self.rem_time = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.rem_time.setCalendarPopup(True)
        self.rem_time.setDisplayFormat("yyyy-MM-dd HH:mm")
        add_btn = QPushButton("Add Reminder")
        add_btn.clicked.connect(self.add_reminder_from_ui)
        form.addWidget(self.rem_title, 3)
        form.addWidget(self.rem_time)
        form.addWidget(add_btn)
        lay.addLayout(form)

        btns = QHBoxLayout()
        btns.addStretch()
        done_btn = QPushButton("Mark Done")
        done_btn.setObjectName("SecondaryBtn")
        done_btn.clicked.connect(self.mark_selected_reminder_done)
        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self.delete_selected_reminder)
        btns.addWidget(done_btn)
        btns.addWidget(del_btn)
        lay.addLayout(btns)

        self.rem_table = QTableWidget(0, 3)
        self.rem_table.setHorizontalHeaderLabels(["Status", "When", "Reminder"])
        self.rem_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.rem_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.rem_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        lay.addWidget(self.rem_table)
        return tab

    def add_reminder_from_ui(self) -> None:
        title = self.rem_title.text().strip()
        if not title:
            return
        self.db.add_reminder(title, self.rem_time.dateTime().toString("yyyy-MM-dd HH:mm"))
        self.rem_title.clear()
        self.refresh_reminders()
        self.check_due_reminders()

    def refresh_reminders(self) -> None:
        rows = self.db.list_reminders()
        self.rem_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            status = QTableWidgetItem("Done" if r["done"] else "Pending")
            status.setData(Qt.UserRole, r["id"])
            self.rem_table.setItem(i, 0, status)
            self.rem_table.setItem(i, 1, QTableWidgetItem(r["remind_at"]))
            self.rem_table.setItem(i, 2, QTableWidgetItem(r["title"]))

    def mark_selected_reminder_done(self) -> None:
        row = self.rem_table.currentRow()
        if row < 0:
            return
        rem_id = self.rem_table.item(row, 0).data(Qt.UserRole)
        self.db.set_reminder_done(rem_id, True)
        self.refresh_reminders()
        self.check_due_reminders()

    def delete_selected_reminder(self) -> None:
        row = self.rem_table.currentRow()
        if row < 0:
            return
        rem_id = self.rem_table.item(row, 0).data(Qt.UserRole)
        self.db.delete_reminder(rem_id)
        self.refresh_reminders()
        self.check_due_reminders()

    def check_due_reminders(self) -> None:
        due = self.db.due_reminders()
        if not due:
            self.reminder_banner.hide()
            return
        titles = ", ".join(r["title"] for r in due[:3])
        extra = f" (+{len(due) - 3} more)" if len(due) > 3 else ""
        self.reminder_banner.setText(f"Due reminder(s): {titles}{extra}")
        self.reminder_banner.show()

        if self.enable_popups:
            fresh = [r for r in due if r["id"] not in self._alerted_reminder_ids]
            if fresh:
                for r in fresh:
                    self._alerted_reminder_ids.add(r["id"])
                lines = "\n".join(f"- {r['title']} ({r['remind_at']})" for r in fresh)
                QMessageBox.information(self, "Due Reminder", lines)

    # ---------------- Notes ----------------

    def _build_notes_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        splitter = QSplitter(Qt.Horizontal)

        left = QWidget()
        l_lay = QVBoxLayout(left)
        self.notes_list = QListWidget()
        self.notes_list.currentItemChanged.connect(self._load_selected_note)
        new_btn = QPushButton("New Note")
        new_btn.clicked.connect(self._new_note_editor)
        l_lay.addWidget(new_btn)
        l_lay.addWidget(self.notes_list)

        right = QWidget()
        r_lay = QVBoxLayout(right)
        self.note_title = QLineEdit()
        self.note_title.setPlaceholderText("Note title...")
        self.note_tags = QLineEdit()
        self.note_tags.setPlaceholderText("Tags (comma separated, optional)...")
        self.note_body = QTextEdit()
        self.note_body.setPlaceholderText("Write your note here... (Ctrl+S to save)")

        actions = QHBoxLayout()
        actions.addStretch()
        save_btn = QPushButton("Save Note")
        save_btn.clicked.connect(self.save_current_note)
        del_btn = QPushButton("Delete Note")
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self.delete_current_note)
        actions.addWidget(save_btn)
        actions.addWidget(del_btn)

        r_lay.addWidget(self.note_title)
        r_lay.addWidget(self.note_tags)
        r_lay.addWidget(self.note_body, 1)
        r_lay.addLayout(actions)

        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setSizes([250, 650])
        lay.addWidget(splitter)
        return tab

    def _new_note_editor(self) -> None:
        self._current_note_id = None
        self.notes_list.clearSelection()
        self.note_title.clear()
        self.note_tags.clear()
        self.note_body.clear()
        self.note_title.setFocus()

    def _load_selected_note(self, current: QListWidgetItem | None) -> None:
        if current is None:
            return
        data = current.data(Qt.UserRole)
        self._current_note_id = data["id"]
        self.note_title.setText(data["title"])
        self.note_tags.setText(data["tags"])
        self.note_body.setPlainText(data["body"])

    def save_current_note(self) -> None:
        title = self.note_title.text().strip()
        if not title:
            return
        if self._current_note_id is None:
            self._current_note_id = self.db.add_note(
                title=title, body=self.note_body.toPlainText(), tags=self.note_tags.text()
            )
        else:
            self.db.update_note(
                self._current_note_id,
                title=title,
                body=self.note_body.toPlainText(),
                tags=self.note_tags.text(),
            )
        self.refresh_notes()
        self.statusBar().showMessage("Note saved.", 3000)

    def delete_current_note(self) -> None:
        if self._current_note_id is None:
            return
        self.db.delete_note(self._current_note_id)
        self._new_note_editor()
        self.refresh_notes()

    def refresh_notes(self) -> None:
        rows = self.db.list_notes()
        self.notes_list.blockSignals(True)
        self.notes_list.clear()
        for r in rows:
            item = QListWidgetItem(r["title"])
            item.setData(Qt.UserRole, r)
            self.notes_list.addItem(item)
        self.notes_list.blockSignals(False)

    # ---------------- Expenses ----------------

    def _build_expenses_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)

        form = QHBoxLayout()
        self.exp_title = QLineEdit()
        self.exp_title.setPlaceholderText("Item / description...")
        self.exp_category = QComboBox()
        self.exp_category.addItems(list(EXPENSE_CATEGORIES))
        self.exp_amount = QDoubleSpinBox()
        self.exp_amount.setRange(0.0, 1_000_000.0)
        self.exp_amount.setDecimals(2)
        self.exp_amount.setPrefix("")
        self.exp_date = QDateEdit(QDate.currentDate())
        self.exp_date.setCalendarPopup(True)
        self.exp_date.setDisplayFormat("yyyy-MM-dd")
        self.exp_note = QLineEdit()
        self.exp_note.setPlaceholderText("Optional note...")
        add_btn = QPushButton("Add Expense")
        add_btn.clicked.connect(self.add_expense_from_ui)

        form.addWidget(self.exp_title, 2)
        form.addWidget(self.exp_category)
        form.addWidget(self.exp_amount)
        form.addWidget(self.exp_date)
        form.addWidget(self.exp_note, 2)
        form.addWidget(add_btn)
        lay.addLayout(form)

        top_bar = QHBoxLayout()
        self.exp_summary_label = QLabel("Total: 0.00")
        self.exp_summary_label.setObjectName("SummaryBox")
        top_bar.addWidget(self.exp_summary_label, 1)
        del_btn = QPushButton("Delete Selected")
        del_btn.setObjectName("DangerBtn")
        del_btn.clicked.connect(self.delete_selected_expense)
        top_bar.addWidget(del_btn)
        lay.addLayout(top_bar)

        self.exp_table = QTableWidget(0, 5)
        self.exp_table.setHorizontalHeaderLabels(["Date", "Title", "Category", "Amount", "Note"])
        self.exp_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.exp_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.exp_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.exp_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        lay.addWidget(self.exp_table)
        return tab

    def add_expense_from_ui(self) -> None:
        title = self.exp_title.text().strip()
        if not title:
            return
        self.db.add_expense(
            title=title,
            amount=self.exp_amount.value(),
            category=self.exp_category.currentText(),
            expense_date=self.exp_date.date().toString("yyyy-MM-dd"),
            note=self.exp_note.text(),
        )
        self.exp_title.clear()
        self.exp_note.clear()
        self.exp_amount.setValue(0.0)
        self.refresh_expenses()

    def delete_selected_expense(self) -> None:
        row = self.exp_table.currentRow()
        if row < 0:
            return
        exp_id = self.exp_table.item(row, 0).data(Qt.UserRole)
        self.db.delete_expense(exp_id)
        self.refresh_expenses()

    def refresh_expenses(self) -> None:
        rows = self.db.list_expenses()
        self.exp_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            d_item = QTableWidgetItem(r["expense_date"])
            d_item.setData(Qt.UserRole, r["id"])
            self.exp_table.setItem(i, 0, d_item)
            self.exp_table.setItem(i, 1, QTableWidgetItem(r["title"]))
            self.exp_table.setItem(i, 2, QTableWidgetItem(r["category"]))
            self.exp_table.setItem(i, 3, QTableWidgetItem(f"{float(r['amount']):.2f}"))
            self.exp_table.setItem(i, 4, QTableWidgetItem(r["note"]))

        summary = self.db.expense_summary()
        breakdown = " | ".join(f"{k}: {v:.2f}" for k, v in summary["by_category"].items())
        text = f"Total Spent: {summary['total']:.2f}"
        if breakdown:
            text += f"   ({breakdown})"
        self.exp_summary_label.setText(text)

    # ---------------- Search ----------------

    def _build_search_tab(self) -> QWidget:
        tab = QWidget()
        lay = QVBoxLayout(tab)
        self.search_status = QLabel("Type a keyword in the top search bar to search tasks, reminders, notes, and expenses.")
        self.search_status.setObjectName("Subtitle")
        lay.addWidget(self.search_status)

        self.search_table = QTableWidget(0, 4)
        self.search_table.setHorizontalHeaderLabels(["Section", "Title", "Snippet", "Date"])
        self.search_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.search_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.search_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.search_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.search_table.cellDoubleClicked.connect(self._jump_from_search)
        lay.addWidget(self.search_table)
        return tab

    def run_search(self) -> None:
        query = self.search_input.text().strip()
        hits = self.db.search_all(query)
        self.search_table.setRowCount(len(hits))
        for i, h in enumerate(hits):
            self.search_table.setItem(i, 0, QTableWidgetItem(h["section"]))
            self.search_table.setItem(i, 1, QTableWidgetItem(h["title"]))
            self.search_table.setItem(i, 2, QTableWidgetItem(h["snippet"]))
            self.search_table.setItem(i, 3, QTableWidgetItem(h["date"]))
        self.search_status.setText(f"{len(hits)} result(s) for '{query}'." if query else "Enter a search keyword.")
        self.tabs.setCurrentIndex(4)

    def _jump_from_search(self, row: int, _col: int) -> None:
        section = self.search_table.item(row, 0).text()
        mapping = {"Task": 0, "Reminder": 1, "Note": 2, "Expense": 3}
        if section in mapping:
            self.tabs.setCurrentIndex(mapping[section])

    # ---------------- Export ----------------

    def _default_backup_name(self, ext: str) -> str:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return f"daily_desk_backup_{stamp}.{ext}"

    def _export_json_dialog(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "Export JSON Backup", self._default_backup_name("json"), "JSON (*.json)")
        if not dest:
            return
        saved = self.db.export_backup_json(dest)
        self.statusBar().showMessage(f"Exported JSON backup: {saved}", 5000)

    def _export_sqlite_dialog(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "Export SQLite Copy", self._default_backup_name("db"), "SQLite (*.db)")
        if not dest:
            return
        saved = self.db.export_backup_sqlite(dest)
        self.statusBar().showMessage(f"Exported SQLite copy: {saved}", 5000)

    def _export_csv_dialog(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "Export Expenses CSV", f"expenses_{today_iso()}.csv", "CSV (*.csv)")
        if not dest:
            return
        saved = self.db.export_expenses_csv(dest)
        self.statusBar().showMessage(f"Exported expenses CSV: {saved}", 5000)

    # ---------------- Refresh & Close ----------------

    def refresh_all(self) -> None:
        self.refresh_tasks()
        self.refresh_reminders()
        self.refresh_notes()
        self.refresh_expenses()

    def closeEvent(self, event: QCloseEvent) -> None:
        self.reminder_timer.stop()
        self.db.close()
        super().closeEvent(event)
