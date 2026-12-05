"""Нарисованные части «Пульта»: сводка, общая шкала времени, аккорды у бегунка.

Дорожки рисуются один раз в картинку; пока играет музыка, поверх неё двигается только
бегунок и перекрашивается кусок волны."""
import math

from PySide6.QtCore import QElapsedTimer, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..studio import card, face, rounded, text
from ..toolparts import painter
from ..widgets import T
from . import harmony, model

LEFT, PAD = 106, 14
SHORT = {"Вступление": "Вст.", "Куплет": "К", "Припев": "П", "Бридж": "Бр.", "Финал": "Ф",
         "Часть": "Ч", "Предприпев": "Пр.", "Проигрыш": "Пг.", "Концовка": "Кц."}
OVER = ("sections", "wave")    # эти дорожки всегда показывают весь трек
BARS = 16                      # сколько тактов видно на подробных дорожках сразу
FUNCTIONS = {"T": ("#3E7CB1", "#6FAEE0"), "S": ("#8A63B8", "#B795E0"), "D": ("#E0662F", "#FF9460")}
HUES = ("#3E7CB1", "#2F9E6E", "#C2543A", "#8A63B8", "#B58A1B", "#2F8F9E",
        "#B0457A", "#5C7A2E", "#6A66C9", "#A35F2C", "#3F6FD1", "#96504F")


def dark():
    return QColor(T["bg"]).lightness() < 128


def warn():
    return QColor("#F0B53A" if dark() else "#A86F00")


def tint(name, alpha):
    color = QColor(name)
    color.setAlpha(alpha)
    return color


def function_color(function):
    return QColor(FUNCTIONS[function][1 if dark() else 0]) if function else QColor(T["mu"])


def key_color(value):
    found = model.parse(value)
    if not found:
        return QColor(T["soft"])
    root, low = found[0], model.minor(found[1])
    # параллельные тональности одного цвета, минор приглушён
    color = QColor(HUES[(root + 3) % 12 if low else root])
    return color.darker(118) if low else color


def chord_value(item):
    return "?" if item["val"] == "?" else item["val"]


def places(count):
    """1 место, 4 места, 35 мест."""
    if count % 10 == 1 and count % 100 != 11:
        return "место"
    return "места" if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14) else "мест"


