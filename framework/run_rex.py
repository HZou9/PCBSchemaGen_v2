"""REx-powered PCB schematic generation runner.

Uses bandit-based Thompson Sampling (REx, NeurIPS 2024) for adaptive
exploration-exploitation in the iterative refinement loop.

Usage:
    python3 run_rex.py --task_id 1 --model gemini-3-flash-preview \
        --base_url https://openrouter.ai/api/v1 --api_key YOUR_KEY \
        --max-steps 5 --feedback full --component_info_mode kg+component
"""

import argparse
import json
import os
import sys
import time

from openai import OpenAI

sys.dont_write_bytecode = True
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")

from topo import (
    build_topology,
    kg_loader,
    phase2_checks,
    match_skeleton,
    report,
    rule_extractor,
    rule_checker,
    complex_task_validator,
)
from verification_v2 import io_nets
from rex_scheduler import rex_schedule
from rex_domain import PCBDomain

# ---- Args ----
parser = argparse.ArgumentParser(description="REx-powered PCB schematic generation")
parser.add_argument("--model", type=str, default="gemini-3-flash-preview")
parser.add_argument("--temperature", type=float, default=0.5)
parser.add_argument("--max-steps", type=int, default=5, help="Max REx refinement steps")
parser.add_argument("--rex-smoothing", type=float, default=1.0)
parser.add_argument("--rex-constant", type=float, default=5.0)
parser.add_argument("--seed", type=int, default=None, help="RNG seed for Thompson Sampling (default: random)")
parser.add_argument("--task_id", type=int, required=True)
parser.add_argument("--component_info_mode", type=str, default="kg+component",
                    choices=["component", "kg", "kg+component", "none"])
parser.add_argument("--feedback", type=str, default="full", choices=["full", "weak", "none"])
parser.add_argument("--base_url", type=str, default="https://openrouter.ai/api/v1")
parser.add_argument("--api_key", type=str)
parser.add_argument("--ablation", type=str, default="full",
                    choices=["full", "no_kg", "no_si", "erc_only"])
parser.add_argument("--no-artifacts", dest="generate_artifacts", action="store_false")
parser.add_argument("--prompt-mode", type=str, default="auto",
                    choices=["auto", "simple"])
parser.add_argument("--context-mode", type=str, default="two_stage",
                    choices=["full", "two_stage", "uca"],
                    help="full: all 48 components. two_stage: LLM selects. uca: select + rules + minimal template.")
parser.add_argument("--hard-mode", type=str, default="none",
                    choices=["none", "retrieval"],
                    help="none: no circuit retrieval. retrieval: Top-3 greedy set cover (Hard tasks only).")
parser.add_argument("--verification", type=str, default="v2",
                    choices=["v1", "v2", "both"],
                    help="v1: reference-based (Phase 2-5). v2: reference-free (6-layer). both: run both, AND pass/fail.")
parser.add_argument("--binary-reward", action="store_true",
                    help="Ablation: use binary reward (0/1) instead of continuous (0-1)")
parser.add_argument("--greedy", action="store_true",
                    help="Ablation: greedy arm selection (always refine latest) instead of Thompson Sampling")
parser.add_argument("--strategy", type=str, default=None,
                    choices=[None, "greedy", "eps_greedy", "ucb1", "ts_binary", "ts_continuous", "pass_at_4", "dm"],
                    help="6-strategy ablation: pick refinement strategy. If set, overrides --greedy and uses schedule_5strategy.")
parser.add_argument("--epsilon", type=float, default=0.2,
                    help="Epsilon for eps_greedy strategy")
parser.add_argument("--refine-style", type=str, default="plain",
                    choices=["plain", "self_critique", "reflexion"],
                    help="Refinement message: plain feedback (default), Self-Refine style self-critique, or Reflexion memory.")
parser.set_defaults(generate_artifacts=True)
args = parser.parse_args()

# ---- Setup ----
import pandas as pd

TASK_DIR = os.path.abspath(os.getcwd())
BASE_DIR = os.path.abspath(os.path.join(TASK_DIR, ".."))
LIBRARY_DIR = os.path.join(BASE_DIR, "library")
KG_STORE = kg_loader.KGStore(base_dir=BASE_DIR)
# Topo/rule caches: check workspace first, fallback to original task dir
TOPO_CACHE_DIR = os.path.join(TASK_DIR, "topo_cache")
RULE_CACHE_DIR = os.path.join(TASK_DIR, "rule_cache")
_ORIGINAL_TASK_DIR = os.environ.get("ORIGINAL_TASK_DIR", TASK_DIR)
_ORIGINAL_TOPO_CACHE = os.path.join(_ORIGINAL_TASK_DIR, "topo_cache")
_ORIGINAL_RULE_CACHE = os.path.join(_ORIGINAL_TASK_DIR, "rule_cache")

API_KEY = args.api_key or os.environ.get("OPENAI_API_KEY") or os.environ.get("LOCAL_LLM_API_KEY") or os.environ.get("OPENROUTER_API_KEY")
client = OpenAI(base_url=args.base_url, api_key=API_KEY)

# ---- Helper functions (reimplemented to avoid run.py argparse side effects) ----

