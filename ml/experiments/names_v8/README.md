# Comparison of person names, tested on real name pairs

English and Bangla labels of people in Wikidata (`wd_names.csv`, CC0). A hash of the item number splits the people into two
halves. The first half (3,616 usable pairs) was used to correct the comparison, the second half (3,786) was scored once.

| Held-back half, share of pairs | earlier | corrected |
|---|---|---|
| Same person, 0.75 or more (no contradiction) | 95.9% | 99.1% |
| Same person, 0.80 or more (treated as the same) | 93.8% | 98.0% |
| Same family name, 0.80 or more | 5.7% | 5.1% |
| Same first name, 0.80 or more | 10.8% | 11.1% |
| Any other person, 0.80 or more | 0.08% | 0.11% |

The numbers are in `test.json` (`tune.json` for the first half, `grid.json` for the settings that were tried).
`names_old.py` is the comparison before the correction and `names_new.py` the corrected one, as in `ml/src/aastha_ml/common/names.py`.

    python names_eval.py wd_names.csv tune|test out.json
