"""
diagram_state.py - the session snapshot carried inside a generated .drawio file.

A diagram the app writes keeps its own device list (``wdb_model``) and the review
state it came from (``wdb_session``) on the root cell, so it can be opened again
and edited. Nothing here imports Qt.
"""
from __future__ import annotations

import dataclasses
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from . import review as rv
from .csv_io import PowerModel, UtilityRow, read_csv_text
from .power_engine import EngineOptions
from .topdown.layout_file import (
    BgShape, Placement, _attr, _cells, _diagram_model, read_layout,
)

SNAPSHOT_VERSION = "1"

# units the analysis adds itself: they are not part of the reviewed device list
ENGINE_SOURCES = ("Pipettor picker", "Selected on review screen", "No PC on order",
                  "Added by hub check")

STANDARD_DIAGRAM_ID = "wirediagram"
LAYOUT_DIAGRAM_ID = "wdb-layout"
TOPDOWN_DIAGRAM_IDS = ("wdb-utilities", "wdb-communications")
DEVICE_KINDS = ("device", "pipettor", "pc", "hub")


class NeedsCsv(Exception):
    """A diagram without a device list and no CSV to read it from."""

    def __init__(self, message, folder=""):
        super().__init__(message)
        self.folder = folder


@dataclass
class DiagramImport:
    kind: str = "unknown"          # layout / topdown / standard / unknown
    model: PowerModel = None
    session: dict = None
    layout: dict = None
    blocks: dict = field(default_factory=dict)
    background: list = field(default_factory=list)
    source: str = ""
    warnings: list = field(default_factory=list)


# --------------------------------------------------------------------------
# Snapshot
# --------------------------------------------------------------------------
def _app_version():
    try:
        from .session import APP_VERSION
        return APP_VERSION
    except Exception:
        return ""


def snapshot(session) -> dict:
    """The review state of a session as plain JSON data."""
    st = session.state
    opts = dataclasses.asdict(session.options)
    for key in ("styleguide_version", "app_version"):
        opts.pop(key, None)
    return {
        "version": SNAPSHOT_VERSION,
        "app_version": _app_version(),
        "drd_version": getattr(session.drd, "version", ""),
        "order_path": session.order_path or "",
        "cpr": {"source": getattr(session, "cpr_source", "") or "",
                "url": getattr(session, "cpr_url", "") or "",
                "keys": sorted(getattr(session, "_cpr_keys", set()) or [])},
        "options": opts,
        "moved": sorted(session.moved),
        "state": {
            "relevant": [dataclasses.asdict(d) for d in st.relevant],
            "excluded": [dataclasses.asdict(e) for e in st.excluded],
            "pipettors": [dataclasses.asdict(p) for p in st.pipettors],
            "suppressed": sorted(st.suppressed),
            "_n": st._n,
        },
        "utilities": [dataclasses.asdict(u) for u in session.utilities.values()],
        "style": getattr(session, "style", "standard") or "standard",
        "include_reference": bool(getattr(session, "include_reference", False)),
    }


def _fields(cls):
    return {f.name for f in dataclasses.fields(cls)}


def _build(cls, data):
    names = _fields(cls)
    return cls(**{k: v for k, v in (data or {}).items() if k in names})


def _device(data):
    d = _build(rv.SelectedDevice, data)
    d.lines = list(d.lines or [])
    return d


def _excluded(data):
    data = dict(data or {})
    line = data.get("line")
    dev = data.get("device")
    return rv.ExcludedEntry(
        key=data.get("key", ""),
        line=_build(rv.OrderLine, line) if isinstance(line, dict) else None,
        device=_device(dev) if isinstance(dev, dict) else None,
        reason=data.get("reason", ""),
    )


def _max_key(state):
    best = 0
    for key in [d.key for d in state.relevant] + [e.key for e in state.excluded]:
        m = re.search(r"(\d+)$", key or "")
        if m:
            best = max(best, int(m.group(1)))
    return best