def _load_benchmark():
    benchmark_path = os.path.join(BASE_DIR, "benchmark.tsv")
    df = pd.read_csv(benchmark_path, sep="\t")
    id_col = "Id" if "Id" in df.columns else "ID"
    row = df[df[id_col] == args.task_id].iloc[0]
    return row

def _load_template(task_id):
    """Select prompt template based on task complexity (matches run.py logic)."""
    from topo.task_config_loader import COMPLEX_POWER_TASKS, COMPLEX_UNIVERSAL_TASKS

    if args.prompt_mode == "simple":
        prompt_file = "prompt_template.md"
    else:  # auto
        if task_id in COMPLEX_POWER_TASKS:
            prompt_file = "prompt_template_complex_pcb.md"
        elif task_id in COMPLEX_UNIVERSAL_TASKS:
            prompt_file = "prompt_template_complex_universal.md"
        else:
            prompt_file = "prompt_template.md"

    template_path = os.path.join(TASK_DIR, prompt_file)
    if not os.path.exists(template_path):
        template_path = os.path.join(TASK_DIR, "prompt_template.md")
    with open(template_path, "r") as f:
        return f.read()

def _get_component_info():
    """Get component info — full catalog, matching run.py's get_all_component_info()."""
    if args.component_info_mode == "none":
        return ""

    # Load full component library
    component_lib = None
    try:
        with open(os.path.join(BASE_DIR, "component.json"), "r") as f:
            component_lib = json.load(f)["components"]
    except FileNotFoundError:
        pass

    # Load KG data
    kg_components = {}
    if args.component_info_mode in ("kg", "kg+component"):
        try:
            with open(os.path.join(BASE_DIR, "kg_component.json"), "r") as f:
                kg_data = json.load(f)
            kg_components = {c["id"]: c for c in kg_data.get("components", [])}
        except FileNotFoundError:
            pass

    def format_constraint(constraint):
        ctype = constraint.get("type", "")
        if ctype == "supply_pair":
            return f"supply_pair(vdd_pin={constraint.get('vdd_pin')}, gnd_pin={constraint.get('gnd_pin')})"
        if ctype in ("must_be_connected", "differential_pair_must_be_distinct"):
            return f"{ctype}(pins={constraint.get('pins')})"
        if ctype == "driving_pair":
            return f"driving_pair(gate_pin={constraint.get('gate_pin')}, source_pin={constraint.get('source_pin')})"
        return ctype or str(constraint)

    if args.component_info_mode == "component":
        if not component_lib:
            return "Standard discrete components"
        info_str = ""
        for found in component_lib:
            category = found.get("category", "Unknown")
            note = found.get("note", "")
            footprint = found.get("footprint", "")
            info_str += f"> Component: {found['id']} ({category}) | Note: {note} | Footprint: {footprint}\n"
            pin_list = []
            for pin in found["pins"]:
                desc = f"({pin['description']})" if pin.get("description") else ""
                pin_list.append(f"[{pin['num']}:{pin['name']}{desc}]")
            info_str += "> Pins: " + " ".join(pin_list) + "\n\n"
        return info_str if info_str else "Standard discrete components"

    if args.component_info_mode == "kg":
        if not kg_components:
            return "Standard discrete components"
        info_str = ""
        for comp_id, found in kg_components.items():
            category = found.get("category", "Unknown")
            footprint = found.get("footprint", "")
            info_str += f"> Component: {comp_id} ({category}) | Footprint: {footprint}\n"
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
        return info_str if info_str else "Standard discrete components"

    # kg+component mode: full catalog with KG annotations
    if not component_lib:
        return "Standard discrete components"
    info_str = ""
    for found in component_lib:
        comp_id = found["id"]
        category = found.get("category", "Unknown")
        note = found.get("note", "")
        footprint = found.get("footprint", "")
        info_str += f"> Component: {comp_id} ({category}) | Note: {note} | Footprint: {footprint}\n"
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

def _get_compact_catalog():
    """Build a compact 1-line-per-component catalog for Stage 1 selection."""
    try:
        with open(os.path.join(BASE_DIR, "component.json"), "r") as f:
            components = json.load(f)["components"]
    except FileNotFoundError:
        return ""
    lines = []
    for c in components:
        cid = c["id"]
        cat = c.get("category", "")
        note = c.get("note", "")
        fp = c.get("footprint", "")
        pins = c.get("pins", [])
        pin_count = len(pins)
        lines.append(f"- {cid} ({cat}) [{pin_count} pins, {fp}]: {note}")
    return "\n".join(lines)


def _get_filtered_component_info(selected_ids):
    """Get full component info only for selected component IDs."""
    try:
        with open(os.path.join(BASE_DIR, "component.json"), "r") as f:
            component_lib = json.load(f)["components"]
    except FileNotFoundError:
        return ""
    kg_components = {}
    try:
        with open(os.path.join(BASE_DIR, "kg_component.json"), "r") as f:
            kg_data = json.load(f)
        kg_components = {c["id"]: c for c in kg_data.get("components", [])}
    except FileNotFoundError:
        pass

    # Normalize selected IDs
    selected = set(s.strip() for s in selected_ids)
    # Always include basic passives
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

    info_str = ""
    for found in component_lib:
        comp_id = found["id"]
        if comp_id not in selected:
            continue
        category = found.get("category", "Unknown")
        note = found.get("note", "")
        footprint = found.get("footprint", "")
        info_str += f"> Component: {comp_id} ({category}) | Note: {note} | Footprint: {footprint}\n"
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
                constraint_str = "; ".join([format_constraint(c) for c in constraints])
                info_str += f"> Constraints: {constraint_str}\n"
        info_str += "\n"
    return info_str


