"""Поверх экрана: выбор места, плашка записи, плашка исполнения и рамка «вот оно»."""
import sys
import time

from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QImage, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..hotkey import art
from ..screenrec import system
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, animate
from . import eye, watch

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
LEFT = Qt.AlignLeft | Qt.AlignVCenter
INK, NIGHT, DIM = "#FFFFFF", QColor(24, 22, 20, 246), "#B4ADA4"


def native(screen, x, y):
    """Точка окна → координаты мыши системы. На Windows у каждого монитора свой масштаб."""
    base, k = screen.geometry().topLeft(), screen.devicePixelRatio() if sys.platform == "win32" else 1.0
    return base.x() + x * k, base.y() + y * k


def local(screen, x, y):
    base, k = screen.geometry().topLeft(), screen.devicePixelRatio() if sys.platform == "win32" else 1.0
    return (x - base.x()) / k, (y - base.y()) / k


def holder(x, y):
    """Монитор, на котором лежит точка системы."""
    for one in QGuiApplication.screens():
        a, b = local(one, x, y)
        if 0 <= a < one.geometry().width() and 0 <= b < one.geometry().height():
            return one
    return QGuiApplication.primaryScreen()


def pill(p, box, radius=None):
    p.setPen(QPen(QColor(255, 255, 255, 34), 1))
    p.setBrush(NIGHT)
    p.drawRoundedRect(box, radius or box.height() / 2, radius or box.height() / 2)


def capsule(p, box, words, main, hot):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["ac"]).lighter(112 if hot else 100) if main else QColor(255, 255, 255, 44 if hot else 26))
    p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
    text(p, box, words, 13, INK, 700)


