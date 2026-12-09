"""
generator.py - top-down wiring diagram: the edited layout plus the model -> .drawio.

Two pages share the block positions the user arranged in draw.io desktop:
UTILITIES (power, air, water, gas) and COMMUNICATIONS (USB, serial, Ethernet,
E-STOP, periphery). Blocks left in the tray are placed automatically outside the
footprint, and every line is routed by app/router.py.
"""

from __future__ import annotations

import bisect
import copy
import math
import re
from xml.sax.saxutils import quoteattr

from ..drawio_gen import (
    DrawioGenerator, STYLE_CIRCUIT, STYLE_DEVICE, STYLE_LEGEND_BOX, STYLE_LEGEND_LABEL,
    STYLE_LEGEND_LINE, STYLE_LEGEND_TITLE, STYLE_SECTION_TITLE, _esc, _g, _num,
)
from ..router import Rect, Router, Terminal
from . import connect
from .layout_file import STYLE_AIR, STYLE_ESTOP, STYLE_WATER, layout_items
from .utilities import merge_utilities, utilities_from_model

C_POWER = "#000000"
C_AIR = "#007CF7"
C_WATER = "#009900"
C_GAS = "#996633"
C_USB = "#007CF7"
C_SERIAL = "#009900"
C_ETHERNET = "#FF4AE7"
C_ESTOP = "#6600CC"
C_PERIPHERY = "#9673A6"

EDGE_COLORS = {"power": C_POWER, "air": C_AIR, "water": C_WATER, "gas": C_GAS,
               "usb": C_USB, "serial": C_SERIAL, "ethernet": C_ETHERNET,
               "estop": C_ESTOP, "periphery": C_PERIPHERY}
LINE_LABELS = {"power": "Power", "air": "Air", "water": "Liquid", "gas": "Gas",
               "usb": "USB", "serial": "Serial", "ethernet": "Ethernet",
               "estop": "E-STOP", "periphery": "Periphery"}
COMM_COLORS = {"usb": C_USB, "serial": C_SERIAL, "ethernet": C_ETHERNET,
               "periphery": C_PERIPHERY}

STYLE_WASTE = ("shape=cylinder3;whiteSpace=wrap;html=1;boundedLbl=1;backgroundOutline=1;"
               "size=8;fillColor=#f5f5f5;strokeColor=#666666;")
STYLE_LEGEND_ELLIPSE = ("ellipse;whiteSpace=wrap;html=1;fillColor=#f5f5f5;"
                        "gradientColor=#FF33FF;strokeColor=#666666;")
CIRCUIT_220 = "#FF4545"
CIRCUIT_120 = "#FF33FF"

UTIL_KINDS = ("device", "pipettor", "pc", "hub", "circuit", "powerstrip", "air", "water")
COMM_KINDS = ("device", "pipettor", "pc", "hub", "estop")
DEVICE_KINDS = ("device", "pipettor", "pc", "hub")
UTIL_ORDER = ("power", "air", "water", "gas")
COMM_ORDER = ("ethernet", "usb", "serial", "periphery", "estop")

RANK = {"device": 0, "pipettor": 0, "pc": 0, "hub": 0, "powerstrip": 1, "circuit": 2,
        "air": 3, "water": 3, "estop": 3}
MARGIN = {0: 50, 1: 40, 2: 100, 3: 100}
PAD = 30
STEP = 20
TRIES = 60
COMPACT_GAP = 60


def _attr(v):
    s = quoteattr(str(v))
    return s.replace("\r", "&#13;").replace("\n", "&#10;").replace("\t", "&#9;")


def _overlap(a, b):
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0] or
                a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


def _diagram_element(text):
    m = re.search(r"<diagram\b.*?</diagram>", text, re.S)
    if not m:
        return ""
    return re.sub(r'(<diagram\b[^>]*?)\sname=(["\']).*?\2',
                  r'\1 name="Standard diagram"', m.group(0), count=1, flags=re.S)


class Block:
    __slots__ = ("key", "label", "style", "x", "y", "w", "h", "rotation", "kind")

    def __init__(self, key, label, style, x, y, w, h, rotation=0.0, kind=""):
        self.key, self.label, self.style = key, label, style
        self.x, self.y, self.w, self.h = float(x), float(y), float(w), float(h)
        self.rotation, self.kind = rotation, kind

    def rect(self):
        """Axis-aligned extent, including rotation."""
        if not self.rotation % 360:
            return (self.x, self.y, self.w, self.h)
        a = math.radians(self.rotation)
        c, s = abs(math.cos(a)), abs(math.sin(a))
        bw, bh = self.w * c + self.h * s, self.w * s + self.h * c
        cx, cy = self.x + self.w / 2.0, self.y + self.h / 2.0
        return (cx - bw / 2.0, cy - bh / 2.0, bw, bh)


