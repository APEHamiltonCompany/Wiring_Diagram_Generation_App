"""
Tests for the SharePoint CPR link: project lookup, download and custom-part counts.

No network and no Qt event loop: the download tests inject a fake session and
monkeypatch the cookie store and the sign-in window.

Run:  python -m unittest tests.test_cpr_sharepoint -v
"""
import base64
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import docx                                                  # noqa: E402

from app.drd import DRD                                      # noqa: E402
from app.pn_overrides import PNOverrides                     # noqa: E402
from app.session import Session                              # noqa: E402
from app import project_context as pc                        # noqa: E402
from app import project_link                                 # noqa: E402
from app.sharepoint import download                          # noqa: E402
from app.sharepoint import session_store                     # noqa: E402

DRD_JSON = os.path.join(ROOT, "data", "drd.json")
SHARE_URL = "https://hamiltonmarketing.sharepoint.com/:w:/s/RNOAPE/EAbc?e=xyz"
HOST = "hamiltonmarketing.sharepoint.com"


def _docx_bytes():
    document = docx.Document()
    document.add_paragraph("Custom Parts")
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


class FakeResponse:
    def __init__(self, content=b"", status=200, headers=None):
        self.content = content
        self.status_code = status
        self.headers = headers or {}


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.cookies = {}
        self.urls = []

    def get(self, url, **_kwargs):
        self.urls.append(url)
        return self.responses.pop(0) if self.responses else FakeResponse(b"", 404)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wdb_sharepoint_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.folder = os.path.join(self.tmp, "SO-123456")
        os.makedirs(self.folder)


class TestCprLink(Base):
    def _project(self, links):
        data = pc.data_dir(self.folder, create=True)
        with open(data / pc.PROJECT_FILE, "w", encoding="utf-8") as handle:
            json.dump({"links": links}, handle)

    def test_project_json_wins(self):
        self._project({"cpr": SHARE_URL})
        self.assertEqual(project_link.cpr_link(self.folder), SHARE_URL)

    def test_note_frontmatter_fallback(self):
        note = os.path.join(self.folder, "SO-123456.md")
        with open(note, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(f"---\nproject_no: '0207852'\ncpr: {SHARE_URL}\n---\nbody\n")
        self.assertEqual(project_link.cpr_link(self.folder), SHARE_URL)

    def test_no_link(self):
        self.assertEqual(project_link.cpr_link(self.folder), "")
        self.assertEqual(project_link.cpr_link(""), "")

    def test_non_http_link_ignored(self):
        self._project({"cpr": "not a url"})
        self.assertEqual(project_link.cpr_link(self.folder), "")


class TestDownload(Base):
    def _run(self, responses, interactive=False, cookies=None, acquire=None):
        session = FakeSession(responses)
        with mock.patch.object(session_store, "load_cookies", return_value=cookies), \
                mock.patch.object(session_store, "load_partslisthelper_cookies", return_value=None), \
                mock.patch.object(download.auth, "acquire_cookies",
                                  side_effect=acquire or (lambda url: {"FedAuth": "a", "rtFa": "b"})):
            path = download.download_cpr(SHARE_URL, os.path.join(self.tmp, "cpr"),
                                         interactive=interactive,
                                         session_factory=lambda: session)
        return path, session

    def test_download_1_url_writes_named_file(self):
        path, session = self._run([FakeResponse(
            _docx_bytes(), 200, {"Content-Disposition": 'attachment; filename="CPR SO-123.docx"'})],
            cookies={"FedAuth": "x"})
        self.assertEqual(path.name, "CPR_SO-123.docx")
        self.assertTrue(path.is_file())
        self.assertIn("download=1", session.urls[0])
        self.assertTrue(session.urls[0].startswith(SHARE_URL))

    def test_shares_api_fallback(self):
        path, session = self._run(
            [FakeResponse(b"<html>sign in</html>", 200),
             FakeResponse(_docx_bytes(), 200,
                          {"Content-Disposition": "attachment; filename*=UTF-8''CPR%20Two.docx"})],
            cookies={"FedAuth": "x"})
        self.assertEqual(path.name, "CPR_Two.docx")
        self.assertTrue(session.urls[1].startswith(f"https://{HOST}/_api/v2.0/shares/u!"))

    def test_login_page_without_interactive_raises(self):
        with self.assertRaises(download.DownloadError):
            self._run([FakeResponse(b"<html>sign in</html>", 200),
                       FakeResponse(b"<html>sign in</html>", 200)],
                      cookies={"FedAuth": "x"})

    def test_no_cookies_acquires_once(self):
        calls = []

        def _acquire(url):
            calls.append(url)
            return {"FedAuth": "a", "rtFa": "b"}

        path, session = self._run([FakeResponse(_docx_bytes(), 200)], interactive=True,
                                  acquire=_acquire)
        self.assertEqual(calls, [SHARE_URL])
        self.assertTrue(path.is_file())
        self.assertEqual(session.cookies.get("FedAuth"), "a")

    def test_shares_token_encoding(self):
        expected = "u!" + base64.urlsafe_b64encode(SHARE_URL.encode()).decode().rstrip("=")
        self.assertEqual(download.shares_token(SHARE_URL), expected)

    def test_is_docx_bytes(self):
        self.assertTrue(download.is_docx_bytes(_docx_bytes()))
        self.assertFalse(download.is_docx_bytes(b"<html></html>"))
        self.assertFalse(download.is_docx_bytes(b""))


class TestSessionFolder(Base):
    def _session(self):
        s = Session(DRD.load(DRD_JSON), "test", overrides=PNOverrides(path=None))
        s.project_folder = self.folder
        s.order_path = os.path.join(self.folder, "so.xlsx")
        return s

    def test_sharepoint_uses_project_folder(self):
        s = self._session()
        cpr = os.path.join(pc.data_dir(self.folder, create=True), pc.SOURCES_DIRNAME, "cpr",
                           "CPR.docx")
        s.cpr_source = "sharepoint"
        self.assertFalse(s.cpr_folder_mismatch(cpr))
        self.assertEqual(s.cpr_folder(cpr), self.folder)
        s.cpr_source = "file"
        self.assertTrue(s.cpr_folder_mismatch(cpr))

    def test_file_behaviour_unchanged(self):
        s = self._session()
        cpr = os.path.join(self.tmp, "other", "CPR.docx")
        self.assertTrue(s.cpr_folder_mismatch(cpr))
        self.assertEqual(Session.find_order_for_cpr(cpr), "")


class TestCustomParts(unittest.TestCase):
    def test_count_custom(self):
        from app import gui

        rows = [SimpleNamespace(cpr_sk_pn="0207852-001", cpr_part_name="Adapter", cpr_qty=2),
                SimpleNamespace(cpr_sk_pn="0207852-001", cpr_part_name="Adapter", cpr_qty=2),
                SimpleNamespace(cpr_sk_pn="0207853-001", cpr_part_name="Cable", cpr_qty=1),
                SimpleNamespace(cpr_sk_pn="SK-200", cpr_part_name="Clamp", cpr_qty=1)]
        self.assertEqual(gui.count_custom(gui.custom_rows(SimpleNamespace(rows=rows))), 2)
        self.assertEqual(len(gui.custom_rows(SimpleNamespace(rows=rows))), 3)
        self.assertEqual(gui.count_custom([]), 0)
        self.assertEqual(gui.count_custom(gui.custom_rows(None)), 0)


if __name__ == "__main__":
    unittest.main()
