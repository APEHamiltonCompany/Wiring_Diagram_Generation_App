"""
gui.py - PySide6 (Qt) front end for Wire Diagram Builder, styled with the
One Hamilton software theme (hamilton_qt_theme.py) in light or dark mode.

Pages (left navigation)
  1. Review    - load a Sales Order / Quote, sort it into "Relevant for diagram"
                 and "Not part of diagram", move/map lines, add customer-supplied
                 or custom devices, pick pipettors, apply DRD §7 pairing, and
                 optionally check the order against a CPR document.
  2. Analysis  - options (15A/20A, main PC, HHS method, VANTAGE isolation,
                 over-80% approval), run, pin loads to circuits, blocking
                 issues, export the Power Distribution CSV / report.
  3. Diagram   - generate the .drawio from the current analysis or any CSV.
  4. DRD       - versions, DRD import issues, rebuild from a DRD HTML, saved
                 part # rules.

All logic lives in session.py; this file only draws widgets.
"""
from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox,
                               QComboBox, QDialog, QFileDialog, QFrame, QGridLayout, QGroupBox,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QMainWindow, QMessageBox, QPlainTextEdit, QRadioButton, QScrollArea,
                               QSizePolicy, QSpinBox, QSplitter,
                               QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import hamilton_qt_theme as ham
from .session import (Session, rebuild_drd, HHS_MODES, HHS_MODE_LABELS, APP_VERSION, NeedsCsv)
from .csv_io import UtilityRow
from .drd import user_data_dir
from . import review as rv
from . import user_devices as udb
from . import project_context
from . import project_link
from .sharepoint import download

APP_TITLE = "Wire Diagram Builder"
POWER_CHOICES = {"STAR": ["C13"], "VANTAGE": ["L14-20", "L21-20", "C19"]}
CATEGORIES = ["off_deck", "on_deck", "pc", "hub"]
SETTINGS = ("Hamilton", "WireDiagramBuilder")

# Row/text tags -> (background | foreground, semantic theme color). Re-applied on mode change.
TAG_STYLES = {
    "need": ("bg", "warning_tint"), "cpr": ("bg", "negative_tint"),
    "paired": ("fg", "tab_active"), "dev": ("fg", "accent"), "cpr_text": ("fg", "error_text"),
    "missing": ("bg", "negative_tint"), "qty": ("bg", "warning_tint"),
    "qtyok": ("bg", "positive_tint"), "info": ("fg", "fg_muted"),
    "over": ("fg", "error_text"), "pinned": ("fg", "accent"),
    "custom": ("bg", "info_tint"),
}

YES, NO = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
OK, CANCEL = QMessageBox.StandardButton.Ok, QMessageBox.StandardButton.Cancel


# ==========================================================================
# Small helpers
# ==========================================================================
def _msg(parent, icon, title, text, buttons=OK, default=OK):
    box = QMessageBox(icon, title, text, buttons, parent)
    box.setDefaultButton(default)
    for b in box.buttons():
        b.setProperty("variant", "primary" if box.standardButton(b) == default else "secondary")
    return box.exec()


def _info(parent, title, text):
    _msg(parent, QMessageBox.Icon.Information, title, text)


def _warn(parent, title, text):
    _msg(parent, QMessageBox.Icon.Warning, title, text)


def _ask_yes_no(parent, title, text):
    return _msg(parent, QMessageBox.Icon.Question, title, text, YES | NO, YES) == YES


def _ask_ok_cancel(parent, title, text):
    return _msg(parent, QMessageBox.Icon.Question, title, text, OK | CANCEL, OK) == OK


def _ask_yes_no_cancel(parent, title, text):
    r = _msg(parent, QMessageBox.Icon.Question, title, text, YES | NO | CANCEL, YES)
    return True if r == YES else (False if r == NO else None)


def _err(parent, title, exc):
    traceback.print_exc()
    _msg(parent, QMessageBox.Icon.Critical, title, str(exc) or exc.__class__.__name__)


def _initialdir(app):
    """Default folder for the file dialogs: the project folder, when there is one."""
    folder = getattr(app, "project_folder", "") or ""
    return folder if folder and os.path.isdir(folder) else ""


def _project_status(app, text):
    tab = getattr(app, "review", None)
    if tab is not None:
        tab.project_status.setText(text)


def _record_output(app, key, path):
    """Remember a saved CSV/.drawio in so_cpr.json (no history rotation)."""
    folder = getattr(app, "project_folder", "") or ""
    if not folder:
        return
    try:
        project_link.record_output(folder, key, path)
    except Exception as ex:
        _project_status(app, f"Could not update project outputs: {ex}")


def _open_file(parent, title, filters, directory=""):
    return QFileDialog.getOpenFileName(parent, title, directory, filters)[0]


def _save_file(parent, title, filters, initial="", directory=""):
    if directory:
        initial = os.path.join(directory, initial) if initial else directory
    return QFileDialog.getSaveFileName(parent, title, initial, filters)[0]


def _float_or_none(s):
    s = (s or "").strip()
    if not s:
        return None
    return float(s)


def _next_revision(path):
    """Next revision of a file name: _V1.0.3 -> _V1.0.4, _rev2 -> _rev3, else _rev2."""
    stem, ext = os.path.splitext(path)
    m = re.search(r"_V(\d+(?:\.\d+)*)$", stem, re.IGNORECASE)
    if m:
        parts = m.group(1).split(".")
        parts[-1] = str(int(parts[-1]) + 1)
        return stem[:m.start(1)] + ".".join(parts) + ext
    m = re.search(r"_rev(\d+)$", stem, re.IGNORECASE)
    if m:
        return stem[:m.start(1)] + str(int(m.group(1)) + 1) + ext
    return f"{stem}_rev2{ext}"


def _btn(text, slot=None, variant="secondary", icon=None, size="medium"):
    b = ham.button(text, variant, size, icon)
    b.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
    if slot is not None:
        b.clicked.connect(slot)
    return b


def _row(*items, spacing=8, margins=(0, 0, 0, 0), align=None):
    """Horizontal strip: widgets, (widget, stretch) tuples, None = stretch, int = spacing."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    for it in items:
        if it is None:
            lay.addStretch(1)
        elif isinstance(it, int):
            lay.addSpacing(it)
        elif isinstance(it, tuple):
            lay.addWidget(it[0], it[1])
        else:
            lay.addWidget(it)
        if align is not None and isinstance(it, (QWidget, tuple)):
            lay.setAlignment(it[0] if isinstance(it, tuple) else it, align)
    return w


def _field_row(label, editor, *buttons):
    """Labelled input (label above, per the Inputs spec) with buttons aligned to the input."""
    btns = _row(*buttons, margins=(0, 0, 0, 4))
    return _row((ham.field(label, editor), 1), btns, align=Qt.AlignmentFlag.AlignBottom)


def _group(title, layout_cls=QVBoxLayout):
    box = QGroupBox(title)
    lay = layout_cls(box)
    lay.setContentsMargins(12, 16, 12, 12)
    lay.setSpacing(8)
    return box, lay


def _hint(text):
    lbl = ham.label(text, "muted")
    lbl.setWordWrap(True)
    return lbl


def _text_view(lines=10, wrap=False):
    txt = QPlainTextEdit()
    txt.setReadOnly(True)
    if not wrap:
        txt.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    txt.setFont(ham.font("mono", 13))
    txt.setMinimumHeight(lines * 18 + 12)
    return txt


def _set_text(txt, s):
    txt.setPlainText(s)


def custom_rows(chk):
    """The CPR check rows whose SK part # is a 020 custom part."""
    return [r for r in (getattr(chk, "rows", None) or [])
            if project_context.is_custom_part_number(getattr(r, "cpr_sk_pn", ""))]


def count_custom(rows):
    """Number of unique 020 custom part numbers in the given CPR check rows."""
    return len({project_context.normalize_pn(getattr(r, "cpr_sk_pn", "")) for r in rows or []})


class TagTree(QTreeWidget):
    """Tree/table with keyed rows and themed row tags (the Qt stand-in for ttk.Treeview)."""

    def __init__(self, columns, widths, tree=False, multi=True, rows=14):
        super().__init__()
        self.setColumnCount(len(columns))
        self.setHeaderLabels(list(columns))
        self.setRootIsDecorated(tree)
        self.setIndentation(18 if tree else 0)
        self.setUniformRowHeights(True)
        self.setAllColumnsShowFocus(True)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if multi
                              else QAbstractItemView.SelectionMode.SingleSelection)
        for i, w in enumerate(widths):
            self.setColumnWidth(i, w)
        self.header().setStretchLastSection(True)
        self.setMinimumHeight(min(rows, 4) * 26 + 32)

    def add(self, values, key=None, tags=(), parent=None):
        it = QTreeWidgetItem([str(v) for v in values])
        it.setData(0, Qt.ItemDataRole.UserRole, key)
        it.setData(0, Qt.ItemDataRole.UserRole + 1, tuple(tags))
        if parent is None:
            self.addTopLevelItem(it)
        else:
            parent.addChild(it)
        self._paint(it)
        return it

    def all_items(self):
        def walk(it):
            yield it
            for i in range(it.childCount()):
                yield from walk(it.child(i))
        for i in range(self.topLevelItemCount()):
            yield from walk(self.topLevelItem(i))

    def selected_keys(self):
        return [it.data(0, Qt.ItemDataRole.UserRole) for it in self.all_items()
                if it.isSelected() and it.data(0, Qt.ItemDataRole.UserRole) is not None]

    def _paint(self, it):
        t = ham.colors()
        fg = bg = None
        for tag in it.data(0, Qt.ItemDataRole.UserRole + 1) or ():
            kind, token = TAG_STYLES.get(tag, (None, None))
            if kind == "bg":
                bg = t[token]
            elif kind == "fg":
                fg = t[token]
        for c in range(self.columnCount()):
            it.setBackground(c, QBrush(QColor(bg)) if bg else QBrush())
            it.setForeground(c, QBrush(QColor(fg)) if fg else QBrush())

    def repaint_tags(self):
        for it in self.all_items():
            self._paint(it)


def _prefs_path():
    return os.path.join(user_data_dir(), "topdown_prefs.json")


