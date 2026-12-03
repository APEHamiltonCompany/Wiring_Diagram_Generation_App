"""Shared per-project context store for ProjectHub, WireDiagramBuilder and PartsListHelper.

Standard library only and self-contained: this file is copied verbatim into the other
repositories, so it must never import from the project it lives in.
"""
from __future__ import annotations

import ctypes
import getpass
import hashlib
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
DATA_DIRNAME = ".projectdata"
PROJECT_FILE = "project.json"
SO_CPR_FILE = "so_cpr.json"
PARTS_FILE = "parts_list.json"
HISTORY_DIRNAME = "so_cpr_history"
SOURCES_DIRNAME = "sources"

FILE_ATTRIBUTE_HIDDEN = 0x2
PROJECT_FOLDER_RE = re.compile(r"\b(SO|QTE)[-_ ]?\d{5,}", re.IGNORECASE)
FRONTMATTER_KEYS = ("so", "project_no", "customer")
CUSTOM_PARTS_KEY = "custom_parts"
NOTE_PART_FIELDS = ("part_number", "ape_id", "name", "qty", "so_status")
CHUNK_SIZE = 1024 * 1024


class ContextError(Exception):
    """Raised when the project context store cannot be read or written."""


def _now_iso() -> str:
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def _timestamp_iso(value: float) -> str:
    return datetime.fromtimestamp(value).astimezone().replace(microsecond=0).isoformat()


def _sanitize(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "").strip())
    return cleaned.strip("._") or "project"


def _fallback_root() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "PartsListHelper" / "context"


def _fallback_dir(project_folder: Path) -> Path:
    return _fallback_root() / _sanitize(Path(project_folder).name)


def is_fallback(path: str | os.PathLike[str]) -> bool:
    """True when the given data directory lives in the %APPDATA% fallback store."""
    candidate = Path(path)
    try:
        candidate = candidate.resolve()
    except OSError:
        pass
    try:
        candidate.relative_to(_fallback_root())
    except ValueError:
        return False
    return True


def _hide(path: Path) -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.kernel32.SetFileAttributesW(str(path), FILE_ATTRIBUTE_HIDDEN)
    except Exception:
        pass


def _assert_writable(path: Path) -> None:
    probe = path / ".write_test"
    probe.write_text("", encoding="utf-8")
    probe.unlink()


def resolve_data_dir(project_folder: str | os.PathLike[str], create: bool = False) -> tuple[Path, bool]:
    """Return ``(<folder>/.projectdata, used_fallback)`` for a project folder."""
    folder = Path(project_folder)
    target = folder / DATA_DIRNAME
    if not create:
        if target.is_dir():
            return target, False
        fallback = _fallback_dir(folder)
        if fallback.is_dir():
            return fallback, True
        return target, False
    try:
        target.mkdir(parents=True, exist_ok=True)
        _hide(target)
        _assert_writable(target)
        return target, False
    except OSError:
        fallback = _fallback_dir(folder)
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback, True


def data_dir(project_folder: str | os.PathLike[str], create: bool = False) -> Path:
    return resolve_data_dir(project_folder, create=create)[0]


