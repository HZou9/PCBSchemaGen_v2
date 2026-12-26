# Changelog

## v4

Code
- Added `experiments/run_paper_experiments.sh`: one command per experiment of the paper (main results,
  selection policies in both protocols, component ablation, context and ICL, temperature factorial,
  reward-constant sensitivity).
- Runner options `--reward-map` (per-layer reward constants), `--disable-rules` (leave named
  `design_rules.yaml` rules out of the prompt) and `--fixed-temperature` (no adaptive temperature).
  Defaults are unchanged.
- Runner and `score_design.py` option `--check-io-nets`: a design passes only if every input and output
  node named in the task is connected (reward 0.9 otherwise). Off by default.
- Added `framework/circuit_retriever.py`, used by `--hard-mode retrieval`.
- Added `sample_designs/`: 51 reference SKiDL designs for PCBBench tasks, copied into the workspace by
  `make_workspace.py`, and `scripts/check_sample_designs.py`, which scores them with the verifier.
- Added `scripts/check_release.py`, the pre-release check.
- Added `requirements-lock.txt` with the versions of a tested environment.
- Added `finetune/` for the ECCE 2026 paper: the framework used to generate, verify and evaluate
  (`ecce_framework/`), the dataset builder, the LLaMA-Factory configurations and the evaluation scripts.

Data
- Added `results/per_trial/`: per-trial scores of the paper's runs (main results on both suites,
  selection policies, component ablation, context assembly, reward-constant sensitivity), with
  `MANIFEST.csv`.

License
- Everything except the symbol libraries: MITNC-1.1 (code was PolyForm Noncommercial 1.0.0, benchmarks and
  KG were MIT).

## v3

Code
- Added the reference-free verifier used in the paper (`framework/verification_v2/`).
- Added the refinement loop and batch runner (`run_rex.py`, `rex_domain.py`, `rex_scheduler.py`,
  `run_feedback_trials.py`), the UCA prompt assembly (`context_assembler.py`, `rule_trigger.py`,
  `design_rules.yaml`, `minimal_template.md`) and the full-library prompt templates. The power
  template no longer contains sentences that reference the checker.
- Added the arm-selection policies of the ablation (`ablation_5strategy/`), including
  Dirichlet-Multinomial (`--strategy dm`), and the Self-Refine and Reflexion refinement styles
  (`--refine-style`).
- Added `framework/score_design.py` to score one SKiDL design without an LLM.
- Added `scripts/make_workspace.py` to build a run workspace per suite.
- Added `framework/role_compatibility_calibration.yaml` (off by default) with the three role pairs
  found over-strict in the board calibration.
- Added the board-calibration tools (`tools/board_calibration/`).
- `framework/topo/` and `framework/task_config.yaml` now match the versions used in the runs.
- Runner defaults: `--verification v2`, `--scheduler rex`.

Data
- `kg_component.json`: INA333 pin table replaced with the 8-pin INA333 table (it held a 14-pin
  hex-buffer table); generic diode `D` anode and cathode roles corrected.
- `kg/kg_open_schematics.json`: same INA333 correction.
- `benchmarks/pcbbench/benchmark.tsv`: component names aligned with the library (`Resistors` -> `R`
  in task 1, `MGJ2D121505` -> `MGJ2D121505SC` in task 7, `C_load` -> `C` in task 36). `NTC`,
  `Crystal`, `Connector` and `PMOS` (tasks 26, 36, 60, 61) are generic parts from the KiCad standard
  libraries and have no KG entry, so the role-based checks do not apply to them.
- Added per-task tier files (`benchmarks/*/tiers.json`) and the domain mapping (`benchmarks/domains.json`).
- Added `benchmarks/open_schematics/ose_165_benchmark.tsv` and `kg/component_open_schematics.json`
  (runner input for OSE) and the KG ontology extension (`kg/ose_kg_extension/`).
- Added the KiCad symbol libraries (`library/`), with distributor pricing and order-code fields removed.

License
- Code: PolyForm Noncommercial 1.0.0. Benchmarks and KG: MIT. Symbol libraries: terms of each source.
