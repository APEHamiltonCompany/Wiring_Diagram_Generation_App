"""
layout_file.py - intermediate top-down layout (.drawio) and the draw.io shape library.

The app writes a layout file with no connections: a "System footprint" area and a
"device tray" holding every block. The user drags blocks into the footprint,
resizes and rotates them in draw.io desktop, saves, and the app reads the
positions back. The same blocks are written as a draw.io custom shape library so
they can also be dragged in from the draw.io sidebar.
"""

from __future__ import annotations

import base64
import copy
import json
import math
import os
import re
import urllib.parse
import zlib
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from xml.sax.saxutils import quoteattr

from ..csv_io import PowerModel, read_csv_text, to_csv_text
from ..drd import split_cables, user_data_dir
from ..drawio_gen import (
    DrawioGenerator, STYLE_CIRCUIT, STYLE_DEVICE, STYLE_HEADER, STYLE_HUB, STYLE_PC,
    STYLE_POWERSTRIP, STYLE_STAR, STYLE_VANTAGE, _esc, _fmt, _g, _h, _num, _pip_title,
    _pip_type, _w,
)
from .utilities import utilities_to_model

WDB_VERSION = "1"
LIBRARY_NAME = "TopDown_Devices.xml"

STYLE_AIR = ("ellipse;shape=cloud;whiteSpace=wrap;html=1;fillColor=#f5f5f5;"
             "gradientColor=#D4E1F5;strokeColor=#666666;")
STYLE_WATER = ("ellipse;shape=cloud;whiteSpace=wrap;html=1;fillColor=#f5f5f5;"
               "gradientColor=#B5F1F5;strokeColor=#666666;")
STYLE_ESTOP = ("rounded=1;whiteSpace=wrap;html=1;strokeWidth=2;glass=1;"
               "fillColor=#f8cecc;strokeColor=#b85450;")
STYLE_BENCH = "rounded=0;whiteSpace=wrap;html=1;fillColor=#F5F5F5;strokeColor=#999999;dashed=1;"
STYLE_WALL = "rounded=0;whiteSpace=wrap;html=1;fillColor=#666666;strokeColor=none;"
STYLE_FOOTPRINT = ("rounded=0;whiteSpace=wrap;html=1;dashed=1;fillColor=none;strokeColor=#10739e;"
                   "strokeWidth=2;verticalAlign=top;align=left;spacingLeft=8;fontStyle=1;")
STYLE_TRAY = ("rounded=0;whiteSpace=wrap;html=1;dashed=1;fillColor=none;strokeColor=#999999;"
              "verticalAlign=top;align=left;spacingLeft=8;fontStyle=1;locked=1;")
STYLE_TRAY_HEADER = ("text;html=1;strokeColor=none;fillColor=none;align=left;"
                     "verticalAlign=middle;fontStyle=1;")
STYLE_NOTE = "text;html=1;strokeColor=none;fillColor=none;align=left;verticalAlign=top;whiteSpace=wrap;"

FOOTPRINT_W, FOOTPRINT_H = 1600, 1000
TRAY_X, TRAY_Y, TRAY_W = 1700, 0, 1400
TRAY_PAD, TRAY_GAP = 20, 20

PLACEABLE = ("device", "pipettor", "pc", "hub", "circuit", "powerstrip",
             "air", "water", "estop")

INSTRUCTIONS = (
    "<b>Top-down layout</b><br>"
    "1. Drag the blocks you need from the device tray on the right (or from the "
    "&quot;TopDown_Devices&quot; library) into the System footprint.<br>"
    "2. Resize and rotate them freely. Do not add connection lines.<br>"
    "3. Blocks left in the tray are placed automatically.<br>"
    "4. Draw benches, walls and notes freely; they are kept as background.<br>"
    "5. Save the file, then click &quot;Add connections...&quot; in Wire Diagram Builder."
)


def default_library_path():
    return os.path.join(user_data_dir(), LIBRARY_NAME)


@dataclass
class LayoutItem:
    id: str = ""
    kind: str = ""
    label: str = ""
    style: str = ""
    w: int = 0
    h: int = 0
    section: str = ""