class Edge:
    __slots__ = ("src", "tgt", "color", "label", "kind", "points", "ports")

    def __init__(self, src, tgt, color, label="", kind=""):
        self.src, self.tgt, self.color = src, tgt, color
        self.label, self.kind = label, kind
        self.points = []
        self.ports = None


class _Page:
    def __init__(self, name, kinds, order):
        self.name, self.kinds, self.order = name, kinds, order
        self.blocks = {}
        self.background = []
        self.edges = []
        self.legend = None
        self.legend_rows = []


class TopDownGenerator:
    """Draws the two top-down pages from a LayoutResult and a PowerModel."""

    def __init__(self, model, layout, utilities=None):
        self.m = model
        self.layout = layout
        self.util = merge_utilities(model, utilities if utilities is not None
                                    else utilities_from_model(model))
        self.warnings = []
        self.items = {it.id: it for it in layout_items(model)}
        self.std = DrawioGenerator(copy.deepcopy(model))
        self.std._plan()
        self.pip_ids = {d.id for d in model.devices if d.category == "pipettor"}
        self.skippable = {d.id for d in model.devices
                          if d.category == "on_deck" or (d.parent or "") in self.pip_ids}
        self.placed = layout.placements
        self.auto = []
        self.nudged = []
        self.shared = {}
        self.skipped = set()

    # ---- pages -----------------------------------------------------------
    def _page(self, name, kinds, order):
        p = _Page(name, kinds, order)
        p.background = list(self.layout.background)
        for key, pl in self.placed.items():
            if pl.kind in kinds:
                if pl.kind in DEVICE_KINDS and key not in self.items:
                    continue
                style = pl.style
                if name == "UTILITIES" and pl.kind == "circuit" and style == STYLE_CIRCUIT:
                    style = self._circuit_style(key, style)
                p.blocks[key] = Block(key, pl.label, style, pl.x, pl.y, pl.w, pl.h,
                                      pl.rotation, pl.kind)
        return p

    def _circuit_style(self, key, style):
        volts = ""
        for c in self.m.circuits:
            if f"Circuit {c.circuit}" == key:
                volts = c.voltage_outlet or ""
                break
        color = CIRCUIT_220 if any(v in volts for v in ("220", "230", "240")) else CIRCUIT_120
        if "gradientColor=" in style:
            return re.sub(r"gradientColor=[^;]*;", f"gradientColor={color};", style)
        return style + f"gradientColor={color};"

    def _skip(self, key):
        return key in self.skippable and key not in self.placed

    def _add(self, p, src, tgt, color, label, kind):
        if not src or not tgt or src == tgt:
            return False
        if self._skip(src) or self._skip(tgt):
            self.skipped.add((src, tgt, kind, label or ""))
            return False
        p.edges.append(Edge(src, tgt, color, label, kind))
        return True

    def _port_label(self, c):
        if c.target in self.pip_ids and c.target_port:
            return c.target_port
        if c.source in self.pip_ids and c.source_port:
            return c.source_port
        return ""

    def _cloud(self, p, key, label, style, w=120, h=80):
        if key not in p.blocks:
            p.blocks[key] = Block(key, label, style, 0, 0, w, h, 0.0, "air")

    # ---- edges -----------------------------------------------------------
    def _edges(self, p):
        if p.name == "UTILITIES":
            self._power_edges(p)
            self._air_edges(p)
            self._water_edges(p)
            self._gas_edges(p)
        else:
            self._comm_edges(p)
            self._estop_edges(p)

    def _power_edges(self, p):
        for c in self.m.connections:
            if c.type == "power":
                self._add(p, c.source, c.target, C_POWER, self._port_label(c), "power")

    def _clusters(self, ids):
        """Single-link clusters of placed block centres, unplaced ids in the first."""
        pts = {}
        for did in ids:
            pl = self.placed.get(did)
            if pl is not None:
                x, y, w, h = pl.bbox()
                pts[did] = (x + w / 2.0, y + h / 2.0)
        parent = {k: k for k in pts}

        def find(k):
            while parent[k] != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        keys = list(pts)
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                if math.hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1]) <= 700:
                    ra, rb = find(a), find(b)
                    if ra != rb:
                        parent[rb] = ra
        groups = {}
        for did in ids:
            if did in pts:
                groups.setdefault(find(did), []).append(did)
        clusters = []
        first = find(ids[0]) if ids and ids[0] in pts else None
        if first is not None:
            clusters.append(groups.pop(first))
        for did in ids:
            if did in pts and find(did) in groups:
                clusters.append(groups.pop(find(did)))
        loose = [did for did in ids if did not in pts]
        if clusters:
            clusters[0] = clusters[0] + loose
        elif loose:
            clusters = [loose]
        return clusters

    def _air_edges(self, p):
        groups = {}
        for d in self.m.devices:
            u = self.util.get(d.id)
            psi = (u.air_psi or "").strip() if u else ""
            if psi:
                groups.setdefault(psi, []).append(d.id)
        if not groups:
            return
        if "Input Air" in p.blocks:
            n = 0
            for ids in groups.values():
                for did in ids:
                    n += 1 if self._add(p, did, "Input Air", C_AIR, "", "air") else 0
            if n:
                p.blocks["Input Air"].label = ("Input Air<br>("
                                               + ", ".join(sorted(groups)) + " PSI)")
            return
        for psi in sorted(groups):
            for n, ids in enumerate(self._clusters(groups[psi]), start=1):
                key = f"Input Air {psi}" if n == 1 else f"Input Air {psi} ({n})"
                cnt = 0
                for did in ids:
                    cnt += 1 if self._add(p, did, key, C_AIR, "", "air") else 0
                if cnt:
                    self._cloud(p, key, f"Input Air<br>({_esc(psi)} PSI)", STYLE_AIR)

    def _water_edges(self, p):
        groups = {}
        for d in self.m.devices:
            u = self.util.get(d.id)
            text = (u.water or "").strip() if u else ""
            if not text:
                continue
            keep = []
            for part in re.split(r"[;,]", text):
                part = part.strip()
                if not part:
                    continue
                if "waste" in part.lower():
                    key = f"Waste Bottle {d.id}"
                    if self._add(p, d.id, key, C_WATER, "", "water") and key not in p.blocks:
                        p.blocks[key] = Block(key, "Waste Bottle", STYLE_WASTE, 0, 0, 60, 80,
                                              0.0, "water")
                else:
                    keep.append(part)
            if keep:
                groups.setdefault("; ".join(keep), []).append(d.id)
        if not groups:
            return
        if "Water Supply" in p.blocks:
            n = 0
            for ids in groups.values():
                for did in ids:
                    n += 1 if self._add(p, did, "Water Supply", C_WATER, "", "water") else 0
            extra = sorted(t for t in groups if t.lower() != "water")
            if n and extra:
                p.blocks["Water Supply"].label = "Water Supply<br>" + _esc(", ".join(extra))
            return
        for text in sorted(groups):
            key = f"Water Supply {text}"
            label = "Water Supply" + ("" if text.lower() == "water" else f"<br>{_esc(text)}")
            n = 0
            for did in groups[text]:
                n += 1 if self._add(p, did, key, C_WATER, "", "water") else 0
            if n:
                self._cloud(p, key, label, STYLE_WATER)

    def _gas_edges(self, p):
        style = STYLE_AIR.replace("gradientColor=#D4E1F5", "gradientColor=#E6D0B3")
        for d in self.m.devices:
            u = self.util.get(d.id)
            if not u or not (u.gases or "").strip():
                continue
            for gas in re.split(r"[;,]", u.gases):
                gas = gas.strip()
                if not gas:
                    continue
                key = f"Input {gas}"
                if self._add(p, d.id, key, C_GAS, "", "gas"):
                    self._cloud(p, key, f"Input {_esc(gas)}", style)

    def _comm_edges(self, p):
        for c in self.m.connections:
            color = COMM_COLORS.get(c.type)
            if color:
                self._add(p, c.source, c.target, color, self._port_label(c), c.type)

    def _estop_hub(self, p):
        for d in self.m.devices:
            low = (d.name or "").lower()
            if ("estop" in low or "e-stop" in low) and "box" in low:
                return d.id
        key = "E-STOP Control"
        if key not in p.blocks:
            p.blocks[key] = Block(key, "<b>E-STOP Control</b>", STYLE_ESTOP, 0, 0, 120, 60,
                                  0.0, "estop")
        return key

    def _estop_edges(self, p):
        hub = self._estop_hub(p)
        for d in self.m.devices:
            u = self.util.get(d.id)
            if u and u.estop and d.id != hub:
                self._add(p, d.id, hub, C_ESTOP, "", "estop")
        pips = [d.id for d in self.m.devices if d.id in self.pip_ids]
        if not pips:
            if "E-STOP Button" in p.blocks:
                self._add(p, "E-STOP Button", hub, C_ESTOP, "", "estop")
            elif self._add(p, "E-STOP Button", hub, C_ESTOP, "", "estop"):
                p.blocks["E-STOP Button"] = Block("E-STOP Button", "E-STOP", STYLE_ESTOP,
                                                  0, 0, 50, 40, 0.0, "estop")
            return
        for n in range(1, len(pips) + 1):
            key = "E-STOP Button" if n == 1 else f"E-STOP Button {n}"
            if key in p.blocks:
                self._add(p, key, hub, C_ESTOP, "", "estop")
            elif self._add(p, key, hub, C_ESTOP, "", "estop"):
                p.blocks[key] = Block(key, "E-STOP", STYLE_ESTOP, 0, 0, 50, 40, 0.0, "estop")

    def _sort_edges(self, p):
        order = {k: i for i, k in enumerate(p.order)}

        def dist(e):
            a, b = p.blocks.get(e.src), p.blocks.get(e.tgt)
            if a is None or b is None:
                return 0.0
            return (abs((a.x + a.w / 2) - (b.x + b.w / 2))
                    + abs((a.y + a.h / 2) - (b.y + b.h / 2)))

        p.edges = [e for _i, e in sorted(
            enumerate(p.edges), key=lambda t: (order.get(t[1].kind, 99), dist(t[1]), t[0]))]

    # ---- auto placement --------------------------------------------------
    def _frame(self, p):
        rects = [self.placed[k].bbox() for k in p.blocks if k in self.placed]
        if rects:
            x0 = min(r[0] for r in rects)
            y0 = min(r[1] for r in rects)
            x1 = max(r[0] + r[2] for r in rects)
            y1 = max(r[1] + r[3] for r in rects)
            return (x0, y0, x1 - x0, y1 - y0)
        if self.layout.footprint:
            return tuple(self.layout.footprint)
        return (0.0, 0.0, 1600.0, 1000.0)

    def _required(self, p):
        keys = set(p.blocks)
        for d in self.m.devices:
            if d.id in self.skippable:
                continue
            keys.add(d.id)
        for e in p.edges:
            keys.add(e.src)
            keys.add(e.tgt)
        return keys

    def _rank(self, key):
        it = self.items.get(key)
        return RANK.get(it.kind if it else "device", 0)

    def _anchor(self, p, key, F):
        if key == "E-STOP Button" or key.startswith("E-STOP Button "):
            m = re.search(r"(\d+)$", key)
            n = int(m.group(1)) if m else 1
            pips = [d.id for d in self.m.devices if d.id in self.pip_ids]
            if 0 < n <= len(pips) and pips[n - 1] in p.blocks:
                b = p.blocks[pips[n - 1]]
                return (b.x + b.w / 2, b.y + b.h / 2)
        pts = []
        for e in p.edges:
            other = e.tgt if e.src == key else (e.src if e.tgt == key else None)
            if other is None or other not in p.blocks:
                continue
            b = p.blocks[other]
            pts.append((b.x + b.w / 2, b.y + b.h / 2))
        if pts:
            return (sum(x for x, _y in pts) / len(pts), sum(y for _x, y in pts) / len(pts))
        return (F[0] + F[2] / 2, F[1] + F[3] / 2)

    @staticmethod
    def _side(F, ax, ay, prefer_bottom):
        fx, fy, fw, fh = F
        d = {"left": abs(ax - fx), "right": abs(ax - (fx + fw)),
             "top": abs(ay - fy), "bottom": abs(ay - (fy + fh))}
        best = min(d, key=lambda k: (d[k], k))
        if prefer_bottom and d["bottom"] <= d[best] + 100:
            return "bottom"
        return best

    @staticmethod
    def _outside(F, side, ax, ay, w, h, margin, off):
        fx, fy, fw, fh = F
        if side == "left":
            return fx - margin - w, ay - h / 2 + off
        if side == "right":
            return fx + fw + margin, ay - h / 2 + off
        if side == "top":
            return ax - w / 2 + off, fy - margin - h
        return ax - w / 2 + off, fy + fh + margin

    def _hits(self, p, x, y, w, h, pad=PAD):
        for b in p.blocks.values():
            bx, by, bw, bh = b.rect()
            if not (x + w + pad <= bx or bx + bw + pad <= x or
                    y + h + pad <= by or by + bh + pad <= y):
                return True
        for s in p.background:
            if not (x + w + pad <= s.x or s.x + s.w + pad <= x or
                    y + h + pad <= s.y or s.y + s.h + pad <= y):
                return True
        return False

    def _spot(self, p, key, F, w, h, margin, prefer_bottom):
        ax, ay = self._anchor(p, key, F)
        side = self._side(F, ax, ay, prefer_bottom)
        for _round in range(40):
            for i in range(TRIES):
                off = ((i + 1) // 2) * STEP * (1 if i % 2 else -1)
                x, y = self._outside(F, side, ax, ay, w, h, margin, off)
                x, y = _g(x), _g(y)
                if not self._hits(p, x, y, w, h):
                    return x, y
            margin += 60
        return _g(F[0]), _g(F[1] + F[3] + margin)

    def _adjacent(self, p, key, w, h, kind=None):
        """Spot next to the single block the key's edges connect to, or None."""
        others = set()
        for e in p.edges:
            if kind is not None and e.kind != kind:
                continue
            other = e.tgt if e.src == key else (e.src if e.tgt == key else None)
            if other and other in p.blocks:
                others.add(other)
        if len(others) != 1:
            return None
        return self._beside(p, others.pop(), w, h)

    def _beside(self, p, other, w, h):
        bx, by, bw, bh = p.blocks[other].rect()
        for x, y in ((bx - w - 20, by + bh / 2.0 - h / 2.0),
                     (bx + bw + 20, by + bh / 2.0 - h / 2.0),
                     (bx + bw / 2.0 - w / 2.0, by - h - 20),
                     (bx + bw / 2.0 - w / 2.0, by + bh + 20)):
            x, y = _g(x), _g(y)
            if not self._hits(p, x, y, w, h, pad=10):
                return x, y
        return None

    def _adjacent_spot(self, p, key, kind, w, h):
        if kind == "circuit":
            return self._adjacent(p, key, w, h, "power")
        if key.startswith("Waste Bottle "):
            return self._adjacent(p, key, w, h, "water")
        if key == "E-STOP Button" or key.startswith("E-STOP Button "):
            m = re.search(r" (\d+)$", key)
            n = int(m.group(1)) if m else 1
            pips = [d.id for d in self.m.devices if d.id in self.pip_ids]
            if 0 < n <= len(pips) and pips[n - 1] in p.blocks:
                return self._beside(p, pips[n - 1], w, h)
        return None

    def _auto_place(self, p):
        F = self._frame(p)
        made = {k: p.blocks.pop(k) for k in list(p.blocks) if k not in self.placed}
        missing = [k for k in self._required(p) if k not in p.blocks]

        def rank_of(k):
            return RANK.get(made[k].kind, 3) if k in made else self._rank(k)

        missing.sort(key=lambda k: (rank_of(k), k))
        for key in missing:
            rank = rank_of(key)
            if key in made:
                b = made[key]
                spot = self._adjacent_spot(p, key, b.kind, b.w, b.h)
                if spot is None:
                    spot = self._spot(p, key, F, b.w, b.h, MARGIN.get(rank, 80), rank == 2)
                b.x, b.y = spot
                p.blocks[key] = b
                self.auto.append(key)
                continue
            it = self.items.get(key)
            w, h = (it.w if it else 120), (it.h if it else 60)
            spot = self._adjacent_spot(p, key, it.kind if it else "", w, h)
            if spot is not None:
                x, y = spot
            elif key in self.shared:
                x, y = self.shared[key]
            else:
                x, y = self._spot(p, key, F, w, h, MARGIN.get(rank, 80), rank == 2)
                if rank == 0:
                    self.shared[key] = (x, y)
            style = it.style if it else STYLE_DEVICE
            if it is not None and it.kind == "circuit":
                style = self._circuit_style(key, style)
            p.blocks[key] = Block(key, it.label if it else key, style, x, y, w, h, 0.0,
                                  it.kind if it else "device")
            self.auto.append(key)

    # ---- nudge -----------------------------------------------------------
    def _overlaps(self, p, key, x, y):
        blk = p.blocks[key]
        ox, oy = blk.x, blk.y
        blk.x, blk.y = x, y
        r = blk.rect()
        blk.x, blk.y = ox, oy
        for k, b in p.blocks.items():
            if k == key:
                continue
            o = b.rect()
            if not (r[0] + r[2] + 10 <= o[0] or o[0] + o[2] + 10 <= r[0] or
                    r[1] + r[3] + 10 <= o[1] or o[1] + o[3] + 10 <= r[1]):
                return True
        return False

    def _nudge(self, p):
        for b in p.blocks.values():
            if b.kind == "pipettor":
                continue
            b.x, b.y = float(_g(b.x)), float(_g(b.y))
        moved = {}
        for e, sa, _sb in connect.pairs(p.blocks, p.edges):
            a, b = p.blocks.get(e.src), p.blocks.get(e.tgt)
            if a is None or b is None:
                continue
            horiz = sa in ("top", "bottom")
            if horiz:
                d = (b.x + b.w / 2.0) - (a.x + a.w / 2.0)
            else:
                d = (b.y + b.h / 2.0) - (a.y + a.h / 2.0)
            if not d or abs(d) > 40:
                continue
            key = e.src if e.src in self.auto else (e.tgt if e.tgt in self.auto else None)
            if key is None:
                key = e.src if a.w * a.h <= b.w * b.h else e.tgt
            blk = p.blocks[key]
            if blk.kind == "pipettor":
                continue
            sign = 1.0 if key == e.src else -1.0
            dx, dy = (d * sign, 0.0) if horiz else (0.0, d * sign)
            ox, oy = moved.get(key, (0.0, 0.0))
            if abs(ox + dx) > 40 or abs(oy + dy) > 40:
                continue
            nx, ny = blk.x + dx, blk.y + dy
            if self._overlaps(p, key, nx, ny):
                continue
            blk.x, blk.y = nx, ny
            moved[key] = (ox + dx, oy + dy)
            self.nudged.append((key, dx, dy))

    # ---- compaction ------------------------------------------------------
    @staticmethod
    def _squeeze(spans, gap):
        """shift(start) for 1-D spans so every empty band wider than gap shrinks to gap."""
        starts, totals, end, total = [], [], None, 0.0
        for a, b in sorted(spans):
            if end is not None and a - end > gap:
                total += (a - end - gap) // 10 * 10
            if end is None or a > end:
                starts.append(a)
                totals.append(total)
            end = b if end is None else max(end, b)

        def shift(v):
            i = bisect.bisect_right(starts, v) - 1
            return totals[i] if i >= 0 else 0.0
        return shift

    def _compact(self, pages):
        """Close up empty rows and columns on both pages at once, so a block keeps the
        same place on UTILITIES and COMMUNICATIONS. Blocks keep their order and never
        overlap: whole bands move together."""
        bgs = list(self.layout.background)
        rects = [b.rect() for p in pages for b in p.blocks.values()]
        rects += [(s.x, s.y, s.w, s.h) for s in bgs]
        if len(rects) < 2:
            return
        sx = self._squeeze([(r[0], r[0] + r[2]) for r in rects], COMPACT_GAP)
        sy = self._squeeze([(r[1], r[1] + r[3]) for r in rects], COMPACT_GAP)
        for p in pages:
            for b in p.blocks.values():
                r = b.rect()
                b.x, b.y = b.x - sx(r[0]), b.y - sy(r[1])
        for s in bgs:
            s.x, s.y = s.x - sx(s.x), s.y - sy(s.y)
        for pl in self.placed.values():
            r = pl.bbox()
            pl.x, pl.y = pl.x - sx(r[0]), pl.y - sy(r[1])
        boxes = [pl.bbox() for pl in self.placed.values()] + [(s.x, s.y, s.w, s.h) for s in bgs]
        if boxes and self.layout.footprint:
            x0 = min(r[0] for r in boxes)
            y0 = min(r[1] for r in boxes)
            self.layout.footprint = (x0, y0, max(r[0] + r[2] for r in boxes) - x0,
                                     max(r[1] + r[3] for r in boxes) - y0)

    # ---- legend ----------------------------------------------------------
    def _legend_spot(self, p, w, h):
        rects = [b.rect() for b in p.blocks.values()]
        rects += [(s.x, s.y, s.w, s.h) for s in p.background]
        if rects:
            x0 = min(r[0] for r in rects)
            y0 = min(r[1] for r in rects)
            x1 = max(r[0] + r[2] for r in rects)
            y1 = max(r[1] + r[3] for r in rects)
        else:
            x0, y0, x1, y1 = 0.0, 0.0, 1600.0, 1000.0
        for cx, cy in ((x1 - w, y1 - h), (x1 - w, y0), (x0, y1 - h), (x0, y0)):
            cx, cy = _g(cx), _g(cy)
            if not self._hits(p, cx, cy, w, h, pad=40):
                return cx, cy
        x, y = _g(x1 - w), _g(y1 + 40)
        for _i in range(60):
            if not self._hits(p, x, y, w, h, pad=10):
                return x, y
            y += STEP
        return x, y

    def _legend(self, p):
        kinds = []
        for e in p.edges:
            if e.kind not in kinds:
                kinds.append(e.kind)
        if not kinds:
            return
        order = {k: i for i, k in enumerate(p.order)}
        kinds.sort(key=lambda k: order.get(k, 99))
        rows = [(LINE_LABELS.get(k, k.title()), EDGE_COLORS.get(k, C_POWER), "line")
                for k in kinds]
        if p.name == "UTILITIES" and any(b.kind == "circuit" for b in p.blocks.values()):
            rows.append(("Circuit", CIRCUIT_120, "ellipse"))
        w, h = 140, 50 + len(rows) * 20
        x, y = self._legend_spot(p, w, h)
        p.legend = (x, y, w, h)
        p.legend_rows = rows

    # ---- routing ---------------------------------------------------------
    def _route(self, p):
        brects = [b.rect() for b in p.blocks.values()]
        grects = [(s.x, s.y, s.w, s.h) for s in p.background]
        if p.legend:
            grects.append(p.legend)
        allr = brects + grects
        if not allr:
            return
        x0 = min(r[0] for r in allr) - 200
        y0 = min(r[1] for r in allr) - 200
        x1 = max(r[0] + r[2] for r in allr) + 200
        y1 = max(r[1] + r[3] for r in allr) + 200
        area = max(1.0, (x1 - x0) * (y1 - y0))
        blocks = [(key, Rect(*b.rect())) for key, b in p.blocks.items()]
        if p.legend:
            blocks.append((None, Rect(*p.legend)))
        fallback = connect.route(p.blocks, p.edges, blocks)
        if not fallback:
            return
        obstacles = [Rect(*r) for r in brects]
        for r in grects:
            if r[2] * r[3] > 0.25 * area:
                continue
            if any(_overlap(r, b) for b in brects):
                continue
            obstacles.append(Rect(*r))
        router = Router(obstacles, (x0, y0, x1, y1))
        for i, e in enumerate(fallback):
            a, b = p.blocks.get(e.src), p.blocks.get(e.tgt)
            if a is None or b is None:
                continue
            pts = router.route(Terminal(Rect(*a.rect())), Terminal(Rect(*b.rect())), lid=i)
            if pts is None:
                self.warnings.append(f"Line {e.src} -> {e.tgt} ({e.kind}) could not be routed; "
                                     "drawn without waypoints, adjust it in draw.io.")
                continue
            e.points = pts

    # ---- emit ------------------------------------------------------------
    def _pip_parts(self, b):
        """Child cells of the detailed STAR / VANTAGE block (Periphery, External, ...)
        fitted into block b: scaled down if b is smaller, centred, turned with b."""
        pip = self.std.devs.get(b.key)
        if pip is None:
            return None
        nw, nh, nodes = self.std.pipettor_block(pip)
        s = min(1.0, b.w / nw, b.h / nh)
        ox, oy = (b.w - nw * s) / 2.0, (b.h - nh * s) / 2.0
        a = math.radians(b.rotation)
        ca, sa = math.cos(a), math.sin(a)
        mx, my = b.w / 2.0, b.h / 2.0
        out = []
        for n in nodes:
            w, h = n.w * s, n.h * s
            cx, cy = ox + (n.x + n.w / 2.0) * s - mx, oy + (n.y + n.h / 2.0) * s - my
            if b.rotation % 360:
                cx, cy = cx * ca - cy * sa, cx * sa + cy * ca
            style = n.style
            if b.rotation % 360:
                style = re.sub(r"(?:^|;)rotation=[^;]*;?", ";", style).strip(";") + ";"
                style += f"rotation={_num(round(b.rotation, 2))};"
            out.append((n.value, style, round(mx + cx - w / 2.0, 2), round(my + cy - h / 2.0, 2),
                        round(w, 2), round(h, 2)))
        return out

    def _stamp(self):
        meta = self.m.meta

        def _safe(v):
            v = str(v or "?").replace("-->", "").replace("--", "-")
            return v.rstrip("-") or "?"

        return ("<!-- WireDiagram App | DRD v" + _safe(meta.get("drd_version"))
                + " | StyleGuide v" + _safe(meta.get("styleguide_version"))
                + " | CSV schema " + _safe(meta.get("schema_version"))
                + " | " + _safe(meta.get("generated_on")) + " | top-down -->")

    def _page_xml(self, p, project):
        prefix = "u" if p.name == "UTILITIES" else "c"
        counter = [0]

        def nid():
            counter[0] += 1
            return f"{prefix}{counter[0]}"

        rects = [b.rect() for b in p.blocks.values()]
        if p.legend:
            rects.append(p.legend)
        tx = min((r[0] for r in rects), default=0.0)
        ty = min((r[1] for r in rects), default=0.0) - 60
        tw = max((r[0] + r[2] for r in rects), default=800.0) - tx
        title = f"<b>{_esc(project)} \u2013 {p.name.title()}</b>"
        parts = [f'<diagram id="wdb-{p.name.lower()}" name={quoteattr(project + "_" + p.name)}>',
                 '<mxGraphModel dx="1422" dy="794" grid="1" gridSize="10" guides="1" '
                 'tooltips="1" connect="1" arrows="1" fold="1" page="0" pageScale="1" '
                 'pageWidth="3300" pageHeight="2400" math="0" shadow="0">',
                 "<root>",
                 '<mxCell id="0" />',
                 '<mxCell id="1" parent="0" />',
                 f'<mxCell id="{nid()}" value={quoteattr(title)} '
                 f'style="{STYLE_SECTION_TITLE}fontSize=16;" vertex="1" parent="1">'
                 f'<mxGeometry x="{_num(tx)}" y="{_num(ty)}" width="{_num(max(tw, 200))}" '
                 f'height="30" as="geometry" /></mxCell>']
        for s in p.background:
            parts.append(f'<mxCell id="{nid()}" value={quoteattr(s.label or "")} '
                         f'style="{s.style}" vertex="1" parent="1">'
                         f'<mxGeometry x="{_num(s.x)}" y="{_num(s.y)}" width="{_num(s.w)}" '
                         f'height="{_num(s.h)}" as="geometry" /></mxCell>')
        ids = {}
        for key, b in p.blocks.items():
            cid = nid()
            ids[key] = cid
            inner = self._pip_parts(b) if b.kind == "pipettor" else None
            label = "" if inner else (b.label or "")
            parts.append(f'<object id="{cid}" label={_attr(label)} '
                         f'wdb_id={_attr(key)} wdb_kind={_attr(b.kind)}>'
                         f'<mxCell style="{b.style}" vertex="1" parent="1">'
                         f'<mxGeometry x="{_num(b.x)}" y="{_num(b.y)}" width="{_num(b.w)}" '
                         f'height="{_num(b.h)}" as="geometry" /></mxCell></object>')
            for value, style, x, y, w, h in inner or ():
                parts.append(f'<mxCell id="{nid()}" value={quoteattr(value or "")} '
                             f'style="{style}" vertex="1" parent="{cid}">'
                             f'<mxGeometry x="{_num(x)}" y="{_num(y)}" width="{_num(w)}" '
                             f'height="{_num(h)}" as="geometry" /></mxCell>')
        if p.legend:
            x, y, w, h = p.legend
            parts.append(f'<mxCell id="{nid()}" value="" style="{STYLE_LEGEND_BOX}" '
                         f'vertex="1" parent="1"><mxGeometry x="{_num(x)}" y="{_num(y)}" '
                         f'width="{_num(w)}" height="{_num(h)}" as="geometry" /></mxCell>')
            parts.append(f'<mxCell id="{nid()}" value={quoteattr("<b><u>Legend</u></b>")} '
                         f'style="{STYLE_LEGEND_TITLE}" vertex="1" parent="1">'
                         f'<mxGeometry x="{_num(x + 50)}" y="{_num(y + 5)}" width="40" '
                         f'height="23" as="geometry" /></mxCell>')
            ly = y + 30
            for label, color, shape in p.legend_rows:
                if shape == "ellipse":
                    parts.append(f'<mxCell id="{nid()}" value="" '
                                 f'style="{STYLE_LEGEND_ELLIPSE}" vertex="1" parent="1">'
                                 f'<mxGeometry x="{_num(x + 15)}" y="{_num(ly + 2)}" '
                                 f'width="16" height="16" as="geometry" /></mxCell>')
                else:
                    parts.append(f'<mxCell id="{nid()}" style="{STYLE_LEGEND_LINE.format(c=color)}" '
                                 f'edge="1" parent="1" value=""><mxGeometry relative="1" as="geometry">'
                                 f'<mxPoint x="{_num(x + 15)}" y="{_num(ly + 10)}" as="sourcePoint" />'
                                 f'<mxPoint x="{_num(x + 45)}" y="{_num(ly + 10)}" as="targetPoint" />'
                                 f'</mxGeometry></mxCell>')
                parts.append(f'<mxCell id="{nid()}" '
                             f'value={quoteattr("<b>" + _esc(label) + "</b>")} '
                             f'style="{STYLE_LEGEND_LABEL}" vertex="1" parent="1">'
                             f'<mxGeometry x="{_num(x + 55)}" y="{_num(ly)}" width="70" '
                             f'height="20" as="geometry" /></mxCell>')
                ly += 20
        for e in p.edges:
            s, t = ids.get(e.src), ids.get(e.tgt)
            if not s or not t:
                continue
            style = connect.edge_style(e.kind, e.color, e.label, e.ports)
            pts = ""
            if e.points:
                inner = "".join(f'<mxPoint x="{_num(px)}" y="{_num(py)}" />'
                                for px, py in e.points)
                pts = f'<Array as="points">{inner}</Array>'
            parts.append(f'<mxCell id="{nid()}" value={quoteattr(e.label or "")} '
                         f'style="{style}" edge="1" parent="1" source="{s}" target="{t}">'
                         f'<mxGeometry relative="1" as="geometry">{pts}</mxGeometry></mxCell>')
        parts += ["</root>", "</mxGraphModel>", "</diagram>"]
        return "".join(parts)

    def _emit(self, pages, project, include_reference):
        parts = ['<?xml version="1.0" encoding="UTF-8"?>', self._stamp(),
                 '<mxfile host="WireDiagramApp" type="device">']
        parts += [self._page_xml(p, project) for p in pages]
        if include_reference:
            el = _diagram_element(DrawioGenerator(copy.deepcopy(self.m)).generate())
            if el:
                parts.append(el)
        parts += ["</mxfile>", ""]
        return "\n".join(parts)

    # ---- public ----------------------------------------------------------
    def generate(self, include_reference=False, compact=True):
        project = (self.m.meta.get("project_name") or "System").replace(" ", "_")
        pages = []
        for name, kinds, order in (("UTILITIES", UTIL_KINDS, UTIL_ORDER),
                                   ("COMMUNICATIONS", COMM_KINDS, COMM_ORDER)):
            p = self._page(name, kinds, order)
            self._edges(p)
            self._sort_edges(p)
            self._auto_place(p)
            self._nudge(p)
            pages.append(p)
        if compact:
            self._compact(pages)
        for p in pages:
            self._legend(p)
            self._route(p)
        if self.skipped:
            self.warnings.insert(0, f"{len(self.skipped)} on-deck connections are not drawn on "
                                    "the top-down pages; see the standard diagram pages")
        if self.auto:
            self.warnings.append("Auto-placed: " + ", ".join(dict.fromkeys(self.auto)))
        return self._emit(pages, project, include_reference)


def generate_topdown(model, layout, utilities=None, include_reference=False, compact=True):
    """compact=True closes up empty space and moves the layout's blocks, background
    shapes and footprint in place to match the drawn positions."""
    gen = TopDownGenerator(model, layout, utilities)
    xml = gen.generate(include_reference, compact)
    return xml, gen.warnings


def write_topdown(model, layout, out_path, utilities=None, include_reference=False,
                  compact=True):
    xml, warnings = generate_topdown(model, layout, utilities, include_reference, compact)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(xml)
    return warnings
