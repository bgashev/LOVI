"""Окошки вокруг дока: то, что несут мышью, живые миниатюры окон, веер загрузок."""
import math
import os
import random
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QPainterPath
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, animate, reduced_motion
from . import win

LEFT = Qt.AlignLeft | Qt.AlignVCenter
FLAGS = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus
INK = "#17161A"


def float_(widget, clear=True):
    if clear:
        widget.setAttribute(Qt.WA_TranslucentBackground)
    widget.setAttribute(Qt.WA_ShowWithoutActivating)


class Ghost(QWidget):
    """Значок в руке. Унесли от дока и отпустили — рассыпается облачком."""
    SIDE = 190

    def __init__(self):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput)
        float_(self)
        self.setFixedSize(self.SIDE, self.SIDE)
        self.pixmap, self.size_, self.far, self.puff, self.anim, self.seeds = None, 52.0, 0.0, None, None, []

    def carry(self, pixmap, size, at):
        self.pixmap, self.size_, self.puff, self.far = pixmap, size, None, 0.0
        self.follow(at)
        self.show()
        self.raise_()

    def follow(self, at, far=False):
        self.move(round(at.x() - self.SIDE / 2), round(at.y() - self.SIDE / 2))
        self.far += ((1.0 if far else 0.0) - self.far) * .3
        self.update()

    def poof(self):
        if reduced_motion():
            return self.hide()
        rnd = random.Random()
        self.seeds = [(n / 18 * math.tau + rnd.random() * .3, 24 + rnd.random() * 46, 5 + rnd.random() * 9, rnd.random() * .25) for n in range(18)]
        halt(self.anim)
        self.anim = animate(self, 0.0, 1.0, 520, self.blow, QEasingCurve.OutCubic, self.hide)

    def blow(self, value):
        self.puff = value
        self.update()

    def paintEvent(self, _):
        p, c = painter(self), QRectF(self.rect()).center()
        if self.puff is None:
            size = self.size_ * 1.08
            p.setOpacity(1 - .35 * self.far)
            if self.pixmap is not None:
                p.drawPixmap(QRectF(c.x() - size / 2, c.y() - size / 2, size, size), self.pixmap, QRectF(self.pixmap.rect()))
            if self.far > .5:
                p.setOpacity((self.far - .5) * 2)
                box = QRectF(c.x() - 44, c.y() - size / 2 - 34, 88, 26)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(20, 19, 22, 225))
                p.drawRoundedRect(box, 13, 13)
                text(p, box, "Убрать", 12, "#FFFFFF", 700)
            return
        t = self.puff
        if t < .35 and self.pixmap is not None:
            p.setOpacity(1 - t / .35)
            size = self.size_ * (1 - t)
            p.drawPixmap(QRectF(c.x() - size / 2, c.y() - size / 2, size, size), self.pixmap, QRectF(self.pixmap.rect()))
        p.setPen(Qt.NoPen)
        for turn, far, r, late in self.seeds:
            v = max(0.0, min(1.0, (t - late) / (1 - late)))
            p.setOpacity(.8 * (1 - v))
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(c + QPointF(math.cos(turn), math.sin(turn)) * far * v, r * (1 - v * .8), r * (1 - v * .8))


