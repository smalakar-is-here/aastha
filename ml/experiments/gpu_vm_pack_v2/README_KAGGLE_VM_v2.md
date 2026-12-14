# Project AASTHA — SOTA GPU & VM Training Pack (v2)

**Author:** Swagotam Malakar (Department of Computer Science and Engineering, United International University, Dhaka 1212, Bangladesh)  
**Date:** 2026-12-14  
**Target Google Drive Upload Folder:** `G:\My Drive\Project AASTHA\research\papers\main_paper\` (Folder ID: `11P1OPeC_dhU5ple-x-WZ_qXdKArUdX-D`)

This pack contains all GPU-bound neural training scripts and VM hardware/private-data evaluation harnesses required to finalize Project AASTHA (Main Paper v4 Camera-Ready + `MoNCE-Tri` / `CW-ALG` follow-up architecture). All scripts are syntax-verified (`py_compile`) and unit-tested (`test_pack_logic.py`).

## Pack Contents

| File | Target Hardware | Output JSON | Purpose |
| :--- | :--- | :--- | :--- |
| `kaggle_01_trocr_suffix_lora_cwalg.py` | Kaggle T4 / P100 or H200 | `trocr_suffix_lora_results.json` | 3-seed LoRA-TrOCR (`small`/`base`) + Suffix-Weighted CE (`suffix_weight` in `{1.0, 1.5, 2.0}`) + 5-fold OOF CW-ALG |
| `kaggle_02_gaz_banglabert_crf_ner.py` | Kaggle T4 / P100 or H200 | `gaz_banglabert_crf_results.json` | 3-seed Gazetteer-Augmented BanglaBERT + Linear-Chain CRF with strict Bangla / Latin / Code-Mixed entity F1 |
| `kaggle_03_dhp_convnext_dinov2.py` | Kaggle T4 / P100 or H200 | `dhp_vision_sota_results.json` | 3-seed `ConvNeXt-tiny` vs. `DINOv2-small` (`timm`) on DHP with 64-bit pHash zero-leakage split + ECE/Brier |
| `vm_04_uiu_e2e_and_real_appeals.py` | `uiu` CPU VM & H200 MIG VM | `uiu_latency_benchmark.json`, `h200_real_appeals_eval.json` | Live FastAPI E2E latency/RSS profiling + zero-PII frozen real-appeal evaluation (`Noisy-OR`, `Platt`, `MoNCE-Tri`) |
| `kaggle_kernel_templates/*/kernel-metadata.json` | Kaggle CLI | — | Ready-to-push metadata manifests for `kaggle kernels push` |
| `run_all_vm.sh` | `uiu` / H200 VM | `results_v2/*.json` | One-command execution wrapper with `--dry-run` support |
| `test_pack_logic.py` | Any CPU | — | Unit-test suite verifying math, metrics, PII guard, CLI flags, and schemas |

## Hardware, VRAM & Runtime Estimates

| Script | Recommended GPU / VM | Est. VRAM / RAM | Est. Runtime (3 Seeds) |
| :--- | :--- | :--- | :--- |
| `kaggle_01_trocr_suffix_lora_cwalg.py` (`trocr-small`) | Kaggle T4 (16 GB) / H200 | ~6–8 GB VRAM (bf16/fp16) | ~1.5–2.0 GPU-h (1 weight), ~4.5 GPU-h (3-weight sweep) |
| `kaggle_01_trocr_suffix_lora_cwalg.py` (`trocr-base`) | Kaggle P100 (16 GB) / H200 | ~11–13 GB VRAM (bf16/fp16) | ~2.5–3.5 GPU-h |
| `kaggle_02_gaz_banglabert_crf_ner.py` | Kaggle T4 (16 GB) / H200 | ~5–7 GB VRAM | ~0.8–1.2 GPU-h |
| `kaggle_03_dhp_convnext_dinov2.py` | Kaggle T4 (16 GB) / H200 | ~6–9 GB VRAM | ~1.0–1.5 GPU-h (both models) |
| `vm_04_uiu_e2e_and_real_appeals.py` (`latency`) | `uiu` CPU VM | ~1.5–3.0 GB RAM | ~10 min |
| `vm_04_uiu_e2e_and_real_appeals.py` (`real_appeals`) | H200 MIG VM | ~1–2 GB RAM | ~5–15 min |

## Exact CLI Usage

### 1. Suffix-Weighted LoRA-TrOCR + 5-Fold OOF CW-ALG (`kaggle_01`)
```bash
python3 kaggle_01_trocr_suffix_lora_cwalg.py \
  --data_dir /kaggle/input/rxhandbd-zero-overlap \
  --model_name microsoft/trocr-small-handwritten \
  --sweep_suffix_weights 1.0 1.5 2.0 \
  --tail_fraction 0.30 \
  --seeds 42 1337 2026 \
  --precision bf16 \
  --out trocr_suffix_lora_results.json
```
*Note:* Use `--loss_mode linear --linear_lam 0.5` to test the linear position weighting variant from `proposal.md` §5.2, or `--seeds 0 1 2` to match `CLAUDE_VM_EXECUTION_BRIEF.md` Run 3.

### 2. Gazetteer-Augmented BanglaBERT + CRF (`kaggle_02`)
```bash
python3 kaggle_02_gaz_banglabert_crf_ner.py \
  --data_dir /kaggle/input/aastha-biscript-ner-gazetteer \
  --gazetteer ml/data/gazetteer_14146.json \
  --backbone csebuetnlp/banglabert \
  --seeds 42 1337 2026 \
  --precision bf16 \
  --out gaz_banglabert_crf_results.json
```

### 3. DHP ConvNeXt-tiny vs. DINOv2-small (`kaggle_03`)
```bash
python3 kaggle_03_dhp_convnext_dinov2.py \
  --data_dir /kaggle/input/dhp-medical-prescriptions \
  --models convnext_tiny.fb_in22k_ft_in1k vit_small_patch14_dinov2.lvd142m \
  --phash_hamming_thresh 6 \
  --seeds 42 1337 2026 \
  --precision bf16 \
  --out dhp_vision_sota_results.json
```

### 4. One-Command VM Runner (`vm_04` / `run_all_vm.sh`)
```bash
chmod +x run_all_vm.sh

# Dry-run check
./run_all_vm.sh --mode all --dry-run

# On `uiu` CPU VM (Run 1: Live FastAPI Latency + RSS)
./run_all_vm.sh --mode latency --base-url http://127.0.0.1:8000 --runs 20

# On H200 VM (Run 2: Frozen Real-Appeal Evaluation — Zero PII)
./run_all_vm.sh --mode real_appeals \
  --train-synth downloads/eval_v7_predictions.jsonl \
  --real-eval data/real_appeals.jsonl
```

### 5. Kaggle CLI Push
```bash
kaggle kernels push -p kaggle_kernel_templates/01_trocr_suffix_lora
kaggle kernels push -p kaggle_kernel_templates/02_gaz_banglabert_crf
kaggle kernels push -p kaggle_kernel_templates/03_dhp_convnext_dinov2
```

## Expected Output JSON Schemas

- **`trocr_suffix_lora_results.json`**: `{experiment, model_name, loss_mode, tail_fraction, seeds, cwalg_params, reproducibility, results: {suffix_weight_X.XX: {per_seed, val_raw_summary, test_summary: {raw_trocr, unconstrained_snap, uniform_gate, cw_alg_5fold_oof}}}}`
- **`gaz_banglabert_crf_results.json`**: `{experiment, backbone, gazetteer_path, seeds, num_labels, reproducibility, per_seed, summary: {micro_f1, macro_f1, by_script_f1: {bangla, latin, code_mixed}}}`
- **`dhp_vision_sota_results.json`**: `{experiment, class_names, dataset_audit: {n_images, n_unique_clusters, leakage_audit: {total_cross_split_leakage_pairs: 0}}, seeds, reproducibility, models: {<model>: {per_seed, summary: {macro_f1, accuracy, ece_uncalibrated, ece_temp_scaled, brier_uncalibrated, brier_temp_scaled}}}}`
- **`uiu_latency_benchmark.json`**: `{experiment, base_url, health_check_ms, hardware, end_to_end_ms: {p50, p95, p99, mean, std, min, max, n_runs}, stage_breakdown_ms, memory_rss_mb: {idle_mb, peak_mb, post_run_mb}, split_by_script: {bangla_script, latin_banglish}}`
- **`h200_real_appeals_eval.json`**: `{experiment, zero_pii_guarantee: true, hardware, dataset_summary, metrics_noisy_or_tau_030, metrics_platt_calibrated, metrics_monce_tri, mondrian_conformal_triage, script_disparity_noisy_or, script_disparity_monce_tri, error_breakdown, pre_registered_criteria_check}`

## Strict Integrity & Privacy Checklist

1. **Zero Fabrication:** Never invent or extrapolate numbers. If any service/dataset is missing, stop and log the exact error.
2. **Zero PII:** `vm_04_uiu_e2e_and_real_appeals.py` enforces a recursive `assert_zero_pii_output()` check before writing any JSON.
3. **Upload to Drive:** Place all generated `.json` files in `G:\My Drive\Project AASTHA\research\papers\main_paper\` (`11P1OPeC_dhU5ple-x-WZ_qXdKArUdX-D`).
