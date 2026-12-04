"""Interactive SharePoint sign-in through a WebView2 window.

pywebview must own the main thread, so the window runs in its own process started by
``main.py --sp-auth URL``. The GUI calls :func:`acquire_cookies`, which waits for that
process and then reads the cookies it saved.
"""
from __future__ import annotations

import subprocess
import sys
import time
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlparse

from . import session_store

WINDOW_TITLE = "Sign in to SharePoint - Wire Diagram Builder"
WINDOW_WIDTH = 520
WINDOW_HEIGHT = 720
POLL_SECONDS = 1.0
REQUIRED_COOKIES = ("FedAuth", "rtFa")
STORAGE_DIRNAME = "webview"
MAIN_SCRIPT = Path(__file__).resolve().parents[2] / "main.py"


class AuthError(Exception):
    """Raised when the interactive sign-in did not produce a usable session."""


def _host(url: str) -> str:
    return urlparse(str(url or "")).netloc.lower()


def _site_root(url: str) -> str:
    parts = urlparse(str(url or ""))
    return f"{parts.scheme or 'https'}://{parts.netloc}".lower()


def _cookie_domain_matches(domain: str, host: str) -> bool:
    domain = str(domain or "").strip().lower().lstrip(".")
    if not domain:
        return False
    return domain == host or host.endswith("." + domain)


def _collect_cookies(cookies, host: str) -> dict[str, str]:
    """Flatten pywebview's cookie list into ``{name: value}`` for the SharePoint host."""
    collected: dict[str, str] = {}
    for item in cookies or []:
        if isinstance(item, SimpleCookie):
            pairs = [(name, morsel.value, morsel["domain"]) for name, morsel in item.items()]
        elif isinstance(item, dict):
            pairs = [(item.get("name"), item.get("value"), item.get("domain"))]
        else:
            continue
        for name, value, domain in pairs:
            if not name or not _cookie_domain_matches(domain, host):
                continue
            collected[str(name)] = str(value)
    return collected


def _on_site(url: str, site_url: str) -> bool:
    return bool(url) and str(url).lower().startswith(_site_root(site_url))


def run_auth_window(url: str, timeout: int = 300) -> int:
    """Show the sign-in window and save the cookies. Returns 0 on success, 1 otherwise."""
    import webview

    host = _host(url)
    storage_path = session_store.user_dir() / STORAGE_DIRNAME
    storage_path.mkdir(parents=True, exist_ok=True)
    result = {"code": 1}

    window = webview.create_window(WINDOW_TITLE, f"https://{host}/",
                                   width=WINDOW_WIDTH, height=WINDOW_HEIGHT)

    def _watch(window) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                cookies = _collect_cookies(window.get_cookies(), host)
                current_url = window.get_current_url() or ""
            except Exception:
                break
            if (all(name in cookies for name in REQUIRED_COOKIES)
                    and _on_site(current_url, url)):
                session_store.save_cookies(cookies, host)
                result["code"] = 0
                window.destroy()
                return
            time.sleep(POLL_SECONDS)
        try:
            window.destroy()
        except Exception:
            pass

    try:
        webview.start(_watch, (window,), private_mode=False,
                      storage_path=str(storage_path), gui="edgechromium")
    except Exception:
        return 1
    return result["code"]


def auth_command(url: str) -> list[str]:
    """Build the command line that opens the sign-in window."""
    command = [sys.executable]
    if not getattr(sys, "frozen", False):
        command.append(str(MAIN_SCRIPT))
    command.append("--sp-auth")
    command.append(str(url))
    return command


def acquire_cookies(url: str, timeout: int = 300) -> dict:
    """Run the sign-in window in a child process and return the captured cookies."""
    try:
        completed = subprocess.run(auth_command(url), timeout=timeout + 60, check=False)
    except (OSError, subprocess.SubprocessError) as ex:
        raise AuthError(f"Cannot start the sign-in window: {ex}") from ex
    cookies = session_store.load_cookies(_host(url))
    if completed.returncode != 0 or not cookies:
        raise AuthError("Sign-in to SharePoint was cancelled or failed")
    return cookies


__all__ = ["run_auth_window", "auth_command", "acquire_cookies", "AuthError"]
