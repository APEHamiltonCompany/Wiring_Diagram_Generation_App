"""Download a CPR .docx from a SharePoint sharing link.

The link is either fetched directly with ``download=1`` or, when SharePoint answers
with a sign-in page, through the shares API. Cookies come from the saved session,
from PartsListHelper's session, or from an interactive sign-in window.
"""
from __future__ import annotations

import base64
import os
import re
import zipfile
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlencode, urlparse, urlunparse

import requests

from . import auth, session_store

TIMEOUT_SECONDS = 60
DEFAULT_NAME = "CPR.docx"
AUTH_MESSAGE = "Sign-in to SharePoint was cancelled or failed"
NOT_DOCX_MESSAGE = "The CPR link did not return a Word document"


class DownloadError(Exception):
    """Raised when the CPR cannot be downloaded from SharePoint."""


def is_docx_bytes(data: bytes) -> bool:
    """True when ``data`` is a zip archive that holds word/document.xml."""
    if not data:
        return False
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            return "word/document.xml" in archive.namelist()
    except (zipfile.BadZipFile, OSError, ValueError):
        return False


def shares_token(url: str) -> str:
    """The shares API token for a sharing URL: ``u!`` + unpadded base64url."""
    encoded = base64.urlsafe_b64encode(str(url).encode("utf-8")).decode("ascii")
    return "u!" + encoded.rstrip("=")


def _with_download(url: str) -> str:
    parts = urlparse(url)
    query = parse_qs(parts.query, keep_blank_values=True)
    query["download"] = ["1"]
    return urlunparse(parts._replace(query=urlencode(query, doseq=True)))


def _shares_url(url: str, host: str) -> str:
    return f"https://{host}/_api/v2.0/shares/{shares_token(url)}/driveItem/content"


def _sanitize(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "").strip())
    return cleaned.strip("._")


def _filename(response) -> str:
    header = str(response.headers.get("Content-Disposition") or "")
    match = re.search(r"filename\*\s*=\s*[^']*''([^;]+)", header, re.IGNORECASE)
    if match:
        name = unquote(match.group(1).strip().strip('"'))
    else:
        match = re.search(r'filename\s*=\s*"?([^";]+)"?', header, re.IGNORECASE)
        name = match.group(1).strip() if match else ""
    return _sanitize(name) or DEFAULT_NAME


def _get(session, url: str):
    try:
        return session.get(url, allow_redirects=True, timeout=TIMEOUT_SECONDS)
    except requests.RequestException as ex:
        raise DownloadError(f"Could not download the CPR from SharePoint: {ex}") from ex


def _fetch(session, url: str, host: str) -> tuple[bytes, str, int]:
    """Try the sharing link, then the shares API. Returns (data, name, status)."""
    response = _get(session, _with_download(url))
    if response.status_code in (401, 403):
        return b"", "", response.status_code
    data = response.content or b""
    if is_docx_bytes(data):
        return data, _filename(response), response.status_code
    response = _get(session, _shares_url(url, host))
    if response.status_code in (401, 403):
        return b"", "", response.status_code
    return response.content or b"", _filename(response), response.status_code


def _acquire(url: str) -> dict:
    try:
        return auth.acquire_cookies(url)
    except auth.AuthError as ex:
        raise DownloadError(AUTH_MESSAGE) from ex


def download_cpr(url: str, dest_dir, interactive: bool = True,
                 session_factory=requests.Session) -> Path:
    """Download the CPR behind ``url`` into ``dest_dir`` and return the file path."""
    url = str(url or "").strip()
    host = urlparse(url).netloc.lower()
    if not host:
        raise DownloadError("The CPR link is not a SharePoint URL")
    session = session_factory()
    cookies = session_store.load_cookies(host) or session_store.load_partslisthelper_cookies(host)
    if cookies:
        session.cookies.update(cookies)
    elif interactive:
        session.cookies.update(_acquire(url))
    data, name, status = _fetch(session, url, host)
    if (status in (401, 403) or not is_docx_bytes(data)) and interactive:
        session.cookies.update(_acquire(url))
        data, name, status = _fetch(session, url, host)
    if status in (401, 403):
        raise DownloadError(AUTH_MESSAGE)
    if not is_docx_bytes(data):
        raise DownloadError(NOT_DOCX_MESSAGE)
    target_dir = Path(dest_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / name
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, target)
    return target


__all__ = ["DownloadError", "download_cpr", "is_docx_bytes", "shares_token"]
