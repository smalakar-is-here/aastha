"""Build blocks of the second run on Kaggle CPU kernels, one process per core (the CPU VM was busy with other projects).

Same code, fonts and Pillow version as on the VM; block 5001 was also built there and is compared. The NER model is not
in the package: with exact page text the rules find every name and hospital. The script checks this and stops if the
model would have been asked. Output: blocks_<part>.tar.xz with the block files, and a log.
"""
import glob
import os
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor

PART, JOBS = 0, []
W, OUT = "/tmp/work", "/tmp/blocks"
ENV = dict(CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", AASTHA_TORCH_THREADS="1",
           AASTHA_FONTS=f"{W}/fonts/dejavu", AASTHA_FONT_BN=f"{W}/fonts/extra/NotoSansBengali.ttf", AASTHA_HMAC_KEY="bench",
           AASTHA_OCR_BACKEND="none", PYTHONPATH=f"{W}/src:{W}/code", PYTHONWARNINGS="ignore")
STRICT = f"""
import runpy, sys
from aastha_ml.nlp import ner
def entities(text):
    if text and ner._BN.search(text):
        raise SystemExit("the NER model is needed for: " + text[:200])
    return []
ner.entities = entities
sys.argv = ["build_block.py"] + sys.argv[1:]
runpy.run_path("{W}/code/build_block.py", run_name="__main__")
"""


def build(job):
    t = time.time()
    r = subprocess.run([sys.executable, "-c", STRICT, *job.split(), "--out", OUT], capture_output=True, text=True, cwd=f"{W}/code")
    print(f"[{r.returncode}] {job} {time.time() - t:.0f}s {(r.stdout.strip().splitlines() or [''])[-1]} {r.stderr.strip()[-600:] if r.returncode else ''}", flush=True)
    return r.returncode


if __name__ == "__main__":
    os.environ.update(ENV)
    os.makedirs(W, exist_ok=True)
    tarfile.open(glob.glob("/kaggle/input/**/pack.bin", recursive=True)[0]).extractall(W, filter="data")
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow==13.0.0", "rapidfuzz", "pydantic", "networkx", "imagehash"], check=True)
    # without this library Pillow places the letters differently, and the pages are not those of the VM
    subprocess.run("ldconfig -p | grep -q libfribidi || (apt-get update -qq && apt-get install -y -qq libfribidi0)", shell=True, check=True)
    subprocess.run([sys.executable, "-c", "from PIL import features as f; assert f.check('raqm') and f.check('fribidi'); print('text layout: raqm')"], check=True)
    subprocess.run([sys.executable, "-c", "import numpy,scipy,PIL,imagehash,rapidfuzz;print(numpy.__version__,scipy.__version__,PIL.__version__,imagehash.__version__,rapidfuzz.__version__)"], check=True)
    os.makedirs(OUT, exist_ok=True)
    with ThreadPoolExecutor(os.cpu_count()) as ex:
        bad = sum(c != 0 for c in ex.map(build, JOBS))
    with tarfile.open(f"/kaggle/working/blocks_{PART}.tar.xz", "w:xz", preset=3) as t:
        for p in sorted(glob.glob(f"{OUT}/*.pkl")):
            t.add(p, arcname=os.path.basename(p))
    print(len(glob.glob(f"{OUT}/*.pkl")), "blocks,", bad, "failed", flush=True)
    raise SystemExit(bad)
