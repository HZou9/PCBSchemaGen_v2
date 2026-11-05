"""Layer 2: Per-Subcategory Connection Templates."""

import json
import os
import yaml
from collections import defaultdict


_TEMPLATES = None
_KG = None


def _pin_num(pin):
    """Extract pin number, handling both 'pin_id' and 'num' formats."""
    return pin.get("pin_id") or pin.get("num") or ""


def _pin_nets(pin):
    """Extract pin nets list, handling both 'nets' (list) and 'net' (string) formats."""
    n = pin.get("nets")
    if n:
        return n
    single = pin.get("net")
    return [single] if single else []


def _load_templates():
    global _TEMPLATES
    if _TEMPLATES is not None:
        return _TEMPLATES
    path = os.path.join(os.path.dirname(__file__), "..", "subcategory_templates.yaml")
    with open(path) as f:
        _TEMPLATES = yaml.safe_load(f)
    return _TEMPLATES


def _load_kg():
    global _KG
    if _KG is not None:
        return _KG
    path = os.path.join(os.path.dirname(__file__), "..", "..", "kg_component.json")
    with open(path) as f:
        data = json.load(f)
    _KG = {c["id"]: c for c in data["components"]}
    return _KG


def _build_net_index(snapshot):
    """Build: net_name -> list of (ref, pin_num, part_id, pin_role)"""
    net_to_pins = defaultdict(list)
    for comp in snapshot.get("components", []):
        ref = comp.get("ref", "")
        part_id = comp.get("part_id", "")
        for pin in comp.get("pins", []):
            num = _pin_num(pin)
            role = pin.get("pin_role") or pin.get("role") or ""
            for net_name in _pin_nets(pin):
                net_to_pins[net_name].append((ref, num, part_id, role))
    return net_to_pins


def _get_pin_nets_by_role(snapshot, comp_ref, target_role):
    """Get set of nets connected to pins with target_role on specified component."""
    nets = set()
    for comp in snapshot.get("components", []):
        if comp.get("ref") != comp_ref:
            continue
        for pin in comp.get("pins", []):
            role = pin.get("pin_role") or pin.get("role") or ""
            if role == target_role:
                nets.update(_pin_nets(pin))
    return nets


def _check_decoupling_on_pin(snapshot, net_index, comp_ref, part_id, role, min_count):
    """Check: pin with given role has at least N capacitors on its net."""
    target_nets = _get_pin_nets_by_role(snapshot, comp_ref, role)
    if not target_nets:
        return []  # No such pin, rule not applicable

    # Count unique capacitors on these nets
    caps_found = set()
    for net_name in target_nets:
        for ref, num, pid, prole in net_index.get(net_name, []):
            if pid == "C":
                caps_found.add(ref)

    if len(caps_found) < min_count:
        return [f"{comp_ref} ({part_id}): missing decoupling on {role} "
                f"(found {len(caps_found)}, need {min_count})"]
    return []


def _check_distinct_nets(snapshot, net_index, comp_ref, part_id, role_a, role_b, message=None):
    """Check: pins with role_a and role_b are on different nets."""
    nets_a = _get_pin_nets_by_role(snapshot, comp_ref, role_a)
    nets_b = _get_pin_nets_by_role(snapshot, comp_ref, role_b)
    if not nets_a or not nets_b:
        return []
    overlap = nets_a & nets_b
    if overlap:
        msg = message or f"{role_a} and {role_b} on same net"
        return [f"{comp_ref} ({part_id}): {msg} — {overlap}"]
    return []


def _check_pull_up(snapshot, net_index, comp_ref, part_id, role):
    """Check: pin with given role has a pull-up resistor to VDD."""
    target_nets = _get_pin_nets_by_role(snapshot, comp_ref, role)
    if not target_nets:
        return []

    for net_name in target_nets:
        # Find a resistor on this net whose other terminal is on a VDD net
        for ref, num, pid, prole in net_index.get(net_name, []):
            if pid != "R":
                continue
            # Get the resistor's other pin net
            for comp in snapshot.get("components", []):
                if comp.get("ref") != ref:
                    continue
                for pin in comp.get("pins", []):
                    if _pin_num(pin) == num:
                        continue
                    for other_net in _pin_nets(pin):
                        upper = other_net.upper()
                        if any(p in upper for p in ("VDD", "VCC", "3V3", "5V")):
                            return []  # Found pull-up
    return [f"{comp_ref} ({part_id}): missing pull-up resistor on {role}"]


def _check_shunt_between(snapshot, net_index, comp_ref, part_id, role_a, role_b):
    """Check: there is a resistor connecting the nets of role_a and role_b pins."""
    nets_a = _get_pin_nets_by_role(snapshot, comp_ref, role_a)
    nets_b = _get_pin_nets_by_role(snapshot, comp_ref, role_b)
    if not nets_a or not nets_b:
        return []

    # Look for a resistor with one pin in nets_a and another in nets_b
    for comp in snapshot.get("components", []):
        if comp.get("part_id") != "R":
            continue
        pin_nets_list = [set(_pin_nets(p)) for p in comp.get("pins", [])]
        if len(pin_nets_list) < 2:
            continue
        if (pin_nets_list[0] & nets_a and pin_nets_list[1] & nets_b) or \
           (pin_nets_list[0] & nets_b and pin_nets_list[1] & nets_a):
            return []
    return [f"{comp_ref} ({part_id}): missing shunt resistor between {role_a} and {role_b}"]


