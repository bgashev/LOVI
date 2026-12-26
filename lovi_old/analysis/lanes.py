"""Нарисованные части «Пульта»: сводка, общая шкала времени, аккорды у бегунка.

Дорожки рисуются один раз в картинку; пока играет музыка, поверх неё двигается только
бегунок и перекрашивается кусок волны."""
import math

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..studio import card, face, rounded, text
from ..toolparts import painter
from ..voiceparts import cool, fill, pick
from ..widgets import T
from . import harmony, model
from .icons import draw, glass

LEFT, PAD = 128, 14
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
    """Общие данные одной плашкой: темп и размер, тональность, строй, громкость и «проверить».
    Каждое число со стеклянной иллюстрацией; по месту можно щёлкнуть."""
    tempo = Signal()
    keys = Signal()
    sound = Signal()
    check = Signal()
    HIGH = 76
    GLYPHS = ("bolt", "notes", "aim", "level", "check")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Общие данные трека")

    def boxes(self):
        """Пять мест внутри плашки: поровну по ширине."""
        inner = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        unit = inner.width() / 5
        return [QRectF(inner.x() + i * unit, inner.y(), unit, inner.height()) for i in range(5)]

    def mousePressEvent(self, event):
        for box, signal in zip(self.boxes(), (self.tempo, self.keys, self.sound, self.sound,
                                              self.check)):
            if box.contains(event.position()):
                signal.emit()

    def cents(self):
        try:
            return 1200 * math.log2(float(self.result["a4"]["val"]) / 440)
        except (TypeError, ValueError):
            return 0.0

    def tiles(self):
        """[(число, пояснение, тревожно)] для пяти мест."""
        r = self.result
        bpm, a4 = r["bpm"], r["a4"]
        keys = [x["val"] for x in r["parts"] if x["val"] != "?"]
        moves, devs = len(model.changes(r)), len(r.get("devs", []))
        found = model.issues(r)
        size = r.get("size") or 4
        sizes = [m["val"] for m in r.get("meters", []) if m["val"] != "?"]
        meter = f"{size}/4"
        if sizes and len(set(sizes)) > 1:
            meter = " → ".join(dict.fromkeys(sizes))
        alt = next((v for v in bpm["alt"] if v != bpm["val"]), "")
        if not keys:
            key = "?"
        elif moves:
            key = f"{keys[0]} → {keys[-1]}"
        else:
            key = model.key_title(keys[0])
        note = (f"модуляций: {moves}" if moves else "без модуляций") + \
            (f" · отклонений: {devs}" if devs else "")
        cents = round(self.cents())
        tune = f"{cents:+d} ц · " if cents else ""
        peak = f"пик {r['peak']:+.1f} dB" + (f" · клиппинг: {len(r['clips'])}" if r["clips"] else "")
        return ((f"{bpm['val']} BPM", f"или {alt}? · {meter}" if bpm["st"] == "doubt" else
                 f"{meter} · {model.STATES[bpm['st']]}", bpm["st"] == "doubt"),
                (key, note, False),
                (f"{a4['val']} Гц", tune + "строй · " + model.STATES[a4["st"]], a4["st"] == "doubt"),
                (f"{'—' if r['lufs'] is None else r['lufs']} LUFS", peak,
                 r["peak"] > -1 or bool(r["clips"])),
                ((f"{len(found)} {'сомнение' if len(found) == 1 else 'сомнения' if len(found) < 5 else 'сомнений'}")
                 if found else "всё ✓", "нажми, чтобы пройти" if found else "сомнений нет", False))

    def paintEvent(self, _):
        p = painter(self)
        if not self.result:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)
        align = Qt.AlignLeft | Qt.AlignVCenter
        found = bool(model.issues(self.result))
        for i, (box, tile) in enumerate(zip(self.boxes(), self.tiles())):
            value, small, bad = tile
            if i == 4 and found:     # есть что проверить: место зовёт нажать, контур вполсилы акцента
                p.setPen(pick(1.2))
                p.setBrush(fill())
                p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            glass(p, QRectF(box.x() + 10, box.center().y() - 23, 46, 46), self.GLYPHS[i])
            x = box.x() + 68
            wide = box.right() - x - 8
            size = 17
            while size > 12 and QFontMetricsF(face(size, 800, True)).horizontalAdvance(value) > wide:
                size -= 1
            text(p, QRectF(x, box.center().y() - 21, wide, 22), value, size, None, 800, True, align,
                 elide=True)
            text(p, QRectF(x, box.center().y() + 2, wide, 16), small, 11, warn() if bad else T["mu"],
                 500, align=align, elide=True)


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
        self.follows = True   # едет ли окно за бегунком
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
        sung = bool(self.result and self.result.get("sung"))
        flex = max(48, h - (156 if moves else 118) - (50 if sung else 0))
        if flex < 96:  # низкое окно: темп уезжает в подпись, дорожкам достаётся место
            wave, func, tempo = flex * .5, flex * .5 + 4, 0
        else:
            wave, func = flex * .34, flex * .38
            tempo = flex - wave - func
        rows, y = {}, 10.0
        for name, high, gap in (("sections", 38, 6), ("wave", wave, 6),
                                ("mods", 34 if moves else 0, 4 if moves else 0),
                                ("parts", 34, 8), ("chords", func, 6),
                                ("voice", 40 if sung else 0, 6 if sung else 0),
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
        if self.follows and not self.drag and (t > self.start + self.span * .97 or t < self.start) \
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
        if name in ("wave", "tempo", "sections", "voice"):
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
        if item is self.selected:     # выбранное: тонкий контур вполсилы акцента, без рамки
            p.setPen(pick(1.6))
            p.drawRoundedRect(box.adjusted(-2.5, -2.5, 2.5, 2.5), radius + 2.5, radius + 2.5)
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
        for name, label, glyph in (("sections", "РАЗДЕЛЫ", "near"), ("wave", "ВЕСЬ ТРЕК", "wave"),
                                   ("mods", "МОДУЛЯЦИИ", "move"), ("parts", "ТОНАЛЬНОСТЬ", "notes"),
                                   ("chords", "АККОРДЫ", "level"), ("voice", "ГОЛОС", "mic"),
                                   ("tempo", "ТЕМП·МЕТР", "bolt")):
            top, high = rows[name]
            if not high:
                continue
            mid = top + min(high, 36) / 2
            chip = QRectF(14, mid - 11, 22, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(chip, 8, 8)
            draw(p, glyph, chip.adjusted(4.5, 4.5, -4.5, -4.5), QColor(T["fg"]))
            text(p, QRectF(44, mid - 10, LEFT - 48, 20), label, 10, T["mu"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)

        top, high = rows["sections"]
        keep = self.start, self.span
        self.start, self.span = 0.0, total       # две верхние дорожки — весь трек
        seen = {}
        for n, (a, b, name, letter) in enumerate(r.get("sections", [])):
            again = seen.get(letter)
            seen.setdefault(letter, name)
            fillc = cool()
            left, right = max(self.x(a), LEFT), min(self.x(b), self.width() - PAD)
            if right - left < 3:
                continue
            box = QRectF(left + .5, top, right - left - 1.5, high)
            p.setPen(Qt.NoPen)
            p.setBrush(fillc)
            p.drawRoundedRect(box, 10, 10)
            if again:      # такая же музыка уже была: штриховая рамка и ссылка на первое место
                p.setPen(QPen(tint(T["ac"], 150), 1.4, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 9, 9)
            p.save()
            p.setClipRect(box)
            sub = f"↺ как {again}" if again else ""
            wide = QFontMetricsF(face(11, 800)).horizontalAdvance(name)
            if wide > box.width() - 6:
                name = SHORT.get(name.split()[0], "")
            text(p, QRectF(box.x(), box.y() + (3 if sub else 0), box.width(), high / 2 + (2 if sub else high / 2)),
                 name, 11, None, 800)
            if sub and box.width() > 64:
                text(p, QRectF(box.x(), box.y() + high / 2, box.width(), high / 2 - 2), sub, 9, T["mu"], 600)
            p.restore()

        # волна: серая в основе, цветная отдельным слоем для сыгранной части
        top, high = rows["wave"]
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(LEFT - 4, top - 3, self.track() + 8, high + 6), 12, 12)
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

        top, high = rows["voice"]
        if high:
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(LEFT - 4, top, self.track() + 8, high), 12, 12)
            sung = r.get("sung") or []
            for (a, b, *_), share in zip(r.get("sections", []), sung):
                left, right = max(self.x(a), LEFT), min(self.x(b), self.width() - PAD)
                if right - left < 3:
                    continue
                box = QRectF(left + 1, top + 5, right - left - 2, high - 10)
                p.setPen(Qt.NoPen)
                if share >= .12:
                    p.setBrush(tint(T["ac"], int(90 + 110 * min(1.0, share * 1.5))))
                    p.drawRoundedRect(box, 9, 9)
                elif box.width() > 46:
                    text(p, box, "минус", 10, T["mu"], 600)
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
            text(p, QRectF(44, top + 22, LEFT - 48, 12), spread + " BPM", 9, T["mu"], 500,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
        before = None
        for item in r.get("meters", []):
            if item["val"] != "?" and before is not None and item["val"] != before and high:
                at = self.x(item["start"])
                if LEFT <= at <= self.width() - PAD:
                    p.setPen(QPen(function_color("D"), 2))
                    p.drawLine(QPointF(at, top), QPointF(at, top + high))
                    chip = QRectF(at + 5, top + high / 2 - 12, 18 + 8 * len(item["val"]), 24)
                    p.setPen(Qt.NoPen)
                    p.setBrush(function_color("D"))
                    p.drawRoundedRect(chip, 9, 9)
                    text(p, chip, "→ " + item["val"], 11, "#FFFFFF", 800)
            if item["val"] != "?":
                before = item["val"]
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
