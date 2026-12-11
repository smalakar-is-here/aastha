# Model card: cross-campaign case matcher (`xgb-v1`)

## What it does
For a new campaign, it compares each earlier campaign in the registry and labels the pair:
- `none`
- `same_case_consistent` (a legitimate repeat appeal for the same patient)
- `document_reuse`
- `payment_shared`
- `payment_redirect`
- `similar_text`

Each link comes with TreeSHAP reasons (which features pushed the decision). Code: `case_linking/matcher.py`. Hand-written rules are the fallback when the model file is missing.

## Model
- XGBoost multi-class classifier, CPU build (`xgboost-cpu` 3.4.1).
- Pair features include:
  - `doc_reused` and `min_doc_hamming` (256-bit perceptual hash distance between documents)
  - `same_payment`, from HMACed phone numbers
  - `name_sim`, a cross-script Bangla/English name similarity, and `name_vs_other_docs`
  - `text_sim`, `same_hospital`, `a_has_docs`
- Training script: `ml/scripts/train_matcher.py`.

## Data
**Synthetic** campaigns from `synth/generator.py`: train 3,000 campaigns (566,315 candidate pairs), test 1,000 campaigns with a different seed (65,044 pairs).

## Results (same test pairs for model and rules)
| relation | n | matcher P / R / F1 | rules P / R / F1 |
|---|---|---|---|
| same_case_consistent | 63 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| document_reuse | 85 | 0.859 / 1.000 / 0.924 | 0.857 / 0.988 / 0.918 |
| payment_shared | 71 | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| payment_redirect | 66 | **0.880** / 1.000 / 0.936 | 0.595 / 1.000 / 0.746 |
| **macro F1, link relations** | | **0.965** | 0.916 |

- Top features by gain: doc_reused, same_payment, a_has_docs, min_doc_hamming, name_sim.
- The test set has no `similar_text` pairs, so that relation is untested.
- Source: `ml/results/vm/results/matcher_v1/report.md`, `metrics.json`.

## Limits
- **Synthetic only.** The generator decides what fraud looks like, so real fraudsters may behave differently. Re-train once verifiers have labelled real linked cases.
- Perceptual hashing catches re-uploaded or re-compressed copies of the same document (reused copies ≤ 8 bits apart, different documents on the same template ≥ 56; threshold 24). It does not catch a document that was re-typed or edited and re-photographed.
- Shared payment numbers can be innocent: family members, a hospital's bKash account, a volunteer collecting for several patients. The output says "linked", not "fraud".
