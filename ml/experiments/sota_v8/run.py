"""Kaggle kernel: one training job after the other on each GPU (or on the processors if there is no GPU).

A kernel can wait for hours in the queue. It therefore takes the newest scripts and its list of jobs from the small private
dataset hw8-code of the same account when it starts (update.sh); what push.sh put into this file is only the fallback.
jobs.json: {kernel name: [[command lines for GPU 0], [command lines for GPU 1]]}
"""
import glob
import json
import os
import subprocess
import sys
import time

USER, NAME, FILES, JOBS, PIP = "", "", {}, [], ""
W, OUT, T0 = "/tmp/work", "/kaggle/working", time.time()


def newest():
    import kagglehub
    d = kagglehub.dataset_download(f"{USER}/hw8-code")
    return {k: json.load(open(glob.glob(f"{d}/**/{k}.json", recursive=True)[0], encoding="utf-8")) for k in ("files", "jobs")}


if __name__ == "__main__":
    try:  # works only for accounts whose kernels already use that dataset; Kaggle attaches nothing new to a running batch kernel
        n = newest()
        FILES, j = n["files"], n["jobs"].get(NAME)
        JOBS, PIP = (j["jobs"], j.get("pip", PIP)) if j else (JOBS, PIP)
        print("scripts from the dataset, made", n["files"].get("made"), "| own list of jobs:", bool(j), flush=True)
    except Exception as e:
        print("scripts of this kernel are used:", repr(e)[:300], flush=True)
    FILES.pop("made", None)
    print(json.dumps(JOBS, indent=1), flush=True)
    os.makedirs(W, exist_ok=True)
    for name, text in FILES.items():
        open(f"{W}/{name}", "w", encoding="utf-8", newline="\n").write(text)
    subprocess.run(f"{sys.executable} -m pip uninstall -q -y torchao", shell=True)  # the installed version is too old for peft and not needed
    if subprocess.call(f"{sys.executable} -m pip install -q rapidfuzz {PIP}", shell=True):  # rapidfuzz: search in the word lists
        raise SystemExit("pip failed")
    sys.path.insert(0, W)
    import common
    gpus = len(glob.glob("/dev/nvidia[0-9]"))
    env = {**os.environ, "RX_DIR": common.fetch_rx(f"{W}/rx"), "MED_CSV": glob.glob("/kaggle/input/**/medicine.csv", recursive=True)[0],
           "DHP_DIR": os.path.dirname(os.path.dirname(glob.glob("/kaggle/input/**/training_labels.csv", recursive=True)[0])),
           "COPIES": f"{W}/copies.json", "FONT_DIR": f"{W}/fonts", "CACHE_DIR": f"{W}/cache", "HF_HOME": f"{W}/hf",
           "OMP_NUM_THREADS": "1" if gpus else str(os.cpu_count()), "USE_HUB_KERNELS": "NO", "TOKENIZERS_PARALLELISM": "false",
           "T_END": str(T0 + 11.3 * 3600)}  # a session may last 12 hours
    print("fonts", len(common.fetch_fonts(env["FONT_DIR"])), "GPUs", gpus, flush=True)
    os.environ["CUDA_VISIBLE_DEVICES"] = ""  # the launcher itself needs no GPU
    import gpu_data
    print(subprocess.run("lscpu | grep -E 'Model name|^CPU\\(s\\)'; free -g | sed -n 2p; pip list 2>/dev/null | grep -i -E '^(torch|transformers|timm|peft|accelerate) '", shell=True, capture_output=True, text=True).stdout, flush=True)
    if any("train_vlm" in c or "train_trocr" in c for q in JOBS for c in q):  # drawn once for all jobs
        print("synthetic", len(gpu_data.synthetic(24000, *common.medicines(env["MED_CSV"]), [], env["FONT_DIR"], env["CACHE_DIR"])), flush=True)
    # a failed job does not stop the next one
    ps = [subprocess.Popen(" ; ".join(f"{sys.executable} -u {c} --out {OUT} || echo FAILED: '{c}'" for c in cmds), shell=True, cwd=W, env={**env, "CUDA_VISIBLE_DEVICES": str(i) if gpus else ""}) for i, cmds in enumerate(JOBS)]
    [p.wait() for p in ps]
    print("finished", sorted(os.path.basename(p) for p in glob.glob(f"{OUT}/*.jsonl")), flush=True)
