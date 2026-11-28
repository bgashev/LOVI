"""Компрессор «Лупа»: слева настоящее «до / после», справа вес и капсула качества.

Картинка «после» делается тем же кодом, что и готовый файл (compress.preview).
Под курсором лупа: увеличенный кусок, левая половина «до», правая «после»."""
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from . import compress, convert, pdfmaker
from .converter import Choice, clock, files, natural, weight
from .island import faded
from .parts import font
from .smart import halt
from .widgets import T, WINDOW, animate, button, label, window_shape

TOP, BOTTOM, SIDE = 52, 78, 24
ZOOMS = (2, 3, 4, 6, 8, 12)
TONES = ("ok", "ac", "bad")
LONG = 3200  # длинная сторона страницы PDF для лупы, px
BROWSE = ("PDF, фото, видео, звук (*.pdf " +
          " ".join("*" + e for e in (*pdfmaker.TYPES, ".gif", *convert.VIDEO_TYPES,
                                     *convert.AUDIO_TYPES)) + ")")


# ------------------------------------------------------------- картинки
def _from_bytes(data):
    image = QImage()
    if not image.loadFromData(data):
        raise convert.Failed("не получилось показать кадр")
    return image


def _from_pil(image):
    if image.mode == "CMYK":
        image = convert._rgb_from_cmyk(image)
    image = image.convert("RGBA")
    data = image.tobytes()
    return QImage(data, image.width, image.height, image.width * 4,
                  QImage.Format_RGBA8888).copy()


def _from_pdf(data, folder, name):
    from PySide6.QtPdf import QPdfDocument
    path = os.path.join(folder, name)
    with open(path, "wb") as file:
        file.write(data)
    document = QPdfDocument(None)
    try:
        if document.load(path) != QPdfDocument.Error.None_:
            raise convert.Failed("эту страницу не получилось показать")
        points = document.pagePointSize(0)
        scale = LONG / max(points.width(), points.height(), 1)
        size = QSize(max(round(points.width() * scale), 1), max(round(points.height() * scale), 1))
        page = document.render(0, size)
        if page.isNull():
            raise convert.Failed("эту страницу не получилось показать")
        sheet = QImage(page.size(), QImage.Format_RGB32)
        sheet.fill(Qt.white)
        p = QPainter(sheet)
        p.drawImage(0, 0, page)
        p.end()
        return sheet
    finally:
        document.close()


def pictures(source, k, spot, folder, cancelled):
    """(до, после, звук) как QImage; считается в стороне от окна."""
    shown = compress.preview(source, k, spot, folder, cancelled)
    if source.kind == "pdf":
        return (_from_pdf(shown.before, folder, "before.pdf"),
                _from_pdf(shown.after, folder, "after.pdf"), ())
    if source.kind == "img":
        return _from_pil(shown.before), _from_pil(shown.after), ()
    return _from_bytes(shown.before), _from_bytes(shown.after), shown.sound


