"""
utilities.py - per-device utilities (air, water, E-STOP, gases) for the top-down diagram.

The DRD and the power model carry no air / water / E-STOP data, so the rows are
seeded from small keyword hints and then edited by the user.
"""

from __future__ import annotations

import re

from ..csv_io import UtilityRow

HINTS = {
    "air": ("air_psi", "80"),
    "pneumatic": ("air_psi", "80"),
    "water": ("water", "Water"),
    "e-stop": ("estop", True),
    "estop": ("estop", True),
    "emergency stop": ("estop", True),
}

_AIR_RE = re.compile(r"\bair\b")


def _hints(d):
    txt = " ".join([d.name or "", d.notes or "", d.comm_cable or "",
                    d.power_cable or ""]).lower()
    out = {}
    for kw, (fld, val) in HINTS.items():
        hit = bool(_AIR_RE.search(txt)) if kw == "air" else kw in txt
        if hit:
            out[fld] = val
    return out


def default_utilities(model) -> dict:
    """One row per device that is not on-deck, pre-filled from the keyword hints."""
    out = {}
    for d in model.devices:
        if d.category == "on_deck":
            continue
        row = UtilityRow(device_id=d.id)
        for fld, val in _hints(d).items():
            setattr(row, fld, val)
        if d.category == "pipettor":
            row.estop = True
        out[d.id] = row
    return out


def _rows(existing):
    if not existing:
        return []
    if isinstance(existing, dict):
        return [r for r in existing.values() if r is not None]
    return [r for r in existing if r is not None]


def merge_utilities(model, existing=None) -> dict:
    """Defaults overlaid with the existing rows (existing wins), ids no longer
    in the model dropped."""
    rows = default_utilities(model)
    for row in _rows(existing):
        if row.device_id in rows:
            rows[row.device_id] = row
    return rows


def utilities_from_model(model) -> dict:
    return {u.device_id: u for u in model.utilities}


def utilities_to_model(model, util_dict):
    model.utilities = [util_dict[d.id] for d in model.devices if d.id in util_dict]
