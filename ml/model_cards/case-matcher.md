# Model card: cross-campaign case matcher (`Matcher-XGBoost SNR Gate`, `v0.2.0`)

> **Since version 0.3.0 `/v1/analyze/*` uses the classifier of the clean evaluation**, `xgb_links_paper_v8` (macro F1 `0.902`, hand-written rules `0.821`; `risk/evaluated.py`). The rest of this card describes the older matcher, which `AASTHA_ENGINE=standard` still uses.

_Upgraded from `xgb-v1` (`v0.1.0`) on 2026-12-14._

## What it does
For every incoming campaign, compares candidate pairs against earlier campaigns in the registry and assigns a link relation:
- `none`
- `same_case_consistent` (legitimate repeat appeal for the same patient)
- `document_reuse`
- `payment_shared`
- `payment_redirect`
- `similar_text`

Each surviving link emits TreeSHAP attribution reasons showing which pair features drove the classification. Code: `case_linking/matcher.py`. Hand-written rules remain available as a graceful fallback if model artifacts are absent.

## Model & `v0.2.0` Upgrades
- **Base Classifier:** XGBoost multi-class classifier, CPU build (`xgboost-cpu` 3.4.1 — required because CUDA XGBoost crashes on the shared MIG 1g.18gb slice).
- **Matcher-XGBoost SNR Gate (`v0.2.0`):** Enforces a high-signal probability threshold **`payment_redirect >= 0.994`** to filter out low-SNR spurious redirect edges before they propagate into campaign risk scoring.
- **CPU Fast-Path (`Single_T20` + `MonoLogReg`, `v0.2.0`):** Distilled low-latency scoring path (`Single_T20` + monotonic logistic regression) for CPU-only serving on `uiu`, delivering a **`471.72x` CPU speedup** over full ensemble scoring.
- **HMAC Sybil Guard (`v0.2.0`):** Cryptographically binds payment/entity tokens via server-side HMAC (`AASTHA_HMAC_KEY`) and validates link consistency to defeat fake-benign-link Sybil injection attacks.
- **Pair Features:** `doc_reused`, `min_doc_hamming` (256-bit perceptual hash distance), `same_payment` (HMACed phone/account), `name_sim` (cross-script Bangla/English similarity), `name_vs_other_docs`, `text_sim`, `same_hospital`, `a_has_docs`.
- **Training & Verification:** `ml/scripts/train_matcher.py`, `ml/experiments/gpu_vm_pack_v2/`, and `ml/results/sota_1000r/`.

## Data
**Synthetic** campaigns from `synth/generator.py`: train 3,000 campaigns (566,315 candidate pairs), test 1,000 campaigns with a separate seed (65,044 pairs), plus 1,000-round + 8-track verification benchmarks (`ml/results/sota_1000r/`).

## Results (`v0.2.0` Upgrades & `v0.1.0` Pair-Level Baseline)

### `v0.2.0` SNR Gate & CPU Latency Benchmarks (`ml/results/sota_1000r/`)
| Upgrade | Verified Result |
|---|---|
| **SNR Gate (`payment_redirect >= 0.994`)** | Prunes **all `5` clean false-positive edges** (**`29` noisy edges pruned** total) |
| **Fast-Path CPU Latency (`Single_T20` + `MonoLogReg`)** | **`471.72x` CPU speedup** (`30.38 ms -> 0.0644 ms` p50 latency) |
| **HMAC Sybil Guard** | Blocks fake-benign-link graph poisoning while retaining valid repeat-case links |

### Pair-Level Relation Baseline (`xgb-v1`, `ml/results/vm/results/matcher_v1/report.md`)
| relation | n | matcher P / R / F1 | rules P / R / F1 |
|---|---|---|---|
| `same_case_consistent` | 63 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| `document_reuse` | 85 | 0.859 / 1.000 / 0.924 | 0.857 / 0.988 / 0.918 |
| `payment_shared` | 71 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| `payment_redirect` (pre-SNR gate) | 66 | **0.880** / 1.000 / 0.936 | 0.595 / 1.000 / 0.746 |
| **macro F1, link relations** (superseded benchmark) | | **0.965** | 0.916 |

- **Correction, 26 December 2026:** the table above comes from the superseded benchmark. In the clean evaluation a newly trained matcher reaches macro F1 `0.902` and the rules `0.821`. Details: [corrections](../../docs/CORRECTIONS_2026-12-26.md).
- Top features by gain: `doc_reused`, `same_payment`, `a_has_docs`, `min_doc_hamming`, `name_sim`.
- `similar_text` pairs were absent from the `v0.1.0` test split and remain monitored under `v0.2.0` graph checks.

## Limits
- **Synthetic fraud graph:** The generator defines the link patterns; real-world fraud rings may evolve new tactics. Retrain once verifiers label real linked campaigns.
- **Perceptual hash boundary:** 256-bit pHash catches re-uploaded or re-compressed copies (reused copies `<= 8` bits apart; different documents on the same template `>= 56`; threshold `24`), but does not catch fully re-typed or edited-and-rephotographed documents.
- **Shared payment context:** Shared bKash/Nagad numbers can be benign (family members, hospital accounts, community volunteers). Outputs indicate *linked* campaigns for human review, never automatic fraud verdicts.
