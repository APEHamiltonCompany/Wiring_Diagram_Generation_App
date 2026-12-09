"""
Tests for editing an existing diagram: the embedded session snapshot, reading a
diagram back, updating a top-down layout and removing units.

Run:  python -m unittest tests.test_diagram_edit -v
"""
import base64
import os
import sys
import tempfile
import unittest
import urllib.parse
import xml.etree.ElementTree as ET
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import review as rv                          # noqa: E402
from app.csv_io import UtilityRow, to_csv_text, write_csv  # noqa: E402
from app.diagram_state import id_remap, read_diagram, restore_snapshot, snapshot  # noqa: E402
from app.drd import DRD                               # noqa: E402
from app.pn_overrides import PNOverrides              # noqa: E402
from app.session import NeedsCsv, Session             # noqa: E402
from app.topdown.generator import generate_topdown    # noqa: E402
from app.topdown.layout_file import (                 # noqa: E402
    LayoutResult, Placement, layout_items, read_layout, write_layout,
)

FIX = os.path.join(ROOT, "tests", "fixtures")
DRD_JSON = os.path.join(ROOT, "data", "drd.json")
SO = os.path.join(FIX, "Sanofi_SO-292921.xlsx")


def new_session():
    return Session(DRD.load(DRD_JSON), "test", overrides=PNOverrides(path=None))


def sanofi_session():
    s = new_session()
    s.load_order(SO)
    s.add_customer("BioTek Epoch 2")
    s.add_pipettor("VANTAGEline", "L14-20")
    s.apply_pairing()
    s.run_analysis()
    return s


def sanofi_model():
    return sanofi_session().result.model


def rich_session():
    s = new_session()
    s.load_order(SO)
    s.add_customer("BioTek Epoch 2")
    s.add_pipettor("VANTAGEline", "L14-20")
    s.apply_pairing()
    s.add_custom({"name": "Custom Pump", "role": "powered", "category": "off_deck",
                  "amperage": 2.0, "power_cable": "C13", "comm_cable": "USB",
                  "width": 120, "height": 60})
    s.move_out(["D37"])
    s.run_analysis()
    s.utilities = {"L3 PC": UtilityRow("L3 PC", "80", "", True, "", "")}
    return s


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


def root_of(path):
    return ET.parse(path).getroot().find("diagram/mxGraphModel/root")


def compress(path, out):
    tree = ET.parse(path)
    d = tree.getroot().find("diagram")
    xml = ET.tostring(d.find("mxGraphModel"), encoding="unicode")
    for child in list(d):
        d.remove(child)
    raw = zlib.compress(urllib.parse.quote(xml).encode("utf-8"), 9)[2:-4]
    d.text = base64.b64encode(raw).decode("ascii")
    tree.write(out, encoding="utf-8", xml_declaration=True)
    return out


def without_stamp(text):
    return [ln for ln in text.splitlines() if not ln.startswith("generated_on,")]


class TestSnapshot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = rich_session()
        cls.data = snapshot(cls.s)
        cls.s2 = new_session()
        cls.warns = restore_snapshot(cls.s2, cls.data)

    def test_state_round_trip(self):
        self.assertEqual([(d.name, d.qty, d.source) for d in self.s2.state.relevant],
                         [(d.name, d.qty, d.source) for d in self.s.state.relevant])
        self.assertEqual([e.key for e in self.s2.state.excluded],
                         [e.key for e in self.s.state.excluded])
        self.assertEqual([p.model for p in self.s2.state.pipettors],
                         [p.model for p in self.s.state.pipettors])
        self.assertEqual(self.s2.state.suppressed, self.s.state.suppressed)
        self.assertEqual(self.s2.state._n, self.s.state._n)

    def test_custom_and_moved_out(self):
        d = next(x for x in self.s2.state.relevant if x.name == "Custom Pump")
        self.assertTrue(d.is_custom)
        self.assertEqual(d.custom["amperage"], 2.0)
        entry = next(e for e in self.s2.state.excluded if e.device is not None)
        self.assertEqual(entry.device.name, "HHS Control Box")

    def test_options_and_utilities(self):
        self.assertEqual(self.s2.options.facility_circuit, self.s.options.facility_circuit)
        self.assertEqual(self.s2.options.manual_circuits, self.s.options.manual_circuits)
        self.assertEqual(sorted(self.s2.utilities), ["L3 PC"])
        self.assertTrue(self.s2.utilities["L3 PC"].estop)

    def test_analysis_matches(self):
        self.s2.run_analysis()
        self.assertEqual(without_stamp(to_csv_text(self.s2.result.model)),
                         without_stamp(to_csv_text(self.s.result.model)))