class Stats(QWidget):
    """«Живые приборы»: темп мигает долями, тональность на квинтовом круге, строй стрелкой,
    громкость спектром, сомнения кольцом. По плашке можно щёлкнуть."""
    tempo = Signal()
    keys = Signal()
    sound = Signal()
    check = Signal()
    HIGH = 118
    SCALE = .72     # приборы рядом с числом, подпись под ними во всю ширину
    WEIGHTS = (1.0, 1.15, 1.1, 1.15, 1.0)
    FIFTHS = ("C", "G", "D", "A", "E", "B", "F#", "Db", "Ab", "Eb", "Bb", "F")
    MINORS = ("A", "E", "B", "F#", "C#", "G#", "Eb", "Bb", "F", "C", "G", "D")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Общие данные трека")
        self.clock = QElapsedTimer()
        self.clock.start()
        self.beat = 0
        self.timer = QTimer(self)
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.tick)

    def showEvent(self, _):
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def pulse(self):
        """Номер горящей доли по часам и темпу."""
        try:
            period = 60000 / float(self.result["bpm"]["val"])
        except (TypeError, KeyError, ValueError, ZeroDivisionError):
            return 0
        return int(self.clock.elapsed() / period) % (self.result.get("size") or 4)

    def tick(self):
        now = self.pulse() if self.result else 0
        if now != self.beat:    # перерисовываем только плашку темпа и только на новой доле
            self.beat = now
            self.update(self.boxes()[0].toAlignedRect())

    def boxes(self):
        gap, x = 10, 0.0
        unit = (self.width() - gap * 4) / sum(self.WEIGHTS)
        out = []
        for w in self.WEIGHTS:
            out.append(QRectF(x, 0, unit * w, self.height()))
            x += unit * w + gap
        return out

    def mousePressEvent(self, event):
        signals = (self.tempo, self.keys, None, self.sound, self.check)
        for box, signal in zip(self.boxes(), signals):
            if signal and box.contains(event.position()):
                signal.emit()

    def cents(self):
        try:
            return 1200 * math.log2(float(self.result["a4"]["val"]) / 440)
        except (TypeError, ValueError):
            return 0.0

    def tiles(self):
        """[(подпись, число, единица, пояснение, тревожно)]."""
        r = self.result
        bpm, a4 = r["bpm"], r["a4"]
        keys = [x["val"] for x in r["parts"] if x["val"] != "?"]
        moves, devs = len(model.changes(r)), len(r.get("devs", []))
        found = model.issues(r)
        size = r.get("size") or 4
        alt = next((v for v in bpm["alt"] if v != bpm["val"]), "")
        if not keys:
            key, mode = "?", ""
        elif moves:
            key, mode = f"{keys[0]} → {keys[-1]}", ""
        else:
            key, _, mode = model.key_title(keys[0]).partition(" ")
        note = f"модуляций: {moves}" if moves else "без модуляций"
        cents = round(self.cents())
        tune = f"{cents:+d} ц · " if cents else ""
        peak = f"пик {r['peak']:+.1f} dB" + (f" · клиппинг: {len(r['clips'])}" if r["clips"] else "")
        return (("ТЕМП", str(bpm["val"]), "BPM",
                 f"или {alt}? · {size}/4" if bpm["st"] == "doubt" else
                 f"{size}/4 · {model.STATES[bpm['st']]}", bpm["st"] == "doubt"),
                ("ТОНАЛЬНОСТЬ", key, mode, note + (f" · отклонений: {devs}" if devs else ""), False),
                ("СТРОЙ A4", str(a4["val"]), "Гц", tune + model.STATES[a4["st"]],
                 a4["st"] == "doubt"),
                ("ГРОМКОСТЬ", "—" if r["lufs"] is None else str(r["lufs"]), "LUFS", peak,
                 r["peak"] > -1 or bool(r["clips"])),
                ("ПРОВЕРИТЬ", str(len(found)) if found else "всё ✓", places(len(found)) if found else "",
                 "нажми, чтобы пройти" if found else "сомнений нет", False))

    def draw_beats(self, p, area):
        size = self.result.get("size") or 4
        wide, gap = 9, 6
        left = area.right() - size * (wide + gap) + gap
        p.setPen(Qt.NoPen)
        for i in range(size):
            high = 38 if i == self.beat else 30
            p.setBrush(QColor(T["ac" if i == self.beat else "soft"]))
            p.drawRoundedRect(QRectF(left + i * (wide + gap), area.center().y() - high / 2,
                                     wide, high), 4.5, 4.5)

    def draw_fifths(self, p, area):
        keys = [x["val"] for x in self.result["parts"] if x["val"] != "?"]
        found = model.parse(keys[0]) if keys else None
        low = bool(found) and model.minor(found[1])
        spot = None if not found else ((found[0] + (3 if low else 0)) * 7) % 12
        centre = QPointF(area.right() - 46, area.center().y())
        for i, name in enumerate(self.MINORS if low else self.FIFTHS):
            at = centre + QPointF(36 * math.sin(i * math.pi / 6), -36 * math.cos(i * math.pi / 6))
            near = spot is not None and (i - spot) % 12 in (1, 11)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if i == spot else tint(T["ac"], 70) if near
                       else QColor(T["soft"]))
            p.drawEllipse(at, 9.5, 9.5)
            text(p, QRectF(at.x() - 10, at.y() - 7, 20, 14), name, 10,
                 T["on"] if i == spot else T["fg"] if near else T["mu"], 700)

    def draw_needle(self, p, area):
        centre = QPointF(area.right() - 46, area.center().y() + 18)
        arc = QRectF(centre.x() - 40, centre.y() - 40, 80, 80)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["soft"]), 7, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(arc, 0, 180 * 16)
        p.setPen(QPen(QColor(T["ok"]), 7, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(arc, 79 * 16, 22 * 16)
        angle = math.radians(max(-50.0, min(50.0, self.cents())) * 1.8)
        tip = centre + QPointF(36 * math.sin(angle), -36 * math.cos(angle))
        p.setPen(QPen(QColor(T["fg"]), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(centre, tip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawEllipse(centre, 4, 4)

    def draw_spectrum(self, p, area):
        bins = self.result["spectrum"]
        wide, high = 86.0, 46.0
        left, base = area.right() - wide, area.center().y() + high / 2
        p.setPen(Qt.NoPen)
        p.setBrush(tint(T["ac"], 210))
        for k, level in enumerate(bins):
            tall = 2 + level * (high - 2)
            p.drawRoundedRect(QRectF(left + k * wide / len(bins), base - tall,
                                     wide / len(bins) - 1, tall), 1, 1)

    def draw_ring(self, p, area):
        total = sum(len(self.result[name]) for name in model.LISTS)
        found = len(model.issues(self.result))
        ring = QRectF(area.right() - 56, area.center().y() - 26, 52, 52)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["soft"] if found else T["ok"]), 6))
        p.drawEllipse(ring)
        if found and total:
            p.setPen(QPen(QColor(T["ac"]), 6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 90 * 16, -int(360 * 16 * min(1.0, found / total)))

    def paintEvent(self, _):
        p = painter(self)
        if not self.result:
            return
        self.beat = self.pulse()
        align = Qt.AlignLeft | Qt.AlignVCenter
        draws = (self.draw_beats, self.draw_fifths, self.draw_needle, self.draw_spectrum,
                 self.draw_ring)
        for i, (box, tile) in enumerate(zip(self.boxes(), self.tiles())):
            title, value, unit, small, bad = tile
            if i == 4 and unit:     # есть что проверить: плашка зовёт нажать
                card(p, box, 20)
                p.setPen(QPen(tint(T["ac"], 110), 1))
                p.setBrush(tint(T["ac"], 28))
                p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), 20, 20)
            else:
                card(p, box, 20)
            roomy = box.width() >= 180      # на узком окне приборы прячутся, числа остаются
            scale = .82 if i == 1 else self.SCALE    # в круге буквы, ему нельзя мельчить
            gauge = (((self.result.get("size") or 4) * 15 - 6, 92, 90, 86, 56)[i] * scale
                     if roomy else 0)
            full = box.width() - 28
            inner = full - gauge - (6 if roomy else 0)
            x = box.x() + 14
            text(p, QRectF(x, 15, full, 15), title, 10, T["mu"], 800, align=align)
            size = 24
            while size > 15 and QFontMetricsF(face(size, 800, True)).horizontalAdvance(value) > inner:
                size -= 1
            text(p, QRectF(x, 42, inner, 30), value, size, None, 800, True, align, elide=True)
            after = QFontMetricsF(face(size, 800, True)).horizontalAdvance(value) + 5
            if unit and after + QFontMetricsF(face(11, 700)).horizontalAdvance(unit) <= inner:
                text(p, QRectF(x + after, 47, inner - after, 24), unit, 11, T["mu"], 700, align=align)
            text(p, QRectF(x, 92, full, 16), small, 11, warn() if bad else T["mu"], 500,
                 align=align, elide=True)
            if roomy:
                p.save()
                p.translate(box.right() - 12, 55)
                p.scale(scale, scale)
                draws[i](p, QRectF(-100, -50, 100, 100))
                p.restore()


class Timeline(QWidget):
    """Разделы, волна, модуляции, тональности, функции и темп на одной шкале."""
    picked = Signal(object)   # маркер
    sought = Signal(float)
    edited = Signal()
    jumped = Signal(object)   # модуляция: послушать переход
    ranged = Signal(object)   # выделенный отрывок (от, до) или None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.selected, self.position = None, None, 0.0
        self.start, self.span = 0.0, 60.0
        self.loop = self.fragment = self.anchor = None
        self.drag, self.reveal = None, 1.0
        self.base = self.hot = None
        self.pills, self.renders = [], 0
        self.fresh = []       # где аккорды изменились после удаления вокала
        self.anchor_row = "wave"
        self.setMouseTracking(True)
        self.setAccessibleName("Дорожки трека")

    def show_result(self, result):
        self.result, self.selected, self.position, self.loop = result, None, 0.0, None
        self.fragment = self.anchor = None
        self.fresh = []
        # сразу крупно: столько тактов, чтобы аккорды читались; весь трек виден на волне
        bars = result.get("bars") or []
        near = bars[BARS] - bars[0] if len(bars) > BARS + 4 else result["duration"]
        self.start, self.span = 0.0, min(result["duration"], max(8.0, near))
        self.redraw()

    def redraw(self):
        self.base = None
        self.update()

    def resizeEvent(self, _):
        self.base = None

    # --- шкала -----------------------------------------------------------------------
    def track(self):
        return max(1, self.width() - LEFT - PAD)

    def x(self, t):
        return LEFT + (t - self.start) / self.span * self.track()

    def t(self, x):
        return self.start + (x - LEFT) / self.track() * self.span

    # всё о целом треке: разделы и волна
    def whole_x(self, t):
        return LEFT + t / self.result["duration"] * self.track()

    def whole_t(self, x):
        return (x - LEFT) / self.track() * self.result["duration"]

    def time_at(self, x, row):
        return self.whole_t(x) if row in OVER else self.t(x)

    def rows(self):
        h = self.height()
        moves = bool(self.result and model.changes(self.result))
        flex = max(48, h - (156 if moves else 118))
        if flex < 96:  # низкое окно: темп уезжает в подпись, дорожкам достаётся место
            wave, func, tempo = flex * .5, flex * .5 + 4, 0
        else:
            wave, func = flex * .4, flex * .36
            tempo = flex - wave - func
        rows, y = {}, 10.0
        for name, high, gap in (("sections", 30, 6), ("wave", wave, 6),
                                ("mods", 34 if moves else 0, 4 if moves else 0),
                                ("parts", 34, 8), ("chords", func + (0 if moves else 0), 6 if tempo else 0),
                            ("tempo", tempo, 0)):
            rows[name] = (y, high)
            y += high + gap
        return rows

    def clamp(self):
        total = self.result["duration"]
        self.span = max(min(8.0, total), min(total, self.span))
        self.start = max(0.0, min(total - self.span, self.start))
        self.redraw()

    def zoom(self, factor, around=None):
        if not self.result:
            return
        around = self.position if around is None else around
        if not self.start <= around <= self.start + self.span:
            around = self.start + self.span / 2
        share = (around - self.start) / self.span
        self.span = max(8.0, min(self.result["duration"], self.span * factor))
        self.start = around - share * self.span
        self.clamp()

    def fit(self):
        if self.result:
            self.start, self.span = 0.0, self.result["duration"]
            self.redraw()

    def reveal_marker(self, item):
        if not self.start <= item["start"] < self.start + self.span * .9:
            self.start = item["start"] - self.span * .3
            self.clamp()

    def follow(self, t):
        """Двинуть бегунок: перерисовывается только полоска между старым и новым местом."""
        before, self.position = self.position, t
        if not self.result:
            return
        if not self.drag and (t > self.start + self.span * .97 or t < self.start) \
                and self.span < self.result["duration"] - .01:
            self.start = t - self.span * .05
            self.clamp()
        else:
            self.update()

    def wheelEvent(self, event):
        if not self.result:
            return
        steps = (event.angleDelta().y() or event.angleDelta().x()) / 120
        if event.modifiers() & Qt.ControlModifier:
            self.zoom(.8 ** steps, self.t(event.position().x()))
        else:
            self.start -= steps * self.span * .12
            self.clamp()

    # --- мышь ------------------------------------------------------------------------
    def row(self, y):
        return next((n for n, (top, high) in self.rows().items() if top <= y < top + high), None)

    def hit(self, point):
        """(что под курсором, объект, у левого ли края)."""
        name = self.row(point.y())
        if point.x() < LEFT or name is None:
            return None, None, False
        t = self.time_at(point.x(), name)
        if name == "mods":
            for box, change in self.pills:
                if box.contains(point):
                    return "mod", change, False
            return None, None, False
        if name == "sections":
            for a, b, *_ in self.result.get("sections", []):
                if a <= t < b:
                    return "section", a, False
        if name in ("wave", "tempo", "sections"):
            return "seek", t, False
        items = self.result[name]
        for item in items[1:]:
            if abs(point.x() - self.x(item["start"])) <= 4:
                return "item", item, True
        found = next((m for m in items if m["start"] <= t < m["end"]), None)
        return ("item", found, False) if found else (None, None, False)

    def mousePressEvent(self, event):
        if not self.result or event.button() != Qt.LeftButton:
            return
        kind, item, edge = self.hit(event.position())
        if kind == "item" and edge:
            self.drag = item
        elif kind == "item":
            self.picked.emit(item)
        elif kind == "mod":
            self.jumped.emit(item)
        elif kind == "seek" and self.row(event.position().y()) != "sections":
            self.anchor = (event.position().x(), item)  # клик перемотает, протяжка выделит
            self.anchor_row = self.row(event.position().y())
        elif kind in ("seek", "section"):
            self.sought.emit(max(0.0, min(self.result["duration"] - .05, item)))

    def mouseMoveEvent(self, event):
        if not self.result:
            return
        if self.anchor:
            x, t = self.anchor
            if self.fragment or abs(event.position().x() - x) > 6:
                other = max(0.0, min(self.result["duration"],
                                     self.time_at(event.position().x(), self.anchor_row)))
                self.fragment = (min(t, other), max(t, other))
                self.update()
        elif self.drag:
            if model.move(self.result, self.drag, self.t(event.position().x())):
                self.drag["st"] = "ok"
                self.redraw()
        else:
            kind, item, edge = self.hit(event.position())
            self.setCursor(Qt.SizeHorCursor if edge else Qt.PointingHandCursor if kind
                           else Qt.ArrowCursor)
            self.setToolTip(f"{item['how']}\n{item['step']}" if kind == "mod" else "")

    def mouseReleaseEvent(self, event):
        if self.anchor:
            x, t = self.anchor
            self.anchor = None
            if abs(event.position().x() - x) > 6 and self.fragment:
                self.ranged.emit(self.fragment)
            else:
                self.drop_fragment()
                self.sought.emit(max(0.0, min(self.result["duration"] - .05, t)))
        elif self.drag:
            self.drag = None
            self.edited.emit()

    # --- рисунок ---------------------------------------------------------------------
    def canvas(self):
        ratio = self.devicePixelRatioF()
        picture = QPixmap(int(self.width() * ratio), int(self.height() * ratio))
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.transparent)
        return picture

    def drop_fragment(self):
        if self.fragment:
            self.fragment = None
            self.update()
            self.ranged.emit(None)

    def block(self, p, item, top, high, fill, label="", size=12, light=False):
        a, b = self.x(item["start"]), self.x(item["end"])
        if b < LEFT or a > self.width() - PAD:
            return
        a, b = max(a, LEFT), min(b, self.width() - PAD)
        box = QRectF(a + .5, top, max(1.2, b - a - 1.5), high)
        state, radius = item["st"], min(9.0, box.width() / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(fill if state != "none" else tint(T["soft"], 110))
        p.drawRoundedRect(box, radius, radius)
        if state == "doubt" and box.width() > 5:
            p.save()
            p.setClipPath(rounded(box, radius), Qt.IntersectClip)
            p.setPen(QPen(tint(warn(), 120), 2.4))
            x = box.left() - high
            while x < box.right():
                p.drawLine(QPointF(x, box.bottom()), QPointF(x + high, box.top()))
                x += 11
            p.restore()
        edge = {"doubt": QPen(warn(), 1.4), "none": QPen(QColor(T["mu"]), 1.1, Qt.DotLine),
                "ok": QPen(QColor(T["ok"]), 1.8)}.get(state)
        p.setBrush(Qt.NoBrush)
        if edge and box.width() > 4:
            p.setPen(edge)
            p.drawRoundedRect(box, radius, radius)
        if item is self.selected:
            p.setPen(QPen(QColor(T["fg"]), 2.4))
            p.drawRoundedRect(box.adjusted(-1, -1, 1, 1), radius + 1, radius + 1)
        if label:  # подпись только если помещается целиком (или есть короткая замена)
            p.setFont(face(size, 800, size >= 13))
            room = box.width() - 3
            wide = p.fontMetrics().horizontalAdvance(label)
            if wide > room and size > 9:
                size = 9
                p.setFont(face(size, 800))
                wide = p.fontMetrics().horizontalAdvance(label)
            if wide > room:
                label = SHORT.get(label.split()[0], "")
                label = label if p.fontMetrics().horizontalAdvance(label) <= room else ""
        if label:
            p.save()
            p.setClipRect(box)
            text(p, box, label, size, "#FFFFFF" if light else None, 800, size >= 13)
            p.restore()

    def render(self):
        self.renders += 1
        r, rows, total = self.result, self.rows(), self.result["duration"]
        self.base, self.hot = self.canvas(), self.canvas()
        p = QPainter(self.base)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        card(p, self.rect(), 20)
        for name, label in (("sections", "РАЗДЕЛЫ"), ("wave", "ВЕСЬ ТРЕК"), ("mods", "МОДУЛЯЦИИ"),
                            ("parts", "ТОНАЛЬНОСТЬ"), ("chords", "АККОРДЫ\nT · S · D"),
                            ("tempo", "ТЕМП")):
            top, high = rows[name]
            if not high:
                continue
            if high < 30:
                label = label.split("\n")[0]
            text(p, QRectF(15, top, LEFT - 20, high), label, 11, T["mu"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)

        top, high = rows["sections"]
        keep = self.start, self.span
        self.start, self.span = 0.0, total       # две верхние дорожки — весь трек
        for a, b, name, _ in r.get("sections", []):
            self.block(p, {"start": a, "end": b, "st": "sure"}, top, high, QColor(T["soft"]), name, 12)

        # волна: серая в основе, цветная отдельным слоем для сыгранной части
        top, high = rows["wave"]
        wave, wide = r["wave"], self.track()
        bars = []
        for i in range(int(wide // 3)):
            t = self.start + i * 3 / wide * self.span
            level = wave[min(len(wave) - 1, int(t / total * len(wave)))]
            size = max(2.0, level * high * .96)
            bars.append(QRectF(LEFT + i * 3, top + (high - size) / 2, 2, size))
        p.setPen(Qt.NoPen)
        p.setBrush(tint(T["mu"], 110))
        p.drawRects(bars)
        hot = QPainter(self.hot)
        hot.setPen(Qt.NoPen)
        hot.setBrush(QColor(T["ac"]))
        hot.drawRects(bars)
        hot.end()
        p.setBrush(QColor(T["bad"]))
        for t in r["clips"]:
            p.drawRect(QRectF(self.whole_x(t), top, 2.5, 6))

        self.start, self.span = keep
        if self.span < total - .01:              # рамка: что показано крупно ниже
            a, b = self.whole_x(self.start), self.whole_x(self.start + self.span)
            p.setPen(QPen(tint(T["fg"], 130), 1.4))
            p.setBrush(tint(T["fg"], 14))
            p.drawRoundedRect(QRectF(a, top - 3, b - a, high + 6), 7, 7)

        top, high = rows["parts"]
        for part in r["parts"]:
            wide_part = self.x(part["end"]) - self.x(part["start"])
            value = part["val"]
            label = "?" if value == "?" else model.key_title(value) if wide_part > 118 else value
            self.block(p, part, top, high, key_color(value), label, 13, True)

        top, high = rows["mods"]
        self.pills = []
        busy = LEFT - 4.0
        mid = top + high / 2
        for change in model.changes(r) if high else ():
            at = self.x(change["at"])
            if not LEFT - 1 <= at <= self.width() - PAD:
                continue
            label = f"{change['from']} → {change['to']}"
            width = 30 + 8.2 * len(label)
            left = min(max(at - width / 2, busy + 4), self.width() - PAD - width)
            p.setPen(QPen(tint(T["fg"], 90), 1.2, Qt.DotLine))
            p.drawLine(QPointF(at, top + 4), QPointF(at, rows["parts"][0] + rows["parts"][1]))
            if left < busy + 3:  # тесно: только точка, подпись в подсказке
                box = QRectF(at - 8, mid - 8, 16, 16)
                label = ""
            else:
                box = QRectF(left, mid - 15, width, 30)
                busy = box.right()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            text(p, box, label, 12, T["bg"], 900, True)
            self.pills.append((box, change))

        top, high = rows["chords"]
        size = 17 if self.track() / self.span * 60 / max(40.0, float(r["bpm"]["val"])) > 22 else 12
        for chord in r["chords"]:
            _, function = model.degree(r, chord)
            fill = function_color(function)
            fill.setAlpha(190 if function else 90)
            self.block(p, chord, top, high, fill, chord_value(chord), size, bool(function))
        p.setPen(QPen(tint(T["fg"], 70), 1))     # тактовые черты с номерами
        for number, at in enumerate(r.get("bars", []), 1):
            if self.start <= at <= self.start + self.span:
                p.drawLine(QPointF(self.x(at), top - 3), QPointF(self.x(at), top + high + 1))
                if self.track() / self.span * 4 * 60 / max(40.0, float(r["bpm"]["val"])) > 40:
                    p.setPen(QColor(T["mu"]))
                    p.setFont(face(9, 600))
                    p.drawText(QPointF(self.x(at) + 3, top - 1), str(number))
                    p.setPen(QPen(tint(T["fg"], 70), 1))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        for a, b, *_ in self.fresh:              # что изменилось без вокала
            left, right = max(self.x(a), LEFT), min(self.x(b), self.width() - PAD)
            if right - left > 2:
                p.drawRoundedRect(QRectF(left + 2, top + high - 4, right - left - 4, 4), 2, 2)
        for dev in r.get("devs", []):
            a, b = max(self.x(dev["start"]), LEFT), min(self.x(dev["end"]), self.width() - PAD)
            if b - a > 2:
                p.setPen(Qt.NoPen)
                p.setBrush(warn())
                p.drawRoundedRect(QRectF(a, top - 6, b - a, 4), 2, 2)

        top, high = rows["tempo"]
        values = [v for _, v in r["tempo"] if v]
        if values and high:
            low, top_value = min(values), max(values)
            room = max(6.0, top_value - low)
            low -= (room - (top_value - low)) / 2
            path, pen_down = QPainterPath(), False
            for t, v in r["tempo"]:
                if not v or not self.start - 1 <= t <= self.start + self.span + 1:
                    pen_down = False
                    continue
                point = QPointF(max(LEFT, min(self.width() - PAD, self.x(t))),
                                top + 3 + (1 - (v - low) / room) * (high - 6))
                path.lineTo(point) if pen_down else path.moveTo(point)
                pen_down = True
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.8))
            p.drawPath(path)
            spread = f"{min(values):.0f}" if max(values) - min(values) < 1.5 else \
                f"{min(values):.0f}–{max(values):.0f}"
            text(p, QRectF(15, top + high - 11, LEFT - 20, 12), spread + " BPM", 9, T["mu"], 500,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
        p.end()

    def paintEvent(self, event):
        p = painter(self)
        if not self.result:
            card(p, self.rect(), 20)
            return
        if self.base is None:
            self.render()
        p.drawPixmap(0, 0, self.base)
        ratio = self.hot.devicePixelRatio()
        rows = self.rows()
        top, high = rows["wave"]
        x = self.whole_x(self.position)
        if x > LEFT:
            played = QRectF(LEFT, top, min(x, self.width() - PAD) - LEFT, high)
            source = QRectF(played.x() * ratio, played.y() * ratio,
                            played.width() * ratio, played.height() * ratio)
            p.drawPixmap(played, self.hot, source)
        if self.loop:
            a, b = (max(LEFT, min(self.width() - PAD, self.whole_x(t))) for t in self.loop)
            if b > a:
                p.setPen(QPen(QColor(T["ac"]), 2))
                p.setBrush(tint(T["ac"], 28))
                p.drawRoundedRect(QRectF(a, top - 3, b - a, high + 6), 8, 8)
        if self.fragment:
            bands = [(self.whole_x, top - 3, top + high + 3)]
            if rows["tempo"][1]:
                bands.append((self.x, rows["tempo"][0] - 3, rows["tempo"][0] + rows["tempo"][1] + 3))
            for place, y0, y1 in bands:
                a, b = (max(LEFT, min(self.width() - PAD, place(t))) for t in self.fragment)
                if b > a:
                    p.setPen(QPen(tint(T["ac"], 180), 1, Qt.DashLine))
                    p.setBrush(tint(T["ac"], 34))
                    p.drawRoundedRect(QRectF(a, y0, b - a, y1 - y0), 8, 8)
        below = rows["parts"][0] - 6
        for at, y0, y1 in ((x, 8, top + high + 4), (self.x(self.position), below, self.height() - 8)):
            if LEFT <= at <= self.width() - PAD:
                p.setPen(QPen(tint(T["ac"], 60), 7))
                p.drawLine(QPointF(at, y0), QPointF(at, y1))
                p.setPen(QPen(QColor(T["ac"]), 2))
                p.drawLine(QPointF(at, y0), QPointF(at, y1))
        if self.reveal < 1:  # световой луч после разбора
            x = LEFT + self.track() * min(1.0, self.reveal * 1.2)
            p.fillRect(QRectF(x, 8, self.width() - PAD - x, self.height() - 16), QColor(T["card"]))
            for i in range(20):
                p.fillRect(QRectF(x - (i + 1) * 6, 8, 6, self.height() - 16),
                           tint(T["ac"], int(100 * (1 - i / 20) ** 2)))
            p.fillRect(QRectF(x, 8, 3, self.height() - 16), QColor(T["ac"]))


class Now(QWidget):
    """Слева — ближайшая модуляция, справа — крупные аккорды вокруг бегунка."""
    picked = Signal(object)
    jumped = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.index, self.position = None, -1, 0.0
        self.shown, self.cards, self.box, self.changes = None, [], QRectF(), []
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Аккорды сейчас и модуляции")

    def show_result(self, result):
        self.result, self.shown = result, None
        self.changes = model.changes(result)
        self.follow(0.0, force=True)

    def refresh(self):
        if self.result:
            self.changes = model.changes(self.result)
            self.follow(self.position, force=True)

    def follow(self, t, force=False):
        self.position = t
        if not self.result:
            return
        chords = self.result["chords"]
        index = next((i for i, c in enumerate(chords) if c["start"] <= t < c["end"]), len(chords) - 1)
        change = next((c for c in self.changes if c["at"] > t - 4), None)
        dev = next((d for d in self.result.get("devs", []) if d["start"] <= t < d["end"]), None)
        key = (index, change and change["at"], dev and dev["start"])
        if force or key != self.shown:  # рисуем только когда что-то сменилось
            self.shown, self.index = key, index
            self.update()

    def mousePressEvent(self, event):
        for box, item in self.cards:
            if box.contains(event.position()):
                return self.picked.emit(item)
        if self.box.contains(event.position()):
            found = next((c for c in self.changes if c["at"] > self.position - 4),
                         self.changes[-1] if self.changes else None)
            if found:
                self.jumped.emit(found)

    def paintEvent(self, _):
        p = painter(self)
        r = self.result
        self.cards = []
        if not r:
            return
        w, h = self.width(), self.height()
        left = max(300.0, w * .34)
        self.box = QRectF(0, 0, left, h)
        card(p, self.box)
        align = Qt.AlignLeft | Qt.AlignVCenter
        inner = left - 36
        upcoming = next((c for c in self.changes if c["at"] > self.position - 4), None)
        change = upcoming or (self.changes[-1] if self.changes else None)
        dev = next((d for d in r.get("devs", []) if d["start"] <= self.position < d["end"]), None)
        if change:
            when = model.stamp(change["at"])
            head = ("СЕЙЧАС МОДУЛЯЦИЯ" if upcoming and abs(change["at"] - self.position) <= 4
                    else "СЛЕДУЮЩАЯ МОДУЛЯЦИЯ" if upcoming else "ПОСЛЕДНЯЯ МОДУЛЯЦИЯ")
            text(p, QRectF(18, 12, inner, 16), f"{head} · {when}", 10, T["mu"], 800, align=align,
                 elide=True)
            line = f"{model.key_title(change['from'])}  →  {model.key_title(change['to'])}"
            size = 20 if inner > len(line) * 15 else 16
            text(p, QRectF(18, 34, inner, 30), line, size, None, 900, True, align, elide=True)
            text(p, QRectF(18, 70, inner, 17), change["step"], 11, T["mu"], 600, align=align, elide=True)
            text(p, QRectF(18, 90, inner, 17), change["how"], 11, T["mu"], 600, align=align, elide=True)
        else:
            part = model.part_at(r, self.position)
            text(p, QRectF(18, 12, inner, 16), "ТОНАЛЬНОСТЬ", 10, T["mu"], 800, align=align)
            text(p, QRectF(18, 34, inner, 30), model.key_title(part["val"]), 20, None, 900, True, align)
            text(p, QRectF(18, 70, inner, 17), "Модуляций в треке не найдено", 11, T["mu"], 600,
                 align=align)
        if dev and h > 116:
            via = f" ({dev['via']})" if dev["via"] else ""
            text(p, QRectF(18, h - 26, inner, 17), f"Сейчас отклонение в {dev['val']}{via}", 11,
                 warn(), 800, align=align, elide=True)

        chords = r["chords"]
        room = w - left - 10
        card(p, QRectF(left + 10, 0, room, h))
        count = max(3, min(8, int((room - 16) // 96)))
        first = max(0, min(len(chords) - count, self.index - 1))
        wide = (room - 16 - 8 * (count - 1)) / count
        for k, chord in enumerate(chords[first:first + count]):
            i = first + k
            box = QRectF(left + 18 + k * (wide + 8), 10, wide, h - 20)
            self.cards.append((box, chord))
            current = i == self.index
            roman, function = model.degree(r, chord)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"] if current else T["soft"]))
            p.drawRoundedRect(box, 16, 16)
            p.save()
            p.setClipPath(rounded(box, 16))
            p.fillRect(QRectF(box.x(), box.bottom() - 7, box.width(), 7), function_color(function))
            p.restore()
            if chord["st"] == "doubt":
                p.setPen(QPen(warn(), 1.8, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box.adjusted(3, 3, -3, -3), 13, 13)
            ink = T["bg"] if current else T["fg"]
            value = chord_value(chord)
            size = min(27, int((wide - 10) / max(2, len(value)) * 1.25))
            text(p, box.adjusted(2, 0, -2, -18), value, max(13, size), ink, 900, True)
            below = f"{roman} · {function}" if roman else ("?" if value == "?" else "вне лада")
            text(p, QRectF(box.x(), box.center().y() + 16, box.width(), 16), below, 11,
                 T["bg"] if current else T["mu"], 700)
            if h > 130:
                text(p, QRectF(box.x(), box.y() + 8, box.width(), 14), model.stamp(chord["start"]), 9,
                     T["bg"] if current else T["mu"], 600)
