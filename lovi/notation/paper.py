"""Лист: такты раскладываются по строкам, строки — по страницам A4.

Каждая строка — отдельный маленький документ Verovio. Правка меняет текст только своей строки,
остальные берутся готовыми: отклик не зависит от длины пьесы."""
import math
import re
from bisect import bisect_right
from collections import OrderedDict
from dataclasses import dataclass, field

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPolygonF, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from ..analysis.score import engrave
from .mei import Writer
from .model import CREDITS, Q, TAB

WIDTH, HEIGHT = 2100, 2970               # A4, десятые доли миллиметра
SIDE, TOP, HEAD, BOTTOM = 130, 130, 330, 130
SCALE = 92                               # стан около 7 мм
GAP = 36                                 # между строками, помимо их собственной высоты
INNER = WIDTH - 2 * SIDE


@dataclass
class Row:
    """Готовая строка: рисунок и где в нём что лежит. Координаты — десятые миллиметра от угла строки."""
    first: int
    last: int
    svg: bytes
    width: float
    height: float
    texts: list
    heads: dict                          # имя головки или паузы → QRectF
    bars: list                           # [(такт, QRectF)] — от верхней линейки до нижней
    space: float                         # между линейками
    open: list
    enter: list
    points: list = field(default_factory=list)       # [(тик, x)] — середины головок по времени
    renderer: object = None
    bases: dict = field(default_factory=dict)        # {(такт, стан): [(тик, ступень нижней линейки)]}
    order: tuple = (0, 1)                            # станы сверху вниз
    edges: list = field(default_factory=list)        # [(верх, низ)] каждого стана в том же порядке

    def staff(self, which):
        """y нижней линейки стана."""
        return self.edges[self.order.index(which)][1]

    def near_staff(self, y):
        """Стан, к которому ближе высота y."""
        return min((s for s in self.order if s < TAB), key=lambda s: abs(y - sum(self.edges[self.order.index(s)]) / 2))

    def base(self, staff, t):
        """Ступень на нижней линейке в момент t: ключи и пунктиры её меняют."""
        out = 30 if staff == 0 else 18
        for at, place in self.bases.get(staff, ()):
            if at > t:
                break
            out = place
        return out

    def y_of(self, staff, place, t=0):
        return self.staff(staff) - (place - self.base(staff, t)) * self.space / 2

    def place_of(self, staff, y, t=0):
        return round(self.base(staff, t) + (self.staff(staff) - y) / (self.space / 2))

    def x_of(self, t):
        """Где на строке время t; между головками — пропорционально."""
        points = self.points
        k = bisect_right(points, (t, 1e9)) - 1
        if k < 0:
            return points[0][1]
        if k >= len(points) - 1:
            return points[-1][1]
        (a, x), (b, x2) = points[k], points[k + 1]
        return x + (x2 - x) * (t - a) / max(1, b - a)

    def t_of(self, x):
        points = self.points
        for (a, x1), (b, x2) in zip(points, points[1:]):
            if x <= x2:
                return a + (b - a) * max(0.0, min(1.0, (x - x1) / max(1e-6, x2 - x1)))
        return points[-1][0]


def forward(points):
    """Ход бегунка только вперёд. Одна уехавшая вправо головка не должна утаскивать его за собой и
    держать там, пока музыка не догонит: выбрасываем её, а не всё, что после неё. Это самая длинная
    цепочка точек, где и время, и место растут."""
    best, back = [], []
    for i, (_, x) in enumerate(points):
        far = max((k for k in range(i) if points[k][1] < x), key=lambda k: best[k], default=None)
        best.append(1 if far is None else best[far] + 1)
        back.append(far)
    if not points:
        return []
    at, out = max(range(len(points)), key=lambda k: best[k]), []
    while at is not None:
        out.append(points[at])
        at = back[at]
    return out[::-1]


def fine(score):
    """Насколько мельче гравируется партитура со струнными."""
    count = len(score.rows)
    return (1 if count < 3 else .8 if count < 5 else .66 if count < 9 else .54) * score.setup.get("size", 100) / 100


