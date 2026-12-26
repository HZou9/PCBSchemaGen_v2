"""Score one SKiDL design with the verifier, exactly as the refinement loop does.

Runs from the task/ directory of a workspace made by scripts/make_workspace.py:

    cd ws_pcbbench/task
    python score_design.py --task_id 17 my_design.py

Prints the reward, the failing layer, and the feedback message the LLM would receive.
No LLM call is made. Uses verify_code() and feedback_fn() from run_rex.py.
"""
import argparse
import os
import sys


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--task_id", type=int, required=True)
    ap.add_argument("design", help="Python file with the SKiDL design")
    ap.add_argument("--check-io-nets", action="store_true",
                    help="also require every input/output node named in the task to be connected")
    a = ap.parse_args()
    if a.check_io_nets:
        os.environ["PCBSG_CHECK_IO_NETS"] = "1"

    code = open(a.design, encoding="utf8").read()
    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)
    sys.path.insert(0, here)
    # run_rex parses its own arguments at import time and builds an API client it will not use here.
    sys.argv = ["run_rex.py", "--task_id", str(a.task_id), "--verification", "v2", "--no-artifacts"]
    os.environ.setdefault("OPENAI_API_KEY", "unused")
    import run_rex

    passed, reward, errors, error_type, info = run_rex.verify_code(code, a.task_id, 0)
    print(f"passed: {passed}")
    print(f"reward: {reward}")
    print(f"failing layer: {info.get('failing_layer')}")
    if info.get("detected_topologies"):
        print(f"detected topologies: {info['detected_topologies']}")
    if not passed:
        print("\nfeedback:\n" + run_rex.feedback_fn(error_type, errors))


if __name__ == "__main__":
    main()
