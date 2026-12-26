# Fine-tuning code (ECCE 2026)

Code of *Fine-Tuned Offline Large-Language-Model (LLM) for Power Electronics PCB Schematic Synthesis*
(ECCE 2026): LoRA fine-tuning of Qwen3-32B on verified specification-code pairs for the 23 power
electronics tasks of PCBBench (tasks 1-23).

| Path | Contents |
|---|---|
| `ecce_framework/` | generation and verification framework used to produce the training pairs and to evaluate the models: runner (`task/run_feedback_trials.py`, `task/run.py`), 5-phase verifier (`task/topo/`), prompt templates, benchmark, KG and symbol library |
| `scripts/batch_reverify_and_build_ft.py` | re-verifies generated code and writes the LLaMA-Factory datasets (SFT train/val split per task, 85/15, seed 42; DPO pairs of a passing and a failing design of the same task) |
| `configs/` | LLaMA-Factory configurations: `qwen3_32b_sft_lora.yaml`, `qwen3_32b_dpo_lora.yaml`, `qwen3_32b_merge.yaml`, and `dataset_info.json` |
| `scripts/run_baseline_eval.sh`, `scripts/run_ft_eval.sh` | serve the base or fine-tuned model with vLLM and run the 23 tasks x 15 trials |

## 1. Generate designs

Run any OpenAI-compatible model on the 23 tasks with full verifier feedback:

```bash
cd finetune/ecce_framework/task
python run_feedback_trials.py --task-range 1-23 --trials 15 --feedbacks full \
  --model <model> --base-url <endpoint> --api-key <key> --parallel-threads 15 --artifacts
```

Each run writes its attempts to `task/feedback_runs/`.

## 2. Build the datasets

```bash
python finetune/scripts/batch_reverify_and_build_ft.py \
  --framework finetune/ecce_framework --out ft_data
```

This writes `sft_train.jsonl`, `sft_val.jsonl`, `dpo_train.jsonl` and `dataset_info.json` (ShareGPT
format) to `ft_data/`.

## 3. Train

Copy the files of `ft_data/` into the `data/` folder of a LLaMA-Factory checkout, then:

```bash
llamafactory-cli train finetune/configs/qwen3_32b_sft_lora.yaml
llamafactory-cli train finetune/configs/qwen3_32b_dpo_lora.yaml   # optional, starts from the SFT adapter
```

SFT settings: LoRA rank 64, alpha 128, dropout 0.05 on all linear projections; cutoff length 8192;
bf16; learning rate 2e-4 with cosine schedule and 10% warmup; 3 epochs; global batch 32
(1 per GPU x 4 accumulation steps x 8 GPUs); DeepSpeed ZeRO-3. The paper's run took 7 h 04 min on
8x A100-80GB.

## 4. Evaluate

```bash
finetune/scripts/run_baseline_eval.sh                       # base Qwen3-32B
finetune/scripts/run_ft_eval.sh <LLaMA-Factory>/output/qwen3-32b-sft-lora qwen3-32b-sft
```
