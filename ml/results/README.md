# Results

| Folder | Content | Code |
|---|---|---|
| `clean_eval_v7/` | Handwriting, printed bills, running time; risk scores of the first corrected benchmark | `../experiments/clean_eval_v7/` |
| `clean_eval_v8/`, `clean_eval_v8b/` | Links and risk scores on generated campaigns. **`v8b` is the valid final round** | `../experiments/clean_eval_v8/`, `clean_eval_v8b/` |
| `sota_v8/` | Larger models on the public datasets DHP-BD and RxHandBD | `../experiments/sota_v8/` |
| `vsca_v9/` | Accepting handwritten words when the vocabulary changes | `../experiments/vsca_v9/` |
| `handwriting/`, `ner/` | Training of the models in the service | `../experiments/kaggle/` |
| `sota_1000r/`, `vm/`, `eval/` and others | Older results. Partly withdrawn: `../../docs/CORRECTIONS_2026-12-26.md` | |

All campaigns are generated; no file contains data of real patients or appeals.

Not in this repository: the public datasets themselves, readings of single images, model weights of the experiments, and the list of names taken from
Wikidata (`../experiments/clean_eval_v8/make_name_pool.py` makes it again).