@dataclass
class Placement:
    id: str = ""
    kind: str = ""
    label: str = ""
    style: str = ""
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    rotation: float = 0.0

    def bbox(self):
        """Axis-aligned bounding box of the rotated rect around its centre."""
        cx, cy = self.x + self.w / 2.0, self.y + self.h / 2.0
        a = math.radians(self.rotation)
        c, s = abs(math.cos(a)), abs(math.sin(a))
        bw, bh = self.w * c + self.h * s, self.w * s + self.h * c
        return (cx - bw / 2.0, cy - bh / 2.0, bw, bh)


@dataclass
class BgShape:
    label: str = ""
    style: str = ""
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    rotation: float = 0.0


@dataclass
class LayoutResult:
    placements: dict = field(default_factory=dict)
    unplaced: list = field(default_factory=list)
    background: list = field(default_factory=list)
    duplicates: list = field(default_factory=list)
    unknown_edges: int = 0
    model: PowerModel = None
    footprint: tuple = None


# --------------------------------------------------------------------------
# Items
# --------------------------------------------------------------------------
def _pc_lines(g, pc):
    name = "PC &amp; Peripheries" if pc.id == g.m.meta.get("main_pc_id", "") else _esc(pc.name)
    lines = [f"<b>{name}</b>"]
    if pc.amperage:
        lines.append(f"{_fmt(pc.amperage)}A")
    lines += [_esc(c) for c in g._power_lines(pc)]
    return lines


def _pip_label(d, ptype):
    lines = [f"<b>{_esc(_pip_title(d, ptype))}</b>"]
    if d.amperage:
        lines.append(f"{_fmt(d.amperage)}A")
    if d.power_cable:
        lines.append(_esc(d.power_cable))
    return "<br>".join(lines)


def _device_item(g, d, section):
    if d.category == "pipettor":
        ptype = _pip_type(d, g.m)
        style = STYLE_VANTAGE if ptype == "VANTAGE" else STYLE_STAR
        bw, bh, _parts = g.pipettor_block(d)
        return LayoutItem(d.id, "pipettor", _pip_label(d, ptype),
                          style.replace("container=1;", ""),
                          _g(_w(d, bw)), _g(_h(d, bh)), section)
    if d.category == "pc":
        lines = _pc_lines(g, d)
        return LayoutItem(d.id, "pc", "<br>".join(lines), STYLE_PC,
                          _g(_w(d)), _g(max(_h(d, 80), _g(12 + 16 * len(lines)))), section)
    if d.category == "hub":
        lines = [f"<b>{_esc(d.name)}</b>"] + [_esc(c) for c in split_cables(d.comm_cable)]
        return LayoutItem(d.id, "hub", "<br>".join(lines), STYLE_HUB,
                          _g(_w(d, 120)), _g(_h(d, 50)), section)
    return LayoutItem(d.id, "device", g._dev_label(d), STYLE_DEVICE,
                      _g(_w(d)), _g(g._dev_h(d)), section)


def _infra_items(model):
    out = []
    for c in model.circuits:
        label = f"<b>Circuit {c.circuit}</b><br>{_esc(c.rating)}<br>{_esc(c.voltage_outlet)}"
        out.append(LayoutItem(f"Circuit {c.circuit}", "circuit", label, STYLE_CIRCUIT,
                              80, 80, "Infrastructure (optional)"))
        if (c.power_strip or "").lower().startswith("y"):
            out.append(LayoutItem(f"Power Strip {c.circuit}", "powerstrip",
                                  f"Power Strip {_esc(c.rating)}", STYLE_POWERSTRIP,
                                  100, 40, "Infrastructure (optional)"))
    out.append(LayoutItem("Input Air", "air", "Input Air", STYLE_AIR, 120, 80,
                          "Infrastructure (optional)"))
    out.append(LayoutItem("Water Supply", "water", "Water Supply", STYLE_WATER, 120, 80,
                          "Infrastructure (optional)"))
    out.append(LayoutItem("E-STOP Button", "estop", "E-STOP", STYLE_ESTOP, 50, 40,
                          "Infrastructure (optional)"))
    return out


def _generic_items():
    return [
        LayoutItem("Bench", "generic", "Bench", STYLE_BENCH, 400, 120, "Generic"),
        LayoutItem("Wall", "generic", "", STYLE_WALL, 400, 20, "Generic"),
        LayoutItem("Label", "generic", "Label", STYLE_HEADER, 120, 30, "Generic"),
        LayoutItem("External PC stub", "generic", "TO EXTERNAL PC", STYLE_PC, 120, 80, "Generic"),
    ]


