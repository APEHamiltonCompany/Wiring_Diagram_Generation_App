"""Persist the captured SharePoint session cookies, DPAPI-protected on Windows."""
from __future__ import annotations

import ctypes
import ctypes.wintypes
import json
import os
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

SESSION_FILENAME = "session.bin"
USER_DIRNAME = "WireDiagramBuilder"
PARTSLISTHELPER_DIRNAME = "PartsListHelper"
DESCRIPTION = "WireDiagramBuilder SharePoint session"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def _blob(data: bytes) -> tuple[_DataBlob, ctypes.Array]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    return blob, buffer


def _protect(data: bytes) -> bytes:
    if os.name != "nt":
        return data
    in_blob, _buffer = _blob(data)
    out_blob = _DataBlob()
    ok = ctypes.windll.crypt32.CryptProtectData(
        ctypes.byref(in_blob),
        DESCRIPTION,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError(ctypes.GetLastError(), "CryptProtectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


def _unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        return data
    in_blob, _buffer = _blob(data)
    out_blob = _DataBlob()
    ok = ctypes.windll.crypt32.CryptUnprotectData(
        ctypes.byref(in_blob),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(out_blob),
    )
    if not ok:
        raise OSError(ctypes.GetLastError(), "CryptUnprotectData failed")
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out_blob.pbData)


def user_dir() -> Path:
    """Return ``%APPDATA%\\WireDiagramBuilder`` (``~/.wirediagrambuilder`` as a fallback)."""
    base = os.environ.get("APPDATA")
    root = Path(base) / USER_DIRNAME if base else Path.home() / ".wirediagrambuilder"
    root.mkdir(parents=True, exist_ok=True)
    return root


def session_path() -> Path:
    return user_dir() / SESSION_FILENAME


def _normalize_host(host: str) -> str:
    text = str(host or "").strip().lower()
    if "://" in text:
        text = urlparse(text).netloc.lower()
    return text.rstrip("/")


def _read_payload(path: Path) -> dict | None:
    if not path.is_file():
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    try:
        data = json.loads(_unprotect(raw).decode("utf-8"))
    except Exception:
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return None
    return data if isinstance(data, dict) else None


def _cookies_of(data: dict | None) -> dict[str, str] | None:
    cookies = (data or {}).get("cookies")
    if not isinstance(cookies, dict) or not cookies:
        return None
    return {str(name): str(value) for name, value in cookies.items()}


def save_cookies(cookies: dict[str, str], host: str) -> Path:
    """Write the cookies for ``host`` to the session file."""
    payload = {
        "host": _normalize_host(host),
        "saved_at": datetime.now().astimezone().replace(microsecond=0).isoformat(),
        "cookies": {str(name): str(value) for name, value in (cookies or {}).items()},
    }
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    path = session_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_protect(raw))
    return path


def load_cookies(host: str) -> dict[str, str] | None:
    """Return the saved cookies for ``host``, or None when unusable."""
    data = _read_payload(session_path())
    if data is None:
        return None
    if _normalize_host(data.get("host")) != _normalize_host(host):
        return None
    return _cookies_of(data)


def load_partslisthelper_cookies(host: str) -> dict[str, str] | None:
    """Reuse the cookies PartsListHelper saved for the same SharePoint host."""
    base = os.environ.get("APPDATA")
    root = Path(base) / PARTSLISTHELPER_DIRNAME if base else Path.home() / ".partslisthelper"
    try:
        data = _read_payload(root / SESSION_FILENAME)
        if data is None:
            return None
        if _normalize_host(urlparse(str(data.get("site_url") or "")).netloc) != _normalize_host(host):
            return None
        return _cookies_of(data)
    except Exception:
        return None


def clear() -> None:
    """Delete the saved session file if it exists."""
    try:
        session_path().unlink()
    except OSError:
        pass


__all__ = ["save_cookies", "load_cookies", "load_partslisthelper_cookies", "clear",
           "session_path", "user_dir"]