class Sheet(QWidget):
    """Один монитор: на нём застывший снимок, человек обводит место или просто щёлкает по кнопке."""

    def __init__(self, picker, screen):
        super().__init__(None, FLAGS)
        self.picker, self.screen_ = picker, screen
        self.setGeometry(screen.geometry())
        self.setCursor(Qt.CrossCursor)
        self.setMouseTracking(True)
        self.setAccessibleName("Выбор места на экране")
        self.start, self.box, self.dot, self.hot, self.shade = None, QRectF(), None, "", 0.0
        x, y = native(screen, 0, 0)
        k = screen.devicePixelRatio() if sys.platform == "win32" else 1.0
        full, corner = picker.image, picker.corner
        z = eye.density()
        part = full.crop((round((x - corner[0]) * z), round((y - corner[1]) * z), round((x - corner[0] + self.width() * k) * z), round((y - corner[1] + self.height() * k) * z)))
        data = part.convert("RGBX").tobytes("raw", "BGRX")
        self.photo = QImage(data, part.width, part.height, part.width * 4, QImage.Format_RGB32).copy()

    def open(self):
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        animate(self, 0.0, 1.0, 180, self.rise, QEasingCurve.OutCubic)

    def rise(self, value):
        self.shade = value
        self.update()

    def buttons(self):
        """Плашка сверху; если обводят прямо под ней, она уходит вниз."""
        wide = 520 if self.box.isNull() or self.picker.only_point else 640
        low = not self.box.isNull() and self.box.top() < 96
        plate = QRectF((self.width() - wide) / 2, self.height() - 92 if low else 28, wide, 64)
        found = {"no": QRectF(plate.right() - 112, plate.top() + 12, 100, 40)}
        if self.ready():
            found = {"yes": QRectF(plate.right() - 112, plate.top() + 12, 100, 40), "no": QRectF(plate.right() - 220, plate.top() + 12, 100, 40)}
        return plate, found

    def ready(self):
        return self.dot is not None

    def mousePressEvent(self, event):
        at = event.position()
        if event.button() == Qt.RightButton:
            return self.picker.finish(None)
        plate, found = self.buttons()
        for key, box in found.items():
            if box.contains(at):
                return self.done() if key == "yes" else self.picker.finish(None)
        if plate.contains(at):
            return
        self.picker.only(self)
        if self.picker.only_point:
            self.dot = at
        elif not self.box.isNull() and self.box.contains(at):
            self.dot = at                    # щёлкнул внутри рамки: сюда и жать
        else:
            self.start, self.box, self.dot = at, QRectF(), None
        self.update()

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.start is not None:
            self.box = QRectF(self.start, at).normalized().intersected(QRectF(self.rect()))
        hot = next((k for k, b in self.buttons()[1].items() if b.contains(at)), "")
        self.hot = hot
        self.setCursor(Qt.PointingHandCursor if hot else Qt.CrossCursor)
        self.update()

    def mouseReleaseEvent(self, event):
        if self.start is None:
            return
        at, self.start = event.position(), None
        z = self.photo.width() / max(1, self.width())
        if self.box.width() < 12 or self.box.height() < 10:      # просто щёлкнул: рамку подберём сами
            part, corner = watch.frame_for(self.pillow(), at.x() * z, at.y() * z)
            self.box = QRectF(corner[0] / z, corner[1] / z, part.width / z, part.height / z)
            self.dot = at
        else:
            self.dot = self.box.center()
        self.update()

    def pillow(self):
        from ..screentext.engine import pillow
        return pillow(self.photo)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.picker.finish(None)
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.ready():
            self.done()

    def done(self):
        x, y = native(self.screen_, self.dot.x(), self.dot.y())
        found = {"at": [round(x), round(y)]}
        if not self.picker.only_point:
            z = self.photo.width() / max(1, self.width())
            a, b = max(0, round(self.box.left() * z)), max(0, round(self.box.top() * z))
            c, d = min(self.photo.width(), round(self.box.right() * z)), min(self.photo.height(), round(self.box.bottom() * z))
            found.update(image=self.pillow().crop((a, b, c, d)), spot=[round(self.dot.x() * z) - a, round(self.dot.y() * z) - b])
        self.picker.finish(found)

    def paintEvent(self, _):
        p = painter(self)
        whole = QRectF(self.rect())
        p.drawImage(whole, self.photo)
        veil = QPainterPath()
        veil.addRect(whole)
        if not self.box.isNull():
            hole = QPainterPath()
            hole.addRoundedRect(self.box, 8, 8)
            veil = veil.subtracted(hole)
        p.fillPath(veil, QColor(10, 9, 8, round(118 * self.shade)))
        if not self.box.isNull():
            p.setPen(QPen(QColor(T["ac"]), 2.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(self.box.adjusted(-1.2, -1.2, 1.2, 1.2), 9, 9)
        if self.dot is not None:
            p.setPen(QPen(QColor(255, 255, 255, 235), 2.4))
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(self.dot, 7, 7)
        plate, found = self.buttons()
        p.setOpacity(self.shade)
        pill(p, plate)
        title, hint = self.picker.words(self)
        room = min(b.left() for b in found.values()) - plate.left() - 40
        text(p, QRectF(plate.left() + 28, plate.top() + 12, room, 20), title, 14, INK, 700, align=LEFT, elide=True)
        text(p, QRectF(plate.left() + 28, plate.top() + 33, room, 18), hint, 11.5, DIM, 500, align=LEFT, elide=True)
        for key, box in found.items():
            capsule(p, box, "Готово" if key == "yes" else "Отмена", key == "yes", self.hot == key)


class Picker(QObject):
    """Снимок всех экранов и листы поверх них. picked: {at, spot, image} или None."""
    picked = Signal(object)

    def __init__(self, only_point=False, title="", parent=None):
        super().__init__(parent)
        self.only_point, self.title, self.sent = only_point, title, False
        self.image, self.corner = eye.screen()
        self.sheets = [Sheet(self, one) for one in QGuiApplication.screens()]

    def open(self):
        for one in self.sheets:
            one.open()

    def only(self, sheet):
        for one in self.sheets:
            if one is not sheet and (one.dot is not None or not one.box.isNull()):
                one.box, one.dot = QRectF(), None
                one.update()

    def words(self, sheet):
        if self.only_point:
            return self.title or "Щёлкни по месту", "Можно щёлкнуть ещё раз и поправить" if sheet.ready() else "Esc: передумал"
        if sheet.ready():
            return "Сюда и буду нажимать", "Щёлкни внутри рамки, чтобы сдвинуть точку, или обведи заново"
        return self.title or "Щёлкни по кнопке или обведи её", "Запомню, как она выглядит, и найду, даже если окно сдвинут"

    def finish(self, found):
        if self.sent:
            return
        self.sent = True
        for one in self.sheets:
            one.hide()
            one.deleteLater()
        self.picked.emit(found)


class Pill(QWidget):
    """Общая плашка внизу экрана: строка, подпись и кнопки. Не забирает фокус и не попадает в снимки."""
    HIGH = 64

    def __init__(self, wide, buttons):
        super().__init__(None, FLAGS | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.setFixedSize(wide, self.HIGH)
        self.line, self.under, self.hot, self.high_up = "", "", "", False
        self.cells, x = {}, wide - 12
        for key, words, main in reversed(buttons):
            w = round(QFontMetricsF(face(13, 700)).horizontalAdvance(words)) + 34
            x -= w
            self.cells[key] = (QRectF(x, 12, w, 40), words, main)
            x -= 8
        self.room = x
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.update)
        pace.tune(self.clock)

    act = Signal(str)

    def open(self, screen=None):
        self.home = screen or QGuiApplication.primaryScreen()
        self.put(False)
        self.show()
        system.hide_from_capture(self)
        self.clock.start()

    def put(self, up):
        self.high_up = up
        area = self.home.availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.top() + 18 if up else area.bottom() - self.HIGH - 18)

    def covers(self, box):
        """Плашка легла на нужное место: уходит к другому краю."""
        if self.geometry().adjusted(-20, -20, 20, 20).intersects(box):
            self.put(not self.high_up)

    def say(self, line, under=None):
        self.line = line
        if under is not None:
            self.under = under
        self.update()

    def holds(self, x, y):
        a, b = local(holder(x, y), x, y)
        base = holder(x, y).geometry().topLeft()
        return self.isVisible() and self.geometry().contains(round(a + base.x()), round(b + base.y()))

    def mouseMoveEvent(self, event):
        self.hot = next((k for k, (b, *_) in self.cells.items() if b.contains(event.position())), "")
        self.setCursor(Qt.PointingHandCursor if self.hot else Qt.ArrowCursor)

    def leaveEvent(self, _):
        self.hot = ""

    def mouseReleaseEvent(self, event):
        for key, (box, *_) in self.cells.items():
            if box.contains(event.position()):
                return self.act.emit(key)

    def paintEvent(self, _):
        p = painter(self)
        pill(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5))
        self.mark(p, QRectF(18, 20, 24, 24))
        text(p, QRectF(54, 12, self.room - 60, 20), self.line, 14, INK, 700, align=LEFT, elide=True)
        text(p, QRectF(54, 33, self.room - 60, 18), self.under, 11.5, DIM, 500, align=LEFT, elide=True)
        for key, (box, words, main) in self.cells.items():
            capsule(p, box, words, main, self.hot == key)

    def mark(self, p, box):
        pass


