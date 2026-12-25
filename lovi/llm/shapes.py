"""Рой складывается в то, что человек приложил: волну, кадр, лист. Видно ещё до ответа, понял ли
LOVI, что ему дали. Формы — функции для swarm.SHAPES: (искра, всего, время) → x, y, z."""
import functools
import math
import os
import re

PI = math.pi
LINK = re.compile(r"https?://\S+|\bwww\.\S+", re.I)


def _arc(x, y, r, start, end, steps=14):
    return [(x + math.cos(start + (end - start) * i / steps) * r,
             y + math.sin(start + (end - start) * i / steps) * r) for i in range(steps + 1)]


def _box(x, y, w, h, r):
    return [*_arc(x + w - r, y + r, r, -PI / 2, 0), *_arc(x + w - r, y + h - r, r, 0, PI / 2),
            *_arc(x + r, y + h - r, r, PI / 2, PI), *_arc(x + r, y + r, r, PI, PI * 1.5), (x + w - r, y)]


def _sound():
    return [[(-1.45 + i * 2.9 / 28, s * (.1 + .72 * abs(math.sin(i * .83) * math.cos(i * .31))
                                         * math.sin((i + .5) / 29 * PI))) for s in (-1, 1)] for i in range(29)]


def _video():
    return [_box(-1.25, -.78, 2.5, 1.56, .24), _box(-1.15, -.68, 2.3, 1.36, .18),
            [(-.26, -.36), (.4, 0), (-.26, .36), (-.26, -.36)], [(-.18, -.22), (.22, 0), (-.18, .22), (-.18, -.22)]]


def _photo():
    return [_box(-1.12, -.86, 2.24, 1.72, .28), _arc(-.5, -.36, .2, 0, 2 * PI), _arc(-.5, -.36, .1, 0, 2 * PI),
            [(-1.05, .56), (-.42, 0), (.02, .42), (.42, -.1), (1.05, .52)],
            [(-.9, .7), (-.42, .24), (.02, .64), (.42, .14), (.94, .7)]]


def _sheet():
    return [[(.3, -1), (-.72, -1), (-.72, 1), (.72, 1), (.72, -.58), (.3, -1), (.3, -.58), (.72, -.58)],
            [(-.42, -.56), (-.02, -.56)], *[[(-.42, y), (.08 if y > .5 else .42, y)] for y in (-.2, .06, .32, .58)]]


def _table():
    return [_box(-1.05, -.8, 2.1, 1.6, .2), *[[(-1.05, y), (1.05, y)] for y in (-.4, 0, .4)],
            *[[(x, -.8), (x, .8)] for x in (-.45, .3)]]


def _zip():
    return [_box(-.95, -.8, 1.9, 1.6, .26), [(-.95, -.34), (.95, -.34)],
            *[[(-.13 if i % 2 else 0, -.74 + i * .13), (0 if i % 2 else .13, -.74 + i * .13)] for i in range(8)],
            _box(-.15, .34, .3, .3, .1)]


def _link():
    c, made = math.sqrt(.5), []
    for s in (.42, -.42):
        made.append([(x * c + y * c + s, y * c - x * c - s) for x, y in _box(-.62, -.27, 1.24, .54, .27)])
    return made


def _load():
    return [[(0, -1), (0, .5)], [(-.07, -1), (-.07, .42)], [(.07, -1), (.07, .42)],
            [(-.56, -.02), (0, .54), (.56, -.02)], [(-.56, .1), (0, .66), (.56, .1)],
            [(-.86, .98), (.86, .98)], [(-.86, .88), (.86, .88)]]


def _mic():
    return [_box(-.34, -1.05, .68, 1.26, .34), _box(-.24, -.95, .48, 1.06, .24),
            _arc(0, -.12, .68, 0, PI, 24), _arc(0, -.12, .6, 0, PI, 24),
            [(0, .56), (0, 1.02)], [(-.36, 1.04), (.36, 1.04)]]


def _note():
    made = [[(-.4, .62), (-.4, -.72), (.86, -.98), (.86, .36)], [(-.4, -.6), (.86, -.86)],
            [(-.4, -.48), (.86, -.74)]]
    for x, y in ((-.66, .66), (.6, .4)):
        made += [_arc(x, y, r, 0, 2 * PI, 20) for r in (.27, .19, .1)]
    return made


LINES = {"load": _load, "mic": _mic, "note": _note, "sound": _sound, "video": _video, "photo": _photo, "sheet": _sheet, "table": _table, "zip": _zip,
         "link": _link}


@functools.lru_cache(maxsize=32)
def _points(name, count):
    """Ровно count точек вдоль линий; соседние искры роя расходятся по всей фигуре."""
    parts, total = [], 0.0
    for line in LINES[name]():
        for a, b in zip(line, line[1:]):
            size = math.dist(a, b)
            parts.append((a, b, total, size))
            total += size
    points, k = [], 0
    for i in range(count):
        at = (i + .5) / count * total
        while k < len(parts) - 1 and at > parts[k][2] + parts[k][3]:
            k += 1
        a, b, start, size = parts[k]
        t = (at - start) / (size or 1)
        points.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    step = next(s for s in (211, 197, 101, 37, 7, 1) if math.gcd(s, count) == 1)
    return [points[i * step % count] for i in range(count)]


def shape(name):
    def place(i, count, t):
        x, y = _points(name, count)[i]
        if name == "sound":
            y *= .8 + .28 * math.sin(t * 13 + x * 3.1)
        size = .78 if name == "sound" else .88
        return x * size, y * size, .3 + .06 * math.sin(t * 5 + x * 3)
    return place


def of(files, text=""):
    """Во что сложиться: имя фигуры или "" — обычный вид."""
    from .. import convert, pdfmaker
    if files:
        ext = os.path.splitext(files[-1])[1].lower()
        for name, kinds in (("sound", convert.AUDIO_TYPES), ("video", convert.VIDEO_TYPES),
                            ("photo", (*pdfmaker.TYPES, ".svg", ".cdr", ".psd")),
                            ("table", (".xlsx", ".xls", ".csv", ".tsv")), ("zip", (".zip", ".7z", ".rar", ".tar", ".gz")),
                            ("sheet", (".pdf", ".docx", ".doc", ".txt", ".md", ".rtf", ".odt", ".html"))):
            if ext in kinds:
                return "file:" + name
        return ""
    return "file:link" if LINK.search(text or "") else ""
