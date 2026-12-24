"""Which consecutive staves share a system: a logistic model over the evidence a pair of staves gives (a group
symbol spanning them, how their bar lines line up, the gap between them), fitted on rendered pages where the
labels say which system every bar belongs to. The front end uses it when ``links.json`` exists, else its rule.

  python -m copisteria.links --pages <rendered pages> --out src/copisteria/links.json [--limit 3000]
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

FEATURES = ["braced", "edges_a", "edges_b", "hit_ab", "hit_ba", "spread", "offset", "gap", "gap_rel", "dx0", "dx1",
            "same_bars", "few_bars", "n_staves", "aligned", "tight", "hit_min", "bias"]
PATH = Path(__file__).with_name("links.json")


def pair_features(syms, a, b, gaps_median: float, n_staves: int, braced: bool) -> list[float]:
    sp = (a.sp + b.sp) / 2
    lo, hi = max(a.x0, b.x0) - sp, min(a.x1, b.x1) + sp

    def edges(st):
        return [syms[k].box[2] for k in st.bars[:-1] if not syms[k].synthetic and lo <= syms[k].box[2] <= hi]

    ea, eb = edges(a), edges(b)
    tol = 2.0 * sp
    hit_ab = hit_ba = 0.0
    spread, offset = 3.0, 3.0
    if ea and eb:
        diffs = [min(eb, key=lambda y: abs(x - y)) - x for x in ea]
        good = [d for d in diffs if abs(d) <= tol]
        hit_ab = len(good) / len(ea)
        hit_ba = sum(1 for y in eb if any(abs(x - y) <= tol for x in ea)) / len(eb)
        if good:
            med = sorted(good)[len(good) // 2]
            offset = min(3.0, abs(med) / sp)
            spread = min(3.0, max(abs(d - med) for d in good) / sp) if len(good) > 1 else 1.5
    gap = (b.y0 - a.y1) / sp
    from .front import _aligned
    return [float(braced), math.log1p(len(ea)), math.log1p(len(eb)), hit_ab, hit_ba, spread, offset,
            min(gap, 30) / 10, min(gap / max(gaps_median, 1e-3), 5), min(abs(a.x0 - b.x0) / sp, 10) / 5,
            min(abs(a.x1 - b.x1) / sp, 10) / 5, float(len(a.bars) == len(b.bars)),
            float(len(a.bars) <= 2 or len(b.bars) <= 2), math.log(n_staves), float(_aligned(syms, a, b)),
            float(spread <= 0.6), min(hit_ab, hit_ba), 1.0]


def load() -> np.ndarray | None:
    if PATH.exists():
        d = json.loads(PATH.read_text(encoding="utf-8"))
        if d.get("features") == FEATURES:
            return np.array(d["w"])
    return None


def prob(w: np.ndarray, f: list[float]) -> float:
    return 1 / (1 + math.exp(-float(np.dot(w, f))))


UNIFORM_MARGIN = 3.0       # nats a uniform staves-per-system reading may cost over the pair-by-pair one


def decode(ps: list[float]) -> list[bool]:
    """Links between consecutive staves from their probabilities: pair by pair, unless splitting the page into
    systems of one size is nearly as likely (pages keep their staves per system)."""
    free = [p >= 0.5 for p in ps]
    n = len(ps) + 1
    lp = lambda links: sum(math.log(max(1e-9, p if l else 1 - p)) for p, l in zip(ps, links))  # noqa: E731
    best, bl = free, lp(free)
    for K in range(1, n + 1):
        if n % K:
            continue
        links = [(k + 1) % K != 0 for k in range(n - 1)]
        v = lp(links)
        if v >= bl - UNIFORM_MARGIN and (best is free or v > lp(best)):
            best = links if v >= lp(free) - UNIFORM_MARGIN else best
    return best