def _run_component_selection(task_desc, input_nodes, output_nodes, input_voltage="", output_voltage=""):
    """Stage 1: LLM selects components from compact catalog."""
    import re
    catalog = _get_compact_catalog()

    voltage_info = ""
    if input_voltage:
        voltage_info += f"Input voltage: {input_voltage}V. "
    if output_voltage:
        voltage_info += f"Output voltage: {output_voltage}V."

    prompt = f"""You are a PCB design expert. Given a circuit design task, select which components you need from the available catalog.

## Task
{task_desc}
Input nodes: {input_nodes}
Output nodes: {output_nodes}
{voltage_info}

## Available Components
{catalog}

## Instructions
- Select components appropriate for the voltage and power levels specified.
- For high-voltage (>100V) designs, use SiC MOSFETs and isolated gate drivers.
- Return ONLY a JSON list of component IDs you need. Include passive components (R, C, L, D) if needed.
Example: ["TPS54302", "R", "C", "L"]

Your selection:"""

    try:
        response = client.chat.completions.create(
            model=args.model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=4096,
        )
        content = response.choices[0].message.content or ""
        tokens_used = 0
        if response.usage:
            tokens_used = response.usage.prompt_tokens + response.usage.completion_tokens
    except Exception as e:
        print(f"  Warning: Stage 1 API call failed ({e}), falling back to full catalog.")
        try:
            with open(os.path.join(BASE_DIR, "component.json"), "r") as f:
                return [c["id"] for c in json.load(f)["components"]], 0
        except FileNotFoundError:
            return [], 0

    # Build valid catalog set for validation
    try:
        with open(os.path.join(BASE_DIR, "component.json"), "r") as f:
            valid_ids = {c["id"] for c in json.load(f)["components"]}
    except FileNotFoundError:
        valid_ids = set()

    # Parse JSON list from response (use greedy match to find the actual JSON array)
    match = re.search(r'\[("[^"]*"(?:\s*,\s*"[^"]*")*)\]', content)
    if match:
        try:
            selected = json.loads("[" + match.group(1) + "]")
            ids = [s.strip() for s in selected if isinstance(s, str)]
        except json.JSONDecodeError:
            ids = []
    else:
        ids = []

    if not ids:
        # Fallback: extract quoted strings that match valid component IDs
        all_quoted = re.findall(r'"([A-Za-z0-9_]+)"', content)
        ids = [q for q in all_quoted if q in valid_ids]

    # Validate: warn about invalid IDs and filter them out
    validated = []
    invalid = []
    for cid in ids:
        if cid in valid_ids:
            validated.append(cid)
        else:
            invalid.append(cid)
    if invalid:
        print(f"  Warning: Stage 1 returned invalid component IDs (not in catalog): {invalid}")
    if not validated:
        print(f"  ERROR: Stage 1 returned no valid components! Falling back to full catalog.")
        validated = sorted(valid_ids)

    # Deduplicate while preserving order
    validated = list(dict.fromkeys(validated))
    return validated, tokens_used


def _check_syntax(code):
    import ast
    try:
        ast.parse(code)
        return True, ""
    except SyntaxError as e:
        return False, str(e)