class Player:
    """Проиграть кусочек WAV средствами системы."""

    def __init__(self):
        self.process = None

    def available(self):
        return os.name == "nt" or bool(self.command())

    def command(self):
        name = "afplay" if sys.platform == "darwin" else "aplay"
        return shutil.which(name)

    def play(self, path):
        self.stop()
        try:
            if os.name == "nt":
                import winsound
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
            elif self.command():
                self.process = subprocess.Popen([self.command(), path],
                                                stdout=subprocess.DEVNULL,
                                                stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def stop(self):
        try:
            if os.name == "nt":
                import winsound
                winsound.PlaySound(None, 0)
            elif self.process and self.process.poll() is None:
                self.process.kill()
        except Exception:
            pass


# ---------------------------------------------------------------- виджеты
ROUGH = (.025, .04, .06, .08, .11)  # мозаика, пока ждём; до резкой не доходит
SHARPEN = (.14, .22, .36)           # новое проявляется из крупного в мелкое
STEP_TIME, RESOLVE, FRESH = .55, .36, 2.4


def noise(seed):
    x = math.sin(seed * 127.1 + 3.7) * 43758.5
    return x - math.floor(x)


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


class Loupe(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("До и после сжатия")
        self.before = self.after = None
        self.cache = {}
        self.zoom = 4
        self.point, self.locked = None, False
        self.text, self.busy = "", False
        self.since, self.landed = 0.0, -9.0  # когда начали проявлять и когда проявилось
        self.progress = None  # ход настоящего сжатия
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def show_pair(self, before, after):
        fresh = after is not None and self.after is not None
        self.before, self.after, self.cache = before, after, {}
        self.landed = time.monotonic() if fresh else -9.0
        if fresh and not self.timer.isActive():
            self.timer.start(33)
        self.update()

    def say(self, text):
        self.text = text
        self.update()

    def set_busy(self, on):
        """Пока готовится новый предпросмотр, кадр лежит крупной мозаикой и «проявляется»."""
        if on and not self.busy:
            self.since = time.monotonic()
        self.busy = on
        if on and not self.timer.isActive():
            self.timer.start(33)
        self.update()

    def tick(self):
        if not self.busy and time.monotonic() - self.landed > FRESH:
            self.timer.stop()
        self.update()

    def frame(self):
        if not self.before:
            return QRectF()
        room = QRectF(self.rect()).adjusted(8, 6, -8, -10)
        scale = min(room.width() / self.before.width(), room.height() / self.before.height())
        w, h = self.before.width() * scale, self.before.height() * scale
        return QRectF(room.center().x() - w / 2, room.center().y() - h / 2, w, h)

    def fitted(self, which, size):
        key = (which, size.width(), size.height())
        if key not in self.cache:
            image = self.before if which == 0 else self.after
            self.cache[key] = image.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        return self.cache[key]

    # --- мышь ---
    def mouseMoveEvent(self, event):
        inside = self.frame().contains(event.position()) and not self.locked
        self.point = event.position() if inside else None
        self.setCursor(Qt.CrossCursor if inside else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.point = None
        self.update()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            index = ZOOMS.index(self.zoom) + (1 if delta > 0 else -1)
            self.zoom = ZOOMS[min(max(index, 0), len(ZOOMS) - 1)]
            self.update()
        event.accept()

    # --- рисунок ---
    def tag(self, p, text, centre):
        p.setFont(font(10))
        wide = QFontMetricsF(p.font()).horizontalAdvance(text) + 16
        box = QRectF(centre.x() - wide / 2, centre.y() - 10, wide, 20)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 160))
        p.drawRoundedRect(box, 10, 10)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(box, Qt.AlignCenter, text)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        if not self.before:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(14))
            p.drawText(QRectF(self.rect()).adjusted(20, 0, -20, 0),
                       Qt.AlignCenter | Qt.TextWordWrap, self.text)
            if self.busy:
                self.spinner(p, QPointF(self.width() / 2, self.height() / 2 - 40))
            return
        frame = self.frame()
        shape = QPainterPath()
        shape.addRoundedRect(frame, 12, 12)
        p.setPen(Qt.NoPen)
        for spread in (9, 6, 3):  # мягкая тень листа
            p.setBrush(QColor(0, 0, 0, 9))
            p.drawRoundedRect(frame.adjusted(-spread, -spread + 4, spread, spread + 4), 16, 16)
        ratio = self.devicePixelRatioF()
        size = QSize(max(round(frame.width() * ratio), 1), max(round(frame.height() * ratio), 1))
        now = time.monotonic()
        grown = (now - self.landed) / RESOLVE  # новое проявляется из мозаики в резкость
        p.save()
        p.setClipPath(shape)
        p.fillRect(frame, QColor(T["card"]))
        if self.busy:
            step = min(int((now - self.since) / STEP_TIME), len(ROUGH) - 1)
            p.drawImage(frame, self.mosaic(ROUGH[step], size))
            self.sparks(p, frame, ROUGH[step], now)
        elif grown < 1:
            p.drawImage(frame, self.mosaic(SHARPEN[int(max(grown, 0) * len(SHARPEN))], size))
        else:
            p.drawImage(frame, self.fitted(1, size))  # сравнение живёт в лупе под курсором
        if self.progress is not None:  # идёт сжатие: резкое наступает вместе с ним
            edge = frame.left() + frame.width() * self.progress
            rest = QRectF(edge, frame.top(), frame.right() - edge, frame.height())
            p.save()
            p.setClipRect(rest, Qt.IntersectClip)
            p.drawImage(frame, self.mosaic(.06, size))
            p.restore()
            p.fillRect(QRectF(edge - 1, frame.top(), 2.5, frame.height()), QColor(T["ac"]))
        since = now - self.landed - RESOLVE
        if not self.busy and 0 <= since < .45:
            p.fillRect(frame, QColor(255, 255, 255, int(150 * (1 - since / .45))))
        p.restore()
        corner = QPointF(frame.right() - 48, frame.bottom() - 18)
        if self.busy:
            self.badge(p, "ЕЩЁ ГРУБО", corner, T["ac"], T["on"])
            self.developing(p, frame, now)
        elif now - self.landed < FRESH:
            self.badge(p, "✓ НОВОЕ", corner, T["ok"], "#FFFFFF")
        else:
            self.tag(p, "ПОСЛЕ", corner)
        if self.point is not None and not self.busy:  # в лупе не должно быть старого кадра
            self.paint_lens(p, frame)

    def mosaic(self, level, size):
        key = ("mosaic", level, size.width(), size.height())
        if key not in self.cache:
            small = self.after.scaled(max(int(self.width() * level), 3),
                                      max(int(self.height() * level), 3),
                                      Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self.cache[key] = small.scaled(size, Qt.IgnoreAspectRatio, Qt.FastTransformation)
        return self.cache[key]

    def sparks(self, p, frame, level, now):
        """Вспыхивающие клетки: видно, что работа идёт."""
        columns = max(int(self.width() * level), 3)
        rows = max(int(self.height() * level), 3)
        wide, high = frame.width() / columns, frame.height() / rows
        for i in range(34):
            turn = now * 1.6 + noise(i)
            colour = QColor(T["ac"])
            colour.setAlphaF(.55 * math.sin(turn % 1 * math.pi))
            seed = i + int(turn) * 41
            p.fillRect(QRectF(frame.left() + int(noise(seed) * columns) * wide,
                              frame.top() + int(noise(seed + .5) * rows) * high, wide, high),
                       colour)

    def badge(self, p, text, centre, fill, ink):
        p.setFont(font(10))
        wide = QFontMetricsF(p.font()).horizontalAdvance(text) + 20
        box = QRectF(centre.x() + 32 - wide, centre.y() - 12, wide, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fill))
        p.drawRoundedRect(box, 12, 12)
        p.setPen(QColor(ink))
        p.drawText(box, Qt.AlignCenter, text)

    def developing(self, p, frame, now):
        passed = now - self.since
        words = "Проявляю новое"
        if passed >= 3:
            words += f" · 0:{int(passed):02d}" if passed < 60 else f" · {clock(passed)}"
        p.setFont(font(13))
        wide = min(max(QFontMetricsF(p.font()).horizontalAdvance(words) + 86, 200), frame.width())
        box = QRectF(frame.center().x() - wide / 2, frame.center().y() - 32, wide, 64)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 190))
        p.drawRoundedRect(box, 32, 32)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 3.5, Qt.SolidLine, Qt.RoundCap))
        spin = QPointF(box.left() + 33, box.center().y())
        p.drawArc(QRectF(spin.x() - 12, spin.y() - 12, 24, 24), int(-now * 340 % 360) * 16, 230 * 16)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QRectF(box.left() + 58, box.top() + 11, wide - 70, 22), Qt.AlignVCenter, words)
        step = int(passed / STEP_TIME)
        last = len(ROUGH) - 1
        p.setPen(Qt.NoPen)
        for i in range(len(ROUGH)):
            colour = QColor(T["ac"] if i <= min(step, last) else "#FFFFFF")
            if i > min(step, last):
                colour.setAlpha(55)
            elif i == min(step, last):
                colour.setAlphaF(.4 + .6 * abs(math.sin(now * 6)))
            p.setBrush(colour)
            p.drawRoundedRect(QRectF(box.left() + 59 + i * 21, box.top() + 43, 16, 5), 2.5, 2.5)

    def spinner(self, p, centre):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawEllipse(centre, 13, 13)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#FFFFFF"), 2.2, Qt.SolidLine, Qt.RoundCap))
        turn = int(-time.monotonic() * 360 % 360)
        p.drawArc(QRectF(centre.x() - 7, centre.y() - 7, 14, 14), turn * 16, 250 * 16)

    def paint_lens(self, p, frame):
        radius = min(118.0, self.width() * .27, self.height() * .3)
        centre = self.point
        circle = QPainterPath()
        circle.addEllipse(centre, radius, radius)
        fx = (centre.x() - frame.left()) / frame.width()
        fy = (centre.y() - frame.top()) / frame.height()
        target = QRectF(centre.x() - radius, centre.y() - radius, 2 * radius, 2 * radius)
        p.save()
        p.setClipPath(circle)
        p.fillRect(target, QColor(T["soft"]))
        for half, image in enumerate((self.before, self.after)):
            wide = 2 * radius / (frame.width() * self.zoom) * image.width()
            high = 2 * radius / (frame.height() * self.zoom) * image.height()
            source = QRectF(fx * image.width() - wide / 2, fy * image.height() - high / 2,
                            wide, high)
            p.save()
            p.setClipRect(QRectF(target.left() + half * radius, target.top(), radius,
                                 2 * radius), Qt.IntersectClip)
            # крупнее двух экранных точек на пиксель: показываем пиксели как есть
            p.setRenderHint(QPainter.SmoothPixmapTransform, 2 * radius / max(wide, 1) < 2)
            p.drawImage(target, image, source)
            p.restore()
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 3))
        p.drawEllipse(centre, radius, radius)
        p.setPen(QPen(QColor(T["ac"]), 1.5))
        p.drawLine(centre - QPointF(0, radius), centre + QPointF(0, radius))
        self.tag(p, "ДО", centre + QPointF(-34, radius - 22))
        self.tag(p, "ПОСЛЕ", centre + QPointF(38, radius - 22))
        self.tag(p, f"×{self.zoom}", centre - QPointF(0, radius))


