"""One Hamilton software theme for PySide6 (Qt 6), light and dark mode.

Copy this file (and the ``fonts`` folder next to it) into a PySide6 project and call
``apply_theme(app)`` once, right after creating the ``QApplication``:

    app = QApplication(sys.argv)
    apply_theme(app, mode="system")      # "light", "dark" or "system"
    ...
    set_mode("dark")                     # switch at runtime, or toggle_mode()

Requires: ``pip install PySide6 qtawesome``. Values come from the One Hamilton
"Software Style Guide"; see HAMILTON_SOFTWARE_UI_GUIDE.md for official vs. derived values.

Styling hooks (set with ``widget.setProperty(name, value)`` or the helpers below):
    QPushButton  variant = primary | secondary (default) | ghost | text | danger
                 size    = large | medium (default) | small | tiny
    QLabel       role    = title-xxl | title-xl | title-l | title-m | title-s |
                           muted | small | input-label | helper | error | positive |
                           warning | link | mono
    inputs       error   = true        (red bottom border; use set_prop() to change at runtime)
    QFrame       role    = surface | card | divider
    QPushButton  role    = chip        (filter chip)
"""
from __future__ import annotations

import sys
import tempfile
import weakref
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPalette
from PySide6.QtWidgets import (QAbstractButton, QApplication, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QTabBar, QVBoxLayout, QWidget)

FONT_DIR = Path(__file__).resolve().parent / "fonts"
TITLE_FAMILIES = ["Outfit", "Segoe UI Semibold", "Segoe UI"]
BODY_FAMILIES = ["Roboto Flex", "Roboto", "Segoe UI"]
MONO_FAMILIES = ["Cascadia Mono", "Consolas", "Courier New"]

TITLE_SIZES = {"title-xxl": 30, "title-xl": 24, "title-l": 20, "title-m": 17, "title-s": 15}
BUTTON_SIZES = {"large": (40, 15, 8), "medium": (36, 15, 6), "small": (32, 13, 6), "tiny": (28, 13, 6),
                "compact": (26, 12, 5)}
LETTER_SPACING = 0.32

CORE = {
    "light": {"primary_blue": "#1C2D57", "hamilton_blue": "#1C2D57", "secondary_1": "#0069AA",
              "secondary_2": "#0092D3", "secondary_3": "#00858F", "secondary_4": "#009988",
              "enable_green": "#00F091"},
    "dark": {"primary_blue": "#0080CF", "hamilton_blue": "#1C2D57", "secondary_1": "#0080CF",
             "secondary_2": "#0091D1", "secondary_3": "#00ADBA", "secondary_4": "#00C2AC",
             "enable_green": "#00F091"},
}
GRAY = {"black": "#000000", "900": "#161616", "800": "#323232", "700": "#484848",
        "600": "#636363", "500": "#636363", "400": "#A0A0A0", "300": "#BABABA",
        "200": "#DBDBDB", "100": "#F2F2F2", "white": "#FFFFFF"}
STATUS = {
    "light": {"negative": "#D11313", "positive": "#1BC300", "warning": "#FFB800"},
    "dark": {"negative": "#EF0B0B", "positive": "#21EC00", "warning": "#FFD600"},
}
INSTRUMENT_STATE = {
    "light": {"input_required": "#27656C", "running": "#2E7922", "idle": "#636363",
              "offline": "#636363", "not_connected": "#808080", "maintenance": "#DE8F17"},
    "dark": {"input_required": "#56D1DF", "running": "#51D73B", "idle": "#A0A0A0",
             "offline": "#A0A0A0", "not_connected": "#A0A0A0", "maintenance": "#FFA41B"},
}
TEXT = {
    "light": {"base": "#000000", "base2": "#161616", "base3": "#323232", "base4": "#636363",
              "inverse": "#FFFFFF", "link": "#1C2D57"},
    "dark": {"base": "#FFFFFF", "base2": "#DBDBDB", "base3": "#BABABA", "base4": "#A0A0A0",
             "inverse": "#000000", "link": "#0080CF"},
}
NAV_ACCENT = "#01C678"


def blend(color: str, alpha: float, over: str) -> str:
    """Flatten ``color`` at ``alpha`` opacity onto ``over``."""
    c = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(over[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(cc * alpha + bb * (1 - alpha)):02X}" for cc, bb in zip(c, b))


def rgba(color: str, alpha: float) -> str:
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r}, {g}, {b}, {round(alpha * 255)})"