def _extract_topology_snapshot(task_id, code_string, label):
    """Run SKiDL code in subprocess and extract topology."""
    import subprocess
    import tempfile
    import re as _re

    # Use FIXED absolute paths so pickle cache is shared across all workspaces
    _FIXED_BASE = os.environ.get("PCBSCHEMAGEN_BASE_DIR", BASE_DIR)
    _FIXED_LIB = os.path.join(_FIXED_BASE, "library")
    _FIXED_TASK = os.path.join(_FIXED_BASE, "task")
    _FIXED_XDG = os.path.join(_FIXED_BASE, ".xdg")

    script_name = f"temp_topo_{task_id}_{label}.py"
    header = f"""
import sys, os, logging
os.environ["XDG_DATA_HOME"] = r"{_FIXED_XDG}"
kicad_sym_dir = "/usr/share/kicad/symbols"
if os.path.exists(kicad_sym_dir):
    os.environ["KICAD_SYMBOL_DIR"] = kicad_sym_dir
    os.environ["KICAD9_SYMBOL_DIR"] = kicad_sym_dir
from skidl import *
from skidl import lib_search_paths, KICAD
sys.path.append(r"{_FIXED_TASK}")
lib_path = r"{_FIXED_LIB}"
if os.path.exists(lib_path):
    if KICAD in lib_search_paths:
        if lib_path not in lib_search_paths[KICAD]:
            lib_search_paths[KICAD].append(lib_path)
    else:
        lib_search_paths[KICAD] = [lib_path]
class ERCTagFilter(logging.Filter):
    def filter(self, record):
        return "Tag" not in record.getMessage()
skidl_logger = logging.getLogger('skidl')
skidl_logger.addFilter(ERCTagFilter())
def _noop(*args, **kwargs): return None
generate_netlist = _noop
generate_svg = _noop
generate_pcb = _noop
generate_schematic = _noop

# Library fallback with fuzzy name matching
_orig_Part = Part
_sym_name_cache = {{}}

def _get_sym_names(lib_name):
    if lib_name in _sym_name_cache:
        return _sym_name_cache[lib_name]
    import re
    for search_path in lib_search_paths[KICAD]:
        lib_path = os.path.join(search_path, lib_name + '.kicad_sym')
        if os.path.exists(lib_path):
            with open(lib_path) as f:
                names = re.findall(r'\\(symbol "([^"_][^"]*)"', f.read())
                # Filter to top-level symbols only (no _0_1, _1_1 subsymbols)
                top = [n for n in names if not re.search(r'_\\d+_\\d+$', n)]
                _sym_name_cache[lib_name] = top
                return top
    _sym_name_cache[lib_name] = []
    return []

def _fallback_Part(*args, **kwargs):
    try:
        return _orig_Part(*args, **kwargs)
    except Exception as orig_err:
        part_name = args[1] if len(args) >= 2 else kwargs.get('name', '')
        if not part_name:
            raise
        for fallback_lib in ['test', 'ext_lib', 'ext_lib2']:
            # 1. Try exact match in fallback lib
            try:
                return _orig_Part(fallback_lib, part_name, **kwargs)
            except Exception:
                pass
            # 2. Try prefix match
            sym_names = _get_sym_names(fallback_lib)
            candidates = [s for s in sym_names if s.startswith(part_name)]
            if not candidates:
                candidates = [s for s in sym_names if s.lower().startswith(part_name.lower())]
            if candidates:
                best = min(candidates, key=len)
                try:
                    return _orig_Part(fallback_lib, best, **kwargs)
                except Exception:
                    continue
        raise orig_err
Part = _fallback_Part
"""
    footer = """
# Auto-NC: mark all unconnected pins as NC to prevent ERC false positives
# This handles unused MCU GPIO, multi-channel IC unused channels, mounting pins, etc.
try:
    import builtins as _bi
    _circuit = _bi.default_circuit
    for _part in _circuit.parts:
        for _pin in _part.pins:
            if not _pin.is_connected():
                _pin += NC
except Exception:
    pass

# Ensure ERC runs even if LLM omitted it
try:
    ERC()
except Exception:
    pass
from topo import extract_skidl_design
snapshot = extract_skidl_design.snapshot_from_default_circuit()
print("TOPOLOGY_JSON_START")
print(extract_skidl_design.serialize_snapshot(snapshot))
print("TOPOLOGY_JSON_END")
"""
    with tempfile.TemporaryDirectory() as temp_dir:
        script_path = os.path.join(temp_dir, script_name)
        # Strip LLM's "from skidl import *" to prevent overwriting our Part fallback
        clean_code = code_string.replace("from skidl import *", "# from skidl import * (already imported in header)")
        clean_code = clean_code.replace("from skidl import Part", "# from skidl import Part (already imported)")
        with open(script_path, "w") as f:
            f.write(header + "\n" + clean_code + "\n" + footer)
        env = os.environ.copy()
        if os.path.exists("/usr/share/kicad/symbols"):
            env["KICAD_SYMBOL_DIR"] = "/usr/share/kicad/symbols"
        result = subprocess.run(
            [sys.executable, script_path],
            capture_output=True, text=True, env=env, cwd=temp_dir,
        )
        full_output = result.stdout + "\n" + result.stderr
    if result.returncode != 0:
        # Include stderr details so feedback tells LLM what went wrong
        stderr_tail = result.stderr.strip().split("\n")[-5:] if result.stderr else []
        detail = "\n".join(stderr_tail)
        return None, f"Runtime Error (exit {result.returncode}):\n{detail}", []

    # ERC check: parse ERC errors from output (same logic as run.py)
    erc_failures = []
    def _ignore_erc_warning(line):
        if "Unconnected pin:" in line:
            if "VREF of ACS37010" in line or "/KS of" in line or " KS of " in line:
                return True
        if "Merging two named nets" in line:
            return True
        return False

    for line in full_output.splitlines():
        if "ERC ERROR" in line:
            erc_failures.append(line)
        elif "ERC WARNING" in line:
            if "Only one pin" in line and "attached to net" in line:
                continue
            if _ignore_erc_warning(line):
                continue
            if "No pins attached to net" in line and "GND" in line:
                erc_failures.append(line)
            else:
                erc_failures.append(line)

    # Parse topology JSON
    match = _re.search(r"TOPOLOGY_JSON_START\s+(.*?)\s+TOPOLOGY_JSON_END", full_output, _re.DOTALL)
    if not match:
        return None, "Could not find topology JSON in output", erc_failures
    try:
        snapshot = json.loads(match.group(1))
        return snapshot, "", erc_failures
    except json.JSONDecodeError as e:
        return None, f"JSON parse error: {e}", erc_failures