def layout_items(model, utilities=None) -> list:
    g = DrawioGenerator(copy.deepcopy(model))
    g._plan()
    items = [_device_item(g, d, "Order devices") for d in model.devices
             if d.category != "on_deck"]
    items += [_device_item(g, d, "On-deck (optional)") for d in model.devices
              if d.category == "on_deck"]
    return items + _infra_items(model) + _generic_items()


# --------------------------------------------------------------------------
# Cell XML
# --------------------------------------------------------------------------
def _attr(v):
    """quoteattr plus character references, so newlines in a value survive the
    XML attribute-value normalisation that turns literal whitespace into spaces."""
    s = quoteattr(str(v))
    return s.replace("\r", "&#13;").replace("\n", "&#10;").replace("\t", "&#9;")


def _cell_xml(cid, label, style, x, y, w, h, attrs):
    a = "".join(f" {k}={_attr(v)}" for k, v in attrs)
    return (f"<object id={_attr(cid)} label={_attr(label or '')}{a}>"
            f"<mxCell style={_attr(style)} vertex=\"1\" parent=\"1\">"
            f"<mxGeometry x=\"{_num(x)}\" y=\"{_num(y)}\" width=\"{_num(w)}\" "
            f"height=\"{_num(h)}\" as=\"geometry\" /></mxCell></object>")


def _item_attrs(item):
    return [("wdb_id", item.id), ("wdb_kind", item.kind),
            ("wdb_version", WDB_VERSION), ("placeholders", "0")]


def _tray_cells(items, x0=TRAY_X + TRAY_PAD):
    cells = []
    y = TRAY_Y + 40
    section, cx, row_h = None, x0, 0
    for it in items:
        if it.section != section:
            if section is not None:
                y += row_h + TRAY_GAP
            section = it.section
            cells.append(_cell_xml(f"__tray_header_{len(cells)}", section, STYLE_TRAY_HEADER,
                                   x0, y, TRAY_W, 20, [("wdb_kind", "tray_header")]))
            y += 30
            cx, row_h = x0, 0
        if cx + it.w > x0 + TRAY_W:
            cx, y, row_h = x0, y + row_h + TRAY_GAP, 0
        cells.append(_cell_xml(f"__tray_{it.id}", it.label, it.style, cx, y, it.w, it.h,
                               _item_attrs(it)))
        cx += it.w + TRAY_GAP
        row_h = max(row_h, it.h)
    return cells, y + row_h + TRAY_PAD - TRAY_Y


def _placed_bbox(p):
    """Axis-aligned bounding box of a stored placement dict."""
    x, y, w, h = float(p.get("x") or 0.0), float(p.get("y") or 0.0), \
        float(p.get("w") or 0.0), float(p.get("h") or 0.0)
    a = math.radians(float(p.get("rotation") or 0.0))
    c, s = abs(math.cos(a)), abs(math.sin(a))
    bw, bh = w * c + h * s, w * s + h * c
    cx, cy = x + w / 2.0, y + h / 2.0
    return (cx - bw / 2.0, cy - bh / 2.0, bw, bh)


def _placed_cells(placed, by_id):
    cells = []
    for pid, p in placed.items():
        it = by_id[pid]
        cells.append(_cell_xml(f"__placed_{pid}", it.label, p.get("style") or it.style,
                               p.get("x") or 0.0, p.get("y") or 0.0,
                               p.get("w") or it.w, p.get("h") or it.h, _item_attrs(it)))
    return cells


def _bg_cells(background):
    cells = []
    for i, b in enumerate(background):
        cells.append(f'<mxCell id="__bg_{i}" value={_attr(b.get("label") or "")} '
                     f'style={_attr(b.get("style") or "")} vertex="1" parent="1">'
                     f'<mxGeometry x="{_num(b.get("x") or 0.0)}" y="{_num(b.get("y") or 0.0)}" '
                     f'width="{_num(b.get("w") or 0.0)}" height="{_num(b.get("h") or 0.0)}" '
                     f'as="geometry" /></mxCell>')
    return cells


