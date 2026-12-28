"""Kaggle GPU kernel (two T4): starts one job.py process per GPU. push.sh fills in FILES, JOBS, EPOCHS and LIMIT."""
import glob
import io
import os
import subprocess
import sys
import urllib.request
import zipfile

FILES, JOBS, EPOCHS, LIMIT = {}, ["fold0", "fold1"], 20, 0
W, OUT = "/tmp/work", "/kaggle/working"
URL = "https://zenodo.org/api/records/18478741/files/RxHandBD.zip/content"

if __name__ == "__main__":
    os.makedirs(f"{W}/data/bd_medicines/extracted", exist_ok=True)
    for name, text in FILES.items():
        open(f"{W}/{name}", "w", encoding="utf-8").write(text)
    pip = subprocess.Popen([sys.executable, "-m", "pip", "install", "-q", "transformers==5.27.0", "rapidfuzz"])
    raw = f"{W}/raw"
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(URL, timeout=300).read())).extractall(raw)
    root = next(r for r, _, fs in os.walk(raw) if "Train_Label.csv" in fs)
    os.makedirs(f"{W}/data/rxhandbd", exist_ok=True)
    os.symlink(root, f"{W}/data/rxhandbd/extracted")
    med = [p for p in glob.glob("/kaggle/input/**/medicine.csv", recursive=True)]
    os.symlink(med[0], f"{W}/data/bd_medicines/extracted/medicine.csv")
    if pip.wait():
        raise SystemExit("pip failed")
    env = {**os.environ, "AASTHA_DATA": f"{W}/data", "USE_HUB_KERNELS": "NO", "TOKENIZERS_PARALLELISM": "false", "OMP_NUM_THREADS": "1"}
    ps = [subprocess.Popen([sys.executable, "-u", f"{W}/job.py", j, str(EPOCHS), str(LIMIT), OUT], cwd=W, env={**env, "CUDA_VISIBLE_DEVICES": str(i)}) for i, j in enumerate(JOBS)]
    if any([p.wait() for p in ps]):
        raise SystemExit("a job failed")
