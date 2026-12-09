"""
Tests for the GUI edit-existing-diagram flow and the Remove selected button.

Run:  python -m unittest tests.test_gui_edit -v
Screenshots:  WDB_SHOTS=1 python -m unittest tests.test_gui_edit -v
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ["QT_QPA_PLATFORM"] = "offscreen"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import review as rv                          # noqa: E402
from app.drd import DRD                               # noqa: E402
from app.pn_overrides import PNOverrides              # noqa: E402
from app.session import Session                       # noqa: E402

try:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    from app import gui
    from app import hamilton_qt_theme as ham
except ImportError:                                   # pragma: no cover
    gui = None

FIX = os.path.join(ROOT, "tests", "fixtures")
DRD_JSON = os.path.join(ROOT, "data", "drd.json")
SO = os.path.join(FIX, "Sanofi_SO-292921.xlsx")
SHOTS = os.environ.get("WDB_SHOTS") == "1"
SHOT_DIR = tempfile.gettempdir()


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


def accept():
    """Answer every message box with Yes."""
    return mock.patch.object(QMessageBox, "exec", return_value=QMessageBox.StandardButton.Yes)


def accept_remove():
    """Answer No when a child-device question is asked, else OK."""
    def answer(box):
        std = {box.standardButton(b) for b in box.buttons()}
        for want in (QMessageBox.StandardButton.No, QMessageBox.StandardButton.Ok,
                     QMessageBox.StandardButton.Yes):
            if want in std:
                return want
        return QMessageBox.StandardButton.Ok
    return mock.patch.object(QMessageBox, "exec", new=answer)


@unittest.skipIf(gui is None, "PySide6 is not installed")
class TestNextRevision(unittest.TestCase):
    def test_version(self):
        self.assertEqual(gui._next_revision(r"C:\x\Diagram_V1.0.3.drawio"),
                         r"C:\x\Diagram_V1.0.4.drawio")

    def test_rev(self):
        self.assertEqual(gui._next_revision("layout_rev2.drawio"), "layout_rev3.drawio")
        self.assertEqual(gui._next_revision("layout_REV9.drawio"), "layout_REV10.drawio")

    def test_default(self):
        self.assertEqual(gui._next_revision("diagram.drawio"), "diagram_rev2.drawio")


@unittest.skipIf(gui is None, "PySide6 is not installed")
class TestEditExisting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        ham.apply_theme(cls.app, "light")

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.s = sanofi_session()
        self.out = os.path.join(self.dir, "std.drawio")
        self.s.generate_diagram(self.out)
        self.win = gui.MainWindow(new_session(), project_folder=self.dir)
        self.win.show()

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        self.app.processEvents()

    def _open(self):
        with accept():
            self.win.diagram._edit_existing(self.out)

    def test_edit_existing(self):
        self._open()
        s = self.win.session
        self.assertEqual(s.edit_source, self.out)
        self.assertEqual(s.edit_kind, "standard")
        self.assertEqual(self.win.review.rel.topLevelItemCount(), len(s.state.relevant))
        self.assertGreater(self.win.analysis.ct.topLevelItemCount(), 0)
        self.assertTrue(self.win.diagram.rb_std.isChecked())
        self.assertTrue(self.win.diagram.edit_status.text())
        self.assertEqual(self.win.nav.current(), 0)
        self.assertEqual(self.win.analysis.project.text(), s.options.project_name)

    def test_remove_selected(self):
        self._open()
        ct = self.win.analysis.ct
        item = next(it for it in ct.all_items()
                    if str(it.data(0, Qt.ItemDataRole.UserRole) or "").startswith("L:"))
        item.setSelected(True)
        with accept_remove():
            self.win.analysis._remove()
        self.assertTrue(any(e.reason == rv.REASON_REMOVED_ANALYSIS
                            for e in self.win.session.state.excluded))

    @unittest.skipUnless(SHOTS, "set WDB_SHOTS=1 to write screenshots")
    def test_screenshots(self):
        self._open()
        self.win.resize(1280, 800)
        self.win.nav.setCurrent(2)
        self.app.processEvents()
        self.assertTrue(self.win.grab().save(os.path.join(SHOT_DIR, "wdb_diagram_tab.png")))
        self.win.nav.setCurrent(1)
        self.app.processEvents()
        self.assertTrue(self.win.grab().save(os.path.join(SHOT_DIR, "wdb_analysis_tab.png")))


if __name__ == "__main__":
    unittest.main()
