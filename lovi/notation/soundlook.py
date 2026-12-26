"""«Звучание»: где стоит рояль и как он звучит. Помещения рисунками, готовые наборы и ползунки, которые слышно сразу."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..analysis.score.piano import PLAIN, ROOMS, SPACES
from ..studio import card, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T

LEFT = Qt.AlignLeft | Qt.AlignVCenter
TONES = {"dry": "#5F7488", "room": "#C08552", "salon": "#A8557A", "hall": "#B4553F", "church": "#6A63B8", "arena": "#2F8C8A"}
# (ключ, имя, пояснение, от, до, как подписать)
LINES = (("echo", "Отклик", "Сколько помещения слышно", 0, 200, "%"), ("length", "Хвост", "Как долго гаснет эхо", 50, 180, "%"),
         ("bright", "Яркость", "От мягкого фетра до звонкого", -100, 100, ""), ("wide", "Ширина", "Насколько рояль разложен по сторонам", 0, 160, "%"),
         ("strings", "Струны", "Как поют свободные струны под педалью", 0, 250, "%"), ("knock", "Механика", "Стук педали", 0, 250, "%"))
SETS = (("Как есть", "undo", {}), ("Концерт", "stage", {"space": "hall", "echo": 120, "length": 110, "bright": 12, "wide": 120, "strings": 130}),
        ("Мягко", "moon", {"space": "salon", "echo": 105, "bright": -55, "wide": 90, "strings": 140, "knock": 60}),
        ("Чётко", "mic", {"space": "dry", "echo": 80, "bright": 30, "wide": 70, "strings": 50, "knock": 40}),
        ("Далеко", "far", {"space": "church", "echo": 160, "length": 125, "bright": -30, "wide": 140, "strings": 160, "knock": 0}))


def clean(raw):
    """Настройки из файла: чужое и испорченное не берём."""
    out = dict(PLAIN)
    if isinstance(raw, str) and raw in ROOMS:                 # так помещение хранили раньше
        out["space"] = raw
    if isinstance(raw, dict):
        if raw.get("space") in ROOMS:
            out["space"] = raw["space"]
        for key, _, _, low, high, _ in LINES:
            if isinstance(raw.get(key), (int, float)) and not isinstance(raw[key], bool):
                out[key] = int(max(low, min(high, raw[key])))
    return out


# --- рисунки ---
def scene(p, box, key, r=12):
    """Помещение в разрезе: стены, свет и рояль."""
    base = QColor(TONES[key])
    p.save()
    shape = QPainterPath()
    shape.addRoundedRect(box, r, r)
    p.setClipPath(shape, Qt.IntersectClip)
    fill = QLinearGradient(box.topLeft(), box.bottomLeft())
    fill.setColorAt(0, base.darker(215))
    fill.setColorAt(1, base.darker(135))
    p.fillRect(box, fill)
    p.translate(box.topLeft())
    p.scale(box.width() / 112, box.height() / 66)
    light, dim = QColor(255, 255, 255, 46), QColor(0, 0, 0, 46)
    p.setPen(Qt.NoPen)
    line = lambda *points: p.drawPolyline([QPointF(*q) for q in points])
    if key == "dry":                                          # студия: поролоновые клинья
        for n in range(8):
            for k in range(3):
                p.setBrush(light if (n + k) % 2 else dim)
                p.drawPolygon([QPointF(n * 14, 4 + k * 13), QPointF(n * 14 + 14, 4 + k * 13), QPointF(n * 14 + 7, 15 + k * 13)])
    elif key == "room":                                       # окно, картина и торшер
        p.setBrush(QColor(255, 226, 170, 120))
        p.drawRoundedRect(QRectF(12, 9, 25, 27), 2, 2)
        p.setPen(QPen(base.darker(190), 1.6))
        line((24.5, 9), (24.5, 36))
        line((12, 22), (37, 22))
        p.setPen(Qt.NoPen)
        p.setBrush(light)
        p.drawRoundedRect(QRectF(49, 12, 18, 13), 1.5, 1.5)
        glow = QRadialGradient(QPointF(94, 20), 24)
        glow.setColorAt(0, QColor(255, 214, 140, 150))
        glow.setColorAt(1, QColor(255, 214, 140, 0))
        p.setBrush(glow)
        p.drawEllipse(QPointF(94, 20), 24, 24)
        p.setBrush(QColor(255, 232, 190, 220))
        p.drawPolygon([QPointF(89, 13), QPointF(99, 13), QPointF(103, 23), QPointF(85, 23)])
        p.setPen(QPen(QColor(255, 255, 255, 110), 1.4))
        line((94, 23), (94, 52))
    elif key == "salon":                                      # люстра и портьеры
        for side in (0, 1):
            for n in range(3):
                p.setBrush(light if n % 2 else dim)
                x = n * 6 if side == 0 else 106 - n * 6
                p.drawRoundedRect(QRectF(x, 0, 6, 50 - n * 5), 3, 3)
        glow = QRadialGradient(QPointF(56, 15), 30)
        glow.setColorAt(0, QColor(255, 224, 160, 140))
        glow.setColorAt(1, QColor(255, 224, 160, 0))
        p.setBrush(glow)
        p.drawEllipse(QPointF(56, 15), 30, 30)
        p.setPen(QPen(QColor(255, 236, 200, 210), 1.3))
        line((56, 0), (56, 12))
        p.drawArc(QRectF(43, 5, 26, 14), 180 * 16, 180 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 246, 220))
        for x, y in ((43, 11), (49.5, 17), (56, 19), (62.500, 17), (69, 11)):
            p.drawEllipse(QPointF(x, y), 1.9, 2.4)
    elif key == "hall":                                       # сцена: занавес, софиты, ряды
        p.setBrush(QColor(255, 222, 170, 60))
        for x in (30, 56, 82):
            p.drawPolygon([QPointF(x - 2, 0), QPointF(x + 2, 0), QPointF(x + 15, 48), QPointF(x - 15, 48)])
        for side in (0, 1):
            path = QPainterPath(QPointF(0 if side == 0 else 112, 0))
            k = 1 if side == 0 else -1
            path.lineTo(path.currentPosition().x() + 34 * k, 0)
            path.quadTo(QPointF((0 if side == 0 else 112) + 26 * k, 26), QPointF((0 if side == 0 else 112) + 9 * k, 50))
            path.lineTo(0 if side == 0 else 112, 50)
            p.fillPath(path, base.darker(125))
    elif key == "church":                                     # стрельчатые своды и окна
        p.setPen(QPen(light, 1.6))
        for x in (19, 56, 93):
            arch = QPainterPath(QPointF(x - 14, 52))
            arch.lineTo(x - 14, 24)
            arch.quadTo(QPointF(x - 13, 9), QPointF(x, 3))
            arch.quadTo(QPointF(x + 13, 9), QPointF(x + 14, 24))
            arch.lineTo(x + 14, 52)
            p.setBrush(QColor(255, 255, 255, 14))
            p.drawPath(arch)
        for x, tone in ((19, "#8FD3FF"), (93, "#FFC37A"), (56, "#FF9DBB")):
            c = QColor(tone)
            c.setAlpha(150)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            win = QPainterPath(QPointF(x - 4, 32))
            win.lineTo(x - 4, 20)
            win.quadTo(QPointF(x - 3.500, 13), QPointF(x, 10))
            win.quadTo(QPointF(x + 3.500, 13), QPointF(x + 4, 20))
            win.lineTo(x + 4, 32)
            p.drawPath(win)
    else:                                                     # арена: купол и море огоньков
        p.setPen(QPen(light, 1.4))
        p.setBrush(Qt.NoBrush)
        for n in range(4):
            p.drawEllipse(QPointF(56, 54), 62 - n * 13, 50 - n * 10)
        p.setPen(Qt.NoPen)
        for n in range(46):
            a = math.pi * (.06 + .88 * ((n * 37) % 46) / 46)
            far = .62 + .36 * ((n * 17) % 23) / 23
            p.setBrush(QColor(255, 255, 255, 60 + (n * 53) % 130))
            p.drawEllipse(QPointF(56 - math.cos(a) * 58 * far, 53 - math.sin(a) * 46 * far), .9, .9)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 70))
    p.drawRect(QRectF(0, 50, 112, 16))
    grand(p, 56 if key != "room" else 60, 53)
    p.restore()


def grand(p, x, y):
    """Рояль с открытой крышкой: клавиши слева, крышка поднимается вправо."""
    ink, edge = QColor("#0E0D10"), QColor(255, 255, 255, 95)
    lid = QPainterPath(QPointF(x - 9, y - 9))
    lid.quadTo(QPointF(x + 2, y - 25), QPointF(x + 19, y - 26))
    lid.quadTo(QPointF(x + 15, y - 17), QPointF(x + 18, y - 9))
    lid.closeSubpath()
    p.setBrush(ink)
    p.setPen(QPen(edge, .8))
    p.drawPath(lid)
    p.drawRoundedRect(QRectF(x - 19, y - 9, 38, 6), 1.6, 1.6)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 215))
    p.drawRect(QRectF(x - 20.500, y - 8, 7, 2))
    p.setBrush(ink)
    for at in (-15, 13):
        p.drawRect(QRectF(x + at, y - 3, 1.8, 9))
    p.setPen(QPen(edge, .7))
    p.drawLine(QPointF(x + 7, y - 9), QPointF(x + 11, y - 21))


def mark(p, box, key, tone):
    """Значок строки или набора."""
    p.save()
    p.translate(box.topLeft())
    p.scale(box.width() / 24, box.height() / 24)
    pen = QPen(QColor(tone), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    line = lambda *points: p.drawPolyline([QPointF(*q) for q in points])
    arc = lambda x, y, r, a, b: p.drawArc(QRectF(x - r, y - r, 2 * r, 2 * r), round(a * 16), round(b * 16))
    if key == "echo":
        p.setBrush(QColor(tone))
        p.drawEllipse(QPointF(6, 12), 1.6, 1.6)
        p.setBrush(Qt.NoBrush)
        for r in (5.500, 9.500, 13.500):
            arc(6, 12, r, -42, 84)
    elif key == "length":
        for n, high in enumerate((8, 6, 4.2, 2.6, 1.2)):
            line((4 + n * 4, 12 - high), (4 + n * 4, 12 + high))
    elif key == "bright":
        p.drawEllipse(QPointF(12, 12), 3.8, 3.8)
        for n in range(8):
            a = n * math.pi / 4
            line((12 + math.cos(a) * 6.8, 12 + math.sin(a) * 6.8), (12 + math.cos(a) * 9, 12 + math.sin(a) * 9))
    elif key == "wide":
        line((3, 12), (21, 12))
        line((7, 8), (3, 12), (7, 16))
        line((17, 8), (21, 12), (17, 16))
    elif key == "strings":
        for y, a in ((6, 1.2), (12, 2.6), (18, 1.2)):
            path = QPainterPath(QPointF(3, y))
            path.cubicTo(8, y - 2.4 * a, 9, y + 2.4 * a, 12, y)
            path.cubicTo(15, y - 2.4 * a, 16, y + 2.4 * a, 21, y)
            p.drawPath(path)
    elif key == "knock":
        line((4, 18), (20, 18))
        path = QPainterPath(QPointF(9, 18))
        path.cubicTo(8, 9, 10, 5, 12, 5)
        path.cubicTo(14, 5, 16, 9, 15, 18)
        p.drawPath(path)
    elif key == "stage":
        line((3, 19), (21, 19))
        line((7, 19), (10, 5), (14, 5), (17, 19))
    elif key == "moon":
        path = QPainterPath(QPointF(19, 14.500))
        path.cubicTo(12, 17, 7, 11, 10, 4.500)
        path.cubicTo(3, 7, 3, 17, 10.500, 19.500)
        path.cubicTo(14.500, 20.500, 18, 18, 19, 14.500)
        p.drawPath(path)
    elif key == "mic":
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        arc(12, 11, 6.500, 180, 180)
        line((12, 17.500), (12, 21))
    elif key == "far":
        for n, r in enumerate((2.4, 5.600, 9)):
            p.drawEllipse(QPointF(12, 12), r, r * .55)
    elif key == "undo":
        arc(12, 12.500, 7.500, 130, -290)
        line((4, 4.500), (7, 7), (4.500, 10))
    else:                                                     # play
        p.setBrush(QColor(tone))
        p.drawPolygon([QPointF(8, 5), QPointF(19, 12), QPointF(8, 19)])
    p.restore()


class Sounds(QWidget):
    changed = Signal(dict)       # новые настройки: на ходу
    heard = Signal()             # «Послушать»
    WIDE, TILE, SET, LINE = 444, 92, 34, 44

    def __init__(self, parent):
        super().__init__(parent)
        self.look, self.hot, self.held, self.glow = clean(None), None, None, {}
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAccessibleName("Звучание")
        self.later = QTimer(self)                             # эхо пересчитывается не на каждую точку ползунка
        self.later.setSingleShot(True)
        self.later.setInterval(70)
        self.later.timeout.connect(lambda: self.changed.emit(dict(self.look)))
        self.hide()

    def tall(self):
        return 52 + 2 * (self.TILE + 8) + 14 + self.SET + 14 + len(LINES) * self.LINE + 12

    def show_at(self, right, top, look, room=0):
        self.look = clean(look)
        high = self.tall()
        self.setGeometry(int(right - self.WIDE), int(max(8, min(top, room - high - 8) if room else top)), self.WIDE, high)
        self.show()
        self.raise_()
        self.update()

    def boxes(self):
        w = (self.WIDE - 32 - 16) / 3
        out = {f"room.{key}": QRectF(16 + n % 3 * (w + 8), 52 + n // 3 * (self.TILE + 8), w, self.TILE) for n, key in enumerate(ROOMS)}
        y, w = 52 + 2 * (self.TILE + 8) + 6, (self.WIDE - 32 - 4 * 6) / 5
        out |= {f"set.{n}": QRectF(16 + n * (w + 6), y, w, self.SET) for n in range(len(SETS))}
        y += self.SET + 12
        for n, (key, *_) in enumerate(LINES):
            out[f"line.{key}"] = QRectF(196, y + n * self.LINE, self.WIDE - 196 - 74, self.LINE)
        out["listen"] = QRectF(self.WIDE - 132, 12, 116, 30)
        return out

    def at(self, spot):
        return next((key for key, box in self.boxes().items() if (box.adjusted(-8, 0, 8, 0) if key.startswith("line") else box).contains(spot)), None)

    def tip_at(self, spot):
        spot = QPointF(spot)
        for n, (key, _, words, *_) in enumerate(LINES):
            box = self.boxes()[f"line.{key}"]
            if box.top() <= spot.y() < box.bottom():
                return words, QRectF(16, box.top(), 160, box.height() - 8)
        return "", None

    def pull(self, x):
        key = self.held
        _, _, _, low, high, _ = next(one for one in LINES if one[0] == key)
        box, usual = self.boxes()[f"line.{key}"], PLAIN[key]
        value = low + max(0.0, min(1.0, (x - box.left()) / box.width())) * (high - low)
        value = usual if abs(value - usual) < (high - low) * .025 else round(value)       # у обычного значения лёгкая защёлка
        if value != self.look[key]:
            self.look[key] = value
            self.later.start()
            self.update()

    def mousePressEvent(self, event):
        event.accept()
        key = self.at(event.position())
        if key is None:
            return
        kind, _, name = key.partition(".")
        if kind == "line":
            self.held = name
            return self.pull(event.position().x())
        if kind == "listen":
            return self.heard.emit()
        self.look = {**self.look, "space": name} if kind == "room" else {**PLAIN, **SETS[int(name)][2]}
        self.update()
        self.changed.emit(dict(self.look))
        self.heard.emit()

    def mouseMoveEvent(self, event):
        if self.held:
            return self.pull(event.position().x())
        hot = self.at(event.position())
        self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
        if hot != self.hot:
            self.hot = hot
            self.update()

    def mouseReleaseEvent(self, _):
        self.held = None

    def mouseDoubleClickEvent(self, event):
        key = self.at(event.position())
        if key and key.startswith("line."):
            self.look[key[5:]] = PLAIN[key[5:]]
            self.changed.emit(dict(self.look))
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def paintEvent(self, _):
        from ..showcase import glass_lens
        p, boxes = painter(self), self.boxes()
        card(p, QRectF(self.rect()), 16)
        text(p, QRectF(18, 12, 200, 30), "Настройка звука", 16, T["fg"], 800, True, LEFT)
        box = boxes["listen"]
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac2"] if self.hot == "listen" else T["ac"]))
        p.drawRoundedRect(box, 9, 9)
        mark(p, QRectF(box.left() + 11, box.top() + 8, 14, 14), "play", T["on"])
        text(p, box.adjusted(28, 0, -8, 0), "Послушать", 12.5, T["on"], 700)
        for key, title in ROOMS.items():
            box, on = boxes[f"room.{key}"], self.look["space"] == key
            scene(p, QRectF(box.left(), box.top(), box.width(), box.height() - 22), key, 10)
            p.setBrush(Qt.NoBrush)
            if on or self.hot == f"room.{key}":
                ring = QColor(T["ac"] if on else T["mu"])
                p.setPen(QPen(ring, 2 if on else 1.2))
                p.drawRoundedRect(QRectF(box.left(), box.top(), box.width(), box.height() - 22).adjusted(-1.5, -1.5, 1.5, 1.5), 11.5, 11.5)
            text(p, QRectF(box.left() + 2, box.bottom() - 21, box.width() - 40, 20), title, 12.5, T["fg" if on else "mu"], 700, align=LEFT)
            text(p, QRectF(box.right() - 42, box.bottom() - 21, 40, 20), f"{SPACES[key][0]:g} с".replace(".", ","), 11, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        for n, (title, sign, look) in enumerate(SETS):
            box, on = boxes[f"set.{n}"], {**PLAIN, **look} == self.look
            p.setPen(QPen(QColor(T["ac"]), 1.6) if on else Qt.NoPen)
            p.setBrush(QColor(T["line"]) if self.hot == f"set.{n}" else cool())
            p.drawRoundedRect(box.adjusted(.8, .8, -.8, -.8), 9, 9)
            mark(p, QRectF(box.left() + 7, box.center().y() - 7.5, 15, 15), sign, T["ac" if on else "mu"])
            text(p, box.adjusted(25, 0, -4, 0), title, 11.5, T["fg"], 700, align=LEFT)
        for key, title, _, low, high, unit in LINES:
            box, value = boxes[f"line.{key}"], self.look[key]
            y, usual = box.center().y(), PLAIN[key]
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(16, y - 16, 32, 32), 9, 9)
            mark(p, QRectF(23, y - 9, 18, 18), key, T["ac"] if value != usual else T["mu"])
            text(p, QRectF(60, y - 14, 130, 28), title, 13, T["fg"], 600, align=LEFT)
            spot = lambda v: box.left() + (v - low) / (high - low) * box.width()
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(box.left() - 4, y - 2.5, box.width() + 8, 5), 2.5, 2.5)
            a, b = sorted((spot(usual if low < 0 else low), spot(value)))
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(a - (0 if low < 0 else 4), y - 2.5, b - a + (0 if low < 0 else 4), 5), 2.5, 2.5)
            p.setBrush(QColor(T["mu"]))
            p.drawEllipse(QPointF(spot(usual), y + 9), 1.3, 1.3)          # где обычное значение
            glass_lens(p, QRectF(spot(value) - 10, y - 8, 20, 16), 7)
            words = f"{value:+d}" if low < 0 and value else str(value) + unit
            text(p, QRectF(self.WIDE - 66, y - 14, 50, 28), words, 12.5, T["fg" if value != usual else "mu"], 700, align=Qt.AlignRight | Qt.AlignVCenter)
