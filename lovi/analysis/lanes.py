"""Нарисованные части «Пульта»: сводка, общая шкала времени, аккорды у бегунка.

Дорожки рисуются один раз в картинку; пока играет музыка, поверх неё двигается только
бегунок и перекрашивается кусок волны."""
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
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


class Stats(QWidget):
    """Пять плашек с общими данными; по каждой можно щёлкнуть."""
    tempo = Signal()
    keys = Signal()
    sound = Signal()
    check = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Общие данные трека")

    def boxes(self):
        weights = (1.0, 1.25, .95, 1.5, 1.0)
        gap, x = 8, 0.0
        unit = (self.width() - gap * 4) / sum(weights)
        out = []
        for w in weights:
            out.append(QRectF(x, 0, unit * w, self.height()))
            x += unit * w + gap
        return out

    def mousePressEvent(self, event):
        signals = (self.tempo, self.keys, None, self.sound, self.check)
        for box, signal in zip(self.boxes(), signals):
            if signal and box.contains(event.position()):
                signal.emit()

    def paintEvent(self, _):
        p = painter(self)
        r = self.result
        if not r:
            return
        bpm, a4 = r["bpm"], r["a4"]
        keys = [x["val"] for x in r["parts"] if x["val"] != "?"]
        moves = len(model.changes(r))
        found = model.issues(r)
        alt = next((v for v in bpm["alt"] if v != bpm["val"]), "")
        where = "?" if not keys else model.key_title(keys[0]) if not moves else f"{keys[0]} → {keys[-1]}"
        note = (f"модуляций: {moves}" if moves else "без модуляций") + f" · отклонений: {len(r.get('devs', []))}"
        peak = f"пик {r['peak']:+.1f} dB · клиппинг: {len(r['clips'])} · стерео {r['corr']:+.2f}"
        tiles = (("ТЕМП", f"{bpm['val']} BPM",
                  f"или {alt}? · {r.get('size', 4)}/4" if bpm["st"] == "doubt" else
                  f"{r.get('size', 4)}/4 · {model.STATES[bpm['st']]}", bpm["st"] == "doubt"),
                 ("ТОНАЛЬНОСТЬ", where, note, False),
                 ("СТРОЙ A4", f"{a4['val']} Гц", model.STATES[a4["st"]], a4["st"] == "doubt"),
                 ("ГРОМКОСТЬ", "—" if r["lufs"] is None else f"{r['lufs']} LUFS", peak,
                  r["peak"] > -1 or bool(r["clips"])),
                 ("ПРОВЕРИТЬ", f"{len(found)}" if found else "всё ✓",
                  "нажми, чтобы пройти" if found else "сомнений нет", bool(found)))
        align = Qt.AlignLeft | Qt.AlignVCenter
        for i, (box, (title, value, small, bad)) in enumerate(zip(self.boxes(), tiles)):
            card(p, box, 18)
            inside = box.adjusted(15, 0, -12, 0)
            text(p, QRectF(inside.x(), 9, inside.width(), 15), title, 10, T["mu"], 800, align=align)
            text(p, QRectF(inside.x(), 27, inside.width(), 24), value, 16,
                 warn() if bad else None, 800, True, align, elide=True)
            text(p, QRectF(inside.x(), 53, inside.width(), 15), small, 10, T["mu"], 500,
                 align=align, elide=True)
            if i == 3 and box.width() > 250:  # маленький спектр справа от громкости
                bins = r["spectrum"]
                left, wide = box.right() - 108, 96
                p.setPen(Qt.NoPen)
                p.setBrush(tint(T["ac"], 210))
                for k, level in enumerate(bins):
                    high = 2 + level * 38
                    p.drawRoundedRect(QRectF(left + k * wide / len(bins), 48 - high,
                                             wide / len(bins) - 1, high), 1, 1)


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