class Preview(QWidget):
    """Живые миниатюры открытых окон. Рисует их сама Windows, поэтому внутри идёт настоящее видео."""
    picked = Signal(int)
    closed = Signal(int)
    CARD, HIGH, PAD = 208, 168, 10

    def __init__(self):
        super().__init__(None, FLAGS)
        float_(self, False)
        self.setMouseTracking(True)
        self.setAccessibleName("Открытые окна")
        self.key, self.rows, self.live, self.hot = None, [], [], None
        self.away = QTimer(self)
        self.away.setSingleShot(True)
        self.away.setInterval(240)
        self.away.timeout.connect(self.check)

    def open(self, key, rows, around, pos, screen):
        """rows — [(окно, заголовок)], around — место значка на экране, screen — QRect экрана."""
        self.leave_()
        most = max(1, (screen.width() - 60) // (self.CARD + self.PAD))
        self.key, self.rows, self.hot = key, rows[:most], None
        wide, high = len(self.rows) * (self.CARD + self.PAD) + self.PAD, self.HIGH + 2 * self.PAD
        if pos == "b":
            x, y = around.center().x() - wide / 2, around.top() - high - 14
        elif pos == "t":
            x, y = around.center().x() - wide / 2, around.bottom() + 14
        else:
            x, y = (around.right() + 16 if pos == "l" else around.left() - wide - 16), around.center().y() - high / 2
        x, y = max(screen.left() + 8, min(screen.right() - wide - 8, x)), max(screen.top() + 8, min(screen.bottom() - high - 8, y))
        self.setGeometry(round(x), round(y), round(wide), round(high))
        self.show()
        win.round_corners(self)
        win.top(self)
        self.live = [win.Live(self, one) for one, _ in self.rows]
        self.arrange()
        self.update()

    def card(self, n):
        return QRectF(self.PAD + n * (self.CARD + self.PAD), self.PAD, self.CARD, self.HIGH)

    def arrange(self):
        k = self.devicePixelRatioF()
        for n, one in enumerate(self.live):
            box = self.card(n).adjusted(8, 38, -8, -8)
            w, h = one.size()
            fit = min(box.width() / w, box.height() / h) if w and h else 0
            if fit:
                a, b = w * fit, h * fit
                one.place(round((box.center().x() - a / 2) * k), round((box.center().y() - b / 2) * k), round(a * k), round(b * k))

    def cross(self, n):
        box = self.card(n)
        return QRectF(box.right() - 34, box.top() + 6, 26, 26)

    def leave_(self):
        for one in self.live:
            one.drop()
        self.live = []

    def shut(self):
        self.leave_()
        self.key = None
        self.hide()

    def check(self):
        if not self.geometry().contains(QCursor.pos()):
            self.shut()

    def enterEvent(self, _):
        self.away.stop()

    def leaveEvent(self, _):
        self.hot = None
        self.update()
        self.away.start()

    def hit(self, at):
        for n in range(len(self.rows)):
            if self.card(n).contains(at):
                return n, self.cross(n).contains(at)
        return None

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, event):
        found = self.hit(event.position())
        if not found or event.button() not in (Qt.LeftButton, Qt.MiddleButton):
            return
        n, cross = found
        window = self.rows[n][0]
        if cross or event.button() == Qt.MiddleButton:
            self.closed.emit(window)
            self.rows.pop(n)
            self.live.pop(n).drop()
            if not self.rows:
                return self.shut()
            wide = len(self.rows) * (self.CARD + self.PAD) + self.PAD
            self.setGeometry(self.x() + (self.width() - wide) // 2, self.y(), wide, self.height())
            self.arrange()
            return self.update()
        self.shut()
        self.picked.emit(window)

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(INK))
        for n, (_, title) in enumerate(self.rows):
            box, hot = self.card(n), bool(self.hot and self.hot[0] == n)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 34 if hot else 14))
            p.drawRoundedRect(box, 14, 14)
            text(p, QRectF(box.left() + 12, box.top() + 4, box.width() - (52 if hot else 24), 30), title, 12.5, "#FFFFFF", 600, align=LEFT, elide=True)
            if hot:
                spot = self.cross(n)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if self.hot[1] else QColor(255, 255, 255, 40))
                p.drawEllipse(spot)
                art.sign(p, "x", spot.adjusted(7.5, 7.5, -7.5, -7.5), "#FFFFFF", 2.2)


def downloads(count=5):
    """Последние загрузки: свежие первыми, без недокачанных."""
    home = QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
    try:
        with os.scandir(home) as found:
            rows = [(one.stat().st_mtime, one.path) for one in found if not one.name.startswith((".", "~")) and not one.name.lower().endswith((".crdownload", ".part", ".tmp", ".ini", ".download"))]
    except OSError:
        return home, []
    return home, [path for _, path in sorted(rows, reverse=True)[:count]]