class Capsule(QWidget):
    """Ползунок-капсула из загрузчика: чем правее налито, тем чётче и тяжелее."""
    moved = Signal(float)
    HIGH = 68

    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Вес и качество")
        self.setFixedHeight(self.HIGH)
        self.k, self.level, self.speed, self.wake, self.keyed = .5, 0.0, 0.0, 0.0, False
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)

    def showEvent(self, _):
        self.timer.start(33)

    def hideEvent(self, _):
        self.timer.stop()

    def set(self, k):
        self.k = min(max(k, 0.0), 1.0)
        self.update()

    def move_to(self, k):
        if self.isEnabled():
            self.set(k)
            self.moved.emit(self.k)

    def step(self):
        goal = .12 + .86 * self.k
        self.speed = (self.speed + (goal - self.level) * .18) * .66
        self.level += self.speed
        self.wake = max(self.wake * .9, min(1.0, abs(self.speed) * 22))
        self.update()

    def at(self, x):
        self.move_to((x / max(self.width(), 1) - .12) / .86)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.keyed = False
            self.setFocus(Qt.MouseFocusReason)
            self.at(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.at(event.position().x())

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.move_to(self.k + (.03 if delta > 0 else -.03))
        event.accept()

    def keyPressEvent(self, event):
        shift = {Qt.Key_Left: -.03, Qt.Key_Right: .03, Qt.Key_Home: -1, Qt.Key_End: 1}
        if event.key() in shift:
            self.keyed = True
            self.move_to(self.k + shift[event.key()])
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        w, h = self.width(), self.HIGH
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        p.fillPath(shape, QColor(T["bg"]))
        t, edge, swell = time.monotonic(), w * self.level, 4.5 + self.wake * 5

        def wave(shift, lead):
            path = QPainterPath(QPointF(-2, -2))
            for y in range(-2, h + 5, 4):
                path.lineTo(edge + lead + math.sin(y * .13 + t * 3 + shift) * swell, y)
            path.lineTo(-2, h + 4)
            path.closeSubpath()
            return path

        def words(ink=None):
            p.setFont(font(13))
            p.setPen(QColor(ink or T["mu"]))
            box = QRectF(24, 0, w - 48, h)
            p.drawText(box, Qt.AlignLeft | Qt.AlignVCenter, "Легче")
            p.drawText(box, Qt.AlignRight | Qt.AlignVCenter, "Чётче")

        p.save()
        p.setClipPath(shape)
        words()
        p.fillPath(wave(2.1, 6), faded("ac", .43))
        front = wave(0.0, 0)
        p.fillPath(front, QColor(T["ac"]))
        p.setClipPath(front, Qt.IntersectClip)
        words(T["on"])
        p.restore()
        if self.hasFocus() and self.keyed:
            p.setPen(QPen(QColor(T["fg"]), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)


class Badge(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.text, self.tone = "", 0

    def set(self, text, tone):
        self.text, self.tone = text, tone
        self.setAccessibleName(text)
        self.update()

    def paintEvent(self, _):
        if not self.text:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(font(12))
        metrics = QFontMetricsF(p.font())
        text = metrics.elidedText(self.text, Qt.ElideRight, self.width() - 36)
        wide = metrics.horizontalAdvance(text) + 36
        box = QRectF((self.width() - wide) / 2, 0, wide, self.height())
        p.setPen(Qt.NoPen)
        p.setBrush(faded(TONES[self.tone], .15))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        p.setBrush(QColor(T[TONES[self.tone]]))
        p.drawEllipse(QPointF(box.left() + 15, box.center().y()), 3.5, 3.5)
        p.setPen(QColor(T[TONES[self.tone]]))
        p.drawText(box.adjusted(25, 0, -8, 0), Qt.AlignLeft | Qt.AlignVCenter, text)


class Scrub(QWidget):
    """Тонкая дорожка: из какого места ролика брать кадр или звук."""
    moved = Signal(float)

    def __init__(self, parent):
        super().__init__(parent)
        self.value, self.length = .3, 0.0
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Момент для предпросмотра")

    def set(self, value, length):
        self.value, self.length = value, length
        self.update()

    def at(self, x):
        self.value = min(max((x - 8) / max(self.width() - 76, 1), 0), 1)
        self.update()

    def mousePressEvent(self, event):
        self.at(event.position().x())

    def mouseMoveEvent(self, event):
        self.at(event.position().x())

    def mouseReleaseEvent(self, _):
        self.moved.emit(self.value)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            step = .05 if event.key() == Qt.Key_Right else -.05
            self.value = min(max(self.value + step, 0), 1)
            self.update()
            self.moved.emit(self.value)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        middle, wide = self.height() / 2, self.width() - 76
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(8, middle - 3, wide, 6), 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(8, middle - 3, wide * self.value, 6), 3, 3)
        p.drawEllipse(QPointF(8 + wide * self.value, middle), 7, 7)
        p.setFont(font(12))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(self.width() - 60, 0, 58, self.height()), Qt.AlignRight | Qt.AlignVCenter,
                   clock(self.value * self.length))


class Report(QWidget):
    """Итог: вес, четыре цифры и что делать дальше."""

    def __init__(self, parent):
        super().__init__(parent)
        self.big, self.sub, self.stats, self.errors, self.good = "", "", [], [], True
        self.shown, self.anim = 1.0, None
        self.open_btn = button("Открыть", "go")
        self.folder_btn = button("Показать в папке", "soft")
        self.again_btn = button("Ещё раз", "soft")
        self.new_btn = button("Новые файлы", "soft")
        self.buttons = (self.open_btn, self.folder_btn, self.again_btn, self.new_btn)
        for item in self.buttons:
            item.setParent(self)

    def start(self, big, sub, stats, errors, good):
        self.big, self.sub, self.stats, self.errors, self.good = big, sub, stats, errors, good
        self.open_btn.setVisible(good)
        self.folder_btn.setVisible(good)
        halt(self.anim)

        def step(v):
            self.shown = v
            self.update()

        self.shown = 0.0
        curve = QEasingCurve(QEasingCurve.OutBack)
        self.anim = animate(self, 0.0, 1.0, 640, step, curve)
        self.place()

    def middle(self):
        return max((self.height() - 330 - 18 * len(self.errors)) / 2, 8)

    def place(self):
        shown = [b for b in self.buttons if not b.isHidden()]
        widths = [b.sizeHint().width() + 8 for b in shown]
        x = (self.width() - sum(widths) - 8 * (len(shown) - 1)) // 2
        y = int(self.middle() + 262 + 18 * len(self.errors))
        for item, width in zip(shown, widths):
            item.setGeometry(x, y, width, 44)
            x += width + 8

    def resizeEvent(self, _):
        self.place()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k, centre, y = self.shown, self.width() / 2, self.middle()
        seal = QPointF(centre, y + 34)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if self.good else "bad"]))
        p.drawEllipse(seal, 30 * k, 30 * k)
        p.setPen(QPen(QColor(T["on"]), 3.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if self.good:
            p.drawPolyline([seal + QPointF(-12 * k, 1 * k), seal + QPointF(-3 * k, 10 * k),
                            seal + QPointF(13 * k, -8 * k)])
        else:
            p.drawLine(seal + QPointF(-9, -9), seal + QPointF(9, 9))
            p.drawLine(seal + QPointF(9, -9), seal + QPointF(-9, 9))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(44 if self.good else 24))
        p.drawText(QRectF(20, y + 76, self.width() - 40, 58), Qt.AlignCenter, self.big)
        p.setFont(font(12))
        p.setPen(QColor(T["mu"]))
        sub = QFontMetricsF(p.font()).elidedText(self.sub, Qt.ElideMiddle, self.width() - 60)
        p.drawText(QRectF(20, y + 134, self.width() - 40, 20), Qt.AlignCenter, sub)
        if self.stats:
            wide = min(134.0, (self.width() - 40 - 8 * (len(self.stats) - 1)) / len(self.stats))
            x = centre - (wide * len(self.stats) + 8 * (len(self.stats) - 1)) / 2
            for index, (value, text) in enumerate(self.stats):
                rise = 18 * (1 - min(max(k * 1.4 - index * .12, 0), 1))
                box = QRectF(x, y + 168 + rise, wide, 64)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["card"]))
                p.drawRoundedRect(box, 18, 18)
                p.setPen(QColor(T["fg"]))
                p.setFont(font(15 if len(value) < 14 else 11))
                p.drawText(box.adjusted(4, 8, -4, -26), Qt.AlignCenter, value)
                p.setPen(QColor(T["mu"]))
                p.setFont(font(11))
                p.drawText(box.adjusted(4, 36, -4, -8), Qt.AlignCenter, text)
                x += wide + 8
        p.setFont(font(12))
        p.setPen(QColor(T["bad"]))
        for index, line in enumerate(self.errors):
            text = QFontMetricsF(p.font()).elidedText(line, Qt.ElideMiddle, self.width() - 60)
            p.drawText(QRectF(20, y + 244 + 18 * index, self.width() - 40, 18), Qt.AlignCenter,
                       text)