def atomic_write_json(path: str | os.PathLike[str], data: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    os.replace(tmp, target)


def read_json(path: str | os.PathLike[str]) -> dict | None:
    target = Path(path)
    if not target.is_file():
        return None
    try:
        with target.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as ex:
        raise ContextError(f"Cannot read JSON from {target}: {ex}") from ex
    if not isinstance(data, dict):
        raise ContextError(f"Expected a JSON object in {target}")
    return data


def stamp(data: dict, written_by: str, app_version: str = "") -> dict:
    try:
        user = getpass.getuser()
    except Exception:
        user = ""
    data["schema_version"] = SCHEMA_VERSION
    data["written_by"] = written_by
    data["written_at"] = _now_iso()
    data["written_user"] = user
    data["app_version"] = app_version
    return data


def sha256_file(path: str | os.PathLike[str]) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_source(project_folder: str | os.PathLike[str], src_path: str | os.PathLike[str]) -> dict:
    source = Path(src_path).resolve()
    digest = sha256_file(source)
    name = f"{digest[:12]}_{source.name}"
    target_dir = data_dir(project_folder, create=True) / SOURCES_DIRNAME
    target = target_dir / name
    if not target.is_file():
        target_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    stat = source.stat()
    return {
        "original_path": str(source),
        "snapshot": f"{SOURCES_DIRNAME}/{name}",
        "sha256": digest,
        "mtime": _timestamp_iso(stat.st_mtime),
        "size": int(stat.st_size),
    }


def source_status(entry: dict) -> str:
    original = str((entry or {}).get("original_path") or "")
    if not original or not Path(original).is_file():
        return "missing"
    return "current" if sha256_file(original) == entry.get("sha256") else "changed"


def _run_id(data: dict) -> str:
    sources = data.get("sources") or {}
    digests = [str((sources.get(name) or {}).get("sha256", "")) for name in sorted(sources)]
    payload = json.dumps(
        {"sources": digests, "run_at": data.get("run_at", "")},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_project(folder: str | os.PathLike[str]) -> dict | None:
    return read_json(data_dir(folder) / PROJECT_FILE)


def save_project(folder: str | os.PathLike[str], data: dict, written_by: str, app_version: str = "") -> dict:
    stamp(data, written_by, app_version)
    atomic_write_json(data_dir(folder, create=True) / PROJECT_FILE, data)
    return data


def load_so_cpr(folder: str | os.PathLike[str]) -> dict | None:
    return read_json(data_dir(folder) / SO_CPR_FILE)


def save_so_cpr(folder: str | os.PathLike[str], data: dict, written_by: str, app_version: str = "") -> dict:
    target = data_dir(folder, create=True)
    path = target / SO_CPR_FILE
    if path.is_file():
        history = target / HISTORY_DIRNAME
        history.mkdir(parents=True, exist_ok=True)
        stamp_text = datetime.now().strftime("%Y%m%d-%H%M%S")
        destination = history / f"so_cpr_{stamp_text}.json"
        counter = 1
        while destination.exists():
            destination = history / f"so_cpr_{stamp_text}_{counter}.json"
            counter += 1
        os.replace(path, destination)
    if not data.get("run_id"):
        data["run_id"] = _run_id(data)
    stamp(data, written_by, app_version)
    atomic_write_json(path, data)
    return data


def load_parts(folder: str | os.PathLike[str]) -> dict | None:
    return read_json(data_dir(folder) / PARTS_FILE)


def save_parts(folder: str | os.PathLike[str], data: dict, written_by: str, app_version: str = "") -> dict:
    stamp(data, written_by, app_version)
    atomic_write_json(data_dir(folder, create=True) / PARTS_FILE, data)
    return data


def normalize_pn(s: Any) -> str:
    text = " ".join(str(s or "").split()).upper()
    return re.sub(r"\s*-\s*", "-", text)


def slug(s: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")


def part_key(sk_pn: str = "", sharepoint_id: str = "", part_name: str = "") -> str:
    sk = normalize_pn(sk_pn)
    if sk:
        return "SK:" + sk
    ape = normalize_pn(sharepoint_id)
    if ape:
        return "APE:" + ape
    name = slug(part_name)
    if name:
        return "NAME:" + name
    return ""


def _unquote(value: str) -> str:
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("'", '"'):
        return text[1:-1]
    return text


def _note_scalar(text: str) -> Any:
    raw = text.strip()
    if not raw:
        return ""
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
        inner = raw[1:-1]
        return inner.replace("''", "'") if raw[0] == "'" else inner
    if re.fullmatch(r"[+-]?\d+", raw):
        return int(raw)
    if re.fullmatch(r"[+-]?(?:\d+\.\d*|\.\d+|\d+[eE][+-]?\d+|\d+\.\d*[eE][+-]?\d+)", raw):
        try:
            return float(raw)
        except ValueError:
            return raw
    return raw


def _note_text(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _note_entry_field(entry: dict, text: str) -> None:
    if ":" not in text:
        return
    key, _, value = text.partition(":")
    key = key.strip()
    if not key:
        return
    entry[key] = _note_scalar(value)


def is_custom_part_number(value: Any) -> bool:
    return normalize_pn(value).startswith("020")


def _note_qty(value: Any) -> Any:
    if value in (None, ""):
        return ""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    return int(number) if number.is_integer() else number


def _note_so_status(rows: list, sk_pn: str) -> str:
    target = normalize_pn(sk_pn)
    if not target:
        return ""
    for row in rows:
        if not isinstance(row, dict):
            continue
        if normalize_pn(row.get("cpr_sk_pn", "")) == target:
            return str(row.get("status") or "")
    return ""


def custom_parts_from_check(so_cpr: dict) -> list[dict]:
    data = so_cpr if isinstance(so_cpr, dict) else {}
    rows = ((data.get("check") or {}).get("rows")) or []
    parts: list[dict] = []
    seen: set[str] = set()
    for cpr in data.get("cpr_parts") or []:
        if not isinstance(cpr, dict):
            continue
        sk_pn = str(cpr.get("sk_pn") or "").strip()
        if not is_custom_part_number(sk_pn):
            continue
        key = normalize_pn(sk_pn)
        if key in seen:
            continue
        seen.add(key)
        entry = {
            "part_number": sk_pn,
            "ape_id": str(cpr.get("sharepoint_id") or "").strip(),
            "name": str(cpr.get("part_name") or "").strip(),
            "qty": _note_qty(cpr.get("quantity")),
            "so_status": _note_so_status(rows, sk_pn),
        }
        parts.append(
            {name: entry[name] for name in NOTE_PART_FIELDS if entry[name] not in (None, "")}
        )
    return parts


def parse_custom_parts(frontmatter_lines: list[str]) -> list[dict]:
    lines = list(frontmatter_lines or [])
    start = None
    for index, line in enumerate(lines):
        if line[:1].isspace():
            continue
        if line.strip().startswith(CUSTOM_PARTS_KEY + ":"):
            start = index
            break
    if start is None:
        return []
    inline = lines[start].strip()[len(CUSTOM_PARTS_KEY) + 1:].strip()
    if inline and inline != "[]":
        return []
    parts: list[dict] = []
    current: dict | None = None
    for line in lines[start + 1:]:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped in ("---", "..."):
            break
        indented = line[:1].isspace()
        if stripped == "-" or stripped.startswith("- "):
            current = {}
            parts.append(current)
            rest = stripped[1:].strip()
            if rest:
                _note_entry_field(current, rest)
            continue
        if not indented:
            break
        if current is None:
            continue
        _note_entry_field(current, stripped)
    return [part for part in parts if part]


def read_note_custom_parts(note_path: str | os.PathLike[str]) -> list[dict]:
    path = Path(note_path)
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        return []
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    front: list[str] = []
    for line in lines[1:]:
        if line.strip() in ("---", "..."):
            break
        front.append(line)
    return parse_custom_parts(front)


def _note_block(parts: list[dict]) -> list[str]:
    lines = [CUSTOM_PARTS_KEY + ":"]
    for part in parts or []:
        if not isinstance(part, dict):
            continue
        number = str(part.get("part_number") or "").strip()
        if not number:
            continue
        names = [name for name in NOTE_PART_FIELDS if name in part]
        names += [name for name in part if name not in NOTE_PART_FIELDS]
        first = True
        for name in names:
            value = part.get(name)
            if name == "part_number":
                value = number
            elif value in (None, ""):
                continue
            prefix = "- " if first else "  "
            lines.append(f"{prefix}{name}: {_note_text(value)}")
            first = False
    return lines


def write_note_custom_parts(note_path: str | os.PathLike[str], parts: list[dict]) -> bool:
    target = Path(note_path)
    try:
        raw = target.read_bytes()
    except OSError:
        return False
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8", errors="replace")
    newline = "\r\n" if "\r\n" in text else "\n"
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return False
    close = None
    for index in range(1, len(lines)):
        if lines[index].strip() in ("---", "..."):
            close = index
            break
    if close is None:
        return False
    block = _note_block(parts)
    start = None
    for index in range(1, close):
        line = lines[index]
        if line[:1].isspace():
            continue
        if line.strip().startswith(CUSTOM_PARTS_KEY + ":"):
            start = index
            break
    if start is None:
        new_lines = lines[:close] + block + lines[close:]
    else:
        end = start + 1
        while end < close:
            line = lines[end]
            stripped = line.strip()
            if not stripped:
                break
            if not line[:1].isspace() and not (stripped == "-" or stripped.startswith("- ")):
                break
            end += 1
        new_lines = lines[:start] + block + lines[end:]
    updated = newline.join(new_lines)
    if updated == text:
        return False
    payload = updated.encode("utf-8")
    if bom:
        payload = b"\xef\xbb\xbf" + payload
    tmp = target.with_name(target.name + ".tmp")
    with tmp.open("wb") as handle:
        handle.write(payload)
    os.replace(tmp, target)
    return True


def merge_custom_parts(
    existing: list[dict], incoming: list[dict]
) -> tuple[list[dict], int, int]:
    merged = [dict(entry) for entry in existing or [] if isinstance(entry, dict)]
    index: dict[str, dict] = {}
    for entry in merged:
        key = normalize_pn(entry.get("part_number", ""))
        if key and key not in index:
            index[key] = entry
    added = 0
    filled = 0
    for part in incoming or []:
        if not isinstance(part, dict):
            continue
        key = normalize_pn(part.get("part_number", ""))
        if not key:
            continue
        target = index.get(key)
        if target is None:
            entry = dict(part)
            merged.append(entry)
            index[key] = entry
            added += 1
            continue
        for name, value in part.items():
            if name == "part_number" or value in (None, ""):
                continue
            if target.get(name) in (None, ""):
                target[name] = value
                filled += 1
    return merged, added, filled


def find_note(folder: str | os.PathLike[str], project: dict | None = None) -> Path | None:
    recorded = str((project or {}).get("note_path") or "").strip()
    if recorded:
        candidate = Path(recorded)
        if candidate.is_file():
            return candidate
    try:
        notes = sorted(Path(folder).glob("*.md"))
    except OSError:
        return None
    for note in notes:
        data = read_note_frontmatter(note)
        if any(key in data for key in FRONTMATTER_KEYS):
            return note
    return None


def sync_custom_parts_to_note(
    folder: str | os.PathLike[str], so_cpr: dict, project: dict | None = None
) -> dict:
    note = find_note(folder, project)
    if note is None:
        return {"note": "", "added": 0, "filled": 0, "written": False}
    merged, added, filled = merge_custom_parts(
        read_note_custom_parts(note), custom_parts_from_check(so_cpr)
    )
    written = write_note_custom_parts(note, merged)
    return {"note": str(note), "added": added, "filled": filled, "written": written}


def read_note_frontmatter(note_path: str | os.PathLike[str]) -> dict:
    path = Path(note_path)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    front: list[str] = []
    for line in lines[1:]:
        if line.strip() in ("---", "..."):
            break
        front.append(line)
    result: dict[str, Any] = {}
    current: str | None = None
    for line in front:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped == "-" or stripped.startswith("- "):
            if current is not None:
                result[current].append(_unquote(stripped[1:].strip()))
            continue
        if ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if line[:1].isspace():
            continue
        if not value:
            result[key] = []
            current = key
            continue
        current = None
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            result[key] = [_unquote(item.strip()) for item in inner.split(",") if item.strip()] if inner else []
        else:
            result[key] = _unquote(value)
    if CUSTOM_PARTS_KEY in result:
        result[CUSTOM_PARTS_KEY] = parse_custom_parts(front)
    return result


def _has_frontmatter_keys(folder: Path) -> bool:
    try:
        notes = sorted(folder.glob("*.md"))
    except OSError:
        return False
    for note in notes:
        data = read_note_frontmatter(note)
        if any(key in data for key in FRONTMATTER_KEYS):
            return True
    return False


def _qualifies(folder: Path) -> bool:
    if PROJECT_FOLDER_RE.search(folder.name):
        return True
    if (folder / DATA_DIRNAME).is_dir():
        return True
    return _has_frontmatter_keys(folder)


def find_project_folder(start_path: str | os.PathLike[str], max_up: int = 6) -> Path | None:
    path = Path(start_path)
    if not path.is_dir():
        path = path.parent
    for _ in range(max_up + 1):
        if _qualifies(path):
            return path
        parent = path.parent
        if parent == path:
            break
        path = parent
    return None


def _prefill_fields(cpr: dict, so_match: dict, source: str = "cpr") -> dict:
    fields: dict[str, dict] = {}
    for name, value in (
        ("part_name", cpr.get("part_name")),
        ("sk_pn", cpr.get("sk_pn")),
        ("sharepoint_id", cpr.get("sharepoint_id")),
        ("quantity", cpr.get("quantity")),
        ("price", cpr.get("price")),
    ):
        if value in (None, ""):
            continue
        fields[name] = {"value": value, "source": source, "locked_by_user": False}
    for name, value in (
        ("so_product_number", so_match.get("so_product_number")),
        ("so_product_name", so_match.get("so_product_name")),
        ("so_qty", so_match.get("so_qty")),
        ("so_unit_price", so_match.get("so_unit_price")),
    ):
        if value in (None, ""):
            continue
        fields[name] = {"value": value, "source": "so", "locked_by_user": False}
    return fields


def _so_match(rows: list, lines_by_number: dict, sk_pn: str, part_name: str) -> dict:
    target = normalize_pn(sk_pn)
    name = " ".join(str(part_name or "").split()).upper()
    match = None
    if target:
        for row in rows:
            if normalize_pn(row.get("cpr_sk_pn", "")) == target:
                match = row
                break
    elif name:
        for row in rows:
            if " ".join(str(row.get("cpr_part_name", "")).split()).upper() == name:
                match = row
                break
    if match is None:
        return {}
    so_match = {
        "so_row": match.get("so_row"),
        "so_product_number": match.get("so_product_number", ""),
        "so_product_name": match.get("so_product_name", ""),
        "so_qty": match.get("so_qty"),
        "so_unit_price": match.get("so_unit_price"),
        "status": match.get("status", ""),
        "note": match.get("note", ""),
    }
    number = normalize_pn(so_match["so_product_number"])
    if number and number in lines_by_number:
        so_match["line"] = lines_by_number[number]
    return so_match


def parts_from_note(custom_parts: list[dict]) -> list[dict]:
    parts: list[dict] = []
    for entry in custom_parts or []:
        if not isinstance(entry, dict):
            continue
        number = str(entry.get("part_number") or "").strip()
        if not number:
            continue
        parts.append(
            {
                "sk_pn": number,
                "sharepoint_id": str(entry.get("ape_id") or ""),
                "part_name": str(entry.get("name") or ""),
                "quantity": entry.get("qty"),
                "price": None,
            }
        )
    return parts


def merge_parts(parts_doc: dict | None, so_cpr: dict, note_parts: list[dict] | None = None) -> dict:
    doc = parts_doc if isinstance(parts_doc, dict) else {}
    existing: dict[str, dict] = {}
    for part in doc.get("parts") or []:
        key = str(part.get("part_key") or "")
        if key:
            existing[key] = part
    rows = ((so_cpr.get("check") or {}).get("rows")) or []
    lines_by_number: dict[str, dict] = {}
    for line in so_cpr.get("so_lines") or []:
        number = normalize_pn(line.get("product_number", ""))
        if number and number not in lines_by_number:
            lines_by_number[number] = line
    sources: list[tuple[dict, str]] = []
    if note_parts is None:
        sources = [(cpr, "cpr") for cpr in so_cpr.get("cpr_parts") or []]
    else:
        note_keys: set[str] = set()
        for cpr in parts_from_note(note_parts):
            key = part_key(
                str(cpr.get("sk_pn") or ""),
                str(cpr.get("sharepoint_id") or ""),
                str(cpr.get("part_name") or ""),
            )
            note_keys.add(key)
            sources.append((cpr, "note"))
        for cpr in so_cpr.get("cpr_parts") or []:
            key = part_key(
                str(cpr.get("sk_pn") or ""),
                str(cpr.get("sharepoint_id") or ""),
                str(cpr.get("part_name") or ""),
            )
            if key and key in note_keys:
                continue
            sources.append((cpr, "cpr"))
    parts: list[dict] = []
    seen: set[str] = set()
    for cpr, source in sources:
        sk_pn = str(cpr.get("sk_pn") or "")
        sharepoint_id = str(cpr.get("sharepoint_id") or "")
        part_name = str(cpr.get("part_name") or "")
        key = part_key(sk_pn, sharepoint_id, part_name)
        if not key or key in seen:
            continue
        seen.add(key)
        origin_cpr = {
            "sk_pn": sk_pn,
            "sharepoint_id": sharepoint_id,
            "part_name": part_name,
            "quantity": cpr.get("quantity"),
            "price": cpr.get("price"),
        }
        so_match = _so_match(rows, lines_by_number, sk_pn, part_name)
        origin = {
            "cpr": origin_cpr,
            "so_match": so_match,
            "check_status": so_match.get("status", ""),
            "check_note": so_match.get("note", ""),
        }
        previous = existing.get(key)
        if previous is None:
            part = {
                "part_key": key,
                "origin": origin,
                "fields": _prefill_fields(origin_cpr, so_match, source),
                "files": [],
                "status": "new",
                "sharepoint": {},
                "flags": [],
            }
        else:
            part = previous
            status = str(part.get("status") or "new")
            previous_cpr = ((part.get("origin") or {}).get("cpr")) or {}
            flags = [flag for flag in (part.get("flags") or [])
                     if flag not in ("cpr_changed", "changed_after_submission")]
            part["origin"] = origin
            if previous_cpr != origin_cpr:
                flags.append("cpr_changed")
                if status == "submitted":
                    flags.append("changed_after_submission")
            part["flags"] = flags
            if status == "stale":
                part["status"] = "draft" if part.get("fields") else "new"
        parts.append(part)
    for key, part in existing.items():
        if key in seen:
            continue
        part["status"] = "stale"
        parts.append(part)
    return {
        "schema_version": SCHEMA_VERSION,
        "based_on_run_id": so_cpr.get("run_id", ""),
        "parts": parts,
    }
