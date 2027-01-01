"""Значки и фигуры установщика: из SVG-путей программы в art.h. Запуск: python installer/half/bake.py"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtGui import QTransform  # noqa: E402

from lovi.hotkey import art  # noqa: E402

FIGURES = [("down", "M12 4v11M6.5 10l5.5 5.5 5.5-5.5M5 20h14"),
           ("image", "M7 4.5h10a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-9a3 3 0 0 1 3-3zM10.8 9.5a1.8 1.8 0 1 0-3.6 0a1.8 1.8 0 0 0 3.6 0M4.5 17.5l4.5-4.5 3.5 3.5 3-3 4 4"),
           ("mic", "M12 3a3.5 3.5 0 0 0-3.5 3.5V11a3.5 3.5 0 0 0 7 0V6.5a3.5 3.5 0 0 0-3.5-3.5M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5v3.5"),
           ("music", "M9 17.5V6l10-2.2v11.7M9 9.2l10-2.2M9 17.5a2.7 2.7 0 1 0-5.4 0a2.7 2.7 0 0 0 5.4 0M19 15.5a2.7 2.7 0 1 0-5.4 0a2.7 2.7 0 0 0 5.4 0"),
           ("scissors", "M9 7a2.6 2.6 0 1 0-5.2 0a2.6 2.6 0 0 0 5.2 0M9 17a2.6 2.6 0 1 0-5.2 0a2.6 2.6 0 0 0 5.2 0M8.5 8.7L20 17M8.5 15.3L20 7"),
           ("key", "M5.5 6h13a2.5 2.5 0 0 1 2.5 2.5v7a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 15.5v-7A2.5 2.5 0 0 1 5.5 6zM8 14.5h8M7 10h.4M11.8 10h.4M16.6 10h.4"),
           ("done", "M12 3a9 9 0 1 0 0 18a9 9 0 0 0 0-18M7.5 12.3l3.2 3.2 6-6.5"),
           ("find", art.PATHS["find"]), ("broom", art.PATHS["broom"]), ("text", art.PATHS["text"]), ("wavy", art.PATHS["wavy"])]
SIGNS = {"dir": art.PATHS["dir"], "pc": art.PATHS["pc"], "ai": art.PATHS["ai"], "ok": art.PATHS["ok"], "x": art.PATHS["x"], "min": "M6 12h12", "play": art.PATHS["play"],
         "plus": art.PATHS["plus"], "get": art.PATHS["down"], "back": "M14.5 5.5L8 12l6.5 6.5", "again": art.PATHS["again"],
         "tune": "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.5v5M9 14.5v5", "bars": "M4 10v4M8 6v12M12 3v18M16 8v8M20 10.5v3"}
MANY = 900


def points(svg):
    """Точки через равный шаг вдоль линии и по две рядом с ней: (x, y, цвет)."""
    path, zoom = art.trace(svg), 40.0
    parts = [[(p.x() / zoom, p.y() / zoom) for p in polygon] for polygon in path.toSubpathPolygons(QTransform.fromScale(zoom, zoom))]
    edges = [(a, b, math.dist(a, b)) for part in parts for a, b in zip(part, part[1:]) if a != b]
    total, out, count = sum(e[2] for e in edges), [], MANY // 3
    at, done = 0, 0.0
    for i in range(count):
        s = total * (i + .5) / count
        while done + edges[at][2] < s and at < len(edges) - 1:
            done += edges[at][2]
            at += 1
        a, b, size = edges[at]
        k, dx, dy = (s - done) / size, (b[0] - a[0]) / size, (b[1] - a[1]) / size
        x, y = a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
        for side in (-1, 0, 1):
            out.append(((x - 12 - dy * side * .34) / 9.2, (y - 12 + dx * side * .34) / 9.2, int(math.floor(s / 1.15 + side * .33)) % 3))
    return out


def strokes(svg):
    path, out, n = art.trace(svg), [], 0
    while n < path.elementCount():
        e = path.elementAt(n)
        if e.isCurveTo():
            c, d = path.elementAt(n + 1), path.elementAt(n + 2)
            out += [2, e.x, e.y, c.x, c.y, d.x, d.y]
            n += 3
            continue
        out += [0 if e.isMoveTo() else 1, e.x, e.y]
        n += 1
    return out


if __name__ == "__main__":
    lines = ["// Сделано bake.py, руками не править", f"const int MANY = {MANY};"]
    drawn = {**{name: svg for name, svg in FIGURES}, **SIGNS}
    for name, svg in drawn.items():
        body = strokes(svg)
        lines.append(f"const float S_{name}[] = {{{','.join(f'{v:.2f}f' if n else f'{v:.2f}f' for n, v in enumerate(body))}, -1}};")
    lines.append(f"const float* const FIG_SIGN[] = {{{', '.join('S_' + n for n, _ in FIGURES)}}};")
    lines.append(f"const short FIG[{len(FIGURES)}][{MANY * 3}] = {{")
    for _, svg in FIGURES:
        lines.append("{" + ",".join(f"{round(x * 10000)},{round(y * 10000)},{c}" for x, y, c in points(svg)) + "},")
    lines.append("};")
    with open(os.path.join(HERE, "art.h"), "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines) + "\n")
