"""B7 round-2: converter-side canonicalization rules.

IMPORTANT: this module touches ONLY the snapshot dict produced by
kicad_parser.snapshot_from_kicad_sch(), BEFORE it is handed to
build_topology.augment_snapshot() / verification_v2.verify_circuit().
Nothing in exp/c0_env/task/verification_v2/*.py or
exp/c0_env/task/topo/build_topology.py or topo/kg_loader.py is imported-and-
modified, subclassed to change behavior, or monkeypatched. This module is a
pure pre-processing step living entirely on the "converter" side, exactly as
instructed.

All rules below were calibrated empirically against the 165 matched boards
(see round2/survey_evidence.py and round2/survey_kg_fuzzy.py) rather than
guessed -- see round-2 section of 15_B7_results.md for the supporting
frequency tables.
"""
import re
from collections import Counter, defaultdict


# =====================================================================
# Rule 1: net-name canonicalization (GND alias + supply spelling cleanup)
# =====================================================================
#
# Ground class: any net name matching one of these (case-insensitive, after
# stripping non [A-Z0-9_] characters) is renamed to the single canonical
# string "GND". This does NOT change wire connectivity / union-find grouping
# computed by kicad_parser -- it only relabels net-name STRINGS, which is
# exactly the representation verification_v2's Layer-1/Layer-2 checks key
# on. If, after this relabeling, a canonical "GND" bucket ends up holding
# both a supply_vdd-role pin and a supply_gnd-role pin, that is preserved
# and reported as a real conflict (per instruction: never wash out a
# genuine VDD/GND short).
GND_EXACT_ALIASES = {
    "GND", "GROUND", "GNDA", "GNDD", "GNDP", "GNDS", "AGND", "DGND", "PGND",
    "SGND", "MGND", "CGND", "GNDREF", "GNDPWR", "GNDG", "GND1", "GND2", "GND3",
    "VSS", "VSSA", "VSSD", "VSSIO", "0V", "0V0", "0V00", "EARTH", "CHASSIS",
    "COM", "COMMON", "RTN", "RETURN", "PE", "GND_C",
}
GND_REGEX = re.compile(
    r'^(?:[A-Z0-9]*_)?(?:A|D|P|S|M|C)?GND(?:_[A-Z0-9]*)?$'
    r'|^0+V0*$'
    r'|^VSS[A-Z0-9_]*$'
)


def _norm_token(name):
    return re.sub(r'[^A-Z0-9_]', '', name.upper())


def canon_gnd_name(name):
    """Return 'GND' if name is a recognized ground-alias spelling, else None."""
    if not name:
        return None
    norm = _norm_token(name)
    if norm in GND_EXACT_ALIASES or GND_REGEX.match(norm):
        return "GND"
    return None


# Supply class: we deliberately do NOT collapse every supply-ish name into a
# single literal net string the way we do for ground. Reason (documented
# deviation from a literal "unify all into one supply bucket" reading of the
# instruction, explained in 15_B7_results.md): a real board legitimately
# carries multiple, DIFFERENT supply rails at once (+3.3V, +5V, +12V, VBUS).
# Merging their net-name strings into one bucket would make Layer-1's
# check_vdd_gnd_disjoint / Layer-2's decoupling-cap search treat two
# genuinely different rails as the same net, which is a false ACCEPT risk
# symmetric to (and just as unwanted as) a false REJECT. Instead we only
# normalize spelling/case/formatting NOISE within what is provably the same
# nominal rail:
#   - VCC / VDD / VBUS / VIN (bare tokens, case-insensitive) -> normalized to
#     their own canonical uppercase spelling (fixes stray case, e.g. "Vin").
#   - Numeric voltage rails ("+3.3V", "3.3V", "3V3", "VCC_3V3") are
#     normalized to a single "<n>V<frac>" token per distinct voltage value
#     (e.g. "3V3", "5V0", "12V0") -- same voltage, different spelling, is
#     merged; different voltages are never merged with each other.
SUPPLY_BARE_TOKENS = {"VCC", "VDD", "VBUS", "VIN"}


def canon_supply_name(name):
    """Return a canonicalized supply-rail token, or None if unrecognized."""
    if not name:
        return None
    norm = _norm_token(name)
    if norm in SUPPLY_BARE_TOKENS:
        return norm
    s = name.upper().strip().lstrip('+')
    m = re.fullmatch(r'(\d+)\.(\d+)V', s)
    if m:
        return f"{m.group(1)}V{m.group(2)}"
    m = re.fullmatch(r'(\d+)V(\d+)', s)
    if m:
        return f"{m.group(1)}V{m.group(2)}"
    m = re.fullmatch(r'(\d+)V0?', s)
    if m:
        return f"{m.group(1)}V0"
    # "VCC_3V3" / "VDD_3.3V" style: only accept if it embeds an exact numeric
    # voltage token; canonical form is the numeric token alone (same rail,
    # regardless of which supply-token prefix labeled it).
    m2 = re.search(r'(\d+)[.,](\d+)V', s)
    if m2:
        return f"{m2.group(1)}V{m2.group(2)}"
    m2 = re.search(r'(\d+)V(\d+)(?:_|$)', s)
    if m2:
        return f"{m2.group(1)}V{m2.group(2)}"
    return None