def write_layout(model, path, utilities=None, *, existing=None, extra_attrs=None) -> str:
    items = layout_items(model, utilities)
    m = copy.deepcopy(model)
    if utilities is not None:
        utilities_to_model(m, utilities)
    by_id = {it.id: it for it in items}
    footprint = (0.0, 0.0, float(FOOTPRINT_W), float(FOOTPRINT_H))
    placed, background = {}, []
    if existing is not None:
        fp, placements, bg = existing
        if fp:
            footprint = tuple(float(v) for v in fp)
        placed = {k: dict(v) for k, v in (placements or {}).items() if k in by_id}
        background = [dict(b) for b in bg or []]
    if placed:
        boxes = [_placed_bbox(p) for p in placed.values()]
        x1 = min([footprint[0]] + [b[0] for b in boxes])
        y1 = min([footprint[1]] + [b[1] for b in boxes])
        x2 = max([footprint[0] + footprint[2]] + [b[0] + b[2] for b in boxes])
        y2 = max([footprint[1] + footprint[3]] + [b[1] + b[3] for b in boxes])
        footprint = (x1, y1, x2 - x1, y2 - y1)
    tray_x = max(TRAY_X, footprint[0] + footprint[2] + 100)
    tray_items = [it for it in items if it.id not in placed]
    tray_cells, tray_h = _tray_cells(tray_items, tray_x + TRAY_PAD)
    root_attrs = [("wdb_model", to_csv_text(m)), ("wdb_version", WDB_VERSION)]
    root_attrs += [(k, v) for k, v in (extra_attrs or {}).items()]
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<mxfile host="WireDiagramApp" type="device">',
             '<diagram id="wdb-layout" name="Top-down layout">',
             '<mxGraphModel dx="1422" dy="794" grid="1" gridSize="10" guides="1" '
             'tooltips="1" connect="1" arrows="1" fold="1" page="0" pageScale="1" '
             'pageWidth="3300" pageHeight="2400" math="0" shadow="0">',
             "<root>",
             '<object id="0" ' + " ".join(f"{k}={_attr(v)}" for k, v in root_attrs)
             + '><mxCell /></object>',
             '<mxCell id="1" parent="0" />',
             _cell_xml("__instructions__", INSTRUCTIONS, STYLE_NOTE, 0, -120, 1600, 100,
                       [("wdb_kind", "note")]),
             _cell_xml("__footprint__", "System footprint (top-down view)", STYLE_FOOTPRINT,
                       footprint[0], footprint[1], footprint[2], footprint[3],
                       [("wdb_id", "__footprint__"), ("wdb_kind", "footprint"),
                        ("wdb_version", WDB_VERSION), ("placeholders", "0")]),
             _cell_xml("__tray__", "Device tray", STYLE_TRAY, tray_x, TRAY_Y, TRAY_W, tray_h,
                       [("wdb_id", "__tray__"), ("wdb_kind", "tray"),
                        ("wdb_version", WDB_VERSION), ("placeholders", "0")])]
    parts += _bg_cells(background)
    parts += _placed_cells(placed, by_id)
    parts += tray_cells
    parts += ["</root>", "</mxGraphModel>", "</diagram>", "</mxfile>", ""]
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\n".join(parts))
    return path


def _plain(label):
    return " ".join(re.sub(r"<[^>]+>", " ", label or "").split())


def write_library(model, path=None, utilities=None) -> str:
    path = path or default_library_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    entries = []
    for it in layout_items(model, utilities):
        entries.append({
            "xml": ('<mxGraphModel><root><mxCell id="0" /><mxCell id="1" parent="0" />'
                    + _cell_xml(it.id, it.label, it.style, 0, 0, it.w, it.h, _item_attrs(it))
                    + "</root></mxGraphModel>"),
            "w": it.w,
            "h": it.h,
            "title": f"{it.section}: {_plain(it.label) or it.id}",
            "aspect": "variable",
        })
    text = json.dumps(entries)
    for a, b in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;")):
        text = text.replace(a, b)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(f"<mxlibrary>{text}</mxlibrary>")
    return path


# --------------------------------------------------------------------------
# Reading a layout back
# --------------------------------------------------------------------------
def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _rotation(style):
    m = re.search(r"(?:^|;)rotation=(-?[0-9.]+)", style or "")
    return float(m.group(1)) if m else 0.0


def _cell_info(wrapper, cell, attrs):
    geo = cell.find("mxGeometry")
    geom = None
    if geo is not None and geo.get("width") is not None:
        geom = (_f(geo.get("x")), _f(geo.get("y")),
                _f(geo.get("width")), _f(geo.get("height")))
    return {
        "id": cell.get("id") or wrapper.get("id") or "",
        "parent": cell.get("parent") or "",
        "style": cell.get("style") or "",
        "label": attrs.get("label") or cell.get("value") or "",
        "wdb_id": attrs.get("wdb_id") or "",
        "wdb_kind": attrs.get("wdb_kind") or "",
        "attrs": attrs,
        "vertex": cell.get("vertex") == "1",
        "edge": cell.get("edge") == "1",
        "geom": geom,
    }


