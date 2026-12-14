# AASTHA ML — Recent SOTA Experiments, 1,000-Round Logs & GPU/VM Pack v2

Contains **only** new post-Dec-11 code, Kaggle/H200 GPU training scripts, and verified experimental results (no manuscripts or papers included).

## Structure
- `ml/experiments/gpu_vm_pack_v2/` — Syntax-checked, unit-tested (14/14 PASS) PyTorch/GPU & VM scripts (`kaggle_01_trocr_suffix_lora_cwalg.py`, `kaggle_02_gaz_banglabert_crf_ner.py`, `kaggle_03_dhp_convnext_dinov2.py`, `vm_04_uiu_e2e_and_real_appeals.py`, `kaggle_kernel_templates/`, `run_all_vm.sh`, `test_pack_logic.py`, `README_KAGGLE_VM_v2.md`).
- `ml/experiments/novel_architectures/` — Reproducible CPU architecture & plotting scripts (`build_and_eval_novel_architectures.py`, `run_novel_arch_deep_sweeps.py`, `gen_fig7_sota_v2.py`, `gen_fig8_1000round.py`).
- `ml/results/sota_1000r/` — Complete 1,000-round strictly leak-free optimization master log (`AASTHA_1000Round_Master_Log.jsonl`) and all 9 verified JSON benchmark suites (MoNCE-Tri v3, CW-ALG v3, Cold-Start R659/R743, Matcher-XGBoost Joint, 100-Agent Swarm, 100k-Perturbation Red-Team, 3-Way Selective Clinical OCR Triage, 96k-Trial AI+Blockchain Surge Simulation, and 6-Pillar SOTA Analysis).
