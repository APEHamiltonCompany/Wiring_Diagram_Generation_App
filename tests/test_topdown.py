"""
Tests for the top-down layout: the UTILITIES CSV section, the layout file and the
draw.io shape library.

Run:  python -m unittest tests.test_topdown -v
"""
import base64
import copy
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app.session import Session                     # noqa: E402
from app.pn_overrides import PNOverrides            # noqa: E402
from app.csv_io import (                            # noqa: E402
    ConnectionRow, UtilityRow, read_csv_text, to_csv_text,
)
from app.drd import DRD                             # noqa: E402
from app.router import Rect                         # noqa: E402
from app.topdown import connect                     # noqa: E402
from app.topdown.layout_file import (               # noqa: E402
    LayoutResult, layout_items, read_layout, write_layout, write_library,
)
from app.topdown.generator import (                 # noqa: E402
    COMM_KINDS, COMM_ORDER, Block, Edge, TopDownGenerator, _Page, generate_topdown,
)
from app.topdown.utilities import default_utilities  # noqa: E402

FIX = os.path.join(ROOT, "tests", "fixtures")
DRD_JSON = os.path.join(ROOT, "data", "drd.json")


def new_session():
    return Session(DRD.load(DRD_JSON), "test", overrides=PNOverrides(path=None))


def sanofi_model():
    s = new_session()
    s.load_order(os.path.join(FIX, "Sanofi_SO-292921.xlsx"))
    s.add_customer("BioTek Epoch 2")
    s.add_pipettor("VANTAGEline", "L14-20")
    s.apply_pairing()
    s.run_analysis()
    return s.result.model


def obj(root_el, wdb_id):
    for el in root_el:
        if el.get("wdb_id") == wdb_id:
            return el
    raise KeyError(wdb_id)


def geom(el):
    return el.find("mxCell/mxGeometry")


def move(el, x, y, w=None, h=None):
    g = geom(el)
    g.set("x", str(x))
    g.set("y", str(y))
    if w is not None:
        g.set("width", str(w))
    if h is not None:
        g.set("height", str(h))


def rotate(el, deg):
    cell = el.find("mxCell")
    cell.set("style", cell.get("style") + f"rotation={deg};")


def vertex(cid, label, x, y, w, h, parent="1"):
    el = ET.Element("mxCell", {"id": cid, "value": label, "style": "rounded=0;",
                               "vertex": "1", "parent": parent})
    ET.SubElement(el, "mxGeometry", {"x": str(x), "y": str(y), "width": str(w),
                                     "height": str(h), "as": "geometry"})
    return el


def usb_edges(pairs):
    return [Edge(a, b, "#007CF7", "", "usb") for a, b in pairs]


def world(block, ex, ey):
    return (block.x + ex * block.w, block.y + ey * block.h)


def crosses(p, q, rect):
    x0, x1 = min(p[0], q[0]), max(p[0], q[0])
    y0, y1 = min(p[1], q[1]), max(p[1], q[1])
    return not (x1 <= rect.x or rect.x2 <= x0 or y1 <= rect.y or rect.y2 <= y0)


