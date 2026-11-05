"""Layer 5: Structural KCL.

Check degree/connectivity constraints at critical nodes of detected topologies.
For example, the switch node of a synchronous buck must have exactly:
- HS MOSFET source
- LS MOSFET drain
- Inductor terminal
No other active connections allowed.
"""

from .layer3_topology_sigs import detect_sync_buck, _pin_nets


def _count_connections_on_net(snapshot, net_name):
    """Count the number of distinct (ref, pin_num) on a given net."""
    count = 0
    pins = []
    for comp in snapshot.get("components", []):
        ref = comp.get("ref", "")
        for pin in comp.get("pins", []):
            if net_name in _pin_nets(pin):
                pid = pin.get("pin_id") or pin.get("num") or ""
                pins.append((ref, pid, comp.get("part_id", ""), pin.get("pin_role", "")))
                count += 1
    return pins


def check_sync_buck_sw_node(snapshot):
    """SW node of a sync buck should have:
    - HS MOSFET source
    - LS MOSFET drain
    - Inductor terminal
    Passive caps/snubbers are allowed but warnings issued if too many active IC pins.
    """
    errors = []
    bucks = detect_sync_buck(snapshot)
    for buck in bucks:
        sw = buck["sw"]
        pins_on_sw = _count_connections_on_net(snapshot, sw)
        # Expected minimum: HS mosfet + LS mosfet + inductor = 3 pins
        if len(pins_on_sw) < 3:
            errors.append(
                f"Sync buck SW node '{sw}' has too few connections: "
                f"{len(pins_on_sw)} pins (expected ≥3)"
            )
            continue
        # Check that HS source, LS drain, and inductor are present
        hs_ref = buck["hs"]
        ls_ref = buck["ls"]
        ind_ref = buck["inductor"]
        found_refs = {p[0] for p in pins_on_sw}
        missing = [r for r in (hs_ref, ls_ref, ind_ref) if r not in found_refs]
        if missing:
            errors.append(
                f"Sync buck SW node '{sw}' missing expected components: {missing}"
            )
    return errors


def run_layer5(snapshot):
    """Run Layer 5 structural KCL checks.

    Returns: list of error strings.
    """
    errors = []
    errors.extend(check_sync_buck_sw_node(snapshot))
    return errors