def _load_prefs():
    try:
        with open(_prefs_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_prefs(d):
    try:
        with open(_prefs_path(), "w", encoding="utf-8") as f:
            json.dump(d, f)
    except OSError:
        pass


# ==========================================================================
# Dialogs
# ==========================================================================
class _Dialog(QDialog):
    def __init__(self, master, title):
        super().__init__(master)
        self.setWindowTitle(title)
        self.value = None
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(20, 20, 20, 16)
        self._outer.setSpacing(16)
        self.body = QWidget()
        self._outer.addWidget(self.body, 1)

    def buttons(self, ok_text="OK"):
        ok = _btn(ok_text, self._ok, "primary")
        ok.setDefault(True)
        self._outer.addWidget(_row(None, _btn("Cancel", self.reject, "ghost"), ok))

    def run(self):
        self.exec()
        return self.value

    def finish(self, value):
        self.value = value
        self.accept()

    def _ok(self):
        raise NotImplementedError


def _grid(parent):
    g = QGridLayout(parent)
    g.setContentsMargins(0, 0, 0, 0)
    g.setHorizontalSpacing(16)
    g.setVerticalSpacing(12)
    return g


def _spin(lo, hi, value):
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(value)
    s.setMinimumWidth(110)
    return s


def _combo(values, current=None, width=None):
    cb = QComboBox()
    cb.addItems(list(values))
    if current is not None:
        cb.setCurrentText(current)
    if width:
        cb.setMinimumWidth(width)
    return cb


class DevicePickerDialog(_Dialog):
    """Search the DRD by name and pick one or more devices (no guessing)."""

    def __init__(self, master, names, title="Pick DRD device(s)", prompt="", multi=True,
                 show_qty=False, show_remember=False):
        super().__init__(master, title)
        self.names = list(names)
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        if prompt:
            p = QLabel(prompt)
            p.setWordWrap(True)
            lay.addWidget(p)
        self.q = QLineEdit()
        self.q.setPlaceholderText("Search")
        self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(self._filter)
        lay.addWidget(self.q)
        self.lb = QListWidget()
        self.lb.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection if multi
                                 else QAbstractItemView.SelectionMode.SingleSelection)
        self.lb.setMinimumSize(520, 340)
        self.lb.itemDoubleClicked.connect(lambda _i: self._ok())
        lay.addWidget(self.lb, 1)
        self.qty = _spin(1, 99, 1)
        self.remember = QCheckBox("Remember for this part #")
        opts = []
        if show_qty:
            opts += [QLabel("Qty:"), self.qty]
        if show_remember:
            opts += [self.remember]
        if opts:
            lay.addWidget(_row(*opts, None))
        self._filter()
        self.buttons()
        self.q.setFocus()

    def _filter(self):
        q = self.q.text().lower().split()
        self.lb.clear()
        self.lb.addItems([n for n in self.names if all(t in n.lower() for t in q)])

    def _ok(self):
        sel = [i.text() for i in sorted(self.lb.selectedItems(), key=self.lb.row)]
        if not sel:
            _info(self, "Pick a device", "Select at least one device.")
            return
        self.finish({"names": sel, "qty": self.qty.value(), "remember": self.remember.isChecked()})


