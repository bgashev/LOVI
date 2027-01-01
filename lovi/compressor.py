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

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from . import pace
from . import stats
from . import compress, convert, pdfmaker
from .converter import files, natural, weight
from .island import faded
from .parts import font
from .press import Unit
from .pressrun import RunStage
from .widgets import corner, T, label, window_shape
from .cutoutparts import Choice as Glass, Go, Key, Soft, face, icon
from .cutoutparts import ICONS
from .showcase import glass_lens
from .voiceparts import fill, flat
from . import journal

TOP, BOTTOM, SIDE = 52, 78, 24
ZOOMS = (2, 3, 4, 6, 8, 12)
TONES = ("ok", "ac", "bad")
ICONS.setdefault("play", '<path d="M8 5l11 7-11 7z"/>')
ICONS.setdefault("trash", '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 12.5h8L17 7"/>')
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


def pictures(source, k, spot, folder, cancelled, draft=False):
    """(до, после, звук) как QImage; считается в стороне от окна."""
    shown = compress.preview(source, k, spot, folder, cancelled, draft)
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
            journal.note()

    def stop(self):
        try:
            if os.name == "nt":
                import winsound
                winsound.PlaySound(None, 0)
            elif self.process and self.process.poll() is None:
                self.process.kill()
        except Exception:
            journal.note()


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
        self.held, self.draft = False, False  # ползунок держат; показан черновик
        self.split, self.drag = .5, False     # шторка «было / стало»
        self.scale, self.focus, self.pan = 1.0, QPointF(.5, .5), None  # приближение колёсиком
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def show_pair(self, before, after, draft=False):
        fresh = after is not None and self.after is not None
        refined = fresh and self.draft and not draft  # точный кадр сменяет черновик без мозаики
        self.before, self.after, self.cache, self.draft = before, after, {}, draft
        self.landed = time.monotonic() - (RESOLVE + .45 if refined else 0) if fresh else -9.0
        if fresh and not self.timer.isActive():
            pace.tune(self.timer).start()
        self.update()

    def hold(self, on):
        """Пока тянут ползунок, ничего не считается: прежний кадр и подсказка."""
        self.held = on and self.before is not None
        if self.held:
            self.busy = False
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
            pace.tune(self.timer).start()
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
    def pull(self, event):
        frame = self.frame()
        if frame.width() > 0:
            self.split = min(max((event.position().x() - frame.left()) / frame.width(), .02), .98)
            self.update()

    def mousePressEvent(self, event):
        frame = self.frame()
        if event.button() == Qt.LeftButton and not self.locked and frame.contains(event.position()):
            line = frame.left() + frame.width() * self.split
            if self.scale > 1 and abs(event.position().x() - line) > 26:
                self.pan = event.position()      # приблизили: тянем картинку
                self.setCursor(Qt.ClosedHandCursor)
                return
            self.drag = True
            self.pull(event)

    def mouseMoveEvent(self, event):
        inside = self.frame().contains(event.position()) and not self.locked
        if self.pan is not None:
            frame = self.frame()
            step = event.position() - self.pan
            self.pan = event.position()
            self.focus = QPointF(self.focus.x() - step.x() / frame.width() / self.scale,
                                 self.focus.y() - step.y() / frame.height() / self.scale)
            self.clamp()
            self.update()
            return
        line = self.frame().left() + self.frame().width() * self.split
        hand = self.scale > 1 and abs(event.position().x() - line) > 26
        self.setCursor(Qt.OpenHandCursor if inside and hand else Qt.SplitHCursor if inside
                       else Qt.ArrowCursor)
        if self.drag:
            self.pull(event)

    def mouseReleaseEvent(self, _):
        self.drag, self.pan = False, None

    def leaveEvent(self, _):
        self.update()

    def reset_view(self):
        self.scale, self.focus, self.pan = 1.0, QPointF(.5, .5), None
        self.update()

    def clamp(self):
        half = .5 / self.scale
        self.focus = QPointF(min(max(self.focus.x(), half), 1 - half),
                             min(max(self.focus.y(), half), 1 - half))

    def window(self, image):
        """Какой кусок картинки сейчас на экране."""
        half = .5 / self.scale
        return QRectF((self.focus.x() - half) * image.width(), (self.focus.y() - half) * image.height(),
                      image.width() / self.scale, image.height() / self.scale)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        frame = self.frame()
        if delta and self.before and frame.width() > 0 and not self.busy:
            u = min(max((event.position().x() - frame.left()) / frame.width(), 0), 1)
            v = min(max((event.position().y() - frame.top()) / frame.height(), 0), 1)
            old = self.scale
            under = QPointF(self.focus.x() - .5 / old + u / old, self.focus.y() - .5 / old + v / old)
            self.scale = min(max(old * (1.25 if delta > 0 else .8), 1.0), 16.0)
            if self.scale < 1.04:
                self.scale = 1.0
            self.focus = QPointF(under.x() - u / self.scale + .5 / self.scale,
                                 under.y() - v / self.scale + .5 / self.scale)
            self.clamp()
            self.update()
        event.accept()

    def mouseDoubleClickEvent(self, _):
        self.reset_view()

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
            if self.scale == 1:
                p.drawImage(frame, self.fitted(1, size))
            else:
                self.zoomed(p, frame, self.after)
            edge = frame.left() + frame.width() * self.split
            p.save()
            p.setClipRect(QRectF(frame.left(), frame.top(), edge - frame.left(), frame.height()),
                          Qt.IntersectClip)
            if self.scale == 1:
                p.drawImage(frame, self.fitted(0, size))
            else:
                self.zoomed(p, frame, self.before)
            p.restore()
        since = now - self.landed - RESOLVE
        if not self.busy and 0 <= since < .45:
            p.fillRect(frame, QColor(255, 255, 255, int(150 * (1 - since / .45))))
        p.restore()
        corner = QPointF(frame.right() - 48, frame.bottom() - 18)
        if self.held:
            self.badge(p, "ОТПУСТИ — ПОКАЖУ", corner, T["ac"], T["on"])
        elif self.busy:
            self.badge(p, "ЕЩЁ ГРУБО", corner, T["ac"], T["on"])
            self.developing(p, frame, now)
        elif self.draft and grown >= 1:
            self.badge(p, "ЧЕРНОВИК · уточняю", corner, T["ac"], T["on"])
        elif now - self.landed < FRESH:
            self.badge(p, "✓ НОВОЕ", corner, T["ok"], "#FFFFFF")
        if not self.busy and not self.held and grown >= 1:
            self.curtain(p, frame)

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

    def zoomed(self, p, frame, image):
        source = self.window(image)
        p.setRenderHint(QPainter.SmoothPixmapTransform, frame.width() / max(source.width(), 1) < 2)
        p.drawImage(frame, image, source)

    def curtain(self, p, frame):
        x = frame.left() + frame.width() * self.split
        p.setPen(QPen(QColor("#FFFFFF"), 2))
        p.drawLine(QPointF(x, frame.top()), QPointF(x, frame.bottom()))
        mid = QPointF(x, frame.center().y())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(mid, 22, 22)
        icon(p, "handle", QRectF(mid.x() - 11, mid.y() - 11, 22, 22), "#FFFFFF")
        self.tag(p, "БЫЛО", QPointF(frame.left() + 34, frame.top() + 20))
        if not (self.draft or self.held):
            self.tag(p, "СТАЛО", QPointF(frame.right() - 34, frame.top() + 20))
        if self.scale > 1:
            self.tag(p, f"×{self.scale:.1f}".replace(".0", "") + " · двойной щелчок — сброс",
                     QPointF(frame.center().x(), frame.bottom() - 18))