def _check_cap_between_pins(snapshot, net_index, comp_ref, part_id, role_a, role_b, message=None):
    """Check: there is a capacitor between the nets of role_a and role_b pins."""
    nets_a = _get_pin_nets_by_role(snapshot, comp_ref, role_a)
    nets_b = _get_pin_nets_by_role(snapshot, comp_ref, role_b)
    if not nets_a or not nets_b:
        return []

    for comp in snapshot.get("components", []):
        if comp.get("part_id") != "C":
            continue
        pin_nets_list = [set(_pin_nets(p)) for p in comp.get("pins", [])]
        if len(pin_nets_list) < 2:
            continue
        if (pin_nets_list[0] & nets_a and pin_nets_list[1] & nets_b) or \
           (pin_nets_list[0] & nets_b and pin_nets_list[1] & nets_a):
            return []
    msg = message or f"missing cap between {role_a} and {role_b}"
    return [f"{comp_ref} ({part_id}): {msg}"]


def check_subcategory_templates(snapshot):
    """Run all applicable subcategory template checks."""
    templates = _load_templates()["templates"]
    kg = _load_kg()
    net_index = _build_net_index(snapshot)

    errors = []

    for comp in snapshot.get("components", []):
        ref = comp.get("ref", "")
        part_id = comp.get("part_id", "")
        kg_comp = kg.get(part_id)
        if not kg_comp:
            continue
        subcat = kg_comp.get("subcategory")
        if not subcat or subcat not in templates:
            continue

        tmpl = templates[subcat]
        for req in tmpl.get("requires", []):
            rtype = req.get("type")

            if rtype == "decoupling_on_pin":
                errors.extend(_check_decoupling_on_pin(
                    snapshot, net_index, ref, part_id,
                    req.get("pin_role"), req.get("min_count", 1)
                ))

            elif rtype == "distinct_nets":
                pin_roles = req.get("pin_roles", [])
                if len(pin_roles) == 2:
                    errors.extend(_check_distinct_nets(
                        snapshot, net_index, ref, part_id,
                        pin_roles[0], pin_roles[1], req.get("message")
                    ))

            elif rtype == "pull_up_on_pin":
                errors.extend(_check_pull_up(
                    snapshot, net_index, ref, part_id, req.get("pin_role")
                ))

            elif rtype == "shunt_between":
                pin_roles = req.get("pin_roles", [])
                if len(pin_roles) == 2:
                    errors.extend(_check_shunt_between(
                        snapshot, net_index, ref, part_id,
                        pin_roles[0], pin_roles[1]
                    ))

            elif rtype == "cap_between_pins":
                pin_roles = req.get("pin_roles", [])
                if len(pin_roles) == 2:
                    errors.extend(_check_cap_between_pins(
                        snapshot, net_index, ref, part_id,
                        pin_roles[0], pin_roles[1], req.get("message")
                    ))

            elif rtype == "crystal_network":
                # MCU needs external crystal network on osc_in/osc_out
                osc_pins = req.get("pin_roles", [])
                if len(osc_pins) == 2:
                    osc_in_nets = _get_pin_nets_by_role(snapshot, ref, osc_pins[0])
                    osc_out_nets = _get_pin_nets_by_role(snapshot, ref, osc_pins[1])
                    if osc_in_nets and osc_out_nets:
                        # Need at least 2 caps on these nets to GND
                        caps_on_osc = 0
                        for comp in snapshot.get("components", []):
                            if comp.get("part_id") != "C":
                                continue
                            pin_n = [set(_pin_nets(p)) for p in comp.get("pins", [])]
                            if len(pin_n) < 2: continue
                            nets = pin_n[0] | pin_n[1]
                            if (osc_in_nets & nets) or (osc_out_nets & nets):
                                if any("GND" in n.upper() for n in nets):
                                    caps_on_osc += 1
                        if caps_on_osc < 2:
                            errors.append(f"{ref} ({part_id}): missing crystal load caps (found {caps_on_osc}, need ≥2)")

            elif rtype == "reset_circuit":
                # NRST pin needs pull-up resistor
                reset_pin_role = req.get("pin_role", "nrst")
                rst_nets = _get_pin_nets_by_role(snapshot, ref, reset_pin_role)
                if rst_nets:
                    has_pullup = False
                    for net_name in rst_nets:
                        for r_ref, r_num, pid, _ in net_index.get(net_name, []):
                            if pid == "R":
                                has_pullup = True
                                break
                        if has_pullup:
                            break
                    if not has_pullup:
                        errors.append(f"{ref} ({part_id}): missing reset pull-up on {reset_pin_role}")

    return errors


def run_layer2(snapshot):
    """Run Layer 2 per-subcategory template checks."""
    return check_subcategory_templates(snapshot)
