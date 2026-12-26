"""Score every reference design in sample_designs/ with the verifier (no LLM calls).

    python scripts/check_sample_designs.py            # builds a temporary PCBBench workspace
    python scripts/check_sample_designs.py --workspace ws_pcbbench

Prints task, reward and failing check for each design.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workspace", help="existing PCBBench workspace (default: build a temporary one)")
    a = ap.parse_args()

    ws = a.workspace
    tmp = None
    if not ws:
        tmp = tempfile.TemporaryDirectory()
        ws = os.path.join(tmp.name, "ws")
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "make_workspace.py"),
                        "--suite", "pcbbench", "--out", ws], check=True, stdout=subprocess.DEVNULL)
    task_dir = os.path.join(os.path.abspath(ws), "task")
    designs = sorted((f for f in os.listdir(os.path.join(ROOT, "sample_designs")) if re.fullmatch(r"p\d+\.py", f)),
                     key=lambda f: int(f[1:-3]))
    print(f"{'task':>4}  {'reward':>6}  failing check")
    for f in designs:
        tid = f[1:-3]
        r = subprocess.run([sys.executable, "score_design.py", "--task_id", tid,
                            os.path.join(ROOT, "sample_designs", f)], cwd=task_dir, capture_output=True, text=True)
        out = r.stdout + r.stderr
        reward = re.search(r"^reward:\s*(\S+)", out, re.M)
        layer = re.search(r"^failing layer:\s*(\S+)", out, re.M)
        print(f"{tid:>4}  {reward.group(1) if reward else '?':>6}  {layer.group(1) if layer else '?'}")
    if tmp:
        tmp.cleanup()


if __name__ == "__main__":
    main()
