# Changelog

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