class RecordPill(Pill):
    def __init__(self):
        super().__init__(620, (("no", "Отмена", False), ("pause", "Пауза", False), ("yes", "Готово", True)))
        self.began, self.paused, self.saved = time.monotonic(), False, 0.0
        self.under = "Пароли не вводи: они запишутся как текст"
        self.setAccessibleName("Идёт запись действий")

    def seconds(self):
        return self.saved + (0 if self.paused else time.monotonic() - self.began)

    def pause(self, on):
        if on != self.paused:
            self.saved, self.began, self.paused = self.seconds(), time.monotonic(), on
            box, _, main = self.cells["pause"]
            self.cells["pause"] = box, "Дальше" if on else "Пауза", main

    def mark(self, p, box):
        import math
        s = int(self.seconds())
        self.line = f"{'Пауза' if self.paused else 'Записываю'} {s // 60}:{s % 60:02d}"
        red = QColor("#FF4B3A")
        red.setAlphaF(.35 if self.paused else .6 + .4 * math.sin(time.monotonic() * 4))
        p.setPen(Qt.NoPen)
        p.setBrush(red)
        p.drawEllipse(box.center(), 7, 7)


class RunPill(Pill):
    def __init__(self):
        super().__init__(520, (("stop", "Стоп", True),))
        self.waits = False
        self.setAccessibleName("Clicker работает")

    def mark(self, p, box):
        turn = time.monotonic() * (140 if self.waits else 320) % 360
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 40), 3))
        p.drawEllipse(box.center(), 9, 9)
        p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(box.center().x() - 9, box.center().y() - 9, 18, 18), round(-turn * 16), 90 * 16)


class Found(QWidget):
    """Рамка на том, что нашли: мелькнула и растаяла. Мышь её не видит."""

    def __init__(self):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.t, self.anim = 1.0, None

    def flash(self, box):
        x, y, w, h = box
        screen = holder(x + w / 2, y + h / 2)
        a, b = local(screen, x, y)
        c, d = local(screen, x + w, y + h)
        base = screen.geometry().topLeft()
        place = QRect(round(a + base.x()) - 12, round(b + base.y()) - 12, round(c - a) + 24, round(d - b) + 24)
        self.setGeometry(place)
        if not self.isVisible():
            self.show()
            system.hide_from_capture(self)
        halt(self.anim)
        self.anim = animate(self, 0.0, 1.0, 620, self.go, QEasingCurve.OutCubic, self.hide)
        return place

    def go(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        ink = QColor(T["ac"])
        ink.setAlphaF(max(0.0, 1 - self.t))
        by = 8 * (1 - self.t) + 2
        p.setPen(QPen(ink, 3))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(by, by, -by, -by), 11, 11)