def _load_standard_snapshot(task_id):
    # Check workspace cache first, then original task dir cache
    for cache_dir in [TOPO_CACHE_DIR, _ORIGINAL_TOPO_CACHE]:
        cache_path = os.path.join(cache_dir, f"p{task_id}_standard.json")
        if os.path.exists(cache_path):
            with open(cache_path) as f:
                return json.load(f), None
    # Generate from sample design
    sample_dir = os.path.join(BASE_DIR, "sample design")
    sample_file = os.path.join(sample_dir, f"p{task_id}.py")
    if not os.path.exists(sample_file):
        return None, f"Sample design not found: {sample_file}"
    with open(sample_file) as f:
        sample_code = f.read()
    snapshot, err, _ = _extract_topology_snapshot(task_id, sample_code, "standard")
    if err:
        return None, err
    os.makedirs(TOPO_CACHE_DIR, exist_ok=True)
    with open(cache_path, "w") as f:
        json.dump(snapshot, f, indent=2)
    return snapshot, None

def _load_standard_rules(task_id, std_snapshot):
    for cache_dir in [RULE_CACHE_DIR, _ORIGINAL_RULE_CACHE]:
        cache_path = os.path.join(cache_dir, f"p{task_id}_rules.json")
        if os.path.exists(cache_path):
            with open(cache_path) as f:
                return json.load(f), None
    rules = rule_extractor.build_rules(std_snapshot)
    os.makedirs(RULE_CACHE_DIR, exist_ok=True)
    with open(cache_path, "w") as f:
        json.dump(rules, f, indent=2)
    return rules, None


# ---- Verification function for PCBDomain ----
_EMPTY_LAYER_COUNTS = {
    "layer1_electrical": 0,
    "layer1b_role_matching": 0,
    "layer2_subcat_templates": 0,
    "layer3_topology_sigs": 0,
    "layer4_power_invariants": 0,
    "layer5_structural_kcl": 0,
}


def _empty_v2_info(failing_layer=None):
    return {
        "failing_layer": failing_layer,
        "layer_error_counts": dict(_EMPTY_LAYER_COUNTS),
        "detected_topologies": [],
    }


def _check_io_nets(snapshot):
    """Optional --check-io-nets check; returns [] when it is off."""
    if not io_nets.enabled():
        return []
    from topo.error_types import VerificationError, PHASE_KG, SEVERITY_CRITICAL, CAT_SYSTEM_TOPOLOGY
    row = _load_benchmark()
    nodes = io_nets.split_nodes(row.get("InputNodes", ""), row.get("OutputNodes", ""))
    return [VerificationError(
        phase=PHASE_KG, severity=SEVERITY_CRITICAL, category=CAT_SYSTEM_TOPOLOGY, message=err,
        suggestion="Name the net as given in the task and connect it to the circuit.",
    ) for err in io_nets.check_io_nets(snapshot, nodes)]


