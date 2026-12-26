#!/usr/bin/env python3
"""
Batch Re-Verify & Build Fine-Tuning JSONL
==========================================
Scans the feedback_runs folder written by the ECCE framework runner
(finetune/ecce_framework/task/run_feedback_trials.py), re-verifies each
attempt_*_skidl.py with the same verifier, and writes LLaMA-Factory JSONL files:
sft_train.jsonl, sft_val.jsonl (per-task 85/15 split, seed 42), dpo_train.jsonl
and dataset_info.json. No LLM calls are made.

Usage:
    python finetune/scripts/batch_reverify_and_build_ft.py \
        --framework finetune/ecce_framework \
        --runs-dir finetune/ecce_framework/task/feedback_runs \
        --out ft_data
"""
import csv
import hashlib
import json
import os
import random
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

# ---------------------------------------------------------------------------
# 0. Paths
# ---------------------------------------------------------------------------
import argparse

_ap = argparse.ArgumentParser(description="Re-verify generated SKiDL code and build fine-tuning JSONL.")
_ap.add_argument("--framework", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ecce_framework"),
                 help="ECCE framework folder (contains benchmark.tsv and task/)")
_ap.add_argument("--runs-dir", default=None,
                 help="feedback_runs folder to scan (default: <framework>/task/feedback_runs)")
_ap.add_argument("--out", default="ft_data", help="output folder for the JSONL files")
_ARGS = _ap.parse_args()

PARALLEL_DIR = os.path.abspath(_ARGS.framework)
PARALLEL_TASK_DIR = os.path.join(PARALLEL_DIR, "task")
OUTPUT_DIR = os.path.abspath(_ARGS.out)
RUNS_DIR = os.path.abspath(_ARGS.runs_dir) if _ARGS.runs_dir else os.path.join(PARALLEL_TASK_DIR, "feedback_runs")

# ---------------------------------------------------------------------------
# 1. Bootstrap: hijack sys.argv so run.py's argparse at module-level is happy,
#    then import run.py from the ECCE framework task/ folder.
# ---------------------------------------------------------------------------
_real_argv = sys.argv[:]
sys.argv = [
    "run.py",
    "--model", "dummy",
    "--component_info_mode", "kg+component",
    "--feedback", "full",
]

os.chdir(PARALLEL_TASK_DIR)
sys.path.insert(0, PARALLEL_TASK_DIR)
os.environ.setdefault("OPENAI_API_KEY", "DUMMY_KEY")
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
sys.dont_write_bytecode = True

import run as run_module                    # noqa: E402
from topo import complex_task_validator     # noqa: E402

# Restore original argv
sys.argv = _real_argv

# ---------------------------------------------------------------------------
# 2. Load benchmark data & prompt templates
# ---------------------------------------------------------------------------
BENCHMARK_FILE = os.path.join(PARALLEL_DIR, "benchmark.tsv")
FEEDBACK_RUNS_DIR = RUNS_DIR


