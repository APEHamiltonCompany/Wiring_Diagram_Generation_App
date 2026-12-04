"""
session.py - the non-GUI controller behind the Review / Analysis / Diagram tabs.

The GUI (gui.py) only draws widgets and calls these methods, so every step can
be tested without a display:

    s = Session.open()                      # loads the newest DRD
    s.load_order("SO.xlsx")                 # -> Relevant / Not part of diagram
    s.add_pipettor("VANTAGEline", "L14-20")
    s.apply_pairing()
    res = s.run_analysis()
    s.export_csv("x.csv"); s.generate_diagram("x.drawio")

Only part numbers are matched automatically (review.sort_order). Nothing here
guesses devices from descriptions.
"""
from __future__ import annotations

import json
import os
import shutil

from .drd import (DRD, bundled_data_dir, user_data_dir, find_latest_html, build_and_cache,
                  styleguide_version, version_tuple)
from .xlsx_parser import parse_xlsx
from .pn_overrides import PNOverrides
from . import review as rv
from . import cpr_check as cc
from .so_cpr_check import so_reader
from .power_engine import PowerEngine, EngineOptions, HHS_MODES, HHS_MODE_LABELS
from .csv_io import write_csv, read_csv
from .drawio_gen import generate_drawio

APP_VERSION = "2.1.0"


# --------------------------------------------------------------------------
# DRD loading: the newest of (user-rebuilt JSON, bundled JSON, bundled HTML)
# --------------------------------------------------------------------------
def _json_version(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f).get("version", "")
    except (OSError, ValueError):
        return None


def locate_drd():
    """Return (DRD, source description)."""
    cands = []
    dirs = [("bundled", bundled_data_dir())]
    if os.path.normcase(os.path.abspath(user_data_dir())) != os.path.normcase(
            os.path.abspath(bundled_data_dir())):
        dirs.insert(0, ("user", user_data_dir()))
    for label, d in dirs:
        p = os.path.join(d, "drd.json")
        v = _json_version(p) if os.path.exists(p) else None
        if v is not None:
            cands.append((version_tuple(v), label == "user", p, f"{label} drd.json"))
    html, hv = find_latest_html(bundled_data_dir())
    if cands:
        cands.sort(reverse=True)
        best = cands[0]
        # a newer DRD HTML shipped than any cached JSON -> parse the HTML
        if html and version_tuple(hv) > best[0]:
            return DRD.load(html_path=html), os.path.basename(html)
        return DRD.load(json_path=best[2]), best[3]
    if html:
        return DRD.load(html_path=html), os.path.basename(html)
    raise FileNotFoundError("No DRD found. Put drd.json or DeviceReferenceDatabase_v*.html "
                            "in the data folder.")


def rebuild_drd(html_path):
    """Parse a DRD HTML into the writable user folder and return the new DRD."""
    out = os.path.join(user_data_dir(), "drd.json")
    db = build_and_cache(html_path, out)
    try:   # keep a copy of the source HTML beside it for reference
        shutil.copy2(html_path, os.path.join(user_data_dir(), os.path.basename(html_path)))
    except (OSError, shutil.SameFileError):
        pass
    return DRD(db)


