#!/usr/bin/env bash
# Run the experiments of the paper with the released runner.
#
# Run from the task/ folder of a workspace built by scripts/make_workspace.py:
#   python scripts/make_workspace.py --suite pcbbench --out ws_pcbbench
#   cd ws_pcbbench/task
#   MODEL=gemma-4-31b BASE_URL=http://localhost:8000/v1 bash ../../experiments/run_paper_experiments.sh main
#
# Environment:
#   MODEL      model name served by the endpoint (required)
#   BASE_URL   OpenAI-compatible endpoint; several endpoints may be given comma-separated (required)
#   API_KEY    API key for the endpoint (default: EMPTY, for a local vLLM server)
#   THREADS    parallel trials (default: 8)
#   OUT        output folder (default: results); each setting writes <name>.csv (one row per trial)
#              and <name>.md (per-task Pass@1 / Pass@5 report)
#
# Usage: run_paper_experiments.sh <experiment> [<experiment> ...]
#   main              main result on the suite of this workspace (n=15)
#   policy_a          selection policies, ablation pipeline (n=15)
#   policy_b          selection policies and refinement baselines, rerun protocol (n=5)
#   reward_signal     graded vs binary reward (20-task subset, n=15)
#   knowledge_graph   KG + component info vs component-only vs none (n=15)
#   feedback          full vs weak vs no verifier feedback (n=15)
#   context           context assembly: full library, Two-Stage, UCA (20-task subset, n=15)
#   icl               with vs without the in-context SKiDL example (20-task subset, n=15)
#   temperature       Thompson Sampling on/off x adaptive temperature on/off (n=15)
#   reward_constants  single-constant and joint reward-constant perturbations (n=5)

set -euo pipefail

: "${MODEL:?set MODEL}"
: "${BASE_URL:?set BASE_URL}"
API_KEY="${API_KEY:-EMPTY}"
THREADS="${THREADS:-8}"
OUT="${OUT:-results}"
mkdir -p "$OUT"

SUBSET_20="1,2,5,8,10,13,17,20,23,25,30,35,40,45,50,52,55,58,60,65"

# Task selection: the full suite of this workspace (IDs not in benchmark.tsv are skipped).
if grep -qE '^1[0-9]{2}\b' ../benchmark.tsv 2>/dev/null; then
    ALL_TASKS="--task-range 101-265"
else
    ALL_TASKS="--task-range 1-65"
fi

run() {  # run <name> <trials> <task selection> [extra runner flags...]
    local name="$1" trials="$2" tasks="$3"
    shift 3
    echo "=== $name ==="
    local before
    before="$(ls feedback_runs 2>/dev/null || true)"
    # shellcheck disable=SC2086
    python run_feedback_trials.py $tasks --trials "$trials" \
        --model "$MODEL" --base-url "$BASE_URL" --api-key "$API_KEY" \
        --num-of-retry 3 --context-mode uca --verification v2 \
        --component-info-mode kg+component --feedbacks full \
        --parallel-threads "$THREADS" \
        --results-path "$OUT/$name.md" "$@"
    # Per-trial rows of this run (task/feedback_runs/<run>/summary.csv) -> $OUT/<name>.csv
    local new
    new="$(comm -13 <(echo "$before" | sort) <(ls feedback_runs | sort) | tail -n 1)"
    cp "feedback_runs/$new/summary.csv" "$OUT/$name.csv"
}

exp_main() {
    run main 15 "$ALL_TASKS" --scheduler rex
}

exp_policy_a() {
    for s in pass_at_4 eps_greedy ts_binary ts_continuous ucb1 greedy; do
        run "policy_a_$s" 15 "$ALL_TASKS" --scheduler rex --strategy "$s"
    done
}

exp_policy_b() {
    run policy_b_ts          5 "$ALL_TASKS" --scheduler rex
    run policy_b_dm          5 "$ALL_TASKS" --scheduler rex --strategy dm
    run policy_b_greedy      5 "$ALL_TASKS" --scheduler greedy
    run policy_b_self_refine 5 "$ALL_TASKS" --scheduler greedy --refine-style self_critique
    run policy_b_reflexion   5 "$ALL_TASKS" --scheduler rex --refine-style reflexion
}

exp_reward_signal() {
    run reward_graded 15 "--task-ids $SUBSET_20" --scheduler rex
    run reward_binary 15 "--task-ids $SUBSET_20" --scheduler rex --binary-reward
}

exp_knowledge_graph() {
    for m in kg+component component none; do
        run "kg_${m/+/_}" 15 "$ALL_TASKS" --scheduler rex --component-info-mode "$m"
    done
}

exp_feedback() {
    for f in full weak none; do
        run "feedback_$f" 15 "$ALL_TASKS" --scheduler rex --feedbacks "$f"
    done
}

exp_context() {
    for c in full two_stage uca; do
        run "context_$c" 15 "--task-ids $SUBSET_20" --scheduler rex --context-mode "$c"
    done
}

exp_icl() {
    run icl_with    15 "--task-ids $SUBSET_20" --scheduler rex
    run icl_without 15 "--task-ids $SUBSET_20" --scheduler rex --disable-rules skidl_syntax_reference
}

exp_temperature() {
    run temp_ts_adaptive     15 "$ALL_TASKS" --scheduler rex
    run temp_ts_fixed        15 "$ALL_TASKS" --scheduler rex --fixed-temperature
    run temp_greedy_adaptive 15 "$ALL_TASKS" --scheduler greedy
    run temp_greedy_fixed    15 "$ALL_TASKS" --scheduler greedy --fixed-temperature
}

exp_reward_constants() {
    run rc_default 5 "$ALL_TASKS" --scheduler rex
    run rc_l1  5 "$ALL_TASKS" --scheduler rex --reward-map '{"layer1_electrical": 0.24}'
    run rc_l4  5 "$ALL_TASKS" --scheduler rex --reward-map '{"layer4_power_invariants": 0.32}'
    run rc_l1b 5 "$ALL_TASKS" --scheduler rex --reward-map '{"layer1b_role_matching": 0.60}'
    run rc_l2  5 "$ALL_TASKS" --scheduler rex --reward-map '{"layer2_subcat_templates": 0.48}'
    run rc_l3  5 "$ALL_TASKS" --scheduler rex --reward-map '{"layer3_topology_sigs": 0.56}'
    run rc_joint 5 "$ALL_TASKS" --scheduler rex --reward-map \
        '{"layer1_electrical": 0.36, "layer4_power_invariants": 0.32, "layer1b_role_matching": 0.60, "layer2_subcat_templates": 0.48, "layer3_topology_sigs": 0.56, "layer5_structural_kcl": 0.64}'
}

[ $# -ge 1 ] || { sed -n '2,30p' "$0"; exit 1; }
for e in "$@"; do
    declare -F "exp_$e" >/dev/null || { echo "unknown experiment: $e" >&2; exit 1; }
    "exp_$e"
done