def _tokens(mode: str) -> dict[str, str]:
    """Semantic roles for one mode. Official values per the guide; '(derived)' noted inline."""
    dark = mode == "dark"
    core, text, status = CORE[mode], TEXT[mode], STATUS[mode]
    ov = GRAY["white"] if dark else GRAY["black"]
    bg = GRAY["900"] if dark else GRAY["white"]
    t = {
        "bg": bg,
        "surface": blend(ov, 0.05, bg),
        "surface_2": blend(ov, 0.08, bg),
        "border": blend(ov, 0.15, bg),
        "border_strong": blend(ov, 0.30, bg),
        "fg": text["base2"],
        "fg_strong": text["base"],
        "fg_muted": text["base4"],
        "fg_label": GRAY["200"] if dark else GRAY["700"],
        "disabled_fg": rgba(text["base2"], 0.4),
        "link": text["link"],
        "accent": core["secondary_1"],
        "hover": rgba(ov, 0.05),
        "hover_strong": rgba(ov, 0.08),
        "pressed": rgba(ov, 0.12),
        "select_bg": blend(core["secondary_2"], 0.30 if dark else 0.15, bg),
        "btn_primary": "#1FA9FF" if dark else core["primary_blue"],
        "btn_primary_hover": "#4CBAFF" if dark else "#495779",
        "btn_primary_label": "#1C2D57" if dark else GRAY["white"],
        "btn_primary_icon": "#1C2D57" if dark else core["enable_green"],
        "btn_stroke": "#1FA9FF" if dark else core["primary_blue"],
        "btn_label": "#1FA9FF" if dark else core["primary_blue"],
        "ghost_stroke": GRAY["400"],
        "input_bg": rgba(ov, 0.15 if dark else 0.08),
        "input_line": "#1FA9FF" if dark else core["primary_blue"],
        "input_focus": "#00E0C6" if dark else core["secondary_4"],
        "input_error": "#FF6E6E" if dark else status["negative"],
        "input_text": GRAY["white"] if dark else GRAY["900"],
        "placeholder": GRAY["400"] if dark else GRAY["600"],
        "tab_hover": "#1FA9FF" if dark else core["primary_blue"],
        "tab_active": "#00BECC" if dark else core["secondary_3"],
        "check": "#1FA9FF" if dark else core["primary_blue"],
        "nav_bg": core["hamilton_blue"],
        "nav_hover": rgba(GRAY["white"], 0.15),
        "negative": status["negative"],
        "positive": status["positive"],
        "warning": status["warning"],
        "error_text": "#FF6E6E" if dark else status["negative"],
        "positive_text": status["positive"] if dark else blend(GRAY["black"], 0.35, status["positive"]),
        "warning_text": status["warning"] if dark else blend(GRAY["black"], 0.40, status["warning"]),
        "negative_tint": blend(status["negative"], 0.22 if dark else 0.12, bg),
        "positive_tint": blend(status["positive"], 0.18 if dark else 0.12, bg),
        "warning_tint": blend(status["warning"], 0.20 if dark else 0.18, bg),
        "info_tint": blend(core["secondary_2"], 0.22 if dark else 0.12, bg),
        "scroll_handle": rgba(ov, 0.25),
        "scroll_handle_hover": rgba(ov, 0.40),
    }
    return t


def _bottom_line(prop: str, t: dict[str, str]) -> str:
    return f"""
{prop} {{
    background: {t['input_bg']}; color: {t['input_text']};
    border: none; border-bottom: 2px solid {t['input_line']};
    border-top-left-radius: 6px; border-top-right-radius: 6px;
    padding: 0 6px; min-height: 42px;
    selection-background-color: {t['select_bg']}; selection-color: {t['input_text']};
}}"""