def weight(score, bar, moments):
    """Сколько места (в промежутках между линейками) просит такт."""
    times = moments[bar]
    n, d = score.meter(bar)
    size = score.size(bar)
    edges = sorted({0, *times}) + [size]
    wide = sum(1.9 + 1.25 * max(0.0, math.log2((b - a) / (Q / 4))) for a, b in zip(edges, edges[1:]) if b > a)
    if bar and score.key(bar)[0] != score.key(bar - 1)[0]:
        wide += abs(score.key(bar)[0]) + 2
    return max(19.0 if times <= {0} else 8.0, wide + 2.5)


def lines(score, capacity, moments):
    """[(первый такт, следующий за последним, доля ширины)]. moments — места звуков в каждом такте."""
    out, first, used = [], 0, 0.0
    cuts, most = {b for b, _ in score.breaks}, score.setup.get("row", 0)
    for bar in range(score.bars):
        need = weight(score, bar, moments)
        room = capacity - 7 - abs(score.key(first)[0]) - (3 if first == 0 else 0)
        count = bar - first - (1 if first == 0 and score.setup.get("pickup") else 0)
        if bar > first and (bar in cuts or used + need > room * (1.5 if most else 1) or count >= (most or 8)):
            out.append((first, bar, 1.0))
            first, used = bar, 0.0
        used += need
    room = capacity - 7 - abs(score.key(first)[0])
    out.append((first, score.bars, 1.0 if used > room * .6 or not out else max(.35, used / room + .1)))
    return out


