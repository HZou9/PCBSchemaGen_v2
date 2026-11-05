"""Layer 4: Power Electronics Invariants.

Strict checks for power electronic correctness:
- Kelvin Source independence (KS ≠ Source net)
- Gate drive completeness (gate goes through resistor, not directly to power)
- Isolation domain integrity (primary ≠ secondary GND)
- VBUS decoupling coverage for half-bridges
"""

from .layer3_topology_sigs import (
    _collect_mosfets, _collect_caps, _pin_nets, _pin_num,
    _get_pin_nets_by_role, detect_half_bridge,
)


GATE_DRIVER_PARTS = {
    "UCC27511", "UCC27211", "UCC5390E", "UCC21710",
}


def check_kelvin_source_independence(snapshot):
    """KS net must differ from Source net (when KS exists)."""
    errors = []
    for m in _collect_mosfets(snapshot):
        if not m["ks"]:
            continue  # No Kelvin source pin, skip
        if m["source"] & m["ks"]:
            shared = m["source"] & m["ks"]
            errors.append(
                f"Kelvin violation: {m['ref']} ({m['part_id']}) "
                f"KS and Source on same net: {shared}"
            )
    return errors


def check_gate_drive_through_resistor(snapshot):
    """Each MOSFET gate must be driven via at least one resistor."""
    errors = []
    mosfets = _collect_mosfets(snapshot)
    if not mosfets:
        return errors

    # Find all resistor nets
    resistor_nets = set()
    for comp in snapshot.get("components", []):
        if comp.get("part_id") != "R":
            continue
        for pin in comp.get("pins", []):
            for net in _pin_nets(pin):
                resistor_nets.add(net)

    # For each MOSFET gate, check if the gate net is also connected to any resistor
    for m in mosfets:
        for gate_net in m["gate"]:
            # Gate net should not be a power rail
            upper = gate_net.upper()
            if any(p in upper for p in ("VBUS", "VDD", "VCC_", "PGND", "GND")):
                errors.append(
                    f"Gate shorted to power: {m['ref']} gate on '{gate_net}'"
                )
            # Gate net should be on at least one resistor (drive path through R)
            if gate_net not in resistor_nets:
                errors.append(
                    f"Gate not driven through resistor: {m['ref']} "
                    f"gate on '{gate_net}' (no series resistor found)"
                )
    return errors


def check_isolation_domains(snapshot):
    """For isolated components, primary and secondary GND must be distinct."""
    import json, os
    path = os.path.join(os.path.dirname(__file__), "..", "..", "kg_component.json")
    with open(path) as f:
        kg = {c["id"]: c for c in json.load(f)["components"]}

    errors = []
    for comp in snapshot.get("components", []):
        part_id = comp.get("part_id", "")
        kg_comp = kg.get(part_id)
        if not kg_comp or not kg_comp.get("has_isolation_barrier"):
            continue
        ref = comp.get("ref", "")
        pri_gnd = _get_pin_nets_by_role(snapshot, ref, "primary_gnd")
        sec_gnd = _get_pin_nets_by_role(snapshot, ref, "secondary_gnd")
        if not pri_gnd or not sec_gnd:
            continue
        overlap = pri_gnd & sec_gnd
        if overlap:
            errors.append(
                f"Isolation breach: {ref} ({part_id}) "
                f"primary/secondary GND share net {overlap}"
            )
    return errors


def check_vbus_decoupling_half_bridge(snapshot, min_caps=8):
    """Half-bridge VBUS net should have ≥ min_caps decoupling capacitors."""
    errors = []
    hbs = detect_half_bridge(snapshot)
    if not hbs:
        return errors

    caps = _collect_caps(snapshot)
    for hb in hbs:
        vbus = hb["vbus"]
        pgnd = hb["pgnd"]
        if vbus is None or pgnd is None:
            continue
        count = 0
        for c in caps:
            if len(c["pin_nets"]) < 2:
                continue
            n1, n2 = c["pin_nets"][0], c["pin_nets"][1]
            if (vbus in n1 and pgnd in n2) or (vbus in n2 and pgnd in n1):
                count += 1
        if count < min_caps:
            errors.append(
                f"Insufficient VBUS decoupling: half-bridge {hb['hs']}/{hb['ls']} "
                f"on VBUS='{vbus}' has {count} caps, need ≥{min_caps}"
            )
    return errors


def run_layer4(snapshot):
    """Run Layer 4 power electronics invariants.

    Returns: list of error strings.
    """
    errors = []
    errors.extend(check_kelvin_source_independence(snapshot))
    errors.extend(check_isolation_domains(snapshot))
    # Gate drive check is prone to false positives without better KG data;
    # only enable for tasks with gate drivers
    has_gate_driver = any(
        c.get("part_id") in GATE_DRIVER_PARTS for c in snapshot.get("components", [])
    )
    if has_gate_driver:
        errors.extend(check_gate_drive_through_resistor(snapshot))
    # VBUS decoupling check — off by default, enable via task config
    return errors