# ------------------------------------------------------------------ экран
class Entry:
    count = 0

    def __init__(self, path):
        Entry.count += 1
        self.id, self.path, self.name = Entry.count, path, os.path.basename(path)
        self.source, self.error, self.spot = None, "", None


class Compressor(QWidget):
    emptied = Signal()
    loaded = Signal(int, object)
    drawn = Signal(object, object)
    report_in = Signal(int, str, object)

    def __init__(self, parent, settings, save):
        super().__init__(parent)
        self.settings, self.save = settings, save
        self.entries, self.index = [], 0
        self.state, self.k, self.limit = "setup", .5, None
        self.queue, self.reading, self.drawing, self.want = [], False, False, None
        self.lock = threading.Lock()
        self.closing = False
        self.job, self.stop_event, self.worker, self.results = 0, None, None, []
        self.temp, self.folders, self.sound = "", 0, ()
        self.player = Player()
        self.loaded.connect(self.on_loaded)
        self.drawn.connect(self.on_drawn)
        self.report_in.connect(self.on_report)
        self.delay = QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.draw)
        self.build()
        self.hide()

    def build(self):
        self.loupe = Loupe(self)
        self.pages = [button(t, "soft", lambda d=d: self.turn(d))
                      for t, d in (("‹", -1), ("›", 1))]
        self.page_text = label("", "muted")
        self.page_text.setAlignment(Qt.AlignCenter)
        self.scrub = Scrub(self)
        self.scrub.moved.connect(self.move_spot)
        self.plays = [button(t, "soft", lambda i=i: self.play(i))
                      for i, t in enumerate(("▶ До", "▶ После"))]
        for item in (*self.pages, self.page_text, *self.plays):
            item.setParent(self)

        self.prev_btn = button("‹", "corner", lambda: self.select(self.index - 1))
        self.next_btn = button("›", "corner", lambda: self.select(self.index + 1))
        self.name = label("", "name")
        self.note = label("", "muted")
        self.about = label("", "muted")
        self.weight = QLineEdit(self)
        self.weight.setAccessibleName("Нужный вес: можно вписать")
        self.weight.setToolTip("Щёлкни и впиши нужный вес")
        self.weight.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.weight.setMaxLength(8)
        self.weight.textEdited.connect(self.typed)
        self.weight.editingFinished.connect(self.settle)
        self.unit = label("", "")
        self.badge = Badge(self)
        self.capsule = Capsule(self)
        self.capsule.moved.connect(self.slid)
        self.warn = label("", "muted")
        self.warn.setWordWrap(True)
        self.dest = Choice((("near", "Рядом с файлом"), ("own", "Своя папка…")),
                           "own" if self.settings.get("comp_dest") == "own"
                           and self.settings.get("comp_folder") else "near", 140, 30, True)
        self.dest.changed.connect(self.pick_destination)
        self.add_btn = button("+ Файлы", "main", self.browse)
        self.drop_btn = button("Убрать", "main", self.remove)
        self.go = button("Сжать", "go", self.start)
        self.cancel_btn = button("Отменить", "soft", self.cancel)
        for item in (self.prev_btn, self.next_btn, self.name, self.note, self.about, self.unit,
                     self.warn, self.dest, self.add_btn, self.drop_btn, self.go,
                     self.cancel_btn):
            item.setParent(self)
        for item in (self.name, self.note, self.about, self.warn):
            item.setAlignment(Qt.AlignCenter)
        self.report = Report(self)
        self.report.hide()
        self.report.open_btn.clicked.connect(self.open_result)
        self.report.folder_btn.clicked.connect(self.show_result)
        self.report.again_btn.clicked.connect(lambda: self.set_state("setup"))
        self.report.new_btn.clicked.connect(self.clear)
        self.cancel_btn.hide()
        self.recolor()

    # --- раскладка ---
    def panel(self):
        wide = min(max(int(self.width() * .4), 312), 372)
        return QRect(self.width() - SIDE - wide, TOP, wide, self.height() - TOP - BOTTOM)

    def resizeEvent(self, _=None):
        self.report.setGeometry(QRect(0, TOP - 12, self.width(), self.height() - TOP - BOTTOM + 24))
        panel = self.panel()
        left = QRect(SIDE, TOP, panel.left() - SIDE - 16, panel.height())
        entry = self.entry()
        kind = entry.source.kind if entry and entry.source else ""
        paged = kind == "pdf" and entry.source.pages > 1
        foot = 42 if paged or kind in ("vid", "aud") else 0
        self.loupe.setGeometry(left.adjusted(0, 0, 0, -foot))
        y, mid = left.bottom() - 33, left.center().x()
        self.pages[0].setGeometry(mid - 92, y, 38, 32)
        self.page_text.setGeometry(mid - 52, y, 104, 32)
        self.pages[1].setGeometry(mid + 54, y, 38, 32)
        play = 178 if kind == "aud" and self.player.available() else 0
        self.scrub.setGeometry(left.left() + 8, y, left.width() - 16 - play, 32)
        self.plays[0].setGeometry(left.right() - 172, y, 76, 32)
        self.plays[1].setGeometry(left.right() - 90, y, 90, 32)

        x, w = panel.left() + 20, panel.width() - 40
        top = panel.top() + 14
        self.prev_btn.setGeometry(panel.left() + 8, top + 4, 34, 34)
        self.next_btn.setGeometry(panel.right() - 41, top + 4, 34, 34)
        self.name.setGeometry(x + 26, top, w - 52, 22)
        self.note.setGeometry(x + 26, top + 22, w - 52, 18)
        go_y = panel.bottom() + 1 - 20 - 44
        self.go.setGeometry(x, go_y, w, 44)
        self.cancel_btn.setGeometry(x, go_y - 40, w, 32)
        self.dest.set_cell(min(150, w // 2))
        self.dest.move(x + (w - self.dest.width()) // 2, go_y - 42)
        adds = self.add_btn.sizeHint().width()
        drops = self.drop_btn.sizeHint().width()
        start = x + (w - adds - drops - 8) // 2
        self.add_btn.setGeometry(start, go_y - 76, adds, 28)
        self.drop_btn.setGeometry(start + adds + 8, go_y - 76, drops, 28)
        room_top, room_bottom = top + 48, go_y - 82
        block = 74 + 8 + 28 + 18 + 14 + 68 + 8 + 34
        y = room_top + max((room_bottom - room_top - block) // 2, 0)
        self.field_y = y
        self.place_weight()
        self.badge.setGeometry(x, y + 82, w, 28)
        self.about.setGeometry(x, y + 112, w, 18)
        self.capsule.setGeometry(x, y + 140, w, Capsule.HIGH)
        self.warn.setGeometry(x, y + 214, w, 36)
        self.update()

    def place_weight(self):
        panel = self.panel()
        metrics = QFontMetricsF(self.weight.font())
        wide = int(metrics.horizontalAdvance(self.weight.text() or "0")) + 14
        unit = self.unit.sizeHint().width()
        x = panel.left() + (panel.width() - wide - unit - 6) // 2
        y = getattr(self, "field_y", TOP + 80)
        self.weight.setGeometry(x, y, wide, 74)
        self.unit.setGeometry(x + wide + 6, y + 34, unit, 28)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect(), 0 if self.window().isMaximized() else WINDOW["radius"]),
                   QColor(T["bg"]))
        if self.state != "done":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(QRectF(self.panel()), 28, 28)

    def recolor(self):
        self.weight.setStyleSheet(
            f"QLineEdit {{ font-size: 56px; font-weight: 900; color: {T['fg']}; border: none;"
            f" border-bottom: 3px solid transparent; padding: 0; }}"
            f"QLineEdit:hover {{ border-bottom: 3px solid {T['line']}; }}"
            f"QLineEdit:focus {{ border-bottom: 3px solid {T['ac']}; }}")
        self.weight.ensurePolished()
        self.unit.setStyleSheet(f"font-size: 20px; font-weight: 800; color: {T['mu']};")
        self.update()

    # --- файлы ---
    def entry(self):
        return self.entries[self.index] if 0 <= self.index < len(self.entries) else None

    def sources(self):
        return [e.source for e in self.entries if e.source]

    def browse(self):
        if self.state == "work":
            return
        start = self.settings.get("folder", "")
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Что сжать", start, BROWSE)
        if paths:
            self.add(paths)
            self.window().show_sections()

    def add(self, paths):
        """Берёт PDF, фото, видео и звук; возвращает, сколько файлов не подошло."""
        if self.state == "work":
            return 0
        if self.state == "done":  # новая партия начинается с чистого листа
            self.clear(quiet=True)
        known = {os.path.normcase(e.path) for e in self.entries}
        found, skipped = [], 0
        for path in paths:
            if os.path.isdir(path):
                try:
                    inside = sorted(os.listdir(path), key=natural)
                except OSError:
                    inside = []
                batch = [os.path.join(path, n) for n in inside if not n.startswith(".")]
                batch = [f for f in batch if os.path.isfile(f) and compress.kind_of(f)]
            else:
                batch = [path]
            for file in batch:
                if not (os.path.isfile(file) and compress.kind_of(file)):
                    skipped += 1
                elif os.path.normcase(file) not in known:
                    known.add(os.path.normcase(file))
                    found.append(Entry(file))
        if not found:
            return skipped
        first = len(self.entries)
        self.entries += found
        self.limit = None
        self.select(first)
        with self.lock:
            self.queue += [(e.id, e.path) for e in found]
            if not self.reading:
                self.reading = True
                threading.Thread(target=self.read, daemon=True).start()
        return skipped

    def read(self):
        while True:
            with self.lock:
                if not self.queue or self.closing:
                    self.reading = False
                    return
                number, path = self.queue.pop(0)
            try:
                result = compress.load(path, lambda: self.closing)
            except pdfmaker.Cancelled:
                continue
            except Exception as error:
                result = str(error)
            try:
                self.loaded.emit(number, result)
            except RuntimeError:
                return

    def on_loaded(self, number, result):
        entry = next((e for e in self.entries if e.id == number), None)
        if not entry:
            return
        if isinstance(result, str):
            entry.error = result
        else:
            entry.source = result
            entry.spot = 0 if result.kind == "pdf" else .3
            if self.limit is not None:
                self.k = compress.level_for(self.sources(), self.limit)
        if entry is self.entry():
            self.select(self.index)
        else:
            self.refresh()

    def select(self, index):
        if not self.entries:
            return
        self.index = index % len(self.entries)
        entry = self.entry()
        self.player.stop()
        self.sound = ()
        self.loupe.show_pair(None, None)
        self.loupe.say(entry.error or "Читаю файл и прикидываю вес…")
        self.loupe.set_busy(not entry.error)
        self.refresh()
        self.draw()

    def remove(self):
        if self.state != "setup" or not self.entries:
            return
        del self.entries[self.index]
        self.limit = None
        if self.entries:
            return self.select(min(self.index, len(self.entries) - 1))
        self.clear()

    def clear(self, quiet=False):
        if self.state == "work":
            return
        self.entries, self.index, self.limit, self.want = [], 0, None, None
        with self.lock:
            self.queue = []
        self.player.stop()
        self.delay.stop()
        self.loupe.show_pair(None, None)
        self.loupe.set_busy(False)
        self.set_state("setup")
        if not quiet:
            self.emptied.emit()

    # --- вес и качество ---
    def unit_for(self):
        top = compress.total(self.sources(), 1) if self.sources() else 0
        return ("МБ", 1048576) if top >= 1048576 else ("КБ", 1024)

    def number(self, size):
        name, base = self.unit_for()
        value = size / base
        text = f"{value:.0f}" if value >= 20 else f"{value:.2f}" if value < 1 else f"{value:.1f}"
        return text.replace(".", ",").removesuffix(",0")

    def refresh(self):
        entry = self.entry()
        if not entry:
            return
        sources = self.sources()
        ready = entry.source is not None
        many = len(self.entries) > 1
        metrics = QFontMetricsF(font(14))
        self.name.setText(metrics.elidedText(entry.name, Qt.ElideMiddle,
                                             max(self.panel().width() - 100, 140)))
        self.name.setToolTip(entry.path)
        parts = [f"{self.index + 1} из {len(self.entries)}"] if many else []
        if ready:
            parts += [entry.source.note, weight(entry.source.size)]
        self.note.setText(" · ".join(parts) or ("не открылся" if entry.error else "читаю…"))
        for item in (self.prev_btn, self.next_btn):
            item.setVisible(many and self.state == "setup")
        busy = any(not e.source and not e.error for e in self.entries)
        total = compress.total(sources, self.k) if sources else 0
        if not self.weight.hasFocus():
            self.weight.setText(self.number(total) if sources else "…")
        self.unit.setText(self.unit_for()[0])
        self.weight.setEnabled(bool(sources) and self.state == "setup")
        self.capsule.setEnabled(bool(sources) and self.state == "setup")
        self.capsule.set(self.k)
        if ready:
            word, tone, detail = compress.grade(entry.source, self.k)
            self.badge.set(word, tone)
            was = sum(s.size for s in sources)
            lead = f"≈ все {files(len(sources))} · было {weight(was)}" if len(sources) > 1 else ""
            self.about.setText(lead or "≈ " + detail)
        else:
            self.badge.set("", 0)
            self.about.setText("")
        warn = entry.error or (entry.source.warn if ready else "")
        if self.limit is not None and sources and compress.total(sources, 0) > self.limit * 1.01:
            warn = f"Меньше ≈ {weight(compress.total(sources, 0))} не выйдет"
        self.warn.setText(warn)
        self.warn.setStyleSheet(f"color: {T['bad' if entry.error else 'mu']}; font-size: 12px;")
        self.go.setEnabled(bool(sources) and not busy and self.state == "setup")
        if self.state == "setup":
            self.go.setText("Читаю…" if busy else "Сжать" if len(sources) < 2
                            else f"Сжать {files(len(sources))}")
        paged = ready and entry.source.kind == "pdf" and entry.source.pages > 1
        for item in (*self.pages, self.page_text):
            item.setVisible(paged and self.state == "setup")
        if paged:
            self.page_text.setText(f"{entry.spot + 1} из {entry.source.pages}")
        timed = ready and entry.source.kind in ("vid", "aud")
        self.scrub.setVisible(timed and self.state == "setup")
        if timed:
            self.scrub.set(entry.spot, entry.source.duration)
        sounding = ready and entry.source.kind == "aud" and self.player.available()
        for item in self.plays:
            item.setVisible(sounding and self.state == "setup")
            item.setEnabled(bool(self.sound))
        self.resizeEvent()

    def slid(self, k):
        self.k, self.limit = k, None
        self.weight.clearFocus()
        self.refresh()
        self.delay.start(260)

    def typed(self, text):
        self.place_weight()
        try:
            value = float(text.replace(",", ".").replace(" ", ""))
        except ValueError:
            return
        if value <= 0 or not self.sources():
            return
        self.limit = int(value * self.unit_for()[1])
        self.k = compress.level_for(self.sources(), self.limit)
        self.refresh()
        self.delay.start(600)

    def settle(self):
        """Ввод закончен: показываем то, что реально получится."""
        if not self.weight.isModified():
            return
        self.weight.setModified(False)
        self.weight.clearFocus()
        sources = self.sources()
        if sources and self.limit is not None:
            self.weight.setText(self.number(min(self.limit, compress.total(sources, self.k))
                                            if compress.total(sources, 0) <= self.limit
                                            else compress.total(sources, 0)))
            self.place_weight()

    def turn(self, step):
        entry = self.entry()
        if entry and entry.source:
            entry.spot = (entry.spot + step) % entry.source.pages
            self.refresh()
            self.draw()

    def move_spot(self, value):
        entry = self.entry()
        if entry and entry.source:
            entry.spot = value
            self.draw()

    def play(self, which):
        if self.sound:
            self.player.play(self.sound[which])

    # --- предпросмотр ---
    def draw(self):
        """Просит свежую картинку; считается только последняя просьба."""
        self.delay.stop()
        entry = self.entry()
        if not entry or not entry.source or self.state != "setup":
            return
        self.want = (entry.id, entry.source, round(self.k, 3), entry.spot)
        self.loupe.set_busy(True)
        if not self.drawing:
            self.start_drawing()

    def start_drawing(self):
        request = self.want
        self.drawing = True
        self.temp = self.temp or tempfile.mkdtemp(prefix="lovi-lupa-")
        self.folders += 1
        folder = os.path.join(self.temp, str(self.folders))
        os.makedirs(folder, exist_ok=True)

        def work():
            _, source, k, spot = request
            try:
                result = pictures(source, k, spot, folder,
                                  lambda: self.closing or self.want != request)
            except pdfmaker.Cancelled:
                result = None
            except Exception as error:
                result = str(error)
            try:
                self.drawn.emit((request, folder), result)
            except RuntimeError:
                pass

        self.painter_thread = threading.Thread(target=work, daemon=True)
        self.painter_thread.start()

    def on_drawn(self, key, result):
        request, folder = key
        self.drawing = False
        if request != self.want or result is None:
            shutil.rmtree(folder, ignore_errors=True)
            if self.want and request != self.want:
                self.start_drawing()
            return
        self.loupe.set_busy(False)
        if isinstance(result, str):
            self.loupe.show_pair(None, None)
            self.loupe.say(f"Предпросмотр не получился: {result}")
            return
        before, after, sound = result
        self.player.stop()
        for old in os.listdir(self.temp):
            if os.path.join(self.temp, old) != folder:
                shutil.rmtree(os.path.join(self.temp, old), ignore_errors=True)
        self.sound = sound
        self.loupe.show_pair(before, after)
        for item in self.plays:
            item.setEnabled(bool(sound))

    # --- работа ---
    def pick_destination(self, key):
        if key == "own":
            start = self.settings.get("comp_folder") or self.settings.get("folder", "")
            path = QFileDialog.getExistingDirectory(self.window(), "Куда сохранять", start)
            if path:
                self.save("comp_folder", path)
            elif not self.settings.get("comp_folder"):
                self.dest.select("near")
                return
        self.save("comp_dest", key)

    def folder_for(self, path):
        own = self.dest.key() == "own" and self.settings.get("comp_folder")
        return own or os.path.dirname(os.path.abspath(path))

    def set_state(self, state):
        self.state = state
        done, work = state == "done", state == "work"
        self.report.setVisible(done)
        for item in (self.loupe, self.name, self.note, self.about, self.weight, self.unit,
                     self.badge, self.capsule, self.warn, self.go):
            item.setVisible(not done)
        for item in (self.dest, self.add_btn, self.drop_btn):
            item.setVisible(state == "setup")
        self.cancel_btn.setVisible(work)
        self.cancel_btn.setEnabled(True)
        self.loupe.locked = work
        self.loupe.progress = 0.0 if work else None
        if done:
            for item in (self.prev_btn, self.next_btn, *self.pages, self.page_text, self.scrub,
                         *self.plays):
                item.hide()
            self.report.raise_()
        elif self.entries:
            self.refresh()
            if state == "setup":
                self.draw()
        self.update()

    def start(self):
        sources = self.sources()
        if self.state != "setup" or not sources:
            return
        self.delay.stop()
        self.player.stop()
        self.want = None
        self.loupe.set_busy(False)
        self.job += 1
        run, stop, k = self.job, threading.Event(), self.k
        self.stop_event, self.results = stop, []
        # вписанный вес делится между файлами так же, как их прикидки
        total = compress.total(sources, k)
        limit = self.limit
        if limit is not None and compress.total(sources, 0) > limit:
            limit = None
        plans = [(s, self.folder_for(s.path),
                  None if limit is None else int(limit * compress.size_at(s, k) / total))
                 for s in sources]
        self.set_state("work")
        self.go.setText("Сжимаю… 0 %")

        def work():
            def send(what, value):
                try:
                    self.report_in.emit(run, what, value)
                except RuntimeError:
                    pass

            try:
                for index, (source, folder, cap) in enumerate(plans):
                    seen = [0.0]

                    def progress(value, index=index):
                        if value - seen[0] >= .005 or value >= 1:
                            seen[0] = value
                            send("progress", (index, len(plans), value))

                    progress(0.0)
                    send("progress", (index, len(plans), 0.0))
                    send("result", (source, compress.compress(source, k, folder, cap, progress,
                                                              stop.is_set)))
                send("end", None)
            except pdfmaker.Cancelled:
                send("cancelled", None)

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def on_report(self, run, what, value):
        if run != self.job or self.state != "work":
            return
        if what == "progress":
            index, count, part = value
            done = (index + part) / count
            lead = f"{index + 1} из {count} · " if count > 1 else ""
            self.go.setText(f"Сжимаю… {lead}{int(done * 100)} %")
            self.loupe.progress = done
            self.loupe.update()
        elif what == "result":
            self.results.append(value)
        elif what == "end":
            self.finish()
        else:
            ready = sum(1 for _, r in self.results if r.path)
            self.set_state("setup")
            self.warn.setText(f"Отменил. Готовые файлы остались: {ready}" if ready else
                              "Отменил. Недоделанный файл удалён")

    def finish(self):
        good = [(s, r) for s, r in self.results if r.path]
        errors = [f"{s.name}: {r.error}" for s, r in self.results if r.error]
        seconds = sum(r.seconds for _, r in self.results)
        spent = f"{seconds:.1f} с".replace(".", ",") if seconds < 60 else clock(seconds)
        if good:
            before = sum(r.before for _, r in good)
            after = sum(r.size for _, r in good)
            big = weight(after)
            sub = (f"{os.path.basename(good[0][1].path)} · оригинал не тронут" if len(good) == 1
                   else f"{files(len(good))} · оригиналы не тронуты")
            last = ((good[0][1].detail, "стало") if len(self.results) == 1
                    else (f"{len(good)} из {len(self.results)}", "готово"))
            saved = max(round((1 - after / max(before, 1)) * 100), 0)
            stats = [(weight(before), "было"), (f"−{saved} %", "легче"), (spent, "заняло"), last]
        else:
            big, sub, stats = "Не сжалось", "оригиналы не тронуты", []
        more = len(errors) - 3
        errors = errors[:3] + ([f"и ещё {more}"] if more > 0 else [])
        self.set_state("done")
        self.report.start(big, sub, stats, errors, bool(good))

    def cancel(self):
        if self.state == "work" and self.stop_event:
            self.stop_event.set()
            self.cancel_btn.setEnabled(False)

    # --- итог ---
    def first_output(self):
        path = next((r.path for _, r in self.results if r.path), "")
        if path and os.path.exists(path):
            return path
        self.report.sub = "Файл перемещён или удалён"
        self.report.update()
        return ""

    def open_result(self):
        path = self.first_output()
        if path:
            self.window().open_path(path)

    def show_result(self):
        path = self.first_output()
        if path:
            self.window().reveal_path(Path(path))

    def shutdown(self):
        """Окно закрывают: прерываем работу и убираем черновики."""
        self.closing = True
        self.want = None
        if self.stop_event:
            self.stop_event.set()
        for thread in (self.worker, getattr(self, "painter_thread", None)):
            if thread:
                thread.join(4)
        self.player.stop()
        self.loupe.timer.stop()
        if self.temp:
            shutil.rmtree(self.temp, ignore_errors=True)
