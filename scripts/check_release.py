"""Pre-release check. Run from the repository root before tagging a release:

    python scripts/check_release.py

Fails (exit 1) on: credentials, internal hosts or absolute local paths, non-English text in code and
docs, per-trial CSV columns outside the released schema, generated-run artifacts, and files over 50 MB.
"""
import csv
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TEXT_EXT = {".py", ".sh", ".md", ".yaml", ".yml", ".json", ".tsv", ".csv", ".txt", ".toml", ".cfg"}
SKIP_DIRS = {".git", "__pycache__"}
MAX_BYTES = 50 * 1024 * 1024

PATTERNS = {
    "credential": re.compile(r"sk-[A-Za-z0-9_-]{20,}|sk-or-v1-|AIza[0-9A-Za-z_-]{30,}|hf_[A-Za-z0-9]{30,}"
                             r"|ghp_[A-Za-z0-9]{30,}|(?i:api[_-]?key)\s*[:=]\s*[\"'][A-Za-z0-9_\-]{16,}[\"']"),
    "internal host": re.compile(r"co\.yes\.vg|yunwu|linkapi|brev\.dev|awesome-gpu", re.I),
    "local path": re.compile(r"/home/(?!user\b)[a-z][a-z0-9_-]+/|/workspace/|/mnt/[cd]/|/lp-dev/|[CD]:\\\\Users|[CD]:\\\\[A-Za-z]"),
    "non-English text": re.compile(r"[぀-ヿ㐀-䶿一-鿿가-힯]"),
}
PER_TRIAL_COLS = {"task", "run", "trial", "tier", "status", "best_reward", "attempts", "first_pass_attempt",
                  "failing_layer", "detected_topologies", "prompt_tokens", "completion_tokens", "duration_s"}
ARTIFACT = re.compile(r"attempt_\d+_skidl\.py$|task_\d+_stats\.json$|\.log$|\.erc$|\.pid$")


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
        return [f for f in out.splitlines() if f]
    except (OSError, subprocess.CalledProcessError):
        files = []
        for d, dirs, names in os.walk(ROOT):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            files += [os.path.relpath(os.path.join(d, n), ROOT) for n in names]
        return files


def main():
    problems = []
    self_rel = os.path.relpath(os.path.abspath(__file__), ROOT).replace("\\", "/")
    for rel in tracked_files():
        if rel.replace("\\", "/") == self_rel:
            continue
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            continue
        if os.path.getsize(path) > MAX_BYTES:
            problems.append(f"{rel}: larger than 50 MB")
        if ARTIFACT.search(rel):
            problems.append(f"{rel}: generated-run artifact")
        if os.path.splitext(rel)[1] not in TEXT_EXT:
            continue
        with open(path, encoding="utf-8", errors="ignore") as f:
            for n, line in enumerate(f, 1):
                for name, pat in PATTERNS.items():
                    if pat.search(line):
                        problems.append(f"{rel}:{n}: {name}: {line.strip()[:120]}")
        norm = rel.replace("\\", "/")
        if norm.startswith("results/per_trial/") and norm.endswith(".csv") \
                and "/board_calibration/" not in norm and not norm.endswith("MANIFEST.csv"):
            with open(path, encoding="utf-8") as f:
                cols = set(next(csv.reader(f)))
            extra = cols - PER_TRIAL_COLS
            if extra:
                problems.append(f"{rel}: columns outside the released schema: {sorted(extra)}")
    for p in problems:
        print(p)
    print(f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
