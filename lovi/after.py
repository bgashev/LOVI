"""«Что сделать после»: луна в шапке, меню действий и отсчёт перед тем, как их выполнить.

Выбор один на загрузки, конвертер, компрессор, инструменты и торрент: действие выполняется, когда закончено всё,
и только один раз. Если всю работу отменили, выбор сбрасывается. Сон, выключение и
гашение экрана сначала 30 секунд ждут отмены."""
import math
import os
import struct
import subprocess
import sys
import tempfile
import time
import wave

from PySide6.QtCore import (QEasingCurve, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer,
                            QUrl, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QFontMetricsF, QPainter, QPainterPath, QPen)
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import stats
from .compressor import Player
from .parts import font
from .widgets import T, animate

ACTIONS = (("none", "Ничего"), ("sleep", "Сон"), ("off", "Выключить"),
           ("screen", "Погасить экран"), ("tune", "Мелодия"), ("folder", "Открыть папку"))
NAMES = dict(ACTIONS)
RISKY = {"sleep": "Усыпляю компьютер", "off": "Выключаю компьютер", "screen": "Гашу экран"}
WAIT, TELL = 30.0, 4.0  # секунд на отмену и на короткое сообщение
HIGH = 42               # высота луны


# --- значки в клетке 24×24 ---
def icon_path(kind):
    path = QPainterPath()

    def line(*points):
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)

    if kind == "none":
        path.addEllipse(QRectF(3, 3, 18, 18))
        line((6, 6), (18, 18))
    elif kind == "sleep":
        path.moveTo(20, 14.5)
        path.cubicTo(14, 17, 7, 11, 9.5, 4)
        path.cubicTo(1, 7, 2.5, 20.5, 12.5, 20.5)
        path.cubicTo(16, 20.5, 19, 18, 20, 14.5)
    elif kind == "off":
        line((12, 3), (12, 12))
        box = QRectF(4, 5, 16, 16)
        path.arcMoveTo(box, 125)
        path.arcTo(box, 125, 290)
    elif kind == "screen":
        line((3, 4), (21, 4), (21, 16), (3, 16), (3, 4))
        line((8, 20), (16, 20))
        line((12, 16), (12, 20))
        line((8, 7.5), (16, 12.5))
    elif kind == "tune":
        line((9, 18), (9, 6), (19, 4), (19, 15))
        path.addEllipse(QRectF(4, 15.5, 5, 5))
        path.addEllipse(QRectF(14, 12.5, 5, 5))
    else:  # folder
        line((3, 6), (9, 6), (11, 9), (21, 9), (21, 19), (3, 19), (3, 6))
    return path