class Capsule(QWidget):
    """Ползунок «Стекло»: на минимуме линза лежит в самом краю, заливка уходит под неё."""
    moved = Signal(float)
    released = Signal()
    HIGH = 38
    LENS = 54

    def __init__(self, parent):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Вес и качество")
        self.setFixedHeight(self.HIGH)
        self.k, self.keyed, self.held = .5, False, False

    def set(self, k):
        self.k = min(max(k, 0.0), 1.0)
        self.update()

    def move_to(self, k):
        if self.isEnabled():
            self.set(k)
            self.moved.emit(self.k)

    def centre(self):
        return 3 + self.LENS / 2 + self.k * (self.width() - self.LENS - 6)

    def at(self, x):
        self.move_to((x - 3 - self.LENS / 2) / max(self.width() - self.LENS - 6, 1))

    def hideEvent(self, _):
        self.held = False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.keyed = False
            self.setFocus(Qt.MouseFocusReason)
            self.held = True
            self.at(event.position().x())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            self.at(event.position().x())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.held:
            self.held = False
            self.released.emit()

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
        if not self.isEnabled():
            p.setOpacity(.42)
        rect = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        x = self.centre()
        p.setBrush(QColor(T["ac"]))
        if self.k > .03:  # на минимуме заливка целиком под линзой
            p.drawRoundedRect(QRectF(3 + 14, rect.center().y() - 2, x - 17, 4), 2, 2)
        lens = QRectF(x - self.LENS / 2, 3, self.LENS, rect.height() - 6)
        glass_lens(p, lens, lens.height() / 2)
        p.setFont(face(13, 700))
        p.setPen(QColor(T["ac"] if self.hasFocus() and self.keyed else T["fg"]))
        p.drawText(lens, Qt.AlignCenter, str(round(self.k * 100)))


