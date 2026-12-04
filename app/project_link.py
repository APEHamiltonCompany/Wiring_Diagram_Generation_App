"""
project_link.py - persist the Review tab's SO/CPR check into a project folder.

The store itself lives in app/project_context.py (copied verbatim from
PartsListHelper). This module only maps a Session onto the same so_cpr.json
shape that PartsListHelper's check_runner.run_check writes, so both apps read
and write the same file:

    save_check_to_project(session, folder)   # so_cpr.json + parts_list.json
    record_output(folder, "drawio", path)    # outputs.drawio / outputs.csv

Nothing here raises for a missing check: save_check_to_project returns None.
"""
from __future__ import annotations

import dataclasses
from datetime import datetime
from pathlib import Path
from typing import Any

from . import project_context
from .so_cpr_check import so_reader
from .so_cpr_check.cpr_reader import read_cpr

WRITTEN_BY = "WireDiagramBuilder"
OUTPUT_KEYS = ("drawio", "csv")


def _now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _app_version() -> str:
    try:
        from .session import APP_VERSION
        return APP_VERSION
    except Exception:
        return ""


def _read_so_lines(path: Path) -> list:
    """Same order check_runner._read_so_lines uses."""
    if so_reader.is_confirmation(str(path)):
        return so_reader.read_so(str(path))
    if so_reader.is_dynamics_export(str(path)):
        return so_reader.read_dynamics_export(str(path))
    return []


def save_check_to_project(session, project_folder, app_version="") -> Path | None:
    """Write the session's SO/CPR check to <project_folder>/.projectdata.

    Returns the so_cpr.json path, or None when there is no check or no folder.
    Raises project_context.ContextError / OSError when the store cannot be used.
    """
    check = getattr(session, "cpr", None)
    if check is None or not project_folder:
        return None
    cpr_path = str(getattr(check, "cpr_path", "") or "")
    so_path = str(getattr(session, "order_path", "") or "")
    if not cpr_path or not Path(cpr_path).is_file():
        raise project_context.ContextError(f"CPR file not found: {cpr_path or '(none)'}")
    if not so_path or not Path(so_path).is_file():
        raise project_context.ContextError(f"Sales order file not found: {so_path or '(none)'}")
    so_lines = list(getattr(session, "so_lines", None) or [])
    if not so_lines:
        so_lines = _read_so_lines(Path(so_path))
    cpr = read_cpr(cpr_path)
    sources = {
        "so": project_context.snapshot_source(project_folder, so_path),
        "cpr": project_context.snapshot_source(project_folder, cpr_path),
    }
    if str(getattr(session, "cpr_source", "file") or "file") == "sharepoint":
        sources["cpr"]["kind"] = "sharepoint"
        sources["cpr"]["url"] = str(getattr(session, "cpr_url", "") or "")
    else:
        sources["cpr"]["kind"] = "file"
    so_cpr = {
        "run_at": _now_iso(),
        "tool": WRITTEN_BY,
        "sources": sources,
        "so_lines": [_json_safe(dataclasses.asdict(line)) for line in so_lines],
        "cpr_parts": [_json_safe(dataclasses.asdict(part)) for part in cpr.parts],
        "check": {
            "rows": [_json_safe(dataclasses.asdict(row)) for row in check.rows],
            "warnings": list(check.warnings),
            "conflicts": [_json_safe(dataclasses.asdict(conflict)) for conflict in check.conflicts],
            "missing": [_json_safe(dataclasses.asdict(missing)) for missing in check.missing],
        },
        "outputs": {},
    }
    version = app_version or _app_version()
    project_context.save_so_cpr(project_folder, so_cpr, WRITTEN_BY, version)
    merged = project_context.merge_parts(project_context.load_parts(project_folder), so_cpr)
    project_context.save_parts(project_folder, merged, WRITTEN_BY, version)
    return project_context.data_dir(project_folder) / project_context.SO_CPR_FILE


def sync_note(project_folder) -> dict:
    """Write the check's 020 custom parts into the project's Obsidian note."""
    empty = {"note": "", "added": 0, "filled": 0, "written": False}
    if not project_folder:
        return dict(empty)
    so_cpr = project_context.load_so_cpr(project_folder)
    if so_cpr is None:
        return dict(empty)
    return project_context.sync_custom_parts_to_note(
        project_folder, so_cpr, project_context.load_project(project_folder)
    )


def cpr_link(project_folder) -> str:
    """The project's SharePoint CPR link: project.json links.cpr, else the note's cpr:."""
    if not project_folder:
        return ""
    project = None
    url = ""
    try:
        project = project_context.load_project(project_folder)
        url = str(((project or {}).get("links") or {}).get("cpr") or "")
    except Exception:
        url = ""
    if not url:
        try:
            note = project_context.find_note(project_folder, project)
            if note is not None:
                value = project_context.read_note_frontmatter(note).get("cpr")
                url = value if isinstance(value, str) else ""
        except Exception:
            url = ""
    url = url.strip()
    return url if url.lower().startswith(("http://", "https://")) else ""


def record_output(project_folder, key, path) -> bool:
    """Set outputs.<key> in so_cpr.json without rotating the history."""
    if not project_folder or key not in OUTPUT_KEYS:
        return False
    data = project_context.load_so_cpr(project_folder)
    if data is None:
        return False
    outputs = data.get("outputs")
    if not isinstance(outputs, dict):
        outputs = data["outputs"] = {}
    outputs[key] = str(path)
    project_context.atomic_write_json(
        project_context.resolve_data_dir(project_folder)[0] / project_context.SO_CPR_FILE, data)
    return True


__all__ = ["save_check_to_project", "sync_note", "record_output", "cpr_link", "WRITTEN_BY"]