class TestStandardDiagram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = sanofi_session()
        cls.dir = tempfile.mkdtemp()
        cls.path = os.path.join(cls.dir, "std.drawio")
        cls.s.generate_diagram(cls.path)

    def test_read_back(self):
        imp = read_diagram(self.path)
        self.assertEqual(imp.kind, "standard")
        self.assertIsNotNone(imp.model)
        self.assertIsNotNone(imp.session)
        self.assertEqual([d.id for d in imp.model.devices],
                         [d.id for d in self.s.result.model.devices])

    def test_compressed(self):
        out = compress(self.path, os.path.join(self.dir, "packed.drawio"))
        imp = read_diagram(out)
        self.assertEqual(imp.kind, "standard")
        self.assertIsNotNone(imp.model)
        self.assertIsNotNone(imp.session)

    def test_open_diagram_restores_devices(self):
        s2 = new_session()
        imp = s2.open_diagram(self.path)
        self.assertEqual(imp.kind, "standard")
        self.assertEqual(sorted(d.name for d in s2.state.relevant),
                         sorted(d.name for d in self.s.state.relevant))
        self.assertEqual(s2.edit_source, self.path)
        self.assertEqual(s2.edit_kind, "standard")


class TestTopdownEdit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = sanofi_session()
        cls.dir = tempfile.mkdtemp()
        cls.layout = os.path.join(cls.dir, "layout.drawio")
        cls.s.create_topdown_layout(cls.layout)
        items = layout_items(cls.s.result.model)
        cls.pip = next(it.id for it in items if it.kind == "pipettor")
        cls.devs = [it.id for it in items if it.kind == "device"][:3]
        tree = ET.parse(cls.layout)
        root_el = tree.getroot().find("diagram/mxGraphModel/root")
        move(obj(root_el, cls.pip), 100, 100, 200, 100)
        move(obj(root_el, cls.devs[0]), 400, 100, 200, 100)
        move(obj(root_el, cls.devs[1]), 100, 400, 200, 100)
        move(obj(root_el, cls.devs[2]), 700, 300, 180, 90)
        cls.edited = os.path.join(cls.dir, "edited.drawio")
        tree.write(cls.edited, encoding="utf-8", xml_declaration=True)
        cls.out = os.path.join(cls.dir, "topdown.drawio")
        cls.s.generate_topdown(cls.edited, cls.out)
        cls.s2 = new_session()
        cls.imp = cls.s2.open_diagram(cls.out)
        cls.s2.add_custom({"name": "New Pump", "role": "powered", "category": "off_deck",
                           "amperage": 1.5, "power_cable": "C13", "comm_cable": "",
                           "width": 120, "height": 60})
        cls.s2.run_analysis()
        cls.new_layout = os.path.join(cls.dir, "layout2.drawio")
        cls.path, cls.lib, cls.new_ids = cls.s2.update_topdown_layout(cls.new_layout)
        cls.res = read_layout(cls.new_layout)

    def test_kind(self):
        self.assertEqual(self.imp.kind, "topdown")
        self.assertIsNotNone(self.imp.layout)

    def test_positions_kept(self):
        for pid in (self.pip, self.devs[0], self.devs[1], self.devs[2]):
            self.assertIn(pid, self.res.placements)
        drawn = {el.get("wdb_id"): geom(el) for el in
                 ET.parse(self.out).getroot().find("diagram").iter("object")}
        for pid, size in ((self.devs[0], (200.0, 100.0)), (self.devs[2], (180.0, 90.0))):
            p, g = self.res.placements[pid], drawn[pid]
            self.assertEqual((p.x, p.y), (float(g.get("x")), float(g.get("y"))), pid)
            self.assertEqual((p.w, p.h), size, pid)

    def test_new_device_in_tray(self):
        self.assertIn("New Pump", self.new_ids)
        self.assertNotIn("New Pump", self.res.placements)
        self.assertIn("New Pump", self.res.unplaced)

    def test_no_duplicate_ids(self):
        self.assertEqual(self.res.duplicates, [])
        ids = [el.get("wdb_id") for el in ET.parse(self.new_layout).getroot().iter("object")
               if el.get("wdb_id")]
        self.assertEqual(len(ids), len(set(ids)))

    def test_auto_placed_blocks_kept(self):
        old = {el.get("wdb_id"): geom(el) for el in
               ET.parse(self.out).getroot().find("diagram").iter("object")
               if el.get("wdb_kind") in ("device", "pc", "hub", "circuit", "powerstrip")}
        auto = [k for k in old if k not in (self.pip, *self.devs)]
        self.assertTrue(auto)
        for k in auto:
            self.assertIn(k, self.res.placements, k)
            p, g = self.res.placements[k], old[k]
            self.assertEqual((p.x, p.y), (float(g.get("x")), float(g.get("y"))), k)
        self.assertEqual([i for i in self.new_ids if i in old], [])

    def test_regenerated_keeps_connections(self):
        def lines(path):
            out = set()
            for d in ET.parse(path).getroot().findall("diagram"):
                ids = {el.get("id"): el.get("wdb_id") for el in d.iter("object")}
                out |= {(d.get("id"), ids.get(c.get("source")), ids.get(c.get("target")))
                        for c in d.iter("mxCell") if c.get("edge") == "1" and c.get("source")}
            return out
        out2 = os.path.join(self.dir, "topdown2.drawio")
        self.s2.generate_topdown(self.new_layout, out2)
        before, after = lines(self.out), lines(out2)
        self.assertTrue(before)
        comm = {e for e in before if e[0] == "wdb-communications"}
        self.assertEqual(comm - after, set())
        fed = {b for p, _a, b in before if p == "wdb-utilities"}
        self.assertEqual(fed - {b for p, _a, b in after if p == "wdb-utilities"}, set())
        self.assertTrue(any("New Pump" in (a, b) for _p, a, b in after - before))


