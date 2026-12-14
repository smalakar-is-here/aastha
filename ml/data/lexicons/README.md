# Project AASTHA v0.2.0 — Bangladesh Clinical Pharmacy Lexicon & CW-ALG v3 Weights

Offline-ready clinical pharmacy lexicon and handwritten OCR character-pair confusion matrix for **CW-ALG v3 (Confusion-Weighted Adaptive Lexicon Grounding)**, built for Project AASTHA v0.2.0 (UIU CSE Software Engineering Lab, Group 7 / Team Anirban).

## Files in `ml/data/lexicons/`

| File | Purpose |
| --- | --- |
| `bd_essential_medicines_v020.json` | 75 curated high-frequency Bangladesh retail pharmacy brands and essential generic entries with INN generic names, common manufacturers, therapeutic classes, dosage forms, strengths, prescription aliases, frequency tiers, and realistic handwritten OCR misreads. |
| `rx_confusion_weights.json` | Normalized `[0.0, 1.0]` character-pair, cursive ligature (`rn/m`, `cl/d`, `vv/w`, `m1/ml`), and directed OCR confusion cost matrix for CW-ALG v3 weighted edit-distance scoring. |
| `validate_lexicon.py` | Zero-dependency Python 3 validator verifying JSON schema integrity, uniqueness, `[0, 1]` weight bounds, core confusion-pair coverage, and 18 end-to-end CW-ALG v3 sample OCR lookups. |
| `README.md` | Module documentation and usage guide. |

## Clinical Coverage Highlights

The 75 entries span core Bangladesh outpatient and hospital pharmacy classes:

- **Analgesics, Antipyretics & NSAIDs**: Napa, Napa Extra, Napa Extend, Napa Rapid, Ace, Ace Plus, Renova, Tufnil, Clofenac, Rolac, Etorix, Flexi, Paracetamol (generic)
- **PPIs & Gastrointestinal**: Seclo, Sergel, Maxpro, Losectil, Pantonix, Finix, Nexum, Omidon, Motigut, Algin, Viset, Entacyd Plus, Orsaline-N
- **Antibiotics & Antimicrobials**: Azithro, Zimax, Cef-3, Ceftron, Furocef, Ciprocin, Moxaclav, Fimoxyl, Fluclox, Doxycap, Filmet, Amodis, Alben
- **Antihistamines & Respiratory**: Monas, Montair, Fexo, Histacin, Alatrol, Rupa, Deslor, Brodil, Sultolin, Tuska, Adovas
- **Cardiovascular & Antihypertensives**: Amdocal, Camlo, Osartil, Angilock, Bizoran, Cresar, Concor, Indever, Atova, Rosuva, Ecosprin, Clopid, Lasix
- **Antidiabetics**: Comet, Metfo, Diamicron, Secrin, Lina, Empa, Mixtard
- **CNS, Thyroid & Supplements**: Rivotril, Thyrox, Neuro-B, Coralcal-D, Ceevit

## Validation & Quick Usage

Run the offline validator from this directory (requires Python 3.9+, standard library only):

```bash
python3 validate_lexicon.py
```

Importing the reference CW-ALG v3 lookup in Python:

```python
import json
from pathlib import Path
from validate_lexicon import CWAlgV3Lookup

lex_dir = Path("ml/data/lexicons")
meds = json.loads((lex_dir / "bd_essential_medicines_v020.json").read_text(encoding="utf-8"))
weights = json.loads((lex_dir / "rx_confusion_weights.json").read_text(encoding="utf-8"))

matcher = CWAlgV3Lookup(meds, weights)
print(matcher.lookup("Serqe1", top_k=3))
```

## Offline & Scope Notes

- All lexicon and confusion-weight assets are self-contained UTF-8 JSON with zero external network or API dependencies.
- Substitution costs in `rx_confusion_weights.json` follow the CW-ALG v3 convention where lower values denote higher visual confusability in handwritten prescriptions (`0.0` = exact match, `1.0` = unrelated characters).
