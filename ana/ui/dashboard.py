"""Blade Runner 2049 Sci-Fi Dashboard for Ana: 8-tab sidebar terminal."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QMouseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ana.core.config import Config
from ana.core.history_db import HistoryDB
from ana.core.memory import MemoryStore
from ana.core.training import SituationTrainer
from ana.ui import theme

log = logging.getLogger(__name__)

DASHBOARD_WIDTH = 920
DASHBOARD_HEIGHT = 620

SIDEBAR_TABS: tuple[str, ...] = (
    "Overview",
    "Chat History",
    "Memory",
    "Storage",
    "System",
    "Forensics",
    "Token Usage",
    "Settings",
)

_DASHBOARD_STYLE = f"""
QWidget#dashboardRoot {{
    background: rgba(15, 11, 26, 245);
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
QFrame#sidebar {{
    background: rgba(20, 14, 38, 220);
    border: 1px solid #352757;
    border-radius: 10px;
}}
QPushButton#navBtn {{
    background: transparent;
    color: {theme.TEXT_DIM};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 9px 12px;
    text-align: left;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 11px;
    letter-spacing: 0.5px;
}}
QPushButton#navBtn:hover {{
    color: {theme.TEXT};
    border: 1px solid rgba(94, 242, 255, 0.35);
    background: rgba(94, 242, 255, 0.08);
}}
QPushButton#navBtn:checked {{
    background: rgba(255, 79, 216, 0.18);
    color: {theme.ACCENT};
    border: 1px solid {theme.BORDER};
    font-weight: bold;
}}
QFrame#telemetryCard, QFrame#memoryCard {{
    background: rgba(26, 19, 48, 215);
    border: 1px solid #3c2c66;
    border-radius: 8px;
}}
QLabel#telemetryVal {{
    color: {theme.ACCENT};
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 17px;
    font-weight: bold;
}}
QLabel#telemetryKey {{
    color: {theme.TEXT_DIM};
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 10px;
    letter-spacing: 1px;
}}
QLabel#sectionHeader {{
    color: {theme.ACCENT};
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 12px;
    font-weight: bold;
    letter-spacing: 1px;
}}
QLabel#badgeReadOnly {{
    background: rgba(94, 242, 255, 0.14);
    color: {theme.ACCENT};
    border: 1px solid {theme.ACCENT};
    border-radius: 5px;
    padding: 2px 8px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 10px;
    font-weight: bold;
}}
QLineEdit#dashSearch {{
    background: {theme.BACKGROUND_ALT};
    color: {theme.TEXT};
    border: 1px solid {theme.BORDER};
    border-radius: 8px;
    padding: 7px 12px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 12px;
}}
QLineEdit#dashSearch:focus {{
    border: 1px solid {theme.ACCENT};
}}
QListWidget, QTextEdit {{
    background: rgba(18, 13, 34, 210);
    color: {theme.TEXT};
    border: 1px solid #352757;
    border-radius: 8px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 12px;
    outline: none;
}}
QListWidget::item {{
    padding: 7px 10px;
    border-bottom: 1px solid rgba(94, 242, 255, 0.08);
}}
QListWidget::item:selected {{
    background: rgba(255, 79, 216, 0.18);
    color: {theme.TEXT};
}}
QScrollArea {{
    background: transparent;
    border: none;
}}
QPushButton#dashBtn {{
    background: {theme.BACKGROUND_ALT};
    color: {theme.ACCENT};
    border: 1px solid {theme.ACCENT};
    border-radius: 6px;
    padding: 5px 11px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 11px;
}}
QPushButton#dashBtn:hover {{
    background: {theme.ACCENT};
    color: {theme.BACKGROUND};
}}
QPushButton#dashDangerBtn {{
    background: rgba(255, 79, 216, 0.12);
    color: {theme.BORDER};
    border: 1px solid {theme.BORDER};
    border-radius: 6px;
    padding: 5px 11px;
    font-family: 'Consolas', 'Cascadia Mono', monospace;
    font-size: 11px;
}}
QPushButton#dashDangerBtn:hover {{
    background: {theme.BORDER};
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
    """Blade Runner 2049 Sci-Fi Sidebar Dashboard for Ana."""

    closed = pyqtSignal()
    action_requested = pyqtSignal(str, str)  # (action_name, argument)

    def __init__(
        self,
        history_db: HistoryDB,
        memory: MemoryStore,
        trainer: SituationTrainer,
        config: Config | None = None,
        usage_tracker=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._db = history_db
        self._memory = memory
        self._trainer = trainer
        self._config = config
        self._usage = usage_tracker
        self._drag_offset: QPoint | None = None
        self._current_state = "SLEEPING"
        self._mic_status = "Ready"
        self._nav_buttons: dict[str, QPushButton] = {}
        self._tab_indices: dict[str, int] = {}

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("ANA // EMANATOR DASHBOARD")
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

        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(14, 12, 14, 12)
        main_layout.setSpacing(10)

        # Header
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        title = QLabel("ANA // EMANATOR TERMINAL [JOI-2049]", root)
        title.setObjectName("dashTitle")
        sub = QLabel("MEMORY · ARCHIVE · HARDWARE · FORENSICS · TELEMETRY", root)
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
        main_layout.addLayout(header)

        # Body: Sidebar + Stacked Pages
        body = QHBoxLayout()
        body.setSpacing(12)

        sidebar = QFrame(root)
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(168)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(8, 10, 8, 10)
        sb_layout.setSpacing(4)

        self._stack = QStackedWidget(root)

        pages = {
            "Overview": self._build_overview_page(root),
            "Chat History": self._build_chat_page(root),
            "Memory": self._build_memory_page(root),
            "Storage": self._build_storage_page(root),
            "System": self._build_system_page(root),
            "Forensics": self._build_forensics_page(root),
            "Token Usage": self._build_usage_page(root),
            "Settings": self._build_settings_page(root),
        }

        for idx, name in enumerate(SIDEBAR_TABS):
            btn = QPushButton(name, sidebar)
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, tab=name: self.switch_tab(tab))
            sb_layout.addWidget(btn)
            self._nav_buttons[name] = btn
            self._tab_indices[name] = idx
            self._stack.addWidget(pages[name])

        sb_layout.addStretch(1)
        body.addWidget(sidebar)
        body.addWidget(self._stack, 1)
        main_layout.addLayout(body, 1)

        self.switch_tab("Overview")

    def switch_tab(self, name: str) -> None:
        idx = self._tab_indices.get(name, 0)
        self._stack.setCurrentIndex(idx)
        for tab_name, btn in self._nav_buttons.items():
            btn.setChecked(tab_name == name)

    # ── Page builders ────────────────────────────────────────────────────────

    def _build_overview_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)

        cards = QHBoxLayout()
        cards.setSpacing(8)
        self._ov_state_card, self._ov_state_val = self._make_stat_card(page, "STATE")
        self._ov_mic_card, self._ov_mic_val = self._make_stat_card(page, "MICROPHONE")
        self._ov_tokens_card, self._ov_tokens_val = self._make_stat_card(page, "TODAY TOKENS")
        self._ov_convs_card, self._ov_convs_val = self._make_stat_card(page, "ARCHIVED TURNS")
        for c in (self._ov_state_card, self._ov_mic_card, self._ov_tokens_card, self._ov_convs_card):
            cards.addWidget(c)
        lay.addLayout(cards)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(8)
        for label, act, arg in (
            ("Storage Health", "storage_health", ""),
            ("Temperatures", "temperatures", ""),
            ("System Specs", "system_specs", ""),
            ("Export Chats", "export_chats", ""),
        ):
            b = QPushButton(label, page)
            b.setObjectName("dashBtn")
            if act == "export_chats":
                b.clicked.connect(self._export_chats_markdown)
            else:
                b.clicked.connect(lambda _c=False, a=act, g=arg: self.action_requested.emit(a, g))
            quick_row.addWidget(b)
        quick_row.addStretch(1)
        lay.addLayout(quick_row)

        lbl = QLabel("RECENT ACTIONS", page)
        lbl.setObjectName("sectionHeader")
        lay.addWidget(lbl)

        self._ov_tasks_list = QListWidget(page)
        self._ov_tasks_list.setWordWrap(True)
        lay.addWidget(self._ov_tasks_list, 1)
        return page

    def _build_chat_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self._search = QLineEdit(page)
        self._search.setObjectName("dashSearch")
        self._search.setPlaceholderText("FTS5 SEARCH // conversations, keywords, emotions...")
        self._search.textChanged.connect(lambda _: self._search_timer.start(120))
        top.addWidget(self._search, 1)

        export_btn = QPushButton("Export MD", page)
        export_btn.setObjectName("dashBtn")
        export_btn.clicked.connect(self._export_chats_markdown)
        top.addWidget(export_btn)

        del_btn = QPushButton("Delete Selected", page)
        del_btn.setObjectName("dashDangerBtn")
        del_btn.clicked.connect(self._delete_selected_chat)
        top.addWidget(del_btn)
        lay.addLayout(top)

        self._conv_list = QListWidget(page)
        self._conv_list.setWordWrap(True)
        lay.addWidget(self._conv_list, 1)
        return page

    def _build_memory_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        lbl = QLabel("STORED MEMORY CARDS", page)
        lbl.setObjectName("sectionHeader")
        bar.addWidget(lbl)
        bar.addStretch(1)

        add_btn = QPushButton("+ Add Fact", page)
        add_btn.setObjectName("dashBtn")
        add_btn.clicked.connect(self._add_fact)
        bar.addWidget(add_btn)

        clear_btn = QPushButton("Clear All", page)
        clear_btn.setObjectName("dashDangerBtn")
        clear_btn.clicked.connect(self._clear_all_memory)
        bar.addWidget(clear_btn)
        lay.addLayout(bar)

        self._mem_scroll = QScrollArea(page)
        self._mem_scroll.setWidgetResizable(True)
        self._mem_container = QWidget(self._mem_scroll)
        self._mem_cards_layout = QVBoxLayout(self._mem_container)
        self._mem_cards_layout.setContentsMargins(2, 2, 2, 2)
        self._mem_cards_layout.setSpacing(6)
        self._mem_scroll.setWidget(self._mem_container)
        lay.addWidget(self._mem_scroll, 1)
        return page

    def _build_storage_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        lbl = QLabel("STORAGE HEALTH & VOLUMES", page)
        lbl.setObjectName("sectionHeader")
        top.addWidget(lbl)
        top.addStretch(1)
        btn = QPushButton("Open Storage Dialog", page)
        btn.setObjectName("dashBtn")
        btn.clicked.connect(lambda: self.action_requested.emit("storage_health", ""))
        top.addWidget(btn)
        lay.addLayout(top)

        self._storage_text = QTextEdit(page)
        self._storage_text.setReadOnly(True)
        lay.addWidget(self._storage_text, 1)
        return page

    def _build_system_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        lbl = QLabel("SYSTEM PROPERTIES & TEMPERATURES", page)
        lbl.setObjectName("sectionHeader")
        top.addWidget(lbl)
        top.addStretch(1)
        b_temp = QPushButton("Temps Dialog", page)
        b_temp.setObjectName("dashBtn")
        b_temp.clicked.connect(lambda: self.action_requested.emit("temperatures", ""))
        b_sys = QPushButton("System Dialog", page)
        b_sys.setObjectName("dashBtn")
        b_sys.clicked.connect(lambda: self.action_requested.emit("system_specs", ""))
        top.addWidget(b_temp)
        top.addWidget(b_sys)
        lay.addLayout(top)

        self._system_text = QTextEdit(page)
        self._system_text.setReadOnly(True)
        lay.addWidget(self._system_text, 1)
        return page

    def _build_forensics_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        lbl = QLabel("DIGITAL FORENSICS", page)
        lbl.setObjectName("sectionHeader")
        badge = QLabel("READ-ONLY", page)
        badge.setObjectName("badgeReadOnly")
        top.addWidget(lbl)
        top.addWidget(badge)
        top.addStretch(1)
        for btn_lbl, arg in (
            ("Persistence Check", "persistence"),
            ("Process Audit", "processes"),
            ("Timeline", "timeline"),
            ("Event Logs", "events"),
        ):
            b = QPushButton(btn_lbl, page)
            b.setObjectName("dashBtn")
            b.clicked.connect(lambda _c=False, g=arg: self.action_requested.emit("forensic_inspect", g))
            top.addWidget(b)
        lay.addLayout(top)

        self._forensics_list = QListWidget(page)
        self._forensics_list.setWordWrap(True)
        lay.addWidget(self._forensics_list, 1)
        return page

    def _build_usage_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        top = QHBoxLayout()
        lbl = QLabel("API TOKEN & AUDIO USAGE", page)
        lbl.setObjectName("sectionHeader")
        top.addWidget(lbl)
        top.addStretch(1)
        self._usage_range = QComboBox(page)
        self._usage_range.addItems(["Today", "7 Days", "30 Days", "All Time"])
        self._usage_range.currentIndexChanged.connect(lambda _: self._refresh_usage_tab())
        top.addWidget(self._usage_range)
        self._usage_export_btn = QPushButton("Export CSV", page)
        self._usage_export_btn.setObjectName("dashBtn")
        self._usage_export_btn.clicked.connect(self._export_usage_csv)
        top.addWidget(self._usage_export_btn)
        lay.addLayout(top)

        self._usage_note = QLabel(
            'Tracks only usage passing through Ana\'s own API keys. '
            'Cannot see Antigravity, AI Studio chat, or other apps. '
            '<a style="color:#5ef2ff;" href="https://aistudio.google.com/">Google AI Studio</a>',
            page,
        )
        self._usage_note.setOpenExternalLinks(True)
        self._usage_note.setWordWrap(True)
        self._usage_note.setStyleSheet(f"color: {theme.TEXT_DIM}; font-size: 11px;")
        lay.addWidget(self._usage_note)

        self._usage_text = QTextEdit(page)
        self._usage_text.setReadOnly(True)
        lay.addWidget(self._usage_text, 1)
        return page

    def _build_settings_page(self, parent: QWidget) -> QWidget:
        page = QWidget(parent)
        lay = QVBoxLayout(page)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(10)

        lbl = QLabel("RUNTIME SETTINGS (config.json)", page)
        lbl.setObjectName("sectionHeader")
        lay.addWidget(lbl)

        form = QFormLayout()
        form.setSpacing(10)

        self._set_tts_enabled = QCheckBox("Enable Voice Replies (TTS)", page)
        self._set_tts_enabled.setStyleSheet(f"color: {theme.TEXT};")
        self._set_tts_provider = QComboBox(page)
        self._set_tts_provider.addItems(["edge", "gemini"])
        self._set_tts_speed = QDoubleSpinBox(page)
        self._set_tts_speed.setRange(0.75, 1.75)
        self._set_tts_speed.setSingleStep(0.05)
        self._set_stt_lang = QLineEdit(page)
        self._set_stt_lang.setObjectName("dashSearch")
        self._set_temp = QDoubleSpinBox(page)
        self._set_temp.setRange(0.0, 1.2)
        self._set_temp.setSingleStep(0.05)

        if self._config is not None:
            self._set_tts_enabled.setChecked(self._config.tts.enabled)
            self._set_tts_provider.setCurrentText(self._config.tts.provider)
            self._set_tts_speed.setValue(self._config.tts.speed)
            self._set_stt_lang.setText(self._config.stt.language_hint)
            self._set_temp.setValue(self._config.conversation.temperature)

        form.addRow(self._make_form_label(page, "TTS Enabled"), self._set_tts_enabled)
        form.addRow(self._make_form_label(page, "TTS Provider"), self._set_tts_provider)
        form.addRow(self._make_form_label(page, "TTS Speed"), self._set_tts_speed)
        form.addRow(self._make_form_label(page, "STT Language Hint"), self._set_stt_lang)
        form.addRow(self._make_form_label(page, "LLM Temperature"), self._set_temp)
        lay.addLayout(form)

        save_btn = QPushButton("Save Settings", page)
        save_btn.setObjectName("dashBtn")
        save_btn.clicked.connect(self._save_settings)
        lay.addWidget(save_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        lay.addStretch(1)
        return page

    @staticmethod
    def _make_form_label(parent: QWidget, text: str) -> QLabel:
        lbl = QLabel(text, parent)
        lbl.setStyleSheet(f"color: {theme.TEXT_DIM}; font-family: Consolas, monospace; font-size: 11px;")
        return lbl

    @staticmethod
    def _make_stat_card(parent: QWidget, label: str) -> tuple[QFrame, QLabel]:
        card = QFrame(parent)
        card.setObjectName("telemetryCard")
        box = QVBoxLayout(card)
        box.setContentsMargins(10, 6, 10, 6)
        box.setSpacing(1)
        val = QLabel("—", card)
        val.setObjectName("telemetryVal")
        key = QLabel(label, card)
        key.setObjectName("telemetryKey")
        box.addWidget(val)
        box.addWidget(key)
        return card, val

    # ── Public Status & Refresh ──────────────────────────────────────────────

    def set_runtime_status(self, state_name: str, mic_status: str) -> None:
        self._current_state = state_name
        self._mic_status = mic_status
        self._ov_state_val.setText(state_name)
        self._ov_mic_val.setText(mic_status)

    def open_and_refresh(self, query: str = "") -> None:
        if query:
            self._search.setText(query)
            self.switch_tab("Chat History")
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
        query = self._search.text().strip() if hasattr(self, "_search") else ""
        stats = self._db.stats()

        # Overview
        self._ov_state_val.setText(self._current_state)
        self._ov_mic_val.setText(self._mic_status)
        self._ov_convs_val.setText(str(stats["conversations"]))
        if self._usage is not None:
            today_summary = self._usage.summary(days=1)
            self._ov_tokens_val.setText(f"{today_summary.get('total_tokens', 0):,}")
        else:
            self._ov_tokens_val.setText("0")

        self._ov_tasks_list.clear()
        recent_tasks = self._db.search_tasks("", limit=6)
        if not recent_tasks:
            self._ov_tasks_list.addItem("No recent actions yet.")
        else:
            for t in recent_tasks:
                badge = "OK" if t.ok else "FAIL"
                tgt = f" -> {t.target}" if t.target else ""
                self._ov_tasks_list.addItem(f"[{t.timestamp}] [{badge}] {t.action}{tgt} ({t.duration_ms}ms)")

        # Chat History (date-grouped)
        self._conv_list.clear()
        grouped = self._db.conversations_by_date(query, limit=250)
        if not grouped:
            self._conv_list.addItem("No archived conversations yet.")
        else:
            for day in sorted(grouped.keys(), reverse=True):
                hdr = QListWidgetItem(f"══ {day} ({len(grouped[day])} messages) ══")
                hdr.setData(Qt.ItemDataRole.UserRole, ("day", day))
                hdr.setForeground(Qt.GlobalColor.cyan)
                self._conv_list.addItem(hdr)
                for rec in grouped[day]:
                    speaker = "YOU" if rec.role == "user" else "ANA"
                    time_part = rec.timestamp[11:19] if len(rec.timestamp) >= 19 else rec.timestamp
                    item = QListWidgetItem(f"[{time_part}] {speaker} ({rec.emotion}): {rec.text}")
                    item.setData(Qt.ItemDataRole.UserRole, ("msg", rec.id))
                    self._conv_list.addItem(item)

        # Memory cards
        self._refresh_memory_cards()
        # Storage & System quick view
        self._refresh_hardware_tabs()
        # Forensics recent items
        self._refresh_forensics_tab()
        # Token Usage
        self._refresh_usage_tab()

    def _refresh_memory_cards(self) -> None:
        while self._mem_cards_layout.count():
            child = self._mem_cards_layout.takeAt(0)
            w = child.widget()
            if w is not None:
                w.deleteLater()

        cards_data: list[tuple[str, str, str, object]] = []
        if self._memory.user_name():
            cards_data.append(("USER", self._memory.user_name(), "name", None))
        for idx, f in enumerate(self._memory.facts()):
            cards_data.append(("FACT", f, "fact", idx))
        for idx, m in enumerate(self._memory.micro_details()):
            cards_data.append(("MICRO-DETAIL", m, "micro", idx))
        for person, rel in self._memory.people().items():
            cards_data.append(("PERSON", f"{person}: {rel}", "person", person))
        for idx, pat in enumerate(self._memory.patterns()):
            cards_data.append(("PATTERN", pat, "pattern", idx))
        for idx, loop in enumerate(self._memory.open_loops()):
            cards_data.append(("OPEN LOOP", loop, "loop", idx))
        for idx, mood in enumerate(self._memory.moods()):
            cards_data.append(("MOOD", f"{mood.get('emotion', '')} ({mood.get('time', '')})", "mood", idx))

        if not cards_data:
            empty = QLabel("No stored memory items yet.", self._mem_container)
            empty.setStyleSheet(f"color: {theme.TEXT_DIM}; padding: 12px;")
            self._mem_cards_layout.addWidget(empty)
        else:
            for category, text, kind, ident in cards_data:
                card = QFrame(self._mem_container)
                card.setObjectName("memoryCard")
                row = QHBoxLayout(card)
                row.setContentsMargins(10, 7, 10, 7)
                row.setSpacing(8)

                cat_lbl = QLabel(category, card)
                cat_lbl.setStyleSheet(
                    f"color: {theme.BORDER}; font-family: Consolas, monospace; font-size: 10px; font-weight: bold;"
                )
                cat_lbl.setFixedWidth(92)
                row.addWidget(cat_lbl)

                txt_lbl = QLabel(text, card)
                txt_lbl.setWordWrap(True)
                txt_lbl.setStyleSheet(f"color: {theme.TEXT}; font-size: 12px;")
                row.addWidget(txt_lbl, 1)

                if kind in {"fact", "micro", "person", "pattern", "loop"}:
                    edit_btn = QPushButton("Edit", card)
                    edit_btn.setObjectName("dashBtn")
                    edit_btn.clicked.connect(
                        lambda _c=False, k=kind, i=ident, cur=text: self._edit_memory_item(k, i, cur)
                    )
                    row.addWidget(edit_btn)

                if ident is not None:
                    del_btn = QPushButton("Delete", card)
                    del_btn.setObjectName("dashDangerBtn")
                    del_btn.clicked.connect(
                        lambda _c=False, k=kind, i=ident: self._delete_memory_item(k, i)
                    )
                    row.addWidget(del_btn)

                self._mem_cards_layout.addWidget(card)
        self._mem_cards_layout.addStretch(1)

    def _refresh_hardware_tabs(self) -> None:
        import platform
        import shutil

        root = self._config.root if self._config else Path.cwd()
        usage = shutil.disk_usage(root)
        self._storage_text.setPlainText(
            f"Primary Volume ({root.drive or root}):\n"
            f"  Free:  {usage.free / (1024**3):.1f} GB\n"
            f"  Used:  {usage.used / (1024**3):.1f} GB\n"
            f"  Total: {usage.total / (1024**3):.1f} GB\n\n"
            "Click 'Open Storage Dialog' or say 'storage health' for full SMART & drive wear details."
        )
        self._system_text.setPlainText(
            f"OS: {platform.system()} {platform.release()} ({platform.machine()})\n"
            f"Processor: {platform.processor() or 'Unknown'}\n\n"
            "Click 'System Dialog' or 'Temps Dialog' (or ask by voice) for live CPU/GPU/RAM/temps."
        )

    def _refresh_forensics_tab(self) -> None:
        self._forensics_list.clear()
        tasks = [t for t in self._db.search_tasks("", limit=100) if "forensic" in t.action.lower()]
        if not tasks:
            self._forensics_list.addItem("No forensic scans run yet. Use the buttons above to run a read-only scan.")
        else:
            for t in tasks[:25]:
                self._forensics_list.addItem(f"[{t.timestamp}] {t.target or 'network'}: {t.summary}")

    def _refresh_usage_tab(self) -> None:
        if self._usage is None:
            self._usage_text.setPlainText("Token usage tracker initializes with AnaBrain.")
            return
        idx = self._usage_range.currentIndex() if hasattr(self, "_usage_range") else 0
        days = {0: 1, 1: 7, 2: 30, 3: 0}.get(idx, 1)
        self._usage_text.setPlainText(self._usage.format_report(days=days))

    # ── Actions ──────────────────────────────────────────────────────────────

    def _export_chats_markdown(self) -> None:
        query = self._search.text().strip() if hasattr(self, "_search") else ""
        md = self._db.export_markdown(query)
        default_dir = str((self._config.root / "logs") if self._config else Path.cwd())
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export Chat History", str(Path(default_dir) / "ana_chats.md"), "Markdown (*.md)"
        )
        if path_str:
            Path(path_str).write_text(md, encoding="utf-8")

    def _delete_selected_chat(self) -> None:
        item = self._conv_list.currentItem()
        if item is None:
            return
        meta = item.data(Qt.ItemDataRole.UserRole)
        if not meta:
            return
        kind, ident = meta
        if kind == "msg":
            if self._db.delete_conversation(int(ident)):
                self.refresh()
        elif kind == "day":
            ans = QMessageBox.question(
                self,
                "Delete Day",
                f"Delete all messages from {ident}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self._db.delete_conversations_for_date(str(ident))
                self.refresh()

    def _add_fact(self) -> None:
        text, ok = QInputDialog.getText(self, "Add Memory Fact", "Fact to remember:")
        if ok and text.strip() and self._memory.add_fact(text.strip()):
            self.refresh()

    def _edit_memory_item(self, kind: str, ident: object, current: str) -> None:
        initial = current.split(": ", 1)[1] if kind == "person" and ": " in current else current
        text, ok = QInputDialog.getText(self, f"Edit {kind.title()}", "Update value:", text=initial)
        if not ok or not text.strip():
            return
        val = text.strip()
        changed = False
        if kind == "fact":
            changed = self._memory.update_fact(int(ident), val)
        elif kind == "micro":
            changed = self._memory.update_micro_detail(int(ident), val)
        elif kind == "person":
            changed = self._memory.update_person(str(ident), val)
        elif kind == "pattern":
            changed = self._memory.update_pattern(int(ident), val)
        elif kind == "loop":
            changed = self._memory.update_open_loop(int(ident), val)
        if changed:
            self.refresh()

    def _delete_memory_item(self, kind: str, ident: object) -> None:
        changed = False
        if kind == "fact":
            changed = self._memory.delete_fact(int(ident))
        elif kind == "micro":
            changed = self._memory.delete_micro_detail(int(ident))
        elif kind == "person":
            changed = self._memory.delete_person(str(ident))
        elif kind == "pattern":
            changed = self._memory.delete_pattern(int(ident))
        elif kind == "loop":
            changed = self._memory.delete_open_loop(int(ident))
        elif kind == "mood":
            changed = self._memory.delete_mood(int(ident))
        if changed:
            self.refresh()

    def _clear_all_memory(self) -> None:
        ans = QMessageBox.question(
            self,
            "Clear All Memory",
            "Delete all stored facts, micro-details, people, patterns, open loops, and moods?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._memory.clear()
            self.refresh()

    def _export_usage_csv(self) -> None:
        if self._usage is None:
            return
        default_dir = str((self._config.root / "logs") if self._config else Path.cwd())
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export Token Usage CSV", str(Path(default_dir) / "ana_usage.csv"), "CSV (*.csv)"
        )
        if path_str:
            Path(path_str).write_text(self._usage.export_csv(), encoding="utf-8")

    def _save_settings(self) -> None:
        if self._config is None:
            return
        cfg_path = self._config.config_path
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
            if not isinstance(raw, dict):
                raw = {}
            raw.setdefault("tts", {})
            raw["tts"]["enabled"] = self._set_tts_enabled.isChecked()
            raw["tts"]["provider"] = self._set_tts_provider.currentText()
            raw["tts"]["speed"] = round(self._set_tts_speed.value(), 2)
            raw.setdefault("stt", {})
            raw["stt"]["language_hint"] = self._set_stt_lang.text().strip()
            raw.setdefault("conversation", {})
            raw["conversation"]["temperature"] = round(self._set_temp.value(), 2)
            cfg_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
            QMessageBox.information(self, "Settings Saved", "Saved to config.json.")
        except OSError as exc:
            QMessageBox.warning(self, "Save Failed", f"Could not save config.json: {exc}")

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
