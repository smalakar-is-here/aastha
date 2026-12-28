# Benchmark of paper version 8, second round

Written on 26 December 2026, before the selection and before the new test blocks were opened by any model.

## Why there is a second round
The first round (`../clean_eval_v8`, test blocks 17001–17010, opened once) showed that honest appeals in Bangla were flagged
more often than honest appeals in Latin letters: 5.85% against 4.23%, difference 1.64 points (95% interval 0.90 to 2.38).
Development blocks 19301–19306, which belong to no training, validation or test set, showed two causes:

1. The service read illness words inside the name of a hospital as the illness of the patient. Warnings about the illness
   although the wording was unchanged: 26 of 1,579 honest Bangla appeals, 9 of 1,898 honest appeals in Latin letters.
2. The scorer received the difference of two names also below the threshold of a warning. Bangla spellings of an English
   name differ a little more, so honest Bangla appeals got a little more weight.

Both were corrected. On the same development blocks the first cause is gone (0 of 1,579 and 0 of 1,898), and appeals with
another illness on the papers are still found (147 of 166 and 195 of 214; before 146 and 193).

## What is fixed before the test
- Training and validation blocks, models, settings to choose from, selection rule and measures are those of the first round.
- Primary measure: recall at 5% false alarms on honest appeals, per test block.
- Scorer: the simplest monotone scorer within one standard error of the best validation recall.
- Ten new test blocks (20001–20010) and 21 new shift blocks. They are scored once. The first round's test blocks are not used.
- Twelve planned comparisons with Holm's correction, in `risk_eval4.py`. One of them is the difference of the false alarms
  between Bangla and Latin letters.
- The result is reported whatever it is. The first round is reported next to it.

## Files
| File | Purpose |
|---|---|
| `build_block_b.py` | one block of 1,000 campaigns, read by one of three versions of the service |
| `illness_warnings.py` | illness warnings by script and version (development blocks) |
| `dry_run_b.py` | the whole evaluation on development blocks, to find mistakes in the code |
| `risk_eval4.py` | `select` (training and validation blocks) and `final` (test blocks, once) |
| `push.sh`, `jobs/` | sends one job list to a Kaggle CPU kernel |
| `frozen_sha256.txt` | checksums of everything that can change a number, taken before `select` |

Order of the runs: `blocks_dev`, `blocks_a`–`blocks_d`, `dry`, freeze, `select`, `final`.
