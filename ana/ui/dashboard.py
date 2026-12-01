"""Blade Runner 2049 Sci-Fi Dashboard for Ana: conversations, task log & memory."""

from __future__ import annotations

import logging

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ana.core.history_db import HistoryDB
from ana.core.memory import MemoryStore
from ana.core.training import SituationTrainer
from ana.ui import theme

log = logging.getLogger(__name__)

DASHBOARD_WIDTH = 780
DASHBOARD_HEIGHT = 560

_DASHBOARD_STYLE = f"""
QWidget#dashboardRoot {{
    background: rgba(11, 8, 22, 242);
    border: 2px solid {theme.ACCENT};
    border-radius: 14px;
}}
QLabel#dashTitle {{
    color: {theme.ACCENT};
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 13px;
    font-weight: bold;
    letter-spacing: 2px;
}}
QLabel#dashSub {{
    color: {theme.BORDER};
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 10px;
    letter-spacing: 1px;
}}
QFrame#telemetryCard {{
    background: rgba(26, 19, 48, 200);
    border: 1px solid #3c2c66;
    border-radius: 8px;
}}
QLabel#telemetryVal {{
    color: {theme.ACCENT};
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 18px;
    font-weight: bold;
}}
QLabel#telemetryKey {{
    color: {theme.TEXT_DIM};
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 10px;
    letter-spacing: 1px;
}}
QLineEdit#dashSearch {{
    background: {theme.BACKGROUND_ALT};
    color: {theme.TEXT};
    border: 1px solid {theme.BORDER};
    border-radius: 8px;
    padding: 8px 12px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 12px;
}}
QLineEdit#dashSearch:focus {{
    border: 1px solid {theme.ACCENT};
}}
QTabWidget::pane {{
    border: 1px solid #352757;
    border-radius: 8px;
    background: rgba(18, 13, 34, 210);
}}
QTabBar::tab {{
    background: {theme.BACKGROUND_ALT};
    color: {theme.TEXT_DIM};
    border: 1px solid #352757;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 7px 16px;
    margin-right: 4px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 11px;
    letter-spacing: 1px;
}}
QTabBar::tab:selected {{
    background: rgba(94, 242, 255, 0.16);
    color: {theme.ACCENT};
    border: 1px solid {theme.ACCENT};
    border-bottom: none;
}}
QListWidget {{
    background: transparent;
    color: {theme.TEXT};
    border: none;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 12px;
    outline: none;
}}
QListWidget::item {{
    padding: 8px 10px;
    border-bottom: 1px solid rgba(94, 242, 255, 0.08);
}}
QListWidget::item:selected {{
    background: rgba(255, 79, 216, 0.16);
    color: {theme.TEXT};
}}
QPushButton#dashBtn {{
    background: {theme.BACKGROUND_ALT};
    color: {theme.ACCENT};
    border: 1px solid {theme.ACCENT};
    border-radius: 6px;
    padding: 5px 12px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 11px;
}}
QPushButton#dashBtn:hover {{
    background: {theme.ACCENT};
    color: {theme.BACKGROUND};
}}
QPushButton#dashClose {{
    background: transparent;
    color: {theme.TEXT_DIM};
    border: none;
    font-size: 15px;
    padding: 2px 6px;
}}
QPushButton#dashClose:hover {{
    color: {theme.BORDER};
}}
"""


