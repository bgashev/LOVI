import sys, os, numpy as np
from gen import *
N = 24000
def ring(mode):
    f = lambda n, t, s: np.lib.format.open_memmap(f"/tmp/{n}.npy", mode, t, s) if mode == "w+" else np.lib.format.open_memmap(f"/tmp/{n}.npy", mode)
    return f("x", np.uint8, (N, H, W, 3)), f("p", np.float32, (N, 4, 2)), f("s", np.uint8, (N,)), f("m", np.uint8, (N, H // 4, W // 4))
if __name__ == "__main__":
    k, of = int(sys.argv[1]), int(sys.argv[2]); g = Maker(100 + k + (int(sys.argv[3]) if len(sys.argv) > 3 else 0)); X, P, S, M = ring("r+"); i = int(sys.argv[3]) if len(sys.argv) > 3 else k; end = int(sys.argv[4]) if len(sys.argv) > 4 else 1 << 60
    while i < end:
        x, p, s, m = g.one(); X[i % N], P[i % N], M[i % N] = x, p, m; S[i % N] = s; i += of
        if (i // of) % 100 == 0: open(f"/tmp/n{k}", "w").write(str(i))
