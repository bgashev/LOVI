"""PIN удалённого управления: карточка ввода поверх окна и окошко «второй компьютер в сети»."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from .. import pace
from .. import widgets
from ..hotkey import art
from ..studio import face
from ..voiceparts import fill
from ..widgets import T, reduced_motion
from . import draw

TEXTS = {"in": ("lock", "Введи PIN", ""), "pass": ("lock", "Подтверди, что это ты", "Пароль от LOVI ID"), "new": ("pin4", "Придумай PIN", "Четыре цифры"), "rep": ("pin4", "Повтори PIN", "Ещё раз те же цифры")}
WAY = ("pass", "new", "rep")


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def pause(seconds):
    return f"Слишком много попыток. Подожди {max(1, math.ceil(seconds / 60))} мин"


class PinCard(QWidget):
    """mode: in — ввести, set — задать новый (сначала пароль от LOVI ID)."""
    takes_keys = True                # набор с клавиатуры наш, а не чата
    passed = Signal()
    WIDE = 372

    def __init__(self, host, service, mode="in", about=""):
        behind = self.blurred(host)      # снимок, пока нас на нём ещё нет
        super().__init__(host)
        self.behind = behind
        self.service, self.about = service, about
        self.stage = "in" if mode == "in" else "pass"
        self.code, self.first, self.secret = "", "", ""
        self.line, self.bad = "", False
        self.busy = self.good = False
        self.shook = self.good_at = self.gone_at = 0.0
        self.began = self.turned = time.monotonic()
        self.hits, self.over = [], ""
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAccessibleName("PIN удалённого управления")
        self.field = QLineEdit(self)
        self.field.setEchoMode(QLineEdit.Password)
        self.field.setFrame(False)
        self.field.setPlaceholderText("Пароль")
        self.field.setAccessibleName("Пароль от LOVI ID")
        self.field.setFont(face(14, 500))
        self.field.setStyleSheet(f"QLineEdit {{ background: transparent; border: none; color: {T['fg']}; }}")
        self.field.returnPressed.connect(self.next)
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.PreciseTimer)
        pace.tune(self.beat)
        self.beat.timeout.connect(self.step)
        self.setGeometry(host.rect())
        self.lay()
        self.show()
        self.raise_()
        self.wake()

    @staticmethod
    def blurred(host):
        from ..mosaic import soft_copy
        shot = host.grab().toImage().convertToFormat(QImage.Format_RGB32)
        shot.setDevicePixelRatio(1)
        small = shot.scaled(max(1, shot.width() // 4), max(1, shot.height() // 4), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        return soft_copy(small, 3)

    def wake(self):
        self.beat.start()
        (self.field if self.stage == "pass" else self).setFocus()

    def high(self):
        return 322

    def card(self):
        return QRectF((self.width() - self.WIDE) / 2, (self.height() - self.high()) / 2 - 10, self.WIDE, self.high())

    def lay(self):
        box = self.card()
        self.field.setGeometry(round(box.x() + 46), round(box.y() + 162), round(self.WIDE - 216), 36)
        self.field.setVisible(self.stage == "pass" and not self.gone_at)

    def resizeEvent(self, _):
        self.lay()

    # --- ход -------------------------------------------------------------------------
    def turn(self, stage, line="", bad=False):
        self.stage, self.line, self.bad, self.code = stage, line, bad, ""
        self.turned = time.monotonic()
        self.lay()
        self.wake()

    def next(self):
        if self.field.text() and not self.busy:
            self.secret = self.field.text()
            self.turn("new")

    def put(self, code):
        if self.busy or self.good or self.stage == "pass":
            return
        self.code = "".join(c for c in code if c in "0123456789")[:4]
        self.wake()
        if len(self.code) == 4:
            QTimer.singleShot(150, self, self.whole)

    def whole(self):
        code = self.code
        if len(code) != 4 or self.busy:
            return
        if self.stage == "new":
            self.first = code
            self.turn("rep")
        elif self.stage == "rep":
            if code != self.first:
                return self.turn("new", "Не совпало, давай ещё раз", True)
            self.busy = True
            self.service.pin_set(self.secret, code, self.told)
        else:
            self.busy = True
            self.service.pin_open(code, self.told)

    def told(self, good, line):
        """Ответ сервера."""
        self.busy = False
        if good:
            self.good, self.good_at, self.secret = True, time.monotonic(), ""
            QTimer.singleShot(420, self, lambda: self.leave(self.passed.emit))
        elif self.stage == "rep":                # пароль не подошёл или нет сети
            self.field.clear()
            self.turn("pass", line, True)
        else:
            self.line, self.bad, self.shook = line, True, time.monotonic()
            QTimer.singleShot(520, self, lambda: self.put(""))
        self.beat.start()

    def leave(self, then=None):
        if self.gone_at:
            return
        self.gone_at = time.monotonic()
        self.field.hide()
        self.beat.start()

        def out():
            self.hide()
            self.deleteLater()
            if then:
                then()
        QTimer.singleShot(1 if reduced_motion() else 200, self, out)

    def step(self):
        now = time.monotonic()
        self.update()
        if now - max(self.began, self.turned, self.shook, self.good_at, self.gone_at) > .8 and not self.busy:
            self.beat.stop()

    # --- рисуем ------------------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        now, still = time.monotonic(), reduced_motion()
        came = 1.0 if still else ease((now - self.began) / .28)
        if self.gone_at:
            came = 0.0 if still else 1 - ease((now - self.gone_at) / .2)
        radius = widgets.WINDOW["radius"]
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), radius, radius)
        p.setOpacity(came)
        p.save()
        p.setClipPath(shape)
        p.drawImage(self.rect(), self.behind)
        p.restore()
        p.fillPath(shape, draw.faded(T["bg"], .62))
        box = self.card().translated(0, 12 * (1 - came))
        p.setPen(QPen(QColor(T["line"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 30, 30)
        self.hits = []
        icon, title, line = TEXTS[self.stage]
        tone = QColor(T["ok"]) if self.good else None
        x = box.center().x() - 32
        p.drawImage(QRectF(x, box.y() + 24, 64, 60), draw.panes((64, 60), (28, 0, 36, 36), ((4, 8, 50, 50, 17),), tone=tone.name() if tone else None, ground="card"))
        art.sign(p, "ok" if self.good else icon, QRectF(x + 16.5, box.y() + 44.5, 25, 25), T["fg"], 1.9)
        part = 1.0 if still else ease((now - self.turned) / .24)
        p.setOpacity(came * part)
        draw.words(p, QRectF(box.x(), box.y() + 96, box.width(), 26), title, 18, T["fg"], 800, True, Qt.AlignCenter)
        draw.words(p, QRectF(box.x() + 16, box.y() + 122, box.width() - 32, 20), self.line or self.about if self.stage == "in" else self.line or line, 13, T["bad"] if self.bad else T["mu"], 500, align=Qt.AlignCenter)
        y = box.y() + 156
        if self.stage == "pass":
            row = QRectF(box.x() + 28, y, box.width() - 56, 48)
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            p.drawRoundedRect(row, 24, 24)
            self.key(p, QRectF(row.right() - 112, row.y() + 6, 106, 36), "next", "Дальше")
        else:
            shift = 0.0
            if not still and now - self.shook < .32:
                t = (now - self.shook) / .32
                shift = math.sin(t * math.pi * 4) * 5 * (1 - t)
            for n in range(4):
                cell = QRectF(box.center().x() - 131 + n * 68 + shift, y, 58, 66)
                filled = n < len(self.code)
                wrong = self.bad and now - self.shook < .52
                edge = draw.faded(T["bad"], .6) if wrong else draw.faded(T["ac"], .65) if n == len(self.code) and not self.busy else QColor(Qt.transparent)
                p.setPen(QPen(edge, 1.5))
                p.setBrush(draw.faded(T["ok"], .22) if self.good else fill())
                p.drawRoundedRect(cell, 18, 18)
                if filled:
                    calm = .45 + .55 * abs(math.sin(now * 4 - n * .5)) if self.busy else 1.0
                    p.setPen(Qt.NoPen)
                    p.setBrush(draw.faded(T["ok"] if self.good else T["fg"], calm))
                    p.drawEllipse(cell.center(), 6, 6)
        y = box.bottom() - 62 if self.stage != "in" else box.bottom() - 62
        signs = {"forgot": "help", "shut": "x"}
        names = [("forgot", "Забыл PIN"), ("shut", "Отмена")] if self.stage == "in" else [("shut", "Отмена")]
        wides = [QFontMetricsF(face(12, 600)).horizontalAdvance(t) + 46 for _, t in names]
        x = box.center().x() - sum(wides) / 2
        for (key, word), wide in zip(names, wides):
            spot = QRectF(x, y, wide, 30)
            self.hits.append((spot, key))
            draw.tagged(p, spot, signs[key], word, 12, T["fg"] if self.over == key else T["mu"], 600)
            x += wide
        if self.stage in WAY:
            for n in range(3):
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if n <= WAY.index(self.stage) else fill())
                p.drawRoundedRect(QRectF(box.center().x() - 39 + n * 28, box.bottom() - 22, 22, 4), 2, 2)

    def key(self, p, spot, key, word):
        self.hits.append((spot, key))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]).lighter(107 if self.over == key else 100))
        p.drawRoundedRect(spot, spot.height() / 2, spot.height() / 2)
        draw.tagged(p, spot, "next", word, 13, T["on"], after=True)

    # --- мышь и клавиши ------------------------------------------------------------------
    def hit(self, point):
        return next((key for spot, key in self.hits if spot.contains(point)), "")

    def mouseMoveEvent(self, event):
        over = self.hit(event.position())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        key = self.hit(event.position())
        if key == "next":
            self.next()
        elif key == "forgot":
            self.turn("pass")
        elif key == "shut" or not self.card().contains(event.position()):
            self.leave()
        else:
            self.wake()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.leave()
        elif event.key() == Qt.Key_Backspace:
            self.put(self.code[:-1])
        elif event.text() and event.text() in "0123456789":
            self.bad, self.line = False, ""
            self.put(self.code + event.text())
        event.accept()


class Nearby(QWidget):
    """Окошко под полоской, пока PIN ещё нет: кто в сети и зачем PIN."""
    make = Signal()
    WIDE, HIGH = 330, 226

    def __init__(self, host, device, anchor):
        super().__init__(host)
        self.device, self.over, self.hits = device, "", []
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(f"«{device.name}» в сети")
        self.setGeometry(host.rect())
        self.at = QPointF(max(12, min(anchor.x() - self.WIDE, host.width() - self.WIDE - 12)), anchor.y() + 14)
        self.began, self.gone_at = time.monotonic(), 0.0
        self.beat = QTimer(self)
        pace.tune(self.beat)
        self.beat.timeout.connect(self.step)
        self.beat.start()
        self.show()
        self.raise_()
        self.setFocus()

    def step(self):
        self.update()
        if time.monotonic() - max(self.began, self.gone_at) > .5:
            self.beat.stop()

    def leave(self, then=None):
        if self.gone_at:
            return
        self.gone_at = time.monotonic()
        self.beat.start()

        def out():
            self.hide()
            self.deleteLater()
            if then:
                then()
        QTimer.singleShot(1 if reduced_motion() else 170, self, out)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        now, still = time.monotonic(), reduced_motion()
        came = 1.0 if still else ease((now - self.began) / .26)
        if self.gone_at:
            came = 0.0 if still else 1 - ease((now - self.gone_at) / .17)
        p.setOpacity(came)
        box = QRectF(self.at.x(), self.at.y() - 8 * (1 - came), self.WIDE, self.HIGH)
        p.setPen(Qt.NoPen)
        for grow in range(2, 25, 2):
            p.setBrush(QColor(0, 0, 0, 5 if draw.dark() else 2))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 6, grow, grow + 6), 28 + grow, 28 + grow)
        p.setPen(QPen(QColor(T["line"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 28, 28)
        p.save()
        p.translate(box.x() + 20, box.y() + 20)
        p.scale(.6, .6)
        screen = draw.computer(p, 0, 0, self.device.kind, True, "card")
        p.setPen(Qt.NoPen)
        p.setBrush(draw.faded(T["fg"], .5))
        for n, high in enumerate((8, 13, 19, 13, 8)):
            p.drawRoundedRect(QRectF(screen.center().x() - 25 + n * 10 + 2, screen.bottom() - 16 - high, 6, high), 3, 3)
        p.restore()
        draw.words(p, QRectF(box.x() + 128, box.y() + 34, 184, 26), self.device.name, 17, T["fg"], 800, True)
        p.setBrush(QColor(T["ok"]))
        p.drawEllipse(QPointF(box.x() + 132, box.y() + 72), 4, 4)
        draw.words(p, QRectF(box.x() + 143, box.y() + 62, 150, 20), "в сети", 13, T["mu"], 500)
        p.setPen(QColor(T["mu"]))
        p.setFont(face(13, 500))
        p.drawText(QRectF(box.x() + 22, box.y() + 102, box.width() - 44, 60), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, "Создай PIN-код, и отсюда можно будет видеть, что делает этот компьютер, и управлять им.")
        self.hits = [(QRectF(box.x() + 22, box.bottom() - 60, 148, 40), "make"), (QRectF(box.x() + 176, box.bottom() - 60, 114, 40), "later")]
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]).lighter(107 if self.over == "make" else 100))
        p.drawRoundedRect(self.hits[0][0], 20, 20)
        draw.tagged(p, self.hits[0][0], "pin4", "Создать PIN", 13, T["on"])
        draw.tagged(p, self.hits[1][0], "x", "Не сейчас", 12, T["fg"] if self.over == "later" else T["mu"], 600)

    def hit(self, point):
        return next((key for spot, key in self.hits if spot.contains(point)), "")

    def mouseMoveEvent(self, event):
        over = self.hit(event.position())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)
            self.update()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        key = self.hit(event.position())
        if key == "make":
            self.leave(self.make.emit)
        elif key == "later" or not QRectF(self.at.x(), self.at.y(), self.WIDE, self.HIGH).contains(event.position()):
            self.leave()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.leave()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.leave(self.make.emit)
        event.accept()