class TestIdRemap(unittest.TestCase):
    def test_second_unit(self):
        self.assertEqual(id_remap(["X"], ["X #1", "X #2"]), {"X": "X #1"})

    def test_keeps_order_within_base(self):
        self.assertEqual(id_remap(["A #1", "A #2", "B"], ["A #1", "A #2", "A #3", "B"]),
                         {"A #1": "A #1", "A #2": "A #2", "B": "B"})

    def test_dropped_base(self):
        self.assertEqual(id_remap(["Gone"], ["Kept"]), {})


class TestLegacyDiagram(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = sanofi_session()
        cls.dir = tempfile.mkdtemp()
        cls.path = os.path.join(cls.dir, "legacy.drawio")
        cls.s.generate_diagram(cls.path)
        tree = ET.parse(cls.path)
        root_el = tree.getroot().find("diagram/mxGraphModel/root")
        for el in list(root_el):
            if el.get("id") == "0":
                root_el.remove(el)
        root_el.insert(0, ET.Element("mxCell", {"id": "0"}))
        tree.write(cls.path, encoding="utf-8", xml_declaration=True)
        cls.csv = os.path.join(cls.dir, "legacy_power_distribution.csv")
        write_csv(cls.s.result.model, cls.csv)

    def test_sidecar_csv(self):
        s2 = new_session()
        imp = s2.open_diagram(self.path)
        self.assertEqual(imp.kind, "standard")
        self.assertEqual([d.id for d in s2.result.model.devices],
                         [d.id for d in self.s.result.model.devices])
        self.assertEqual(len(s2.result.model.circuits), len(self.s.result.model.circuits))

    def test_missing_csv(self):
        empty = tempfile.mkdtemp()
        path = os.path.join(empty, "legacy.drawio")
        with open(self.path, "rb") as src, open(path, "wb") as dst:
            dst.write(src.read())
        with self.assertRaises(NeedsCsv) as ctx:
            new_session().open_diagram(path)
        self.assertEqual(ctx.exception.folder, empty)


class TestRemoveUnits(unittest.TestCase):
    def test_quantity_reduced(self):
        s = sanofi_session()
        msgs = s.remove_units(["Hamilton Heater Shaker #1"])
        d = next(x for x in s.state.relevant if x.name == "Hamilton Heater Shaker")
        self.assertEqual(d.qty, 3)
        entry = next(e for e in s.state.excluded
                     if e.reason == rv.REASON_REMOVED_ANALYSIS)
        self.assertEqual(entry.device.qty, 1)
        self.assertTrue(msgs)

    def test_not_readded_by_pairing(self):
        s = sanofi_session()
        s.remove_units(["Hamilton [MPE] Deck Module"])
        self.assertIn("Hamilton [MPE] Deck Module", s.state.suppressed)
        s.apply_pairing()
        s.run_analysis()
        self.assertNotIn("Hamilton [MPE] Deck Module", [d.name for d in s.state.relevant])

    def test_pipettor_removed(self):
        s = sanofi_session()
        s.remove_units(["VANTAGE"])
        self.assertEqual(s.state.pipettors, [])
        self.assertNotIn("VANTAGE", [d.id for d in s.result.model.devices])

    def test_engine_unit_refused(self):
        s = sanofi_session()
        engine = [u for u in s.result.units
                  if u.source in ("Added by hub check", "No PC on order")]
        if not engine:
            self.skipTest("the fixture has no analysis-added PC or hub")
        msgs = s.remove_units([engine[0].id])
        self.assertIn("cannot be removed", msgs[0])
        self.assertIn(engine[0].id, [d.id for d in s.result.model.devices])

    def test_survives_snapshot(self):
        s = sanofi_session()
        s.remove_units(["Hamilton Heater Shaker #1", "Hamilton [MPE] Deck Module"])
        data = snapshot(s)
        s2 = new_session()
        restore_snapshot(s2, data)
        s2.run_analysis()
        self.assertEqual([d.id for d in s2.result.model.devices],
                         [d.id for d in s.result.model.devices])


class TestStalePlacement(unittest.TestCase):
    def test_generator_skips_unknown_device(self):
        model = sanofi_model()
        layout = LayoutResult()
        layout.placements["Ghost Device"] = Placement(
            "Ghost Device", "device", "Ghost", "rounded=0;", 100, 100, 120, 60, 0.0)
        layout.placements["Input Air 80"] = Placement(
            "Input Air 80", "air", "Input Air 80", "ellipse;", 400, 100, 120, 80, 0.0)
        xml, _warns = generate_topdown(model, layout, {})
        self.assertNotIn("Ghost Device", xml)
        self.assertIn("Input Air 80", xml)


class TestLayoutWriteExisting(unittest.TestCase):
    def test_default_unchanged(self):
        model = sanofi_model()
        path = write_layout(model, os.path.join(tempfile.mkdtemp(), "layout.drawio"))
        res = read_layout(path)
        self.assertEqual(res.footprint, (0.0, 0.0, 1600.0, 1000.0))
        self.assertEqual(res.placements, {})


if __name__ == "__main__":
    unittest.main()
