"""
connect.py - connection rules for the top-down pages: ports, trunks and lanes.

Every line leaves and enters a block at a computed port. Lines that share a hub
run along one trunk parallel to the hub side, a single line gets a Z route or one
corner, and every polyline is checked against the block rectangles. A line that
fails the check is handed back to app/router.py.
"""

from __future__ import annotations

import math

from ..drawio_gen import _g

GRID = 10
TRUNK_GAP = 30
TRUNK_STEP = 10
LANE_GAP = 8
MIN_OVERLAP = 20
MAX_STEPS = 20
STUB = 20

EDGE_STYLE = ("edgeStyle=orthogonalEdgeStyle;rounded=1;curved=0;html=1;strokeWidth=2;"
              "endArrow=none;")
JUMP = {"power": "arc", "air": "arc", "water": "arc", "gas": "arc", "usb": "arc",
        "periphery": "arc", "ethernet": "gap", "serial": "gap", "estop": ""}
OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}


def _port(v):
    s = f"{min(1.0, max(0.0, round(float(v), 3))):.3f}".rstrip("0").rstrip(".")
    return s or "0"


def edge_style(kind, color, label, ports=None):
    """draw.io style for one line: jump style per kind plus the explicit ports."""
    style = EDGE_STYLE
    jump = JUMP.get(kind, "")
    if jump:
        style += f"jumpStyle={jump};"
    style += f"strokeColor={color};"
    if ports:
        style += (f"exitX={_port(ports[0])};exitY={_port(ports[1])};exitDx=0;exitDy=0;"
                  f"entryX={_port(ports[2])};entryY={_port(ports[3])};entryDx=0;entryDy=0;")
    if label:
        style += "fontSize=9;labelBackgroundColor=default;"
    return style


# ---- geometry ------------------------------------------------------------
def _centre(b):
    x, y, w, h = b.rect()
    return (x + w / 2.0, y + h / 2.0)


def _dominant(dx, dy):
    if abs(dx) >= abs(dy):
        return "right" if dx > 0 else "left"
    return "bottom" if dy > 0 else "top"


def _quarter(b):
    return not b.rotation % 90


def _hub_end(e, cnt):
    """The end of the edge that is the hub for its kind, or None."""
    a = cnt.get((e.src, e.kind), 0) >= 2
    b = cnt.get((e.tgt, e.kind), 0) >= 2
    if a and b:
        ca, cb = cnt[(e.src, e.kind)], cnt[(e.tgt, e.kind)]
        if ca != cb:
            return e.src if ca > cb else e.tgt
        return e.tgt
    if a:
        return e.src
    return e.tgt if b else None


def _feed(blocks, e):
    """Circuit feeds are direct links, never part of a hub's trunk."""
    return any(getattr(blocks.get(k), "kind", "") == "circuit" for k in (e.src, e.tgt))


def _device_side(hub_side, hub, dev):
    hx, hy = _centre(hub)
    dx, dy = _centre(dev)
    if hub_side in ("top", "bottom"):
        return "bottom" if dy < hy else "top"
    return "right" if dx < hx else "left"


def sides(blocks, edges):
    """{id(edge): (source side, target side, hub key or None)}; None when a block
    is rotated by something other than a multiple of 90."""
    cnt = {}
    for e in edges:
        if _feed(blocks, e):
            continue
        cnt[(e.src, e.kind)] = cnt.get((e.src, e.kind), 0) + 1
        cnt[(e.tgt, e.kind)] = cnt.get((e.tgt, e.kind), 0) + 1
    hubs = {}
    for e in edges:
        hub = None if _feed(blocks, e) else _hub_end(e, cnt)
        if hub is None:
            continue
        a, b = blocks.get(hub), blocks.get(e.tgt if hub == e.src else e.src)
        if a is None or b is None:
            continue
        hubs.setdefault((hub, e.kind), []).append(_centre(b))
    out = {}
    for e in edges:
        a, b = blocks.get(e.src), blocks.get(e.tgt)
        if a is None or b is None or not _quarter(a) or not _quarter(b):
            out[id(e)] = None
            continue
        hub = None if _feed(blocks, e) else _hub_end(e, cnt)
        if hub is None:
            ca, cb = _centre(a), _centre(b)
            side = _dominant(cb[0] - ca[0], cb[1] - ca[1])
            out[id(e)] = (side, OPPOSITE[side], None)
            continue
        pts = hubs[(hub, e.kind)]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        hc = _centre(blocks[hub])
        hs = _dominant(cx - hc[0], cy - hc[1])
        if hub == e.src:
            out[id(e)] = (hs, _device_side(hs, blocks[hub], b), hub)
        else:
            out[id(e)] = (_device_side(hs, blocks[hub], a), hs, hub)
    return out


