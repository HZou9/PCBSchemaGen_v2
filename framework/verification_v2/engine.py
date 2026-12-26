"""V2 Verification Engine — unified entry point for 6-layer verification.

Usage:
    from verification_v2 import verify_circuit
    result = verify_circuit(snapshot, task_id=17)
    if result.passed:
        print(f"PASS (reward={result.reward})")
    else:
        for err in result.errors:
            print(err)
"""

import json
import os
from dataclasses import dataclass, field
from typing import List, Optional

from . import layer1_electrical
from . import layer1b_role_matching
from . import layer2_subcat_templates
from . import layer3_topology_sigs
from . import layer4_power_invariants
from . import layer5_structural_kcl


# Ordered from highest-priority (most fatal) failure to lowest.
# First layer in this list that has errors → that is the "failing layer".
_LAYER_PRIORITY = [
    "layer1_electrical",
    "layer4_power_invariants",
    "layer1b_role_matching",
    "layer2_subcat_templates",
    "layer3_topology_sigs",
    "layer5_structural_kcl",
]

# Reward returned when a layer is the failing layer (Table 10 of the paper).
DEFAULT_REWARD_MAP = {
    "layer1_electrical":       0.3,
    "layer4_power_invariants": 0.4,
    "layer1b_role_matching":   0.5,
    "layer2_subcat_templates": 0.6,
    "layer3_topology_sigs":    0.7,
    "layer5_structural_kcl":   0.8,
}


def layer_reward_map():
    """Per-layer reward constants.

    PCBSG_REWARD_MAP (JSON object, layer name -> value) overrides any subset of the
    defaults, e.g. '{"layer1_electrical": 0.24}'. Used by the reward-constant sensitivity runs.
    """
    reward_map = dict(DEFAULT_REWARD_MAP)
    raw = os.environ.get("PCBSG_REWARD_MAP", "").strip()
    if raw:
        override = json.loads(raw)
        unknown = set(override) - set(DEFAULT_REWARD_MAP)
        if unknown:
            raise ValueError(f"PCBSG_REWARD_MAP has unknown layers: {sorted(unknown)}")
        reward_map.update({k: float(v) for k, v in override.items()})
    return reward_map


@dataclass
class VerificationResult:
    passed: bool
    reward: float  # 0.0 → 1.0 continuous
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    layer_results: dict = field(default_factory=dict)  # {layer_name: [errors]}
    detected_topologies: List[str] = field(default_factory=list)  # L3 flat list
    failing_layer: Optional[str] = None  # first priority layer with errors, or None on PASS

    def __str__(self):
        if self.passed:
            return f"V2 VERIFICATION PASSED (reward={self.reward:.2f})"
        lines = [f"V2 VERIFICATION FAILED (reward={self.reward:.2f}):"]
        for layer, errs in self.layer_results.items():
            if errs:
                lines.append(f"  [{layer}] {len(errs)} errors:")
                for e in errs[:3]:
                    lines.append(f"    - {e}")
                if len(errs) > 3:
                    lines.append(f"    ... and {len(errs) - 3} more")
        return "\n".join(lines)


def verify_circuit(snapshot, task_id=None, layers=None):
    """Run V2 reference-free verification.

    Args:
        snapshot: topology snapshot (dict from extract_skidl_design)
        task_id: optional task ID for task-specific checks (future use)
        layers: optional list of layer names to run; None = all

    Returns:
        VerificationResult
    """
    all_layers = {
        "layer1_electrical": layer1_electrical.run_layer1,
        "layer1b_role_matching": layer1b_role_matching.run_layer1b,
        "layer2_subcat_templates": layer2_subcat_templates.run_layer2,
        "layer3_topology_sigs": layer3_topology_sigs.run_layer3,
        "layer4_power_invariants": layer4_power_invariants.run_layer4,
        "layer5_structural_kcl": layer5_structural_kcl.run_layer5,
    }

    if layers is None:
        layers_to_run = list(all_layers.keys())
    else:
        layers_to_run = [l for l in layers if l in all_layers]

    layer_results = {}
    all_errors = []

    for layer_name in layers_to_run:
        try:
            errs = all_layers[layer_name](snapshot)
        except Exception as e:
            errs = [f"{layer_name} crashed: {e}"]
        layer_results[layer_name] = errs
        all_errors.extend(errs)

    # Compute continuous reward and identify the (highest-priority) failing layer.
    reward_map = layer_reward_map()
    failing_layer = None
    reward = 1.0
    if all_errors:
        for layer in _LAYER_PRIORITY:
            if layer_results.get(layer):
                failing_layer = layer
                reward = reward_map[layer]
                break
        else:
            reward = 0.9

    # Detected topologies (flat list) — always computed, even on PASS, for logging.
    try:
        detected = layer3_topology_sigs.get_detected_topology_names(snapshot)
    except Exception:
        detected = []

    return VerificationResult(
        passed=len(all_errors) == 0,
        reward=reward,
        errors=all_errors,
        layer_results=layer_results,
        detected_topologies=detected,
        failing_layer=failing_layer,
    )
