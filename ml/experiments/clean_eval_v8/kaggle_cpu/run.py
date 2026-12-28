"""Kaggle CPU kernel: unpack the service, the fonts and earlier results, then run shell commands (up to one per core at a time).

push.sh fills in FILES (scripts of this folder and of clean_eval_v7 that are used unchanged), CMDS and PIP.
Blocks are written to /tmp/work/results/blocks and packed at the end; everything else goes to /kaggle/working.
"""
import glob
import os
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor

FILES, CMDS, PIP, WORKERS = {}, [], "", 4
W, R = "/tmp/work", "/tmp/work/results"
ENV = dict(CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", AASTHA_TORCH_THREADS="1",
           AASTHA_FONTS=f"{W}/fonts/dejavu", AASTHA_FONT_BN=f"{W}/fonts/extra/NotoSansBengali.ttf", AASTHA_HMAC_KEY="bench",
           AASTHA_OCR_BACKEND="none", PYTHONPATH=f"{W}/strict:{W}/src:{W}/code", PYTHONWARNINGS="ignore", R=R, OUT="/kaggle/working")
# With exact page text the rules find every name and hospital. Stop if the NER model (not in the package) would be asked.
STRICT = '''
import os
if os.environ.get("AASTHA_OCR_BACKEND") == "none":
    try:
        from aastha_ml.nlp import ner
    except ImportError:
        ner = None
    if ner:
        def entities(text):
            if text and ner._BN.search(text):
                raise SystemExit("the NER model is needed for: " + text[:200])
            return []
        ner.entities = entities
'''


def one(c):
    t = time.time()
    r = subprocess.run(c, shell=True, capture_output=True, text=True, cwd=f"{W}/code")
    print(f"[{r.returncode}] {c[:200]} {time.time() - t:.0f}s\n{r.stdout.strip()[-6000:]}\n{r.stderr.strip()[-1500:] if r.returncode else ''}", flush=True)
    return r.returncode


if __name__ == "__main__":
    os.environ.update(ENV)
    for d in ("code", "strict", "results/blocks"):
        os.makedirs(f"{W}/{d}", exist_ok=True)
    for p in glob.glob("/kaggle/input/**/pack.bin", recursive=True):
        tarfile.open(p).extractall(W, filter="data")
    for name, text in FILES.items():
        open(f"{W}/code/{name}", "w", encoding="utf-8", newline="\n").write(text)
    open(f"{W}/strict/sitecustomize.py", "w").write(STRICT)
    old = [p for x in ("tar.xz", "bin") for p in glob.glob(f"/kaggle/input/**/blocks_*.{x}", recursive=True)]  # .bin: from a dataset
    for p in old:
        tarfile.open(p).extractall(f"{R}/blocks", filter="data")
    before = set(os.listdir(f"{R}/blocks"))
    print(len(before), "blocks from", len(old), "earlier kernels", flush=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow==13.0.0", "rapidfuzz==4.0.1", "pydantic", "networkx", "imagehash==4.3.2", *PIP.split()], check=True)
    # without this library Pillow places the letters differently, and the pages are not those of the server
    subprocess.run("ldconfig -p | grep -q libfribidi || (apt-get update -qq && apt-get install -y -qq libfribidi0)", shell=True, check=True)
    subprocess.run([sys.executable, "-c", "from PIL import features as f; assert f.check('raqm') and f.check('fribidi'); import numpy,scipy,PIL,sklearn;print('numpy',numpy.__version__,'scipy',scipy.__version__,'pillow',PIL.__version__,'sklearn',sklearn.__version__)"], check=True)
    with ThreadPoolExecutor(WORKERS) as ex:
        bad = sum(c != 0 for c in ex.map(one, CMDS))
    new = sorted(set(os.listdir(f"{R}/blocks")) - before)
    if new:
        with tarfile.open(f"/kaggle/working/blocks_{os.environ.get('KAGGLE_KERNEL_RUN_SLUG', 'x')}.tar.xz", "w:xz", preset=3) as t:
            for n in new:
                t.add(f"{R}/blocks/{n}", arcname=n)
    print(len(new), "new blocks,", bad, "commands failed", flush=True)
    raise SystemExit(bad)