def build_stylesheet(mode: str) -> str:
    """Return the full Qt stylesheet for ``mode`` ('light' or 'dark')."""
    t = _tokens(mode)
    ic = _icon_files(t, mode)
    inputs = "QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit"
    focus = ", ".join(f"{w}:focus" for w in inputs.split(", "))
    error = ", ".join(f'{w}[error="true"]' for w in inputs.split(", "))
    disabled = ", ".join(f"{w}:disabled" for w in inputs.split(", "))
    readonly = 'QLineEdit:read-only, QLineEdit[readOnly="true"]'
    btn_sizes = "\n".join(
        f'QPushButton[btnSize="{name}"] {{ min-height: {h - 4}px; max-height: {h - 4}px; '
        f'border-radius: {r}px; padding: 0 {16 if h >= 36 else 12 if h >= 28 else 8}px; }}'
        for name, (h, _px, r) in BUTTON_SIZES.items())
    return f"""
* {{ outline: none; }}
QWidget {{ background: {t['bg']}; color: {t['fg']}; }}
QMainWindow, QDialog {{ background: {t['bg']}; }}
QToolTip {{ background: {t['fg_strong']}; color: {t['bg']}; border: none; padding: 6px 8px;
            border-radius: 4px; }}

QLabel {{ background: transparent; }}
QLabel[role^="title"] {{ color: {t['fg_strong']}; }}
QLabel[role="muted"], QLabel[role="small"] {{ color: {t['fg_muted']}; }}
QLabel[role="input-label"], QLabel[role="helper"] {{ color: {t['fg_label']}; }}
QLabel[role="error"] {{ color: {t['error_text']}; }}
QLabel[role="positive"] {{ color: {t['positive_text']}; }}
QLabel[role="warning"] {{ color: {t['warning_text']}; }}
QLabel[role="link"] {{ color: {t['link']}; }}

QFrame[role="surface"] {{ background: {t['surface']}; border-radius: 12px; }}
QFrame[role="card"] {{ background: {t['bg']}; border: 1px solid {t['border']}; border-radius: 12px; }}
QFrame[role="divider"] {{ background: {t['border']}; max-height: 1px; min-height: 1px; border: none; }}
QFrame[role="surface"] QLabel, QFrame[role="surface"] QCheckBox,
QFrame[role="surface"] QRadioButton {{ background: transparent; }}

QPushButton {{
    background: transparent; color: {t['btn_label']};
    border: 2px solid {t['btn_stroke']}; border-radius: 6px;
    padding: 0 16px; min-height: 32px; max-height: 32px;
}}
QPushButton:hover {{ background: {t['hover_strong']}; }}
QPushButton:pressed {{ background: {t['pressed']}; }}
QPushButton:disabled {{ color: {rgba(t['btn_label'], 0.4)}; border-color: {rgba(t['btn_stroke'], 0.4)}; }}
QPushButton[variant="primary"] {{
    background: {t['btn_primary']}; color: {t['btn_primary_label']}; border-color: {t['btn_primary']};
}}
QPushButton[variant="primary"]:hover {{ background: {t['btn_primary_hover']}; border-color: {t['btn_primary_hover']}; }}
QPushButton[variant="primary"]:pressed {{ background: {blend(GRAY['black'], 0.2, t['btn_primary'])};
    border-color: {blend(GRAY['black'], 0.2, t['btn_primary'])}; }}
QPushButton[variant="primary"]:disabled {{ background: {rgba(t['btn_primary'], 0.4)};
    border-color: transparent; color: {rgba(t['btn_primary_label'], 0.4)}; }}
QPushButton[variant="ghost"] {{ border-color: {t['ghost_stroke']}; }}
QPushButton[variant="ghost"]:hover {{ background: {t['hover']}; }}
QPushButton[variant="ghost"]:disabled {{ border-color: {rgba(t['ghost_stroke'], 0.4)}; }}
QPushButton[variant="text"] {{ border-color: transparent; }}
QPushButton[variant="text"]:hover {{ background: {t['hover']}; }}
QPushButton[variant="danger"] {{ color: {t['negative']}; border-color: {t['negative']}; }}
QPushButton[variant="danger"]:hover {{ background: {t['negative_tint']}; }}
{btn_sizes}
QPushButton[role="chip"] {{
    color: {t['fg']}; border: 1px solid {t['border_strong']}; border-radius: 6px;
    padding: 0 8px; min-height: 26px; max-height: 26px;
}}
QPushButton[role="chip"]:hover {{ background: {t['hover']}; }}
QPushButton[role="chip"]:checked {{ background: {t['select_bg']}; }}
QToolButton {{ background: transparent; border: none; border-radius: 6px; padding: 4px; color: {t['btn_label']}; }}
QToolButton:hover {{ background: {t['hover_strong']}; }}

{_bottom_line(inputs, t)}
{focus} {{ border-bottom-color: {t['input_focus']}; }}
{error} {{ border-bottom-color: {t['input_error']}; }}
{disabled} {{ color: {rgba(t['input_text'], 0.4)}; border-bottom-color: {rgba(t['input_line'], 0.4)}; }}
{readonly} {{ background: transparent; border-bottom-color: transparent; }}
QLineEdit[clearButtonEnabled="true"] {{ padding-right: 2px; }}
QComboBox {{ padding-right: 28px; }}
QComboBox::drop-down {{ border: none; width: 28px; background: transparent; }}
QComboBox::down-arrow {{ image: url("{ic['chevron_down']}"); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {t['bg']}; color: {t['fg']}; border: 1px solid {t['border']};
    selection-background-color: {t['select_bg']}; selection-color: {t['fg']}; outline: none; padding: 4px;
}}
QSpinBox, QDoubleSpinBox {{ padding-right: 22px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
    border: none; background: transparent; width: 20px; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{ic['chevron_up']}"); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{ic['chevron_down']}"); width: 10px; height: 10px; }}
QTextEdit, QPlainTextEdit {{
    background: {t['bg']}; color: {t['fg']}; border: 1px solid {t['border']}; border-radius: 6px;
    padding: 4px; selection-background-color: {t['select_bg']}; selection-color: {t['fg']};
}}
QTextEdit:focus, QPlainTextEdit:focus {{ border-color: {t['input_focus']}; }}

QCheckBox, QRadioButton {{ background: transparent; spacing: 8px; color: {t['fg']}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: {t['disabled_fg']}; }}
QCheckBox::indicator {{ width: 14px; height: 14px; border: 2px solid {t['check']}; border-radius: 3px;
    background: transparent; }}
QCheckBox::indicator:hover {{ background: {t['hover']}; }}
QCheckBox::indicator:checked {{ image: url("{ic['check']}"); }}
QCheckBox::indicator:indeterminate {{ image: url("{ic['minus']}"); }}
QCheckBox::indicator:disabled {{ border-color: {rgba(t['check'], 0.4)}; }}
QCheckBox::indicator:checked:disabled {{ image: url("{ic['check_disabled']}"); }}
QRadioButton::indicator {{ width: 12px; height: 12px; border: 3px solid {t['check']}; border-radius: 9px;
    background: transparent; }}
QRadioButton::indicator:hover {{ background: {t['hover_strong']}; }}
QRadioButton::indicator:checked {{ background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
    stop:0 {t['check']}, stop:0.55 {t['check']}, stop:0.6 transparent); }}
QRadioButton::indicator:disabled {{ border-color: {rgba(t['check'], 0.4)}; }}

QGroupBox {{ border: 1px solid {t['border']}; border-radius: 8px; margin-top: 14px; padding: 12px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {t['fg_strong']}; }}

QTabWidget::pane {{ border: none; border-top: 1px solid {t['border']}; top: -1px; }}
QTabWidget::tab-bar {{ left: 16px; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
    background: transparent; color: {t['fg']}; border: none; border-bottom: 5px solid transparent;
    padding: 4px 20px 8px 20px; min-height: 18px;
}}
QTabBar::tab:hover {{ border-bottom-color: {t['tab_hover']}; }}
QTabBar::tab:selected {{ border-bottom-color: {t['tab_active']}; font-weight: 700; }}
QTabBar::tab:disabled {{ color: {t['disabled_fg']}; }}

QTableView, QTreeView, QListView, QTableWidget, QTreeWidget, QListWidget {{
    background: {t['bg']}; alternate-background-color: {t['surface']}; color: {t['fg']};
    border: 1px solid {t['border']}; border-radius: 6px; gridline-color: {t['border']};
    selection-background-color: {t['select_bg']}; selection-color: {t['fg_strong']};
}}
QTableView::item, QTreeView::item, QListView::item {{ padding: 4px 6px; }}
QTreeView::item:hover, QListView::item:hover {{ background: {t['hover']}; }}
QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {{
    background: {t['select_bg']}; color: {t['fg_strong']}; }}
QHeaderView {{ background: {t['surface']}; border: none; }}
QHeaderView::section {{
    background: {t['surface']}; color: {t['fg_strong']}; border: none;
    border-bottom: 1px solid {t['border']}; border-right: 1px solid {t['border']}; padding: 6px 8px;
}}
QTableCornerButton::section {{ background: {t['surface']}; border: none; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {t['scroll_handle']}; border-radius: 3px; }}
QScrollBar::handle:hover {{ background: {t['scroll_handle_hover']}; }}
QScrollBar::handle:vertical {{ min-height: 24px; }}
QScrollBar::handle:horizontal {{ min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ border: none; }}

QSplitter::handle {{ background: {t['border']}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QProgressBar {{ background: {t['surface_2']}; border: none; border-radius: 4px; height: 8px;
    text-align: center; color: {t['fg']}; }}
QProgressBar::chunk {{ background: {t['tab_active']}; border-radius: 4px; }}
QSlider::groove:horizontal {{ background: {t['surface_2']}; height: 4px; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {t['btn_primary']}; width: 16px; margin: -6px 0; border-radius: 8px; }}

QMenuBar {{ background: {t['bg']}; border-bottom: 1px solid {t['border']}; }}
QMenuBar::item {{ padding: 6px 10px; background: transparent; }}
QMenuBar::item:selected {{ background: {t['hover_strong']}; }}
QMenu {{ background: {t['bg']}; border: 1px solid {t['border']}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 12px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t['select_bg']}; color: {t['fg_strong']}; }}
QMenu::separator {{ height: 1px; background: {t['border']}; margin: 4px 8px; }}
QStatusBar {{ background: {t['surface']}; color: {t['fg_muted']}; border-top: 1px solid {t['border']}; }}
QToolBar {{ background: {t['bg']}; border: none; border-bottom: 1px solid {t['border']}; spacing: 4px; }}

QFrame#HamNav {{ background: {t['nav_bg']}; }}
QFrame#HamNav QLabel {{ color: #FFFFFF; background: transparent; }}
QFrame#HamNav QPushButton {{
    background: transparent; color: #FFFFFF; border: none; border-left: 3px solid transparent;
    border-radius: 0; text-align: left; padding: 0 17px 0 15px; min-height: 70px; max-height: 70px;
}}
QFrame#HamNav QPushButton:hover {{ background: {t['nav_hover']}; }}
QFrame#HamNav QPushButton:checked {{ background: {t['nav_hover']}; border-left-color: {NAV_ACCENT}; }}
QFrame#HamNav QPushButton#HamNavToggle {{ min-height: 36px; max-height: 36px; border-left: none; }}
"""


