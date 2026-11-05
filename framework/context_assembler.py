"""Unified Context Assembly (UCA) engine.

Assembles the optimal LLM prompt context based on:
1. Stage 1 component selection (filtered component details)
2. Auto-triggered design rules (from KG attributes)
3. Reference circuit retrieval (Hard tasks only, future)

Replaces the hardcoded prompt template selection logic.
"""

import json
import os

import rule_trigger


BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def _get_filtered_component_info(selected_ids, component_info_mode="kg+component"):
    """Get full component info only for selected component IDs.

    Replicates run.py's get_all_component_info() but filtered to selected IDs.
    Always includes basic passives (R, C, L, D).
    """
    if component_info_mode == "none":
        return ""

    component_lib = None
    try:
        with open(os.path.join(BASE_DIR, "component.json"), "r") as f:
            component_lib = json.load(f)["components"]
    except FileNotFoundError:
        return ""

    kg_components = {}
    if component_info_mode in ("kg", "kg+component"):
        try:
            with open(os.path.join(BASE_DIR, "kg_component.json"), "r") as f:
                kg_data = json.load(f)
            kg_components = {c["id"]: c for c in kg_data.get("components", [])}
        except FileNotFoundError:
            pass

    # Normalize selected IDs + always include basic passives
    selected = set(s.strip() for s in selected_ids)
    selected |= {"R", "C", "L", "D"}

    def format_constraint(constraint):
        ctype = constraint.get("type", "")
        if ctype == "supply_pair":
            return f"supply_pair(vdd_pin={constraint.get('vdd_pin')}, gnd_pin={constraint.get('gnd_pin')})"
        if ctype in ("must_be_connected", "differential_pair_must_be_distinct"):
            return f"{ctype}(pins={constraint.get('pins')})"
        if ctype == "driving_pair":
            return f"driving_pair(gate_pin={constraint.get('gate_pin')}, source_pin={constraint.get('source_pin')})"
        return ctype or str(constraint)

    if component_info_mode == "component":
        info_str = ""
        for found in component_lib:
            if found["id"] not in selected:
                continue
            info_str += f"> Component: {found['id']} ({found.get('category', '')}) | Note: {found.get('note', '')} | Footprint: {found.get('footprint', '')}\n"
            pin_list = [f"[{p['num']}:{p['name']}]" for p in found["pins"]]
            info_str += "> Pins: " + " ".join(pin_list) + "\n\n"
        return info_str

    if component_info_mode == "kg":
        info_str = ""
        for comp_id in sorted(selected):
            found = kg_components.get(comp_id)
            if not found:
                continue
            info_str += f"> Component: {comp_id} ({found.get('category', '')}) | Footprint: {found.get('footprint', '')}\n"
            pins = found.get("pins", [])
            if pins:
                pin_list = [f"[{p.get('num')}:{p.get('name')}]" for p in pins]
                info_str += "> Pins: " + " ".join(pin_list) + "\n"
            pin_roles = found.get("pin_roles", {})
            if pin_roles:
                roles_str = ", ".join([f"{k}->{v}" for k, v in pin_roles.items()])
                info_str += f"> PinRoles: {roles_str}\n"
            constraints = found.get("generic_constraints", [])
            if constraints:
                constraint_str = "; ".join([format_constraint(c) for c in constraints])
                info_str += f"> Constraints: {constraint_str}\n"
            info_str += "\n"
        return info_str

    # kg+component mode
    info_str = ""
    for found in component_lib:
        comp_id = found["id"]
        if comp_id not in selected:
            continue
        info_str += f"> Component: {comp_id} ({found.get('category', '')}) | Note: {found.get('note', '')} | Footprint: {found.get('footprint', '')}\n"
        pin_list = []
        for pin in found["pins"]:
            desc = f"({pin['description']})" if pin.get("description") else ""
            pin_list.append(f"[{pin['num']}:{pin['name']}{desc}]")
        info_str += "> Pins: " + " ".join(pin_list) + "\n"
        kg_found = kg_components.get(comp_id)
        if kg_found:
            pin_roles = kg_found.get("pin_roles", {})
            if pin_roles:
                roles_str = ", ".join([f"{k}->{v}" for k, v in pin_roles.items()])
                info_str += f"> PinRoles: {roles_str}\n"
            constraints = kg_found.get("generic_constraints", [])
            if constraints:
                constraint_str = "; ".join([c.get("type", "") for c in constraints])
                info_str += f"> Constraints: {constraint_str}\n"
        info_str += "\n"
    return info_str


def assemble_context(selected_ids, component_info_mode="kg+component",
                     hard_mode="none", level="Easy"):
    """Unified context assembly.

    Args:
        selected_ids: list of component IDs from Stage 1
        component_info_mode: "component" | "kg" | "kg+component" | "none"
        hard_mode: "none" | "retrieval" (future: retrieval injects reference circuits)
        level: "Easy" | "Medium" | "Hard"

    Returns:
        (system_rules: str, user_context: str)
    """
    # System message: universal rules (~300 tokens, always)
    system_rules = rule_trigger.get_universal_rules()

    # User context: filtered components + triggered rules
    parts = []

    # 1. Filtered component details
    comp_info = _get_filtered_component_info(selected_ids, component_info_mode)
    if comp_info:
        parts.append("## Available Components (selected for this task)\n\n" + comp_info)

    # 2. Auto-triggered design rules
    triggered = rule_trigger.get_triggered_rules(selected_ids)
    if triggered:
        parts.append(triggered)

    # 3. Reference circuits (Hard + retrieval mode only)
    if level == "Hard" and hard_mode == "retrieval":
        import circuit_retriever
        results = circuit_retriever.retrieve(selected_ids, top_k=3, min_overlap=1)
        refs_text = circuit_retriever.format_references(results)
        if refs_text:
            parts.append(refs_text)

    user_context = "\n\n".join(parts)
    return system_rules, user_context


if __name__ == "__main__":
    # Self-test: compare context sizes
    test_cases = [
        ("P1 Easy", ["R", "C"], "Easy"),
        ("P7 Medium", ["MGJ2D121505SC", "R", "C"], "Medium"),
        ("P17 Hard", ["UCC5390E", "IMZA65R015M2H", "MGJ2D121505SC", "R", "C", "L", "Inductor_power"], "Hard"),
        ("P34 Medium", ["STM32F103C8T6", "SN65HVD230", "R", "C"], "Medium"),
        ("P46 Medium", ["ISO7741", "SN65HVD230", "NXE1S0303MC", "R", "C"], "Medium"),
    ]

    print(f"{'Task':<15} {'System':>8} {'User ctx':>10} {'Total':>8} {'Comp info':>10} {'Rules':>8}")
    print("-" * 65)
    for desc, ids, level in test_cases:
        sys_rules, user_ctx = assemble_context(ids, level=level)
        comp_info = _get_filtered_component_info(ids)
        triggered = rule_trigger.get_triggered_rules(ids)
        total = len(sys_rules) + len(user_ctx)
        print(f"{desc:<15} {len(sys_rules):>8} {len(user_ctx):>10} {total:>8} {len(comp_info):>10} {len(triggered):>8}")

    # Compare with full 48-component injection
    all_ids = []
    with open(os.path.join(BASE_DIR, "component.json")) as f:
        all_ids = [c["id"] for c in json.load(f)["components"]]
    full_info = _get_filtered_component_info(all_ids)
    print(f"\n{'Full 48-comp':<15} {'N/A':>8} {len(full_info):>10}")