class Mode(Glass):
    """«Обычное / Жёстче / Картинками»; третье есть, только когда в списке одни PDF."""

    def __init__(self, options, current):
        super().__init__(options, current, 92, 92 * 3 + 8)
        self.three = True

    def allow(self, three):
        self.three = three
        self.buttons[2].setVisible(three)
        self.edge_ = 4
        self.setFixedWidth(self.cell * (3 if three else 2) + 8)
        self.layout().setContentsMargins(4, 0, 4, 0)
        self.update()

    def paintEvent(self, event):
        if self.three:
            return super().paintEvent(event)
        glyphs, words = self.glyphs, self.words
        self.glyphs, self.words = glyphs[:2], words[:2]
        try:
            super().paintEvent(event)
        finally:
            self.glyphs, self.words = glyphs, words


class Dock(QWidget):
    """Три значка на общей подложке: файлы, куда класть, убрать."""

    def __init__(self, parent, *keys):
        super().__init__(parent)
        self.setFixedSize(4 + 48 * len(keys), 52)
        self.keys = []
        for i, (glyph, tip, slot) in enumerate(keys):
            key = Key(glyph, tip, self, (44, 44), 19)
            key.move(4 + i * 48, 4)
            key.clicked.connect(lambda _=False, slot=slot: slot())
            self.keys.append(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)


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
    busy = Signal()  # открылся или закрылся «Фильтр»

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
        self.fine = QTimer(self)  # ничего не трогают: досчитываем точный кадр
        self.fine.setSingleShot(True)
        self.fine.timeout.connect(self.refine)
        self.build()
        self.hide()

    def build(self):
        self.loupe = Loupe(self)
        self.pages = [Key(g, t, self, (38, 34)) for g, t in (("left", "Страница назад"),
                                                             ("right", "Страница вперёд"))]
        for key, d in zip(self.pages, (-1, 1)):
            key.clicked.connect(lambda _=False, d=d: self.turn(d))
        self.page_text = label("", "muted")
        self.page_text.setAlignment(Qt.AlignCenter)
        self.scrub = Scrub(self)
        self.scrub.moved.connect(self.move_spot)
        self.plays = [Soft("play", t, self) for t in ("До", "После")]
        for i, item in enumerate(self.plays):
            item.clicked.connect(lambda _=False, i=i: self.play(i))
        for item in (*self.pages, self.page_text, *self.plays):
            item.setParent(self)

        self.prev_btn = Key("left", "Прошлый файл", self, (34, 34))
        self.prev_btn.clicked.connect(lambda _=False: self.select(self.index - 1))
        self.next_btn = Key("right", "Следующий файл", self, (34, 34))
        self.next_btn.clicked.connect(lambda _=False: self.select(self.index + 1))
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
        self.capsule.released.connect(self.draw)
        self.mode = Mode((("soft", "soft", "Обычное"), ("hard", "edge", "Жёстче"),
                          ("flat", "image", "Картинками")),
                         "hard" if self.settings.get("comp_hard") else "soft")
        self.mode.changed.connect(self.pick_mode)
        self.mode.setToolTip("«Жёстче» жмёт сильнее: качество заметно ниже, "
                             "а служебные данные из копии убираются")
        self.mode.buttons[2].setToolTip("Каждая страница PDF станет картинкой: помогает с тяжёлой "
                                        "векторной графикой, но текст перестанет выделяться")
        self.fit_mode()
        self.warn = label("", "muted")
        self.warn.setWordWrap(True)
        self.dest = Glass((("near", "folder", "Рядом"), ("own", "folder", "Своя")),
                           "own" if self.settings.get("comp_dest") == "own"
                           and self.settings.get("comp_folder") else "near", 104, 104 * 2 + 8)
        self.dest.changed.connect(self.pick_destination)
        self.dock = Dock(self, ("plus", "Добавить файлы", self.browse),
                         ("trash", "Убрать из списка", self.remove))
        self.add_btn, self.drop_btn = self.dock.keys
        self.go = Go()
        self.go.clicked.connect(lambda _=False: self.start())
        for item in (self.prev_btn, self.next_btn, self.name, self.note, self.about, self.unit,
                     self.mode, self.warn, self.dest, self.dock, self.go):
            item.setParent(self)
        for item in (self.name, self.note, self.about, self.warn):
            item.setAlignment(Qt.AlignCenter)
        self.report = RunStage(self)
        self.report.on_open = self.open_unit
        self.cancel_btn = self.report.cancel_btn
        self.cancel_btn.clicked.connect(self.cancel)
        self.report.open_btn.clicked.connect(self.open_result)
        self.report.folder_btn.clicked.connect(self.show_result)
        self.report.phone_btn.clicked.connect(
            lambda _=False: self.window().to_phone([r.path for _, r in self.results if r.path]))
        self.report.again_btn.clicked.connect(lambda: self.set_state("setup"))
        self.report.new_btn.clicked.connect(self.clear)
        self.recolor()

    # --- раскладка ---
    def panel(self):
        wide = min(max(int(self.width() * .4), 312), 372)
        return QRect(self.width() - SIDE - wide, TOP, wide, self.height() - TOP - BOTTOM)

    def resizeEvent(self, _=None):
        self.report.setGeometry(self.rect())
        panel = self.panel()
        left = QRect(SIDE, TOP, panel.left() - SIDE - 16, panel.height())
        entry = self.entry()
        kind = entry.source.kind if entry and entry.source else ""
        paged = kind == "pdf" and entry.source.pages > 1
        foot = 42 if paged or kind in ("vid", "aud") else 0
        self.loupe.setGeometry(left.adjusted(0, 0, 0, -foot))
        y, mid = left.bottom() - 33, left.center().x()
        self.pages[0].move(mid - 92, y)
        self.page_text.setGeometry(mid - 52, y, 104, 32)
        self.pages[1].move(mid + 54, y)
        play = 178 if kind == "aud" and self.player.available() else 0
        self.scrub.setGeometry(left.left() + 8, y, left.width() - 16 - play, 32)
        self.plays[0].setGeometry(left.right() - 190, y - 4, 88, 40)
        self.plays[1].setGeometry(left.right() - 96, y - 4, 96, 40)

        x, w = panel.left() + 20, panel.width() - 40
        top = panel.top() + 14
        self.prev_btn.move(panel.left() + 12, top + 4)
        self.next_btn.move(panel.right() - 46, top + 4)
        self.name.setGeometry(x + 30, top, w - 60, 22)
        self.note.setGeometry(x + 30, top + 22, w - 60, 18)
        go_y = panel.bottom() - 13 - 52
        self.dock.move(x, go_y)
        self.go.setGeometry(x + self.dock.width() + 8, go_y, w - self.dock.width() - 8, 52)
        # сверху вниз: число, потом три подписанные группы, каждая по центру своей ширины
        block = 74 + 4 + 28 + 18 + 22 + (18 + 38) + 16 + (18 + 38) + 16 + (18 + 38) + 36
        room_top, room_bottom = top + 48, go_y - 12
        y = room_top + max((room_bottom - room_top - block) // 2, 0)
        self.field_y = y
        self.place_weight()
        self.badge.setGeometry(x, y + 76, w, 28)
        self.about.setGeometry(x, y + 105, w, 18)
        y += 146
        self.heads = []
        for title, item in (("КАЧЕСТВО", self.capsule), ("СЖАТИЕ", self.mode), ("КУДА КЛАСТЬ", self.dest)):
            self.heads.append((y, title))
            if item is self.capsule:
                item.setGeometry(x, y + 20, w, Capsule.HIGH)
            else:
                item.move(x + (w - item.width()) // 2, y + 20)
            y += 18 + 38 + 16
        self.warn.setGeometry(x, y + 2, w, 32)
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
        p.fillPath(window_shape(self.rect(), corner(self)),
                   QColor(T["bg"]))
        if self.state == "setup":
            flat(p, QRectF(self.panel()).adjusted(.5, .5, -.5, -.5), 26)
            if self.entries:
                p.setFont(face(10, 800))
                p.setPen(QColor(T["mu"]))
                for y, title in getattr(self, "heads", ()):
                    p.drawText(QRectF(self.panel().left() + 20, y, 200, 16), Qt.AlignLeft | Qt.AlignVCenter, title)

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
        if not self.fit_mode():  # при смене режима всё уже перечитывается
            self.enqueue(found)
        return skipped

    def modes(self):
        """(жёстче, страницы картинками)."""
        key = self.mode.key()
        return key != "soft", key == "flat"

    def fit_mode(self):
        """«Картинками» есть только когда в списке одни PDF."""
        entries = getattr(self, "entries", [])
        paged = bool(entries) and all(compress.kind_of(e.path) == "pdf" for e in entries)
        self.mode.allow(paged)
        if not paged and self.mode.key() == "flat":
            self.mode.blockSignals(True)
            self.mode.select("hard")
            self.mode.blockSignals(False)
            self.reread()
            return True
        return False

    def enqueue(self, entries):
        with self.lock:
            self.queue += [(e.id, e.path, *self.modes()) for e in entries]
            if not self.reading:
                self.reading = True
                threading.Thread(target=self.read, daemon=True).start()

    def pick_mode(self, key):
        """«Обычное» или «Жёстче»: у каждого своя кривая веса, файлы читаются заново."""
        self.save("comp_hard", key != "soft")
        self.reread()

    def reread(self):
        self.limit = None
        self.drop_preview()
        self.weight.clearFocus()
        with self.lock:
            self.queue = []
        for entry in self.entries:
            entry.source, entry.error = None, ""
        if self.entries:
            self.enqueue(self.entries)
            self.select(self.index)

    def read(self):
        while True:
            with self.lock:
                if not self.queue or self.closing:
                    self.reading = False
                    return
                number, path, hard, flat = self.queue.pop(0)
            try:
                result = compress.load(path, lambda: self.closing, hard, flat)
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
        if not entry or not isinstance(result, str) and (result.hard, result.flat) != self.modes():
            return  # файл убрали или режим успели переключить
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
        self.loupe.reset_view()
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
        self.fit_mode()
        if self.entries:
            return self.select(min(self.index, len(self.entries) - 1))
        self.clear()

    def clear(self, quiet=False):
        if self.state == "work":
            return
        self.entries, self.index, self.limit = [], 0, None
        self.drop_preview()
        with self.lock:
            self.queue = []
        self.fit_mode()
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
            self.go.set_state("ready", "Читаю…" if busy else "Сжать" if len(sources) < 2
                              else f"Сжать ({len(sources)})")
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
        self.drop_preview()
        if self.capsule.held:
            self.delay.stop()
            self.loupe.hold(True)
        else:  # колесо и клавиши: ждём, пока перестанут крутить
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
        self.drop_preview()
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
    def drop_preview(self):
        """Настройка изменилась: начатый расчёт больше не нужен, его сразу прерываем."""
        self.want = None
        self.fine.stop()

    def draw(self):
        """Просит свежую картинку; считается только последняя просьба."""
        self.delay.stop()
        self.fine.stop()
        self.loupe.hold(False)
        entry = self.entry()
        if not entry or not entry.source or self.state != "setup":
            return
        draft = entry.source.kind == "vid"
        self.want = (entry.id, entry.source, round(self.k, 3), entry.spot, draft)
        self.loupe.set_busy(True)
        if not self.drawing:
            self.start_drawing()

    def refine(self):
        """Точный кадр вслед за черновиком; черновик остаётся на экране."""
        entry = self.entry()
        if not entry or not entry.source or self.state != "setup" or not self.loupe.draft:
            return
        self.want = (entry.id, entry.source, round(self.k, 3), entry.spot, False)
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
            _, source, k, spot, draft = request
            try:
                result = pictures(source, k, spot, folder,
                                  lambda: self.closing or self.want != request, draft)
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
        draft = request[-1]
        self.loupe.show_pair(before, after, draft)
        if draft:
            self.fine.start(700)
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
        setup = state == "setup"
        if setup:
            self.report.reset()
            self.report.hide()
        for item in (self.loupe, self.name, self.note, self.about, self.weight, self.unit,
                     self.badge, self.capsule, self.mode, self.warn, self.go, self.dest,
                     self.add_btn,
                     self.drop_btn):
            item.setVisible(setup)
        self.loupe.locked = not setup
        if not setup:
            for item in (self.prev_btn, self.next_btn, *self.pages, self.page_text, self.scrub,
                         *self.plays):
                item.hide()
            self.report.raise_()
        elif self.entries:
            self.refresh()
            self.draw()
        self.busy.emit()
        self.update()

    def start(self):
        sources = self.sources()
        if self.state != "setup" or not sources:
            return
        self.delay.stop()
        self.player.stop()
        self.drop_preview()
        self.loupe.hold(False)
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
        units = []
        for source, _, cap in plans:
            ext = os.path.splitext(source.name)[1].lstrip(".").upper()
            guess = compress.size_at(source, k) if cap is None else min(cap, compress.size_at(source, k))
            units.append(Unit(source.kind, ext, source.name, source.size, int(guess)))
        own = self.dest.key() == "own"
        self.report.start(units, "Сохранил в выбранную папку" if own else "Сохранил рядом с оригиналами")
        self.set_state("work")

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
        units = self.report.units
        if what == "progress":
            index, _, part = value
            units[index].state, units[index].progress = "run", part
        elif what == "result":
            unit = units[len(self.results)]
            self.results.append(value)
            result = value[1]
            unit.path, unit.detail, unit.new_size = result.path, result.detail, result.size
            unit.new_name = os.path.basename(result.path)
            unit.error = result.error or ("" if result.path else "не сжалось")
            unit.state = "done" if result.path else "fail"
            stats.track("compress." + stats.kind_of([result.path]) if result.path
                        else "compress.fail")
        elif what == "end":
            self.state = "done"  # «Фильтр» доигрывает и показывает итог сам
            self.report.work_done()
        else:
            ready = sum(1 for _, r in self.results if r.path)
            self.set_state("setup")
            self.warn.setText(f"Отменил. Готовые файлы остались: {ready}" if ready else
                              "Отменил. Недоделанный файл удалён")

    def cancel(self):
        if self.state == "work" and self.stop_event:
            self.stop_event.set()
            self.cancel_btn.setEnabled(False)

    # --- итог ---
    def reveal(self, path, action):
        if path and os.path.exists(path):
            action(path)
        else:
            self.report.where = "Файл перемещён или удалён"
            self.report.update()

    def first_output(self):
        return next((r.path for _, r in self.results if r.path), "")

    def open_result(self):
        self.reveal(self.first_output(), lambda p: self.window().open_path(p))

    def show_result(self):
        self.reveal(self.first_output(), lambda p: self.window().reveal_path(Path(p)))

    def open_unit(self, unit):
        self.reveal(unit.path, lambda p: self.window().open_path(p))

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
        self.report.timer.stop()
        if self.temp:
            shutil.rmtree(self.temp, ignore_errors=True)
