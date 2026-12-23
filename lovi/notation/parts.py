"""Кнопки и плашки редактора."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..analysis.icons import IconButton, draw
from ..studio import card, face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from . import glyphs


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
            p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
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
        elif kind in ("stacc", "ten", "acc", "marc", "ferm", "arp", "trill", "mord", "prall", "turn", "grace"):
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
                    ("mord", "Мордент", ""), ("prall", "Пралльтриллер", ""), ("turn", "Группетто", ""),
                    ("grace", "Форшлаг: сверху, снизу, убрать", "")]),
        ("Рука", [(f"say:{n}", f"Палец {n}", f"Alt+{n}") for n in range(1, 6)] +
         [("say:авто", "Подобрать пальцы: выбранному или всему", ""), ("say:нет", "Убрать пальцы", ""),
          ("pedal", "Педаль", "P"), ("say:8va", "Октавой выше", ""), ("say:8vb", "Октавой ниже", ""),
          ("gclef", "Скрипичный ключ с этого такта", ""), ("fclef", "Басовый ключ с этого такта", ""),
          ("cclef3", "Альтовый ключ с этого такта", ""), ("cclef4", "Теноровый ключ с этого такта", "")]),
        ("Форма", [("repeat1", "Реприза: начало", ""), ("repeat2", "Реприза: конец", ""), ("volta1", "Первая вольта", ""),
                   ("volta2", "Вторая вольта", ""), ("segno", "Сеньо", ""), ("say:D.S.", "От сеньо", ""),
                   ("say:D.C.", "С начала", ""), ("say:Fine", "Fine: здесь конец", ""),
                   ("in", "Вставить такт", ""), ("out", "Убрать такты", "")]),
        ("Текст", [("say:♩=", "Темп отсюда", ""), ("say:rit.", "Замедляя", ""), ("say:a t.", "a tempo", ""),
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


class Song(QWidget):
    """«Пьеса»: тональность, размер, темп, такты и помещение."""
    asked = Signal(str)
    ROWS = (("key", "Тональность"), ("meter", "Размер"), ("bpm", "Темп"), ("bars", "Такты"), ("strings", "Струнные"), ("space", "Звучит в"))

    def __init__(self, parent):
        super().__init__(parent)
        self.pick, self.less, self.more = {}, {}, {}
        for name, title in self.ROWS:
            if name in ("key", "meter", "strings", "space"):
                self.pick[name] = IconButton("", "", lambda name=name: self.asked.emit(name), "flat", self)
                self.pick[name].setAccessibleName(title)
            else:
                self.less[name] = Tool("out", title + ": меньше", lambda name=name: self.asked.emit(name + "-"), self)
                self.more[name] = Tool("in", title + ": больше", lambda name=name: self.asked.emit(name + "+"), self)
                for item in (self.less[name], self.more[name]):
                    item.setAutoRepeat(True)
        self.values = {}
        self.hide()

    def show_values(self, values, right, top):
        self.values = values
        w, h = 292, 24 + 52 * len(self.ROWS)
        self.setGeometry(int(right - w), int(top), w, h)
        for n, (name, _) in enumerate(self.ROWS):
            y = 12 + n * 52
            if name in self.pick:
                item = self.pick[name]
                item.setText(values[name])
                wide = item.sizeHint().width()
                item.setGeometry(w - 18 - wide, y + 6, wide, 40)
            else:
                self.more[name].setGeometry(w - 60, y + 6, 40, 40)
                self.less[name].setGeometry(w - 148, y + 6, 40, 40)
        self.show()
        self.raise_()
        self.update()

    def mousePressEvent(self, event):
        event.accept()

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()), 22)
        for n, (name, title) in enumerate(self.ROWS):
            y = 12 + n * 52
            text(p, QRectF(20, y, 130, 52), title, 13, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            if name in self.pick:
                p.drawRoundedRect(QRectF(self.pick[name].geometry()).adjusted(-2, -2, 2, 2), 22, 22)
            else:
                p.drawRoundedRect(QRectF(self.width() - 150, y + 4, 132, 44), 22, 22)
                text(p, QRectF(self.width() - 108, y, 48, 52), self.values.get(name, ""), 14, None, 700)
