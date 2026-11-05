"""Layer 3: Topology Signatures.

Detect power-electronics topologies by structural patterns and verify their
characteristic connections. Reference-free: relies on component subcategories
and pin roles, not on a specific golden answer.
"""

from collections import defaultdict


def _pin_nets(pin):
    n = pin.get("nets")
    if n:
        return n
    return [pin.get("net")] if pin.get("net") else []


def _pin_num(pin):
    return pin.get("pin_id") or pin.get("num") or ""


def _get_pin_nets_by_role(snapshot, comp_ref, target_role):
    nets = set()
    for comp in snapshot.get("components", []):
        if comp.get("ref") != comp_ref:
            continue
        for pin in comp.get("pins", []):
            role = pin.get("pin_role") or pin.get("role") or ""
            if role == target_role:
                nets.update(_pin_nets(pin))
    return nets


def _collect_mosfets(snapshot):
    """Return list of (ref, part_id, drain_nets, source_nets, gate_nets, ks_nets)."""
    MOSFET_PARTS = {
        "IMW65R015M2H", "IMZA65R015M2H", "IMT65R033M2H", "IMLT65R015M2H",
        "BSC052N08NS5", "LMG3410R050",
    }
    mosfets = []
    for comp in snapshot.get("components", []):
        if comp.get("part_id") not in MOSFET_PARTS:
            continue
        ref = comp.get("ref", "")
        drain = _get_pin_nets_by_role(snapshot, ref, "mosfet_drain")
        source = _get_pin_nets_by_role(snapshot, ref, "mosfet_source")
        gate = _get_pin_nets_by_role(snapshot, ref, "mosfet_gate")
        ks = _get_pin_nets_by_role(snapshot, ref, "mosfet_kelvin_source")
        mosfets.append({
            "ref": ref,
            "part_id": comp.get("part_id"),
            "drain": drain,
            "source": source,
            "gate": gate,
            "ks": ks,
        })
    return mosfets


def _collect_inductors(snapshot):
    """Return list of (ref, nets)."""
    inds = []
    for comp in snapshot.get("components", []):
        pid = comp.get("part_id", "")
        if pid not in ("L", "Inductor_power"):
            continue
        nets = set()
        for pin in comp.get("pins", []):
            nets.update(_pin_nets(pin))
        inds.append({"ref": comp.get("ref"), "nets": nets})
    return inds


def _collect_caps(snapshot):
    """Return list of (ref, pin_nets_list)."""
    caps = []
    for comp in snapshot.get("components", []):
        if comp.get("part_id") not in ("C", "C_film"):
            continue
        pin_nets = [set(_pin_nets(p)) for p in comp.get("pins", [])]
        caps.append({"ref": comp.get("ref"), "pin_nets": pin_nets})
    return caps


def detect_half_bridge(snapshot):
    """Detect half-bridge topology: two MOSFETs with HS.source == LS.drain.

    Returns: list of (hs_ref, ls_ref, sw_net, vbus_net, pgnd_net) tuples
    """
    mosfets = _collect_mosfets(snapshot)
    if len(mosfets) < 2:
        return []

    half_bridges = []
    for i, m1 in enumerate(mosfets):
        for m2 in mosfets[i + 1:]:
            # Check if m1.source overlaps m2.drain (m1=HS, m2=LS)
            sw_12 = m1["source"] & m2["drain"]
            if sw_12:
                half_bridges.append({
                    "hs": m1["ref"], "ls": m2["ref"],
                    "sw": next(iter(sw_12)),
                    "vbus": next(iter(m1["drain"]), None),
                    "pgnd": next(iter(m2["source"]), None),
                })
                continue
            # Try reverse
            sw_21 = m2["source"] & m1["drain"]
            if sw_21:
                half_bridges.append({
                    "hs": m2["ref"], "ls": m1["ref"],
                    "sw": next(iter(sw_21)),
                    "vbus": next(iter(m2["drain"]), None),
                    "pgnd": next(iter(m1["source"]), None),
                })
    return half_bridges


def verify_half_bridge(snapshot, hb):
    """Check invariants for a detected half-bridge."""
    errors = []
    if hb["vbus"] is None:
        errors.append(f"Half-bridge {hb['hs']}/{hb['ls']}: VBUS net undefined")
    if hb["pgnd"] is None:
        errors.append(f"Half-bridge {hb['hs']}/{hb['ls']}: PGND net undefined")
    if hb["vbus"] == hb["pgnd"]:
        errors.append(f"Half-bridge {hb['hs']}/{hb['ls']}: VBUS and PGND are the same net")
    return errors


def detect_sync_buck(snapshot):
    """Detect synchronous buck: half-bridge + inductor from SW_node to output."""
    half_bridges = detect_half_bridge(snapshot)
    if not half_bridges:
        return []
    inductors = _collect_inductors(snapshot)
    if not inductors:
        return []

    bucks = []
    for hb in half_bridges:
        sw = hb["sw"]
        for L in inductors:
            if sw in L["nets"]:
                # Inductor has one terminal on SW node — it's a buck
                other_nets = L["nets"] - {sw}
                if other_nets:
                    bucks.append({
                        "hs": hb["hs"], "ls": hb["ls"],
                        "sw": sw,
                        "vbus": hb["vbus"],
                        "pgnd": hb["pgnd"],
                        "vout": next(iter(other_nets)),
                        "inductor": L["ref"],
                    })
    return bucks


