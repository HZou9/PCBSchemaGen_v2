# Per-trial results

One CSV per run reported in the paper, one row per trial. `MANIFEST.csv` lists every file with its
table, model, setting, number of trials and tasks, and Pass@1 over the file.

| Folder | Runs |
|---|---|
| `pcbbench_main/` | main results on PCBBench, one file per model (n=15) |
| `ose_main/` | main results on Open-Schematics-Eval, one file per model (n=15) |
| `policy_ablation_n15/` | selection policies, block A (Gemma-4-31B, n=15) |
| `policy_rerun_n5/` | selection policies and refinement baselines, block B (Gemma-4-31B, n=5) |
| `reward_constants_n5/` | reward-constant sensitivity (Gemma-4-31B, n=5) |
| `component_ablation/` | knowledge graph, verifier feedback and reward signal axes (Gemma-4-31B) |
| `context_icl/` | context assembly modes (Gemma-4-31B, 20-task subset) |

## Columns

| Column | Meaning |
|---|---|
| `task` | task ID (PCBBench 1-65, OSE 101-265) |
| `run` | sweep index (Qwen3.5-27B on PCBBench pools two sweeps; 1 elsewhere) |
| `trial` | trial index within the task |
| `tier` | Easy / Medium / Hard, from `benchmarks/*/tiers.json` |
| `status` | `PASS` if the best candidate reached reward 1.0 |
| `best_reward` | highest verifier reward over the attempts of the trial |
| `attempts` | number of generation calls used |
| `first_pass_attempt` | attempt at which the trial first passed |
| `failing_layer` | first failing check of the best candidate |
| `detected_topologies` | topology signatures found by L3 |
| `prompt_tokens`, `completion_tokens` | tokens over all calls of the trial |
| `duration_s` | wall-clock time of the trial in seconds |

Pass@1 of a file is the mean of `status == PASS`; tier values average over the tasks of each tier.