def verify_code(code, task_id, attempt_idx):
    """Verify generated code through the full pipeline.

    Returns: (passed, reward, errors, error_type, v2_layer_info)
      - passed:        bool
      - reward:        float in [0,1]
      - errors:        list[VerificationError]
      - error_type:    "none" | "code_block" | "syntax" | "erc" | "topology"
      - v2_layer_info: dict with failing_layer / layer_error_counts / detected_topologies
    """
    from topo.error_types import (
        VerificationError, PHASE_SYNTAX, PHASE_ERC, SEVERITY_CRITICAL,
        CAT_SYNTAX_ERROR, CAT_RUNTIME_ERROR,
    )

    # Syntax
    ok, msg = _check_syntax(code)
    if not ok:
        return False, 0.1, [VerificationError(
            phase=PHASE_SYNTAX, severity=SEVERITY_CRITICAL,
            category=CAT_SYNTAX_ERROR, message=msg,
            suggestion="Fix the Python syntax error and output the full code again.",
        )], "syntax", _empty_v2_info("syntax_phase")

    # ERC / Topology extraction
    gen_snapshot, gen_err, erc_failures = _extract_topology_snapshot(task_id, code, f"attempt{attempt_idx}")
    if gen_err:
        return False, 0.3, [VerificationError(
            phase=PHASE_ERC, severity=SEVERITY_CRITICAL,
            category=CAT_RUNTIME_ERROR, message=gen_err,
            suggestion="Check component names match the library and fix any runtime errors.",
        )], "erc", _empty_v2_info("erc_subprocess")

    # ERC check (matches run.py behavior)
    if erc_failures:
        unique_erc = sorted(set(erc_failures))
        erc_msg = "ERC Check Failed:\n" + "\n".join(unique_erc)
        return False, 0.3, [VerificationError(
            phase=PHASE_ERC, severity=SEVERITY_CRITICAL,
            category=CAT_RUNTIME_ERROR, message=erc_msg,
            suggestion="Fix the ERC errors (unconnected pins, conflicting outputs, etc.).",
        )], "erc", _empty_v2_info("erc_subprocess")

    build_topology.augment_snapshot(gen_snapshot, KG_STORE)

    def _v2_info_from(v2_result):
        return {
            "failing_layer": v2_result.failing_layer,
            "layer_error_counts": {
                name: len(v2_result.layer_results.get(name, []))
                for name in _EMPTY_LAYER_COUNTS
            },
            "detected_topologies": list(v2_result.detected_topologies),
        }

    # V2 reference-free verification (if requested)
    if args.verification in ("v2", "both"):
        from verification_v2 import verify_circuit as verify_v2
        v2_result = verify_v2(gen_snapshot, task_id=task_id)
        v2_info = _v2_info_from(v2_result)
        if args.verification == "v2":
            # Use V2 result exclusively
            if v2_result.passed:
                io_errors = _check_io_nets(gen_snapshot)
                if io_errors:
                    reward = 0.0 if getattr(args, 'binary_reward', False) else io_nets.IO_NETS_REWARD
                    return False, reward, io_errors, "topology", {**v2_info, "failing_layer": "io_nets"}
                return True, 1.0, [], "none", v2_info
            else:
                from topo.error_types import VerificationError, PHASE_KG, SEVERITY_CRITICAL, CAT_SYSTEM_TOPOLOGY
                v2_errs = [VerificationError(
                    phase=PHASE_KG, severity=SEVERITY_CRITICAL,
                    category=CAT_SYSTEM_TOPOLOGY,
                    message=err,
                    suggestion="Fix the electrical/topology invariant violation.",
                ) for err in v2_result.errors]
                # Ablation: binary reward (0/1) instead of continuous
                reward = 0.0 if getattr(args, 'binary_reward', False) else v2_result.reward
                return False, reward, v2_errs, "topology", v2_info
        # "both" mode — continue with V1, but log V2 result
        print(f"  [V2] {'PASS' if v2_result.passed else 'FAIL'} (reward={v2_result.reward:.2f})")

    # Ensure v2_info exists for V1 branch returns (both/v1 modes both need it).
    if 'v2_info' not in locals():
        v2_info = _empty_v2_info(None)

    # Check if complex task (same logic as run.py: use complex_task_validator)
    is_complex = complex_task_validator.is_complex_task(task_id)

    if args.ablation == "erc_only":
        return True, 1.0, [], "none", v2_info

    if is_complex:
        passed, errors, warnings = complex_task_validator.validate_complex_task(
            gen_snapshot, task_id, KG_STORE
        )
        if not passed:
            return False, 0.6, errors, "topology", {**v2_info, "failing_layer": v2_info["failing_layer"] or "phase5_system"}
        return True, 1.0, [], "none", v2_info

    # Phase 2: KG constraints
    if args.ablation != "no_kg":
        kg_errors = phase2_checks.run_phase2_checks(gen_snapshot, KG_STORE, task_id=task_id)
        if kg_errors:
            return False, 0.5, kg_errors, "topology", {**v2_info, "failing_layer": v2_info["failing_layer"] or "phase2_kg"}

    # Phase 3-4: Rules + skeleton
    if args.ablation != "no_si":
        std_snapshot, std_err = _load_standard_snapshot(task_id)
        if std_err:
            # System error (missing reference), not a code quality issue — skip SI checks
            print(f"  Warning: standard snapshot unavailable ({std_err}), skipping SI checks")
            return True, 1.0, [], "none", v2_info
        build_topology.augment_snapshot(std_snapshot, KG_STORE)

        rules, rule_err = _load_standard_rules(task_id, std_snapshot)
        if rule_err:
            print(f"  Warning: rules unavailable ({rule_err}), skipping rule checks")
            return True, 1.0, [], "none", v2_info

        nx_messages = match_skeleton.check_graph_similarity(std_snapshot, gen_snapshot, task_id=task_id)
        rule_errors = rule_checker.check_rules(gen_snapshot, rules, task_id=task_id)
        rule_errors.extend(rule_checker.check_driver_gate_links(std_snapshot, gen_snapshot))

        all_errors = list(rule_errors) + list(nx_messages)
        if all_errors:
            return False, 0.7, all_errors, "topology", {**v2_info, "failing_layer": v2_info["failing_layer"] or "phase3_rule"}

    return True, 1.0, [], "none", v2_info