def load_benchmark():
    tasks = {}
    with open(BENCHMARK_FILE, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            tid = int(row["Id"])
            tasks[tid] = row
    return tasks


BENCHMARK = load_benchmark()


def _load_template(name):
    p = os.path.join(PARALLEL_TASK_DIR, name)
    with open(p, "r", encoding="utf-8") as f:
        return f.read()


TEMPLATE_SIMPLE = _load_template("prompt_template.md")
TEMPLATE_COMPLEX = _load_template("prompt_template_complex_pcb.md")

# Component info — reuse run.py's function (reads component.json + kg_component.json)
COMPONENT_INFO = run_module.get_all_component_info()

SYSTEM_PROMPT = "You are a PCB design expert using SKiDL."


def build_user_prompt(task_id):
    """Reconstruct the full user prompt for a given task (same as run.py does)."""
    row = BENCHMARK[task_id]
    is_complex = complex_task_validator.is_complex_task(task_id)
    template = TEMPLATE_COMPLEX if is_complex else TEMPLATE_SIMPLE

    prompt = template.replace("[TASK]", row["Task"])
    prompt = prompt.replace("[INPUT]", row["InputNodes"])
    prompt = prompt.replace("[OUTPUT]", row["OutputNodes"])
    prompt = prompt.replace("[COMPONENT_INFO]", COMPONENT_INFO)
    if is_complex:
        prompt = prompt.replace("[INPUT_VOLTAGE]", row.get("InputVoltage", ""))
        prompt = prompt.replace("[OUTPUT_VOLTAGE]", row.get("OutputVoltage", ""))
    return prompt


# ---------------------------------------------------------------------------
# 3. Verification (local only, no LLM)
# ---------------------------------------------------------------------------
def verify_code(task_id, code_string):
    """
    Run the full verification pipeline on a code string.
    Returns (passed: bool, failure_stage: str, failure_reason: str).
    No LLM calls — only local syntax/ERC/topology checks.
    """
    # Phase 1: Syntax
    ok, msg = run_module.check_syntax(code_string)
    if not ok:
        return False, "SYNTAX", msg

    # Phase 2: ERC + Runtime (subprocess)
    ok, _log, msg = run_module.check_erc_and_runtime(task_id, code_string)
    if not ok:
        return False, "ERC", msg

    # Phase 3-5: Topology
    is_complex = complex_task_validator.is_complex_task(task_id)
    if is_complex:
        ok, msg = run_module.run_complex_task_verification(task_id, code_string, 1)
    else:
        row = BENCHMARK[task_id]
        ok, msg = run_module.run_topology_verification(
            task_id, code_string, row["InputNodes"], row["OutputNodes"], 1
        )
    if not ok:
        return False, "TOPO", msg

    return True, "", ""


# ---------------------------------------------------------------------------
# 4. Scan feedback_runs for all code files
# ---------------------------------------------------------------------------
def scan_all_attempts():
    """
    Yields dicts: {run_name, feedback, task_id, trial, attempt_num, code_path}
    """
    if not os.path.isdir(FEEDBACK_RUNS_DIR):
        print(f"ERROR: feedback_runs not found at {FEEDBACK_RUNS_DIR}")
        return

    for run_name in sorted(os.listdir(FEEDBACK_RUNS_DIR)):
        run_path = os.path.join(FEEDBACK_RUNS_DIR, run_name)
        if not os.path.isdir(run_path):
            continue

        for feedback in ("full", "weak", "none"):
            fb_dir = os.path.join(run_path, feedback)
            if not os.path.isdir(fb_dir):
                continue

            for pdir in sorted(os.listdir(fb_dir)):
                m = re.match(r"p(\d+)$", pdir)
                if not m:
                    continue
                task_id = int(m.group(1))
                if task_id not in BENCHMARK:
                    continue

                task_dir = os.path.join(fb_dir, pdir)
                for tdir in sorted(os.listdir(task_dir)):
                    tm = re.match(r"trial_(\d+)$", tdir)
                    if not tm:
                        continue
                    trial = int(tm.group(1))

                    results_dir = os.path.join(task_dir, tdir, f"p{task_id}_results")
                    if not os.path.isdir(results_dir):
                        continue

                    # Find only the LAST attempt per trial (the final code)
                    attempt_files = []
                    for fname in os.listdir(results_dir):
                        am = re.match(r"attempt_(\d+)_skidl\.py$", fname)
                        if am:
                            attempt_files.append(
                                (int(am.group(1)), os.path.join(results_dir, fname))
                            )
                    if not attempt_files:
                        continue
                    attempt_files.sort()
                    # Take the last attempt — this is the final code the LLM produced
                    last_num, last_path = attempt_files[-1]
                    yield {
                        "run_name": run_name,
                        "feedback": feedback,
                        "task_id": task_id,
                        "trial": trial,
                        "attempt_num": last_num,
                        "code_path": last_path,
                    }


# ---------------------------------------------------------------------------
# 5. Helpers
# ---------------------------------------------------------------------------
def code_hash(code_string):
    """Normalize whitespace and hash for dedup."""
    normalized = re.sub(r"\s+", " ", code_string.strip())
    return hashlib.md5(normalized.encode()).hexdigest()


def make_sft_record(task_id, code):
    """Single-turn SFT record in OpenAI messages format (LLaMA Factory ShareGPT-compatible)."""
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(task_id)},
            {"role": "assistant", "content": code},
        ],
        "metadata": {"task_id": task_id},
    }


def make_dpo_record(task_id, chosen_code, rejected_code):
    """DPO preference record."""
    return {
        "conversations": [
            {"from": "system", "value": SYSTEM_PROMPT},
            {"from": "human", "value": build_user_prompt(task_id)},
        ],
        "chosen": {"from": "gpt", "value": chosen_code},
        "rejected": {"from": "gpt", "value": rejected_code},
        "metadata": {"task_id": task_id},
    }


PARALLEL_WORKERS = 15


def _verify_one(item):
    """Verify a single code file. Thread-safe — ERC uses tempdir subprocess."""
    try:
        with open(item["code_path"], "r", encoding="utf-8") as f:
            code = f.read()
    except Exception as e:
        return {**item, "passed": False, "stage": "READ_ERROR", "reason": str(e), "code": ""}

    if not code.strip():
        return {**item, "passed": False, "stage": "EMPTY", "reason": "empty file", "code": ""}

    try:
        passed, stage, reason = verify_code(item["task_id"], code)
        return {**item, "passed": passed, "stage": stage, "reason": reason, "code": code}
    except Exception as e:
        return {**item, "passed": False, "stage": "EXCEPTION", "reason": str(e), "code": code}