class CustomDeviceDialog(_Dialog):
    """A device that is not in the DRD (CPR custom item). Saved outside the DRD."""

    def __init__(self, master, name="", show_remember=False):
        super().__init__(master, "Custom device (not in DRD)")
        saved = udb.load_user_devices()
        self.saved = saved
        g = _grid(self.body)
        r = 0
        if saved:
            self.pick = _combo(sorted(saved))
            self.pick.setPlaceholderText("Choose a saved device")
            self.pick.setCurrentIndex(-1)
            self.pick.activated.connect(self._load_saved)
            g.addWidget(ham.field("Load saved", self.pick), r, 0, 1, 2)
            r += 1
        self.v = {k: QLineEdit() for k in
                  ("name", "amperage", "watts", "power_cable", "comm_cable", "width", "height", "qty")}
        for e in self.v.values():
            e.setMinimumWidth(260)
        self.v["name"].setText(name)
        self.v["power_cable"].setText("C13 to NEMA 5-15")
        self.v["qty"].setText("1")
        self.cat = _combo(CATEGORIES, "off_deck")
        self.role = _combo(["powered", "child"], "powered")
        g.addWidget(ham.field("Name", self.v["name"]), r, 0, 1, 2)
        r += 1
        for left, right in ((("Amperage (A)", self.v["amperage"]), ("or Watts @120V", self.v["watts"])),
                            (("Power cable(s)", self.v["power_cable"]), ("Comm cable(s)", self.v["comm_cable"])),
                            (("Block width px", self.v["width"]), ("Block height px", self.v["height"])),
                            (("Qty", self.v["qty"]), ("Category", self.cat))):
            g.addWidget(ham.field(*left), r, 0)
            g.addWidget(ham.field(*right), r, 1)
            r += 1
        g.addWidget(ham.field("Role", self.role), r, 0)
        r += 1
        g.addWidget(_hint("Separate several cables with ' / '.  Blank size = 120x60."), r, 0, 1, 2)
        r += 1
        self.save = QCheckBox("Save this device for reuse (outside the DRD)")
        self.save.setChecked(True)
        g.addWidget(self.save, r, 0, 1, 2)
        r += 1
        self.remember = QCheckBox("Remember for this part #")
        if show_remember:
            g.addWidget(self.remember, r, 0, 1, 2)
        self.buttons()

    def _load_saved(self, _index=None):
        d = self.saved.get(self.pick.currentText(), {})
        for k in ("name", "power_cable", "comm_cable"):
            self.v[k].setText(d.get(k) or "")
        self.v["amperage"].setText("" if d.get("amperage") is None else str(d["amperage"]))
        self.v["width"].setText(str(d.get("width") or ""))
        self.v["height"].setText(str(d.get("height") or ""))
        self.cat.setCurrentText(d.get("category") or "off_deck")
        self.role.setCurrentText(d.get("role") or "powered")

    def _ok(self):
        name = self.v["name"].text().strip()
        if not name:
            _warn(self, "Name", "Enter a name.")
            return
        try:
            amps = _float_or_none(self.v["amperage"].text())
            watts = _float_or_none(self.v["watts"].text())
            if amps is None and watts is not None:
                amps = round(watts / 120.0, 2)
            w = _float_or_none(self.v["width"].text())
            h = _float_or_none(self.v["height"].text())
            qty = max(1, int(self.v["qty"].text() or 1))
        except ValueError:
            _warn(self, "Numbers", "Amperage, watts, size and qty must be numbers.")
            return
        role = self.role.currentText()
        if role == "powered" and amps is None:
            _warn(self, "Amperage", "A powered device needs an amperage or watts.")
            return
        custom = {"name": name, "role": role, "category": self.cat.currentText(),
                  "amperage": amps if role == "powered" else None,
                  "amperage_status": "ok" if amps is not None else "none",
                  "amperage_raw": "" if amps is None else f"{amps:g}",
                  "power_cable": self.v["power_cable"].text().strip() if role == "powered" else "",
                  "comm_cable": self.v["comm_cable"].text().strip(),
                  "width": int(w) if w else None, "height": int(h) if h else None,
                  "part_numbers": [], "notes": "Custom device (not in DRD)"}
        if self.save.isChecked():
            udb.save_user_device(name, custom["amperage"], custom["power_cable"],
                                 custom["comm_cable"], custom["category"],
                                 notes=custom["notes"])
            data = udb.load_user_devices()      # keep size/role too
            data[name].update({"role": role, "width": custom["width"], "height": custom["height"]})
            try:
                import json
                with open(udb._store_path(), "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2)
            except OSError:
                pass
        self.finish({"custom": custom, "qty": qty, "remember": self.remember.isChecked()})


class EditDeviceDialog(_Dialog):
    def __init__(self, master, device, drd_amps_text):
        super().__init__(master, f"Edit - {device.name}")
        g = _grid(self.body)
        self.qty = _spin(1, 99, max(1, int(device.qty)))
        self.amps = QLineEdit("" if device.amp_override is None else f"{device.amp_override:g}")
        g.addWidget(QLabel(f"DRD / current amperage: {drd_amps_text}"), 0, 0, 1, 2)
        g.addWidget(ham.field("Qty", self.qty), 1, 0)
        g.addWidget(ham.field("Amperage override (A)", self.amps), 1, 1)
        hint = _hint("Leave blank to use the DRD value. Use this for 'Varies', a CPR value, "
                     "or the largest draw between swappable devices.")
        hint.setMaximumWidth(420)
        g.addWidget(hint, 2, 0, 1, 2)
        self.buttons()

    def _ok(self):
        try:
            amps = _float_or_none(self.amps.text())
        except ValueError:
            _warn(self, "Numbers", "Qty and amperage must be numbers.")
            return
        self.finish({"qty": self.qty.value(), "amps": amps})


class PipettorDialog(_Dialog):
    def __init__(self, master, models, variants):
        super().__init__(master, "Add pipettor")
        self.variants = variants
        g = _grid(self.body)
        self.model = _combo(models, width=240)
        self.variant = _combo([], width=240)
        self.power = _combo([], width=240)
        self.amps = QLineEdit()
        self.model.activated.connect(lambda _i: self._sync())
        self.power.activated.connect(lambda _i: self._sync_amps())
        g.addWidget(ham.field("Model", self.model), 0, 0)
        g.addWidget(ham.field("Variant", self.variant), 0, 1)
        g.addWidget(ham.field("Power", self.power), 1, 0)
        g.addWidget(ham.field("Amperage (A)", self.amps), 1, 1)
        hint = _hint("L14-20 / L21-20 VANTAGE gets its own dedicated circuit (no amperage). "
                     "C19 single-phase = 10A.")
        hint.setMaximumWidth(500)
        g.addWidget(hint, 2, 0, 1, 2)
        self._sync()
        self.buttons("Add")

    def _type(self):
        return "VANTAGE" if "vantage" in self.model.currentText().lower() else "STAR"

    def _sync(self):
        names = self.variants(self.model.currentText())
        self.variant.clear()
        self.variant.addItems(list(names))
        vals = POWER_CHOICES[self._type()]
        self.power.clear()
        self.power.addItems(vals)
        self._sync_amps()

    def _sync_amps(self):
        t, p = self._type(), self.power.currentText()
        self.amps.setText("6.3" if t == "STAR" else ("10" if p == "C19" else ""))

    def _ok(self):
        try:
            amps = _float_or_none(self.amps.text())
        except ValueError:
            _warn(self, "Amperage", "Amperage must be a number.")
            return
        self.finish({"model": self.model.currentText(), "variant": self.variant.currentText(),
                     "power": self.power.currentText(), "amps": amps})


class QtyResolveDialog(_Dialog):
    def __init__(self, master, conflict):
        super().__init__(master, "Resolve quantity")
        self.conflict = conflict
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        head = QLabel(f"{conflict.part_number} {conflict.description}\n"
                      "The Sales Order and the CPR disagree. Pick the final quantity.")
        head.setWordWrap(True)
        head.setMaximumWidth(480)
        lay.addWidget(head)
        self.rb = {"so": QRadioButton(f"Sales Order: {conflict.so_qty}"),
                   "cpr": QRadioButton(f"CPR: {conflict.cpr_qty}"),
                   "other": QRadioButton("Other:")}
        self.group = QButtonGroup(self)
        for rb in self.rb.values():
            self.group.addButton(rb)
        lay.addWidget(self.rb["so"])
        lay.addWidget(self.rb["cpr"])
        self.other = _spin(1, 999, conflict.final if conflict.final is not None else 1)
        lay.addWidget(_row(self.rb["other"], self.other, None))
        if conflict.final == conflict.so_qty:
            self.rb["so"].setChecked(True)
        elif conflict.final == conflict.cpr_qty:
            self.rb["cpr"].setChecked(True)
        elif conflict.final is not None:
            self.rb["other"].setChecked(True)
        self.buttons()

    def _ok(self):
        c = next((k for k, rb in self.rb.items() if rb.isChecked()), "")
        if not c:
            _info(self, "Pick one option", "Pick one option.")
            return
        if c == "so":
            qty = self.conflict.so_qty
        elif c == "cpr":
            qty = self.conflict.cpr_qty
        else:
            qty = self.other.value()
        self.finish(qty)


# ==========================================================================
# Page base
# ==========================================================================
class _Page(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(24, 4, 24, 16)
        self.lay.setSpacing(12)

    @property
    def s(self) -> Session:
        return self.app.session


# ==========================================================================
# Tab 1 - Review
# ==========================================================================
class ReviewTab(_Page):
    def __init__(self, app):
        super().__init__(app)
        self.lay.setSpacing(8)
        self._build()

    def _build(self):
        self.path = QLineEdit()
        self.path.setPlaceholderText("Choose a Sales Order Confirmation or Dynamics export")
        self.lay.addWidget(_field_row(
            "Sales Order / Quote (.xlsx)", self.path,
            _btn("Browse...", self._browse, "ghost", "folder-open", "compact"),
            _btn("Start without order", self._blank, size="compact"),
            _btn("Load order", self._load, "primary", "file-import", "compact")))
        self.cpr_group = QButtonGroup(self)
        self.cpr_share_radio = QRadioButton("SharePoint")
        self.cpr_file_radio = QRadioButton("File")
        self.cpr_group.addButton(self.cpr_share_radio)
        self.cpr_group.addButton(self.cpr_file_radio)
        self.cpr_url = QLineEdit()
        self.cpr_url.setReadOnly(True)
        self.cpr_url.setPlaceholderText("No CPR link in the project")
        self.cpr_path = QLineEdit()
        self.cpr_path.setPlaceholderText("Optional: CPR document to check the order against")
        self.cpr_edit_stack = QStackedWidget()
        self.cpr_edit_stack.addWidget(self.cpr_url)
        self.cpr_edit_stack.addWidget(self.cpr_path)
        self.cpr_btn_stack = QStackedWidget()
        self.cpr_btn_stack.addWidget(_btn("Edit link...", self._edit_cpr_link, "ghost", "pen", "compact"))
        self.cpr_btn_stack.addWidget(_btn("Browse...", self._browse_cpr, "ghost", "folder-open", "compact"))
        self.cpr_btn_stack.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.cpr_share_radio.toggled.connect(self._cpr_source_changed)
        self.lay.addWidget(_field_row(
            "CPR (optional)",
            _row(self.cpr_share_radio, self.cpr_file_radio, (self.cpr_edit_stack, 1)),
            self.cpr_btn_stack,
            _btn("Run CPR check", self._run_cpr, icon="circle-check", size="compact"),
            _btn("Resolve qty...", self._resolve_qty, size="compact"),
            _btn("Clear CPR check", self._clear_cpr, "text", size="compact")))
        self._select_cpr_source()
        self.project_status = ham.label("", "muted")
        self.lay.addWidget(self.project_status)
        self._show_project()

        vsplit = QSplitter(Qt.Orientation.Vertical)
        vsplit.setChildrenCollapsible(False)
        pw = QSplitter(Qt.Orientation.Horizontal)
        pw.setChildrenCollapsible(False)

        # ---- left: relevant
        left, ll = _group("Relevant for diagram")
        self.rel = TagTree(("Device", "Qty", "Amps", "Source", "Order part #"),
                           (230, 45, 110, 120, 140))
        self.rel.setMinimumHeight(120)
        self.rel.itemDoubleClicked.connect(lambda *_: self._edit())
        ll.addWidget(self.rel, 1)
        self.remember_out = QCheckBox("Remember for this part #")
        ll.addWidget(_row(_btn("Move to Not part", self._move_out, icon="arrow-right", size="compact"),
                          self.remember_out, None,
                          _btn("Edit qty / amps", self._edit, "ghost", "pen", "compact"), spacing=6))
        ll.addWidget(_row(_btn("Add custom device...", self._add_custom, "ghost", "plus", "compact"),
                          _btn("Add customer-supplied (DRD)...", self._add_customer, "ghost", "plus", "compact"),
                          None,
                          _btn("Apply DRD §7 pairing", self._pairing, "ghost", "link", "compact"), spacing=6))
        pw.addWidget(left)

        # ---- right: excluded
        right, rl = _group("Not part of diagram")
        self.exc = TagTree(("Part #", "Description", "Qty", "Reason"), (110, 230, 45, 150))
        self.exc.setMinimumHeight(120)
        rl.addWidget(self.exc, 1)
        rl.addWidget(_row(_btn("Map to DRD device...", self._map_drd, icon="arrow-left", size="compact"),
                          _btn("Map as custom...", self._map_custom, "ghost", "arrow-left", "compact"), None,
                          spacing=6))
        rl.addWidget(_row(_btn("Restore device", self._restore, "ghost", "rotate-left", "compact"),
                          _btn("Always ignore this part #", self._ignore, "ghost", "ban", "compact"), None,
                          spacing=6))
        pw.addWidget(right)
        for box in (left, right):
            box.setMinimumSize(box.minimumSizeHint())
        pw.setMinimumHeight(max(left.minimumHeight(), right.minimumHeight()))
        pw.setStretchFactor(0, 3)
        pw.setStretchFactor(1, 2)
        vsplit.addWidget(pw)

        self.cprf, cl = _group("SO vs CPR check (optional)")
        self.cprt = TagTree(("Status", "Type", "Custom", "CPR item", "CPR qty", "SO item",
                             "SO qty", "Note"),
                            (110, 70, 65, 230, 65, 200, 65, 300), multi=False, rows=2)
        self.cprt.itemDoubleClicked.connect(lambda *_: self._resolve_qty())
        cl.addWidget(self.cprt, 1)
        vsplit.addWidget(self.cprf)
        vsplit.setStretchFactor(0, 3)
        vsplit.setStretchFactor(1, 1)
        vsplit.setSizes([600, 160])
        vsplit.setMinimumHeight(pw.minimumHeight() + self.cprf.minimumSizeHint().height()
                                + vsplit.handleWidth())
        self.lay.addWidget(vsplit, 1)

        # ---- bottom: pipettors + log
        pf, pl = _group("Pipettors (manual selection)", QHBoxLayout)
        self.pip = QListWidget()
        self.pip.setFixedHeight(88)
        self.pip.setMinimumWidth(300)
        pl.addWidget(self.pip, 1)
        pb = QVBoxLayout()
        pb.setSpacing(6)
        pb.addWidget(_btn("Add...", self._add_pip, icon="plus", size="compact"))
        pb.addWidget(_btn("Remove", self._rm_pip, "ghost", "minus", "compact"))
        pb.addStretch(1)
        pl.addLayout(pb)
        lf, lgl = _group("Messages")
        self.log = _text_view(5, wrap=True)
        self.log.setFixedHeight(88)
        lgl.addWidget(self.log)
        bot = QHBoxLayout()
        bot.setSpacing(12)
        bot.addWidget(pf)
        bot.addWidget(lf, 1)
        self.lay.addLayout(bot)
        self.lay.addWidget(_hint(
            "Amber rows need an amperage (double-click to edit). Teal text was added by DRD §7 "
            "pairing. Only part numbers are matched automatically. Red rows came from the CPR and "
            "are not on the SO (add them to the SO). Amber rows in the CPR check need a final "
            "quantity; green rows are resolved. Blue rows in the CPR check are 020 custom parts."))

    # ---- helpers
    def say(self, *lines):
        for ln in lines:
            self.log.appendPlainText(ln)

    # ---- CPR source (SharePoint link or downloaded file)
    def _cpr_link(self):
        """The SharePoint CPR link: --cpr-url, the project, or the last download."""
        link = str(getattr(self.app, "cpr_url_override", "") or "").strip()
        if link:
            return link
        folder = self.app.project_folder
        if not folder:
            return ""
        link = project_link.cpr_link(folder)
        if link:
            return link
        try:
            sources = (project_context.load_so_cpr(folder) or {}).get("sources") or {}
        except Exception:
            return ""
        cpr = sources.get("cpr") or {}
        if str(cpr.get("kind") or "") == "sharepoint":
            return str(cpr.get("url") or "").strip()
        return ""

    def _cpr_source_changed(self, *_):
        index = 0 if self.cpr_share_radio.isChecked() else 1
        self.cpr_edit_stack.setCurrentIndex(index)
        self.cpr_btn_stack.setCurrentIndex(index)

    def _select_cpr_source(self):
        link = self._cpr_link()
        self.cpr_url.setText(link)
        self.cpr_url.setCursorPosition(0)
        if link:
            self.cpr_share_radio.setChecked(True)
        else:
            self.cpr_file_radio.setChecked(True)
        self._cpr_source_changed()

    def _edit_cpr_link(self):
        text, ok = QInputDialog.getText(self, "CPR link", "SharePoint CPR link:",
                                        QLineEdit.EchoMode.Normal, self.cpr_url.text())
        if not ok:
            return
        link = text.strip()
        self.cpr_url.setText(link)
        self.cpr_url.setCursorPosition(0)
        if link:
            self.cpr_share_radio.setChecked(True)

    def _set_project_status(self, text):
        """Set the project line, tinted with the theme accent when custom parts exist."""
        self.project_status.setText(text)
        if count_custom(custom_rows(self.s.cpr)):
            self.project_status.setStyleSheet(f"color: {ham.colors()['accent']};")
        else:
            self.project_status.setStyleSheet("")

    # ---- project store (.projectdata)
    def _show_project(self):
        folder = self.app.project_folder
        self.project_status.setText(f"Project: {folder}" if folder else "Project: (none)")
        if not folder:
            return
        try:
            sources = (project_context.load_so_cpr(folder) or {}).get("sources") or {}
        except Exception:
            return
        for key, edit in (("so", self.path), ("cpr", self.cpr_path)):
            original = str((sources.get(key) or {}).get("original_path") or "")
            if original and not edit.text() and os.path.isfile(original):
                edit.setText(original)

    def _project_folder_for(self, cpr_path):
        """The folder to save into, asking once per session when it was not given."""
        if self.app.project_folder:
            return self.app.project_folder
        if self.s.project_save_choice is False:
            return ""
        found = project_context.find_project_folder(cpr_path)
        if found is None and self.s.order_path:
            found = project_context.find_project_folder(self.s.order_path)
        if found is None:
            return ""
        if self.s.project_save_choice is None:
            ans = _ask_yes_no(self, "Save check to project",
                              f"Save SO/CPR check results to project folder:\n{found}?")
            self.s.project_save_choice = bool(ans)
            if not ans:
                return ""
        return str(found)

    def _save_to_project(self, cpr_path):
        total = count_custom(custom_rows(self.s.cpr))
        folder = self._project_folder_for(cpr_path)
        if not folder:
            self._say_not_saved(total)
            return
        try:
            path = project_link.save_check_to_project(self.s, folder)
        except Exception as ex:
            self.project_status.setText(f"Could not save check: {ex}")
            return
        if path is None:
            self._say_not_saved(total)
            return
        status = "Check saved to project (.projectdata)"
        try:
            sync = project_link.sync_note(folder)
        except Exception as ex:
            self.project_status.setText(f"{status}; could not update project note: {ex}")
            self.say(f"Project note: could not update ({ex})")
            return
        added = int(sync.get("added") or 0)
        if not sync.get("note"):
            note_text = "no project note found"
        else:
            present = max(0, total - added)
            note_text = (f"{total} custom part(s): {added} added to "
                         f"{os.path.basename(sync['note'])}, {present} already present")
        text = f"{status}; {note_text}"
        self._set_project_status(text)
        self.say(text)

    def _say_not_saved(self, total):
        text = (f"Project: (none) - check not saved; {total} custom part(s) "
                "not written to a project note")
        self._set_project_status(text)
        self.say(text)

    def refresh(self):
        st = self.s.state
        self.rel.clear()
        for d in st.relevant:
            tags = []
            if self.s.needs_amps(d):
                tags.append("need")
            if d.source == rv.SRC_CPR:
                tags.append("cpr")
            if d.source == rv.SRC_PAIRING:
                tags.append("paired")
            name = d.name + ("  [custom]" if d.is_custom else "")
            self.rel.add((name, d.qty, self.s.amps_text(d), d.source, ", ".join(d.lines)),
                         key=d.key, tags=tags)
        self.exc.clear()
        for e in st.excluded:
            from_cpr = (e.reason or "").startswith("From CPR")
            if e.device is not None:
                tags = ["dev"] + (["cpr_text"] if from_cpr else [])
                self.exc.add((", ".join(e.device.lines), e.device.name, e.device.qty, e.reason),
                             key=e.key, tags=tags)
            else:
                ln = e.line
                self.exc.add((ln.part_number, ln.description, ln.qty, e.reason), key=e.key,
                             tags=("cpr_text",) if from_cpr else ())
        self.pip.clear()
        for p in st.pipettors:
            self.pip.addItem(f"{p.model} - {p.label()}")
        self.cprt.clear()
        chk = self.s.cpr
        title = "SO vs CPR check (optional)"
        if chk is not None:
            title += (f"  -  Order: {os.path.basename(self.s.order_path) or '(none)'}"
                      f"  |  CPR: {os.path.basename(chk.cpr_path)}")
            custom_count = count_custom(custom_rows(chk))
            if custom_count:
                title += f"  -  {custom_count} custom part(s) (020)"
        self.cprf.setTitle(title)
        if chk is not None:
            for r in chk.rows:
                cpr_item = " ".join(x for x in (r.cpr_sk_pn, r.cpr_part_name) if x)
                so_item = " ".join(x for x in (r.so_product_number, r.so_product_name) if x)
                cpr_qty = f"{r.cpr_qty:g}" if r.cpr_qty is not None else ""
                so_qty = f"{r.so_qty:g}" if r.so_qty is not None else ""
                custom = "020" if project_context.is_custom_part_number(r.cpr_sk_pn) else ""
                vals = (r.status, r.type, custom, cpr_item, cpr_qty, so_item, so_qty, r.note)
                conflict = None
                if r.status == "Qty mismatch" and r.type == "Device" and r.cpr_sk_pn:
                    conflict = next((c for c in chk.conflicts if c.part_number == r.cpr_sk_pn), None)
                if conflict is not None and conflict.resolved:
                    vals = (f"Resolved: {conflict.final}", r.type, custom, cpr_item, cpr_qty,
                            so_item, so_qty, r.note)
                    self.cprt.add(vals, key=conflict.key, tags=("qtyok",))
                elif conflict is not None:
                    self.cprt.add(vals, key=conflict.key, tags=("qty",))
                elif r.status == "Qty mismatch":
                    self.cprt.add(vals, tags=("qty",))
                elif r.status == "Only in CPR":
                    self.cprt.add(vals, tags=("missing",))
                elif r.status in ("Info", "Out of scope"):
                    self.cprt.add(vals, tags=("info",))
                else:
                    self.cprt.add(vals, tags=("custom",) if custom else ())
        self.app.mark_stale()

    # ---- actions
    def _browse(self):
        p = _open_file(self, "Sales Order / Quote", "Excel (*.xlsx *.xlsm);;All files (*.*)",
                       _initialdir(self.app))
        if p:
            self.path.setText(p)

    def _load(self):
        p = self.path.text().strip()
        if not p or not os.path.exists(p):
            _warn(self, "Order", "Choose an .xlsx file first.")
            return
        try:
            st = self.s.load_order(p)
        except Exception as ex:
            _err(self, "Could not read the order", ex)
            return
        self.app.analysis.project.setText(self.s.options.project_name)
        self.refresh()
        self.say(f"Loaded {os.path.basename(p)}: {len(st.relevant)} DRD device(s), "
                 f"{len(st.excluded)} line(s) not part of the diagram.")
        if not st.pipettors:
            self.say("Add the pipettor(s) with 'Add...' in the Pipettors box.")

    def _blank(self):
        self.s.new_blank()
        self.refresh()
        self.say("Empty device list. Add devices and pipettors by hand.")

    def _move_out(self):
        keys = self.rel.selected_keys()
        if keys:
            self.s.move_out(keys, self.remember_out.isChecked())
            self.refresh()

    def _edit(self):
        keys = self.rel.selected_keys()
        if len(keys) != 1:
            return
        d = self.s.state.find(keys[0])
        r = EditDeviceDialog(self, d, self.s.amps_text(d)).run()
        if r:
            self.s.edit_device(d.key, r["qty"], r["amps"])
            self.refresh()

    def _add_customer(self):
        r = DevicePickerDialog(self, self.s.drd.all_names(), "Add customer-supplied device",
                               "Pick the DRD device(s) the customer supplies.", show_qty=True).run()
        if r:
            for n in r["names"]:
                try:
                    self.s.add_customer(n, r["qty"])
                except ValueError as ex:
                    _err(self, "Not added", ex)
            self.refresh()

    def _add_custom(self):
        r = CustomDeviceDialog(self).run()
        if r:
            self.s.add_custom(r["custom"], r["qty"])
            self.refresh()

    def _pairing(self):
        msgs, warns = self.s.apply_pairing()
        self.refresh()
        self.say(*(msgs or ["DRD §7 pairing: nothing to add."]))
        if warns:
            self.say(*["Warning: " + w for w in warns])

    def _map_drd(self):
        keys = self.exc.selected_keys()
        if len(keys) != 1:
            _info(self, "Map", "Select one line.")
            return
        e = self.s.state.find_excluded(keys[0])
        desc = e.line.description if e.line else e.device.name
        r = DevicePickerDialog(self, self.s.drd.all_names(), "Map line to DRD device(s)",
                               f"'{desc}' becomes the selected device(s). Pick several for a kit.",
                               show_remember=bool(e.line and e.line.part_number)).run()
        if r:
            try:
                self.s.map_line(e.key, r["names"], None, r["remember"])
            except Exception as ex:
                _err(self, "Not mapped", ex)
            self.refresh()

    def _map_custom(self):
        keys = self.exc.selected_keys()
        if len(keys) != 1:
            _info(self, "Map", "Select one line.")
            return
        e = self.s.state.find_excluded(keys[0])
        desc = e.line.description if e.line else e.device.name
        r = CustomDeviceDialog(self, desc, show_remember=bool(e.line and e.line.part_number)).run()
        if r:
            self.s.map_line(e.key, (), r["custom"], r["remember"])
            self.refresh()

    def _restore(self):
        keys = [k for k in self.exc.selected_keys()
                if self.s.state.find_excluded(k).device is not None]
        if not keys:
            _info(self, "Restore", "Select a device you moved out (blue text). Order "
                                   "lines need 'Map to DRD device'.")
            return
        self.s.restore(keys)
        self.refresh()

    def _ignore(self):
        keys = self.exc.selected_keys()
        self.s.ignore_always(keys)
        self.say(f"Saved 'always ignore' for {len(keys)} part #(s).")
        self.app.drd_tab.refresh()

    def _add_pip(self):
        r = PipettorDialog(self, self.s.pipettor_models(), self.s.pipettor_variants).run()
        if r:
            self.s.add_pipettor(r["model"], r["power"], r["amps"], r["variant"])
            self.refresh()

    def _rm_pip(self):
        sel = self.pip.selectedItems()
        if sel:
            self.s.remove_pipettor(self.pip.row(sel[0]))
            self.refresh()

    def _browse_cpr(self):
        p = _open_file(self, "CPR", "Word (*.docx);;All files (*.*)", _initialdir(self.app))
        if p:
            self.cpr_path.setText(p)
            self.cpr_file_radio.setChecked(True)

    def _download_cpr(self):
        """Download the SharePoint CPR and return its path ("" when the user stops)."""
        url = self.cpr_url.text().strip()
        if not url:
            _warn(self, "CPR", "Set the SharePoint CPR link first.")
            return ""
        folder = self.app.project_folder
        if folder:
            dest = project_context.resolve_data_dir(folder)[0] / "sources" / "cpr"
        else:
            dest = Path(tempfile.gettempdir()) / "WireDiagramBuilder" / "cpr"
        self.project_status.setText("Downloading CPR from SharePoint...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            path = download.download_cpr(url, dest)
        except download.DownloadError as ex:
            return self._cpr_download_failed(dest, ex)
        finally:
            QApplication.restoreOverrideCursor()
        self.s.cpr_source = "sharepoint"
        self.s.cpr_url = url
        self.cpr_path.setText(str(path))
        self.say(f"CPR: SharePoint (downloaded {datetime.now():%H:%M}) {path.name}")
        return str(path)

    def _cpr_download_failed(self, dest, error):
        """Offer the last downloaded copy or a local file after a failed download."""
        previous = []
        if Path(dest).is_dir():
            previous = sorted(Path(dest).glob("*.docx"),
                              key=lambda p: p.stat().st_mtime, reverse=True)
        if previous:
            last = previous[0]
            when = datetime.fromtimestamp(last.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
            ans = _ask_yes_no_cancel(
                self, "CPR download failed",
                f"{error}\n\nUse the last downloaded copy ({last.name}, {when})?\n\n"
                "Yes = use it, No = switch to Downloaded file, Cancel = stop.")
            if ans is None:
                return ""
            if ans:
                self.s.cpr_source = "sharepoint"
                self.s.cpr_url = self.cpr_url.text().strip()
                self.cpr_path.setText(str(last))
                self.say(f"CPR: SharePoint (last download {when}) {last.name}")
                return str(last)
        else:
            _warn(self, "CPR download failed", str(error))
            if not _ask_yes_no(self, "CPR", "Switch to a downloaded file?"):
                return ""
        self.cpr_file_radio.setChecked(True)
        return ""

    def _run_cpr(self):
        if self.cpr_share_radio.isChecked():
            p = self._download_cpr()
            if not p:
                return
        else:
            p = self.cpr_path.text().strip()
            if not p or not os.path.exists(p):
                _warn(self, "CPR", "Choose a CPR .docx file first.")
                return
            self.s.cpr_source = "file"
            self.s.cpr_url = ""
        cpr_dir = os.path.basename(os.path.dirname(os.path.abspath(p)))
        if not self.s.order_path or self.s.cpr_folder_mismatch(p):
            so = self.s.find_order_for_cpr(p, self.s.cpr_folder(p))
            if self.s.order_path:
                head = (f"The loaded order is from a different folder than the CPR.\n\n"
                        f"Order: {os.path.basename(os.path.dirname(self.s.order_path))}/"
                        f"{os.path.basename(self.s.order_path)}\n"
                        f"CPR: {cpr_dir}/{os.path.basename(p)}\n\n")
            else:
                head = "No order is loaded.\n\n"
            if so:
                ans = _ask_yes_no_cancel(
                    self, "Order / CPR mismatch",
                    head + f"Load {os.path.basename(so)} from the CPR's folder first?\n\n"
                    "Yes = load it, No = keep the current order, Cancel = stop.")
                if ans is None:
                    return
                if ans:
                    self.path.setText(so)
                    self._load()
                    if self.s.order_path != so:
                        return
            elif not _ask_ok_cancel(self, "Order / CPR mismatch",
                                    head + "No Sales Order Confirmation or Dynamics order-lines "
                                    "export was found in the CPR's folder. Run the check anyway?"):
                return
        try:
            msgs = self.s.run_cpr_check(p)
        except Exception as ex:
            _err(self, "Could not run the CPR check", ex)
            return
        self.refresh()
        self.say(f"Order: {os.path.basename(self.s.order_path) or '(none)'} | "
                 f"CPR: {os.path.basename(p)}", *msgs)
        self.say(*self._custom_lines())
        self._save_to_project(p)

    def _custom_lines(self):
        """Log lines listing the 020 custom parts the CPR check found."""
        rows = custom_rows(self.s.cpr)
        unique = []
        seen = set()
        for r in rows:
            pn = project_context.normalize_pn(r.cpr_sk_pn)
            if pn in seen:
                continue
            seen.add(pn)
            unique.append(r)
        if not unique:
            return ["Custom parts (020) in CPR: none"]
        lines = [f"Custom parts (020) in CPR: {len(unique)}"]
        for r in unique[:20]:
            qty = f"{r.cpr_qty:g}" if r.cpr_qty is not None else ""
            lines.append(f"  {r.cpr_sk_pn}  {r.cpr_part_name}  qty {qty}")
        return lines

    def _resolve_qty(self):
        chk = self.s.cpr
        if chk is None:
            return
        c = None
        sel = self.cprt.selected_keys()
        if sel:
            c = chk.find_conflict(sel[0])
        if c is None and chk.unresolved():
            c = chk.unresolved()[0]
        if c is None:
            _info(self, "No quantity conflicts", "No quantity conflicts to resolve.")
            return
        r = QtyResolveDialog(self, c).run()
        if r is not None:
            self.s.resolve_qty(c.key, r)
            self.refresh()
            self.say(f"{c.part_number}: final quantity {r}.")

    def _clear_cpr(self):
        self.s.clear_cpr_check()
        self.refresh()
        self.say("CPR check cleared.")


# ==========================================================================
# Tab 2 - Analysis
# ==========================================================================
class AnalysisTab(_Page):
    def __init__(self, app):
        super().__init__(app)
        self._build()

    def _build(self):
        opt, ol = _group("Options", QGridLayout)
        ol.setHorizontalSpacing(20)
        ol.setVerticalSpacing(10)
        self.project = QLineEdit()
        self.fac = {v: QRadioButton(v) for v in ("15A", "20A")}
        self.fac["15A"].setChecked(True)
        self._fac_group = QButtonGroup(self)
        for rb in self.fac.values():
            self._fac_group.addButton(rb)
        self.pc_cb = _combo(["(from order)"], width=220)
        self.hhs = _combo([HHS_MODE_LABELS[m] for m in HHS_MODES], HHS_MODE_LABELS["auto"], width=260)
        self.iso = QCheckBox("Keep a C19 VANTAGE on its own circuit")
        self.iso.setChecked(True)
        self.over = QCheckBox("Approve going over 80% (up to 100% of rating)")
        self.strip = QCheckBox("Power strip on every circuit (off = only when >2 connections)")
        self.strip.setChecked(True)
        fac_row = _row(self.fac["15A"], self.fac["20A"], None, spacing=20, margins=(0, 10, 0, 10))
        ol.addWidget(ham.field("Project", self.project), 0, 0)
        ol.addWidget(ham.field("Facility circuits", fac_row), 0, 1)
        ol.addWidget(ham.field("Main PC", self.pc_cb), 0, 2)
        ol.addWidget(ham.field("HHS connection", self.hhs), 0, 3)
        ol.setColumnStretch(0, 2)
        ol.setColumnStretch(2, 1)
        ol.setColumnStretch(3, 1)
        ol.addWidget(self.iso, 1, 0)
        ol.addWidget(self.over, 1, 1, 1, 3)
        ol.addWidget(self.strip, 2, 0, 1, 2)
        self.btn_csv = _btn("Export CSV...", self._export, icon="file-csv")
        self.btn_csv.setEnabled(False)
        ol.addWidget(_row(None, _btn("Save report (.txt)...", self._report, "ghost", "file-lines"),
                          self.btn_csv, _btn("Run analysis", self.run, "primary", "play")),
                     2, 2, 1, 2)
        self.lay.addWidget(opt)

        mid = QSplitter(Qt.Orientation.Horizontal)
        mid.setChildrenCollapsible(False)
        cf, cl = _group("Circuits")
        self.ct = TagTree(("Circuit / load", "Amps", "Plugs", "Notes"), (280, 70, 55, 160),
                          tree=True, rows=16)
        cl.addWidget(self.ct, 1)
        self.pin_cb = _combo([], width=150)
        cl.addWidget(_row(QLabel("Move selected load(s) to:"), self.pin_cb,
                          _btn("Move", self._pin, icon="arrow-right", size="small"), None))
        cl.addWidget(_row(_btn("Swap 2 loads", self._swap, "ghost", "arrows-left-right", "small"),
                          _btn("Clear moves", self._clear, "text", "eraser", "small"),
                          _btn("Remove selected", self._remove, "danger", "trash-can", "small"), None))
        mid.addWidget(cf)

        rf = QWidget()
        rl = QVBoxLayout(rf)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.setSpacing(12)
        isf, il = _group("Blocking issues (fix before export)")
        self.issues = TagTree(("Issue",), (400,), multi=False, rows=5)
        self.issues.setHeaderHidden(True)
        self.issues.setFixedHeight(130)
        il.addWidget(self.issues)
        rl.addWidget(isf)
        repf, repl = _group("Report")
        self.rep = _text_view(18)
        repl.addWidget(self.rep)
        rl.addWidget(repf, 1)
        mid.addWidget(rf)
        mid.setStretchFactor(0, 2)
        mid.setStretchFactor(1, 3)
        mid.setSizes([620, 580])
        self.lay.addWidget(mid, 1)
        self.status = ham.label("Not run.", "muted")
        self.lay.addWidget(self.status)

    def _set_status(self, text, role):
        self.status.setText(text)
        ham.set_prop(self.status, "role", role)

    def refresh_choices(self):
        cur = self.pc_cb.currentText()
        self.pc_cb.clear()
        self.pc_cb.addItems(["(from order)"] + list(self.s.drd.pcs.keys()))
        self.pc_cb.setCurrentText(cur if cur else "(from order)")

    def mark_stale(self):
        if self.s.result is None:
            self.btn_csv.setEnabled(False)
            self._set_status("Device list changed - run the analysis again.", "warning")

    def _sync_options(self):
        o = self.s.options
        o.project_name = self.project.text().strip()
        o.facility_circuit = "20A" if self.fac["20A"].isChecked() else "15A"
        pc = self.pc_cb.currentText()
        o.main_pc = "" if pc == "(from order)" else pc
        inv = {v: k for k, v in HHS_MODE_LABELS.items()}
        o.hhs_mode = inv.get(self.hhs.currentText(), "auto")
        o.isolate_vantage = self.iso.isChecked()
        o.over_80_approved = self.over.isChecked()
        o.always_power_strip = self.strip.isChecked()

    def load_options(self):
        """Set the option widgets from the session (the inverse of _sync_options)."""
        o = self.s.options
        self.refresh_choices()
        self.project.setText(o.project_name or "")
        self.fac["20A" if str(o.facility_circuit).startswith("20") else "15A"].setChecked(True)
        self.pc_cb.setCurrentText(o.main_pc or "(from order)")
        self.hhs.setCurrentText(HHS_MODE_LABELS.get(o.hhs_mode, HHS_MODE_LABELS["auto"]))
        self.iso.setChecked(bool(o.isolate_vantage))
        self.over.setChecked(bool(o.over_80_approved))
        self.strip.setChecked(bool(o.always_power_strip))

    def run(self):
        if not self.s.state.pipettors and not _ask_yes_no(
                self, "No pipettor", "No pipettor selected. Run anyway?"):
            return
        self._sync_options()
        try:
            self.s.run_analysis()
        except Exception as ex:
            _err(self, "Analysis failed", ex)
            return
        self.show_result()

    def show_result(self):
        res = self.s.result
        self.ct.clear()
        self.issues.clear()
        if res is None:
            return
        pins = self.s.moved
        shown, children = set(), set()
        targets = [f"Circuit {c.num}" for c in res.circuits] + ["New circuit"]
        cur = self.pin_cb.currentText()
        self.pin_cb.clear()
        self.pin_cb.addItems(targets)
        self.pin_cb.setCurrentText(cur if cur in targets else targets[0])
        for c in res.circuits:
            pct = (c.load / float(c.rating.rstrip("A")) * 100) if c.rating.rstrip("A") else 0
            note = c.outlet + (" | power strip" if c.power_strip else "") + \
                (" | dedicated" if c.dedicated else "")
            tag = ("over",) if c.load > c.cap + 1e-9 else ()
            parent = self.ct.add((f"Circuit {c.num} ({c.rating}, {pct:.0f}%)", f"{c.load:.1f}",
                                  c.connections, note), key=f"C{c.num}", tags=tag)
            for ld in c.loads:
                row = self.ct.add((ld.key, f"{ld.amps:.1f}", ld.plugs,
                                   "moved by user" if ld.key in pins else ""),
                                  key="L:" + ld.key, tags=("pinned",) if ld.key in pins else (),
                                  parent=parent)
                shown.add(ld.unit.id)
                if ld.unit.id in children:
                    continue
                children.add(ld.unit.id)
                for ch in res.units:
                    if ch.parent == ld.unit.id:
                        self.ct.add((ch.id, f"{ch.load:.1f}", ch.plugs, "child device"),
                                    key="U:" + ch.id, tags=("info",), parent=row)
                        shown.add(ch.id)
        on_circuit = {ld.unit.id for c in res.circuits for ld in c.loads}
        rest = [u for u in res.units if u.id not in on_circuit and u.id not in shown]
        if rest:
            parent = self.ct.add(("Not on a circuit", "", "", ""), key="NC", tags=("info",))
            for u in rest:
                self.ct.add((u.id, f"{u.load:.1f}", u.plugs, u.role),
                            key="U:" + u.id, tags=("info",), parent=parent)
        self.ct.expandAll()
        for i in res.issues:
            self.issues.add((i,), tags=("over",))
        _set_text(self.rep, res.report)
        self.btn_csv.setEnabled(bool(res.ok))
        self._set_status(
            ("OK - ready to export." if res.ok else f"{len(res.issues)} blocking issue(s).")
            + f"  {len(res.warnings)} warning(s), {len(res.assumptions)} assumption(s)."
            + ("  Edited circuit layout (Clear moves to undo)." if self.s.options.manual_circuits else ""),
            "positive" if res.ok else "error")
        self.app.diagram.refresh_source()

    def _load_keys(self):
        return [k for k in self.ct.selected_keys() if k.startswith("L:")]

    def _pin(self):
        sel = self._load_keys()
        if not sel:
            _info(self, "Move", "Select a load (not a circuit row).")
            return
        t = self.pin_cb.currentText()
        if not t:
            return
        target = "new" if t == "New circuit" else int(t.split()[-1])
        self._sync_options()
        try:
            self.s.move_loads([i[2:] for i in sel], target)
        except Exception as ex:
            _err(self, "Analysis failed", ex)
        self.show_result()

    def _swap(self):
        sel = self._load_keys()
        if len(sel) != 2:
            _info(self, "Swap", "Select exactly two loads (Ctrl+click).")
            return
        self._sync_options()
        try:
            self.s.swap_loads(sel[0][2:], sel[1][2:])
        except Exception as ex:
            _err(self, "Analysis failed", ex)
        self.show_result()

    def _clear(self):
        self._sync_options()
        self.s.clear_pins()
        self.show_result()

    def _remove(self):
        res = self.s.result
        if res is None:
            _info(self, "Remove selected", "Run the analysis first.")
            return
        ids, seen = [], set()
        for k in self.ct.selected_keys():
            if k.startswith("L:"):
                found = [k[2:].split("#plug")[0]]
            elif k.startswith("U:"):
                found = [k[2:]]
            elif k.startswith("C"):
                try:
                    num = int(k[1:])
                except ValueError:
                    continue
                found = [ld.unit.id for c in res.circuits if c.num == num for ld in c.loads]
            else:
                continue
            for uid in found:
                if uid not in seen:
                    seen.add(uid)
                    ids.append(uid)
        if not ids:
            self._set_status("Select one or more items to remove.", "warning")
            return
        kids = [u for u in res.units if u.parent in seen and u.id not in seen]
        text = "Remove these units from the analysis?\n\n" + "\n".join(ids[:15])
        if len(ids) > 15:
            text += f"\n... and {len(ids) - 15} more"
        if kids:
            ans = _ask_yes_no_cancel(self, "Remove selected",
                                     text + f"\n\nAlso remove {len(kids)} child device(s)?")
            if ans is None:
                return
            with_children = bool(ans)
        else:
            if not _ask_ok_cancel(self, "Remove selected", text):
                return
            with_children = False
        try:
            msgs = self.s.remove_units(ids, with_children)
        except Exception as ex:
            _warn(self, "Remove selected", str(ex) or ex.__class__.__name__)
            return
        self.app.review.refresh()
        self.show_result()
        for m in msgs:
            self.app.review.say(m)

    def _export(self):
        name = (self.s.options.project_name or "power_distribution").replace(" ", "_")
        p = _save_file(self, "Export Power Distribution CSV", "CSV (*.csv)",
                       f"{name}_power_distribution.csv", _initialdir(self.app))
        if not p:
            return
        try:
            self.s.export_csv(p)
            self.app.diagram.csv.setText(p)
            _info(self, "Saved", f"Saved {p}")
        except Exception as ex:
            _err(self, "Not exported", ex)
            return
        _record_output(self.app, "csv", p)

    def _report(self):
        p = _save_file(self, "Save report", "Text (*.txt)", "report.txt", _initialdir(self.app))
        if p:
            try:
                self.s.export_report(p)
            except Exception as ex:
                _err(self, "Not saved", ex)


# ==========================================================================
# Tab 3 - Diagram
# ==========================================================================
class UtilitiesDialog(_Dialog):
    """Per-device air / water / E-STOP / gases for the top-down diagram."""

    def __init__(self, master, model, util):
        super().__init__(master, "Utilities (top-down diagram)")
        self.model = model
        self.rows = {}
        for d in model.devices:
            u = util.get(d.id)
            self.rows[d.id] = UtilityRow(
                d.id, u.air_psi if u else "", u.water if u else "",
                bool(u.estop) if u else False, u.gases if u else "", u.notes if u else "")
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(0, 0, 0, 0)
        self.tree = TagTree(("Device", "Air PSI", "Water", "E-STOP", "Gases", "Notes"),
                            (240, 70, 110, 70, 110, 160), multi=False, rows=16)
        self.tree.setMinimumWidth(800)
        self.tree.itemSelectionChanged.connect(self._load)
        lay.addWidget(self.tree, 1)
        self.air, self.water, self.gases, self.notes = (QLineEdit() for _ in range(4))
        self.estop = QCheckBox("On the E-STOP circuit")
        form = QWidget()
        g = _grid(form)
        g.addWidget(ham.field("Air PSI", self.air), 0, 0)
        g.addWidget(ham.field("Water", self.water), 0, 1)
        g.addWidget(ham.field("Gases (; separated)", self.gases), 0, 2)
        g.addWidget(ham.field("Notes", self.notes), 1, 0, 1, 2)
        g.addWidget(self.estop, 1, 2)
        lay.addWidget(form)
        lay.addWidget(_row(_hint("Select a device, edit the fields, then Apply."), None,
                           _btn("Apply", self._apply)))
        self._fill()
        self.buttons()

    def _values(self, r):
        return (r.device_id, r.air_psi, r.water, "yes" if r.estop else "", r.gases, r.notes)

    def _fill(self):
        self.tree.clear()
        for d in self.model.devices:
            self.tree.add(self._values(self.rows[d.id]), key=d.id)

    def _current(self):
        keys = self.tree.selected_keys()
        return keys[0] if keys else None

    def _load(self):
        k = self._current()
        if k is None:
            return
        r = self.rows[k]
        self.air.setText(r.air_psi)
        self.water.setText(r.water)
        self.gases.setText(r.gases)
        self.notes.setText(r.notes)
        self.estop.setChecked(bool(r.estop))

    def _apply(self):
        k = self._current()
        if k is None:
            _info(self, "Edit utilities", "Select a device first.")
            return
        r = self.rows[k]
        r.air_psi = self.air.text().strip()
        r.water = self.water.text().strip()
        r.gases = self.gases.text().strip()
        r.notes = self.notes.text().strip()
        r.estop = self.estop.isChecked()
        for it in self.tree.selectedItems():
            for c, v in enumerate(self._values(r)):
                it.setText(c, str(v))

    def _ok(self):
        self.finish(self.rows)


class DiagramTab(_Page):
    def __init__(self, app):
        super().__init__(app)
        ed, el = _group("Edit existing diagram")
        self.edit_status = ham.label("", "muted")
        self.edit_status.setWordWrap(True)
        el.addWidget(_row(_btn("Edit existing diagram...", self._edit_existing, "primary", "pen",
                               "compact"), None))
        el.addWidget(self.edit_status)
        self.lay.addWidget(ed)
        sty, sl = _group("Diagram style", QHBoxLayout)
        self.rb_std = QRadioButton("Standard (columns)")
        self.rb_td = QRadioButton("Top-down view")
        self.rb_std.setChecked(True)
        self._style_group = QButtonGroup(self)
        self._style_group.addButton(self.rb_std)
        self._style_group.addButton(self.rb_td)
        self._style_group.buttonClicked.connect(lambda _b: self._style_changed())
        sl.addWidget(self.rb_std)
        sl.addWidget(self.rb_td)
        sl.addStretch(1)
        self.lay.addWidget(sty)
        top, tl = _group("Source", QGridLayout)
        tl.setHorizontalSpacing(12)
        self.rb_cur = QRadioButton("Current analysis")
        self.rb_csv = QRadioButton("Power Distribution CSV:")
        self.rb_csv.setChecked(True)
        self._src_group = QButtonGroup(self)
        self._src_group.addButton(self.rb_cur)
        self._src_group.addButton(self.rb_csv)
        self._src_group.buttonClicked.connect(lambda _b: self._summary())
        self.csv = QLineEdit()
        tl.addWidget(self.rb_cur, 0, 0)
        tl.addWidget(self.rb_csv, 1, 0)
        tl.addWidget(self.csv, 1, 1)
        tl.addWidget(_btn("Browse...", self._browse, "ghost", "folder-open"), 1, 2)
        tl.setColumnStretch(1, 1)
        self.last = ""
        self.btn_open = _btn("Open diagram", self._open, icon="up-right-from-square")
        self.btn_open.setEnabled(False)
        tl.addWidget(_row(None, self.btn_open,
                          _btn("Generate .drawio...", self._gen, "primary", "file-export")),
                     2, 0, 1, 3)
        self.top = top
        self.lay.addWidget(top)
        self.td, tdl = _group("Top-down view")
        self.include_ref = QCheckBox("Include standard diagram page")
        self.compact = QCheckBox("Compact spacing")
        self.compact.setChecked(True)
        self.compact.setToolTip("Close up empty rows and columns in the generated diagram. "
                                "Blocks keep their order; the layout file is not changed.")
        tdl.addWidget(_hint("Uses the current analysis. Create a layout, arrange the blocks in "
                            "draw.io and save, then click Add connections."))
        self.btn_layout = _btn("Create layout...", self._create_layout)
        tdl.addWidget(_row(_btn("Edit utilities...", self._utilities, "ghost"),
                           self.btn_layout,
                           _btn("Open layout", self._open_layout, "ghost"),
                           self.include_ref, self.compact, None,
                           _btn("Add connections...", self._add_connections, "primary")))
        self.td.setVisible(False)
        self.lay.addWidget(self.td)
        self.txt = _text_view(24)
        self.lay.addWidget(self.txt, 1)
        self._edit_warned = False
        self.refresh_source()

    def _src(self):
        return "current" if self.rb_cur.isChecked() else "csv"

    def _set_src(self, v):
        (self.rb_cur if v == "current" else self.rb_csv).setChecked(True)

    def _style_changed(self):
        td = self.rb_td.isChecked()
        self.td.setVisible(td)
        self.top.setVisible(not td)

    def refresh_edit_mode(self):
        edit = bool(self.s.edit_source) and self.s.edit_kind in ("topdown", "layout")
        self.btn_layout.setText("Update layout..." if edit else "Create layout...")

    def _edit_warning(self):
        if not self.s.edit_source or self._edit_warned:
            return
        self._edit_warned = True
        self.app.review.say("Lines or notes drawn by hand on the old diagram are not carried "
                            "over; block positions are.")

    def _default_dir(self):
        src = self.s.edit_source
        return os.path.dirname(src) if src else _initialdir(self.app)

    def _default_name(self, name):
        return os.path.basename(_next_revision(self.s.edit_source)) if self.s.edit_source else name

    def _edit_existing(self, path=None):
        s = self.s
        if (s.state.relevant or s.state.pipettors or s.result is not None) and not _ask_yes_no(
                self, "Edit existing diagram",
                "Replace the current work with the diagram's contents?"):
            return
        if not path:
            path = _open_file(self, "Edit existing diagram", "draw.io diagrams (*.drawio *.xml)",
                              _initialdir(self.app))
            if not path:
                return
        try:
            imp = s.open_diagram(path)
        except NeedsCsv as ex:
            _info(self, "Edit existing diagram",
                  "This diagram has no device list embedded (it was made before edit support).\n\n"
                  "Pick the power distribution CSV that belongs to it.")
            csv_path = _open_file(self, "Power Distribution CSV", "CSV (*.csv)", ex.folder)
            if not csv_path:
                return
            try:
                imp = s.open_diagram(path, csv_path)
            except Exception as ex2:
                _warn(self, "Edit existing diagram", str(ex2) or ex2.__class__.__name__)
                return
        except Exception as ex:
            _warn(self, "Edit existing diagram", str(ex) or ex.__class__.__name__)
            return
        self.app.load_from_session()
        kind = "top-down" if s.edit_kind in ("topdown", "layout") else "standard"
        self.edit_status.setText(
            f"Editing: {os.path.basename(path)} ({kind})"
            + (" - full state restored" if imp.session
               else " - rebuilt from CSV; excluded lines and CPR results not restored"))
        for w in imp.warnings:
            self.app.review.say(w)
        self.app.review.say(f"Opened {os.path.basename(path)} for editing.")
        self.app.nav.setCurrent(0)

    def refresh_source(self):
        ok = self.s.can_export()
        self.rb_cur.setEnabled(bool(ok))
        if ok and self._src() == "csv" and not self.csv.text():
            self._set_src("current")
        if not ok and self._src() == "current":
            self._set_src("csv")
        self._summary()

    def _browse(self):
        p = _open_file(self, "Power Distribution CSV", "CSV (*.csv);;All files (*.*)",
                       _initialdir(self.app))
        if p:
            self.csv.setText(p)
            self._set_src("csv")
            self._summary()

    def _model(self):
        if self._src() == "current":
            return self.s.result.model if self.s.can_export() else None
        p = self.csv.text().strip()
        if p and os.path.exists(p):
            return self.s.load_csv(p)
        return None

    def _summary(self):
        try:
            m = self._model()
        except Exception as ex:
            _set_text(self.txt, f"Could not read CSV: {ex}")
            return
        if m is None:
            _set_text(self.txt, "Pick a source.")
            return
        lines = [f"Project: {m.meta.get('project_name', '')}",
                 f"Schema {m.meta.get('schema_version', '')} | DRD v{m.meta.get('drd_version', '?')}"
                 f" | StyleGuide v{m.meta.get('styleguide_version', '?')}", "",
                 "Circuits:"]
        for c in m.circuits:
            lines.append(f"  {c.circuit}: {c.load_a}A {c.voltage_outlet}"
                         + (" (power strip)" if str(c.power_strip).lower() in ("yes", "true") else "")
                         + f" - {c.devices}")
        lines += ["", f"Devices ({len(m.devices)}):"]
        for d in m.devices:
            lines.append(f"  {d.id:<34} {d.category:<9} {d.role:<9} circuit {d.circuit or '-'}")
        lines += ["", f"Connections: {len(m.connections)}"]
        _set_text(self.txt, "\n".join(lines))

    def _gen(self):
        name = (self.s.options.project_name or "wiring_diagram").replace(" ", "_")
        p = _save_file(self, "Save wiring diagram", "draw.io (*.drawio)",
                       self._default_name(f"{name}_Wiring_Diagram.drawio"), self._default_dir())
        if not p:
            return
        try:
            csv_path = self.csv.text().strip() if self._src() == "csv" else None
            if self._src() == "csv" and not csv_path:
                raise RuntimeError("Choose a CSV first.")
            self.s.generate_diagram(p, csv_path)
        except Exception as ex:
            _err(self, "Diagram not generated", ex)
            return
        self.last = p
        self.btn_open.setEnabled(True)
        _record_output(self.app, "drawio", p)
        self._edit_warning()
        if _ask_yes_no(self, "Saved", f"Saved {p}\n\nOpen it now?"):
            self._open()

    def _open(self):
        if not self.last or not os.path.exists(self.last):
            _warn(self, "Open diagram", "Generate a diagram first.")
            return
        self._open_path(self.last)

    def _open_path(self, path):
        try:
            if hasattr(os, "startfile"):
                os.startfile(path)
            else:
                import subprocess
                subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])
        except OSError as ex:
            _msg(self, QMessageBox.Icon.Critical, "Could not open diagram",
                 f"{ex}\n\nIs draw.io installed and set as the app for .drawio files?\n\n{path}")

    # ---- top-down view --------------------------------------------------
    def _project(self):
        return (self.s.options.project_name or "System").replace(" ", "_")

    def _utilities(self):
        try:
            model = self.s.topdown_model()
        except Exception:
            _info(self, "Top-down view", "Run the analysis first.")
            return
        try:
            util = self.s.get_utilities(model)
        except Exception as ex:
            _err(self, "Utilities", ex)
            return
        res = UtilitiesDialog(self, model, util).run()
        if res is not None:
            self.s.set_utilities(res)

    def _create_layout(self):
        name = f"{self._project()}_TopDown_Layout.drawio"
        if self.s.edit_kind == "layout":
            name = self._default_name(name)
        elif self.s.edit_source:
            name = os.path.splitext(self._default_name(name))[0] + "_Layout.drawio"
        p = _save_file(self, "Save top-down layout", "draw.io (*.drawio)", name,
                       self._default_dir())
        if not p:
            return
        if self.s.edit_source and self.s.edit_kind in ("topdown", "layout"):
            try:
                path, lib, new_ids = self.s.update_topdown_layout(p)
            except Exception as ex:
                _err(self, "Layout not updated", ex)
                return
            self._edit_warning()
            if not new_ids:
                ask = "All blocks keep their positions. Generate the top-down diagram now?"
            else:
                ask = (f"All existing blocks keep their positions. {len(new_ids)} block(s) are "
                       "new or not placed yet:\n  " + "\n  ".join(new_ids[:15])
                       + ("\n  ..." if len(new_ids) > 15 else "")
                       + "\n\nYes = place them automatically and generate the diagram now.\n"
                       "No = open the layout to place them yourself.")
            if _ask_yes_no(self, "Update layout", ask):
                self._add_connections(path, fresh=True)
                return
            self._open_path(path)
            _info(self, "Update layout",
                  "The layout file has no lines; that is expected.\n\n"
                  "Drag the new blocks from the device tray into the System footprint, save the "
                  "file in draw.io, then click \"Add connections...\" here to generate the "
                  "diagram with all connections.")
            return
        try:
            path, lib = self.s.create_topdown_layout(p)
        except Exception as ex:
            _err(self, "Layout not created", ex)
            return
        prefs = _load_prefs()
        if prefs.get("show_help", True):
            _info(self, "Top-down layout",
                  "The layout file has no connections yet.\n\n"
                  "1. Drag the blocks you need from the device tray into the System footprint.\n"
                  "2. Optional library: in draw.io use File > Open Library from > Device... and "
                  f"pick\n{lib}\n(do this once; the app overwrites the same file for each "
                  "project).\n"
                  "3. Resize and rotate the blocks freely. Do not add connection lines.\n"
                  "4. Save the file in draw.io.\n"
                  "5. Then click \"Add connections...\" here.")
            prefs["show_help"] = _ask_yes_no(self, "Top-down layout", "Show this again next time?")
            _save_prefs(prefs)
        self._open_path(path)

    def _open_layout(self):
        p = self.s.topdown_layout
        if not p or not os.path.exists(p):
            _warn(self, "Open layout", "Create a layout first.")
            return
        self._open_path(p)

    def _add_connections(self, path=None, fresh=False):
        start = self.s.topdown_layout or _initialdir(self.app)
        p = path if isinstance(path, str) and path else _open_file(
            self, "Top-down layout", "draw.io (*.drawio);;All files (*.*)", start)
        if not p:
            return
        if not fresh and self.s.layout_saved_since_create(p) is False:
            if not _ask_yes_no(self, "Add connections",
                               "The layout has not been saved since it was created. "
                               "Continue anyway?"):
                return
        try:
            layout = self.s.read_topdown_layout(p)
        except Exception as ex:
            _err(self, "Layout not read", ex)
            return
        summary = self.s.topdown_summary(layout)
        if not _ask_ok_cancel(self, "Add connections", summary[:3000]):
            return
        use_current = False
        if self.s.topdown_model_differs(layout):
            use_current = _ask_yes_no(
                self, "Add connections",
                "The layout was made from a different device list than the current analysis. "
                "Use the current analysis instead? (No = use the device list stored in the "
                "layout)")
        out = _save_file(self, "Save top-down wiring diagram", "draw.io (*.drawio)",
                         self._default_name(f"{self._project()}_TopDown_Wiring_Diagram.drawio"),
                         self._default_dir())
        if not out:
            return
        try:
            warns = self.s.generate_topdown(p, out, use_current=use_current,
                                            include_reference=self.include_ref.isChecked(),
                                            compact=self.compact.isChecked())
        except Exception as ex:
            _err(self, "Diagram not generated", ex)
            return
        self.last = out
        self.btn_open.setEnabled(True)
        self._edit_warning()
        lines = [summary, ""]
        lines += (["Warnings:"] + [f"  {w}" for w in warns]) if warns else ["No warnings."]
        _set_text(self.txt, "\n".join(lines))
        if _ask_yes_no(self, "Saved", f"Saved {out}\n\nOpen it now?"):
            self._open_path(out)


# ==========================================================================
# Tab 4 - DRD
# ==========================================================================
class DRDTab(_Page):
    def __init__(self, app):
        super().__init__(app)
        self.ver = QLabel("")
        self.ver.setFont(ham.font("body", 15, QFont.Weight.DemiBold))
        self.lay.addWidget(_row(self.ver, None,
                                _btn("Rebuild from DRD HTML...", self._rebuild, "primary", "rotate")))
        vf, vl = _group("DRD import issues")
        self.val = _text_view(10)
        vl.addWidget(self.val)
        self.lay.addWidget(vf, 1)
        rf, rl = _group("Saved part # rules (stored outside the DRD)")
        self.rules = TagTree(("Part #", "Action", "Devices", "Note"), (120, 80, 250, 250), rows=8)
        rl.addWidget(self.rules, 1)
        rl.addWidget(_row(_btn("Delete selected rule(s)", self._del, "danger", "trash-can", "small"), None))
        self.lay.addWidget(rf, 1)
        self.refresh()

    def refresh(self):
        self.ver.setText(self.s.version_line() + f"  |  App v{APP_VERSION}")
        v = list(dict.fromkeys(self.s.drd.validation))
        _set_text(self.val, "\n".join("- " + x for x in v) if v else "No issues found.")
        self.rules.clear()
        for k, r in sorted(self.s.overrides.rules.items()):
            devs = ", ".join(r.get("devices", []) + [c.get("name", "custom") for c in r.get("custom", [])])
            self.rules.add((r.get("pn", k), r.get("action"), devs, r.get("note", "")), key=k)

    def _del(self):
        for k in self.rules.selected_keys():
            pn = self.s.overrides.rules.get(k, {}).get("pn", k)
            self.s.overrides.remove(pn)
        self.refresh()

    def _rebuild(self):
        p = _open_file(self, "DeviceReferenceDatabase_v*.html", "HTML (*.html *.htm)")
        if not p:
            return
        try:
            drd = rebuild_drd(p)
        except Exception as ex:
            _err(self, "DRD not rebuilt", ex)
            return
        self.app.set_drd(drd, os.path.basename(p))
        _info(self, "DRD", f"Loaded DRD v{drd.version}. Reload the order on the Review "
                           f"page so it is matched against the new DRD.")


# ==========================================================================
PAGES = [("1. Review order", "list-check", "Review order"),
         ("2. Power analysis", "bolt", "Power analysis"),
         ("3. Wiring diagram", "diagram-project", "Wiring diagram"),
         ("DRD", "database", "Device Reference Database")]


class _FitScroll(QScrollArea):
    """Fills the window with the page, scrolling only when the window is below its minimum height."""

    def __init__(self, page):
        super().__init__()
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidget(page)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        page = self.widget()
        need = page.minimumSizeHint()
        bar = self.verticalScrollBar().sizeHint().width()
        width, height = self.width(), self.height()

        def need_height(w):
            lay = page.layout()
            if lay is not None and lay.hasHeightForWidth():
                return max(need.height(), lay.totalMinimumHeightForWidth(w))
            return need.height()

        if need_height(width) > height:
            width -= bar
        width = max(width, need.width())
        if width > self.width():
            height -= bar
        page.resize(width, max(height, need_height(width)))


class MainWindow(QMainWindow):
    def __init__(self, session: Session, settings: QSettings | None = None, project_folder=None,
                 cpr_url=None):
        super().__init__()
        self.session = session
        self.settings = settings or QSettings(*SETTINGS)
        self.cpr_url_override = str(cpr_url or "").strip()
        folder = str(project_folder or "").strip().strip('"')
        self.project_folder = os.path.normpath(folder) if folder and os.path.isdir(folder) else ""
        self.session.project_folder = self.project_folder
        title = f"{APP_TITLE} v{APP_VERSION}"
        if self.project_folder:
            title += f" - {os.path.basename(self.project_folder)}"
        self.setWindowTitle(title)
        if folder and not self.project_folder:
            QTimer.singleShot(200, lambda: _warn(
                self, APP_TITLE, f"Project folder not found:\n{folder}\n\n"
                                 "Continuing without a project folder."))
        self.resize(1440, 900)
        self.setMinimumSize(1100, 700)
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.nav = ham.NavRail([(n, i) for n, i, _ in PAGES], width=230)
        h.addWidget(self.nav)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        h.addLayout(right, 1)
        self.page_title = ham.label(PAGES[0][2], "title-xl")
        self.mode_btn = _btn("", self.toggle_mode, "text", size="small")
        right.addWidget(_row(self.page_title, None, ham.label(f"{APP_TITLE} v{APP_VERSION}", "muted"),
                             self.mode_btn, spacing=16, margins=(24, 14, 16, 8)))
        self.stack = QStackedWidget()
        right.addWidget(self.stack, 1)

        self.drd_tab = None
        self.diagram = None
        self.analysis = AnalysisTab(self)
        self.review = ReviewTab(self)
        self.diagram = DiagramTab(self)
        self.drd_tab = DRDTab(self)
        review_scroll = _FitScroll(self.review)
        for page in (review_scroll, self.analysis, self.diagram, self.drd_tab):
            self.stack.addWidget(page)
        self.nav.currentChanged.connect(self._go)
        self._sync_mode_button()
        self.analysis.refresh_choices()
        self.review.refresh()
        self.review.say(self.session.version_line())

    def _go(self, index):
        self.stack.setCurrentIndex(index)
        self.page_title.setText(PAGES[index][2])

    def _sync_mode_button(self):
        dark = ham.current_mode() == "dark"
        self.mode_btn.setText("Light mode" if dark else "Dark mode")
        ham.set_icon(self.mode_btn, "sun" if dark else "moon")

    def toggle_mode(self):
        mode = ham.toggle_mode()
        self.settings.setValue("ui/mode", mode)
        for tree in self.findChildren(TagTree):
            tree.repaint_tags()
        self._sync_mode_button()

    def load_from_session(self):
        """Show the session's restored state on every page (after opening a diagram)."""
        s = self.session
        self.review.path.setText(s.order_path or "")
        self.review.refresh()
        if s.cpr_url:
            self.review.cpr_url.setText(s.cpr_url)
            self.review.cpr_share_radio.setChecked(True)
        self.analysis.load_options()
        self.analysis.show_result()
        d = self.diagram
        (d.rb_td if s.edit_kind in ("topdown", "layout") else d.rb_std).setChecked(True)
        d.include_ref.setChecked(bool(s.include_reference))
        d._style_changed()
        d.refresh_source()
        d.refresh_edit_mode()

    def mark_stale(self):
        if self.analysis is not None:
            self.analysis.mark_stale()
        if self.diagram is not None:
            self.diagram.refresh_source()

    def set_drd(self, drd, source):
        self.session.drd = drd
        self.session.drd_source = source
        self.session.result = None
        self.analysis.refresh_choices()
        self.drd_tab.refresh()
        self.review.refresh()
        self.review.say(self.session.version_line())


def main(project_folder=None, cpr_url=None, edit_diagram=None):
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    settings = QSettings(*SETTINGS)
    ham.apply_theme(app, str(settings.value("ui/mode", "light")))
    try:
        session = Session.open()
    except Exception as ex:
        _msg(None, QMessageBox.Icon.Critical, APP_TITLE, f"Could not load the DRD:\n{ex}")
        return
    win = MainWindow(session, settings, project_folder=project_folder, cpr_url=cpr_url)
    win.show()
    if edit_diagram:
        QTimer.singleShot(0, lambda: win.diagram._edit_existing(edit_diagram))
    app.exec()


if __name__ == "__main__":
    main()
