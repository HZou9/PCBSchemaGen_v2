"""Auto-trigger design rules based on selected component attributes.

Reads design_rules.yaml and kg_component.json to determine which rules
to inject into the LLM prompt based on the components selected in Stage 1.
"""

import json
import os
import yaml


_RULES = None
_KG = None
PASSIVE_IDS = {"R", "C", "L", "D", "C_film"}


def _load_rules():
    global _RULES
    if _RULES is not None:
        return _RULES
    path = os.path.join(os.path.dirname(__file__), "design_rules.yaml")
    with open(path) as f:
        _RULES = yaml.safe_load(f)
    return _RULES


def _load_kg():
    global _KG
    if _KG is not None:
        return _KG
    path = os.path.join(os.path.dirname(__file__), "..", "kg_component.json")
    path = os.path.abspath(path)
    with open(path) as f:
        data = json.load(f)
    _KG = {c["id"]: c for c in data.get("components", [])}
    return _KG


def _disabled_rule_names():
    """Rule names listed in PCBSG_DISABLE_RULES (comma-separated) are not injected.

    Example: PCBSG_DISABLE_RULES=skidl_syntax_reference removes the in-context SKiDL
    example (the no-ICL ablation).
    """
    raw = os.environ.get("PCBSG_DISABLE_RULES", "")
    names = {n.strip() for n in raw.split(",") if n.strip()}
    rules = _load_rules()
    known = {r["name"] for group in ("universal", "triggered") for r in rules.get(group, [])}
    unknown = names - known
    if unknown:
        raise ValueError(f"PCBSG_DISABLE_RULES has unknown rule names: {sorted(unknown)}")
    return names


def get_universal_rules():
    """Return universal rules text (always injected, goes in system message)."""
    rules = _load_rules()
    disabled = _disabled_rule_names()
    lines = []
    for rule in rules.get("universal", []):
        if rule.get("name") in disabled:
            continue
        lines.append(rule["content"].strip())
    return "\n\n".join(lines)


def get_triggered_rules(selected_ids, kg_store=None):
    """Return triggered rules text based on selected component IDs.

    Args:
        selected_ids: list of component IDs from Stage 1 selection
        kg_store: optional KGStore (unused, kept for interface compatibility)

    Returns:
        str: concatenated triggered rule texts
    """
    rules = _load_rules()
    kg = _load_kg()

    # Build component attribute sets from selected IDs
    pin_roles = set()
    subcategories = set()
    bus_protocols = set()
    has_isolation = False
    component_counts = {}

    for cid in selected_ids:
        comp = kg.get(cid)
        if not comp:
            continue
        # Count duplicates
        component_counts[cid] = component_counts.get(cid, 0) + 1
        # Collect pin roles
        for role in comp.get("pin_roles", {}).values():
            pin_roles.add(role)
        # Collect subcategory
        subcat = comp.get("subcategory")
        if subcat:
            subcategories.add(subcat)
        # Check isolation
        if comp.get("has_isolation_barrier", False):
            has_isolation = True
        # Collect bus protocols
        for proto in comp.get("bus_protocols", []):
            bus_protocols.add(proto)

    # Check for duplicate components (same ID appears multiple times in selection,
    # or multiple distinct components share a subcategory like sic_mosfet)
    has_duplicates = any(v > 1 for v in component_counts.values())
    mosfet_subcats = {"sic_mosfet", "silicon_mosfet", "gan_fet"}
    mosfet_ids = [cid for cid in selected_ids if kg.get(cid, {}).get("subcategory") in mosfet_subcats]
    if len(mosfet_ids) >= 2:
        has_duplicates = True

    # Match triggers
    triggered = []
    for rule in rules.get("triggered", []):
        trigger = rule.get("trigger", {})
        ttype = trigger.get("type")

        if ttype == "pin_role_present":
            if trigger.get("role") in pin_roles:
                triggered.append(rule)

        elif ttype == "subcategory_present":
            required = set(trigger.get("subcategories", []))
            if required & subcategories:
                triggered.append(rule)

        elif ttype == "isolation_barrier_present":
            if has_isolation:
                triggered.append(rule)

        elif ttype == "duplicate_component":
            if has_duplicates:
                triggered.append(rule)

        elif ttype == "bus_protocol_present":
            if trigger.get("protocol") in bus_protocols:
                triggered.append(rule)

        elif ttype == "duplicate_mosfet":
            # Fires only when ≥2 MOSFETs (half-bridge or multi-switch stages)
            if len(mosfet_ids) >= 2:
                triggered.append(rule)

    disabled = _disabled_rule_names()
    triggered = [r for r in triggered if r.get("name") not in disabled]

    # Format output
    if not triggered:
        return ""

    lines = ["## Design Rules (auto-triggered based on selected components)\n"]
    for rule in triggered:
        lines.append(rule["content"].strip())
        lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    # Quick self-test
    import sys

    test_cases = [
        ("Easy: voltage divider", ["R", "C"]),
        ("Medium: half-bridge", ["IMZA65R015M2H", "UCC27211", "R", "C"]),
        ("Hard: sync buck", ["UCC5390E", "IMZA65R015M2H", "MGJ2D121505SC", "R", "C", "L"]),
        ("Digital: MCU + I2C EEPROM", ["STM32F103C8T6", "AT24C256", "R", "C"]),
        ("Digital: MCU + SPI Flash", ["STM32F103C8T6", "W25Q64JV", "R", "C"]),
        ("Mixed: MCU + CAN", ["STM32F103C8T6", "SN65HVD230", "R", "C"]),
    ]

    for desc, ids in test_cases:
        print(f"\n{'='*60}")
        print(f"  {desc}: {ids}")
        print(f"{'='*60}")

        universal = get_universal_rules()
        triggered = get_triggered_rules(ids)

        print(f"  Universal: {len(universal)} chars")
        print(f"  Triggered: {len(triggered)} chars")
        if triggered:
            # Show rule names
            rules = _load_rules()
            for rule in rules.get("triggered", []):
                if rule["content"].strip() in triggered:
                    print(f"    → {rule['name']}")