# --------------------------------------------------------------------------
class Session:
    def __init__(self, drd: DRD, drd_source="", overrides=None):
        self.drd = drd
        self.drd_source = drd_source
        self.overrides = overrides if overrides is not None else PNOverrides.load()
        self.state = rv.ReviewState()
        self.options = EngineOptions(app_version=APP_VERSION)
        self.order_path = ""
        self.so_lines = []
        self.cpr = None
        self._cpr_keys = set()
        self.result = None
        self.messages = []
        self.moved = set()          # load keys the user moved in the Circuits table
        self.project_folder = ""    # --project-folder, or the folder the user approved
        self.project_save_choice = None   # None = not asked yet, True/False = answer
        self.cpr_source = "file"    # "file" or "sharepoint"
        self.cpr_url = ""           # the SharePoint link the CPR came from

    @classmethod
    def open(cls):
        drd, src = locate_drd()
        return cls(drd, src)

    # ---- versions -------------------------------------------------------
    @property
    def styleguide_version(self):
        try:
            return styleguide_version()
        except Exception:
            return ""

    def version_line(self):
        sg = self.styleguide_version
        return f"DRD v{self.drd.version} ({self.drd_source})" + (f" | StyleGuide v{sg}" if sg else "")

    # ---- order ----------------------------------------------------------
    def load_order(self, path):
        keep_pips = list(self.state.pipettors)
        if so_reader.is_confirmation(path):
            self.so_lines = so_reader.read_so(path)
            lines = []
            for l in self.so_lines:
                if l.quantity > 0:
                    lines.append(rv.OrderLine(l.product_number or "", l.product_name or "",
                                              max(1, int(round(l.quantity)))))
                for c in l.components:
                    if c.quantity > 0:
                        lines.append(rv.OrderLine(c.item_number or "", c.description or "",
                                                  max(1, int(round(c.quantity * l.quantity)))))
        else:
            items = parse_xlsx(path)
            self.so_lines = (so_reader.read_dynamics_export(path)
                             if so_reader.is_dynamics_export(path)
                             else cc.so_lines_from_items(items))
            lines = [rv.OrderLine(i.part_number or "", i.name or "", int(i.qty or 1)) for i in items]
        self.state = rv.sort_order(lines, self.drd, self.overrides)
        self.state.pipettors = keep_pips
        self.order_path = path
        self.result = None
        self.cpr = None
        self._cpr_keys = set()
        self.options.project_name = os.path.splitext(os.path.basename(path))[0]
        self.options.manual_circuits.clear()
        return self.state

    def new_blank(self):
        self.state = rv.ReviewState()
        self.result = None
        self.order_path = ""
        self.so_lines = []
        self.cpr = None
        self._cpr_keys = set()

    # ---- review actions -------------------------------------------------
    def amps_text(self, d):
        if d.amp_override is not None:
            return f"{d.amp_override:g} (user)"
        rec = d.custom if d.is_custom else (self.drd.get(d.name) or {})
        if d.name == rv.HHS_CONTROL_BOX:
            return "0.3 + 1/unit"
        if (rec.get("role") or "") == "child":
            return "child (no load)"
        a = rec.get("amperage")
        if a is not None and rec.get("amperage_status", "ok") == "ok":
            return f"{a:g}"
        return rec.get("amperage_raw") or "?"

    def needs_amps(self, d):
        if d.amp_override is not None or d.name == rv.HHS_CONTROL_BOX:
            return False
        rec = d.custom if d.is_custom else (self.drd.get(d.name) or {})
        if (rec.get("role") or "") != "powered":
            return False
        return not (rec.get("amperage") is not None and rec.get("amperage_status", "ok") == "ok")

    def move_out(self, keys, remember=False):
        for k in keys:
            rv.move_to_excluded(self.state, k, self.overrides, remember, self.drd)
        self.result = None

    def restore(self, keys):
        for k in keys:
            rv.restore_excluded_device(self.state, k)
        rv._sort_relevant(self.state, self.drd)
        self.result = None

    def map_line(self, key, device_names=(), custom=None, remember=False):
        bad = [n for n in device_names if self.drd.get(n) is None]
        if bad:
            raise ValueError("Not DRD devices: " + ", ".join(bad))
        out = rv.map_excluded_line(self.state, key, list(device_names), custom,
                                   self.overrides, remember, self.drd)
        self.result = None
        return out

    def ignore_always(self, keys):
        for k in keys:
            e = self.state.find_excluded(k)
            if e is not None:
                rv.ignore_excluded_line(self.overrides, e)

    def add_customer(self, name, qty=1):
        d = rv.add_customer_device(self.state, name, qty, self.drd)
        self.result = None
        return d

    def add_custom(self, custom, qty=1):
        custom = dict(custom)
        custom.setdefault("role", "powered")
        custom.setdefault("category", "off_deck")
        if custom.get("amperage") is not None:
            custom.setdefault("amperage_status", "ok")
        d = rv.add_custom_device(self.state, custom, qty, self.drd)
        self.result = None
        return d

    def edit_device(self, key, qty=None, amps=""):
        """amps: float, None to clear the override, or "" to leave unchanged."""
        d = self.state.find(key)
        if d is None:
            return None
        if qty is not None:
            d.qty = max(1, int(qty))
        if amps != "":
            d.amp_override = None if amps is None else float(amps)
        self.result = None
        return d

    def apply_pairing(self):
        msgs = rv.apply_pairing_rules(self.state, self.drd)
        warns = rv.pairing_warnings(self.state, self.drd)
        self.result = None
        return msgs, warns

    # ---- pipettors ------------------------------------------------------
    def pipettor_models(self):
        return list(self.drd.pipettors.keys()) or ["STARline", "VANTAGEline"]

    def pipettor_variants(self, model):
        return rv.PIPETTOR_VARIANTS.get(rv.default_pipettor(self.drd, model).type, [])

    def add_pipettor(self, model, power="", amperage=None, variant=""):
        p = rv.default_pipettor(self.drd, model, power, variant)
        if amperage is not None:
            p.amperage = float(amperage)
        self.state.pipettors.append(p)
        self.result = None
        return p

    def remove_pipettor(self, index):
        if 0 <= index < len(self.state.pipettors):
            self.state.pipettors.pop(index)
        self.result = None

    # ---- CPR check ------------------------------------------------------
    def cpr_folder(self, cpr_path):
        """Folder a CPR belongs to: the project folder for a SharePoint download."""
        if self.cpr_source == "sharepoint" and self.project_folder:
            return self.project_folder
        return os.path.dirname(os.path.abspath(cpr_path))

    def cpr_folder_mismatch(self, cpr_path):
        if not self.order_path:
            return False
        a = os.path.normcase(os.path.dirname(os.path.abspath(self.order_path)))
        b = os.path.normcase(os.path.abspath(self.cpr_folder(cpr_path)))
        if self.cpr_source == "sharepoint" and self.project_folder:
            return a != b and not a.startswith(b + os.sep)
        return a != b

    @staticmethod
    def find_order_for_cpr(cpr_path, folder=""):
        d = folder or os.path.dirname(os.path.abspath(cpr_path))
        try:
            names = sorted(os.listdir(d))
        except OSError:
            return ""
        for n in names:
            if n.startswith("~$") or not n.lower().endswith((".xlsx", ".xlsm")):
                continue
            p = os.path.join(d, n)
            try:
                if so_reader.is_confirmation(p):
                    return p
            except Exception:
                continue
        for n in names:
            if n.startswith("~$") or not n.lower().endswith((".xlsx", ".xlsm")):
                continue
            p = os.path.join(d, n)
            try:
                if so_reader.is_dynamics_export(p):
                    return p
            except Exception:
                continue
        return ""

    def run_cpr_check(self, cpr_path):
        return self.apply_cpr_check(cc.run_check(cpr_path, self.so_lines))

    def apply_cpr_check(self, chk):
        msgs = []
        self.clear_cpr_check()
        lines = [rv.OrderLine(d.otp, d.name, d.cpr_qty) for d in chk.missing]
        tmp = rv.sort_order(lines, self.drd, self.overrides)
        for d in tmp.relevant:
            d.key = self.state.next_key("D")
            if d.source == rv.SRC_ORDER:
                d.source = rv.SRC_CPR
            d.note = "From CPR"
            self.state.relevant.append(d)
            self._cpr_keys.add(d.key)
        for e in tmp.excluded:
            e.key = self.state.next_key("X")
            if e.reason == "No DRD part number match":
                e.reason = rv.REASON_CPR_NO_DRD
            self.state.excluded.append(e)
            self._cpr_keys.add(e.key)
        for opt in chk.powered:
            if opt.kind == "Instrument":
                if not self.state.pipettors:
                    model = "VANTAGEline" if "VANTAGE" in chk.family.upper() else "STARline"
                    if model in self.pipettor_models():
                        self.add_pipettor(model)
                        msgs.append(f"Added pipettor {model} from the CPR platform ({opt.label}). "
                                    "Check its power/amps.")
                else:
                    msgs.append(f"CPR platform: {opt.label} (pipettor already selected).")
            else:
                entry = rv.ExcludedEntry(
                    key=self.state.next_key("X"),
                    line=rv.OrderLine("", f"{opt.kind} - {opt.label}"
                                      + (" (existing system)" if opt.upgrade else ""), 1),
                    reason=rv.REASON_CPR_OPTION)
                self.state.excluded.append(entry)
                self._cpr_keys.add(entry.key)
        rv._sort_relevant(self.state, self.drd)
        self.cpr = chk
        self.result = None
        powered_count = len([o for o in chk.powered if o.kind != "Instrument"])
        msgs.append(f"CPR check {os.path.basename(chk.cpr_path)}: {len(chk.missing)} device(s) "
                    f"not on SO, {len(chk.conflicts)} qty conflict(s), {powered_count} powered "
                    "system option(s) to map.")
        for c in chk.conflicts:
            msgs.append(f"Qty conflict: {c.part_number} {c.description} - SO {c.so_qty} vs "
                        f"CPR {c.cpr_qty}. Pick the final number.")
        for w in chk.warnings:
            msgs.append("Warning: " + w)
        return msgs

    def clear_cpr_check(self):
        keys = getattr(self, "_cpr_keys", set())
        self.state.relevant = [d for d in self.state.relevant if d.key not in keys]
        self.state.excluded = [e for e in self.state.excluded if e.key not in keys]
        self._cpr_keys = set()
        self.cpr = None
        self.result = None

    def resolve_qty(self, key, qty):
        conflict = self.cpr.find_conflict(key)
        if conflict is None:
            raise ValueError(f"No quantity conflict {key}")
        qty = max(1, int(qty))
        conflict.final = qty
        pk = cc._pn_key(conflict.part_number)
        matches = self.drd.find_part(conflict.part_number)
        kit = len(matches) > 1
        for d in self.state.relevant:
            if len(d.lines) == 1 and cc._pn_key(d.lines[0]) == pk and not d.is_custom:
                rec = self.drd.get(d.name) or {}
                d.qty = max(1, qty * (rec.get("kit_qty", 1) if kit else 1))
        for e in self.state.excluded:
            if e.line and cc._pn_key(e.line.part_number) == pk:
                e.line.qty = qty
        self.result = None
        return conflict

    def cpr_issues(self):
        if self.cpr is None:
            return []
        return [f"SO vs CPR qty conflict for {c.part_number} {c.description}: SO {c.so_qty} vs "
                f"CPR {c.cpr_qty}. Pick the final quantity on the Review tab (Resolve qty...)."
                for c in self.cpr.unresolved()]

    # ---- analysis -------------------------------------------------------
    def run_analysis(self):
        note = ""
        if self.result is None and self.options.manual_circuits:
            self.options.manual_circuits.clear()
            self.moved.clear()
            note = "The device list changed, so the circuit moves were cleared."
        self.result = PowerEngine(self.drd, self.options).analyze(self.state)
        self.result.issues.extend(self.cpr_issues())
        if note:
            self.result.warnings.append(note)
            self.result.report += f"\n{note}\n"
        if self.options.manual_circuits:
            self.options.manual_circuits = {l.key: c.num for c in self.result.circuits
                                            for l in c.loads}
        return self.result

    # ---- circuit edits (Circuits table) ---------------------------------
    def _layout(self):
        if self.result is None:
            raise RuntimeError("Run the analysis first.")
        if not self.options.manual_circuits:
            self.options.manual_circuits = {l.key: c.num for c in self.result.circuits
                                            for l in c.loads}
        return self.options.manual_circuits

    def move_loads(self, load_keys, circuit):
        """circuit: a circuit number, or "new" for a new circuit at the end."""
        layout = self._layout()
        num = max(layout.values(), default=0) + 1 if circuit == "new" else int(circuit)
        for k in load_keys:
            layout[k] = num
            self.moved.add(k)
        return self.run_analysis()

    def swap_loads(self, a, b):
        layout = self._layout()
        layout[a], layout[b] = layout[b], layout[a]
        self.moved.update((a, b))
        return self.run_analysis()

    def pin_load(self, load_key, circuit_num):
        return self.move_loads([load_key], circuit_num)

    def clear_pins(self):
        self.options.manual_circuits.clear()
        self.moved.clear()
        return self.run_analysis()

    def can_export(self):
        return self.result is not None and self.result.ok

    def export_csv(self, path):
        if self.result is None:
            raise RuntimeError("Run the analysis first.")
        if not self.result.ok:
            raise RuntimeError("Fix the blocking issues before exporting:\n- "
                               + "\n- ".join(self.result.issues))
        write_csv(self.result.model, path)
        return path

    def export_report(self, path):
        if self.result is None:
            raise RuntimeError("Run the analysis first.")
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.result.report)
        return path

    # ---- diagram --------------------------------------------------------
    @staticmethod
    def load_csv(path):
        return read_csv(path)

    def generate_diagram(self, out_path, csv_path=None):
        """From a CSV file (hand-edited or not) or, if none, the current analysis."""
        if csv_path:
            model = read_csv(csv_path)
        else:
            if not self.can_export():
                raise RuntimeError("Run the analysis and fix blocking issues first, "
                                   "or open a CSV.")
            model = self.result.model
        generate_drawio(model, out_path)
        return out_path


__all__ = ["Session", "locate_drd", "rebuild_drd", "HHS_MODES", "HHS_MODE_LABELS", "APP_VERSION"]