def apply_net_canonicalization(snapshot):
    """Rename net-name strings in-place per the rules above. Merges nets that
    canonicalize to the same string (endpoints concatenated, deduped).
    Returns stats dict for audit / reporting."""
    rename_map = {}
    gnd_merged_from = set()
    supply_merged_from = set()

    original_names = {n.get("name") for n in snapshot.get("nets", [])}
    for name in original_names:
        g = canon_gnd_name(name)
        if g:
            rename_map[name] = g
            if g != name:
                gnd_merged_from.add(name)
            continue
        s = canon_supply_name(name)
        if s:
            rename_map[name] = s
            if s != name:
                supply_merged_from.add(name)

    if not rename_map:
        return {
            "n_gnd_aliases_renamed": 0, "n_supply_aliases_renamed": 0,
            "gnd_renames": [], "supply_renames": [],
        }

    # Rebuild nets list, merging endpoints under the canonical name.
    new_nets = {}
    for net in snapshot.get("nets", []):
        old_name = net.get("name")
        new_name = rename_map.get(old_name, old_name)
        bucket = new_nets.setdefault(new_name, {"name": new_name, "endpoints": []})
        seen = {(e.get("ref"), e.get("pin_id")) for e in bucket["endpoints"]}
        for ep in net.get("endpoints", []):
            key = (ep.get("ref"), ep.get("pin_id"))
            if key not in seen:
                bucket["endpoints"].append(ep)
                seen.add(key)
    snapshot["nets"] = list(new_nets.values())

    # Rewrite each component pin's "net" field.
    for comp in snapshot.get("components", []):
        for pin in comp.get("pins", []):
            if pin.get("net") in rename_map:
                pin["net"] = rename_map[pin["net"]]

    return {
        "n_gnd_aliases_renamed": len(gnd_merged_from),
        "n_supply_aliases_renamed": len(supply_merged_from),
        "gnd_renames": sorted(gnd_merged_from),
        "supply_renames": sorted(supply_merged_from),
    }


# =====================================================================
# Rule 2: generic-passive part_id canonicalization (-> "C" / "R" / "L")
# =====================================================================
#
# Layer-2 (subcategory templates) hardcodes exact string checks
# `part_id == "C"` / `part_id == "R"` for decoupling-cap / pull-up-resistor
# detection (see verification_v2/layer2_subcat_templates.py, unchanged).
# SKiDL-generated designs (what the verifier was built against) always use
# the bare "C"/"R"/"L" part_id for generic passives; real KiCad schematics
# scraped from GitHub use dozens of naming variants for the exact same
# generic "Device:C"/"Device:R"/"Device:L" symbols (C_Small, C_Polarized,
# R_US, 0603C, "capasitor1mikro" typo, etc.) -- see round2/survey_evidence.py
# for the full frequency table over the 165 boards. We ONLY rename when
# BOTH conditions hold:
#   (a) the component has exactly 2 pins (excludes 3-pin potentiometers /
#       resistor networks / trimmers, which are NOT generic 2-terminal
#       passives and must not be silently reduced to "R"), AND
#   (b) part_id positively matches a whitelisted KiCad "Device:" library
#       generic-passive naming convention, OR an unambiguous
#       value+footprint / typo pattern observed in this corpus.
# This is an opt-in whitelist (not a "starts with C" blacklist-style guess)
# specifically to avoid ever mis-renaming a real IC (e.g. "CH340C",
# "CY7C68013A", "CAT24C128" all start with "C" but are obviously not
# capacitors and are correctly never matched below).
CAP_PREFIXES = ("C_Small", "C_Polarized", "CP", "CAP", "Csmall")
RES_PREFIXES = ("R_US", "R_Small", "Resistor", "R_Shunt")
IND_PREFIXES = ("L_Small", "L_Core", "Choke")

CAP_REGEX = re.compile(r'(?i)capa[cs]itor|^\d{3,4}C$|^C[\s_]?small$')
RES_REGEX = re.compile(r'^\d{3,4}R$|^R_[0-9][0-9A-Za-z.]*_\d{3,4}$')
RESCUE_STRIP_RE = re.compile(r'(?i)[-_](?:device[-_]?)?zooids[-_]rescue.*$')


