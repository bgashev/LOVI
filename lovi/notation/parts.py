"""Кнопки и плашки редактора."""
import sys

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..analysis.icons import IconButton, draw
from ..parts import font
from ..smart import halt
from ..studio import card, face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion
from . import glyphs


EDGE, INNER = 13, 9          # скругление плашек и кнопок внутри них: строго, без капсул


class Tool(QAbstractButton):
    """Квадратная кнопка общей плашки со своим рисунком."""

    def __init__(self, kind, tip, slot, parent, key=""):
        super().__init__(parent)
        self.kind, self.on = kind, False
        self.setToolTip(tip + (f"  ·  {key}" if key else ""))
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda _=False: slot())

    def set_on(self, on):
        if on != self.on:
            self.on = on
            self.update()

    def sizeHint(self):
        return QSize(40, 40)

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.on or self.underMouse() and self.isEnabled():
            p.setPen(Qt.NoPen)
            fill = QColor(T["card"])
            if not self.on:
                fill.setAlpha(140)
            p.setBrush(fill)
            p.drawRoundedRect(rect, INNER, INNER)
        ink = QColor(T["ac"] if self.on and self.kind == "pen" else T["fg"])
        if not self.isEnabled():
            ink.setAlpha(80)
        self.sign(p, QRectF(self.rect()), ink)

    def sign(self, p, box, ink):
        c, kind = box.center(), self.kind
        pen = QPen(ink, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.save()
        if kind.startswith("note"):
            level = int(kind[4:])
            path = glyphs.note(level)
            size = .023 if level else .03
            own = path.boundingRect()
            p.translate(c.x() - own.center().x() * size, c.y() - own.center().y() * size)
            p.scale(size, size)
            p.fillPath(path, ink)
        elif kind in ("flat", "sharp", "natural", "rest4"):
            path = glyphs.shape(kind)
            own, size = path.boundingRect(), .028 if kind != "rest4" else .026
            p.translate(c.x() - own.center().x() * size, c.y() - own.center().y() * size)
            p.scale(size, size)
            p.fillPath(path, ink)
        elif kind in ("cclef3", "cclef4"):
            path = glyphs.alto()
            size = 17 / path.boundingRect().height()
            line = c.y() + (0 if kind == "cclef3" else -4.25)     # середина знака стоит на линейке «до»
            p.setPen(QPen(ink, 1))
            for n in range(-2, 3):
                p.drawLine(QPointF(c.x() - 12, c.y() + n * 4.25), QPointF(c.x() + 12, c.y() + n * 4.25))
            p.setPen(Qt.NoPen)
            p.translate(c.x() - path.boundingRect().center().x() * size, line)
            p.scale(size, size)
            p.fillPath(path, ink)
        elif kind in ("gclef", "fclef"):
            path = glyphs.shape(kind)
            own = path.boundingRect()
            size = 27 / own.height() if kind == "gclef" else 18 / own.height()
            p.translate(c.x() - own.center().x() * size, c.y() - own.center().y() * size)
            p.scale(size, size)
            p.fillPath(path, ink)
        elif kind.startswith("dyn:"):
            font = face(16 if len(kind) < 7 else 14, 800)
            font.setItalic(True)
            p.setPen(ink)
            p.setFont(font)
            p.drawText(box, Qt.AlignCenter, kind[4:])
        elif kind.startswith("say:"):
            p.setPen(ink)
            p.setFont(face(13, 700))
            p.drawText(box, Qt.AlignCenter, kind[4:])
        elif kind in ("cresc", "dim"):
            p.setPen(pen)
            way = 1 if kind == "cresc" else -1
            p.drawPolyline([c + QPointF(9 * way, -5), c + QPointF(-9 * way, 0), c + QPointF(9 * way, 5)])
        elif kind in ("stacc", "ten", "acc", "marc", "ferm", "arp", "trill", "mord", "prall", "turn", "grace", "trem", "breath", "gliss"):
            self.ornament(p, c, ink, pen)
        elif kind in ("repeat1", "repeat2"):
            p.scale(1, 1)
            way = 1 if kind == "repeat1" else -1
            p.setPen(QPen(ink, 3))
            p.drawLine(c + QPointF(-6 * way, -9), c + QPointF(-6 * way, 9))
            p.setPen(QPen(ink, 1.4))
            p.drawLine(c + QPointF(-1.5 * way, -9), c + QPointF(-1.5 * way, 9))
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            for y in (-3, 3):
                p.drawEllipse(c + QPointF(4 * way, y), 1.9, 1.9)
        elif kind == "bar2":
            p.setPen(QPen(ink, 1.6))
            p.drawLine(c + QPointF(-2.5, -9), c + QPointF(-2.5, 9))
            p.drawLine(c + QPointF(2.5, -9), c + QPointF(2.5, 9))
        elif kind in ("volta1", "volta2"):
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawPolyline([c + QPointF(-10, 8), c + QPointF(-10, -8), c + QPointF(11, -8)])
            p.setFont(face(12, 800))
            p.drawText(box.translated(0, 3), Qt.AlignCenter, kind[-1] + ".")
        elif kind == "segno":
            p.setPen(QPen(ink, 2.4, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            path = QPainterPath(c + QPointF(4, -5))
            path.cubicTo(c + QPointF(-1, -11), c + QPointF(-8, -5), c + QPointF(0, 0))
            path.cubicTo(c + QPointF(8, 5), c + QPointF(1, 11), c + QPointF(-4, 5))
            p.drawPath(path)
            p.setPen(QPen(ink, 1.4))
            p.drawLine(c + QPointF(7, -9), c + QPointF(-7, 9))
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawEllipse(c + QPointF(-7, -1), 1.6, 1.6)
            p.drawEllipse(c + QPointF(7, 1), 1.6, 1.6)
        elif kind == "coda":
            p.setPen(QPen(ink, 1.8))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 6, 7.5)
            p.drawLine(c + QPointF(0, -11), c + QPointF(0, 11))
            p.drawLine(c + QPointF(-10, 0), c + QPointF(10, 0))
        elif kind in ("line", "sheet"):
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            if kind == "sheet":
                p.drawPolyline([c + QPointF(*d) for d in ((-7, -9), (3, -9), (7, -5), (7, 9), (-7, 9), (-7, -9))])
            else:
                p.drawPolyline([c + QPointF(*d) for d in ((8, -7), (8, 2), (-7, 2))])
                p.drawPolyline([c + QPointF(*d) for d in ((-3, -2), (-7, 2), (-3, 6))])
        elif kind == "pedal":
            p.setPen(pen)
            p.drawPolyline([c + QPointF(-11, -4), c + QPointF(-11, 4), c + QPointF(-3, 4), c + QPointF(0, -4),
                            c + QPointF(3, 4), c + QPointF(11, 4), c + QPointF(11, -4)])
        elif kind == "signs":
            font = face(17, 800)
            font.setItalic(True)
            p.setPen(ink)
            p.setFont(font)
            p.drawText(box.translated(-4, -1), Qt.AlignCenter, "f")
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([c + QPointF(11, -5), c + QPointF(3, -1), c + QPointF(11, 3)])
        elif kind == "dot":
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawEllipse(c, 3, 3)
        elif kind in ("tie", "slur"):
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            lift = 7 if kind == "slur" else 4
            path = QPainterPath(QPointF(c.x() - 11, c.y() + 1))
            path.cubicTo(c.x() - 5, c.y() - lift, c.x() + 5, c.y() - lift, c.x() + 11, c.y() + 1)
            p.drawPath(path)
            if kind == "tie":
                p.setPen(Qt.NoPen)
                p.setBrush(ink)
                p.drawEllipse(QPointF(c.x() - 11, c.y() + 6), 3.2, 2.5)
                p.drawEllipse(QPointF(c.x() + 11, c.y() + 6), 3.2, 2.5)
        elif kind == "tuplet":
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawPolyline([QPointF(c.x() - 12, c.y() + 1), QPointF(c.x() - 12, c.y() - 3), QPointF(c.x() - 6, c.y() - 3)])
            p.drawPolyline([QPointF(c.x() + 12, c.y() + 1), QPointF(c.x() + 12, c.y() - 3), QPointF(c.x() + 6, c.y() - 3)])
            p.setFont(face(14, 800))
            p.drawText(box.translated(0, -2), Qt.AlignCenter, "3")
        elif kind.startswith("voice"):
            p.setPen(ink)
            p.setFont(face(14, 800))
            p.drawText(box, Qt.AlignCenter, kind[5:])
        elif kind == "pen":
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPolygon([c + QPointF(*d) for d in ((-9, 9), (-7, 3), (4, -8), (8, -4), (-3, 7))])
            p.drawLine(c + QPointF(1, -5), c + QPointF(5, -1))
        else:
            draw(p, kind, QRectF(c.x() - 10, c.y() - 10, 20, 20), ink)
        p.restore()


    def ornament(self, p, c, ink, pen):
        kind = self.kind
        thin = QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        solid = kind in ("stacc", "ferm")
        head = c + QPointF(0, 6)
        if kind in ("stacc", "ten", "acc", "marc", "ferm"):
            p.setPen(Qt.NoPen)                              # маленькая нота снизу: видно, что это про ноту
            soft = QColor(ink)
            soft.setAlpha(ink.alpha() // 3)
            p.setBrush(soft)
            p.drawEllipse(head, 5, 3.8)
        p.setPen(Qt.NoPen if kind == "stacc" else thin)
        p.setBrush(ink if solid else Qt.NoBrush)
        top = c + QPointF(0, -6)
        if kind == "stacc":
            p.drawEllipse(top, 2.4, 2.4)
        elif kind == "ten":
            p.setPen(pen)
            p.drawLine(top + QPointF(-6, 0), top + QPointF(6, 0))
        elif kind == "acc":
            p.drawPolyline([top + QPointF(-7, -4), top + QPointF(7, 0), top + QPointF(-7, 4)])
        elif kind == "marc":
            p.drawPolyline([top + QPointF(-4, 5), top + QPointF(0, -5), top + QPointF(4, 5)])
        elif kind == "ferm":
            p.setBrush(Qt.NoBrush)
            p.drawArc(QRectF(top.x() - 8, top.y() - 6, 16, 15), 0, 180 * 16)
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawEllipse(top + QPointF(0, 0), 1.9, 1.9)
        elif kind in ("arp", "prall", "mord"):
            path = QPainterPath()
            if kind == "arp":
                path.moveTo(c + QPointF(0, 10))
                for k in range(4):
                    y = 10 - k * 5
                    path.cubicTo(c + QPointF(5, y - 1.5), c + QPointF(-5, y - 3.5), c + QPointF(0, y - 5))
            else:
                path.moveTo(c + QPointF(-10, 3))
                for x, y in ((-6, -3), (-2, 3), (2, -3), (6, 3), (10, -3)):
                    path.lineTo(c + QPointF(x, y))
            p.setPen(pen)
            p.drawPath(path)
            if kind == "mord":
                p.drawLine(c + QPointF(0, -8), c + QPointF(0, 8))
        elif kind == "trill":
            font = face(16, 800)
            font.setItalic(True)
            p.setPen(ink)
            p.setFont(font)
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, "tr")
        elif kind == "trem":
            p.setPen(QPen(ink, 1.5))
            p.drawLine(c + QPointF(0, -10), c + QPointF(0, 10))
            p.setPen(QPen(ink, 2.6, Qt.SolidLine, Qt.FlatCap))
            for y in (-4, 1, 6):
                p.drawLine(c + QPointF(-6, y + 1.5), c + QPointF(6, y - 1.5))
        elif kind == "breath":
            font = face(26, 800)
            p.setPen(ink)
            p.setFont(font)
            p.drawText(QRectF(self.rect()).translated(0, -2), Qt.AlignCenter, ",")
        elif kind == "gliss":
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawEllipse(c + QPointF(-9, 6), 4, 3.2)
            p.drawEllipse(c + QPointF(9, -6), 4, 3.2)
            p.setPen(QPen(ink, 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(c + QPointF(-4, 3), c + QPointF(4, -3))
        elif kind == "turn":
            path = QPainterPath(c + QPointF(-8, 3))
            path.cubicTo(c + QPointF(-13, -7), c + QPointF(-3, -8), c + QPointF(0, 0))
            path.cubicTo(c + QPointF(3, 8), c + QPointF(13, 7), c + QPointF(8, -3))
            p.setPen(pen)
            p.drawPath(path)
        elif kind == "grace":
            p.translate(c.x() - 4, c.y() + 6)
            p.scale(.019, .019)
            p.fillPath(glyphs.note(3), ink)
            p.setPen(QPen(ink, 90))
            p.drawLine(QPointF(120, -330), QPointF(560, -640))


class Signs(QWidget):
    """Панель знаков: раздел слева, его кнопки справа."""
    asked = Signal(str)
    SETS = (
        ("Оттенки", [(f"dyn:{d}", d, d) for d in ("ppp", "pp", "p", "mp", "mf", "f", "ff", "fff", "sfz")] +
         [("cresc", "Громче: вилочка", "<"), ("dim", "Тише: вилочка", ">")]),
        ("Штрихи", [("stacc", "Стаккато", "Shift+S"), ("ten", "Тенуто", "Shift+N"), ("acc", "Акцент", "Shift+V"),
                    ("marc", "Маркато", "Shift+O"), ("ferm", "Фермата", ""), ("arp", "Арпеджиато", ""), ("trill", "Трель", ""),
                    ("mord", "Мордент", ""), ("prall", "Пралльтриллер", ""), ("turn", "Группетто", ""), ("trem", "Тремоло", ""), ("breath", "Дыхание: цезура после ноты", ""),
                    ("gliss", "Глиссандо к следующей ноте", ""),
                    ("grace", "Форшлаг: сверху, снизу, убрать", "")]),
        ("Рука", [(f"say:{n}", f"Палец {n}", f"Alt+{n}") for n in range(1, 6)] +
         [("say:авто", "Подобрать пальцы: выбранному или всему", ""), ("say:нет", "Убрать пальцы", ""),
          ("pedal", "Педаль", "P"), ("say:8va", "Октавой выше", ""), ("say:8vb", "Октавой ниже", ""),
          ("gclef", "Скрипичный ключ с этого такта", ""), ("fclef", "Басовый ключ с этого такта", ""),
          ("cclef3", "Альтовый ключ с этого такта", ""), ("cclef4", "Теноровый ключ с этого такта", "")]),
        ("Форма", [("repeat1", "Реприза: начало", ""), ("repeat2", "Реприза: конец", ""), ("volta1", "Первая вольта", ""),
                   ("volta2", "Вторая вольта", ""), ("bar2", "Двойная черта: конец раздела", ""), ("segno", "Сеньо", ""), ("say:D.S.", "От сеньо", ""),
                   ("say:D.C.", "С начала", ""), ("say:Fine", "Fine: здесь конец", ""),
                   ("coda", "Кода: сюда прыгаем", ""), ("say:→", "К коде: отсюда прыгаем", ""),
                   ("line", "С этого такта новая строка", ""), ("sheet", "С этого такта новая страница", ""),
                   ("in", "Вставить такт", ""), ("out", "Убрать такты", "")]),
        ("Текст", [("say:♩=", "Темп отсюда", ""), ("say:rit.", "Замедляя", ""), ("say:a t.", "a tempo", ""),
                   ("say:ля-", "Слова под нотами: строка с дефисами между слогами", ""),
                   ("say:Аа", "Любая надпись", ""), ("say:Cm7", "Аккорд", ""), ("say:[A]", "Раздел", "")]))

    def __init__(self, parent):
        super().__init__(parent)
        from ..voiceparts import Segments
        self.tabs = Segments([(name, name) for name, _ in self.SETS], self.SETS[0][0], 84, 40, True)
        self.tabs.setParent(self)
        self.tabs.changed.connect(lambda _: self.arrange())
        self.sets = {name: [Tool(kind, tip, lambda kind=kind: self.asked.emit(kind), self, key) for kind, tip, key in tools]
                     for name, tools in self.SETS}
        self.hide()

    def arrange(self):
        self.tabs.move(0, 3)
        x = self.tabs.width() + 10
        now = self.sets[self.tabs.key()]
        cell = max(32, min(48, (self.width() - x - 8) // max(11, len(now))))
        for name, tools in self.sets.items():
            for n, item in enumerate(tools):
                item.setVisible(name == self.tabs.key())
                item.setGeometry(int(x + 4 + n * cell), 4, int(cell), 38)
        self.box = QRectF(x, 0, len(now) * cell + 8, 46)
        self.update()

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(self.box, 23, 23)


class NoteCard(QWidget):
    """Плашка у выбранной ноты."""
    asked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.title = ""
        self.tools = [Tool(kind, tip, lambda name=name: self.asked.emit(name), self, key) for kind, tip, name, key in (
            ("down", "Октавой ниже", "octave-", "Ctrl+↓"), ("up", "Октавой выше", "octave+", "Ctrl+↑"),
            ("hands", "В другую руку", "hand", "H"), ("bin", "Удалить", "drop", "Del"))]
        self.name = IconButton("", "", lambda: self.asked.emit("respell"), "flat", self)
        self.name.setToolTip("Записать другим именем: до-диез или ре-бемоль")
        self.name.setFocusPolicy(Qt.NoFocus)
        self.hide()

    def show_at(self, title, spot, area):
        self.name.setText(title)
        wide = self.name.sizeHint().width()
        w, h = wide + 4 * 38 + 14, 48
        x = max(area.left() + 6, min(area.right() - w - 6, spot.center().x() - w / 2))
        y = spot.top() - h - 34
        if y < area.top() + 4:
            y = spot.bottom() + 34
        self.name.setGeometry(5, 5, wide, 38)
        for n, item in enumerate(self.tools):
            item.setGeometry(wide + 7 + n * 38, 5, 38, 38)
        self.setGeometry(int(x), int(y), w, h)
        self.show()
        self.raise_()
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()), 24)


def tiny(kind):
    """Рисунок для строки меню или «Пьесы»: (p, QRectF, цвет)."""
    def sign(p, box, tone):
        p.save()
        p.translate(box.topLeft())
        p.scale(box.width() / 24, box.height() / 24)
        ink = QColor(tone)
        pen = QPen(ink, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        line = lambda *points: p.drawPolyline([QPointF(*q) for q in points])

        def word(value, size=8.5, y=13):
            p.setFont(face(1, 800))
            font = p.font()
            font.setPixelSize(int(size))
            p.setFont(font)
            p.drawText(QRectF(-4, y, 32, 11), Qt.AlignCenter, value)
        if kind == "scan":
            for x, y in ((4, 4), (20, 4), (20, 20), (4, 20)):
                dx, dy = (4 if x == 4 else -4), (4 if y == 4 else -4)
                line((x, y + dy), (x, y), (x + dx, y))
            line((7, 12), (17, 12))
        elif kind in ("new", "pdf", "png", "xml"):
            line((13, 3), (6, 3), (6, 21 if kind == "new" else 11))
            line((13, 3), (18, 8), (18, 21 if kind == "new" else 11))
            line((13, 3), (13, 8), (18, 8))
            if kind == "new":
                line((6, 21), (18, 21))
                line((12, 12), (12, 18))
                line((9, 15), (15, 15))
            else:
                word({"pdf": "PDF", "png": "PNG"}.get(kind, "</>"), 9)
        elif kind == "open":
            line((3, 19), (3, 5), (9, 5), (11, 8), (19, 8), (19, 11))
            line((3, 19), (6.5, 11), (22, 11), (18.5, 19), (3, 19))
        elif kind in ("save", "saveas"):
            line((4, 4), (16, 4), (20, 8), (20, 20), (4, 20), (4, 4))
            line((8, 4), (8, 9), (15, 9), (15, 4))
            if kind == "save":
                line((8, 20), (8, 14), (16, 14), (16, 20))
            else:
                line((8, 17), (9, 14), (14, 12.5), (16, 14.5), (11, 17), (8, 17))
        elif kind == "midi":
            p.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
            for x in (9, 15):
                line((x, 12), (x, 19))
            p.setBrush(ink)
            for x in (7.6, 13.6):
                p.drawRect(QRectF(x, 5, 2.8, 7))
        elif kind == "sound":
            p.setBrush(ink)
            p.drawEllipse(QRectF(5, 15, 6.5, 5))
            line((11.2, 17), (11.2, 4), (18, 7), (18, 10.5))
        elif kind == "wave":
            for x, y in ((4, 3), (8, 6), (12, 9), (16, 5), (20, 2)):
                line((x, 12 - y), (x, 12 + y))
        elif kind == "key":
            for x in (9, 15):
                line((x, 5), (x, 21))
            for y in (9.5, 15.5):
                p.setPen(QPen(ink, 2.8, Qt.SolidLine, Qt.FlatCap))
                line((5, y + 1.2), (19, y - 1.8))
        elif kind == "meter":
            word("3", 13, 0)
            word("4", 13, 12)
        elif kind == "bpm":
            line((8.5, 20), (6.5, 20), (10, 4), (14, 4), (17.5, 20), (8.5, 20))
            line((12, 16), (18, 6))
        elif kind == "bars":
            for y in (7, 12, 17):
                p.setPen(QPen(ink, 1.1))
                line((3, y), (21, y))
            p.setPen(pen)
            for x in (3, 12, 21):
                line((x, 6), (x, 18))
        elif kind == "shift":
            line((8, 20), (8, 5))
            line((4, 9), (8, 5), (12, 9))
            line((16, 4), (16, 19))
            line((12.5, 15), (16, 19), (19.5, 15))
        elif kind == "pickup":
            line((14, 5), (14, 19))
            p.setBrush(ink)
            p.drawEllipse(QRectF(4, 14, 6, 4.6))
            p.setBrush(Qt.NoBrush)
            line((9.6, 16), (9.6, 5))
            p.setPen(QPen(ink, 1.1))
            line((17, 9), (21, 9))
            line((17, 15), (21, 15))
        elif kind == "row":
            for y in (6, 12, 18):
                line((4, y), (20, y))
            line((12, 3), (12, 21))
        elif kind == "size":
            p.setBrush(ink)
            p.drawEllipse(QRectF(3, 15, 5, 4))
            p.drawEllipse(QRectF(12, 13.5, 7.5, 6))
            line((7.6, 17), (7.6, 9))
            line((19, 16.5), (19, 4))
        elif kind in ("band", "mix", "print", "parts", "scan"):
            if kind == "band":
                for x, y, r in ((8, 9, 2.8), (16, 9, 2.8)):
                    p.drawEllipse(QPointF(x, y), r, r)
                line((3.5, 19), (4.5, 15), (8, 14), (11.5, 15), (12, 17), (12.5, 15), (16, 14), (19.5, 15), (20.5, 19))
            elif kind == "mix":
                for x, y in ((6, 9), (12, 15), (18, 7)):
                    line((x, 4), (x, 20))
                    p.drawEllipse(QPointF(x, y), 2.4, 2.4)
            elif kind == "print":
                line((7, 9), (7, 3), (17, 3), (17, 9))
                line((7, 17), (4, 17), (4, 9), (20, 9), (20, 17), (17, 17))
                line((7, 14), (17, 14), (17, 21), (7, 21), (7, 14))
            else:
                line((8, 3), (17, 3), (21, 7), (21, 16))
                line((4, 7), (13, 7), (16, 10), (16, 21), (4, 21), (4, 7))
        elif kind in ("check", "blank"):
            if kind == "check":
                line((5, 12.5), (10, 17.5), (19, 7))
        elif kind == "strings":
            path = QPainterPath(QPointF(12, 9))
            path.cubicTo(17, 8, 16.5, 12.5, 14.8, 13.8)
            path.cubicTo(18.5, 15.5, 17.5, 22, 12, 22)
            path.cubicTo(6.5, 22, 5.5, 15.5, 9.2, 13.8)
            path.cubicTo(7.5, 12.5, 7, 8, 12, 9)
            p.drawPath(path)
            line((12, 9), (12, 2))
            line((10.3, 3.5), (13.7, 3.5))
            line((10, 18), (14, 18))
        elif kind == "space":
            draw(p, "hall", QRectF(0, 0, 24, 24), ink)
        p.restore()
    return sign


class Transport(QWidget):
    """Пульт сверху: в начало, играть, по кругу, метроном, темп разучивания и время."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        flat = lambda icon, tip, slot: self.dress(IconButton(icon, "", slot, "flat", self), tip)
        self.first = flat("prev", "В начало  ·  Home", page.rewind)
        self.play = self.dress(IconButton("play", "", page.toggle, "go", self), "Играть  ·  Пробел")
        self.loop = flat("loop", "По кругу: выбранное или вся пьеса  ·  L", page.toggle_loop)
        self.click = flat("metro", "Метроном  ·  M", page.toggle_click)
        self.rec = flat("rec", "Записать с MIDI-клавиатуры", page.toggle_rec)
        self.mix = flat("mix", "Микшер: громкость инструментов", page.toggle_mixer)
        self.pace = self.dress(IconButton("", "×1", page.next_pace, "flat", self), "Медленнее, чтобы разучить")
        self.wide = True
        self.can_rec = sys.platform == "win32"               # клавиатуру умеем слушать только на Windows
        self.rec.setVisible(self.can_rec)

    @staticmethod
    def dress(item, tip):
        item.corner = 11 if item.look == "go" else INNER
        item.setToolTip(tip)
        item.setAccessibleName(tip.partition("  ·")[0])
        item.setFocusPolicy(Qt.NoFocus)
        return item

    def length(self, wide):
        return 46 + 58 + 46 * 3 + 58 + (46 if self.can_rec else 0) + (112 if wide else 0) + 12

    def put(self, x, y, wide):
        self.wide = wide
        self.setGeometry(int(x), int(y), self.length(wide), 52)
        at = 6
        for item, size in ((self.first, 42), (self.play, 46), (self.loop, 42), (self.click, 42), *(((self.rec, 42),) if self.can_rec else ()),
                           (self.mix, 42), (self.pace, 54)):
            gap = 6 if item is self.play else 2
            item.setGeometry(at + gap // 2 + (item is not self.play), 26 - (23 if item is self.play else 20),
                             size, 46 if item is self.play else 40)
            at += size + gap + 2
        self.edge = at
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), EDGE + 1, EDGE + 1)
        if self.wide:
            now, whole = self.page.clock_now()
            stamp = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"
            text(p, QRectF(self.edge + 4, 0, 50, 52), stamp(now), 15, None, 700, align=Qt.AlignRight | Qt.AlignVCenter)
            text(p, QRectF(self.edge + 58, 1, 56, 52), "/ " + stamp(whole), 12, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)


class Roll:
    """Число, которое перекатывается: сменились только те цифры, что изменились, больше едет вверх, меньше вниз."""
    TIME = 240

    def __init__(self, owner):
        self.owner, self.now, self.was, self.up, self.t, self.anim = owner, "", "", True, 1.0, None

    @staticmethod
    def number(words):
        digits = "".join(c for c in words if c.isdigit())
        return int(digits) if digits else 0

    def set(self, words, smooth=True):
        if words == self.now:
            return
        self.was, self.up, self.now = self.now, self.number(words) > self.number(self.now), words
        halt(self.anim)
        if not smooth or not self.was or reduced_motion() or not self.owner.isVisible():
            self.t = 1.0
            return
        self.anim = animate(self.owner, 0.0, 1.0, self.TIME, self.go, QEasingCurve.OutCubic)

    def go(self, value):
        self.t = value
        self.owner.update()

    def paint(self, p, box, size, weight):
        p.save()
        p.setClipRect(box.adjusted(0, 4, 0, -4))
        p.setFont(face(size, weight))
        width = QFontMetricsF(p.font()).horizontalAdvance
        full = width(self.was) + (width(self.now) - width(self.was)) * self.t if self.was else width(self.now)
        right, ink, far = box.center().x() + full / 2, QColor(T["fg"]), box.height() * .5
        old, new = self.was[::-1], self.now[::-1]              # справа налево: единицы под единицами
        for n in range(max(len(new), len(old) if self.t < 1 else 0)):
            a, b = old[n:n + 1], new[n:n + 1]
            wide = width(a or b) + (width(b or a) - width(a or b)) * self.t
            for word, seen, shift in ((b, 1.0, 0.0),) if a == b or self.t >= 1 else ((a, 1 - self.t, -self.t), (b, self.t, 1 - self.t)):
                if word and seen > .01:
                    ink.setAlphaF(seen)
                    p.setPen(ink)
                    p.drawText(QRectF(right - wide, box.top() + shift * far * (1 if self.up else -1), wide + 1, box.height()), Qt.AlignCenter, word)
            right -= wide
        p.restore()


class Song(QWidget):
    """«Пьеса»: тональность, размер, темп, такты и транспонирование."""
    asked = Signal(str)
    ROWS = (("key", "Тональность"), ("meter", "Размер"), ("bpm", "Темп"), ("bars", "Такты"), ("pickup", "Затакт"), ("shift", "Сдвинуть"),
            ("band", "Состав"), ("row", "Тактов в строке"), ("size", "Размер нот"))
    PICK = ("key", "meter", "band", "pickup", "row")
    STEP = 45

    def __init__(self, parent):
        super().__init__(parent)
        self.pick, self.less, self.more = {}, {}, {}
        for name, title in self.ROWS:
            if name in self.PICK:
                self.pick[name] = IconButton("", "", lambda name=name: self.asked.emit(name), "flat", self)
                self.pick[name].corner = INNER
                self.pick[name].setAccessibleName(title)
            else:
                self.less[name] = Tool("out", title + ": меньше", lambda name=name: self.asked.emit(name + "-"), self)
                self.more[name] = Tool("in", title + ": больше", lambda name=name: self.asked.emit(name + "+"), self)
                for item in (self.less[name], self.more[name]):
                    item.setAutoRepeat(True)
        self.values, self.rolls = {}, {name: Roll(self) for name in self.less}
        self.hide()

    def show_values(self, values, right, top):
        fresh = self.isHidden()
        self.values = values
        for name, roll in self.rolls.items():
            roll.set(values.get(name, ""), not fresh)
        w, h = 340, 20 + self.STEP * len(self.ROWS)
        self.setGeometry(int(right - w), int(top), w, h)
        for n, (name, _) in enumerate(self.ROWS):
            y = 10 + n * self.STEP
            if name in self.pick:
                item = self.pick[name]
                item.setText(values[name])
                wide = item.sizeHint().width()
                item.setGeometry(w - 18 - wide, y + 5, wide, 35)
            else:
                self.more[name].setGeometry(w - 60, y + 4, 38, 38)
                self.less[name].setGeometry(w - 148, y + 4, 38, 38)
        self.show()
        self.raise_()
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()), 16)
        for n, (name, title) in enumerate(self.ROWS):
            y = 10 + n * self.STEP
            plate = QColor(T["ac"])                           # значок на своей плитке в цвет программы
            plate.setAlpha(34)
            p.setPen(Qt.NoPen)
            p.setBrush(plate)
            p.drawRoundedRect(QRectF(16, y + 6.5, 32, 32), 9, 9)
            tiny(name)(p, QRectF(23, y + 13.5, 18, 18), T["ac"])
            text(p, QRectF(60, y, 130, self.STEP), title, 13, T["fg"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            if name in self.pick:
                p.drawRoundedRect(QRectF(self.pick[name].geometry()).adjusted(-2, -2, 2, 2), 10, 10)
            else:
                p.drawRoundedRect(QRectF(self.width() - 150, y + 3, 132, 40), 10, 10)
                self.rolls[name].paint(p, QRectF(self.width() - 112, y, 54, self.STEP), 14, 700)


class Looks(QWidget):
    """Тема в одном месте: отдельно у листа с нотами, отдельно у всей программы."""
    sheet = Signal(str)
    whole = Signal(str)
    WIDE, HIGH = 424, 168

    def __init__(self, parent):
        super().__init__(parent)
        from ..screenrec.keys import ModeSwitch
        self.paper = ModeSwitch((("same", "Как в LOVI"), ("light", "Светлый"), ("dark", "Тёмный")), self, name="Тема листа")
        self.program = ModeSwitch((("system", "Как в системе"), ("light", "Светлая"), ("dark", "Тёмная")), self, name="Тема программы")
        for one, y, signal in ((self.paper, 40, self.sheet), (self.program, 114, self.whole)):
            one.setFixedSize(self.WIDE - 32, 38)
            one.move(16, y)
            one.setFocusPolicy(Qt.NoFocus)
            one.changed.connect(lambda key, one=one, signal=signal: (one.select(key), signal.emit(key)))
        self.hide()

    def show_at(self, right, top, paper, program):
        self.paper.select(paper or "same")
        self.program.select(program if program in self.program.keys else "system")
        self.setGeometry(int(right - self.WIDE), int(top), self.WIDE, self.HIGH)
        self.show()
        self.raise_()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        from ..screenrec.tiles import icon
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(T["line"]), 1.4))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 16, 16)
        p.setFont(font(12))
        for y, sign, words in ((14, "file", "Лист с нотами"), (88, "window", "Вся программа")):
            icon(p, sign, QPointF(26, y + 9), T["mu"], 17)
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(42, y, 300, 19), Qt.AlignLeft | Qt.AlignVCenter, words)
        p.end()


class Mixer(QWidget):
    """Микшер: у каждого инструмента громкость, «молчать» и «только он»."""
    moved = Signal(str, float)
    mute = Signal(str)
    alone = Signal(str)
    LINE, WIDE = 46, 360

    def __init__(self, parent):
        super().__init__(parent)
        self.rows, self.held, self.hot = [], None, None       # (ключ, имя, громкость, молчит, только он)
        self.setMouseTracking(True)
        self.hide()

    def show_rows(self, rows, right, top):
        self.rows = rows
        self.setGeometry(int(right - self.WIDE), int(top), self.WIDE, 20 + self.LINE * len(rows))
        self.show()
        self.raise_()
        self.update()

    def boxes(self, n):
        y = 10 + n * self.LINE
        return QRectF(134, y + 13, 120, 20), QRectF(264, y + 6, 38, 34), QRectF(306, y + 6, 38, 34)

    def at(self, spot):
        for n, row in enumerate(self.rows):
            slide, mute, alone = self.boxes(n)
            for name, box in (("slide", slide.adjusted(-8, -8, 8, 8)), ("mute", mute), ("alone", alone)):
                if box.contains(spot):
                    return n, name
        return None

    def pull(self, x):
        slide = self.boxes(self.held)[0]
        value = max(0.0, min(1.0, (x - slide.left()) / slide.width())) * 1.5
        value = 1.0 if abs(value - 1) < .05 else round(value, 2)       # у обычной громкости лёгкая защёлка
        key, name, _, *rest = self.rows[self.held]
        self.rows[self.held] = (key, name, value, *rest)
        self.update()

    def mousePressEvent(self, event):
        event.accept()
        found = self.at(event.position())
        if found is None:
            return
        n, name = found
        if name == "slide":
            self.held = n
            self.pull(event.position().x())
        else:
            (self.mute if name == "mute" else self.alone).emit(self.rows[n][0])

    def mouseMoveEvent(self, event):
        if self.held is not None:
            return self.pull(event.position().x())
        hot = self.at(event.position())
        self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
        self.setToolTip({"mute": "Молчать", "alone": "Только этот инструмент", "slide": "Громкость"}[hot[1]] if hot else "")
        if hot != self.hot:
            self.hot = hot
            self.update()

    def mouseReleaseEvent(self, _):
        if self.held is not None:
            key, _, value, *_ = self.rows[self.held]
            self.held = None
            self.moved.emit(key, value)

    def mouseDoubleClickEvent(self, event):
        found = self.at(event.position())
        if found and found[1] == "slide":
            self.held = None
            self.moved.emit(self.rows[found[0]][0], 1.0)

    def paintEvent(self, _):
        from ..showcase import glass_lens
        p = painter(self)
        card(p, QRectF(self.rect()), 16)
        for n, (key, name, value, mute, alone) in enumerate(self.rows):
            slide, first, second = self.boxes(n)
            quiet = mute or not alone and any(r[4] for r in self.rows)
            text(p, QRectF(18, first.top(), 112, 34), name, 13, T["mu"] if quiet else T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
            y, x = slide.center().y(), slide.left() + slide.width() * value / 1.5
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(slide.left() - 4, y - 3, slide.width() + 8, 6), 3, 3)
            p.setBrush(QColor(T["mu" if quiet else "ac"]))
            p.drawRoundedRect(QRectF(slide.left() - 4, y - 3, x - slide.left() + 4, 6), 3, 3)
            glass_lens(p, QRectF(x - 11, y - 8, 22, 16), 8)
            for box, sign, on, tag in ((first, "М", mute, "mute"), (second, "С", alone, "alone")):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on else cool())
                shape = box.adjusted(2, 2, -2, -2)
                p.drawRoundedRect(shape, 15, 15)
                if self.hot == (n, tag) and not on:
                    p.setBrush(QColor(128, 128, 128, 50))
                    p.drawRoundedRect(shape, 15, 15)
                text(p, shape, sign, 12, T["on"] if on else T["fg"], 800)
