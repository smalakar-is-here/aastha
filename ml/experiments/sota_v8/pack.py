"""The scripts that a kernel needs, as {name: text}."""
import glob
import os
import time


def files(here):
    skip = ("run.py", "pack.py", "fuse.py", "duplicates.py", "copies.py")
    f = {os.path.basename(p): open(p, encoding="utf-8").read() for p in glob.glob(f"{here}/*.py") + [f"{here}/copies.json"] if os.path.basename(p) not in skip}
    return {"made": time.strftime("%Y-%m-%d %H:%M"), **f}


if __name__ == "__main__":
    import json
    import sys
    here, out = os.path.dirname(os.path.abspath(__file__)), sys.argv[1]
    json.dump(files(here), open(f"{out}/files.json", "w", encoding="utf-8"))
    json.dump(json.load(open(f"{here}/jobs.json", encoding="utf-8")), open(f"{out}/jobs.json", "w", encoding="utf-8"))
