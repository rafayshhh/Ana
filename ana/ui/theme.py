"""Blade Runner 2049 cyberpunk hologram theme for Ana's UI."""

BACKGROUND = "#0f0b1a"
BACKGROUND_GLASS = "rgba(15, 11, 26, 228)"
BACKGROUND_ALT = "#1a1330"
BORDER = "#ff4fd8"       # neon magenta hologram rim
ACCENT = "#5ef2ff"       # electric cyan hologram highlight
TEXT = "#f4ecff"         # soft ice-white
TEXT_DIM = "#b5a7d4"     # muted lavender

RADIUS = 12
PADDING = 12
TAIL_HEIGHT = 10
MAX_BUBBLE_WIDTH = 290

INPUT_STYLE = f"""
QLineEdit {{
    background: {BACKGROUND_GLASS};
    color: {TEXT};
    border: 2px solid {ACCENT};
    border-radius: {RADIUS}px;
    padding: 8px 12px;
    font-size: 13px;
    selection-background-color: {BORDER};
    selection-color: {BACKGROUND};
}}
"""

DIALOGUE_STYLE = f"""
QWidget#dialogueRoot {{
    background: {BACKGROUND_GLASS};
    border: 2px solid {BORDER};
    border-radius: {RADIUS}px;
}}
QLabel#dialogueHeader {{
    color: {ACCENT};
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 1px;
}}
QLabel#dialogueText {{
    color: {TEXT};
    font-size: 13px;
    line-height: 1.35;
}}
QPushButton#dialogueClose {{
    background: transparent;
    color: {TEXT_DIM};
    border: none;
    font-size: 13px;
    padding: 0 4px;
}}
QPushButton#dialogueClose:hover {{
    color: {BORDER};
}}
"""

LIST_WINDOW_STYLE = f"""
QWidget#resultsRoot {{
    background: {BACKGROUND};
    border: 2px solid {BORDER};
    border-radius: {RADIUS}px;
}}
QLabel#resultsTitle {{
    color: {ACCENT};
    font-size: 13px;
    font-weight: bold;
    padding: 2px;
}}
QLabel#resultsHint {{
    color: {TEXT_DIM};
    font-size: 11px;
    padding: 2px;
}}
QListWidget {{
    background: {BACKGROUND_ALT};
    color: {TEXT};
    border: 1px solid #352757;
    border-radius: 6px;
    font-size: 12px;
    outline: none;
}}
QListWidget::item {{ padding: 5px 6px; }}
QListWidget::item:selected {{ background: {BORDER}; color: {BACKGROUND}; }}
QPushButton {{
    background: {BACKGROUND_ALT};
    color: {TEXT};
    border: 1px solid {ACCENT};
    border-radius: 6px;
    padding: 6px 12px;
    font-size: 12px;
}}
QPushButton:hover {{ background: {ACCENT}; color: {BACKGROUND}; }}
"""
