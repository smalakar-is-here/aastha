# Model card: Bangla named-entity recogniser (`banglabert-ner-v1`)

## What it does
It tags people (PER), organisations (ORG) and places (LOC) in Bangla text. Extraction uses it as a **fallback**: when the rules find no patient name or no hospital, the first non-pronoun PER becomes the name. The first ORG that contains a hospital keyword becomes the hospital, and is mapped to the national gazetteer when possible. Code: `nlp/ner.py`. Turn it off with `AASTHA_NER=0`.

## Model
- Base: `csebuetnlp/banglabert` (ELECTRA discriminator). Check its licence on the Hugging Face page before commercial use.
- Head: token classification, labels `O, B/I-PER, B/I-ORG, B/I-LOC`.
- Inference: regex word split, chunks of 160 words, max 192 subword tokens.
- Weights: `ml/models/ner_banglabert/`.

## Training data
- **B-NER** (Kaggle `mdzahidulhaquealvi/b-ner`, `ner_sentences.csv`): de-duplicated, then seeded 80/10/10 split (16,590 / 2,074 / 2,074 sentences). 0 test sentences appear in train.
- **BLUGE** (Kaggle `nahidhub/bluge-bengali-named-entity-recognition-ner`): official splits (11,580 / 1,447 / 1,449). Its OBJ tag is dropped. 17 test sentences appear verbatim in train.
- Both sets train one model together.

## Training setup
- 5 epochs, batch 16, lr 3e-5, seed 0. Best epoch by validation micro-F1 (0.80). 19 min on the H200 slice.
- Metric: strict IOB2 entity-span F1, with the same function for every set.
- Code: `ml/experiments/kaggle/ner-banglabert/run.py`.

## Results (test)
| set | micro P / R / F1 | PER F1 | ORG F1 | LOC F1 |
|---|---|---|---|---|
| B-NER (2,074 sent.) | 0.849 / 0.868 / **0.858** | 0.875 | 0.764 | 0.892 |
| BLUGE (1,449 sent.) | 0.788 / 0.719 / **0.752** | 0.753 | 0.713 | 0.779 |

- Source: `ml/results/ner/ner_banglabert_full/ner_banglabert.json`.
- End-to-end, turning NER on left the synthetic pipeline evaluation unchanged (eval_v6 = eval_v5), because the rules already cover the synthetic templates. Its value is on free-form real appeals, which are not measured yet.

## Limits
- ORG is the weakest type (F1 0.71–0.76), and hospitals are ORGs. That is why rules and the gazetteer run first.
- BLUGE tags pronouns as PER, so the service skips pronouns and kinship words (ভাই, মা …) when picking a name.
- Trained on news-style Bangla. Banglish (romanised Bangla) and social-media spelling will score lower.