def restore_snapshot(session, data) -> list:
    """Rebuild the review state from a snapshot. Returns warnings."""
    warns = []
    if not isinstance(data, dict):
        return ["The diagram has no saved review state."]
    st = session.state
    state = data.get("state") or {}
    st.relevant = [_device(d) for d in state.get("relevant") or []]
    st.excluded = [_excluded(e) for e in state.get("excluded") or []]
    st.pipettors = [_build(rv.PipettorChoice, p) for p in state.get("pipettors") or []]
    st.suppressed = set(state.get("suppressed") or [])
    st.log = []
    st._n = max(_max_key(st), int(state.get("_n") or 0))
    for d in st.relevant:
        if not d.is_custom and session.drd.get(d.name) is None:
            warns.append(f"{d.name}: not in DRD v{session.drd.version}.")
    opts = data.get("options") or {}
    names = _fields(EngineOptions)
    for key, value in opts.items():
        if key in names and key != "manual_circuits":
            setattr(session.options, key, value)
    session.options.manual_circuits = {str(k): int(v) for k, v in
                                       (opts.get("manual_circuits") or {}).items()}
    session.moved = set(data.get("moved") or [])
    session.order_path = data.get("order_path") or ""
    cpr = data.get("cpr") or {}
    session.cpr_source = cpr.get("source") or "file"
    session.cpr_url = cpr.get("url") or ""
    session._cpr_keys = set(cpr.get("keys") or [])
    session.utilities = {u.get("device_id", ""): _build(UtilityRow, u)
                         for u in data.get("utilities") or []}
    if hasattr(session, "style"):
        session.style = data.get("style") or "standard"
    session.include_reference = bool(data.get("include_reference"))
    return warns


# --------------------------------------------------------------------------
# Embedding
# --------------------------------------------------------------------------
def embed(xml: str, payload: dict) -> str:
    """Put payload attributes on the first root cell of the document."""
    if not payload:
        return xml
    attrs = [(k, v) for k, v in payload.items() if k != "wdb_version"]
    attrs.append(("wdb_version", SNAPSHOT_VERSION))
    obj = ('<object id="0" ' + " ".join(f"{k}={_attr(v)}" for k, v in attrs)
           + "><mxCell /></object>")
    return re.sub(r'<mxCell id="0"\s*/>', lambda _m: obj, xml, count=1)


def layout_payload(layout) -> dict:
    """A LayoutResult as plain JSON data."""
    if layout is None:
        return None
    fp = layout.footprint
    return {
        "footprint": [float(v) for v in fp] if fp else None,
        "placements": {k: {"kind": p.kind, "label": p.label, "style": p.style,
                           "x": p.x, "y": p.y, "w": p.w, "h": p.h,
                           "rotation": p.rotation}
                       for k, p in layout.placements.items()},
        "background": [{"label": b.label, "style": b.style, "x": b.x, "y": b.y,
                        "w": b.w, "h": b.h, "rotation": b.rotation}
                       for b in layout.background],
    }


def _bg(data) -> BgShape:
    return BgShape(data.get("label", ""), data.get("style", ""),
                   float(data.get("x") or 0.0), float(data.get("y") or 0.0),
                   float(data.get("w") or 0.0), float(data.get("h") or 0.0),
                   float(data.get("rotation") or 0.0))


# --------------------------------------------------------------------------
# Reading a diagram
# --------------------------------------------------------------------------
def _graphs(root):
    if root.tag == "mxGraphModel":
        return [("", root)]
    out = []
    for d in root.findall("diagram"):
        gm = _diagram_model(d)
        if gm is not None:
            out.append((d.get("id") or "", gm))
    return out


def _kind(ids, cells):
    if LAYOUT_DIAGRAM_ID in ids:
        return "layout"
    if any(i in ids for i in TOPDOWN_DIAGRAM_IDS):
        return "topdown"
    if STANDARD_DIAGRAM_ID in ids:
        return "standard"
    if any(c["wdb_id"] for c in cells.values()):
        return "topdown"
    return "unknown"


def _blocks(cells):
    out = {}
    for cid, c in cells.items():
        if not c["vertex"] or not c["geom"] or not c["wdb_id"]:
            continue
        if c["wdb_id"] in out:
            continue
        x, y, w, h = c["geom"]
        out[c["wdb_id"]] = Placement(c["wdb_id"], c["wdb_kind"], c["label"], c["style"],
                                     x, y, w, h, _rotation(c["style"]))
    return out


def _rotation(style):
    m = re.search(r"(?:^|;)rotation=(-?[0-9.]+)", style or "")
    return float(m.group(1)) if m else 0.0


def _json(text):
    try:
        return json.loads(text) if text else None
    except ValueError:
        return None


def read_diagram(path) -> DiagramImport:
    """Read the device list and the saved state out of a .drawio file."""
    with open(path, "r", encoding="utf-8-sig") as f:
        root = ET.fromstring(f.read())
    graphs = _graphs(root)
    ids = [did for did, _gm in graphs]
    all_cells = {}
    attrs = {}
    for did, gm in graphs:
        cells = _cells(gm)
        all_cells.update({k: v for k, v in cells.items() if k not in all_cells})
        root0 = cells.get("0")
        if root0 and not attrs:
            attrs = root0["attrs"]
    kind = _kind(ids, all_cells)
    imp = DiagramImport(kind=kind, source=path)
    if attrs.get("wdb_model"):
        imp.model = read_csv_text(attrs["wdb_model"])
    imp.session = _json(attrs.get("wdb_session"))
    imp.layout = _json(attrs.get("wdb_layout"))
    if kind == "layout":
        res = read_layout(path)
        imp.model = res.model or imp.model
        imp.layout = layout_payload(res)
        imp.blocks = dict(res.placements)
        imp.background = list(res.background)
    elif kind == "topdown":
        imp.blocks = _blocks(all_cells)
        if imp.layout:
            imp.background = [_bg(b) for b in imp.layout.get("background") or []]
    return imp