def pairs(blocks, edges):
    """Edges on opposite sides whose sides at both ends only lead to each other."""
    side_map = sides(blocks, edges)
    partners = {}
    for e in edges:
        s = side_map.get(id(e))
        if s is None:
            continue
        partners.setdefault((e.src, s[0]), set()).add(e.tgt)
        partners.setdefault((e.tgt, s[1]), set()).add(e.src)
    out = []
    for e in edges:
        s = side_map.get(id(e))
        if s is None or s[0] != OPPOSITE[s[1]]:
            continue
        if partners[(e.src, s[0])] == {e.tgt} and partners[(e.tgt, s[1])] == {e.src}:
            out.append((e, s[0], s[1]))
    return out


# ---- ports ---------------------------------------------------------------
def _world(b, side, frac):
    x, y, w, h = b.rect()
    if side == "top":
        return (x + frac * w, y)
    if side == "bottom":
        return (x + frac * w, y + h)
    if side == "left":
        return (x, y + frac * h)
    return (x + w, y + frac * h)


def local_port(b, pt):
    """draw.io exit/entry values for a world point on the rotated block boundary."""
    cx, cy = b.x + b.w / 2.0, b.y + b.h / 2.0
    a = math.radians(b.rotation)
    c, s = math.cos(a), math.sin(a)
    dx, dy = pt[0] - cx, pt[1] - cy
    lx = cx + dx * c + dy * s
    ly = cy - dx * s + dy * c
    ex = (lx - b.x) / b.w if b.w else 0.5
    ey = (ly - b.y) / b.h if b.h else 0.5
    return (min(1.0, max(0.0, round(ex, 3))), min(1.0, max(0.0, round(ey, 3))))


def _side_point(b, side, c):
    x, y, w, h = b.rect()
    if side == "top":
        return (c, y)
    if side == "bottom":
        return (c, y + h)
    if side == "left":
        return (x, c)
    return (x + w, c)


def _straight(a, sa, b, sb, j=0, n=1):
    """Shared coordinate of line j of n when the blocks face each other, or None."""
    ra, rb = a.rect(), b.rect()
    if sa in ("top", "bottom"):
        lo, hi = max(ra[0], rb[0]), min(ra[0] + ra[2], rb[0] + rb[2])
    else:
        lo, hi = max(ra[1], rb[1]), min(ra[1] + ra[3], rb[1] + rb[3])
    if hi - lo < MIN_OVERLAP * n:
        return None
    c = lo + (j + 1) * (hi - lo) / (n + 1.0)
    snapped = _g(c)
    return snapped if lo <= snapped <= hi and n == 1 else c


def ports(blocks, edges, side_map):
    """{id(edge): (ports, source world point, target world point, straight)}."""
    ends = {}
    for i, e in enumerate(edges):
        s = side_map.get(id(e))
        a, b = blocks.get(e.src), blocks.get(e.tgt)
        if s is None or a is None or b is None:
            continue
        for key, side, other in ((e.src, s[0], b), (e.tgt, s[1], a)):
            oc = _centre(other)
            along = oc[0] if side in ("top", "bottom") else oc[1]
            ends.setdefault((key, side), []).append((along, i, e, key))
    spot = {}
    for (key, side), items in ends.items():
        items.sort(key=lambda t: (t[0], t[1]))
        n = len(items)
        for j, (_along, _i, e, _k) in enumerate(items):
            spot[(id(e), key)] = _world(blocks[key], side, (j + 1) / (n + 1.0))
    straight = set()
    bundles = {}
    for e, sa, sb in pairs(blocks, edges):
        key = (e.src, sa) if e.src <= e.tgt else (e.tgt, sb)
        bundles.setdefault(key, []).append((e, sa, sb))
    for bundle in bundles.values():
        n = len(bundle)
        for j, (e, sa, sb) in enumerate(bundle):
            a, b = blocks[e.src], blocks[e.tgt]
            c = _straight(a, sa, b, sb, j, n)
            if c is None:
                continue
            straight.add(id(e))
            spot[(id(e), e.src)] = _side_point(a, sa, c)
            spot[(id(e), e.tgt)] = _side_point(b, sb, c)
    out = {}
    for e in edges:
        s = side_map.get(id(e))
        a, b = blocks.get(e.src), blocks.get(e.tgt)
        if s is None or a is None or b is None:
            continue
        pa, pb = spot.get((id(e), e.src)), spot.get((id(e), e.tgt))
        if pa is None or pb is None:
            continue
        out[id(e)] = (local_port(a, pa) + local_port(b, pb), pa, pb, id(e) in straight)
    return out


