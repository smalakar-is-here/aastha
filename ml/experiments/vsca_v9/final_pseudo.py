"""Test words that VSCA accepted on 30 December 2026 as training labels of the final reader. No label of a test image is read.
python final_pseudo.py vsca_read.json <out.json>"""
import json, sys
if __name__ == "__main__":
    S = json.load(open(sys.argv[1]))["sets"]; q, a = S["three/readings"], S["three/forms"]["rules"]["0.9"]["VSCA"]
    assert len(q) == len(a) == 1115
    z = [[k.split("/")[1], t] for (k, t), x in zip(q.items(), a) if x]
    json.dump(z, open(sys.argv[2], "w")); print(len(z), "accepted words")
