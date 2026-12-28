# Corrections of published accuracy values, 26 December 2026

The accuracy values of release 0.2.0 were too high. This note lists each value, its replacement and the file that holds the evidence.

## Why the old values were wrong

1. **The campaign benchmark leaked the answer.** In the first generator, details that have nothing to do with fraud differed between honest and faulty campaigns, so a scorer could tell them apart too easily. The new generator builds honest and faulty twins that look alike on every side detail, and it adds honest cases that look suspicious.
2. **The word-list rule was tuned on the test words.** The new evaluation chooses every setting on validation words and scores the test words once.
3. **The flood simulation used the old accuracy as an input.** Its results fall with it.

## Campaign risk scorer (`MoNCE-Tri v3`, the scorer in the service)

| Value | Published | Clean evaluation |
|---|---|---|
| F1 at the cut-off 0.30 | 0.982 | 0.822 |
| False alarms at the cut-off 0.30 | 1.20% | 11.7% |
| Recall at the cut-off 0.30 | not given | 81.8% |
| AUROC | 0.984 | 0.894 |
| Brier score / calibration error | 0.0154 / 0.0041 | 0.128 / 0.100, after recalibration |
| Recall at 1% false alarms | 88.06% | 11.6% |
| Recall at 5% false alarms | not given | 38.1% |
| Honest appeals flagged, Bangla / Latin | 1.06% / 1.43% | 4.7% / 4.0% at the cut-off for 5% false alarms |
| Auto-flag recall 87.9%, automation 86.6% | published | withdrawn, not measured again |

Source: `ml/results/clean_eval_v8b/risk_test.json`, entry `shipped_formula`. Ten test blocks with 10,000 generated campaigns, 4,069 of them faulty. All campaigns are generated; no real fraud cases were available.

A scorer trained in the clean evaluation (`xgb_mono`) finds 66.8% of faulty campaigns at 5% false alarms. It is not part of the service.

## Case matcher

The published macro F1 of 0.965 came from the first benchmark. In the clean evaluation a newly trained matcher reaches 0.902 and the hand-written rules 0.821. Source: the same file, entry `matcher`.

## Handwriting reader (RxHandBD, 1,115 test words)

| Value | Published | Clean evaluation |
|---|---|---|
| Reader alone, exact / character error rate | 53.6% / 23.7% | 53.6% / 23.7% |
| `CW-ALG v3`, repeated words | 65.96% | withdrawn, no clean value |
| `CW-ALG v3`, new words | 63.88% | withdrawn, no clean value |
| `CW-ALG v3` at 80% coverage | 77.48% | withdrawn, no clean value |
| Rule chosen on validation words (not in the service) | none | 59.8% / 21.9% |

Source: `ml/results/clean_eval_v7/gate_test.json`.

## Flood simulation

"97.32% of fraud loss prevented", "BDT 515.62M saved" and the drop in waiting time from 113.55 to 0.05 hours are withdrawn until the simulation is repeated with valid accuracy.

## What was changed

- **Corrected in place:** `README.md`, `RELEASE_NOTES_v0.2.0.md`, `docs/llms.txt`, the website and dashboard, three model cards, the SRS and SDD, the health answer of the API and the table in the Gradio demo.
- **Left as written, with a notice at the top:** earlier reports, the speaker script, the defense cheat sheet, the demo runbook, the test plan and the threat model.
- **Not changed:** presentation files (`.pptx`), the packed release archives and the raw result files in `ml/results/sota_1000r/`. They still contain the old values and should not be shown or shared without this note.