_STATE: dict = {"mode": "light", "app": None, "icons": [], "icon_dir": None, "polisher": None}


def _icon_files(t: dict[str, str], mode: str) -> dict[str, str]:
    """Render the few icons QSS needs (check, chevrons) to PNG files and return their paths."""
    import qtawesome as qta
    if _STATE["icon_dir"] is None:
        _STATE["icon_dir"] = Path(tempfile.mkdtemp(prefix="ham_qt_icons_"))
    out = {}
    for key, name, color in (("check", "fa6s.check", t["check"]),
                             ("check_disabled", "fa6s.check", blend(t["check"], 0.4, t["bg"])),
                             ("minus", "fa6s.minus", t["check"]),
                             ("chevron_down", "fa6s.chevron-down", t["input_line"]),
                             ("chevron_up", "fa6s.chevron-up", t["input_line"])):
        path = _STATE["icon_dir"] / f"{mode}_{key}.png"
        if not path.exists():
            qta.icon(name, color=color).pixmap(QSize(32, 32)).save(str(path))
        out[key] = path.as_posix()
    return out


def _family(candidates: list[str]) -> str:
    available = set(QFontDatabase.families())
    return next((f for f in candidates if f in available), QApplication.font().family())


def _load_fonts() -> None:
    if FONT_DIR.is_dir():
        for f in sorted(FONT_DIR.glob("*.[ot]tf")):
            QFontDatabase.addApplicationFont(str(f))


