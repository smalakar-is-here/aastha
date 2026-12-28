"""Run both steps of risk_eval4.py on the development blocks, only to see that the code works. The numbers mean nothing.

  python dry_run_b.py BLOCKS_DIR WORK_DIR
"""
import argparse
import glob
import os
import shutil
import sys

import risk_eval4 as E

if __name__ == "__main__":  # the twin test starts new processes, which import this file
    src, d = sys.argv[1], sys.argv[2]
    os.makedirs(f"{d}/blocks", exist_ok=True)
    for p in glob.glob(f"{src}/block_1930*.pkl"):
        shutil.copy(p, f"{d}/blocks/")
    for tag in ("p05", "p10", "p20", "n00", "n05", "n20", "r00"):
        for k in (1, 2, 3):
            shutil.copy(f"{src}/block_1930{k}.pkl", f"{d}/blocks/block_21{k}_{tag}.pkl")
    E.MATCH_TR, E.MATCH_VA, E.RISK_TR, E.RISK_VA, E.TEST = [19301], [19302], [19303, 19304, 19305, 19306], [19301, 19302], [19303, 19304, 19305]
    E.select(argparse.Namespace(dir=d))
    E.final(argparse.Namespace(dir=d))