class TestUtilitiesCsv(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()

    def test_roundtrip(self):
        m = copy.deepcopy(self.model)
        m.utilities = [UtilityRow(device_id=d.id, air_psi="80", water="DI water",
                                  estop=True, gases="N2; CO2", notes="checked")
                       for d in m.devices[:2]]
        text = to_csv_text(m)
        self.assertIn("# [UTILITIES]", text)
        back = read_csv_text(text)
        self.assertEqual(len(back.utilities), 2)
        u = back.utilities[0]
        self.assertEqual((u.device_id, u.air_psi, u.water, u.estop, u.gases, u.notes),
                         (m.devices[0].id, "80", "DI water", True, "N2; CO2", "checked"))
        self.assertFalse(back.utilities[1].estop is None)

    def test_no_section_reads_empty(self):
        text = to_csv_text(copy.deepcopy(self.model))
        self.assertNotIn("# [UTILITIES]", text)
        self.assertEqual(read_csv_text(text).utilities, [])


class TestLayoutItems(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()
        cls.items = layout_items(cls.model)

    def test_every_device_once(self):
        ids = [it.id for it in self.items]
        for d in self.model.devices:
            if d.category == "on_deck":
                continue
            self.assertEqual(ids.count(d.id), 1, d.id)

    def test_infrastructure_and_generics(self):
        ids = {it.id for it in self.items}
        for i in ("Input Air", "Water Supply", "E-STOP Button",
                  "Bench", "Wall", "Label", "External PC stub"):
            self.assertIn(i, ids)
        for c in self.model.circuits:
            self.assertIn(f"Circuit {c.circuit}", ids)

    def test_sizes_on_grid(self):
        for it in self.items:
            self.assertEqual(it.w % 10, 0, it.id)
            self.assertEqual(it.h % 10, 0, it.id)


class TestLayoutRoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()
        cls.util = default_utilities(cls.model)
        cls.path = write_layout(cls.model, os.path.join(tempfile.mkdtemp(), "layout.drawio"),
                                cls.util)
        cls.res = read_layout(cls.path)

    def test_nothing_placed(self):
        self.assertEqual(self.res.placements, {})
        want = [it.id for it in layout_items(self.model) if it.kind != "generic"]
        self.assertEqual(sorted(self.res.unplaced), sorted(want))

    def test_model_reloads(self):
        self.assertIsNotNone(self.res.model)
        self.assertEqual([d.id for d in self.res.model.devices],
                         [d.id for d in self.model.devices])
        self.assertEqual(len(self.res.model.utilities), len(self.util))
        self.assertTrue(any(u.estop for u in self.res.model.utilities))

    def test_footprint(self):
        self.assertEqual(self.res.footprint, (0.0, 0.0, 1600.0, 1000.0))


class TestUserEdit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()
        cls.path = write_layout(cls.model, os.path.join(tempfile.mkdtemp(), "layout.drawio"))
        cls.ids = [it.id for it in layout_items(cls.model) if it.kind != "generic"][:3]
        tree = ET.parse(cls.path)
        root_el = tree.getroot().find("diagram/mxGraphModel/root")
        move(obj(root_el, cls.ids[0]), 100, 100, 200, 100)
        rotate(obj(root_el, cls.ids[0]), 90)
        move(obj(root_el, cls.ids[1]), 400, 200)
        move(obj(root_el, cls.ids[2]), 700, 300, 180, 90)
        dup = copy.deepcopy(obj(root_el, cls.ids[2]))
        dup.set("id", "dup1")
        move(dup, 900, 300)
        root_el.append(dup)
        root_el.append(vertex("bench1", "Bench", 200, 600, 400, 120))
        edge = ET.Element("mxCell", {"id": "e1", "style": "endArrow=none;", "edge": "1",
                                     "parent": "1", "source": cls.ids[1],
                                     "target": cls.ids[2]})
        ET.SubElement(edge, "mxGeometry", {"relative": "1", "as": "geometry"})
        root_el.append(edge)
        fp = obj(root_el, "__footprint__")
        geom(fp).set("width", "1800")
        geom(fp).set("height", "1200")
        cls.out = os.path.join(tempfile.mkdtemp(), "edited.drawio")
        tree.write(cls.out, encoding="utf-8", xml_declaration=True)
        cls.res = read_layout(cls.out)

    def test_placed_geometry(self):
        p = self.res.placements[self.ids[0]]
        self.assertEqual((p.x, p.y, p.w, p.h, p.rotation), (100.0, 100.0, 200.0, 100.0, 90.0))
        q = self.res.placements[self.ids[1]]
        self.assertEqual((q.x, q.y), (400.0, 200.0))
        r = self.res.placements[self.ids[2]]
        self.assertEqual((r.x, r.y, r.w, r.h), (700.0, 300.0, 180.0, 90.0))

    def test_bbox_swaps_around_centre(self):
        x, y, w, h = self.res.placements[self.ids[0]].bbox()
        self.assertAlmostEqual(x, 150.0)
        self.assertAlmostEqual(y, 50.0)
        self.assertAlmostEqual(w, 100.0)
        self.assertAlmostEqual(h, 200.0)

    def test_duplicate_background_and_edges(self):
        self.assertEqual(self.res.duplicates, [self.ids[2]])
        self.assertEqual([b.label for b in self.res.background], ["Bench"])
        self.assertEqual(self.res.unknown_edges, 1)

    def test_footprint_resized(self):
        self.assertEqual(self.res.footprint, (0.0, 0.0, 1800.0, 1200.0))


class TestCompressedDiagram(unittest.TestCase):
    def test_same_result(self):
        model = sanofi_model()
        path = write_layout(model, os.path.join(tempfile.mkdtemp(), "layout.drawio"))
        plain = read_layout(path)
        tree = ET.parse(path)
        d = tree.getroot().find("diagram")
        xml = ET.tostring(d.find("mxGraphModel"), encoding="unicode")
        for child in list(d):
            d.remove(child)
        raw = zlib.compress(urllib.parse.quote(xml).encode("utf-8"), 9)[2:-4]
        d.text = base64.b64encode(raw).decode("ascii")
        out = os.path.join(tempfile.mkdtemp(), "packed.drawio")
        tree.write(out, encoding="utf-8", xml_declaration=True)
        packed = read_layout(out)
        self.assertEqual(packed.unplaced, plain.unplaced)
        self.assertEqual(packed.footprint, plain.footprint)
        self.assertEqual([d.id for d in packed.model.devices],
                         [d.id for d in plain.model.devices])


class TestGroupedCell(unittest.TestCase):
    def test_absolute_position(self):
        model = sanofi_model()
        path = write_layout(model, os.path.join(tempfile.mkdtemp(), "layout.drawio"))
        dev = [it.id for it in layout_items(model) if it.kind != "generic"][0]
        tree = ET.parse(path)
        root_el = tree.getroot().find("diagram/mxGraphModel/root")
        root_el.append(vertex("grp1", "", 100, 200, 500, 500))
        el = obj(root_el, dev)
        el.find("mxCell").set("parent", "grp1")
        move(el, 30, 40)
        out = os.path.join(tempfile.mkdtemp(), "grouped.drawio")
        tree.write(out, encoding="utf-8", xml_declaration=True)
        p = read_layout(out).placements[dev]
        self.assertEqual((p.x, p.y), (130.0, 240.0))


class TestLibrary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()
        cls.path = write_library(cls.model, os.path.join(tempfile.mkdtemp(), "lib.xml"))
        cls.entries = json.loads(ET.parse(cls.path).getroot().text)

    def test_entries(self):
        self.assertTrue(self.entries)
        for e in self.entries:
            self.assertIn("w", e)
            self.assertIn("h", e)
            self.assertTrue(e["title"])
            self.assertIn("wdb_id", e["xml"])
            ET.fromstring(e["xml"])

    def test_every_order_device_in_library(self):
        blob = "".join(e["xml"] for e in self.entries)
        for it in layout_items(self.model):
            if it.section == "Order devices":
                self.assertIn(f'wdb_id="{it.id}"', blob, it.id)


class TestGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()
        cls.util = default_utilities(cls.model)
        for r in cls.util.values():
            r.air_psi, r.water, r.estop, r.gases = "", "", False, ""
        items = layout_items(cls.model)
        devs = [it.id for it in items if it.kind == "device" and it.id in cls.util]
        cls.placed_ids = devs[:4]
        cls.util[cls.placed_ids[0]].air_psi = "80"
        cls.util[cls.placed_ids[1]].air_psi = "90"
        cls.util[cls.placed_ids[2]].estop = True
        cls.util[cls.placed_ids[3]].water = "DI water"
        path = write_layout(cls.model, os.path.join(tempfile.mkdtemp(), "layout.drawio"),
                            cls.util)
        tree = ET.parse(path)
        root_el = tree.getroot().find("diagram/mxGraphModel/root")
        move(obj(root_el, cls.placed_ids[0]), 100, 100, 200, 100)
        rotate(obj(root_el, cls.placed_ids[0]), 90)
        move(obj(root_el, cls.placed_ids[1]), 400, 100, 200, 100)
        move(obj(root_el, cls.placed_ids[2]), 100, 400, 200, 100)
        move(obj(root_el, cls.placed_ids[3]), 700, 300, 180, 90)
        cls.edited = os.path.join(tempfile.mkdtemp(), "edited.drawio")
        tree.write(cls.edited, encoding="utf-8", xml_declaration=True)
        cls.layout = read_layout(cls.edited)
        cls.xml, cls.warnings = generate_topdown(cls.model, cls.layout, cls.util)
        cls.pages = {d.get("name"): d for d in ET.fromstring(cls.xml).findall("diagram")}

    def page(self, suffix):
        return next(d for n, d in self.pages.items() if n.endswith(suffix))

    @staticmethod
    def edges(page, color):
        return [e for e in page.iter("mxCell")
                if e.get("edge") == "1" and e.get("source") and e.get("target")
                and f"strokeColor={color};" in (e.get("style") or "")]

    def test_two_pages(self):
        self.assertEqual(len(self.pages), 2)
        names = sorted(self.pages)
        self.assertTrue(names[0].endswith("_COMMUNICATIONS"), names)
        self.assertTrue(names[1].endswith("_UTILITIES"), names)

    def test_every_device_once_per_page(self):
        for name, page in self.pages.items():
            ids = [el.get("wdb_id") for el in page.iter("object")]
            for d in self.model.devices:
                if d.category == "on_deck":
                    continue
                self.assertEqual(ids.count(d.id), 1, f"{name}: {d.id}")

    def test_placed_geometry_and_rotation(self):
        for page in self.pages.values():
            blocks = {el.get("wdb_id"): el for el in page.iter("object")}
            el = blocks[self.placed_ids[0]]
            g = geom(el)
            self.assertEqual((g.get("x"), g.get("y"), g.get("width"), g.get("height")),
                             ("100", "100", "200", "100"))
            self.assertIn("rotation=90", el.find("mxCell").get("style"))
            g = geom(blocks[self.placed_ids[3]])
            self.assertEqual((g.get("x"), g.get("y"), g.get("width"), g.get("height")),
                             ("700", "300", "180", "90"))

    def test_power_edges(self):
        page = self.page("_UTILITIES")
        ids = {el.get("wdb_id") for el in page.iter("object")}
        want = sum(1 for c in self.model.connections
                   if c.type == "power" and c.source in ids and c.target in ids
                   and c.source != c.target)
        self.assertEqual(len(self.edges(page, "#000000")), want)

    def test_air_clouds_and_edges(self):
        page = self.page("_UTILITIES")
        ids = {el.get("wdb_id") for el in page.iter("object")}
        self.assertIn("Input Air 80", ids)
        self.assertIn("Input Air 90", ids)
        self.assertEqual(len(self.edges(page, "#007CF7")), 2)

    def test_estop_edges(self):
        page = self.page("_COMMUNICATIONS")
        blocks = {el.get("wdb_id"): el.get("id") for el in page.iter("object")}
        self.assertIn("E-STOP Button", blocks)
        estop = self.edges(page, "#6600CC")
        self.assertTrue(estop)
        ends = {(e.get("source"), e.get("target")) for e in estop}
        self.assertTrue(any(blocks[self.placed_ids[2]] in pair for pair in ends), ends)

    def test_no_overlapping_blocks(self):
        for name, page in self.pages.items():
            rects = []
            for el in page.iter("object"):
                g = geom(el)
                rects.append((el.get("wdb_id"), float(g.get("x")), float(g.get("y")),
                              float(g.get("width")), float(g.get("height"))))
            for i, a in enumerate(rects):
                for b in rects[i + 1:]:
                    self.assertFalse(
                        a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
                        and a[2] < b[2] + b[4] and b[2] < a[2] + a[4],
                        f"{name}: {a[0]} overlaps {b[0]}")

    def test_pipettor_detailed_block(self):
        pip = next(d.id for d in self.model.devices if d.category == "pipettor")
        for name, page in self.pages.items():
            body = next(el for el in page.iter("object") if el.get("wdb_id") == pip)
            self.assertEqual(body.get("label"), "", name)
            kids = [c.get("value") for c in page.iter("mxCell") if c.get("parent") == body.get("id")]
            for want in ("Periphery Box", "External", "RJ45", "USB B"):
                self.assertIn(want, kids, f"{name}: {want}")

    def test_include_reference(self):
        xml, _warns = generate_topdown(self.model, self.layout, self.util,
                                       include_reference=True)
        pages = ET.fromstring(xml).findall("diagram")
        self.assertEqual(len(pages), 3)
        self.assertEqual(pages[2].get("name"), "Standard diagram")


class TestSessionTopdown(unittest.TestCase):
    def test_create_and_generate_without_edits(self):
        s = new_session()
        s.load_order(os.path.join(FIX, "Sanofi_SO-292921.xlsx"))
        s.add_customer("BioTek Epoch 2")
        s.add_pipettor("VANTAGEline", "L14-20")
        s.apply_pairing()
        s.run_analysis()
        d = tempfile.mkdtemp()
        path, lib = s.create_topdown_layout(os.path.join(d, "layout.drawio"))
        self.assertTrue(os.path.exists(path))
        self.assertTrue(os.path.exists(lib))
        out = os.path.join(d, "topdown.drawio")
        warns = s.generate_topdown(path, out)
        self.assertIsInstance(warns, list)
        self.assertGreater(os.path.getsize(out), 1000)
        self.assertEqual(len(ET.parse(out).getroot().findall("diagram")), 2)


class TestEdgeStyles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        TestGenerator.setUpClass()
        cls.pages = TestGenerator.pages

    def page(self, suffix):
        return next(d for n, d in self.pages.items() if n.endswith(suffix))

    def test_power_jump_and_rounding(self):
        power = TestGenerator.edges(self.page("_UTILITIES"), "#000000")
        self.assertTrue(power)
        for e in power:
            self.assertIn("jumpStyle=arc;", e.get("style"))
            self.assertIn("rounded=1;", e.get("style"))

    def test_estop_has_no_jump(self):
        estop = TestGenerator.edges(self.page("_COMMUNICATIONS"), "#6600CC")
        self.assertTrue(estop)
        for e in estop:
            self.assertNotIn("jumpStyle", e.get("style"))

    def test_serial_and_ethernet_gap(self):
        page = self.page("_COMMUNICATIONS")
        for color in ("#FF4AE7", "#009900"):
            for e in TestGenerator.edges(page, color):
                self.assertIn("jumpStyle=gap;", e.get("style"))


class TestConnect(unittest.TestCase):
    def test_hub_trunk(self):
        blocks = {"HUB": Block("HUB", "HUB", "", 0, 0, 200, 60, 0.0, "hub")}
        for i, x in enumerate((0, 150, 300)):
            blocks[f"D{i}"] = Block(f"D{i}", f"D{i}", "", x, 300, 100, 60, 0.0, "device")
        edges = usb_edges([(f"D{i}", "HUB") for i in range(3)])
        obstacles = [(k, Rect(*b.rect())) for k, b in blocks.items()]
        self.assertEqual(connect.route(blocks, edges, obstacles), [])
        hub_ends = []
        for e in edges:
            self.assertIsNotNone(e.ports)
            self.assertAlmostEqual(e.ports[3], 1.0)
            hub_ends.append(e.ports[2])
        self.assertEqual(sorted(round(v, 3) for v in hub_ends), [0.25, 0.5, 0.75])
        trunk = {p[1] for e in edges for p in e.points}
        self.assertEqual(len(trunk), 1)
        y = trunk.pop()
        self.assertGreater(y, 60)
        self.assertLess(y, 300)
        for e in edges:
            a, b = blocks[e.src], blocks[e.tgt]
            poly = ([world(a, e.ports[0], e.ports[1])] + list(e.points)
                    + [world(b, e.ports[2], e.ports[3])])
            for p, q in zip(poly, poly[1:]):
                for key, r in obstacles:
                    self.assertFalse(crosses(p, q, r), f"{e.src} {p} {q} {key}")

    def test_straight_pair(self):
        blocks = {"A": Block("A", "A", "", 0, 0, 100, 60, 0.0, "device"),
                  "B": Block("B", "B", "", 0, 200, 100, 60, 0.0, "device")}
        edges = usb_edges([("A", "B")])
        obstacles = [(k, Rect(*b.rect())) for k, b in blocks.items()]
        self.assertEqual(connect.route(blocks, edges, obstacles), [])
        e = edges[0]
        self.assertEqual(e.points, [])
        self.assertEqual(world(blocks["A"], e.ports[0], e.ports[1])[0], 50.0)
        self.assertEqual(world(blocks["B"], e.ports[2], e.ports[3])[0], 50.0)

    def test_rotation_90_port(self):
        b = Block("R", "R", "", 0, 0, 100, 40, 90.0, "device")
        x, y, w, h = b.rect()
        self.assertEqual(connect.local_port(b, (x + w / 2.0, y + h)), (1.0, 0.5))
        self.assertEqual(connect.local_port(b, (x + w / 4.0, y + h)), (1.0, 0.75))

    def test_z_route(self):
        blocks = {"A": Block("A", "A", "", 0, 0, 100, 60, 0.0, "device"),
                  "B": Block("B", "B", "", 200, 300, 100, 60, 0.0, "device")}
        edges = usb_edges([("A", "B")])
        obstacles = [(k, Rect(*b.rect())) for k, b in blocks.items()]
        self.assertEqual(connect.route(blocks, edges, obstacles), [])
        e = edges[0]
        self.assertEqual(len(e.points), 2)
        self.assertEqual(e.points[0][1], e.points[1][1])
        self.assertGreater(e.points[0][1], 60)
        self.assertLess(e.points[0][1], 300)


class TestNudge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()

    def page(self, blocks, edges):
        gen = TopDownGenerator(self.model, LayoutResult())
        p = _Page("COMMUNICATIONS", COMM_KINDS, COMM_ORDER)
        p.blocks = blocks
        p.edges = edges
        gen._nudge(p)
        return p, gen

    def test_offset_30_aligned(self):
        blocks = {"A": Block("A", "A", "", 0, 0, 100, 60, 0.0, "device"),
                  "B": Block("B", "B", "", 30, 200, 100, 60, 0.0, "device")}
        p, gen = self.page(blocks, usb_edges([("A", "B")]))
        self.assertEqual((p.blocks["A"].x, p.blocks["B"].x), (30.0, 30.0))
        self.assertEqual(len(gen.nudged), 1)

    def test_offset_60_untouched(self):
        blocks = {"A": Block("A", "A", "", 0, 0, 100, 60, 0.0, "device"),
                  "B": Block("B", "B", "", 60, 200, 100, 60, 0.0, "device")}
        p, gen = self.page(blocks, usb_edges([("A", "B")]))
        self.assertEqual((p.blocks["A"].x, p.blocks["B"].x), (0.0, 60.0))
        self.assertEqual(gen.nudged, [])

    def test_pipettor_never_moves(self):
        blocks = {"P": Block("P", "P", "", 0, 0, 50, 40, 0.0, "pipettor"),
                  "B": Block("B", "B", "", 30, 200, 100, 60, 0.0, "device")}
        p, gen = self.page(blocks, usb_edges([("P", "B")]))
        self.assertEqual(p.blocks["P"].x, 0.0)
        self.assertEqual(gen.nudged, [])

    def test_no_overlap_created(self):
        blocks = {"A": Block("A", "A", "", 0, 0, 100, 60, 0.0, "device"),
                  "B": Block("B", "B", "", 30, 200, 100, 60, 0.0, "device"),
                  "C": Block("C", "C", "", 35, 0, 100, 60, 0.0, "device")}
        p, gen = self.page(blocks, usb_edges([("A", "B")]))
        self.assertEqual(p.blocks["A"].x, 0.0)
        self.assertEqual(gen.nudged, [])


class TestCircuitPlacement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = copy.deepcopy(sanofi_model())
        cls.circuit = cls.model.circuits[0]
        cls.circuit.power_strip = "Yes"
        key = f"Circuit {cls.circuit.circuit}"
        strip = f"Power Strip {cls.circuit.circuit}"
        for c in cls.model.connections:
            if c.type == "power" and c.target == key:
                c.target = strip
        if not any(c.source == strip and c.target == key for c in cls.model.connections):
            cls.model.connections.append(ConnectionRow(source=strip, target=key, type="power"))
        cls.util = default_utilities(cls.model)
        for r in cls.util.values():
            r.air_psi, r.water, r.estop, r.gases = "", "", False, ""
        cls.xml, cls.warnings = generate_topdown(cls.model, LayoutResult(), cls.util)
        cls.page = next(d for d in ET.fromstring(cls.xml).findall("diagram")
                        if d.get("name").endswith("_UTILITIES"))

    def test_circuit_next_to_strip(self):
        blocks = {el.get("wdb_id"): geom(el) for el in self.page.iter("object")}
        c = self.circuit
        cg = blocks[f"Circuit {c.circuit}"]
        sg = blocks[f"Power Strip {c.circuit}"]
        cx, cy, cw, ch = (float(cg.get(k)) for k in ("x", "y", "width", "height"))
        sx, sy, sw, sh = (float(sg.get(k)) for k in ("x", "y", "width", "height"))
        gap = max(sx - (cx + cw), cx - (sx + sw), sy - (cy + ch), cy - (sy + sh))
        self.assertLessEqual(gap, 40)


class TestWaterAndEstop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sanofi_model()
        cls.util = default_utilities(cls.model)
        for r in cls.util.values():
            r.air_psi, r.water, r.estop, r.gases = "", "", False, ""
        cls.dev = next(it.id for it in layout_items(cls.model)
                       if it.kind == "device" and it.id in cls.util)
        cls.util[cls.dev].water = "DI water; waste"
        cls.xml, cls.warnings = generate_topdown(cls.model, LayoutResult(), cls.util)
        cls.pages = {d.get("name"): d for d in ET.fromstring(cls.xml).findall("diagram")}

    def page(self, suffix):
        return next(d for n, d in self.pages.items() if n.endswith(suffix))

    def test_water_legend(self):
        page = self.page("_UTILITIES")
        values = [c.get("value") for c in page.iter("mxCell")]
        self.assertIn("<b>Liquid</b>", values)
        styles = [c.get("style") or "" for c in page.iter("mxCell")]
        self.assertTrue(any("strokeColor=#009900;" in s for s in styles))

    def test_waste_bottle(self):
        page = self.page("_UTILITIES")
        ids = {el.get("wdb_id"): el.get("id") for el in page.iter("object")}
        key = f"Waste Bottle {self.dev}"
        self.assertIn(key, ids)
        ends = [(e.get("source"), e.get("target")) for e in page.iter("mxCell")
                if e.get("edge") == "1"]
        self.assertIn((ids[self.dev], ids[key]), ends)

    def test_estop_button_per_pipettor(self):
        page = self.page("_COMMUNICATIONS")
        ids = [el.get("wdb_id") for el in page.iter("object")]
        buttons = [i for i in ids if i == "E-STOP Button" or i.startswith("E-STOP Button ")]
        pips = [d.id for d in self.model.devices if d.category == "pipettor"]
        self.assertEqual(len(buttons), len(pips))
        self.assertIn("E-STOP Button", buttons)


class TestCompact(unittest.TestCase):
    def test_squeeze(self):
        shift = TopDownGenerator._squeeze([(0, 100), (50, 150), (500, 600), (620, 700)], 60)
        self.assertEqual((shift(0), shift(50), shift(500), shift(620)), (0, 0, 290, 290))

    @staticmethod
    def extent(xml, page_id):
        d = next(x for x in ET.fromstring(xml).findall("diagram") if x.get("id") == page_id)
        boxes = []
        for el in d.iter("object"):
            if el.get("wdb_kind") in ("device", "pipettor", "pc", "hub", "circuit",
                                      "powerstrip"):
                g = geom(el)
                boxes.append((float(g.get("x")), float(g.get("y")),
                              float(g.get("width")), float(g.get("height")), el.get("wdb_id")))
        return boxes

    def test_spread_layout_is_closed_up(self):
        model = sanofi_model()
        util = default_utilities(model)
        path = write_layout(model, os.path.join(tempfile.mkdtemp(), "layout.drawio"), util)
        devs = [it.id for it in layout_items(model) if it.kind == "device"][:3]
        tree = ET.parse(path)
        root_el = tree.getroot().find("diagram/mxGraphModel/root")
        move(obj(root_el, devs[0]), 100, 100, 120, 60)
        move(obj(root_el, devs[1]), 1300, 100, 120, 60)
        move(obj(root_el, devs[2]), 100, 900, 120, 60)
        edited = os.path.join(tempfile.mkdtemp(), "edited.drawio")
        tree.write(edited, encoding="utf-8", xml_declaration=True)
        loose, _w = generate_topdown(model, read_layout(edited), util, compact=False)
        lay = read_layout(edited)
        tight, warns = generate_topdown(model, lay, util, compact=True)
        for page in ("wdb-utilities", "wdb-communications"):
            a = {b[4]: b for b in self.extent(loose, page)}
            b = {x[4]: x for x in self.extent(tight, page)}
            self.assertLess(b[devs[1]][0] - b[devs[0]][0], a[devs[1]][0] - a[devs[0]][0])
            self.assertLess(b[devs[2]][1] - b[devs[0]][1], a[devs[2]][1] - a[devs[0]][1])
            self.assertLess(b[devs[0]][0], b[devs[1]][0])
            self.assertLess(b[devs[0]][1], b[devs[2]][1])
            boxes = list(b.values())
            for i, p in enumerate(boxes):
                for q in boxes[i + 1:]:
                    self.assertFalse(p[0] < q[0] + q[2] and q[0] < p[0] + p[2]
                                     and p[1] < q[1] + q[3] and q[1] < p[1] + p[3],
                                     f"{p[4]} overlaps {q[4]}")
        u = {x[4]: x for x in self.extent(tight, "wdb-utilities")}
        c = {x[4]: x for x in self.extent(tight, "wdb-communications")}
        for k in devs:
            self.assertEqual(u[k][:2], c[k][:2], k)
        self.assertEqual((lay.placements[devs[1]].x, lay.placements[devs[1]].y), u[devs[1]][:2])
        self.assertFalse([w for w in warns if "could not be routed" in w])


if __name__ == "__main__":
    unittest.main()
