"""Board calibration: convert the original Open-Schematics boards behind the 165 OSE tasks from
KiCad source to the verifier's input snapshot, then run the verifier on them.

Pipeline per board (as used for the calibration in the paper appendix):
    KiCad .kicad_sch  -> kicad_parser.snapshot_from_kicad_sch
    -> canon_rules.apply_passive_canonicalization
    -> canon_rules.apply_kg_fuzzy_resolution
    -> topo.build_topology.augment_snapshot (KG pin roles)
    -> device_pin_corrections.apply_device_pin_corrections
    -> canon_rules.apply_net_canonicalization
    -> verification_v2.verify_circuit

board_selection.json maps each OSE task id to its row in the Open-Schematics dataset.

Usage:
    python tools/board_calibration/convert_and_verify.py --dataset /path/to/open_schematics --out results.json
    (--dataset takes a datasets.save_to_disk directory, or a Hugging Face dataset name)
    Add --calibrated-roles to enable framework/role_compatibility_calibration.yaml.
"""
import argparse
import copy
import json
import os
import sys
import tempfile
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", required=True, help="Open-Schematics dataset: save_to_disk directory or HF name")
    ap.add_argument("--selection", default=os.path.join(HERE, "board_selection.json"))
    ap.add_argument("--kg", default=os.path.join(ROOT, "kg", "kg_open_schematics.json"),
                    help="knowledge graph used for pin roles (default: the OSE KG)")
    ap.add_argument("--out", required=True, help="output JSON with one record per board")
    ap.add_argument("--calibrated-roles", action="store_true",
                    help="enable the role pairs in framework/role_compatibility_calibration.yaml")
    a = ap.parse_args()

    if a.calibrated_roles:
        os.environ["PCBSG_ROLE_CALIBRATION"] = "1"

    # The verifier reads kg_component.json two levels above verification_v2/ and the KG store reads
    # component.json and kg_component.json from one directory; the calibration used the OSE KG for both.
    ws = tempfile.mkdtemp(prefix="pcbsg_calib_")
    os.makedirs(os.path.join(ws, "task"))
    import shutil
    shutil.copytree(os.path.join(ROOT, "framework"), os.path.join(ws, "task"), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("component.json", "kg_component.json"):
        shutil.copy2(a.kg, os.path.join(ws, name))
    sys.path.insert(0, os.path.join(ws, "task"))
    sys.path.insert(0, HERE)

    import canon_rules
    import device_pin_corrections as dpc
    import kicad_parser
    import verification_v2
    from topo import build_topology, kg_loader

    kg_store = kg_loader.KGStore(base_dir=ws)
    selection = json.load(open(a.selection, encoding="utf8"))

    if os.path.isdir(a.dataset):
        from datasets import load_from_disk
        ds = load_from_disk(a.dataset)
    else:
        from datasets import load_dataset
        ds = load_dataset(a.dataset, split="train")
    rows = [s["row"] for s in selection]
    sub = ds.select(rows).select_columns(["schematic", "name"])
    data = {r: {"schematic": sub[i]["schematic"], "name": sub[i]["name"]} for i, r in enumerate(rows)}

    results, layers = [], Counter()
    for s in selection:
        task_id, row = s["id"], s["row"]
        rec = {"task_id": task_id, "board_id": data[row]["name"], "hf_row_idx": row}
        try:
            snap = kicad_parser.snapshot_from_kicad_sch(data[row]["schematic"])
        except Exception as e:
            rec.update(converted=False, convert_error=f"parse_error: {type(e).__name__}: {e}")
            results.append(rec)
            continue
        if not snap.get("components"):
            rec.update(converted=False, convert_error="parsed_zero_components")
            results.append(rec)
            continue
        snap = copy.deepcopy(snap)
        canon_rules.apply_passive_canonicalization(snap)
        canon_rules.apply_kg_fuzzy_resolution(snap, kg_store)
        build_topology.augment_snapshot(snap, kg_store)
        dpc.apply_device_pin_corrections(snap)
        canon_rules.apply_net_canonicalization(snap)
        try:
            v = verification_v2.verify_circuit(snap, task_id=int(task_id) if str(task_id).isdigit() else None)
            rec.update(converted=True, passed=v.passed, failing_layer=v.failing_layer,
                       reward=v.reward, errors=v.errors)
        except Exception as e:
            rec.update(converted=True, passed=False, failing_layer="CRASH", errors=[f"{type(e).__name__}: {e}"])
        layers[rec["failing_layer"] or "PASS"] += 1
        results.append(rec)

    with open(a.out, "w", encoding="utf8") as f:
        json.dump(results, f, indent=2)
    n = len(results)
    n_pass = sum(1 for r in results if r.get("passed"))
    print(f"boards={n} pass={n_pass} ({100 * n_pass / n:.1f}%)  by failing layer: {dict(layers)}")
    print(f"saved {a.out}")


if __name__ == "__main__":
    main()
