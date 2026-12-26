"""Circuit retrieval for Hard tasks.

Retrieves the most relevant sample designs based on Jaccard similarity
of active IC sets. Uses Stage 1 LLM-selected component IDs as query.
Supports Top-K multi-retrieval for composite tasks.
"""

import os
import re


SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..", "sample design")
PASSIVE_IDS = {"R", "C", "L", "D", "C_film"}

_INDEX = None  # Lazy-loaded: task_id -> set of active IC IDs


def _build_index():
    """Parse all sample designs and extract their active IC sets."""
    global _INDEX
    if _INDEX is not None:
        return _INDEX
    _INDEX = {}
    sample_dir = os.path.abspath(SAMPLE_DIR)
    if not os.path.isdir(sample_dir):
        return _INDEX
    for f in os.listdir(sample_dir):
        if not f.startswith("p") or not f.endswith(".py") or f.startswith("run"):
            continue
        m = re.match(r"p(\d+)\.py$", f)
        if not m:
            continue
        tid = int(m.group(1))
        with open(os.path.join(sample_dir, f)) as fh:
            code = fh.read()
        parts = set(re.findall(r'Part\("test",\s*"([^"]+)"', code))
        active = parts - PASSIVE_IDS
        _INDEX[tid] = active
    return _INDEX


def retrieve(selected_ids, top_k=3, min_overlap=1):
    """Retrieve top-K sample designs using greedy set cover.

    For composite Hard tasks (5+ ICs), a single sample rarely covers all ICs.
    Greedy set cover picks the sample covering the most UNCOVERED query ICs,
    then repeats until top_k samples are selected or all ICs are covered.

    Args:
        selected_ids: list of component IDs from Stage 1 selection
        top_k: maximum number of references to return
        min_overlap: minimum number of overlapping ICs to include a sample

    Returns:
        list of (task_id, overlap_count, code_string) sorted by selection order
    """
    index = _build_index()

    # Extract active ICs from query (exclude passives)
    query_ics = set(selected_ids) - PASSIVE_IDS
    if not query_ics:
        return []

    # Greedy set cover
    uncovered = set(query_ics)
    selected_tids = set()
    results = []
    sample_dir = os.path.abspath(SAMPLE_DIR)

    for _ in range(top_k):
        if not uncovered:
            break

        # Find sample covering the most uncovered ICs
        best_tid, best_overlap = None, 0
        for tid, sample_ics in index.items():
            if tid in selected_tids or not sample_ics:
                continue
            overlap = len(uncovered & sample_ics)
            if overlap > best_overlap:
                best_tid, best_overlap = tid, overlap

        if best_tid is None or best_overlap < min_overlap:
            break

        selected_tids.add(best_tid)
        covered_by_this = uncovered & index[best_tid]
        uncovered -= covered_by_this

        path = os.path.join(sample_dir, f"p{best_tid}.py")
        with open(path) as f:
            code = f.read()
        results.append((best_tid, best_overlap, code))

    return results


def format_references(results):
    """Format retrieved references for prompt injection.

    Args:
        results: output of retrieve()

    Returns:
        str: formatted reference text for LLM prompt
    """
    if not results:
        return ""

    index = _build_index()
    lines = ["## Reference Circuits (auto-retrieved based on your selected components)\n"]
    lines.append("These are PARTIAL references showing how to connect specific components.")
    lines.append("Your task may require additional blocks beyond what's shown here.\n")

    for tid, overlap, code in results:
        ics = sorted(index.get(tid, set()))
        lines.append(f"### Reference: P{tid} (components: {', '.join(ics)}, overlap: {overlap} ICs)")
        lines.append(f"```python\n{code}\n```\n")

    return "\n".join(lines)


if __name__ == "__main__":
    # Self-test
    test_cases = [
        ("P1 Easy", ["R", "C"]),
        ("P7 Medium", ["MGJ2D121505SC", "C", "R"]),
        ("P17 Hard", ["UCC5390E", "IMZA65R015M2H", "MGJ2D121505SC", "R", "C", "L"]),
        ("P62 Hard", ["STM32F103C8T6", "UCC5390E", "IMZA65R015M2H", "INA240A1", "SN65HVD230", "R", "C"]),
        ("P34 Medium", ["STM32F103C8T6", "SN65HVD230", "R", "C"]),
    ]

    for desc, ids in test_cases:
        results = retrieve(ids)
        query = set(ids) - PASSIVE_IDS
        print(f"\n{desc}: query_ics={query}")
        if results:
            covered = set()
            for tid, overlap, code in results:
                idx = _build_index()
                ics = sorted(idx.get(tid, set()))
                covered |= (query & idx.get(tid, set()))
                print(f"  → p{tid} (overlap={overlap}) ICs: {ics}")
            print(f"  Coverage: {len(covered)}/{len(query)} query ICs covered")
        else:
            print("  → No matches")
