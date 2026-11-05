"""
KiCad .kicad_sch parser -> PCBSchemaGen topology snapshot format.

Converts KiCad 9 schematic files (s-expression format) into the topology
snapshot dict used by the PCBSchemaGen verification pipeline.

Usage:
    from kicad_parser import snapshot_from_kicad_sch, snapshot_from_kicad_sch_file

    snap = snapshot_from_kicad_sch_file("path/to/design.kicad_sch")
    snap = snapshot_from_kicad_sch(open("design.kicad_sch").read())

Output format matches extract_skidl_design.py:
    {
        "components": [
            {
                "ref": "U1",
                "part_id": "RP2040",
                "value": "RP2040",
                "pins": [
                    {"pin_id": "1", "pin_name": "VDD", "net": "VCC_3V3"},
                    ...
                ]
            }, ...
        ],
        "nets": [
            {
                "name": "VCC_3V3",
                "endpoints": [
                    {"ref": "U1", "pin_id": "1", "pin_name": "VDD"},
                    ...
                ]
            }, ...
        ]
    }
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Coordinate tolerance for matching pin positions to wire/label positions.
# KiCad uses millimetre coordinates; 0.01 mm accounts for floating-point drift.
# ---------------------------------------------------------------------------
_COORD_TOL = 0.01


def _close(a: float, b: float) -> bool:
    """Check whether two coordinates are close enough to be considered equal."""
    return abs(a - b) < _COORD_TOL


def _coord_key(x: float, y: float) -> Tuple[int, int]:
    """Quantise a coordinate pair to an integer grid for dict lookups.

    We round to the nearest 0.01 mm (10 um) which is well within the KiCad
    grid snap granularity.
    """
    return (round(x * 100), round(y * 100))


def _point_on_segment(px: float, py: float,
                       x0: float, y0: float,
                       x1: float, y1: float,
                       tol: float = _COORD_TOL) -> bool:
    """Check if point (px, py) lies on the line segment from (x0, y0) to (x1, y1).

    KiCad wires are always axis-aligned (horizontal or vertical), so we
    optimise for that common case but also handle diagonal segments.
    """
    # Quick bounding-box check.
    min_x, max_x = (min(x0, x1) - tol, max(x0, x1) + tol)
    min_y, max_y = (min(y0, y1) - tol, max(y0, y1) + tol)
    if not (min_x <= px <= max_x and min_y <= py <= max_y):
        return False

    # For axis-aligned segments, the bounding-box check is sufficient.
    dx, dy = x1 - x0, y1 - y0
    length_sq = dx * dx + dy * dy
    if length_sq < tol * tol:
        # Degenerate (zero-length) segment.
        return _close(px, x0) and _close(py, y0)

    # Horizontal segment.
    if abs(dy) < tol:
        return _close(py, y0)
    # Vertical segment.
    if abs(dx) < tol:
        return _close(px, x0)

    # General case: check distance from point to segment.
    cross = abs(dx * (py - y0) - dy * (px - x0))
    length = math.sqrt(length_sq)
    return (cross / length) < tol


# ===================================================================
# Shared connectivity builder
# ===================================================================

def _build_snapshot(
    components: List[dict],
    power_refs: Dict[str, str],
    coord_to_pins: Dict[Tuple[int, int], List[Tuple[str, str, str]]],
    wire_segments: List[Tuple[float, float, float, float]],
    junction_coords: List[Tuple[float, float]],
    label_items: List[Tuple[float, float, str]],
    global_label_items: List[Tuple[float, float, str]],
    hierarchical_label_items: List[Tuple[float, float, str]],
) -> dict:
    """Build the topology snapshot from extracted schematic data.

    This function is shared by the kiutils and regex parsers. It performs:
    1. Wire connectivity via Union-Find (including pin-on-wire detection)
    2. Net name assignment from labels and power symbols
    3. Final snapshot assembly

    Args:
        components: List of component dicts (ref, part_id, value, pins=[]).
        power_refs: Mapping from power-symbol reference to net name.
        coord_to_pins: Pin-tip coordinates -> list of (ref, pin_id, pin_name).
        wire_segments: List of (x0, y0, x1, y1) wire segments.
        junction_coords: List of (x, y) junction positions.
        label_items: List of (x, y, name) for local labels.
        global_label_items: List of (x, y, name) for global labels.
        hierarchical_label_items: List of (x, y, name) for hierarchical labels.

    Returns:
        Topology snapshot dict with ``components`` and ``nets``.
    """
    # ------------------------------------------------------------------
    # 1. Union-Find data structure.
    # ------------------------------------------------------------------
    parent: Dict[Tuple[int, int], Tuple[int, int]] = {}

    def _find(k: Tuple[int, int]) -> Tuple[int, int]:
        while parent.get(k, k) != k:
            parent[k] = parent.get(parent[k], parent[k])
            k = parent[k]
        return k

    def _union(a: Tuple[int, int], b: Tuple[int, int]) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[ra] = rb

    # Register all pin coordinates.
    for key in coord_to_pins:
        parent.setdefault(key, key)

    # ------------------------------------------------------------------
    # 2. Process wire segments: connect endpoints + detect pins on wires.
    # ------------------------------------------------------------------
    for (x0, y0, x1, y1) in wire_segments:
        k0 = _coord_key(x0, y0)
        k1 = _coord_key(x1, y1)
        parent.setdefault(k0, k0)
        parent.setdefault(k1, k1)
        _union(k0, k1)

    # Pin-on-wire detection: if a pin tip lies on a wire segment (not
    # necessarily at an endpoint), union it with that segment's endpoints.
    # This handles schematics where wires pass through a pin without an
    # explicit junction or wire break at the pin coordinate.
    for pin_key in list(coord_to_pins.keys()):
        px = pin_key[0] / 100.0
        py = pin_key[1] / 100.0
        for (x0, y0, x1, y1) in wire_segments:
            # Skip if pin is already at one of the wire endpoints.
            k0 = _coord_key(x0, y0)
            k1 = _coord_key(x1, y1)
            if pin_key == k0 or pin_key == k1:
                continue
            if _point_on_segment(px, py, x0, y0, x1, y1):
                parent.setdefault(pin_key, pin_key)
                _union(pin_key, k0)
                break  # Only need to connect to one segment.

    # Register junctions.
    for (jx, jy) in junction_coords:
        k = _coord_key(jx, jy)
        parent.setdefault(k, k)
        # Union junction with any wire segment it lies on.
        for (x0, y0, x1, y1) in wire_segments:
            k0 = _coord_key(x0, y0)
            k1 = _coord_key(x1, y1)
            if k == k0 or k == k1:
                _union(k, k0)
                break
            if _point_on_segment(jx, jy, x0, y0, x1, y1):
                _union(k, k0)
                break

    # ------------------------------------------------------------------
    # 3. Assign net names from labels and power symbols.
    # ------------------------------------------------------------------
    label_coords: Dict[str, List[Tuple[int, int]]] = defaultdict(list)

    all_label_items = (
        list(label_items)
        + list(global_label_items)
        + list(hierarchical_label_items)
    )
    for (lx, ly, name) in all_label_items:
        k = _coord_key(lx, ly)
        parent.setdefault(k, k)
        label_coords[name].append(k)
        # Also connect label to any wire segment it lies on.
        for (x0, y0, x1, y1) in wire_segments:
            k0 = _coord_key(x0, y0)
            k1 = _coord_key(x1, y1)
            if k == k0 or k == k1:
                _union(k, k0)
                break
            if _point_on_segment(lx, ly, x0, y0, x1, y1):
                _union(k, k0)
                break

    # Power symbols: each power ref contributes its pin coords under the
    # power net name.
    for ref, net_name in power_refs.items():
        for key, pin_list in coord_to_pins.items():
            for (pref, _pnum, _pname) in pin_list:
                if pref == ref:
                    label_coords[net_name].append(key)

    # Union all coordinates sharing the same label text.
    for _name, keys in label_coords.items():
        for i in range(1, len(keys)):
            _union(keys[0], keys[i])

    # Build net_name_for_root.
    net_name_for_root: Dict[Tuple[int, int], str] = {}
    for name, keys in label_coords.items():
        if keys:
            root = _find(keys[0])
            net_name_for_root[root] = name

    # ------------------------------------------------------------------
    # 4. Auto-name unnamed nets that have at least one pin endpoint.
    # ------------------------------------------------------------------
    root_to_pins: Dict[Tuple[int, int], List[Tuple[str, str, str]]] = defaultdict(list)
    for key, pin_list in coord_to_pins.items():
        root = _find(key)
        root_to_pins[root].extend(pin_list)

    auto_idx = 0
    for root, pins in root_to_pins.items():
        if root not in net_name_for_root and len(pins) >= 1:
            net_name_for_root[root] = f"Net__auto_{auto_idx}"
            auto_idx += 1

    # ------------------------------------------------------------------
    # 5. Build the final snapshot.
    # ------------------------------------------------------------------
    comp_by_ref: Dict[str, dict] = {c["ref"]: c for c in components}
    nets_map: Dict[str, dict] = {}

    for key, pin_list in coord_to_pins.items():
        root = _find(key)
        net_name = net_name_for_root.get(root)
        if net_name is None:
            continue

        for (ref, pin_id, pin_name) in pin_list:
            # Skip power symbol pseudo-components.
            if ref not in comp_by_ref:
                continue

            comp_by_ref[ref]["pins"].append({
                "pin_id": pin_id,
                "pin_name": pin_name,
                "net": net_name,
            })

            nets_map.setdefault(net_name, {
                "name": net_name,
                "endpoints": [],
            })["endpoints"].append({
                "ref": ref,
                "pin_id": pin_id,
                "pin_name": pin_name,
            })

    # Mark unconnected pins with net=None.
    for comp in components:
        connected_pin_ids = {p["pin_id"] for p in comp["pins"]}
        # The caller should add unconnected pins after this function returns
        # if they have access to the full pin list.
        # (Handled below in each parser's wrapper.)

    return {"components": components, "nets": list(nets_map.values())}


# ===================================================================
# kiutils-based parser (primary path)
# ===================================================================

def _parse_with_kiutils(content: str) -> dict:
    """Parse schematic content using the kiutils library."""
    from kiutils.schematic import Schematic
    from kiutils.utils import sexpr

    parsed = sexpr.parse_sexp(content)
    sch = Schematic.from_sexpr(parsed)

    # ------------------------------------------------------------------
    # 1. Build a lookup from library entry name -> per-unit pin defs
    #    lib_pin_map[entryName] = {unit_id: [SymbolPin, ...]}
    # ------------------------------------------------------------------
    lib_pin_map: Dict[str, Dict[int, list]] = {}
    lib_is_power: Dict[str, bool] = {}
    for ls in sch.libSymbols:
        entry = ls.entryName
        lib_is_power[entry] = ls.isPower
        unit_pins: Dict[int, list] = {}
        # Pins can live on the top-level symbol or in sub-unit symbols.
        if ls.pins:
            unit_pins.setdefault(0, []).extend(ls.pins)
        for unit_sym in ls.units:
            uid = unit_sym.unitId
            if unit_sym.pins:
                unit_pins.setdefault(uid, []).extend(unit_sym.pins)
        lib_pin_map[entry] = unit_pins

    # ------------------------------------------------------------------
    # 2. For each schematic symbol instance, compute the absolute (x,y) of
    #    every pin tip and record pin metadata.
    # ------------------------------------------------------------------
    coord_to_pins: Dict[Tuple[int, int], List[Tuple[str, str, str]]] = defaultdict(list)
    components: List[dict] = []
    power_refs: Dict[str, str] = {}

    for sym in sch.schematicSymbols:
        ref = ""
        value = ""
        for prop in sym.properties:
            if prop.key == "Reference":
                ref = prop.value
            elif prop.key == "Value":
                value = prop.value

        entry_name = sym.entryName
        is_power = lib_is_power.get(entry_name, False)

        if ref.startswith("#FLG"):
            # --- B7 round-3 fix -------------------------------------------------
            # PWR_FLAG-style power-flag symbols (#FLG*) are per-net KiCad ERC
            # helper markers ("this net has a driver, do not warn about an
            # unpowered pin"). They are NOT a real component and, critically,
            # different placements of a #FLG symbol across a schematic are NOT
            # the same electrical net just because they share the literal Value
            # text (commonly "PWR_FLAG" for every instance). The original code
            # routed #FLG refs through the same `power_refs` path as real power
            # symbols (#PWR*), which caused every #FLG instance on a board to be
            # unioned into ONE global net via the shared-label-text union step
            # below -- silently short-circuiting unrelated nets together and
            # producing spurious Layer-1 VDD/GND-short / role-conflict errors.
            # Fix: drop #FLG refs entirely -- no component entry, no net-name
            # contribution. Whatever real net a flag is attached to already gets
            # its name from the genuine label/power-symbol/auto-naming on that
            # same wire; the flag itself carries no net-identity information.
            # --------------------------------------------------------------------
            continue
        elif is_power or ref.startswith("#PWR"):
            power_refs[ref] = value
        else:
            components.append({
                "ref": ref,
                "part_id": entry_name,
                "value": value,
                "pins": [],
            })

        # Instance transform.
        sx = sym.position.X
        sy = sym.position.Y
        angle_deg = sym.position.angle if sym.position.angle else 0.0
        mirror = sym.mirror

        inst_unit = sym.unit or 1

        entry_pins = lib_pin_map.get(entry_name, {})
        relevant_pins = list(entry_pins.get(0, []))
        relevant_pins.extend(entry_pins.get(inst_unit, []))

        inst_pin_numbers = set(sym.pins.keys()) if sym.pins else None

        for lib_pin in relevant_pins:
            pin_num = str(lib_pin.number)
            pin_name = str(lib_pin.name) if lib_pin.name else ""

            if inst_pin_numbers is not None and pin_num not in inst_pin_numbers:
                continue

            # Compute absolute pin tip position.
            px, py = lib_pin.position.X, lib_pin.position.Y

            if mirror is not None:
                m = str(mirror).lower()
                if "x" in m:
                    py = -py
                if "y" in m:
                    px = -px

            angle_rad = math.radians(angle_deg)
            cos_a = math.cos(-angle_rad)
            sin_a = math.sin(-angle_rad)
            abs_x = sx + px * cos_a - py * sin_a
            abs_y = sy + px * sin_a + py * cos_a

            key = _coord_key(abs_x, abs_y)
            coord_to_pins[key].append((ref, pin_num, pin_name))

    # ------------------------------------------------------------------
    # 3. Collect wire segments, junctions, labels.
    # ------------------------------------------------------------------
    wire_segments: List[Tuple[float, float, float, float]] = []
    for gi in sch.graphicalItems:
        typ = getattr(gi, "type", None)
        if typ != "wire":
            continue
        points = gi.points
        for i in range(len(points) - 1):
            wire_segments.append((
                points[i].X, points[i].Y,
                points[i + 1].X, points[i + 1].Y,
            ))

    junction_coords = [(j.position.X, j.position.Y) for j in sch.junctions]

    label_items = [(lbl.position.X, lbl.position.Y, lbl.text)
                   for lbl in sch.labels]
    global_label_items = [(gl.position.X, gl.position.Y, gl.text)
                          for gl in sch.globalLabels]
    hierarchical_label_items = [(hl.position.X, hl.position.Y, hl.text)
                                for hl in sch.hierarchicalLabels]

    # ------------------------------------------------------------------
    # 4. Build snapshot using shared builder.
    # ------------------------------------------------------------------
    snapshot = _build_snapshot(
        components=components,
        power_refs=power_refs,
        coord_to_pins=coord_to_pins,
        wire_segments=wire_segments,
        junction_coords=junction_coords,
        label_items=label_items,
        global_label_items=global_label_items,
        hierarchical_label_items=hierarchical_label_items,
    )

    # ------------------------------------------------------------------
    # 5. Add unconnected pin entries (net=None).
    # ------------------------------------------------------------------
    comp_by_ref = {c["ref"]: c for c in snapshot["components"]}
    for sym in sch.schematicSymbols:
        sym_ref = ""
        for prop in sym.properties:
            if prop.key == "Reference":
                sym_ref = prop.value
        if sym_ref not in comp_by_ref:
            continue
        comp = comp_by_ref[sym_ref]
        connected_pin_ids = {p["pin_id"] for p in comp["pins"]}

        entry_name = sym.entryName
        inst_unit = sym.unit or 1
        entry_pins = lib_pin_map.get(entry_name, {})
        all_lib_pins = list(entry_pins.get(0, []))
        all_lib_pins.extend(entry_pins.get(inst_unit, []))

        inst_pin_numbers = set(sym.pins.keys()) if sym.pins else None
        for lib_pin in all_lib_pins:
            pn = str(lib_pin.number)
            if inst_pin_numbers is not None and pn not in inst_pin_numbers:
                continue
            if pn not in connected_pin_ids:
                comp["pins"].append({
                    "pin_id": pn,
                    "pin_name": str(lib_pin.name) if lib_pin.name else "",
                    "net": None,
                })

    return snapshot


# ===================================================================
# Fallback: regex/s-expression based parser (if kiutils not available)
# ===================================================================

def _parse_sexp(text: str) -> list:
    """Minimal recursive-descent s-expression parser.

    Returns a nested list structure. Strings are unquoted.
    """
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()]+', text)
    stack: List[list] = [[]]
    for tok in tokens:
        if tok == "(":
            new: list = []
            stack[-1].append(new)
            stack.append(new)
        elif tok == ")":
            if len(stack) > 1:
                stack.pop()
        else:
            if tok.startswith('"') and tok.endswith('"'):
                tok = tok[1:-1].replace('\\"', '"')
            stack[-1].append(tok)
    return stack[0]


def _find_nodes(sexp: list, tag: str) -> List[list]:
    """Find all sub-expressions whose first element equals *tag*."""
    results = []
    if isinstance(sexp, list):
        if sexp and sexp[0] == tag:
            results.append(sexp)
        for child in sexp:
            if isinstance(child, list):
                results.extend(_find_nodes(child, tag))
    return results


def _prop_value(sexp: list, key: str) -> Optional[str]:
    """Get a property value from a symbol s-expression."""
    for child in sexp:
        if isinstance(child, list) and len(child) >= 3:
            if child[0] == "property" and child[1] == key:
                return child[2]
    return None


def _float(s: str) -> float:
    try:
        return float(s)
    except (ValueError, TypeError):
        return 0.0


def _parse_with_regex(content: str) -> dict:
    """Fallback parser using s-expression parsing."""
    top = _parse_sexp(content)
    if not top:
        return {"components": [], "nets": []}

    sch = top[0] if isinstance(top[0], list) else top

    # ------------------------------------------------------------------
    # 1. Extract lib_symbols -> pin definitions.
    # ------------------------------------------------------------------
    lib_symbols_section = None
    for child in sch:
        if isinstance(child, list) and child and child[0] == "lib_symbols":
            lib_symbols_section = child
            break

    # lib_pin_defs[entryName][unit_id] = [(pin_number, pin_name, x, y)]
    lib_pin_defs: Dict[str, Dict[int, List[Tuple[str, str, float, float]]]] = {}
    lib_is_power: Dict[str, bool] = {}

    if lib_symbols_section:
        for sym_def in lib_symbols_section:
            if not isinstance(sym_def, list) or not sym_def or sym_def[0] != "symbol":
                continue
            lib_id = sym_def[1]
            entry_name = lib_id.split(":")[-1] if ":" in lib_id else lib_id

            is_power = False
            for child in sym_def:
                if isinstance(child, list) and child and child[0] == "power":
                    is_power = True
                elif child == "power":
                    is_power = True
            for child in sym_def:
                if isinstance(child, list) and child and child[0] == "property":
                    if len(child) >= 3 and child[1] == "ki_keywords":
                        if "power" in str(child[2]).lower():
                            is_power = True
            lib_is_power[entry_name] = is_power

            unit_pins: Dict[int, List[Tuple[str, str, float, float]]] = {}

            for child in sym_def:
                if not isinstance(child, list) or not child or child[0] != "symbol":
                    continue
                sub_name = child[1]
                parts = sub_name.rsplit("_", 2)
                unit_id = 0
                if len(parts) >= 3:
                    try:
                        unit_id = int(parts[-2])
                    except ValueError:
                        unit_id = 0

                for pin_node in _find_nodes(child, "pin"):
                    pin_number = ""
                    pin_name = ""
                    px, py = 0.0, 0.0
                    for sub in pin_node:
                        if isinstance(sub, list):
                            if sub[0] == "at" and len(sub) >= 3:
                                px = _float(sub[1])
                                py = _float(sub[2])
                            elif sub[0] == "number" and len(sub) >= 2:
                                pin_number = str(sub[1])
                            elif sub[0] == "name" and len(sub) >= 2:
                                pin_name = str(sub[1])
                    if pin_number:
                        unit_pins.setdefault(unit_id, []).append(
                            (pin_number, pin_name, px, py)
                        )

            lib_pin_defs[entry_name] = unit_pins

    # ------------------------------------------------------------------
    # 2. Extract symbol instances (NOT inside lib_symbols).
    # ------------------------------------------------------------------
    instance_nodes = []
    for child in sch:
        if isinstance(child, list) and child and child[0] == "symbol":
            instance_nodes.append(child)

    coord_to_pins: Dict[Tuple[int, int], List[Tuple[str, str, str]]] = defaultdict(list)
    components: List[dict] = []
    power_refs: Dict[str, str] = {}

    for inst in instance_nodes:
        ref = _prop_value(inst, "Reference") or ""
        value = _prop_value(inst, "Value") or ""

        lib_id = ""
        for child in inst:
            if isinstance(child, list) and child and child[0] == "lib_id":
                lib_id = child[1] if len(child) >= 2 else ""
                break
        entry_name = lib_id.split(":")[-1] if ":" in lib_id else lib_id

        sx, sy, angle_deg = 0.0, 0.0, 0.0
        mirror_str = ""
        for child in inst:
            if isinstance(child, list) and child and child[0] == "at" and len(child) >= 3:
                sx = _float(child[1])
                sy = _float(child[2])
                if len(child) >= 4:
                    angle_deg = _float(child[3])
            elif isinstance(child, list) and child and child[0] == "mirror":
                mirror_str = child[1] if len(child) >= 2 else ""

        inst_unit = 1
        for child in inst:
            if isinstance(child, list) and child and child[0] == "unit":
                inst_unit = int(_float(child[1])) if len(child) >= 2 else 1

        inst_pin_numbers = set()
        for child in inst:
            if isinstance(child, list) and child and child[0] == "pin":
                if len(child) >= 2 and isinstance(child[1], str):
                    inst_pin_numbers.add(child[1])

        is_power = lib_is_power.get(entry_name, False)
        if ref.startswith("#FLG"):
            # --- B7 round-3 fix -------------------------------------------------
            # PWR_FLAG-style power-flag symbols (#FLG*) are per-net KiCad ERC
            # helper markers ("this net has a driver, do not warn about an
            # unpowered pin"). They are NOT a real component and, critically,
            # different placements of a #FLG symbol across a schematic are NOT
            # the same electrical net just because they share the literal Value
            # text (commonly "PWR_FLAG" for every instance). The original code
            # routed #FLG refs through the same `power_refs` path as real power
            # symbols (#PWR*), which caused every #FLG instance on a board to be
            # unioned into ONE global net via the shared-label-text union step
            # below -- silently short-circuiting unrelated nets together and
            # producing spurious Layer-1 VDD/GND-short / role-conflict errors.
            # Fix: drop #FLG refs entirely -- no component entry, no net-name
            # contribution. Whatever real net a flag is attached to already gets
            # its name from the genuine label/power-symbol/auto-naming on that
            # same wire; the flag itself carries no net-identity information.
            # --------------------------------------------------------------------
            continue
        elif is_power or ref.startswith("#PWR"):
            power_refs[ref] = value
        else:
            components.append({
                "ref": ref,
                "part_id": entry_name,
                "value": value,
                "pins": [],
            })

        entry_pins = lib_pin_defs.get(entry_name, {})
        all_pins = list(entry_pins.get(0, []))
        all_pins.extend(entry_pins.get(inst_unit, []))

        for (pin_num, pin_name, px, py) in all_pins:
            if inst_pin_numbers and pin_num not in inst_pin_numbers:
                continue

            if "x" in mirror_str.lower():
                py = -py
            if "y" in mirror_str.lower():
                px = -px

            angle_rad = math.radians(angle_deg)
            cos_a = math.cos(-angle_rad)
            sin_a = math.sin(-angle_rad)
            abs_x = sx + px * cos_a - py * sin_a
            abs_y = sy + px * sin_a + py * cos_a

            key = _coord_key(abs_x, abs_y)
            coord_to_pins[key].append((ref, pin_num, pin_name))

    # ------------------------------------------------------------------
    # 3. Collect wire segments, junctions, labels.
    # ------------------------------------------------------------------
    wire_segments: List[Tuple[float, float, float, float]] = []
    wire_nodes = _find_nodes(sch, "wire")
    for w in wire_nodes:
        pts = _find_nodes(w, "pts")
        if not pts:
            continue
        xy_points = _find_nodes(pts[0], "xy")
        coords = []
        for xy in xy_points:
            if len(xy) >= 3:
                coords.append((_float(xy[1]), _float(xy[2])))
        for i in range(len(coords) - 1):
            wire_segments.append((coords[i][0], coords[i][1],
                                  coords[i + 1][0], coords[i + 1][1]))

    junction_coords: List[Tuple[float, float]] = []
    for j in _find_nodes(sch, "junction"):
        for child in j:
            if isinstance(child, list) and child and child[0] == "at":
                junction_coords.append((_float(child[1]), _float(child[2])))

    label_items: List[Tuple[float, float, str]] = []
    for lbl in _find_nodes(sch, "label"):
        if len(lbl) >= 2 and isinstance(lbl[1], str):
            name = lbl[1]
            for child in lbl:
                if isinstance(child, list) and child and child[0] == "at":
                    label_items.append((_float(child[1]), _float(child[2]), name))

    global_label_items: List[Tuple[float, float, str]] = []
    for gl in _find_nodes(sch, "global_label"):
        if len(gl) >= 2 and isinstance(gl[1], str):
            name = gl[1]
            for child in gl:
                if isinstance(child, list) and child and child[0] == "at":
                    global_label_items.append((_float(child[1]), _float(child[2]), name))

    hierarchical_label_items: List[Tuple[float, float, str]] = []
    for hl in _find_nodes(sch, "hierarchical_label"):
        if len(hl) >= 2 and isinstance(hl[1], str):
            name = hl[1]
            for child in hl:
                if isinstance(child, list) and child and child[0] == "at":
                    hierarchical_label_items.append((_float(child[1]), _float(child[2]), name))

    # ------------------------------------------------------------------
    # 4. Build snapshot using shared builder.
    # ------------------------------------------------------------------
    return _build_snapshot(
        components=components,
        power_refs=power_refs,
        coord_to_pins=coord_to_pins,
        wire_segments=wire_segments,
        junction_coords=junction_coords,
        label_items=label_items,
        global_label_items=global_label_items,
        hierarchical_label_items=hierarchical_label_items,
    )


# ===================================================================
# Public API
# ===================================================================

def snapshot_from_kicad_sch(kicad_sch_content: str) -> dict:
    """Parse KiCad schematic content string into topology snapshot.

    Tries kiutils first; falls back to a built-in s-expression parser if
    kiutils is not installed.

    Args:
        kicad_sch_content: Raw text content of a .kicad_sch file.

    Returns:
        Topology snapshot dict with ``components`` and ``nets`` keys,
        matching the format produced by ``extract_skidl_design.snapshot_from_circuit``.
    """
    try:
        return _parse_with_kiutils(kicad_sch_content)
    except ImportError:
        return _parse_with_regex(kicad_sch_content)
    except Exception as exc:
        # If kiutils parsing fails for any reason (e.g. unsupported format
        # version), fall through to the regex parser.
        import warnings
        warnings.warn(
            f"kiutils parsing failed ({exc}), falling back to regex parser",
            stacklevel=2,
        )
        return _parse_with_regex(kicad_sch_content)


def snapshot_from_kicad_sch_file(filepath: str) -> dict:
    """Parse a KiCad schematic file into topology snapshot.

    Args:
        filepath: Path to a .kicad_sch file.

    Returns:
        Topology snapshot dict.
    """
    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()
    return snapshot_from_kicad_sch(content)


def serialize_snapshot(snapshot: dict) -> str:
    """Serialise a topology snapshot to JSON."""
    return json.dumps(snapshot, ensure_ascii=False, indent=2)


# ===================================================================
# CLI entry point
# ===================================================================

def main() -> None:
    """Parse a .kicad_sch file and print the topology snapshot as JSON."""
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <file.kicad_sch>", file=sys.stderr)
        sys.exit(1)
    filepath = sys.argv[1]
    snapshot = snapshot_from_kicad_sch_file(filepath)
    print(serialize_snapshot(snapshot))


if __name__ == "__main__":
    main()