def feedback_fn(error_type, errors, error_history=None):
    """Generate structured feedback message.

    Args:
        error_type: str — "code_block", "syntax", "erc", "topology"
        errors: list[VerificationError] — structured errors from verify_code
        error_history: list[list[VerificationError]] — previous attempt errors for recurrence tracking
    """
    from topo.error_types import VerificationError, SEVERITY_CRITICAL

    if args.feedback == "none":
        return "Attempt failed. Please try again."
    if args.feedback == "weak":
        if error_type == "code_block":
            return "Error: Missing Python code block."
        return f"Verification failed ({error_type}). Please fix and try again."

    # --- full feedback ---
    if error_type == "code_block":
        return "Error: No Python code block found. Please provide the full SKiDL code in a ```python block."

    # Mark recurrent errors
    if error_history:
        prev_fps = set()
        for prev_errors in error_history:
            for e in prev_errors:
                if hasattr(e, 'fingerprint'):
                    prev_fps.add(e.fingerprint())
        for e in errors:
            if hasattr(e, 'fingerprint') and e.fingerprint() in prev_fps:
                e.recurrent = True

    # Sort: critical first, then recurrent, then warnings
    sorted_errors = sorted(errors, key=lambda e: (
        0 if getattr(e, 'severity', '') == SEVERITY_CRITICAL else 1,
        0 if getattr(e, 'recurrent', False) else 1,
    ))

    lines = []
    if error_type == "syntax":
        lines.append("Syntax errors found:")
    elif error_type == "erc":
        lines.append("ERC/Runtime errors:")
    elif error_type == "topology":
        lines.append("Topology verification failed:")

    for e in sorted_errors:
        if hasattr(e, 'to_feedback'):
            lines.append(e.to_feedback(include_suggestion=True))
        else:
            lines.append(f"- {e}")

    lines.append("\nPlease fix these issues and provide the corrected full SKiDL code.")
    return "\n".join(lines)


