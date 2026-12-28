"""Draw the test pages and read them with the unchanged production OCR function on Kaggle CPU kernels.

The link from the CPU VM is too slow to copy the pages, so they are drawn again here with the same code, fonts and
seeds (../pages.py). The checksum of every page goes into md5_<shard>.json (and is compared with pages.md5 if the package
contains the list of the VM). Each kernel reads one share of the pages, one single-threaded process per core. Nothing is trained or
scored here. Output: texts_<shard>.json = {page name: [text, confidence, seconds]}. The package names the pages to draw
in draw.txt (arguments of pages.py).
"""
import glob
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ProcessPoolExecutor

SHARD, SHARDS, LIMIT = 0, 1, 0
W = "/tmp/work"
ENV = dict(CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", AASTHA_TORCH_THREADS="1",
           AASTHA_FONTS=f"{W}/fonts/dejavu", AASTHA_FONT_BN=f"{W}/fonts/extra/NotoSansBengali.ttf", AASTHA_HMAC_KEY="bench",
           AASTHA_OCR_BACKEND="easyocr", PYTHONPATH=f"{W}/src:{W}/code")


def read(path):
    from PIL import Image

    from aastha_ml.document_ai.ocr import ocr_image

    t = time.time()
    text, conf = ocr_image(Image.open(path), backend="easyocr")
    return os.path.splitext(os.path.basename(path))[0], [text, conf, time.time() - t]


def sh(*cmd):
    print("+", " ".join(cmd)[:150], flush=True)
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    t0 = time.time()
    os.environ.update(ENV)
    os.makedirs(W, exist_ok=True)
    found = glob.glob("/kaggle/input/**/pack.bin", recursive=True)
    tarfile.open(found[0]).extractall(W, filter="data")
    sys.path[:0] = [f"{W}/src", f"{W}/code"]  # only now: Python remembers folders that did not exist
    subprocess.run("ldconfig -p | grep -q libfribidi || (apt-get update -qq && apt-get install -y -qq libfribidi0)", shell=True)
    sh(sys.executable, "-m", "pip", "install", "-q", "easyocr==1.7.2", "pillow==13.0.0", "rapidfuzz", "pydantic")
    drawing = subprocess.Popen([sys.executable, f"{W}/code/pages.py", *open(f"{W}/draw.txt").read().split(), "--out", f"{W}/pages"])
    sh(sys.executable, "-c", "import easyocr; easyocr.Reader(['bn', 'en'], gpu=False, verbose=False)")  # fetches the two model files once
    if drawing.wait():
        raise SystemExit("drawing the pages failed")
    pages = sorted(glob.glob(f"{W}/pages/*"))
    have = {os.path.basename(p): hashlib.md5(open(p, "rb").read()).hexdigest() for p in pages}
    json.dump(have, open(f"/kaggle/working/md5_{SHARD}.json", "w"))
    want = dict(reversed(ln.split()) for ln in open(f"{W}/pages.md5")) if os.path.exists(f"{W}/pages.md5") else have
    differ = [n for n in have if want.get(n) != have[n]]
    total, pages = len(pages), pages[SHARD::SHARDS]
    pages = pages[:LIMIT] if LIMIT else pages
    ver = "import easyocr,torch,cv2,numpy,PIL,json;print(json.dumps(dict(easyocr=easyocr.__version__,torch=torch.__version__,cv2=cv2.__version__,numpy=numpy.__version__,pillow=PIL.__version__)))"
    meta = json.loads(subprocess.run([sys.executable, "-c", ver], capture_output=True, text=True, check=True).stdout.splitlines()[-1])
    meta.update(cores=os.cpu_count(), pages_total=total, pages_expected=len(want), pages_here=len(pages), pages_that_differ=len(differ), examples=differ[:5])
    json.dump(meta, open(f"/kaggle/working/meta_{SHARD}.json", "w"))
    print(meta, f"ready after {time.time() - t0:.0f}s", flush=True)
    if total != len(want):
        raise SystemExit("page count differs from the VM")
    out, t0 = {}, time.time()
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        for k, (name, r) in enumerate(ex.map(read, pages), 1):
            out[name] = r
            if k % 20 == 0 or k == len(pages):
                json.dump(out, open(f"/kaggle/working/texts_{SHARD}.json", "w", encoding="utf-8"), ensure_ascii=False)
                print(f"{k}/{len(pages)} after {time.time() - t0:.0f}s, {sum(v[2] for v in out.values()) / k:.1f}s/page", flush=True)