class Stock:
    """Что в каком такте лежит: один проход по партитуре вместо поиска на каждую строку."""

    def __init__(self, score):
        self.score = score
        self.bars = [[] for _ in range(score.bars)]
        self.moments = [set() for _ in range(score.bars)]
        starts, known = score.starts(), {}
        for e in score.events:
            known[e.id] = e
            bar = score.bar_at(e.t)
            self.moments[bar].add(e.t - starts[bar])
            while bar < score.bars and starts[bar] < e.end:
                self.bars[bar].append(e)
                bar += 1
        for x in score.tuplets:
            bar = score.bar_at(x.t)
            self.bars[bar].append(x)
            self.moments[bar].update(x.t - starts[bar] + k * x.d // x.num for k in range(x.num))
        for m in score.marks:
            self.bars[score.bar_at(m.t)].append(m)
        for s in score.spans:
            for bar in range(score.bar_at(s.t), score.bar_at(s.end - 1) + 1):
                self.bars[bar].append(s)
            if s.kind == "pedal" and s.end < score.end:        # у следующего такта зависит, подмена это или новая
                self.bars[score.bar_at(s.end)].append(("lift", s.end))
        for b, kind in score.repeats:
            self.bars[b].append(("sign", b, kind))
        for a, b, n in score.voltas:
            for bar in range(a, b + 1):
                self.bars[bar].append(("volta", a, b, n))
        for a, b in score.slurs:                       # лига — дело всех тактов, над которыми она идёт
            one, two = known.get(a), known.get(b)
            if one and two:
                for bar in range(score.bar_at(one.t), score.bar_at(two.t) + 1):
                    self.bars[bar].append(("slur", a, b, one.t, two.t, one.staff))

    def stamp(self, first, last):
        score = self.score
        return (first, last, last == score.bars, score.bpm if first == 0 else 0,
                tuple(score.key(b) for b in range(max(0, first - 1), last)),
                tuple(score.meter(b) for b in range(max(0, first - 1), last)),
                tuple(score.clef(b, s) for s in score.staves for b in range(max(0, first - 1), last)) if score.clefs else (),
                tuple(score.parts), score.early(0) if first == 0 else 0, score.setup.get("size"), score.setup.get("tabs"), score.setup.get("solo"),
                frozenset(x for b in range(first, last) for x in self.bars[b]))


class Press:
    """Делает строки и помнит готовые."""

    def __init__(self):
        self.kit = None
        self.ready = OrderedDict()
        self.made = 0                    # сколько строк посчитано заново: для проверок

    def row(self, score, first, last, share=1.0, stock=None):
        """stock — Stock этой партитуры: по нему видно, что строка та же, не записывая её заново."""
        stock = stock or Stock(score)
        key = (stock.stamp(first, last), round(share, 2))
        if key not in self.ready:
            writer = Writer(score, first, last)
            row = self.engrave(writer.write(), share, first, last, SCALE * fine(score))
            row.order = tuple(score.rows)
            row.open, row.enter = writer.open, writer.enter
            row.points = self.points(score, row)
            starts = score.starts()
            for staff in score.staves:
                edges = {starts[b] for b in range(first, last)} | {
                    max(starts[first], min(starts[last], x)) for s in score.spans
                    if s.kind in ("up8", "down8") and s.staff == staff for x in (s.t, s.end)}
                row.bases[staff] = [(t, score.base(staff, t)) for t in sorted(edges)]
            self.ready[key] = row
            self.made += 1
            while len(self.ready) > 500:
                self.ready.popitem(last=False)
        self.ready.move_to_end(key)
        return self.ready[key]

    def engrave(self, source, share, first, last, size=SCALE):
        with engrave.LOCK:
            if self.kit is None:
                self.kit = engrave._toolkit()
            scale = size / 100
            self.kit.setOptions({
                "pageWidth": int(INNER * share / scale), "pageHeight": 20000, "scale": int(round(size)), "pageMarginLeft": 0,
                "pageMarginRight": 0, "pageMarginTop": 0, "pageMarginBottom": 0, "footer": "none", "header": "none",
                "breaks": "line", "svgViewBox": True, "adjustPageHeight": True,
                "minLastJustification": 0, "spacingStaff": 11, "spacingSystem": 0, "mnumInterval": 0, "xmlIdSeed": 1})
            if not self.kit.loadData(source):
                raise RuntimeError("строка нот не разложилась")
            svg = self.kit.renderToSVG(1)
        body, width, height, texts, rects, heads = engrave._flatten(svg, rests=True, staves=(staves := []))
        k = INNER * share / width
        inner = float(re.search(r'class="definition-scale"[^>]*viewBox="0 0 ([\d.]+)', svg)[1])
        grow = lambda r: QRectF(r.x() * k, r.y() * k, r.width() * k, r.height() * k)
        return Row(first, last, body, width * k, height * k, [(x * k, y * k, a, size * k, line, kind)
                   for x, y, a, size, line, kind in texts], {n: grow(r) for n, r in heads.items()},
                   [(first + i, grow(r)) for i, r in enumerate(rects)], 180 * width / inner * k, [], [], edges=[(a * k, b * k) for a, b in staves])

    def points(self, score, row):
        starts = score.starts()
        at = {}
        events = {e.id: e for e in score.events if e.t < starts[row.last] and e.end > starts[row.first]}
        for name, box in row.heads.items():
            x = box.center().x()
            if name[0] not in "nr":
                continue
            if name[0] == "n":
                id, part, _ = name[1:].split("_")
                event = events.get(int(id))
                if event is None or int(part) % 10:
                    continue
                bar = score.bar_at(event.t) + int(part) // 10
                t = max(event.t, starts[bar])
            else:
                bar, _, spot = name[1:].split("_")
                t = starts[int(bar)] + int(spot)
                if name in row.heads and box.width() and self.whole(score, int(bar), name):
                    continue                          # пауза на весь такт стоит посередине: времени не знает
            at[t] = min(at.get(t, 1e9), x)
        for bar, box in row.bars:
            at.setdefault(starts[bar], box.left() + 3.2 * row.space + (
                (8 + abs(score.key(bar)[0])) * row.space if bar == row.first else 0))
        out = forward(sorted(at.items()))
        # до тактовой черты — ещё немного места, чтобы последняя доля не липла к ней
        full = []
        edges = {starts[bar + 1]: box.right() for bar, box in row.bars}
        for k, (t, x) in enumerate(out):
            full.append((t, x))
            after = out[k + 1][0] if k + 1 < len(out) else starts[row.last]
            edge = starts[score.bar_at(t) + 1]
            if edge <= after and edge in edges and edges[edge] > x:
                full.append((edge - 1, edges[edge] - .8 * row.space))
        full.append((starts[row.last], row.bars[-1][1].right()))
        return full

    @staticmethod
    def whole(score, bar, name):
        start, end = score.starts()[bar], score.starts()[bar + 1]
        lane = name.split("_")[1]
        return not any(e.staff == int(lane[0]) and e.voice == int(lane[1]) and e.t < end and e.end > start for e in score.events)


@dataclass
class Placed:
    row: Row
    page: int
    x: float
    y: float

    @property
    def rect(self):
        return QRectF(self.x, self.y, self.row.width, self.row.height)


class Layout:
    """Все строки по страницам."""

    def __init__(self, press, score):
        self.score = score
        self.rows, self.pages = [], 1
        y = TOP + HEAD
        stock = Stock(score)
        for first, last, share in lines(score, INNER / 16.6 / fine(score) - 8 * bool(score.parts), stock.moments):
            row = press.row(score, first, last, share, stock)
            forced = (first, "page") in score.breaks
            if (forced or y + row.height > HEIGHT - BOTTOM) and self.rows and self.rows[-1].page == self.pages - 1:
                self.pages += 1
                y = TOP
            self.rows.append(Placed(row, self.pages - 1, SIDE, y))
            y += row.height + GAP
        self.edges = [p.row.first for p in self.rows]

    def of_bar(self, bar):
        return self.rows[max(0, bisect_right(self.edges, bar) - 1)]

    def head(self, name):
        """(страница, QRectF) головки или паузы."""
        for placed in self.rows:
            box = placed.row.heads.get(name)
            if box:
                return placed.page, box.translated(placed.x, placed.y)
        return None

    def spot(self, t):
        """(Placed, x на странице) для времени t."""
        placed = self.of_bar(self.score.bar_at(t))
        return placed, placed.x + placed.row.x_of(t)

    def near(self, page, x, y):
        """Строка под точкой: ближайшая по высоте в пределах страницы."""
        found = [p for p in self.rows if p.page == page]
        gap = lambda p: max(p.y - y, y - p.y - p.row.height, 0)
        best = min(found, key=gap, default=None)
        return best if best and gap(best) < 60 else None


def paint_row(p, row, ink):
    """Строка в текущих координатах (десятые миллиметра)."""
    if row.renderer is None:
        row.renderer = QSvgRenderer(QByteArray(row.svg))
    row.renderer.render(p, QRectF(0, 0, row.width, row.height))
    p.setPen(QColor(ink))
    for x, y, anchor, size, line, kind in row.texts:
        if kind == "mNum":
            continue
        style = {"bold": kind in ("harm", "tempo", "reh", "dynam"), "italic": kind in ("dynam", "dir"), "display": kind == "harm"}
        engrave._write(p, x, y, line, size * (.9 if kind in ("harm", "reh") else .82 if kind == "fing" else 1), anchor, **style)
    pen = QPen(QColor(ink), row.space * .13, Qt.SolidLine, Qt.RoundCap)
    p.setBrush(Qt.NoBrush)
    for names, side in ((row.open, 1), (row.enter, -1)):
        for name, kind, staff in names:
            box = row.heads.get(name) if name else None
            if name and box is None:
                continue
            edge = row.bars[-1][1].right() if side > 0 else row.bars[0][1].left() + 6.5 * row.space
            left = box.center().x() if box else row.bars[0][1].left() + 6.5 * row.space
            up = -1 if staff == 1 else 1
            y = (box.center().y() if box else row.staff(staff) - row.space * (-1 if staff == 1 else 5)) - up * row.space * (1.0 if kind == "tie" else 1.5)
            if side < 0:
                edge = min(edge, left - 1.6 * row.space)
            path = QPainterPath(QPointF(left + side * row.space * .5 * (kind == "tie"), y))
            lift = up * row.space * (.7 if kind == "tie" else 1.6)
            path.cubicTo(left + (edge - left) * .4, y - lift, left + (edge - left) * .7, y - lift, edge, y - lift * .9)
            p.setPen(pen)
            p.drawPath(path)


def paint_title(p, score, ink):
    p.setPen(QColor(ink))
    engrave.headline(p, WIDTH / 2, 215, score.title, 78, INNER)
    for name, (_, x, y, size, anchor) in FIELDS.items():
        line = credit(score, name)
        if line:
            engrave._write(p, x, y, line, size, anchor, italic=name == "subtitle")


# где на первом листе стоят надписи: (что под мышкой, x, y строки, размер, край)
FIELDS = {"subtitle": (QRectF(WIDTH / 2 - 420, 240, 840, 62), WIDTH / 2, 284, 40, "middle"),
          "words": (QRectF(SIDE, 330, 620, 62), SIDE, 374, 36, "start"),
          "author": (QRectF(WIDTH - SIDE - 620, 316, 620, 56), WIDTH - SIDE, 358, 38, "end"),
          "arranger": (QRectF(WIDTH - SIDE - 620, 374, 620, 56), WIDTH - SIDE, 414, 34, "end"),
          "rights": (QRectF(WIDTH / 2 - 500, HEIGHT - 86, 1000, 54), WIDTH / 2, HEIGHT - 48, 28, "middle")}
TITLE = QRectF(WIDTH / 2 - 600, 120, 1200, 116)


def said(score, name):
    return score.author if name == "author" else score.credits.get(name, "")


def credit(score, name):
    """Строка как на листе: «Обработка: Влад». Своё слово впереди человек мог написать сам."""
    line = said(score, name)
    lead = CREDITS[name][1]
    own = line.lower().startswith(("обр", "аранж", "arr", "перелож", "сл.", "слова", "стихи", "текст", "words"))
    return lead + line if line and lead and not own else line


def paint_hints(p, score, ink, over=""):
    """Бледные подсказки на пустых местах: только на экране, в печать не идут."""
    for name, (_, x, y, size, anchor) in FIELDS.items():
        if not said(score, name):
            tone = QColor(ink)
            tone.setAlphaF(.62 if name == over else .26)
            p.setPen(tone)
            engrave._write(p, x, y, "+ " + CREDITS[name][0], size * .86, anchor)


def brace(p, row, ink):
    """Фигурная скобка слева от станов. В партитуре со струнными скобки и подписи уже есть на строке."""
    if row.order != (0, 1):
        return
    top, low = row.bars[0][1].top(), row.bars[0][1].bottom()
    middle, half, x = (top + low) / 2, (low - top) / 2, row.bars[0][1].left() - 6
    # одна сплошная линия с нажимом: тонкая на концах и у острия, толстая посередине каждой половины
    def spine(way):
        ends = [(x, middle + way * half), (x - 25, middle + way * half * .62), (x + 9, middle + way * half * .025), (x - 23, middle)]
        left, right = [], []
        for n in range(49):
            t = n / 48
            k = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
            at = [sum(w * q[i] for w, q in zip(k, ends)) for i in (0, 1)]
            go = [3 * ((1 - t) ** 2 * (ends[1][i] - ends[0][i]) + 2 * t * (1 - t) * (ends[2][i] - ends[1][i]) + t * t * (ends[3][i] - ends[2][i])) for i in (0, 1)]
            size = math.hypot(*go) or 1
            wide = .7 + 4.4 * math.sin(math.pi * t ** .8) ** 1.5
            nx, ny = -go[1] / size * wide * way, go[0] / size * wide * way
            left.append(QPointF(at[0] - nx, at[1] - ny))
            right.append(QPointF(at[0] + nx, at[1] + ny))
        return left, right
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    for way in (-1, 1):
        left, right = spine(way)
        path.addPolygon(QPolygonF([*left, *reversed(right)]))
        path.closeSubpath()
    p.fillPath(path, QColor(ink))


def picture(row, k, ratio, pad=0, ink="#16130f"):
    """Строка картинкой в масштабе k пикселей на десятую миллиметра; pad — поле слева под скобку."""
    wide, high = (row.width + pad) * k * ratio, row.height * k * ratio
    out = QPixmap(max(1, int(math.ceil(wide)) + 4), max(1, int(math.ceil(high)) + 4))
    out.setDevicePixelRatio(ratio)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(k, k)
    p.translate(pad, 0)
    brace(p, row, ink)
    paint_row(p, row, ink)
    p.end()
    if ink != "#16130f":                     # тёмный лист: движок пишет чёрным, перекрашиваем готовое
        p = QPainter(out)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(out.rect(), QColor(ink))
        p.end()
    return out
