#!/usr/bin/env bash
# ==============================================================================
# Project AASTHA — One-Command H200 / uiu VM Execution Runner (v2)
# Author: Swagotam Malakar (UIU CSE) | Date: 2026-12-14
#
# Usage:
#   ./run_all_vm.sh --mode all
#   ./run_all_vm.sh --mode latency --base-url http://127.0.0.1:8000
#   ./run_all_vm.sh --mode real_appeals --train-synth downloads/eval_v7_predictions.jsonl --real-eval data/real_appeals.jsonl
#   ./run_all_vm.sh --mode gpu_all --rxhandbd /data/rxhandbd --ner-dir /data/ner --dhp-dir /data/dhp
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OUT_DIR="${OUT_DIR:-${SCRIPT_DIR}/results_v2}"
MODE="all"
BASE_URL="http://127.0.0.1:8000"
RUNS=20
TRAIN_SYNTH="downloads/eval_v7_predictions.jsonl"
REAL_EVAL="data/real_appeals.jsonl"
RXHANDBD_DIR=""
NER_DIR=""
GAZETTEER="ml/data/gazetteer_14146.json"
DHP_DIR=""
SEEDS="42 1337 2026"
PRECISION="bf16"
DRY_RUN=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --mode) MODE="$2"; shift 2 ;;
    --out-dir) OUT_DIR="$2"; shift 2 ;;
    --base-url) BASE_URL="$2"; shift 2 ;;
    --runs) RUNS="$2"; shift 2 ;;
    --train-synth) TRAIN_SYNTH="$2"; shift 2 ;;
    --real-eval) REAL_EVAL="$2"; shift 2 ;;
    --rxhandbd) RXHANDBD_DIR="$2"; shift 2 ;;
    --ner-dir) NER_DIR="$2"; shift 2 ;;
    --gazetteer) GAZETTEER="$2"; shift 2 ;;
    --dhp-dir) DHP_DIR="$2"; shift 2 ;;
    --seeds) SEEDS="$2"; shift 2 ;;
    --precision) PRECISION="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help)
      sed -n '2,12p' "$0"
      exit 0
      ;;
    *)
      echo "[ERROR] Unknown argument: $1" >&2
      exit 1
      ;;
  esac
done

mkdir -p "${OUT_DIR}"

run_cmd() {
  echo "[CMD] $*"
  if [[ "${DRY_RUN}" -eq 0 ]]; then
    "$@"
  fi
}

echo "=== Project AASTHA SOTA GPU/VM Pack v2 | Mode: ${MODE} | Out: ${OUT_DIR} ==="

if [[ "${MODE}" == "latency" || "${MODE}" == "all" ]]; then
  run_cmd python3 "${SCRIPT_DIR}/vm_04_uiu_e2e_and_real_appeals.py" \
    --mode latency \
    --base_url "${BASE_URL}" \
    --runs "${RUNS}" \
    --out_latency "${OUT_DIR}/uiu_latency_benchmark.json"
fi

if [[ "${MODE}" == "real_appeals" || "${MODE}" == "all" ]]; then
  run_cmd python3 "${SCRIPT_DIR}/vm_04_uiu_e2e_and_real_appeals.py" \
    --mode real_appeals \
    --train_synth "${TRAIN_SYNTH}" \
    --real_eval "${REAL_EVAL}" \
    --out_real "${OUT_DIR}/h200_real_appeals_eval.json"
fi

if [[ "${MODE}" == "gpu_all" ]]; then
  if [[ -n "${RXHANDBD_DIR}" ]]; then
    run_cmd python3 "${SCRIPT_DIR}/kaggle_01_trocr_suffix_lora_cwalg.py" \
      --data_dir "${RXHANDBD_DIR}" \
      --model_name microsoft/trocr-small-handwritten \
      --sweep_suffix_weights 1.0 1.5 2.0 \
      --seeds ${SEEDS} \
      --precision "${PRECISION}" \
      --out "${OUT_DIR}/trocr_suffix_lora_results.json"
  fi
  if [[ -n "${NER_DIR}" ]]; then
    run_cmd python3 "${SCRIPT_DIR}/kaggle_02_gaz_banglabert_crf_ner.py" \
      --data_dir "${NER_DIR}" \
      --gazetteer "${GAZETTEER}" \
      --seeds ${SEEDS} \
      --precision "${PRECISION}" \
      --out "${OUT_DIR}/gaz_banglabert_crf_results.json"
  fi
  if [[ -n "${DHP_DIR}" ]]; then
    run_cmd python3 "${SCRIPT_DIR}/kaggle_03_dhp_convnext_dinov2.py" \
      --data_dir "${DHP_DIR}" \
      --seeds ${SEEDS} \
      --precision "${PRECISION}" \
      --out "${OUT_DIR}/dhp_vision_sota_results.json"
  fi
fi

echo "=== Completed Mode: ${MODE}. Upload JSONs in ${OUT_DIR} to Drive folder 11P1OPeC_dhU5ple-x-WZ_qXdKArUdX-D ==="