class Fan(QWidget):
    """Загрузки веером: последние файлы вылетают из дока. Щелчок открывает, потянуть можно в любую программу."""
    STEP, HIGH, WIDE = 58, 46, 330

    def __init__(self):
        super().__init__(None, FLAGS)
        float_(self)
        self.setMouseTracking(True)
        self.setAccessibleName("Последние загрузки")
        self.rows, self.t, self.anim, self.hot, self.pos_, self.pressed, self.album = [], 0.0, None, None, "b", None, {}
        self.born, self.carrying = 0.0, False                   # carrying — файл из веера сейчас несут в другую программу

    def open(self, around, pos, screen):
        from . import faces
        home, files = downloads()
        self.rows = [(os.path.basename(p), p) for p in files] + [("Открыть папку" if files else "Загрузок пока нет", home)]
        self.album = {}
        for name, path in self.rows:
            kind = "folder" if path == home else "file"
            image = faces.picture({"k": kind, "path": path, "target": path, "name": name})
            from PySide6.QtGui import QPixmap
            self.album[path] = QPixmap.fromImage(image)
        self.pos_ = pos
        high = len(self.rows) * self.STEP + 40
        wide = self.WIDE + 40
        if pos == "b":
            box = QRect(round(around.center().x() - wide + 44), round(around.top() - high - 4), wide, high)
        elif pos == "t":
            box = QRect(round(around.center().x() - wide + 44), round(around.bottom() + 4), wide, high)
        else:
            box = QRect(round(around.right() + 8 if pos == "l" else around.left() - wide - 8), round(around.bottom() - high + 10), wide, high)
        box.moveLeft(max(screen.left() + 6, min(screen.right() - wide - 6, box.left())))
        box.moveTop(max(screen.top() + 6, box.top()))
        self.setGeometry(box)
        self.hot, self.born = None, time.monotonic()
        self.show()
        win.top(self)
        halt(self.anim)
        self.anim = animate(self, 0.0, 1.0, 1 if reduced_motion() else 460, self.go, QEasingCurve.Linear)

    def go(self, value):
        self.t = value
        self.update()

    def shut(self):
        if self.isVisible():
            halt(self.anim)
            self.anim = animate(self, self.t, 0.0, 1 if reduced_motion() else 200, self.go, QEasingCurve.Linear, self.hide)

    def place(self, n):
        """(прямоугольник строки, поворот, насколько вылетела). Нижняя строка — первая."""
        late = n * .07
        v = max(0.0, min(1.0, (self.t - late) / (1 - .07 * len(self.rows))))
        v = 1 - (1 - v) ** 3
        side = -1 if self.pos_ != "l" else 1
        bend = n * n * 2.0
        down = self.pos_ == "t"                               # док сверху: веер раскрывается вниз
        y = 14 + n * self.STEP if down else self.height() - 14 - self.HIGH - n * self.STEP
        x = (self.width() - self.WIDE - 14 - bend) if side < 0 else 14 + bend
        y += (1 - v) * (n * self.STEP + 30) * (-1 if down else 1)
        return QRectF(x, y, self.WIDE, self.HIGH), n * 1.0 * -side * -1 * .9 * (-1 if down else 1), v

    def hit(self, at):
        return next((n for n in range(len(self.rows)) if self.place(n)[0].contains(at)), None)

    def mouseMoveEvent(self, event):
        if self.pressed is not None and (event.position() - self.pressed[1]).manhattanLength() > 8 and event.buttons() & Qt.LeftButton:
            from PySide6.QtCore import QMimeData, QUrl
            from PySide6.QtGui import QDrag
            path, self.pressed = self.rows[self.pressed[0]][1], None
            drag, data = QDrag(self), QMimeData()
            data.setUrls([QUrl.fromLocalFile(path)])
            drag.setMimeData(data)
            drag.setPixmap(self.album[path].scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            self.carrying = True
            drag.exec(Qt.CopyAction)
            self.carrying = False
            return self.shut()
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is None:
            return self.shut()
        self.pressed = n, event.position()

    def mouseReleaseEvent(self, event):
        pressed, self.pressed = self.pressed, None
        if pressed is not None and self.hit(event.position()) == pressed[0]:
            from ..hotkey import system
            self.shut()
            try:
                system.launch(self.rows[pressed[0]][1])
            except system.Trouble:
                pass

    def paintEvent(self, _):
        p = painter(self)
        size = QFontMetricsF(face(13, 600))
        for n in reversed(range(len(self.rows))):
            name, path = self.rows[n]
            box, turn, v = self.place(n)
            if v <= .01:
                continue
            p.save()
            p.setOpacity(v)
            icon = QRectF(box.right() - self.HIGH if self.pos_ != "l" else box.left(), box.top(), self.HIGH, self.HIGH)
            p.translate(icon.center())
            p.rotate(turn)
            p.scale(.4 + .6 * v, .4 + .6 * v)
            p.translate(-icon.center())
            words = size.elidedText(name, Qt.ElideMiddle, 236)
            wide = size.horizontalAdvance(words) + 28
            pill = QRectF(icon.left() - wide - 10 if self.pos_ != "l" else icon.right() + 10, box.center().y() - 16, wide, 32)
            path_ = QPainterPath()
            path_.addRoundedRect(pill, 16, 16)
            p.fillPath(path_, QColor(T["ac"]) if self.hot == n else QColor(20, 19, 22, 230))
            text(p, pill, words, 13, T["on"] if self.hot == n else "#FFFFFF", 600)
            p.drawPixmap(icon, self.album[path], QRectF(self.album[path].rect()))
            p.restore()
