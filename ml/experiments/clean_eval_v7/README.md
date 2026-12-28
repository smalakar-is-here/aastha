# Clean evaluation for the main paper, version 7

This folder holds every script behind the numbers in `research/papers/main_paper/v7_source`. Results are in
`ml/results/clean_eval_v7`, Kaggle outputs in `ml/results/kaggle/{rx-reader-v7,ocr-pages-v7,blocks-v7b,ocr-pages-v7b}`.
Nothing here changes the service in `ml/src` or its models.

Rule of the evaluation: a `select` step sees tuning data only and writes all settings, the planned comparisons and its own
checksum to a protocol file. A `final` step then scores the test data once and refuses to run a second time.

## Parts

| Part | Scripts | Results | Status |
|---|---|---|---|
| Correction rule for handwritten words | `trocr_infer.py`, `kaggle_reader/`, `gate_eval.py`, `gate_sensitivity.py` | `gate_protocol.json`, `gate_test.json`, `gate_sensitivity.json` | one run, final |
| Amounts on printed bills | `bill_eval.py`, `bill_steps.py` | `bills_summary.json`, `bill_steps.json` | one run, final |
| Links and risk scorers, first run | `synth_v7.py`, `build_block.py --gen synth_v7`, `risk_eval.py`, `risk_ocr.py --protocol risk_eval` | `first_run/` | **superseded**, kept for the record |
| Links and risk scorers, second run | `synth_v7b.py`, `service_fixes.py`, `build_block.py`, `twin_test.py`, `risk_eval2.py`, `risk_ocr.py` | `risk_protocol.json`, `risk_test.json`, `risk_ocr.json`, `page_cer.json` | used in the paper |
| Larger twin test, between `select` and `final` | `twin_large.py` | `twin_large.json` | 60 blocks without page images |
| Descriptions after the test (frozen models, nothing tuned) | `link_details.py`, `describe_test.py`, `shift_counts.py` | `link_details.json`, `test_description.json`, `shift_counts.json` | not planned beforehand; the paper says so where it matters |
| Example in the paper (Fig. 2) | `example_figure.py` | `example/` | first campaign of seed 77 with an English appeal and stolen documents with a new name |
| Computing time | `latency.py` | `latency.json` | word and page times were measured in the first run (`first_run/latency.json`) |

Logs of the second run are in `ml/results/clean_eval_v7/logs`. The trained link classifier and scorers of the paper are in
`ml/checkpoints/clean_eval_v7/risk_models.pkl` (SHA-256 `cacd069e...22b82`). The 41 blocks (features, no images) are in
`ml/results/kaggle/blocks-v7b/*/blocks_*.tar.xz`.

## Why links and risk scorers were run twice

`synth_v7.py` removed two give-away warnings of the old generator (`ml/src/aastha_ml/synth/generator.py`). After the complete
first run, an example campaign showed that this new generator had left two traces of its own:

1. A campaign with stolen documents asked for exactly the amount of the campaign it had stolen from. The link classifier
   found 651 of these 802 pairs, but only 179 when the amounts were changed (`amount_trace.py`, `first_run/amount_trace.json`).
2. An honest family that appealed again always wrote a new text with a new amount, a re-post by somebody else did not. The
   *twin test* (`twin_test.py`) told them apart with AUROC 0.92 (`first_run/twin_test.json`).

`synth_v7b.py` draws a fault and an honest campaign with the same facts by the same functions. It was checked on development
seeds (9201-9206, 9301-9306, 9399), then frozen. The whole protocol was repeated with new seeds. Two more things changed
before the freeze, both on development seeds:

- The papers show the official name, and every appeal writes the name in its own way (35%). Before, all appeals of a patient
  used one spelling, so two of the four relations were trivial.
- `service_fixes.py`: the service read "Md. Habib Ali" as "Md" in posts with Latin letters. The corrected rule is used in the
  second run only and **is not yet in `ml/src`** (third entry of `_NAME_PATTERNS` in `document_ai/extract.py`).

## Seeds (independent registries of 1,000 campaigns)

| Use | First run | Second run |
|---|---|---|
| link classifier: training / validation | 1001-1003 / 1101 | 5001-5003 / 5101 |
| risk scorers: training / validation | 1201-1204 / 2001-2002 | 5201-5204 / 6001-6002 |
| test | 3001-3010 | 7001-7010 |
| shifts: 5, 10, 20% faulty | 41xx1-3 | 81xx1-3 |
| shifts: irregularities x 0, 0.5, 2 | 42xx1-3 | 82xx1-3 |
| shift: copies photographed again | - | 83001-83003 |
| test with OCR text | first 500 campaigns of 3001 | first 500 campaigns of 7001 |
| larger twin test | - | 9501-9560 |
| example / timing | - | 77 / 9599 |

## Order of steps, second run

1. Blocks: `jobs_step2.sh` on the CPU VM, or the same jobs on Kaggle (`kaggle_blocks/`; used on 2026-12-26 because the VM was
   busy). Block 5001 was built on both machines and is identical bit for bit. **Pillow must have raqm and fribidi** (on the VM:
   `export LD_LIBRARY_PATH=/work/pkgs/lib`); without them the page images and their hashes differ. `check_markers.py` lists how
   often each warning is raised per fault (`markers.txt`).
2. `python risk_eval2.py select --dir results2`, then `python risk_eval2.py final --dir results2` (once).
3. Pages of the first 500 campaigns of block 7001: `kaggle_ocr/` draws them with `pages.py --bills 0 --seed 7001 --n 500` and
   reads them with the production OCR function (MD5 of all 916 pages compared with the VM: equal). Then `build_block.py --seed 7001 --n 500` with and without `--ocr`,
   `page_cer.py`, `risk_ocr.py` (once).
4. `link_details.py`, `describe_test.py`, `shift_counts.py`, `latency.py`.
5. `research/papers/main_paper/v7_source/figures.py` and `make_numbers.py` turn the result files into figures, tables and numbers.

`run_uiu.sh` starts a command in the `aastha-ml` container on the CPU VM. All seeds, library versions and settings are in
the result files.

## Things to know when reading the results

- **The nominal share of faulty campaigns is not the realized one.** Every campaign is drawn as faulty with a probability. In the
  "5%" setting 176 of 3,000 campaigns are faulty (5.9%), in the others 10.7%, 20.1% and 39.9%. The paper reports counts.
- The twin test on the tuning blocks gave p = 0.04 for one of five pairs (moved hospital). Before the test data were scored, the
  test was repeated on 60,000 new campaigns: AUROC 0.53, explained by campaigns with one page. With two pages it is 0.51.
- `development/` holds the check of the generator on seeds 9301-9306. These blocks were built before the rule for names was corrected.
- The service has a sixth relation, nearly identical texts. It does not occur in the benchmark. The hand-written rules report it
  for 152 of 750,225 test pairs; all of them are unrelated, and they count as "no relation", which favors the rules.

## Corrections to texts in frozen scripts

`gate_eval.py` was not edited after it was frozen, because its checksum is part of the protocol file. Its header says that the
reader had seen nearly all validation words. That is wrong: 81.8% of the validation words occur in the training labels, against
60.7% of the test words. See the header of `gate_sensitivity.py`.
