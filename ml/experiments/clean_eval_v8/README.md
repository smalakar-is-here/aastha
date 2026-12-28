# Benchmark of paper version 8, first round

Same models, settings, selection rule and measures as `../clean_eval_v7`. New are the corrected comparison of names in the
service and real names with their real spellings (`make_name_pool.py`, held-back half of `../names_v8`).

The ten test blocks (17001-17010) were opened once. The result showed that honest Bangla appeals were flagged more often
than honest appeals in Latin letters. The causes were corrected and a second round was run on new blocks: `../clean_eval_v8b`.
The paper reports both rounds. The second one is the main result.

| File | Purpose |
|---|---|
| `make_name_pool.py`, `name_pool.json` | names and spellings for the generator |
| `synth_v8.py`, `build_block.py` | generator; one block of 1,000 campaigns read by the service |
| `twin_test.py` | shows that faults cannot be told from honest campaigns with the same facts |
| `dry_run.py` | whole evaluation on development blocks, to find mistakes in the code |
| `risk_eval3.py` | `select` (training and validation blocks), `final` (test blocks, once) |
| `name_warnings.py`, `script_gap.py`, `illness_cases.py` | search for the causes, development blocks only |
| `kaggle_cpu/` | runs a job list on a Kaggle CPU kernel |
| `frozen_sha256.txt` | checksums taken before the test |

Results: `ml/results/clean_eval_v8/`.