# ---------------------------------------------------------------------------
# 6. Main
# ---------------------------------------------------------------------------
def main():
    print("=" * 70, flush=True)
    print("Batch Re-Verify & Build Fine-Tuning Data", flush=True)
    print(f"  Verifier source: {PARALLEL_TASK_DIR}/topo/", flush=True)
    print(f"  Data source:     {FEEDBACK_RUNS_DIR}", flush=True)
    print(f"  Output dir:      {OUTPUT_DIR}", flush=True)
    print(f"  LLM calls:       NONE (DUMMY_KEY)", flush=True)
    print(f"  Parallel workers: {PARALLEL_WORKERS}", flush=True)
    print("=" * 70, flush=True)

    # ------------------------------------------------------------------
    # Step 1: Scan
    # ------------------------------------------------------------------
    print("\n[1/6] Scanning feedback_runs for code files ...", flush=True)
    items = list(scan_all_attempts())
    print(f"      Found {len(items)} final-attempt code files", flush=True)
    if not items:
        print("ERROR: No attempt files found. Exiting.")
        return

    # ------------------------------------------------------------------
    # Step 2: Verify (PARALLEL with ThreadPoolExecutor)
    # ------------------------------------------------------------------
    print(f"\n[2/6] Re-verifying with CURRENT pipeline ({PARALLEL_WORKERS} threads) ...", flush=True)
    verified = []
    pass_count = 0
    fail_count = 0
    err_count = 0
    total = len(items)
    lock = threading.Lock()

    with ThreadPoolExecutor(max_workers=PARALLEL_WORKERS) as pool:
        futures = {pool.submit(_verify_one, item): item for item in items}
        for i, future in enumerate(as_completed(futures), 1):
            result = future.result()
            with lock:
                verified.append(result)
                if not result.get("code"):
                    err_count += 1
                elif result["passed"]:
                    pass_count += 1
                else:
                    fail_count += 1

                if i % 200 == 0 or i == total:
                    print(f"      {i}/{total}  PASS={pass_count}  FAIL={fail_count}  ERR={err_count}", flush=True)

    print(f"\n      Done: {pass_count} PASS / {fail_count} FAIL / {err_count} ERR / {total} total", flush=True)

    # ------------------------------------------------------------------
    # Step 3: Deduplicate
    # ------------------------------------------------------------------
    print("\n[3/6] Deduplicating by code content hash ...", flush=True)
    seen = {}
    unique_pass = []
    unique_fail = []
    dup = 0

    for item in verified:
        if not item.get("code"):
            continue
        h = code_hash(item["code"])
        key = (item["task_id"], h)
        if key in seen:
            dup += 1
            continue
        seen[key] = True
        if item["passed"]:
            unique_pass.append(item)
        else:
            unique_fail.append(item)

    print(f"      Unique PASS: {len(unique_pass)}")
    print(f"      Unique FAIL: {len(unique_fail)}")
    print(f"      Duplicates removed: {dup}")

    # Per-task breakdown
    task_pass = {}
    task_fail = {}
    for item in unique_pass:
        task_pass.setdefault(item["task_id"], []).append(item)
    for item in unique_fail:
        task_fail.setdefault(item["task_id"], []).append(item)

    print(f"\n      {'Task':>6}  {'PASS':>6}  {'FAIL':>6}")
    print(f"      {'----':>6}  {'----':>6}  {'----':>6}")
    for tid in range(1, 24):
        np = len(task_pass.get(tid, []))
        nf = len(task_fail.get(tid, []))
        print(f"      p{tid:<5}  {np:>6}  {nf:>6}")
    total_pass = len(unique_pass)
    total_fail = len(unique_fail)
    print(f"      {'TOTAL':>6}  {total_pass:>6}  {total_fail:>6}")

    # ------------------------------------------------------------------
    # Step 4: Per-task train/val split (ALL 23 tasks in both sets)
    # ------------------------------------------------------------------
    print("\n[4/6] Building SFT data with per-task train/val split ...")
    VAL_RATIO = 0.15
    random.seed(42)

    sft_train = []
    sft_val = []

    for tid in range(1, 24):
        items_for_task = task_pass.get(tid, [])
        if not items_for_task:
            print(f"      WARNING: p{tid} has 0 PASS samples — no val/train for this task")
            continue
        random.shuffle(items_for_task)
        n_val = max(1, int(len(items_for_task) * VAL_RATIO))
        val_items = items_for_task[:n_val]
        train_items = items_for_task[n_val:]

        for it in train_items:
            sft_train.append(make_sft_record(tid, it["code"]))
        for it in val_items:
            sft_val.append(make_sft_record(tid, it["code"]))

    print(f"      SFT train: {len(sft_train)}  |  SFT val: {len(sft_val)}")

    # ------------------------------------------------------------------
    # Step 5: Build DPO pairs
    # ------------------------------------------------------------------
    print("\n[5/6] Building DPO preference pairs (PASS vs FAIL per task) ...")
    dpo_records = []

    for tid in range(1, 24):
        passes = task_pass.get(tid, [])
        fails = task_fail.get(tid, [])
        if not passes or not fails:
            continue
        for fail_item in fails:
            chosen = passes[hash(fail_item["code_path"]) % len(passes)]
            dpo_records.append(make_dpo_record(tid, chosen["code"], fail_item["code"]))

    print(f"      DPO pairs: {len(dpo_records)}")

    # ------------------------------------------------------------------
    # Step 6: Write output
    # ------------------------------------------------------------------
    print(f"\n[6/6] Writing output to {OUTPUT_DIR} ...")
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # SFT files
    train_path = os.path.join(OUTPUT_DIR, "sft_train.jsonl")
    val_path = os.path.join(OUTPUT_DIR, "sft_val.jsonl")
    with open(train_path, "w", encoding="utf-8") as f:
        for rec in sft_train:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    with open(val_path, "w", encoding="utf-8") as f:
        for rec in sft_val:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # DPO file
    dpo_path = os.path.join(OUTPUT_DIR, "dpo_train.jsonl")
    with open(dpo_path, "w", encoding="utf-8") as f:
        for rec in dpo_records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # Verification log
    log_path = os.path.join(OUTPUT_DIR, "verification_log.jsonl")
    with open(log_path, "w", encoding="utf-8") as f:
        for item in verified:
            f.write(json.dumps({
                "run_name": item["run_name"],
                "feedback": item["feedback"],
                "task_id": item["task_id"],
                "trial": item["trial"],
                "attempt_num": item["attempt_num"],
                "passed": item["passed"],
                "stage": item.get("stage", ""),
                "reason": item.get("reason", ""),
                "code_path": item["code_path"],
            }, ensure_ascii=False) + "\n")

    # dataset_info.json for LLaMA Factory
    dataset_info = {
        "pcb_sft_train": {
            "file_name": "sft_train.jsonl",
            "formatting": "sharegpt",
            "columns": {"messages": "messages"},
            "tags": {
                "role_tag": "role",
                "content_tag": "content",
                "user_tag": "user",
                "assistant_tag": "assistant",
                "system_tag": "system",
            },
        },
        "pcb_sft_val": {
            "file_name": "sft_val.jsonl",
            "formatting": "sharegpt",
            "columns": {"messages": "messages"},
            "tags": {
                "role_tag": "role",
                "content_tag": "content",
                "user_tag": "user",
                "assistant_tag": "assistant",
                "system_tag": "system",
            },
        },
        "pcb_dpo_train": {
            "file_name": "dpo_train.jsonl",
            "formatting": "sharegpt",
            "ranking": True,
            "columns": {
                "messages": "conversations",
                "chosen": "chosen",
                "rejected": "rejected",
            },
        },
    }
    info_path = os.path.join(OUTPUT_DIR, "dataset_info.json")
    with open(info_path, "w", encoding="utf-8") as f:
        json.dump(dataset_info, f, indent=2, ensure_ascii=False)

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"  Total code files scanned:   {total}")
    print(f"  Verified PASS:              {pass_count}")
    print(f"  Verified FAIL:              {fail_count}")
    print(f"  Unique PASS (deduped):      {len(unique_pass)}")
    print(f"  Unique FAIL (deduped):      {len(unique_fail)}")
    print(f"  SFT train samples:          {len(sft_train)}")
    print(f"  SFT val samples:            {len(sft_val)}")
    print(f"  DPO pairs:                  {len(dpo_records)}")
    print(f"  Output directory:           {OUTPUT_DIR}")
    print()
    sufficient = len(sft_train) >= 1000
    print(f"  LoRA minimum (1,000):       {'MET' if sufficient else 'NOT MET (' + str(len(sft_train)) + ')'}")
    if len(sft_train) >= 5000:
        print(f"  LoRA recommended (5,000):   MET")
    else:
        print(f"  LoRA recommended (5,000):   need {5000 - len(sft_train)} more")
    print("=" * 70)


if __name__ == "__main__":
    main()