def _strip_rescue_suffix(name):
    """KiCad 'rescue' libraries append a suffix like
    '-Device-Zooids-rescue-Zooids-rescue' when a referenced library is
    missing at open-time. Strip it before pattern matching."""
    stripped = RESCUE_STRIP_RE.sub('', name)
    return stripped if stripped != name and stripped else name


def canon_passive_part_id(raw_part_id, n_pins):
    """Return ('C'|'R'|'L', matched_via) or (None, None)."""
    if n_pins != 2:
        return None, None
    name = raw_part_id
    for candidate in (name, _strip_rescue_suffix(name)):
        if candidate == "C" or candidate.startswith(CAP_PREFIXES) or CAP_REGEX.search(candidate):
            return "C", candidate
        if candidate == "R" or candidate.startswith(RES_PREFIXES) or RES_REGEX.match(candidate):
            return "R", candidate
        if candidate == "L" or candidate.startswith(IND_PREFIXES):
            return "L", candidate
    return None, None


def apply_passive_canonicalization(snapshot):
    stats = Counter()
    examples = defaultdict(set)
    for comp in snapshot.get("components", []):
        n_pins = len(comp.get("pins", []))
        canon, matched_via = canon_passive_part_id(comp.get("part_id", ""), n_pins)
        if canon and canon != comp.get("part_id"):
            comp["part_id_raw"] = comp.get("part_id")
            examples[canon].add(comp["part_id_raw"])
            comp["part_id"] = canon
            stats[canon] += 1
    return {
        "n_capacitors_canon": stats["C"],
        "n_resistors_canon": stats["R"],
        "n_inductors_canon": stats["L"],
        "examples": {k: sorted(v) for k, v in examples.items()},
    }


# =====================================================================
# Rule 3: KG part-number matching enhancement (case + safe-suffix folding)
# =====================================================================
#
# Only case-insensitive exact matching and stripping of SAFE,
# non-pinout-affecting distributor / tape-and-reel suffixes are attempted.
# We deliberately do NOT strip package-code suffixes (e.g. the trailing
# letters that distinguish a 100-pin vs 144-pin variant of "the same"
# part number), because different packages of the same base part number
# routinely have different pin COUNTS and pin NUMBERING -- fuzzy-matching
# across those would silently apply the wrong pin_roles table (a
# correctness bug, not a naming fix). See round2/survey_kg_fuzzy.py for the
# empirical yield of this rule on the 165-board corpus.
SAFE_SUFFIXES = [
    "-TR", "-T", "-R", "-ND", "-CT-ND", "-01", "-E4", "-7", "-7F", "-13", "_TR",
]


def _safe_suffix_candidates(name):
    candidates = {name}
    s = name
    changed = True
    while changed:
        changed = False
        for suf in SAFE_SUFFIXES:
            if s.upper().endswith(suf.upper()) and len(s) > len(suf) + 2:
                s2 = s[: -len(suf)]
                candidates.add(s2)
                s = s2
                changed = True
                break
    return candidates


def apply_kg_fuzzy_resolution(snapshot, kg_store):
    """For components whose exact part_id is not in the KG, try
    case-insensitive and safe-suffix-stripped matches. Overwrites
    comp['part_id'] with the resolved canonical KG id string (keeps
    comp['part_id_raw'] for audit) so that the unmodified
    build_topology.augment_snapshot() / kg_loader.KGStore lookups (which do
    only exact-string matching) pick up the right entry."""
    kg_ids_lower = {i.lower(): i for i in kg_store.kg_component_map.keys()}
    n_case = 0
    n_suffix = 0
    resolved_examples = []
    for comp in snapshot.get("components", []):
        pid = comp.get("part_id", "")
        if not pid or kg_store.has_component(pid):
            continue
        if pid.lower() in kg_ids_lower and kg_ids_lower[pid.lower()] != pid:
            matched = kg_ids_lower[pid.lower()]
            comp["part_id_raw"] = pid
            comp["part_id"] = matched
            n_case += 1
            resolved_examples.append((pid, matched, "case"))
            continue
        found = None
        for cand in _safe_suffix_candidates(pid):
            if cand.lower() in kg_ids_lower:
                found = kg_ids_lower[cand.lower()]
                break
        if found:
            comp["part_id_raw"] = pid
            comp["part_id"] = found
            n_suffix += 1
            resolved_examples.append((pid, found, "suffix"))
    return {
        "n_kg_resolved_case": n_case,
        "n_kg_resolved_suffix": n_suffix,
        "examples": resolved_examples,
    }
