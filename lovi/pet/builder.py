"""Конструктор персонажа по желанию: наклейки «кто это» под полем и выезжающая снизу шторка с деталями.
Ничего не обязательно: всё выбранное дописывается к тому, что человек написал сам."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..studio import face, text
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion
from . import marks

# (ключ значка, слово на наклейке, цвет, наклон в градусах)
KINDS = (("Зверёк", "Зверёк", "#FF8A5C", -7), ("Человечек", "Человечек", "#FFC04D", 4), ("Волшебное существо", "Волшебный", "#5DD6A6", -3),
         ("Робот", "Робот", "#6FB4FF", 6), ("Оживший предмет", "Предмет", "#B79BFF", -5))
# (строка шторки, подпись в описании, варианты, сколько можно выбрать)
TRAITS = (("Характер", "Характер", ("весёлый", "ворчливый", "мечтатель", "хитрец", "трудяга", "соня", "смельчак", "стесняшка"), 2),
          ("Занятие", "Занятие", ("варит кофе", "печёт хлеб", "рисует", "пишет музыку", "чинит технику", "путешествует"), 1),
          ("Одежда", "Одежда", ("фартук", "худи", "длинный шарф", "дождевик", "свитер с узором", "плащ"), 3),
          ("Фишки", "Аксессуары", ("круглые очки", "широкая шляпа", "большие наушники", "рюкзак", "бабочка"), 3),
          ("Цвета", "Цвета", ("тёплые осенние", "холодные морские", "нежная пастель", "яркий неон", "природные зелёные"), 1))
# наклейка есть, а своих слов нет: кто будет, решит ИИ, и это видно под полем
LUCKY = {"Зверёк": ("Зверёк будет случайный", "своего"), "Человечек": ("Человечек будет случайный", "своего"),
         "Волшебное существо": ("Волшебное существо будет случайное", "своё"), "Робот": ("Робот будет случайный", "своего"),
         "Оживший предмет": ("Предмет будет случайный", "свой")}
PAPER, INK = "#FBF8F2", "#1B1613"
STUCK = 108             # высота ряда наклеек


class Picks:
    """Что выбрано наклейками и в шторке."""

    def __init__(self):
        self.clear()

    def clear(self):
        self.kind, self.chosen = "", {}

    def flip_kind(self, kind):
        self.kind = "" if kind == self.kind else kind

    def toggle(self, row, word):
        """Ещё раз по выбранному — снять; сверх предела уходит самое давнее."""
        _, label, _, most = TRAITS[row]
        had = self.chosen.get(label, [])
        self.chosen[label] = [w for w in had if w != word] if word in had else (had + [word])[-most:]

    def has(self, row, word):
        return word in self.chosen.get(TRAITS[row][1], [])

    def count(self):
        return sum(len(words) for words in self.chosen.values())

    def describe(self):
        lines = [f"Это: {self.kind}."] if self.kind else []
        lines += [f"{label}: {', '.join(self.chosen[label])}." for _, label, _, _ in TRAITS if self.chosen.get(label)]
        return " ".join(lines)


def die(n):
    """Вырубка наклейки: у каждой своя, в поле 56×56 вокруг центра."""
    path = QPainterPath()
    if n == 0:
        path.addEllipse(QPointF(0, 0), 28, 28)
    elif n == 1:
        path.addRoundedRect(QRectF(-27, -27, 54, 54), 12, 12)
    elif n == 2:                                        # восьмигранная печать
        for i in range(16):
            r, a = (29 if i % 2 == 0 else 23), math.pi * i / 8
            (path.lineTo if i else path.moveTo)(r * math.sin(a), -r * math.cos(a))
        path.closeSubpath()
    elif n == 3:
        for i in range(6):
            a = math.pi * i / 3
            (path.lineTo if i else path.moveTo)(30 * math.sin(a), -30 * math.cos(a))
        path.closeSubpath()
    else:                                               # капля-клякса
        path.moveTo(-1, -28)
        path.cubicTo(18, -30, 31, -16, 27, 1)
        path.cubicTo(32, 18, 17, 31, 0, 27)
        path.cubicTo(-18, 31, -30, 17, -27, 1)
        path.cubicTo(-31, -18, -18, -27, -1, -28)
    return path


class Stickers(QWidget):
    """Пять наклеек «кто это»: под мышью встают ровно и приподнимаются."""
    changed = Signal()

    def __init__(self, parent, picks):
        super().__init__(parent)
        self.picks, self.hot, self.lift = picks, -1, [0.0] * len(KINDS)
        self.setMouseTracking(True)
        self.setAccessibleName("Кто это будет: наклейки")
        self.beat = QTimer(self)
        self.beat.setInterval(16)
        self.beat.timeout.connect(self.tick)

    def spots(self):
        wide = min(96.0, self.width() / len(KINDS))
        left = (self.width() - wide * len(KINDS)) / 2
        return [QRectF(left + n * wide, 0, wide, self.height()) for n in range(len(KINDS))]

    def goal(self, n):
        return 1.0 if n == self.hot else .45 if KINDS[n][0] == self.picks.kind else 0.0

    def stir(self):
        if reduced_motion():
            self.lift = [self.goal(n) for n in range(len(KINDS))]
        else:
            self.beat.start()
        self.update()

    def tick(self):
        self.lift = [v + (self.goal(n) - v) * .28 for n, v in enumerate(self.lift)]
        if all(abs(v - self.goal(n)) < .01 for n, v in enumerate(self.lift)):
            self.lift = [self.goal(n) for n in range(len(KINDS))]
            self.beat.stop()
        self.update()

    def under(self, at):
        return next((n for n, box in enumerate(self.spots()) if box.contains(at)), -1)

    def mouseMoveEvent(self, event):
        hot = self.under(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot >= 0 else Qt.ArrowCursor)
            self.stir()

    def leaveEvent(self, _):
        self.hot = -1
        self.stir()

    def mousePressEvent(self, event):
        n = self.under(event.position())
        if n >= 0:
            self.picks.flip_kind(KINDS[n][0])
            self.stir()
            self.changed.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for n, box in enumerate(self.spots()):
            key, word, colour, tilt = KINDS[n]
            on, up = key == self.picks.kind, self.lift[n]
            p.save()
            p.translate(box.center().x(), 48 - 6 * up)
            p.rotate(tilt * (1 - min(1.0, up * 2)))
            p.scale(1 + .08 * up, 1 + .08 * up)
            shape = die(n)
            for off, alpha in ((5 + 4 * up, 40), (3 + 3 * up, 55)):             # мягкая тень в два слоя
                p.fillPath(shape.translated(0, off), QColor(0, 0, 0, alpha))
            p.setPen(QPen(QColor(T["ac"] if on else PAPER), 8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(shape)
            p.fillPath(shape, QColor(colour))
            art.sign(p, "pc:" + key, QRectF(-17, -17, 34, 34), INK, 1.7)
            wide = QFontMetricsF(face(12, 800)).horizontalAdvance(word) + 16
            pill = QRectF(-wide / 2, 27, wide, 19)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if on else PAPER))
            p.drawRoundedRect(pill, 7, 7)
            text(p, pill, word, 12, T["on"] if on else INK, 800)
            p.restore()


class Drawer(QWidget):
    """Шторка с деталями: выезжает снизу по ссылке «Собрать по деталям»."""
    changed = Signal()
    closed = Signal()

    def __init__(self, parent, picks):
        super().__init__(parent)
        self.picks, self.hot, self.t, self.anim, self.scroll, self.opened = picks, None, 0.0, None, 0.0, False
        self.setMouseTracking(True)
        self.setAccessibleName("Конструктор персонажа")
        self.done = Flat("Готово", "ok", slot=self.close_up, high=34)
        self.done.setParent(self)
        self.hide()

    def chips(self):
        """[(строка, слово, место)], [(подпись, y)], полная высота."""
        metrics, out, labels = QFontMetricsF(face(12.5, 600)), [], []
        left, right, y = 110.0, self.width() - 20.0, 58.0
        for row, (title, _, words, _) in enumerate(TRAITS):
            x = left
            labels.append((title, y))
            for word in words:
                w = metrics.horizontalAdvance(word) + 24
                if x > left and x + w > right:
                    x, y = left, y + 34
                out.append((row, word, QRectF(x, y, w, 28)))
                x += w + 7
            y += 38
        return out, labels, y + 8

    def open_up(self):
        self.opened, self.scroll = True, 0.0
        self.show()
        self.raise_()
        self.run(1.0)

    def close_up(self):
        if self.opened:
            self.opened = False
            self.run(0.0)
            self.closed.emit()

    def run(self, goal):
        if self.anim is not None:
            try:
                self.anim.stop()
            except RuntimeError:        # уже доиграла и удалена
                pass
        if reduced_motion() or not self.parentWidget().isVisible():
            return self.slide(goal)
        self.anim = animate(self, self.t, goal, 340, self.slide, QEasingCurve.OutCubic)

    def slide(self, t):
        self.t = t
        self.place()
        if t <= 0 and not self.opened:
            self.hide()

    def place(self):
        host = self.parentWidget()
        wide = min(760, host.width())
        self.resize(wide, self.height())
        full = self.chips()[2]
        high = int(min(full, host.height() - 8))
        self.setGeometry((host.width() - wide) // 2, round(host.height() - high * self.t), wide, high)
        self.done.move(wide - 18 - self.done.width(), 12)

    def under(self, at):
        at = at + QPointF(0, self.scroll)
        return next(((row, word) for row, word, box in self.chips()[0] if box.contains(at) and at.y() - self.scroll > 50), None)

    def wheelEvent(self, event):
        most = max(0.0, self.chips()[2] - self.height())
        self.scroll = max(0.0, min(most, self.scroll - event.angleDelta().y() / 2))
        self.update()

    def mouseMoveEvent(self, event):
        hot = self.under(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        hit = self.under(event.position())
        if hit:
            self.picks.toggle(*hit)
            self.update()
            self.changed.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        sheet = QRectF(.5, .5, self.width() - 1, self.height() + 30)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(sheet, 26, 26)
        text(p, QRectF(24, 14, 300, 30), "Детали, если хочется", 16, T["fg"], 800, True, LEFT)
        p.setClipRect(QRectF(0, 50, self.width(), self.height() - 50))
        p.translate(0, -self.scroll)
        chips, labels, _ = self.chips()
        for title, y in labels:
            text(p, QRectF(24, y, 80, 28), title, 12, T["mu"], 600, align=LEFT)
        for row, word, box in chips:
            on, hot = self.picks.has(row, word), self.hot == (row, word)
            p.save()
            p.translate(box.center().x(), box.center().y() - (2 if hot and not on else 0))
            p.rotate(-2.5 if on or hot else 0)
            spot = QRectF(-box.width() / 2, -box.height() / 2, box.width(), box.height())
            p.setPen(QPen(QColor(PAPER), 2) if on else Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .08 if hot else 0))
            p.drawRoundedRect(spot, 14, 14)
            text(p, spot, word, 12.5, T["on"] if on else T["fg"], 600)
            p.restore()
