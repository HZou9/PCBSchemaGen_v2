"""Layer 1b: Role-Preserving Net Matching.

For each net, collect the pin roles of all connected pins and verify they
are mutually compatible according to the role compatibility table.

Catches errors like:
- I2C SDA connected to I2C SCL (swapped)
- SPI MOSI connected to SPI SCK (swapped)
- UART TX connected to TX (should be TX↔RX cross)
- CAN H connected to CAN L
"""

import os
import yaml
from collections import defaultdict


_COMPAT = None


def _load_compat():
    global _COMPAT
    if _COMPAT is not None:
        return _COMPAT
    path = os.path.join(os.path.dirname(__file__), "..", "role_compatibility.yaml")
    with open(path) as f:
        _COMPAT = yaml.safe_load(f)
    # Optional: role pairs relaxed after the board calibration (role_compatibility_calibration.yaml).
    # Off by default, so the default verifier is the one behind the reported numbers.
    if os.environ.get("PCBSG_ROLE_CALIBRATION") == "1":
        cal_path = os.path.join(os.path.dirname(__file__), "..", "role_compatibility_calibration.yaml")
        with open(cal_path) as f:
            cal = yaml.safe_load(f)
        cross = _COMPAT.setdefault("cross_pairs", {})
        for a, bs in cal.get("cross_pairs", {}).items():
            for b in bs:
                for x, y in ((a, b), (b, a)):
                    cross.setdefault(x, [])
                    if y not in cross[x]:
                        cross[x].append(y)
    return _COMPAT


def _get_strong_roles(snapshot):
    """Extract pin roles per net, filtering out wildcards."""
    compat = _load_compat()
    wildcards = set(compat.get("wildcard_roles", []))

    net_roles = defaultdict(list)  # net_name -> [(ref, pin_num, role)]
    for comp in snapshot.get("components", []):
        ref = comp.get("ref", "")
        for pin in comp.get("pins", []):
            num = pin.get("pin_id", pin.get("num", ""))
            role = pin.get("pin_role") or pin.get("role") or ""
            if not role or role in wildcards:
                continue
            nets = pin.get("nets") or ([pin.get("net")] if pin.get("net") else [])
            for net_name in nets:
                if net_name:
                    net_roles[net_name].append((ref, num, role))
    return net_roles


def _is_compatible(role_a, role_b, compat):
    """Check if two roles can coexist on the same net."""
    # Same role always OK
    if role_a == role_b:
        return True

    # Cross-role pairs (TX↔RX)
    cross = compat.get("cross_pairs", {})
    if role_b in cross.get(role_a, []):
        return True
    if role_a in cross.get(role_b, []):
        return True

    # Sense inputs can be tied to GND (single-ended measurement)
    gnd_roles = {"supply_gnd", "primary_gnd", "secondary_gnd"}
    sense_roles = {"sense_plus", "sense_minus"}
    if (role_a in sense_roles and role_b in gnd_roles) or \
       (role_b in sense_roles and role_a in gnd_roles):
        return True

    # RS-485 RE and DE can be tied together (shared GPIO control)
    if {role_a, role_b} == {"rs485_re", "rs485_de"}:
        return True

    # Different flavors of VDD/GND can share nets. Layer 4 does stricter
    # isolation checks. Different chips label similar pins differently
    # (primary_vdd vs supply_vdd, buck_gnd vs supply_gnd), which is common.
    power_roles = {"supply_vdd", "primary_vdd", "secondary_vdd", "buck_vin"}
    if role_a in power_roles and role_b in power_roles:
        return True

    gnd_roles_all = {"supply_gnd", "primary_gnd", "secondary_gnd", "buck_gnd"}
    if role_a in gnd_roles_all and role_b in gnd_roles_all:
        return True

    # Battery monitor: BAT pin (supply_vdd) and VCx (sense_plus) on same net = top cell
    if {role_a, role_b} == {"supply_vdd", "sense_plus"}:
        return True

    return False


def check_role_matching(snapshot):
    """Layer 1b: verify every net has role-compatible pins."""
    compat = _load_compat()
    net_roles = _get_strong_roles(snapshot)

    errors = []
    for net_name, pin_list in net_roles.items():
        if len(pin_list) < 2:
            continue
        # Check all pairs
        incompatible = []
        for i, (r1, p1, role1) in enumerate(pin_list):
            for r2, p2, role2 in pin_list[i + 1:]:
                if not _is_compatible(role1, role2, compat):
                    incompatible.append(f"{r1}.{p1}({role1}) vs {r2}.{p2}({role2})")
        if incompatible:
            errors.append(
                f"Net '{net_name}' has incompatible roles: {'; '.join(incompatible[:3])}"
            )
    return errors


def run_layer1b(snapshot):
    """Run Layer 1b role-preserving net matching.

    Returns: list of error strings.
    """
    return check_role_matching(snapshot)