# ---- lanes and validation ------------------------------------------------
def _seg_hits(x0, y0, x1, y1, obstacles):
    ax, bx = min(x0, x1), max(x0, x1)
    ay, by = min(y0, y1), max(y0, y1)
    for _key, r in obstacles:
        if bx <= r.x + 1 or r.x2 - 1 <= ax or by <= r.y + 1 or r.y2 - 1 <= ay:
            continue
        return True
    return False


def _lane_ok(horiz, c, lo, hi, obstacles, lanes):
    if horiz:
        if _seg_hits(lo, c, hi, c, obstacles):
            return False
    elif _seg_hits(c, lo, c, hi, obstacles):
        return False
    for h, c2, lo2, hi2 in lanes:
        if h != horiz or abs(c - c2) >= LANE_GAP:
            continue
        if not (hi <= lo2 or hi2 <= lo):
            return False
    return True


def _valid(pa, pts, pb, obstacles, src, tgt):
    poly = [pa] + list(pts) + [pb]
    last = len(poly) - 2
    for i in range(last + 1):
        p, q = poly[i], poly[i + 1]
        if p == q:
            continue
        ax, bx = min(p[0], q[0]), max(p[0], q[0])
        ay, by = min(p[1], q[1]), max(p[1], q[1])
        for key, r in obstacles:
            if (i == 0 and key == src) or (i == last and key == tgt):
                continue
            if bx <= r.x + 1 or r.x2 - 1 <= ax or by <= r.y + 1 or r.y2 - 1 <= ay:
                continue
            return False
    return True


def _clean(pts):
    out = []
    for x, y in pts:
        p = (int(round(x)), int(round(y)))
        if not out or out[-1] != p:
            out.append(p)
    return out


# ---- routing -------------------------------------------------------------
def _trunk_range(blocks, hub_key, side, group):
    hx, hy, hw, hh = blocks[hub_key].rect()
    devs = [blocks[e.tgt if e.src == hub_key else e.src].rect() for e in group]
    if side == "bottom":
        start, step = hy + hh + TRUNK_GAP, TRUNK_STEP
        near = [r[1] for r in devs if r[1] > hy + hh]
        limit = min(near) - 20 if near else start + MAX_STEPS * step
    elif side == "top":
        start, step = hy - TRUNK_GAP, -TRUNK_STEP
        near = [r[1] + r[3] for r in devs if r[1] + r[3] < hy]
        limit = max(near) + 20 if near else start + MAX_STEPS * step
    elif side == "right":
        start, step = hx + hw + TRUNK_GAP, TRUNK_STEP
        near = [r[0] for r in devs if r[0] > hx + hw]
        limit = min(near) - 20 if near else start + MAX_STEPS * step
    else:
        start, step = hx - TRUNK_GAP, -TRUNK_STEP
        near = [r[0] + r[2] for r in devs if r[0] + r[2] < hx]
        limit = max(near) + 20 if near else start + MAX_STEPS * step
    return _g(start), step, _g(limit)