def font(kind: str = "body", px: int = 14, weight: QFont.Weight = QFont.Weight.Normal,
         upper: bool = False, spacing: float = 0.0) -> QFont:
    """Build a brand font. ``kind`` is 'title', 'body' or 'mono'; ``px`` is pixel size."""
    fam = {"title": TITLE_FAMILIES, "mono": MONO_FAMILIES}.get(kind, BODY_FAMILIES)
    f = QFont(_family(fam))
    f.setPixelSize(px)
    f.setWeight(weight)
    if upper:
        f.setCapitalization(QFont.Capitalization.AllUppercase)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


_LABEL_FONTS = {
    "muted": ("body", 14, QFont.Weight.Normal), "small": ("body", 12, QFont.Weight.Normal),
    "input-label": ("body", 14, QFont.Weight.Medium), "helper": ("body", 12, QFont.Weight.Medium),
    "error": ("body", 12, QFont.Weight.Medium), "mono": ("mono", 13, QFont.Weight.Normal),
}
_INPUT_TYPES = ("QLineEdit", "QComboBox", "QAbstractSpinBox")


def _font_for(w: QWidget) -> QFont | None:
    if w.property("hamFontLocked"):
        return None
    role = w.property("role")
    if isinstance(w, QLabel):
        if role in TITLE_SIZES:
            return font("title", TITLE_SIZES[role], QFont.Weight.DemiBold, spacing=LETTER_SPACING)
        if role in _LABEL_FONTS:
            return font(*_LABEL_FONTS[role])
        return None
    if isinstance(w, QPushButton):
        if w.parent() is not None and w.parent().objectName() == "HamNav":
            return font("body", 14, QFont.Weight.DemiBold, upper=True, spacing=LETTER_SPACING)
        if role == "chip":
            return font("body", 14, QFont.Weight.Medium)
        px = BUTTON_SIZES.get(w.property("btnSize") or "medium", BUTTON_SIZES["medium"])[1]
        return font("body", px, QFont.Weight.DemiBold, upper=True, spacing=LETTER_SPACING)
    if isinstance(w, QTabBar):
        return font("body", 15, QFont.Weight.Medium, upper=True, spacing=LETTER_SPACING)
    if any(w.inherits(n) for n in _INPUT_TYPES):
        return font("body", 16, QFont.Weight.Medium)
    return None