def verify_sync_buck(snapshot, buck):
    """Check sync buck specific invariants."""
    errors = []
    # Output cap: must exist between VOUT and PGND
    caps = _collect_caps(snapshot)
    has_output_cap = False
    for c in caps:
        if len(c["pin_nets"]) < 2:
            continue
        n1, n2 = c["pin_nets"][0], c["pin_nets"][1]
        if (buck["vout"] in n1 and buck["pgnd"] in n2) or \
           (buck["vout"] in n2 and buck["pgnd"] in n1):
            has_output_cap = True
            break
    if not has_output_cap:
        errors.append(f"Sync buck: missing output cap between VOUT='{buck['vout']}' and PGND='{buck['pgnd']}'")
    return errors


def detect_3phase_inverter(snapshot):
    """Detect 3-phase inverter: 3 half-bridges sharing VBUS/PGND."""
    half_bridges = detect_half_bridge(snapshot)
    if len(half_bridges) < 3:
        return []
    # Group by shared vbus+pgnd
    groups = defaultdict(list)
    for hb in half_bridges:
        groups[(hb["vbus"], hb["pgnd"])].append(hb)

    inverters = []
    for (vbus, pgnd), hbs in groups.items():
        if len(hbs) >= 3:
            inverters.append({
                "vbus": vbus,
                "pgnd": pgnd,
                "phases": [hb["sw"] for hb in hbs],
                "half_bridges": hbs,
            })
    return inverters


def detect_pierce_oscillator(snapshot):
    """Detect Pierce oscillator: crystal + 2 caps to GND."""
    # Find components with subcategory power_transformer or generic parts
    # Crystal can be part_id="Y" or similar — we check for a 2-pin component with caps on both sides
    # Simpler: look for two capacitors whose one terminal is on an XTAL/OSC net
    caps = _collect_caps(snapshot)
    osc_nets = set()
    for net_name in set().union(*(c["pin_nets"][0] | c["pin_nets"][1] for c in caps if len(c["pin_nets"]) >= 2)):
        upper = net_name.upper()
        if "OSC" in upper or "XTAL" in upper or "XI" in upper or "XO" in upper:
            osc_nets.add(net_name)
    if not osc_nets:
        return []
    # Count caps with one terminal on osc_net and other on GND
    osc_caps = 0
    for c in caps:
        if len(c["pin_nets"]) < 2:
            continue
        for osc in osc_nets:
            n1, n2 = c["pin_nets"][0], c["pin_nets"][1]
            has_osc = (osc in n1) or (osc in n2)
            has_gnd = any("GND" in n.upper() for n in (n1 | n2))
            if has_osc and has_gnd:
                osc_caps += 1
                break
    if osc_caps >= 2:
        return [{"caps": osc_caps, "osc_nets": list(osc_nets)}]
    return []


def detect_pi_filter(snapshot):
    """Detect pi filter: C-L-C pattern."""
    inductors = _collect_inductors(snapshot)
    caps = _collect_caps(snapshot)
    if not inductors or len(caps) < 2:
        return []

    filters = []
    for L in inductors:
        if len(L["nets"]) < 2:
            continue
        terms = list(L["nets"])
        if len(terms) < 2:
            continue
        t1, t2 = terms[0], terms[1]
        has_c1 = False
        has_c2 = False
        for c in caps:
            if len(c["pin_nets"]) < 2:
                continue
            n1, n2 = c["pin_nets"][0], c["pin_nets"][1]
            nets = n1 | n2
            if t1 in nets and any("GND" in n.upper() for n in nets):
                has_c1 = True
            if t2 in nets and any("GND" in n.upper() for n in nets):
                has_c2 = True
        if has_c1 and has_c2:
            filters.append({"inductor": L["ref"], "input": t1, "output": t2})
    return filters


def run_layer3(snapshot):
    """Run topology signature detection and verification.

    Returns: list of error strings.
    """
    errors = []

    # Half-bridge detection + verification
    hbs = detect_half_bridge(snapshot)
    for hb in hbs:
        errors.extend(verify_half_bridge(snapshot, hb))

    # Sync buck detection
    bucks = detect_sync_buck(snapshot)
    for buck in bucks:
        errors.extend(verify_sync_buck(snapshot, buck))

    # No explicit errors for pi filter / pierce oscillator detection —
    # they are info-only signatures (their presence/absence doesn't fail).

    return errors


def get_detected_topologies(snapshot):
    """Return dict of detected topologies (for reporting / downstream use)."""
    return {
        "half_bridges": detect_half_bridge(snapshot),
        "sync_bucks": detect_sync_buck(snapshot),
        "three_phase_inverters": detect_3phase_inverter(snapshot),
        "pierce_oscillators": detect_pierce_oscillator(snapshot),
        "pi_filters": detect_pi_filter(snapshot),
    }


def get_detected_topology_names(snapshot):
    """Return a flat list of detected topology type names (for log schema)."""
    det = get_detected_topologies(snapshot)
    names = []
    if det["half_bridges"]:
        names.append("half_bridge")
    if det["sync_bucks"]:
        names.append("sync_buck")
    if det["three_phase_inverters"]:
        names.append("three_phase_inverter")
    if det["pierce_oscillators"]:
        names.append("pierce_oscillator")
    if det["pi_filters"]:
        names.append("pi_filter")
    return names