# --------------------------------------------------------------------------
# Rebuilding a session from a device list
# --------------------------------------------------------------------------
def _custom_of(row):
    custom = {"name": row.name, "role": row.role or "powered",
              "category": row.category or "off_deck", "amperage": row.amperage,
              "power_cable": row.power_cable, "comm_cable": row.comm_cable,
              "width": row.width, "height": row.height}
    if row.amperage is not None:
        custom["amperage_status"] = "ok"
    return custom


def _pipettors(session, model):
    out = []
    for part in (model.meta.get("pipettors") or "").split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        spec = part.split("=", 1)[1].split("|")
        amps = spec[3] if len(spec) > 3 else ""
        out.append(rv.PipettorChoice(spec[0], spec[1] if len(spec) > 1 else "STAR",
                                     spec[2] if len(spec) > 2 else "C13",
                                     float(amps) if amps else None, ""))
    if not out:
        for row in model.devices:
            if row.category != "pipettor":
                continue
            name = row.drd_name or row.name
            ptype = "VANTAGE" if "vantage" in name.lower() else "STAR"
            out.append(rv.PipettorChoice(name, ptype, "L14-20" if ptype == "VANTAGE" else "C13",
                                         None, ""))
    return out


def session_from_model(session, model) -> list:
    """Rebuild the review state from a device list (diagrams made before edit support)."""
    st = session.state
    st.relevant, st.excluded, st.pipettors = [], [], []
    st.suppressed = set()
    st.log = []
    st._n = 0
    groups, order = {}, []
    main_pc = ""
    for row in model.devices:
        if row.category == "pipettor":
            continue
        if row.source in ENGINE_SOURCES:
            if row.category == "pc" and row.source == "Selected on review screen":
                main_pc = row.name
            continue
        name = row.drd_name or row.name
        custom = row.section == "custom" or session.drd.get(name) is None
        key = (name, row.source, custom)
        g = groups.get(key)
        if g is None:
            g = groups[key] = {"qty": 0, "lines": [], "row": row, "custom": custom}
            order.append(key)
        g["qty"] += 1
        if row.part_number and row.part_number not in g["lines"]:
            g["lines"].append(row.part_number)
    for key in order:
        g = groups[key]
        row = g["row"]
        st.relevant.append(rv.SelectedDevice(
            st.next_key("D"), row.name if g["custom"] else key[0], g["qty"],
            row.source, list(g["lines"]),
            custom=_custom_of(row) if g["custom"] else None))
    st.pipettors = _pipettors(session, model)
    meta = model.meta
    if meta.get("facility_circuit"):
        session.options.facility_circuit = meta["facility_circuit"]
    if meta.get("hhs_mode"):
        session.options.hhs_mode = meta["hhs_mode"]
    if meta.get("over_80_approved"):
        session.options.over_80_approved = str(meta["over_80_approved"]).lower() in (
            "yes", "true", "1")
    if meta.get("project_name"):
        session.options.project_name = meta["project_name"]
    session.options.main_pc = main_pc
    manual = {}
    for c in model.circuits:
        for did in (c.devices or "").split(";"):
            did = did.strip()
            if not did:
                continue
            try:
                manual[did] = int(c.circuit)
            except (TypeError, ValueError):
                continue
    session.options.manual_circuits = manual
    session.moved = set()
    return ["Excluded lines and CPR results could not be recovered "
            "(diagram made before edit support)"]


# --------------------------------------------------------------------------
# Ids
# --------------------------------------------------------------------------
def _base(uid):
    m = re.match(r"^(.*?) #\d+$", uid or "")
    return m.group(1) if m else (uid or "")


def id_remap(old_ids, new_ids) -> dict:
    """Map old unit ids onto the new ones, in order within each base name."""
    olds, news = {}, {}
    for i in old_ids:
        olds.setdefault(_base(i), []).append(i)
    for i in new_ids:
        news.setdefault(_base(i), []).append(i)
    out = {}
    for base, group in olds.items():
        for old, new in zip(group, news.get(base) or []):
            out[old] = new
    return out


__all__ = ["SNAPSHOT_VERSION", "ENGINE_SOURCES", "NeedsCsv", "DiagramImport", "snapshot",
           "restore_snapshot", "embed", "layout_payload", "read_diagram",
           "session_from_model", "id_remap"]