class _Polisher(QObject):
    """Applies the brand fonts (uppercase, letter spacing) that QSS cannot express."""

    _EVENTS = (QEvent.Type.Polish, QEvent.Type.DynamicPropertyChange, QEvent.Type.FontChange)

    def eventFilter(self, obj, event):
        if event.type() in self._EVENTS and isinstance(obj, QWidget):
            f = _font_for(obj)
            if f is not None and obj.font() != f:
                obj.setFont(f)
        return False


def _palette(t: dict[str, str]) -> QPalette:
    p = QPalette()
    for role, key in ((QPalette.ColorRole.Window, "bg"), (QPalette.ColorRole.Base, "bg"),
                      (QPalette.ColorRole.AlternateBase, "surface"), (QPalette.ColorRole.Button, "bg"),
                      (QPalette.ColorRole.WindowText, "fg"), (QPalette.ColorRole.Text, "fg"),
                      (QPalette.ColorRole.ButtonText, "btn_label"), (QPalette.ColorRole.Highlight, "select_bg"),
                      (QPalette.ColorRole.HighlightedText, "fg_strong"), (QPalette.ColorRole.Link, "link"),
                      (QPalette.ColorRole.PlaceholderText, "placeholder"),
                      (QPalette.ColorRole.ToolTipBase, "fg_strong"), (QPalette.ColorRole.ToolTipText, "bg")):
        p.setColor(role, QColor(t[key]))
    return p


def colors(mode: str | None = None) -> dict[str, str]:
    """Semantic color tokens for the current (or given) mode, e.g. for QPainter or table cells."""
    return _tokens(mode or _STATE["mode"])


def current_mode() -> str:
    return _STATE["mode"]


def _resolve(mode: str) -> str:
    if mode == "system":
        hints = QApplication.styleHints()
        return "dark" if hints.colorScheme() == Qt.ColorScheme.Dark else "light"
    return "dark" if mode == "dark" else "light"


def set_mode(mode: str) -> None:
    """Switch between 'light', 'dark' and 'system' at runtime."""
    app = _STATE["app"] or QApplication.instance()
    mode = _resolve(mode)
    _STATE["mode"] = mode
    t = _tokens(mode)
    app.setPalette(_palette(t))
    app.setStyleSheet(build_stylesheet(mode))
    alive = []
    for ref, name, role in _STATE["icons"]:
        w = ref()
        if w is not None:
            w.setIcon(icon(name, role))
            alive.append((ref, name, role))
    _STATE["icons"] = alive


def toggle_mode() -> str:
    set_mode("light" if _STATE["mode"] == "dark" else "dark")
    return _STATE["mode"]


def apply_theme(app: QApplication, mode: str = "light") -> None:
    """Apply the One Hamilton look to the whole application. Call before building widgets."""
    _STATE["app"] = app
    app.setStyle("Fusion")
    _load_fonts()
    app.setFont(font("body", 14))
    if _STATE["polisher"] is None:
        _STATE["polisher"] = _Polisher(app)
        app.installEventFilter(_STATE["polisher"])
    set_mode(mode)


def icon(name: str, role: str = "label") -> QIcon:
    """Font Awesome icon tinted for the current mode.

    ``name`` is a Font Awesome 6 name without prefix ('folder-open') or a full qtawesome
    name ('fa6s.gear'). Regular style is used when the free set has it, else solid.
    ``role``: label | muted | primary (primary-button icon) | nav | white | negative | <hex>.
    """
    import qtawesome as qta
    t = _tokens(_STATE["mode"])
    color = {"label": t["btn_label"], "muted": t["fg_muted"], "text": t["fg"],
             "primary": t["btn_primary_icon"], "nav": NAV_ACCENT, "white": "#FFFFFF",
             "negative": t["negative"]}.get(role, role)
    if "." not in name:
        try:
            qta.icon(f"fa6.{name}")
            name = f"fa6.{name}"
        except Exception:
            name = f"fa6s.{name}"
    return qta.icon(name, color=color, color_disabled=rgba(color, 0.4) if color.startswith("#") else color)


def set_icon(widget: QAbstractButton, name: str, role: str = "label") -> None:
    """Set an icon that is re-tinted automatically when the mode changes."""
    widget.setIcon(icon(name, role))
    _STATE["icons"].append((weakref.ref(widget), name, role))


def set_prop(widget: QWidget, name: str, value) -> None:
    """Change a styling property at runtime (e.g. error=True) and re-apply the stylesheet."""
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def button(text: str, variant: str = "secondary", size: str = "medium", icon_name: str | None = None,
           parent: QWidget | None = None) -> QPushButton:
    """Brand button. Labels are shown uppercase automatically."""
    b = QPushButton(text, parent)
    b.setProperty("variant", variant)
    b.setProperty("btnSize", size)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        set_icon(b, icon_name, "primary" if variant == "primary" else "label")
        if size == "compact":
            b.setIconSize(QSize(14, 14))
    return b