def draw_icon(p, kind, center, size, color):
    p.save()
    p.translate(center)
    p.scale(size / 24, size / 24)
    p.translate(-12, -12)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(color, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(icon_path(kind))
    p.restore()


# --- действия системы ---
def chime_file():
    """Короткое арпеджио до-мажор: до, ми, соль, до."""
    path = os.path.join(tempfile.gettempdir(), "lovi-chime.wav")
    rate, notes, step = 44100, (523.25, 659.25, 783.99, 1046.5), .13
    frames = bytearray()
    for i in range(int(rate * 1.5)):
        now, value = i / rate, 0.0
        for n, pitch in enumerate(notes):
            t = now - n * step
            if t >= 0:
                soft = min(t / .008, 1) * math.exp(-t * 4.2)
                value += soft * (math.sin(math.tau * pitch * t)
                                 + .25 * math.sin(math.tau * 2 * pitch * t))
        value *= min((1.5 - now) / .1, 1)
        frames += struct.pack("<h", int(max(-1, min(value * .24, 1)) * 32767))
    with wave.open(path, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(bytes(frames))
    return path


def command(key, platform=sys.platform):
    """Команда системы для действия; у Windows сон и экран идут через её библиотеки."""
    if platform == "darwin":
        return {"sleep": ["pmset", "sleepnow"], "screen": ["pmset", "displaysleepnow"],
                "off": ["osascript", "-e", 'tell application "System Events" to shut down']}[key]
    if platform == "win32":
        # без /f: программы с несохранённой работой смогут остановить выключение
        return {"off": ["shutdown", "/s", "/t", "0"]}.get(key)
    return {"sleep": ["systemctl", "suspend"], "off": ["systemctl", "poweroff"],
            "screen": ["xset", "dpms", "force", "off"]}[key]


def system(key):
    """Выполнить сон, выключение или гашение экрана. False, если система отказала."""
    try:
        if sys.platform == "win32" and key != "off":
            import ctypes
            if key == "sleep":  # 0: сон, а не гибернация
                return bool(ctypes.windll.powrprof.SetSuspendState(0, 0, 0))
            # всем окнам: WM_SYSCOMMAND, SC_MONITORPOWER, «выключить»
            return bool(ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2))
        hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        return subprocess.run(command(key), capture_output=True, timeout=20,
                              creationflags=hidden).returncode == 0
    except Exception:
        return False


# --- виджеты ---
class Moon(QAbstractButton):
    """Кружок с луной; с выбранным действием превращается в подписанную пилюлю."""

    def __init__(self, parent):
        super().__init__(parent)
        self.key, self.wide, self.anim = "none", float(HIGH), None
        self.point, self.side = QPoint(), "left"
        self.compact = False  # тесно: действие показано значком без подписи
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Что сделать после")
        self.setToolTip("Что сделать, когда всё закончится")
        self.hide()

    def target(self):
        if self.key == "none":
            return float(HIGH)
        return QFontMetricsF(font(13)).horizontalAdvance(NAMES[self.key]) + 55

    def show_key(self, key):
        if key == self.key:
            return
        self.key = key
        self.setAccessibleName(f"Что сделать после: {NAMES[key]}")

        def step(v):
            self.wide = v
            self.fit()

        head = getattr(self.parentWidget(), "head", None)
        if head is not None and self in head.slots:      # в шапке ширину ведёт она
            self.wide = self.target()
            return head.arrange()
        self.anim = animate(self, float(self.wide), self.target(), 380, step,
                            QEasingCurve.OutBack)

    slim = HIGH

    def natural(self):
        return self.target()

    def place(self, point, side):
        """side: 'left' — point это левый край и середина, 'right' — правый край."""
        self.point, self.side = point, side
        self.fit()

    def fit(self):
        width = HIGH if self.compact else max(round(self.wide), HIGH)
        x = self.point.x() - (width if self.side == "right" else 0)
        parent = self.parentWidget()
        x = max(8, min(x, parent.width() - width - 8))
        self.setGeometry(x, self.point.y() - HIGH // 2, width, HIGH)
        self.update()

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        armed = self.key != "none"
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if not self.underMouse():
            box.adjust(1, 1, -1, -1)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac" if armed else "soft"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        color = QColor(T["on" if armed else "fg"])
        named = armed and self.width() > HIGH
        draw_icon(p, self.key if armed else "sleep",
                  QPointF(22 if named else self.width() / 2, self.height() / 2), 20, color)
        if named:
            p.setClipRect(self.rect().adjusted(0, 0, -8, 0))
            p.setFont(font(13))
            p.setPen(color)
            p.drawText(QRectF(39, 0, 200, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       NAMES[self.key])


class Docked(Moon):
    """Та же луна в ряду кнопок другого окна: место ей выделяет раскладка."""

    def fit(self):
        self.setFixedSize(max(round(self.wide), HIGH), HIGH)
        self.update()


class Menu(QWidget):
    """Список действий над луной. Лежит поверх всего окна: клик мимо закрывает."""
    picked = Signal(str)
    WIDE, ROW, HEAD = 212, 36, 28

    def __init__(self, parent):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.key, self.over, self.shown, self.anim = "none", -1, 0.0, None
        self.card, self.up = QRectF(), True
        self.hide()

    def open(self, anchor, key):
        """anchor — прямоугольник луны в окне."""
        parent = self.parentWidget()
        self.setGeometry(parent.rect())
        high = self.HEAD + self.ROW * len(ACTIONS) + 12
        x = anchor.right() - self.WIDE if anchor.center().x() > parent.width() * .62 else anchor.x()
        self.up = anchor.center().y() > parent.height() / 2
        y = anchor.y() - high - 8 if self.up else anchor.bottom() + 8
        self.card = QRectF(max(8, min(x, parent.width() - self.WIDE - 8)), y, self.WIDE, high)
        self.key, self.over = key, -1
        self.show()
        self.raise_()
        self.setFocus()

        def step(v):
            self.shown = v
            self.update()

        self.anim = animate(self, 0.0, 1.0, 260, step, QEasingCurve.OutBack)

    def row(self, i):
        return QRectF(self.card.x() + 6, self.card.y() + self.HEAD + 6 + i * self.ROW,
                      self.WIDE - 12, self.ROW)

    def index_at(self, point):
        return next((i for i in range(len(ACTIONS)) if self.row(i).contains(point)), -1)

    def mouseMoveEvent(self, event):
        self.over = self.index_at(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over >= 0 else Qt.ArrowCursor)
        self.update()

    def mousePressEvent(self, event):
        i = self.index_at(event.position())
        if i >= 0:
            self.choose(i)
        elif not self.card.contains(event.position()):
            self.hide()

    def choose(self, i):
        self.hide()
        self.picked.emit(ACTIONS[i][0])

    def keyPressEvent(self, event):
        key = event.key()
        if key in (Qt.Key_Up, Qt.Key_Down):
            start = self.over if self.over >= 0 else [k for k, _ in ACTIONS].index(self.key)
            self.over = (start + (1 if key == Qt.Key_Down else -1)) % len(ACTIONS)
            self.update()
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and self.over >= 0:
            self.choose(self.over)
        elif key == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        k = self.shown
        p.setOpacity(max(0.0, min(k, 1.0)))
        pivot = QPointF(self.card.center().x(), self.card.bottom() if self.up else self.card.top())
        p.translate(pivot)
        p.scale(.9 + .1 * k, .9 + .1 * k)
        p.translate(-pivot)
        p.setPen(Qt.NoPen)
        for spread in (14, 9, 4):  # мягкая тень
            p.setBrush(QColor(0, 0, 0, 14))
            p.drawRoundedRect(self.card.adjusted(-spread, -spread + 5, spread, spread + 5),
                              20 + spread, 20 + spread)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(self.card, 20, 20)
        p.setFont(font(11))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(self.card.x() + 16, self.card.y() + 9, self.WIDE - 32, 18),
                   Qt.AlignLeft | Qt.AlignVCenter, "Когда всё закончу")
        for i, (key, name) in enumerate(ACTIONS):
            box = self.row(i).adjusted(0, 1, 0, -1)
            chosen = key == self.key
            if chosen or i == self.over:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac" if chosen else "soft"]))
                p.drawRoundedRect(box, 13, 13)
            color = QColor(T["on" if chosen else "fg"])
            draw_icon(p, key, QPointF(box.x() + 20, box.center().y()), 18, color)
            p.setFont(font(13))
            p.setPen(color)
            p.drawText(box.adjusted(39, 0, -6, 0), Qt.AlignLeft | Qt.AlignVCenter, name)


class Toast(QWidget):
    """Капсула снизу: отсчёт с отменой или короткое сообщение."""
    cancelled = Signal()
    expired = Signal()
    HIGH = 58

    def __init__(self, parent):
        super().__init__(parent)
        self.setCursor(Qt.ArrowCursor)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.text, self.key, self.span, self.end = "", "none", TELL, 0.0
        self.counting, self.rise, self.anim = False, 0.0, None
        self.hide()

    def tell(self, key, text, span=TELL, counting=False):
        self.key, self.text, self.span, self.counting = key, text, span, counting
        self.end = time.monotonic() + span
        self.setAccessibleName(text)
        self.show()
        self.raise_()
        self.timer.start(50)

        def step(v):
            self.rise = v
            self.place()

        self.anim = animate(self, 0.0, 1.0, 450, step, QEasingCurve.OutBack)

    def label(self):
        return "Отмена" if self.counting else "Ок"

    def place(self):
        text = QFontMetricsF(font(14)).horizontalAdvance(self.text)
        word = QFontMetricsF(font(14)).horizontalAdvance(self.label())
        width = int(text + word + 40) + 106
        parent = self.parentWidget()
        y = parent.height() - self.HIGH - 18 + (1 - self.rise) * 100
        self.setGeometry((parent.width() - width) // 2, int(y), width, self.HIGH)
        self.update()

    def button(self):
        word = QFontMetricsF(font(14)).horizontalAdvance(self.label())
        return QRectF(self.width() - word - 48, 8, word + 40, self.HIGH - 16)

    def left(self):
        return max(0.0, self.end - time.monotonic())

    def step(self):
        if self.left() <= 0:
            self.stop()
            if self.counting:
                self.expired.emit()
        else:
            self.update()

    def stop(self):
        self.timer.stop()
        self.hide()

    def mousePressEvent(self, event):
        if self.button().contains(event.position()):
            counting = self.counting
            self.stop()
            if counting:
                self.cancelled.emit()

    def mouseMoveEvent(self, event):
        over = self.button().contains(event.position())
        self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(self.rect()), self.HIGH / 2, self.HIGH / 2)
        ink = QColor(T["bg"])
        ring = QRectF(10, 10, self.HIGH - 20, self.HIGH - 20)
        if self.counting:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 3.5, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 90 * 16, int(360 * 16 * self.left() / self.span))
            p.setFont(font(13))
            p.setPen(ink)
            p.drawText(ring, Qt.AlignCenter, str(math.ceil(self.left())))
        else:
            draw_icon(p, self.key, ring.center(), 22, ink)
        p.setFont(font(14))
        p.setPen(ink)
        p.drawText(QRectF(60, 0, self.width(), self.HIGH), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text)
        button = self.button()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(button, button.height() / 2, button.height() / 2)
        p.setPen(QColor(T["on"]))
        p.drawText(button, Qt.AlignCenter, self.label())


class After(QObject):
    """Следит за работой окна, держит выбор и выполняет его, когда всё закончено."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.key, self.pending = "none", "none"  # выбранное и то, что сейчас отсчитывается
        self.busy, self.done, self.running, self.folder = False, False, [], ""
        self.perform, self.player = system, Player()
        self.moon, self.menu, self.toast = Moon(window), Menu(window), Toast(window)
        self.moon.clicked.connect(lambda: self.menu.open(self.moon.geometry(), self.key))
        self.menu.picked.connect(self.choose)
        self.toast.cancelled.connect(self.cancelled)
        self.toast.expired.connect(self.expired)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(120)
        self.docked = []        # луны в других окнах (торрент)
        self.leeching = set()   # какие торренты качались

    def dock(self, host):
        """Луна для отдельного окна: выбор общий с главным."""
        moon, menu = Docked(host), Menu(host)
        moon.fit()
        moon.clicked.connect(lambda: menu.open(
            QRect(moon.mapTo(host, QPoint()), moon.size()), self.key))
        menu.picked.connect(self.choose)
        self.docked.append((moon, menu))
        return moon

    def choose(self, key):
        self.key = key
        self.moon.show_key(key)
        for moon, _ in self.docked:
            moon.show_key(key)

    def leeches(self):
        """Торренты, которые прямо сейчас качаются."""
        service = getattr(self.window, "torrents", None)
        if service is None or not service.alive:
            return []
        return [i for i in service.items
                if not (i.finished or i.paused or i.error or i.held)]

    # --- ход работы --------------------------------------------------------
    def jobs(self):
        """Всё, что сейчас работает: загрузки и два раздела."""
        window = self.window
        found = [task for task in window.tasks if task.status == "run"]
        found += [screen for screen in (window.converter, window.compressor)
                  if screen.state == "work"]
        now = self.leeches()
        if now:  # все торренты вместе — одна работа
            self.leeching.update(i.key for i in now)
            found.append(window.torrents)
        return found + window.tools.working()  # и инструменты

    def remember(self, job):
        """Работа кончилась: не отмена ли это и куда положен результат."""
        window = self.window
        if job is getattr(window, "torrents", None):
            ready = [i for i in job.items if i.key in self.leeching and i.finished]
            self.leeching = set()
            if ready:  # паузу и удаление не считаем окончанием
                self.done, self.folder = True, ready[-1].folder
            return
        if job is window.converter:
            finished, files = job.state == "done", [p for u in job.stage.units for p in u.outputs]
        elif job is window.compressor:
            finished, files = job.state == "done", [job.first_output()]
        elif job in window.tools.pages.values():  # прерванное не оставляет ни файлов, ни ошибки
            finished, files = bool(job.outputs or job.error), job.outputs
        else:
            finished, files = job.status in ("done", "error"), job.files
        if finished:
            self.done = True
            files = [f for f in files if f]
            if files:
                self.folder = os.path.dirname(files[-1])

    def step(self):
        if self.window.quitting:
            return
        jobs = self.jobs()
        for job in self.running:
            if job not in jobs:
                self.remember(job)
        self.running = jobs
        if jobs:
            if self.toast.counting and self.toast.isVisible():  # появилась новая работа
                self.toast.stop()
                self.choose(self.pending)
            self.busy = True
        elif self.busy:
            self.busy = False
            self.menu.hide()
            for _, menu in self.docked:
                menu.hide()
            key, done, self.done = self.key, self.done, False
            self.choose("none")  # выбор одноразовый
            if done and key != "none":
                self.fire(key)
        if self.toast.counting and self.toast.isVisible() and not self.window.isVisible():
            self.toast.stop()  # окно убрали: без видимого отсчёта ничего не делаем
        self.place()
        for moon, _ in self.docked:
            moon.setVisible(self.busy and bool(self.leeches()))

    # --- выполнение ---------------------------------------------------------
    def fire(self, key):
        if key != "none":
            stats.track("after." + key)
        if key in RISKY:
            self.window.wake()
            self.pending = key
            self.toast.tell(key, RISKY[key], WAIT, counting=True)
        elif key == "tune":
            self.player.play(chime_file())
            self.toast.tell(key, "Всё готово")
        else:
            if self.folder and os.path.isdir(self.folder):
                QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder))
                self.toast.tell(key, "Готово, открываю папку")
            else:
                self.toast.tell(key, "Готово, но папку не нашёл")

    def expired(self):
        key, self.pending = self.pending, "none"
        if key in RISKY and not self.perform(key):
            self.toast.tell("none", "Система не дала это сделать", 8)

    def cancelled(self):
        self.pending = "none"

    def escape(self):
        """Esc закрывает меню или отменяет отсчёт. True, если было что закрывать."""
        if self.menu.isVisible():
            self.menu.hide()
        elif self.toast.counting and self.toast.isVisible():
            self.toast.stop()
            self.cancelled()
        else:
            return False
        return True

    # --- где стоит луна --------------------------------------------------------
    def spot(self):
        """Одно постоянное место на всех экранах: в шапке, перед кнопками справа.

        None — прятать: работы нет или всё закрыто настройками и прочими окнами."""
        window = self.window
        if (not self.busy or window.intro or window.sheet.opened or window.drawer.opened
                or window.about.shown or window.logout_veil):
            return None
        radar = getattr(window, "radar", None)
        if radar is not None and not radar.isHidden():  # в Drop: в правом краю строки заголовка
            corner = radar.corner()
            edge, y = corner.x() + 8, corner.y() + 1
            tasks = getattr(getattr(window, "taskdock", None), "button", None)
            if tasks is not None and not tasks.isHidden():
                edge = min(edge, tasks.x())
            return QPoint(edge - 8, y), "right"
        if getattr(window, "head", None) is not None:   # место в ряду шапки даёт сама шапка
            return QPoint(0, 27), "row"
        near = [window.drops, getattr(getattr(window, "taskdock", None), "button", None)]   # кружок «Задач»
        edge = min(w.x() for w in near if w is not None and not w.isHidden())
        return QPoint(edge - 8, 27), "right"

    def place(self):
        page = getattr(self.window, "phone_page", None)
        hidden = page is not None and not page.isHidden()  # поверх «Моста» луна не лезет
        spot = None if hidden else self.spot()
        head = getattr(self.window, "head", None)
        if spot is None:
            if head is not None:
                if head.wanted(self.moon):
                    head.want(self.moon, False)
            else:
                self.moon.hide()
            self.menu.hide()
            return
        if head is not None:
            slot = head.slots[self.moon]
            own = None if spot[1] == "row" else spot[0] - QPoint(round(self.moon.target()), self.moon.height() // 2)
            if own != slot.spot:
                slot.spot = own
                head.arrange()
            if not head.wanted(self.moon):
                head.want(self.moon, True)
        else:
            self.moon.compact = self.moon.target() > spot[0].x()
            self.moon.place(*spot)
            self.moon.show()
        if not self.menu.isVisible():
            self.moon.raise_()
        if self.toast.isVisible():
            self.toast.raise_()
