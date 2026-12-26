"""Create a run workspace for one benchmark suite.

The runner (framework/run_feedback_trials.py, framework/run_rex.py) and the verifier expect the
layout below, with the suite's benchmark and knowledge graph at the workspace root:

    <out>/
        benchmark.tsv        task list of the suite
        component.json       component catalog
        kg_component.json    knowledge graph (pin roles, constraints, subcategories)
        kg.json
        library/             KiCad symbol libraries used by SKiDL
        sample design/       reference SKiDL designs (copy of sample_designs/)
        task/                copy of framework/

Usage:
    python scripts/make_workspace.py --suite pcbbench --out ws_pcbbench
    python scripts/make_workspace.py --suite ose --out ws_ose
    python scripts/make_workspace.py --suite ose --ontology-extension --out ws_ose_ext
"""
import argparse
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

SUITES = {
    "pcbbench": {
        "benchmark.tsv": "benchmarks/pcbbench/benchmark.tsv",
        "component.json": "component.json",
        "kg_component.json": "kg_component.json",
    },
    "ose": {
        "benchmark.tsv": "benchmarks/open_schematics/ose_165_benchmark.tsv",
        "component.json": "kg/component_open_schematics.json",
        "kg_component.json": "kg/kg_open_schematics.json",
    },
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", choices=sorted(SUITES), required=True)
    ap.add_argument("--out", required=True, help="workspace directory to create")
    ap.add_argument("--ontology-extension", action="store_true",
                    help="OSE only: use the extended KG in kg/ose_kg_extension/ instead of kg/kg_open_schematics.json")
    ap.add_argument("--force", action="store_true", help="replace an existing workspace")
    a = ap.parse_args()

    files = dict(SUITES[a.suite])
    if a.ontology_extension:
        if a.suite != "ose":
            sys.exit("--ontology-extension applies to --suite ose only")
        files["kg_component.json"] = "kg/ose_kg_extension/kg_component.json"

    out = os.path.abspath(a.out)
    if os.path.exists(out):
        if not a.force:
            sys.exit(f"{out} exists; pass --force to replace it")
        shutil.rmtree(out)
    os.makedirs(out)
    for dst, src in files.items():
        shutil.copy2(os.path.join(ROOT, src), os.path.join(out, dst))
    shutil.copy2(os.path.join(ROOT, "kg.json"), os.path.join(out, "kg.json"))
    shutil.copytree(os.path.join(ROOT, "library"), os.path.join(out, "library"),
                    ignore=shutil.ignore_patterns("LICENSE*", "*.md"))
    os.makedirs(os.path.join(out, "sample design"))
    for name in sorted(os.listdir(os.path.join(ROOT, "sample_designs"))):
        if name.endswith(".py"):
            shutil.copy2(os.path.join(ROOT, "sample_designs", name), os.path.join(out, "sample design", name))
    shutil.copytree(os.path.join(ROOT, "framework"), os.path.join(out, "task"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    print(f"workspace for {a.suite} ready: {out}")
    print(f"next: cd {os.path.join(out, 'task')} && python run_feedback_trials.py --help")


if __name__ == "__main__":
    main()