def label(text: str, role: str | None = None, parent: QWidget | None = None) -> QLabel:
    """Label with a role: title-xxl..title-s, muted, small, input-label, helper, error, ..."""
    lbl = QLabel(text, parent)
    if role:
        lbl.setProperty("role", role)
    return lbl


def field(title: str, editor: QWidget, helper: str = "", error: str = "",
          parent: QWidget | None = None) -> QWidget:
    """Label above, editor, helper (or error) text below (4px gaps), per the Inputs spec.

    The helper label is reachable as ``box.findChild(QLabel, "helper")``.
    """
    if error:
        editor.setProperty("error", True)
        helper = error
    box = QWidget(parent)
    lay = QVBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    lay.addWidget(label(title, "input-label"))
    lay.addWidget(editor)
    if helper:
        h = label(helper, "error" if error else "helper")
        h.setObjectName("helper")
        lay.addWidget(h)
    return box


class NavRail(QFrame):
    """Left global navigation (Hamilton blue in both modes), expandable/collapsible."""

    currentChanged = Signal(int)

    def __init__(self, items: list[tuple[str, str]], logo: str = "HAMILTON",
                 width: int = 220, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("HamNav")
        self._width, self._collapsed = width, False
        self._names = [n for n, _ in items]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._logo_text = logo
        self.logo = QLabel(logo)
        self.logo.setFixedHeight(70)
        self.logo.setContentsMargins(18, 0, 0, 0)
        self.logo.setFont(font("title", 20, QFont.Weight.DemiBold, spacing=3))
        self.logo.setProperty("hamFontLocked", True)
        lay.addWidget(self.logo)
        self.buttons: list[QPushButton] = []
        for i, (name, icon_name) in enumerate(items):
            b = QPushButton(name, self)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setIconSize(QSize(22, 22))
            b.setToolTip(name)
            b.setProperty("navIcon", icon_name)
            b.clicked.connect(lambda _=False, i=i: self.setCurrent(i))
            lay.addWidget(b)
            self.buttons.append(b)
        lay.addStretch(1)
        self.toggle = QPushButton(self)
        self.toggle.setObjectName("HamNavToggle")
        self.toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        set_icon(self.toggle, "fa6s.angles-left", "white")
        self.toggle.clicked.connect(lambda: self.setCollapsed(not self._collapsed))
        lay.addWidget(self.toggle)
        self.setFixedWidth(width)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self.setCurrent(0, emit=False)

    def _paint_icons(self) -> None:
        for b in self.buttons:
            b.setIcon(icon(b.property("navIcon"), "white" if b.isChecked() else "nav"))

    def setCurrent(self, index: int, emit: bool = True) -> None:
        for i, b in enumerate(self.buttons):
            b.setChecked(i == index)
        self._paint_icons()
        if emit:
            self.currentChanged.emit(index)

    def current(self) -> int:
        return next((i for i, b in enumerate(self.buttons) if b.isChecked()), -1)

    def setCollapsed(self, collapsed: bool) -> None:
        self._collapsed = collapsed
        self.setFixedWidth(70 if collapsed else self._width)
        self.logo.setText(self._logo_text[:1] if collapsed else self._logo_text)
        for b, name in zip(self.buttons, self._names):
            b.setText("" if collapsed else name)
        set_icon(self.toggle, "fa6s.angles-right" if collapsed else "fa6s.angles-left", "white")


def page_header(title: str, actions: list[QWidget] = (), parent: QWidget | None = None) -> QWidget:
    """Page title (Outfit X Large) with actions right-aligned; put the primary action last."""
    w = QWidget(parent)
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    lay.addWidget(label(title, "title-xl"))
    lay.addStretch(1)
    for a in actions:
        lay.addWidget(a)
    return w


def demo(mode: str = "light", screenshot: str | None = None) -> None:
    from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QLineEdit, QMainWindow,
                                   QRadioButton, QSpinBox, QStackedWidget, QTableWidget,
                                   QTableWidgetItem, QTabWidget)
    app = QApplication.instance() or QApplication(sys.argv)
    apply_theme(app, mode)
    win = QMainWindow()
    win.setWindowTitle("One Hamilton - PySide6 theme demo")
    root = QWidget()
    win.setCentralWidget(root)
    h = QHBoxLayout(root)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(0)
    nav = NavRail([("Inputs", "file-import"), ("Review", "eye"), ("Settings", "gear")])
    h.addWidget(nav)
    stack = QStackedWidget()
    h.addWidget(stack, 1)
    nav.currentChanged.connect(stack.setCurrentIndex)

    page = QWidget()
    v = QVBoxLayout(page)
    v.setContentsMargins(32, 20, 32, 20)
    v.setSpacing(16)
    theme_btn = button("Dark mode", "ghost", icon_name="moon")
    theme_btn.clicked.connect(lambda: theme_btn.setText("Light mode" if toggle_mode() == "dark" else "Dark mode"))
    if mode == "dark":
        theme_btn.setText("Light mode")
    v.addWidget(page_header("Wiring Diagram Builder", [theme_btn]))

    card = QFrame()
    card.setProperty("role", "card")
    g = QGridLayout(card)
    g.setContentsMargins(20, 20, 20, 20)
    g.setHorizontalSpacing(20)
    g.setVerticalSpacing(12)
    so = QLineEdit()
    so.setPlaceholderText("e.g. SO-283791")
    g.addWidget(field("Sales order", so, "Required"), 0, 0)
    g.addWidget(field("Quantity", QLineEdit("abc"), error="Enter a whole number"), 0, 1)
    combo = QComboBox()
    combo.addItems(["Hamilton STAR", "Hamilton VANTAGE", "Microlab Prep"])
    g.addWidget(field("Platform", combo), 2, 0)
    spin = QSpinBox()
    spin.setRange(1, 16)
    g.addWidget(field("Circuits", spin), 2, 1)
    ro = QLineEdit("Read only value")
    ro.setReadOnly(True)
    g.addWidget(field("Read only", ro), 3, 0)
    dis = QLineEdit("Disabled")
    dis.setEnabled(False)
    g.addWidget(field("Disabled", dis), 3, 1)
    checks = QHBoxLayout()
    checks.setSpacing(24)
    c1, c2, c3 = QCheckBox("Include UPS"), QCheckBox("Show labels"), QCheckBox("Disabled")
    c2.setChecked(True)
    c3.setEnabled(False)
    r1, r2 = QRadioButton("Single phase"), QRadioButton("Three phase")
    r1.setChecked(True)
    for w in (c1, c2, c3, r1, r2):
        checks.addWidget(w)
    checks.addStretch(1)
    g.addLayout(checks, 4, 0, 1, 2)
    v.addWidget(card)

    tabs = QTabWidget()
    table = QTableWidget(4, 3)
    table.setHorizontalHeaderLabels(["Device", "Circuit", "Status"])
    t = colors()
    for r, (dev, cir, st) in enumerate([("Pipetting arm", "A1", "OK"), ("Heater shaker", "A2", "Warning"),
                                        ("Chiller", "B1", "Overload"), ("PC", "B2", "OK")]):
        for c, val in enumerate((dev, cir, st)):
            table.setItem(r, c, QTableWidgetItem(val))
        tint = {"Warning": "warning_tint", "Overload": "negative_tint"}.get(st)
        if tint:
            table.item(r, 2).setBackground(QColor(t[tint]))
    table.setColumnWidth(0, 220)
    table.horizontalHeader().setStretchLastSection(True)
    table.verticalHeader().setVisible(False)
    table.setAlternatingRowColors(True)
    tabs.addTab(table, "Devices")
    tabs.addTab(QWidget(), "Circuits")
    tabs.addTab(QWidget(), "Review")
    v.addWidget(tabs, 1)

    chips = QHBoxLayout()
    for text in ("Platform: STAR", "Region: EU"):
        ch = QPushButton(text)
        ch.setProperty("role", "chip")
        set_icon(ch, "fa6s.xmark", "label")
        chips.addWidget(ch)
    chips.addStretch(1)
    v.addLayout(chips)

    actions = QHBoxLayout()
    actions.addStretch(1)
    off = button("Disabled", "primary")
    off.setEnabled(False)
    for w in (button("Cancel", "text"), button("Export CSV", "ghost", icon_name="file-csv"),
              button("Validate", "secondary", icon_name="circle-check"), off,
              button("Generate", "primary", icon_name="file-export")):
        actions.addWidget(w)
    v.addLayout(actions)
    stack.addWidget(page)
    for name in ("Review", "Settings"):
        p = QWidget()
        pl = QVBoxLayout(p)
        pl.setContentsMargins(32, 20, 32, 20)
        pl.addWidget(label(name, "title-xl"))
        pl.addStretch(1)
        stack.addWidget(p)

    win.resize(1180, 820)
    win.show()
    if screenshot:
        app.processEvents()
        win.grab().save(screenshot)
        return
    app.exec()


if __name__ == "__main__":
    args = sys.argv[1:]
    shot = args[args.index("--screenshot") + 1] if "--screenshot" in args else None
    demo("dark" if "--dark" in args else "light", shot)