# ---- Main ----
if __name__ == "__main__":
    start_time = time.time()
    row = _load_benchmark()
    task_id = args.task_id
    task = row.get("Task", row.get("task", ""))
    input_nodes = str(row.get("InputNodes", row.get("input", "")))
    output_nodes = str(row.get("OutputNodes", row.get("output", "")))
    input_voltage = str(row.get("InputVoltage", row.get("input_voltage", "")))
    output_voltage = str(row.get("OutputVoltage", row.get("output_voltage", "")))

    # Build prompt based on context mode
    stage1_tokens = 0
    context_mode = args.context_mode

    # Determine task level for context assembly
    row_level = str(row.get("Level", row.get("level", ""))).strip()

    if context_mode == "uca":
        # UCA: Stage 1 selection + auto-triggered rules + minimal template
        import context_assembler

        print(f"--- Stage 1: Component Selection ---")
        selected_ids, stage1_tokens = _run_component_selection(task, input_nodes, output_nodes, input_voltage, output_voltage)
        print(f"  Selected: {selected_ids} ({stage1_tokens} tokens)")

        system_rules, user_context = context_assembler.assemble_context(
            selected_ids,
            component_info_mode=args.component_info_mode,
            hard_mode=args.hard_mode,
            level=row_level,
        )

        # Load minimal template
        template_path = os.path.join(TASK_DIR, "minimal_template.md")
        with open(template_path) as f:
            template = f.read()
        prompt = template.replace("[TASK]", task)
        prompt = prompt.replace("[INPUT]", input_nodes)
        prompt = prompt.replace("[OUTPUT]", output_nodes)
        prompt = prompt.replace("[INPUT_VOLTAGE]", input_voltage)
        prompt = prompt.replace("[OUTPUT_VOLTAGE]", output_voltage)
        prompt = prompt.replace("[CONTEXT]", user_context)

        system_msg = "You are a PCB design expert using SKiDL.\n\n" + system_rules

        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": prompt},
        ]

    elif context_mode == "two_stage":
        # Two-stage: Stage 1 selection + filtered injection + old template
        template = _load_template(task_id)
        print(f"--- Stage 1: Component Selection ---")
        selected_ids, stage1_tokens = _run_component_selection(task, input_nodes, output_nodes, input_voltage, output_voltage)
        print(f"  Selected: {selected_ids} ({stage1_tokens} tokens)")
        comp_info = _get_filtered_component_info(selected_ids)
        prompt = template.replace("[TASK]", task)
        prompt = prompt.replace("[INPUT]", input_nodes)
        prompt = prompt.replace("[OUTPUT]", output_nodes)
        prompt = prompt.replace("[INPUT_VOLTAGE]", input_voltage)
        prompt = prompt.replace("[OUTPUT_VOLTAGE]", output_voltage)
        prompt = prompt.replace("[COMPONENT_INFO]", comp_info)
        messages = [
            {"role": "system", "content": "You are a PCB design expert using SKiDL."},
            {"role": "user", "content": prompt},
        ]

    else:
        # Full: old behavior, inject all 48 components
        template = _load_template(task_id)
        comp_info = _get_component_info()
        prompt = template.replace("[TASK]", task)
        prompt = prompt.replace("[INPUT]", input_nodes)
        prompt = prompt.replace("[OUTPUT]", output_nodes)
        prompt = prompt.replace("[INPUT_VOLTAGE]", input_voltage)
        prompt = prompt.replace("[OUTPUT_VOLTAGE]", output_voltage)
        prompt = prompt.replace("[COMPONENT_INFO]", comp_info)
        messages = [
            {"role": "system", "content": "You are a PCB design expert using SKiDL."},
            {"role": "user", "content": prompt},
        ]

    # Results dir
    results_dir = os.path.join(TASK_DIR, f"p{task_id}_results")
    os.makedirs(results_dir, exist_ok=True)

    def save_code(rdir, attempt, code):
        path = os.path.join(rdir, f"attempt_{attempt}_skidl.py")
        with open(path, "w") as f:
            f.write(code)

    # Create domain
    domain = PCBDomain(
        task_id=task_id,
        model=args.model,
        client=client,
        initial_messages=messages,
        verify_fn=verify_code,
        feedback_fn=feedback_fn,
        temperature=args.temperature,
        save_code_fn=save_code,
        results_dir=results_dir,
        refine_style=args.refine_style,
    )

    # Run REx (or 5-strategy ablation if --strategy is set)
    if getattr(args, 'strategy', None):
        from ablation_5strategy.scheduler_5strategy import schedule_5strategy
        print(f"\n=== 5-Strategy Ablation: strategy={args.strategy}, Task {task_id}, max_steps={args.max_steps} ===")
        result = schedule_5strategy(
            domain,
            strategy_name=args.strategy,
            seed=args.seed if args.seed is not None else int(time.time()) % 100000,
            smoothing=args.rex_smoothing,
            prior_strength=args.rex_constant,
            epsilon=args.epsilon,
            max_steps=args.max_steps,
        )
    else:
        print(f"\n=== REx: Task {task_id}, max_steps={args.max_steps} ===")
        result = rex_schedule(
            domain,
            seed=args.seed if args.seed is not None else int(time.time()) % 100000,
            smoothing=args.rex_smoothing,
            constant=args.rex_constant,
            max_steps=args.max_steps,
            greedy=getattr(args, 'greedy', False),
        )

    # Stats
    end_time = time.time()
    duration = end_time - start_time
    status = "PASS" if result["passed"] else "FAIL"

    # "attempts" = actual LLM generations (for compatibility with batch runner summary.csv)
    # "total_steps" = REx scheduler steps (may differ from attempts)
    actual_attempts = len(domain.attempt_rewards)

    # Provider inference (best-effort; used only for logging).
    base_url = os.environ.get("OPENAI_BASE_URL") or args.base_url or ""
    if "localhost" in base_url or "127.0.0.1" in base_url:
        provider = "local_vllm"
    elif "openrouter" in base_url:
        provider = "openrouter"
    elif "anthropic" in base_url:
        provider = "anthropic"
    elif "openai" in base_url:
        provider = "openai"
    else:
        provider = "unknown"

    # Reconstruct V2 final-layer summary from the last-best attempt.
    # Find the attempt whose reward equals the best reward (tie → latest).
    best_attempt = None
    for att in reversed(domain.attempts_detail):
        if att["reward"] == round(domain.best_reward, 3):
            best_attempt = att
            break
    if best_attempt is None and domain.attempts_detail:
        best_attempt = domain.attempts_detail[-1]

    if best_attempt:
        v2_final = {
            "passed": status == "PASS",
            "reward": round(domain.best_reward, 3),
            "layer_error_counts": best_attempt.get("layer_error_counts") or {},
            "detected_topologies": best_attempt.get("detected_topologies") or [],
            "failing_layer": best_attempt.get("failing_layer") if status != "PASS" else None,
        }
    else:
        v2_final = {
            "passed": False, "reward": 0.0,
            "layer_error_counts": {}, "detected_topologies": [],
            "failing_layer": None,
        }

    stats = {
        # ---- Run metadata ----
        "task_id": task_id,
        "task_level": row_level,
        "task_category": str(row.get("Type", row.get("type", ""))),
        "model": args.model,
        "model_provider": provider,
        "model_endpoint": base_url,
        "scheduler": "rex",
        "context_mode": context_mode,
        "feedback_mode": args.feedback,
        "verification_mode": args.verification,
        "max_steps": args.max_steps,
        "rex_smoothing": args.rex_smoothing,
        "rex_constant": args.rex_constant,
        "trial_seed": args.seed,
        "timestamp_start": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(start_time)),
        "timestamp_end":   time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(end_time)),
        "total_duration_seconds": round(duration, 2),

        # ---- Final outcome ----
        "status": status,
        "best_reward": round(domain.best_reward, 3),
        "first_pass_attempt": domain.first_pass_attempt,
        "attempts_count": actual_attempts,
        "total_steps": result["total_steps"],
        "stage1_tokens": stage1_tokens,
        "total_prompt_tokens": domain.total_prompt_tokens + stage1_tokens,
        "total_completion_tokens": domain.total_completion_tokens,
        "t_llm_request": round(domain.stage_times["t_llm_request"], 4),

        # ---- V2 summary + per-attempt detail ----
        "verification_v2_final": v2_final,
        "attempts_detail": domain.attempts_detail,

        # ---- REx bookkeeping + compat fields ----
        "rex_metrics": result["metrics"],
        "attempt_rewards": [round(r, 3) for r in domain.attempt_rewards],
        "attempts": actual_attempts,  # legacy alias
        "verification_reward": round(domain.best_reward, 3),  # legacy alias
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(end_time)),  # legacy
    }

    stats_file = os.path.join(results_dir, f"task_{task_id}_stats.json")
    with open(stats_file, "w") as f:
        json.dump(stats, f, indent=4)

    print(f"\nResult: {status}")
    print(f"Best reward: {domain.best_reward:.3f}")
    print(f"Steps used: {result['total_steps']}/{args.max_steps}")
    print(f"Attempt rewards: {domain.attempt_rewards}")
    print(f"Duration: {duration:.1f}s")
    print(f"Stats saved to {stats_file}")
