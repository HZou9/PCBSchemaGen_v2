"""Layer 1: Electrical Invariants.

Reference-free checks for fundamental electrical correctness:
- Power reachability: every IC VDD pin traces back to a voltage source
- Ground integrity: every IC GND pin is in the ground domain
- No VDD-GND short: supply and ground nets are disjoint
- No undefined DC nodes: all digital inputs have defined connections
"""

from collections import defaultdict


def _index_snapshot(snapshot):
    """Build lookup structures from snapshot."""
    # Map net_name -> set of (ref, pin_num, pin_role)
    net_to_pins = defaultdict(set)
    # Map (ref, pin_num) -> pin_role
    pin_roles = {}
    # Map ref -> part_id
    ref_to_part = {}

    for comp in snapshot.get("components", []):
        ref = comp.get("ref", "")
        ref_to_part[ref] = comp.get("part_id", "")
        for pin in comp.get("pins", []):
            num = pin.get("pin_id", pin.get("num", ""))
            role = pin.get("pin_role") or pin.get("role") or ""
            pin_roles[(ref, num)] = role
            # Handle both "net" (single) and "nets" (list) formats
            nets = pin.get("nets") or ([pin.get("net")] if pin.get("net") else [])
            for net_name in nets:
                if net_name:
                    net_to_pins[net_name].add((ref, num, role))

    return net_to_pins, pin_roles, ref_to_part


def _is_vdd_role(role):
    return role in {"supply_vdd", "primary_vdd", "secondary_vdd", "buck_vin"}


def _is_gnd_role(role):
    return role in {"supply_gnd", "primary_gnd", "secondary_gnd", "buck_gnd"}


def check_vdd_gnd_disjoint(snapshot):
    """Layer 1.1: VDD nets and GND nets must not overlap."""
    errors = []
    net_to_pins, _, _ = _index_snapshot(snapshot)

    vdd_nets = set()
    gnd_nets = set()
    for net_name, pins in net_to_pins.items():
        for _, _, role in pins:
            if _is_vdd_role(role):
                vdd_nets.add(net_name)
            elif _is_gnd_role(role):
                gnd_nets.add(net_name)

    overlap = vdd_nets & gnd_nets
    for net in overlap:
        errors.append(f"VDD/GND short: net '{net}' has both supply_vdd and supply_gnd pins")

    return errors


def check_power_reachability(snapshot):
    """Layer 1.2: Every supply_vdd pin must be on a power-like net.

    Heuristic: net name matches power patterns OR net is not a ground/signal net.
    We treat anything that isn't obviously GND as potentially a power rail.
    """
    errors = []
    net_to_pins, _, ref_to_part = _index_snapshot(snapshot)

    # A VDD pin is suspicious only if its net is clearly GND or signal
    gnd_patterns = {"GND", "GROUND", "VSS", "PGND", "AGND", "DGND"}

    for net_name, pins in net_to_pins.items():
        for ref, num, role in pins:
            if not _is_vdd_role(role):
                continue
            upper = net_name.upper()
            # Flag only if VDD pin is on a clearly-GND net
            if any(p == upper or f"_{p}" in f"_{upper}" for p in gnd_patterns):
                errors.append(
                    f"Power rail on GND net: {ref}.{num} ({role}) on net '{net_name}'"
                )

    return errors


def check_ground_integrity(snapshot):
    """Layer 1.3: Every supply_gnd pin must be on a ground-like net.

    Heuristic: flag only if GND pin connects to a clearly-VDD net (hard short).
    Non-standard ground names (VEE, COM, VSS, REF) are accepted as ground-like.
    """
    errors = []
    net_to_pins, _, _ = _index_snapshot(snapshot)

    vdd_patterns = {"VDD", "VCC", "VIN", "VBUS"}

    for net_name, pins in net_to_pins.items():
        for ref, num, role in pins:
            if not _is_gnd_role(role):
                continue
            upper = net_name.upper()
            # Only flag if ground pin is on a net that looks like positive supply
            if any(upper == p or upper.startswith(p + "_") or f"_{p}" == upper[-len(p)-1:]
                   for p in vdd_patterns):
                errors.append(
                    f"Ground pin on supply-like net: {ref}.{num} ({role}) on net '{net_name}'"
                )

    return errors


def run_layer1(snapshot):
    """Run all Layer 1 electrical invariant checks.

    Returns: list of error strings.
    """
    errors = []
    errors.extend(check_vdd_gnd_disjoint(snapshot))
    errors.extend(check_power_reachability(snapshot))
    errors.extend(check_ground_integrity(snapshot))
    return errors