def _trunk(blocks, hub_key, side, group, port_map, obstacles, lanes):
    """One trunk coordinate parallel to the hub side, or None when the gap is too tight."""
    horiz = side in ("top", "bottom")
    coords = []
    for e in group:
        pm = port_map[id(e)]
        p = pm[1] if e.src == hub_key else pm[2]
        coords.append(p[0] if horiz else p[1])
    lo, hi = min(coords), max(coords)
    start, step, limit = _trunk_range(blocks, hub_key, side, group)
    c = start
    for _i in range(MAX_STEPS):
        if (step > 0 and c > limit) or (step < 0 and c < limit):
            break
        if _lane_ok(horiz, c, lo, hi, obstacles, lanes):
            lanes.append((horiz, c, lo, hi))
            return c
        c += step
    return None


def _trunk_path(e, s, hub_side, c, pm):
    _ports, pa, pb, _straight = pm
    hub = s[2]
    hp = pa if e.src == hub else pb
    dp = pb if e.src == hub else pa
    dside = s[1] if e.src == hub else s[0]
    if hub_side in ("top", "bottom"):
        if dside in ("top", "bottom"):
            pts = [(dp[0], c), (hp[0], c)]
        else:
            off = -STUB if dside == "left" else STUB
            pts = [(dp[0] + off, dp[1]), (dp[0] + off, c), (hp[0], c)]
    elif dside in ("left", "right"):
        pts = [(c, dp[1]), (c, hp[1])]
    else:
        off = -STUB if dside == "top" else STUB
        pts = [(dp[0], dp[1] + off), (c, dp[1] + off), (c, hp[1])]
    if e.src == hub:
        pts.reverse()
    return _clean(pts)


def _single_path(s, pa, pb, obstacles, lanes):
    sa, sb = s[0], s[1]
    if sa != OPPOSITE[sb]:
        if sa in ("top", "bottom"):
            return _clean([(pa[0], pb[1])])
        return _clean([(pb[0], pa[1])])
    if sa in ("top", "bottom"):
        lo, hi = sorted((pa[1], pb[1]))
        mid = _g((lo + hi) / 2.0)
        x0, x1 = min(pa[0], pb[0]), max(pa[0], pb[0])
        for k in range(0, 12):
            for c in (mid + GRID * k, mid - GRID * k):
                if lo + STUB <= c <= hi - STUB and _lane_ok(True, c, x0, x1, obstacles, lanes):
                    lanes.append((True, c, x0, x1))
                    return _clean([(pa[0], c), (pb[0], c)])
        return None
    lo, hi = sorted((pa[0], pb[0]))
    mid = _g((lo + hi) / 2.0)
    y0, y1 = min(pa[1], pb[1]), max(pa[1], pb[1])
    for k in range(0, 12):
        for c in (mid + GRID * k, mid - GRID * k):
            if lo + STUB <= c <= hi - STUB and _lane_ok(False, c, y0, y1, obstacles, lanes):
                lanes.append((False, c, y0, y1))
                return _clean([(c, pa[1]), (c, pb[1])])
    return _clean([(mid, pa[1]), (mid, pb[1])])


def route(blocks, edges, obstacles):
    """Assign ports and waypoints; return the edges that need the fallback router."""
    side_map = sides(blocks, edges)
    port_map = ports(blocks, edges, side_map)
    lanes = []
    groups = {}
    for e in edges:
        s = side_map.get(id(e))
        if s is None or id(e) not in port_map or s[2] is None:
            continue
        side = s[0] if s[2] == e.src else s[1]
        groups.setdefault((s[2], side, e.kind), []).append(e)
    trunk = {}
    for key, group in groups.items():
        trunk[key] = _trunk(blocks, key[0], key[1], group, port_map, obstacles, lanes)
    fallback = []
    for e in edges:
        s = side_map.get(id(e))
        pm = port_map.get(id(e))
        if s is None or pm is None:
            e.ports, e.points = None, []
            fallback.append(e)
            continue
        ports_, pa, pb, straight = pm
        if straight:
            pts = []
        elif s[2] is not None:
            hub_side = s[0] if s[2] == e.src else s[1]
            c = trunk[(s[2], hub_side, e.kind)]
            pts = None if c is None else _trunk_path(e, s, hub_side, c, pm)
        else:
            pts = _single_path(s, pa, pb, obstacles, lanes)
        if pts is not None and _valid(pa, pts, pb, obstacles, e.src, e.tgt):
            e.ports, e.points = ports_, pts
        else:
            e.ports, e.points = None, []
            fallback.append(e)
    return fallback