def _cells(gm):
    out = {}
    root_el = gm.find("root")
    if root_el is None:
        return out
    for el in root_el:
        if el.tag == "mxCell":
            out[el.get("id")] = _cell_info(el, el, {})
        elif el.tag in ("object", "UserObject"):
            inner = el.find("mxCell")
            if inner is not None:
                out[el.get("id")] = _cell_info(el, inner, dict(el.attrib))
    return out


def _abs(cid, cells):
    c = cells[cid]
    x, y, w, h = c["geom"]
    p, guard = c["parent"], 0
    while p and p in cells and guard < 100:
        pc = cells[p]
        if pc["vertex"] and pc["geom"]:
            x += pc["geom"][0]
            y += pc["geom"][1]
        p, guard = pc["parent"], guard + 1
    return x, y, w, h


def _inside(cx, cy, rect):
    x, y, w, h = rect
    return x <= cx <= x + w and y <= cy <= y + h


def _has_model(gm):
    root_el = gm.find("root")
    if root_el is None:
        return False
    for el in root_el:
        if el.get("id") == "0":
            return bool(el.get("wdb_model"))
    return False


def _diagram_model(d):
    kids = list(d)
    if kids:
        return kids[0] if kids[0].tag == "mxGraphModel" else None
    txt = (d.text or "").strip()
    if not txt:
        return None
    raw = zlib.decompress(base64.b64decode(txt), -15).decode("utf-8")
    return ET.fromstring(urllib.parse.unquote(raw))


def _graph_model(root):
    if root.tag == "mxGraphModel":
        return root
    if root.tag != "mxfile":
        return None
    models = [m for m in (_diagram_model(d) for d in root.findall("diagram")) if m is not None]
    for m in models:
        if _has_model(m):
            return m
    return models[0] if models else None


def read_layout(path) -> LayoutResult:
    with open(path, "r", encoding="utf-8-sig") as f:
        gm = _graph_model(ET.fromstring(f.read()))
    cells = _cells(gm) if gm is not None else {}
    footprint = tray = None
    for cid, c in cells.items():
        if not c["geom"]:
            continue
        if c["wdb_kind"] == "footprint":
            footprint = _abs(cid, cells)
        elif c["wdb_kind"] == "tray":
            tray = _abs(cid, cells)
    placements, duplicates, background = {}, [], []
    unknown_edges = 0
    for cid, c in cells.items():
        if c["edge"]:
            unknown_edges += 1
            continue
        if not c["vertex"] or not c["geom"]:
            continue
        if c["wdb_kind"] in ("footprint", "tray", "tray_header"):
            continue
        x, y, w, h = _abs(cid, cells)
        cx, cy = x + w / 2.0, y + h / 2.0
        inside = _inside(cx, cy, footprint) if footprint is not None else None
        if c["wdb_id"] and c["wdb_kind"] in PLACEABLE:
            if footprint is not None:
                placed = inside
            elif tray is not None:
                placed = not _inside(cx, cy, tray)
            else:
                placed = True
            if not placed:
                continue
            if c["wdb_id"] in placements:
                duplicates.append(c["wdb_id"])
            else:
                placements[c["wdb_id"]] = Placement(
                    c["wdb_id"], c["wdb_kind"], c["label"], c["style"],
                    x, y, w, h, _rotation(c["style"]))
        elif inside:
            background.append(BgShape(c["label"], c["style"], x, y, w, h,
                                      _rotation(c["style"])))
    model = None
    root0 = cells.get("0")
    if root0 and root0["attrs"].get("wdb_model"):
        model = read_csv_text(root0["attrs"]["wdb_model"])
    if model is not None:
        unplaced = [it.id for it in layout_items(model)
                    if it.kind != "generic" and it.id not in placements]
    else:
        unplaced = list(dict.fromkeys(
            c["wdb_id"] for c in cells.values()
            if c["wdb_id"] and c["wdb_kind"] in PLACEABLE and c["wdb_id"] not in placements))
    return LayoutResult(placements, unplaced, background, duplicates,
                        unknown_edges, model, footprint)