class DashboardWindow(QWidget):
    """Blade Runner 2049 Wallace-style Sci-Fi Archive & Telemetry Dashboard."""

    closed = pyqtSignal()

    def __init__(
        self,
        history_db: HistoryDB,
        memory: MemoryStore,
        trainer: SituationTrainer,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._db = history_db
        self._memory = memory
        self._trainer = trainer
        self._drag_offset: QPoint | None = None

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("ANA // WALLACE ARCHIVE TERMINAL")
        self.resize(DASHBOARD_WIDTH, DASHBOARD_HEIGHT)

        self._build_ui()
        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.timeout.connect(self.refresh)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        root = QWidget(self)
        root.setObjectName("dashboardRoot")
        root.setStyleSheet(_DASHBOARD_STYLE)
        outer.addWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # Header bar
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel("WALLACE CORP // EMANATOR ARCHIVE [JOI-2049]", root)
        title.setObjectName("dashTitle")
        sub = QLabel("CONVERSATION MEMORY · TASK TELEMETRY · NEURAL DISTILLATION", root)
        sub.setObjectName("dashSub")
        title_box.addWidget(title)
        title_box.addWidget(sub)
        header.addLayout(title_box)
        header.addStretch(1)

        refresh_btn = QPushButton("SYNC", root)
        refresh_btn.setObjectName("dashBtn")
        refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_btn.clicked.connect(self.refresh)
        header.addWidget(refresh_btn)

        close_btn = QPushButton("✕", root)
        close_btn.setObjectName("dashClose")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        header.addWidget(close_btn)
        layout.addLayout(header)

        # Telemetry strip
        telemetry_row = QHBoxLayout()
        telemetry_row.setSpacing(8)
        self._stat_convs = self._make_stat_card(root, "CONVERSATIONS")
        self._stat_tasks = self._make_stat_card(root, "TASKS PERFORMED")
        self._stat_facts = self._make_stat_card(root, "MEMORY FACTS")
        self._stat_loops = self._make_stat_card(root, "OPEN LOOPS")
        for card, _ in (
            self._stat_convs,
            self._stat_tasks,
            self._stat_facts,
            self._stat_loops,
        ):
            telemetry_row.addWidget(card)
        layout.addLayout(telemetry_row)

        # Search input
        self._search = QLineEdit(root)
        self._search.setObjectName("dashSearch")
        self._search.setPlaceholderText("SEARCH ARCHIVES // conversations, tasks, memory, people...")
        self._search.textChanged.connect(lambda _: self._search_timer.start(120))
        layout.addWidget(self._search)

        # Tabs
        self._tabs = QTabWidget(root)
        self._conv_list = QListWidget(root)
        self._conv_list.setWordWrap(True)
        self._task_list = QListWidget(root)
        self._task_list.setWordWrap(True)
        self._mem_tab = QWidget(root)
        mem_layout = QVBoxLayout(self._mem_tab)
        mem_layout.setContentsMargins(0, 0, 0, 0)
        mem_layout.setSpacing(6)
        self._mem_list = QListWidget(self._mem_tab)
        self._mem_list.setWordWrap(True)
        mem_layout.addWidget(self._mem_list, 1)

        mem_btns = QHBoxLayout()
        mem_btns.setContentsMargins(6, 0, 6, 6)
        mem_btns.setSpacing(6)
        add_fact_btn = QPushButton("+ ADD FACT", self._mem_tab)
        add_fact_btn.setObjectName("dashBtn")
        add_fact_btn.clicked.connect(self._add_fact)
        edit_fact_btn = QPushButton("EDIT SELECTED", self._mem_tab)
        edit_fact_btn.setObjectName("dashBtn")
        edit_fact_btn.clicked.connect(self._edit_selected_memory)
        del_fact_btn = QPushButton("DELETE SELECTED", self._mem_tab)
        del_fact_btn.setObjectName("dashBtn")
        del_fact_btn.clicked.connect(self._delete_selected_memory)
        mem_btns.addWidget(add_fact_btn)
        mem_btns.addWidget(edit_fact_btn)
        mem_btns.addWidget(del_fact_btn)
        mem_btns.addStretch(1)
        mem_layout.addLayout(mem_btns)

        self._tabs.addTab(self._conv_list, "CHAT ARCHIVE")
        self._tabs.addTab(self._task_list, "TASK LOG")
        self._tabs.addTab(self._mem_tab, "MEMORY & TRAINING")
        layout.addWidget(self._tabs, 1)

    @staticmethod
    def _make_stat_card(parent: QWidget, label: str) -> tuple[QFrame, QLabel]:
        card = QFrame(parent)
        card.setObjectName("telemetryCard")
        box = QVBoxLayout(card)
        box.setContentsMargins(10, 6, 10, 6)
        box.setSpacing(1)
        val = QLabel("0", card)
        val.setObjectName("telemetryVal")
        key = QLabel(label, card)
        key.setObjectName("telemetryKey")
        box.addWidget(val)
        box.addWidget(key)
        return card, val

    def open_and_refresh(self, query: str = "") -> None:
        if query:
            self._search.setText(query)
        self.refresh()
        self._center_on_screen()
        self.show()
        self.raise_()
        self.activateWindow()

    def _center_on_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.move(
            geo.center().x() - self.width() // 2,
            geo.center().y() - self.height() // 2,
        )

    def refresh(self) -> None:
        query = self._search.text().strip()
        stats = self._db.stats()
        facts = self._memory.facts()
        loops = self._memory.open_loops()

        self._stat_convs[1].setText(str(stats["conversations"]))
        self._stat_tasks[1].setText(str(stats["tasks"]))
        self._stat_facts[1].setText(str(len(facts)))
        self._stat_loops[1].setText(str(len(loops)))

        # Populate conversations
        self._conv_list.clear()
        convs = self._db.search_conversations(query, limit=250)
        if not convs:
            self._conv_list.addItem("No archived conversations yet.")
        else:
            for rec in convs:
                speaker = "YOU" if rec.role == "user" else "ANA [JOI]"
                item = QListWidgetItem(
                    f"[{rec.timestamp}] {speaker} ({rec.emotion}):\n  {rec.text}"
                )
                self._conv_list.addItem(item)

        # Populate tasks
        self._task_list.clear()
        tasks = self._db.search_tasks(query, limit=250)
        if not tasks:
            self._task_list.addItem("No executed tasks recorded yet.")
        else:
            for t in tasks:
                badge = "OK" if t.ok else "FAIL"
                target_part = f" -> {t.target}" if t.target else ""
                summary_part = f"\n  {t.summary}" if t.summary else ""
                item = QListWidgetItem(
                    f"[{t.timestamp}] [{badge}] {t.action.upper()}{target_part} ({t.duration_ms}ms){summary_part}"
                )
                self._task_list.addItem(item)

        # Populate memory & training
        self._mem_list.clear()
        q_lower = query.lower()
        entries: list[tuple[str, tuple[str, object] | None]] = []
        if self._memory.user_name():
            entries.append((f"[USER] Name: {self._memory.user_name()}", None))
        for idx, f in enumerate(facts):
            entries.append((f"[FACT] {f}", ("fact", idx)))
        for m in self._memory.micro_details():
            entries.append((f"[MICRO-DETAIL] {m}", None))
        for person, ctx in self._memory.people().items():
            entries.append((f"[PERSON] {person}: {ctx}", ("person", person)))
        for pat in self._memory.patterns():
            entries.append((f"[PATTERN] {pat}", None))
        for idx, loop in enumerate(loops):
            entries.append((f"[OPEN LOOP] {loop}", ("loop", idx)))
        for lesson in self._trainer.all_lessons():
            entries.append(
                (f"[TRAINED // {lesson.get('subreddit', 'self')}] {lesson.get('insight', '')}", None)
            )

        filtered = [(txt, meta) for txt, meta in entries if not q_lower or q_lower in txt.lower()]
        if not filtered:
            self._mem_list.addItem("No memory or trained insights matching query.")
        else:
            for txt, meta in filtered:
                item = QListWidgetItem(txt)
                if meta is not None:
                    item.setData(Qt.ItemDataRole.UserRole, meta)
                self._mem_list.addItem(item)

    def _add_fact(self) -> None:
        text, ok = QInputDialog.getText(self, "Add Memory Fact", "Fact to remember:")
        if ok and text.strip() and self._memory.add_fact(text.strip()):
            self.refresh()

    def _edit_selected_memory(self) -> None:
        item = self._mem_list.currentItem()
        if item is None:
            return
        meta = item.data(Qt.ItemDataRole.UserRole)
        if not meta or meta[0] != "fact":
            return
        idx = int(meta[1])
        current = self._memory.facts()[idx] if 0 <= idx < len(self._memory.facts()) else ""
        text, ok = QInputDialog.getText(self, "Edit Memory Fact", "Update fact:", text=current)
        if ok and text.strip() and self._memory.update_fact(idx, text.strip()):
            self.refresh()

    def _delete_selected_memory(self) -> None:
        item = self._mem_list.currentItem()
        if item is None:
            return
        meta = item.data(Qt.ItemDataRole.UserRole)
        if not meta:
            return
        kind, ident = meta
        changed = False
        if kind == "fact":
            changed = self._memory.delete_fact(int(ident))
        elif kind == "person":
            changed = self._memory.delete_person(str(ident))
        elif kind == "loop":
            changed = self._memory.delete_open_loop(int(ident))
        if changed:
            self.refresh()

    # Dragging
    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        event.accept()
