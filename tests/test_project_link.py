"""
Tests for the project store link (app/project_link.py) and the CLI arguments.

The store itself (app/project_context.py) is copied verbatim from
PartsListHelper, so these tests also compare the so_cpr.json shape with what
PartsListHelper's check_runner.run_check writes.

Run:  python -m unittest tests.test_project_link -v
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import docx                                                  # noqa: E402
import openpyxl                                              # noqa: E402

from app.drd import DRD                                      # noqa: E402
from app.pn_overrides import PNOverrides                     # noqa: E402
from app.session import Session                              # noqa: E402
from app import project_context as pc                        # noqa: E402
from app import project_link                                 # noqa: E402

DRD_JSON = os.path.join(ROOT, "data", "drd.json")
PARTSLISTHELPER = r"C:\repos\PartsListHelper"

CPR_HEADERS = ["Quantity", "Part Name", "SharePoint", "SK Part #", "Unit Price"]
CPR_ROWS = [
    ["2", "Bracket", "APE-100", "SK-100", "10.5"],
    ["1", "Clamp", "APE-200", "SK-200", "4.25"],
]
SO_HEADERS = ["Product number", "Product name", "Quantity", "Unit price"]
SO_ROWS = [
    ["SK-100", "Bracket", 2, 10.5],
    ["SK-200", "Clamp", 1, 4.25],
]


def _make_cpr(path):
    document = docx.Document()
    document.add_paragraph("Custom Parts")
    table = document.add_table(rows=1, cols=len(CPR_HEADERS))
    for cell, text in zip(table.rows[0].cells, CPR_HEADERS):
        cell.text = text
    for row in CPR_ROWS:
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = str(value)
    document.save(str(path))
    return path


def _make_so(path):
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    sheet.append(SO_HEADERS)
    for row in SO_ROWS:
        sheet.append(list(row))
    workbook.save(str(path))
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wdb_project_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.folder = os.path.join(self.tmp, "SO-123456")
        os.makedirs(self.folder)
        self.cpr = _make_cpr(os.path.join(self.folder, "cpr.docx"))
        self.so = _make_so(os.path.join(self.folder, "so.xlsx"))

    def session(self):
        s = Session(DRD.load(DRD_JSON), "test", overrides=PNOverrides(path=None))
        s.load_order(self.so)
        s.run_cpr_check(self.cpr)
        return s


class TestSaveCheck(Base):
    def test_writes_so_cpr_and_parts(self):
        s = self.session()
        path = project_link.save_check_to_project(s, self.folder)
        self.assertEqual(path, pc.data_dir(self.folder) / pc.SO_CPR_FILE)
        self.assertTrue(path.is_file())
        stored = pc.load_so_cpr(self.folder)
        self.assertEqual(stored["tool"], "WireDiagramBuilder")
        self.assertEqual(stored["written_by"], "WireDiagramBuilder")
        self.assertEqual(len(stored["cpr_parts"]), 2)
        self.assertEqual(len(stored["so_lines"]), 2)
        self.assertTrue(stored["run_id"])
        self.assertEqual(stored["outputs"], {})
        parts = pc.load_parts(self.folder)
        self.assertEqual(len(parts["parts"]), 2)
        self.assertEqual(parts["based_on_run_id"], stored["run_id"])
        self.assertEqual(len(list((pc.data_dir(self.folder) / pc.SOURCES_DIRNAME).iterdir())), 2)

    def test_second_save_rotates_history(self):
        s = self.session()
        project_link.save_check_to_project(s, self.folder)
        first = pc.load_so_cpr(self.folder)["run_id"]
        project_link.save_check_to_project(s, self.folder)
        history = pc.data_dir(self.folder) / pc.HISTORY_DIRNAME
        self.assertEqual(len(list(history.glob("so_cpr_*.json"))), 1)
        self.assertEqual(pc.load_so_cpr(self.folder)["run_id"], first)

    def test_no_check_returns_none(self):
        s = Session(DRD.load(DRD_JSON), "test", overrides=PNOverrides(path=None))
        s.load_order(self.so)
        self.assertIsNone(project_link.save_check_to_project(s, self.folder))
        self.assertFalse(os.path.isdir(pc.data_dir(self.folder)))

    def test_missing_order_raises(self):
        s = self.session()
        s.order_path = os.path.join(self.tmp, "gone.xlsx")
        with self.assertRaises(pc.ContextError):
            project_link.save_check_to_project(s, self.folder)

    def test_record_output_keeps_history(self):
        s = self.session()
        project_link.save_check_to_project(s, self.folder)
        out = os.path.join(self.folder, "diagram.drawio")
        self.assertTrue(project_link.record_output(self.folder, "drawio", out))
        self.assertTrue(project_link.record_output(self.folder, "csv", out))
        stored = pc.load_so_cpr(self.folder)
        self.assertEqual(stored["outputs"], {"drawio": out, "csv": out})
        history = pc.data_dir(self.folder) / pc.HISTORY_DIRNAME
        self.assertFalse(history.is_dir())
        self.assertFalse(project_link.record_output(os.path.join(self.tmp, "nope"), "csv", out))

    @unittest.skipUnless(os.path.isdir(PARTSLISTHELPER), "PartsListHelper repo not available")
    def test_shape_matches_partslisthelper(self):
        s = self.session()
        project_link.save_check_to_project(s, self.folder)
        stored = pc.load_so_cpr(self.folder)
        other = os.path.join(self.tmp, "SO-654321")
        os.makedirs(other)
        script = (
            "import json, sys\n"
            "from app import check_runner\n"
            "res = check_runner.run_check(sys.argv[1], sys.argv[2], sys.argv[3],\n"
            "                             written_by='WireDiagramBuilder')\n"
            "print(json.dumps({'keys': sorted(res), 'check': sorted(res['check'])}))\n"
        )
        run = subprocess.run([sys.executable, "-c", script, other, self.cpr, self.so],
                             cwd=PARTSLISTHELPER, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr[-2000:])
        ref = json.loads(run.stdout.strip().splitlines()[-1])
        keys = set(ref["keys"]) - {"note_sync"}
        self.assertTrue(keys <= set(stored), sorted(keys - set(stored)))
        self.assertEqual(sorted(stored["check"]), ref["check"])


class TestSyncNote(Base):
    def _custom_cpr(self):
        document = docx.Document()
        document.add_paragraph("Custom Parts")
        table = document.add_table(rows=1, cols=len(CPR_HEADERS))
        for cell, text in zip(table.rows[0].cells, CPR_HEADERS):
            cell.text = text
        for row in (["2", "Adapter", "APE-48502-001", "0207852-001", "10.5"],
                    ["1", "Clamp", "APE-200", "SK-200", "4.25"]):
            cells = table.add_row().cells
            for cell, value in zip(cells, row):
                cell.text = str(value)
        path = os.path.join(self.folder, "cpr_custom.docx")
        document.save(path)
        return path

    def _custom_so(self):
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(SO_HEADERS)
        sheet.append(["0207852-001", "Adapter", 2, 10.5])
        sheet.append(["SK-200", "Clamp", 1, 4.25])
        path = os.path.join(self.folder, "so_custom.xlsx")
        workbook.save(path)
        return path

    def test_sync_note_writes_custom_parts(self):
        note = os.path.join(self.folder, "SO-123456.md")
        with open(note, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("---\nproject_no: '0207852'\nso: [SO-123456]\n---\nbody\n")
        s = Session(DRD.load(DRD_JSON), "test", overrides=PNOverrides(path=None))
        s.load_order(self._custom_so())
        s.run_cpr_check(self._custom_cpr())
        project_link.save_check_to_project(s, self.folder)
        result = project_link.sync_note(self.folder)
        self.assertEqual(result["note"], note)
        self.assertEqual(result["added"], 1)
        self.assertTrue(result["written"])
        parts = pc.read_note_custom_parts(note)
        self.assertEqual([part["part_number"] for part in parts], ["0207852-001"])
        self.assertEqual(parts[0]["qty"], 2)
        self.assertEqual(parts[0]["so_status"], "Match")
        again = project_link.sync_note(self.folder)
        self.assertFalse(again["written"])
        self.assertEqual(again["added"], 0)

    def test_sync_note_without_a_check(self):
        empty = {"note": "", "added": 0, "filled": 0, "written": False}
        self.assertEqual(project_link.sync_note(self.folder), empty)
        self.assertEqual(project_link.sync_note(""), empty)


class TestArgs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "wdb_main", os.path.join(ROOT, "main.py"))
        cls.main = importlib.util.module_from_spec(spec)
        old = sys.dont_write_bytecode
        sys.dont_write_bytecode = True      # keep the repo root free of __pycache__
        try:
            spec.loader.exec_module(cls.main)
        finally:
            sys.dont_write_bytecode = old

    def test_project_folder(self):
        args = self.main._parse_args(["--project-folder", r"C:\tmp\SO-123456"])
        self.assertEqual(args.project_folder, r"C:\tmp\SO-123456")

    def test_default_and_unknown_args(self):
        self.assertEqual(self.main._parse_args([]).project_folder, "")
        args = self.main._parse_args(["--stray", "x", "--project-folder", "p", "--more"])
        self.assertEqual(args.project_folder, "p")


if __name__ == "__main__":
    unittest.main()
