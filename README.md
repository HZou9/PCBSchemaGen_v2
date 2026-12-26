# PCBSchemaGen: Benchmarks, Verifier and Refinement Code

Code and data for *PCBSchemaGen: Reward-Guided LLM Code Synthesis for Printed Circuit Boards (PCB)
Schematic Design with Structured Verification* (NeurIPS 2026, [arXiv:2602.00510](https://arxiv.org/abs/2602.00510)).

The benchmarks are also on Hugging Face:
[Hzou9/PCBSchemaGen-Benchmarks](https://huggingface.co/datasets/Hzou9/PCBSchemaGen-Benchmarks).

## Versions

| Tag | Contents |
|---|---|
| v2 (`e07c545`) | Benchmarks, KG, and the earlier reference-based checker in `framework/topo/`. |
| v3 (`447ab02`) | Adds the reference-free verifier used in the paper (`framework/verification_v2/`), the refinement loop, the policy-ablation module, the symbol library, run workspaces, tier and domain files, the KG ontology extension, the board-calibration tools, and data fixes. |
| **v4** | Adds the experiment script for every run in the paper, the reference SKiDL designs, per-trial score files for the paper's runs, and the fine-tuning code of the companion ECCE 2026 paper (see `CHANGELOG.md`). |

`framework/topo/` is the earlier reference-based checker. The runner uses its SKiDL netlist
extraction and error types; the L3 topology check of the paper is `framework/verification_v2/layer3_topology_sigs.py`.

## Layout

```
benchmarks/
  pcbbench/benchmark.tsv               62 hand-authored tasks
  pcbbench/tiers.json                  17 Easy / 28 Medium / 17 Hard
  open_schematics/ose_165_task_specs.json   165 tasks from public schematics
  open_schematics/ose_165_benchmark.tsv     the same tasks in the runner's TSV format
  open_schematics/tiers.json           40 Easy / 48 Medium / 77 Hard
  domains.json                         50 raw task types -> 22 domains (PCBBench 17, OSE 16)
component.json, kg_component.json, kg.json   48-entry KG library for PCBBench
kg/kg_open_schematics.json             241-entry KG for Open-Schematics-Eval
kg/component_open_schematics.json      component catalog for OSE runs
kg/ose_kg_extension/                   ontology extension (12 roles, 118 pin assignments) and changelog
library/                               KiCad symbol libraries used by SKiDL (see library/LICENSE.md)
framework/
  verification_v2/                     reference-free verifier
  run_feedback_trials.py               batch runner (tasks x trials)
  run_rex.py, rex_domain.py, rex_scheduler.py   refinement loop with Thompson Sampling
  ablation_5strategy/                  arm-selection policies for the ablation
  context_assembler.py, rule_trigger.py, design_rules.yaml, minimal_template.md   UCA prompt assembly
  circuit_retriever.py                 reference-circuit retrieval (--hard-mode retrieval)
  prompt_template*.md                  full-library prompt templates (incl. no-CoT / no-ICL variants)
  role_compatibility.yaml, subcategory_templates.yaml   L1b and L2 rule tables
  score_design.py                      score one SKiDL design
  topo/                                SKiDL extraction, error types, earlier checker
sample_designs/                        reference SKiDL designs for PCBBench tasks
experiments/run_paper_experiments.sh   one command per experiment of the paper
results/per_trial/                     per-trial scores of the paper's runs (see results/per_trial/README.md)
scripts/make_workspace.py              builds a run workspace for one suite
scripts/check_sample_designs.py        scores the reference designs (install check)
scripts/check_release.py               pre-release check
tools/board_calibration/               KiCad source -> verifier input, for the 165 original OSE boards
finetune/                              ECCE 2026 fine-tuning code (see finetune/README.md)
```

## Install

Python 3.10 or newer on Linux.

```bash
pip install -r requirements.txt
```

`requirements-lock.txt` pins the exact versions of a tested environment (Python 3.12, KiCad 9.0).

SKiDL needs the KiCad symbol libraries. Install KiCad 9 (on Ubuntu the symbols land in
`/usr/share/kicad/symbols`, which the runner picks up automatically).

Check the install by scoring the reference designs with the verifier (no LLM calls):

```bash
python scripts/check_sample_designs.py
```

### Serving open-weight models

The open-weight models of the paper were served with vLLM 0.19 on A100-80GB GPUs, one OpenAI-compatible
server per model, for example:

```bash
vllm serve google/gemma-4-31b-it --served-model-name gemma-4-31b \
  --dtype bfloat16 --max-model-len 32768 --enable-prefix-caching --trust-remote-code \
  --tensor-parallel-size 1 --port 8000
```

The runner sets the temperature of every call (base 0.5, scaled by the adaptive multipliers);
top-p and top-k come from the model's `generation_config.json` (for Gemma-4-31B: top-p 0.95, top-k 64).
Several servers can be passed to the runner as a comma-separated `--base-url`.

## Verifier

`framework/verification_v2/verify_circuit(snapshot)` checks a netlist snapshot without any
reference design. Before it runs, the generated code goes through a syntax check and a sandboxed
SKiDL execution with KiCad ERC. The reward is set by the first failing check:

| Stage | Reward on failure |
|---|---|
| No code block | 0.0 |
| Syntax error | 0.1 |
| Runtime or ERC failure | 0.3 |
| L1 electrical invariants | 0.3 |
| L4 power-electronics invariants | 0.4 |
| L1b pin-role compatibility | 0.5 |
| L2 subcategory templates | 0.6 |
| L3 topology signatures | 0.7 |
| Switch-node check on a detected synchronous buck (`layer5_structural_kcl.py`) | 0.8 |
| All checks pass | 1.0 |

The reward is piecewise constant: it is the value of the failing check, with no interpolation
inside a check. The constants live in `DEFAULT_REWARD_MAP` in `framework/verification_v2/engine.py`;
`--reward-map` overrides any of them for a run.

`framework/role_compatibility_calibration.yaml` holds three role pairs that the board calibration
found over-strict (BJT emitter-base coupling, buck EN tied to VIN, ESD array on the protected line).
They are off by default. Set `PCBSG_ROLE_CALIBRATION=1` to enable them.

## Running

The runner expects one suite per workspace. Build it, then run from its `task/` folder:

```bash
python scripts/make_workspace.py --suite pcbbench --out ws_pcbbench
cd ws_pcbbench/task
```

Score a design you wrote yourself (no LLM call):

```bash
python score_design.py --task_id 17 path/to/design.py   # add --check-io-nets to also check the I/O nodes
```

Run the refinement loop on PCBBench, 5 trials per task, with any OpenAI-compatible endpoint
(`--num-of-retry` sets the number of refinement steps):

```bash
export OPENAI_API_KEY=...
python run_feedback_trials.py --task-range 1-65 --trials 5 \
  --model google/gemma-4-31b-it --base-url https://openrouter.ai/api/v1 \
  --scheduler rex --num-of-retry 3 --context-mode uca --verification v2 \
  --component-info-mode kg+component --feedbacks full --parallel-threads 8 \
  --results-path results/report.md
```

Each run writes one row per trial to `task/feedback_runs/<run>/summary.csv` and a per-task
Pass@1 / Pass@5 report to `--results-path`.

IDs not present in the suite are skipped. For Open-Schematics-Eval use `--suite ose` and
`--task-range 101-265`. Add `--ontology-extension` to
`make_workspace.py` to run with the extended KG.

Policy, baseline and ablation settings:

| Setting | Flags |
|---|---|
| Thompson Sampling (default) | `--scheduler rex` |
| Refine latest (greedy) | `--scheduler greedy` |
| UCB1, epsilon-greedy, binary TS, pass@4 | `--scheduler rex --strategy ucb1` (or `eps_greedy`, `ts_binary`, `pass_at_4`) |
| Dirichlet-Multinomial | `--scheduler rex --strategy dm` |
| Self-Refine | `--scheduler greedy --refine-style self_critique` |
| Reflexion | `--scheduler rex --refine-style reflexion` |
| Binary reward | `--binary-reward` |
| Knowledge graph | `--component-info-mode kg+component` (default), `component`, `none` |
| Verifier feedback | `--feedbacks full` (pin level), `weak` (category level), `none` (pass/fail) |
| Context assembly | `--context-mode uca`, `two_stage`, `full` |
| No in-context SKiDL example | `--disable-rules skidl_syntax_reference` |
| Fixed temperature | `--fixed-temperature` |
| Require every input/output node of the task to be connected | `--check-io-nets` |
| Reward constants | `--reward-map '{"layer1_electrical": 0.24}'` |

## Paper experiments

`experiments/run_paper_experiments.sh` runs each experiment of the paper with the settings above.
Run it from the `task/` folder of a workspace:

```bash
MODEL=gemma-4-31b BASE_URL=http://localhost:8000/v1 bash ../../experiments/run_paper_experiments.sh main
```

| Name | Experiment |
|---|---|
| `main` | main results (run once in a PCBBench workspace and once in an OSE workspace) |
| `policy_a` | selection policies, block A (n=15) |
| `policy_b` | selection policies and refinement baselines, block B (n=5) |
| `reward_signal`, `knowledge_graph`, `feedback` | component ablation |
| `context`, `icl` | context assembly and ICL |
| `temperature` | Thompson Sampling x adaptive temperature |
| `reward_constants` | reward-constant sensitivity |

Each setting writes `<name>.csv` (one row per trial) and `<name>.md` (per-task report) to `$OUT`
(default `results/`).

## Per-trial results

`results/per_trial/` holds one CSV per run reported in the paper, one row per trial, with the same
columns a run of the runner produces (task, trial, tier, status, best reward, attempts, first passing
attempt, failing layer, tokens, duration). `MANIFEST.csv` maps every file to its table and setting.

## Board calibration

`tools/board_calibration/convert_and_verify.py` converts the original Open-Schematics boards behind
the 165 OSE tasks from KiCad source to the verifier's input and runs the verifier on them.
`board_selection.json` maps each task to its dataset row. It needs the `datasets` package and the
[Open-Schematics dataset](https://huggingface.co/datasets/bshada/open-schematics).

```bash
python tools/board_calibration/convert_and_verify.py --dataset bshada/open-schematics --out calib.json
```

## Fine-tuning (ECCE 2026)

`finetune/` holds the code of *Fine-Tuned Offline Large-Language-Model (LLM) for Power Electronics PCB
Schematic Synthesis* (ECCE 2026): the framework used to generate and verify the training pairs and to
evaluate the models, the dataset builder, the LLaMA-Factory configurations and the evaluation scripts.
See `finetune/README.md`.

## License

| Part | License |
|---|---|
| Code (`framework/`, `scripts/`, `tools/`, `experiments/`, `sample_designs/`, `finetune/`) | [MITNC-1.1](LICENSE) (MIT + No Capture, source-available) |
| Benchmarks, KG and results (`benchmarks/`, `kg/`, `component.json`, `kg_component.json`, `kg.json`, `results/`, and the benchmark and KG files in `finetune/ecce_framework/`) | [MIT](LICENSE-DATA) |
| Symbol libraries (`library/`, `finetune/ecce_framework/library/`) | terms of each symbol's source, see [library/LICENSE.md](library/LICENSE.md) |

The code of v3 was released under PolyForm Noncommercial 1.0.0.

Open-Schematics-Eval tasks are derived from the
[open-schematics](https://huggingface.co/datasets/bshada/open-schematics) dataset (MIT). Vendor
datasheets used to build the KG are cited, not redistributed.

## Citation

```bibtex
@inproceedings{zou2026pcbschemagen,
  title     = {PCBSchemaGen: Reward-Guided LLM Code Synthesis for Printed Circuit Boards (PCB)
               Schematic Design with Structured Verification},
  author    = {Zou, Huanghaohe and Han, Peng and Nazerian, Emad and
               Zhang, Mafu and Guo, Zhicheng and Huang, Alex Q.},
  booktitle = {Advances in Neural Information Processing Systems},
  year      = {2026}
}
```
