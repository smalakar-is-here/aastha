"""Training blocks: the most confident errors of each block (possible label faults)."""
import sys, os
from collections import Counter
from multiprocessing import Pool
sys.argv = sys.argv[:3]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import explore2 as E, numpy as np
if __name__ == "__main__":
    with Pool(4) as p: T = p.map(E.table, range(5))
    for k in range(5):
        rows = []
        for key, g, c, X in T[k]:
            s = X[:, :3].mean(1); p = np.exp(s - E.lse(s)); i = int(s.argmax()); own = [c[int(X[:, j].argmax())] for j in range(3)]
            rows.append((p[i], key, g, c[i], len(set(own)) == 1))
        una = [r for r in rows if r[4]]
        bad = sorted([r for r in una if r[2] != r[3]], reverse=True)
        print("block", k, "all three agree:", len(una), "wrong:", len(bad), "| most frequent (label -> read):", Counter((r[2], r[3]) for r in bad).most_common(14))
        print("   top:", [(r[1][6:], r[2], r[3], round(float(r[0]), 2)) for r in bad[:14]])
