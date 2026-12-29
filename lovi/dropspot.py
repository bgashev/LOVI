"""Точка Drop поверх всей системы: подтащил файлы или навёл с выделением — выросла карточка.

Жест A: тащишь файлы к точке, там появляется кружок, а над файлами он раскрывается в карточку.
Жест B: выделил в Проводнике или Finder, подержал мышь у края — карточка с этими файлами.
Ползунки, рамки выделения и окна у края точку не будят: см. Probe.
"""
import ctypes
import math
import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import (QEasingCurve, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import dropclip
from .dropgoo import WAKE, Goo, spring
from .home import renderer
from .llm.lens import draw
from .parts import font
from .radar import picture
from .widgets import T

# место: доли ширины и высоты экрана
PLACES = {"tl": (0, 0), "t": (.5, 0), "tr": (1, 0), "r": (1, .5), "br": (1, 1), "b": (.5, 1),
          "bl": (0, 1), "l": (0, .5)}
NAMES = {"tl": "слева вверху", "t": "сверху", "tr": "справа вверху", "r": "справа", "br": "справа внизу",
         "b": "снизу", "bl": "слева внизу", "l": "слева"}
DEFAULTS = {"drop_drag": True, "drop_hover": True, "drop_place": "r", "drop_delay": "0.5",
            "drop_quiet": True}
MARGIN, WIDE = 14, 300
HIGH, CENTRE, BUBBLE = 296, 150, 27      # карточка-радар: высота, центр кругов и радиус устройства
SENSE, FEEL = .7, 48                     # сколько секунд пробник ждёт перетаскивание и его сторона
# где встают устройства вокруг файла: компьютеры — по четырём сторонам, а снизу парой
# «Телефон» и «Drop» (большой экран); нижние компьютеры чуть выше и шире, чтобы
# их подписи не касались нижней пары
AROUND = ((-94, -40), (94, -40), (-108, 40), (108, 40))
BELOW = {"phone": (-36, 92), "drop": (36, 92)}
PHONE, FULL = "phone", "drop"
LABEL = 72  # ширина места под кружком: соседние подписи не наезжают друг на друга

EXPLORER = r"""
$ErrorActionPreference='SilentlyContinue'
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$shell=New-Object -ComObject Shell.Application
if($env:LOVI_DESKTOP){$h=0;$list=@($shell.Windows().FindWindowSW(0,$null,8,[ref]$h,1))}
else{$list=@($shell.Windows()|Where-Object{$_.HWND -eq [int64]$env:LOVI_HWND})
if($list.Count -gt 1){$list=@($list|Where-Object{$env:LOVI_TITLE.StartsWith($_.Document.Folder.Title)})}}
foreach($w in $list){foreach($i in $w.Document.SelectedItems()){$i.Path}}
"""
FINDER = """
tell application "Finder"
if not frontmost then return ""
set found to ""
repeat with one in (get selection)
set found to found & POSIX path of (one as alias) & linefeed
end repeat
return found
end tell
"""


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def ease(t):
    return 1 - (1 - clamp(t)) ** 3


def option(settings, key):
    return settings.get(key, DEFAULTS[key])


def supported():
    return sys.platform in ("win32", "darwin")


def pressed():
    """Зажата ли главная кнопка мыши где угодно в системе."""
    if sys.platform == "win32":
        user = ctypes.windll.user32
        key = 2 if user.GetSystemMetrics(23) else 1  # у левшей кнопки поменяны
        return bool(user.GetAsyncKeyState(key) & 0x8000)
    if sys.platform == "darwin":
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
        cg.CGEventSourceButtonState.restype = ctypes.c_bool
        return cg.CGEventSourceButtonState(0, 0)
    return False


def fullscreen():
    """Игра, презентация или видео на весь экран."""
    if sys.platform != "win32":
        return False  # на macOS полноэкранные программы живут на своём столе
    state = ctypes.c_int(0)
    ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return state.value in (2, 3, 4)


def selection_source():
    """Что спросить о выделении; None — впереди не файловый менеджер."""
    if sys.platform == "darwin":
        return ["osascript", "-e", FINDER], {}
    if sys.platform != "win32":
        return None
    user = ctypes.windll.user32
    user.GetForegroundWindow.restype = ctypes.c_void_p
    hwnd = ctypes.c_void_p(user.GetForegroundWindow())
    kind, title = ctypes.create_unicode_buffer(64), ctypes.create_unicode_buffer(512)
    user.GetClassNameW(hwnd, kind, 64)
    user.GetWindowTextW(hwnd, title, 512)
    if kind.value not in ("CabinetWClass", "Progman", "WorkerW"):
        return None
    extra = {"LOVI_HWND": str(hwnd.value or 0), "LOVI_TITLE": title.value}
    if kind.value != "CabinetWClass":
        extra["LOVI_DESKTOP"] = "1"
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", EXPLORER], extra


def read_selection(source):
    command, extra = source
    try:
        done = subprocess.run(command, capture_output=True, timeout=6, env={**os.environ, **extra},
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return []
    lines = done.stdout.decode("utf-8-sig", "replace").splitlines()
    return [line for line in (raw.strip() for raw in lines) if line and os.path.exists(line)]


def anchor(area, place):
    fx, fy = PLACES.get(place, PLACES["r"])
    return QPoint(area.left() + round(fx * (area.width() - 1)), area.top() + round(fy * (area.height() - 1)))


def hot_zone(area, place):
    """Полоска у края (или уголок), на которой надо задержаться."""
    fx, fy = PLACES.get(place, PLACES["r"])
    wide = 120 if fx == .5 else (8 if fy == .5 else 14)
    high = 120 if fy == .5 else (8 if fx == .5 else 14)
    point = anchor(area, place)
    return QRect(point.x() - round(fx * (wide - 1)), point.y() - round(fy * (high - 1)), wide, high)


def placed(area, place, width, height):
    """Окно по центру точки, но целиком на экране."""
    point = anchor(area, place)
    x = max(area.left() + 4, min(point.x() - width // 2, area.right() - width - 3))
    y = max(area.top() + 4, min(point.y() - height // 2, area.bottom() - height - 3))
    return QRect(x, y, width, height)


class Card(QWidget):
    """Одно окно в двух видах: кружок-приманка и карточка с получателями."""

    def __init__(self, spot):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.spot = spot
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setAccessibleName("Drop: быстрая отправка")
        self.dot, self.files, self.targets, self.status = True, [], [], {}
        self.lit, self.grown = None, 1.0
        self.opened, self.flight = 0.0, None   # когда раскрылась; (кому, когда) улетели файлы
        self.anim = QVariantAnimation(self)   # карточка разливается из точки на краю
        self.anim.setDuration(520)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self.grow)
        self.pulse = QTimer(self)  # круги расходятся, пока карточка на экране
        self.pulse.setInterval(16)
        self.pulse.timeout.connect(self.update)

    def hideEvent(self, event):
        self.pulse.stop()
        super().hideEvent(event)

    def grow(self, value):
        self.grown = value
        self.update()

    def appear(self, area, place, files=None):
        """Без файлов — кружок, с файлами — карточка."""
        self.dot, self.files, self.status, self.lit = not files, list(files or []), {}, None
        self.area, self.place, self.flight = area, place, None
        self.layout_()
        self.show()
        self.raise_()
        if not self.dot:
            self.unfold()

    def unfold(self):
        self.opened = time.monotonic()
        self.raise_()
        self.anim.stop()
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def launch(self, key):
        """Файлы улетают из середины в выбранное устройство, от него расходятся волны."""
        self.flight = (key, time.monotonic())
        self.update()

    def layout_(self):
        if self.dot:
            self.setGeometry(placed(self.area, self.place, 110, 110))  # цель для броска под каплей
        else:
            self.setGeometry(placed(self.area, self.place, WIDE + 2 * MARGIN, HIGH + 2 * MARGIN))
        if self.dot:
            self.pulse.stop()
        else:
            self.pulse.start()
        self.update()

    def set_targets(self, targets):
        """[(ключ, имя, подпись, вид)]"""
        if targets != self.targets:
            self.targets = targets
            if not self.dot and self.isVisible():
                self.layout_()

    def row_rect(self, number):
        """Кружок устройства с именем под ним — всё это место принимает файл."""
        key = self.targets[number][0]
        dx, dy = BELOW[key] if key in BELOW else AROUND[number % len(AROUND)]
        x, y = MARGIN + WIDE / 2 + dx, MARGIN + CENTRE + dy
        return QRectF(x - LABEL / 2, y - BUBBLE - 3, LABEL, 2 * BUBBLE + 24)

    def hit(self, point):
        if self.dot:
            return None
        if QRectF(MARGIN + WIDE - 36, MARGIN + 8, 28, 28).contains(point):
            return "close"
        return next((t[0] for n, t in enumerate(self.targets) if self.row_rect(n).contains(point)), None)

    def mouseMoveEvent(self, event):
        self.lit = self.hit(event.position())
        self.setCursor(Qt.PointingHandCursor if self.lit else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, event):
        key = self.hit(event.position())
        if key == "close":
            self.spot.dismiss()
        elif key:
            self.spot.send(key)

    def leaveEvent(self, _):
        self.lit = None
        self.update()

    @staticmethod
    def local(event):
        """Файлы с диска, а ссылки из браузера и выделенный текст — маленькими файлами."""
        return dropclip.from_mime(event.mimeData())

    def take(self, event):
        event.setDropAction(Qt.CopyAction)  # только копия: исходник в папке не трогаем
        event.accept()

    def dragEnterEvent(self, event):
        files = self.local(event)
        if not files:
            return event.ignore()
        self.take(event)
        if self.dot:
            self.dot, self.files = False, files
            self.layout_()
            self.unfold()
            self.spot.unfolded()

    def dragMoveEvent(self, event):
        self.lit = self.hit(event.position())
        self.take(event)
        self.update()

    def dragLeaveEvent(self, _):
        self.lit = None
        self.update()

    def dropEvent(self, event):
        files = self.local(event)
        if not files:
            return event.ignore()
        self.take(event)
        key = self.hit(event.position())
        opening = self.dot
        self.files, self.lit, self.dot = files, None, False
        if opening:
            self.unfold()
            self.spot.unfolded()
        self.spot.dropped()
        if key == "close":
            self.spot.dismiss()
        elif key:
            self.spot.send(key)
        self.layout_()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.dot:  # саму каплю рисует окно капли; здесь почти невидимая цель для броска
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 3))
            p.drawEllipse(QRectF(self.rect()).adjusted(2, 2, -2, -2))
            return
        k = self.grown
        edge = QPointF(anchor(self.area, self.place) - self.pos())   # точка на краю экрана
        reach = math.hypot(self.width(), self.height()) * 1.1
        if k < 1:   # карточка разливается кругом из точки на краю
            drop = QPainterPath()
            drop.addEllipse(edge, reach * k, reach * k)
            p.setClipPath(drop)
            p.translate(edge)
            p.scale(.94 + .06 * k, .94 + .06 * k)
            p.translate(-edge)
        self.edge = edge
        body = QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        p.setPen(Qt.NoPen)
        for step in range(1, 7):  # мягкая тень
            p.setBrush(QColor(0, 0, 0, 12))
            p.drawRoundedRect(body.adjusted(-step * 2, -step * 2 + 4, step * 2, step * 2 + 4), 24 + step * 2,
                              24 + step * 2)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(body, 24, 24)
        x, y = body.x(), body.y()
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(QRectF(x + 16, y + 12, 160, 22), Qt.AlignLeft | Qt.AlignVCenter, "Drop")
        p.setPen(QColor(T["fg" if self.lit == "close" else "mu"]))
        p.drawText(QRectF(x + WIDE - 36, y + 8, 28, 28), Qt.AlignCenter, "✕")
        middle = QPointF(x + WIDE / 2, y + CENTRE)
        peers = any(t[0] not in BELOW for t in self.targets)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(x + 16, y + 36, WIDE - 32, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   "Брось на устройство" if peers else "Ищу компьютеры с LOVI в твоей сети…")
        self.paint_radar(p, body, middle)
        now = time.monotonic()
        since = now - self.opened if self.opened else 9.0
        fly = clamp((now - self.flight[1]) / .45) if self.flight else 0.0
        stack = middle + QPointF(0, -8)
        if fly < 1:
            p.save()
            grow = spring((since - .12) / .45)   # файлы выпрыгивают в середину
            if self.flight:   # и улетают в устройство
                target = self.peer_mid(self.flight[0]) or stack
                bend = ease(fly)
                stack = stack + (target - stack) * bend + QPointF(0, -46 * math.sin(math.pi * bend))
                grow *= 1 - .75 * bend
                p.setOpacity(1 - .7 * bend)
            p.translate(stack)
            p.scale(max(.01, grow), max(.01, grow))
            p.translate(-stack)
            self.paint_stack(p, stack)
            p.restore()
        if self.files and not self.flight:
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            name = (dropclip.title(self.files[0]) if len(self.files) == 1
                    else f"Выбрано: {len(self.files)}")
            name = QFontMetricsF(p.font()).elidedText(name, Qt.ElideMiddle, 108)
            p.drawText(QRectF(middle.x() - 56, middle.y() + 26, 112, 16), Qt.AlignCenter, name)
        edge = getattr(self, "edge", middle)
        for number, (key, title, note, kind) in enumerate(self.targets):
            rect = self.row_rect(number)
            late = since - .22 - number * .06
            drip = spring(late / .5)   # устройства «капают» на места
            if late < .5:
                mid = QPointF(rect.center().x(), rect.y() + BUBBLE + 3)
                p.save()
                p.setOpacity(clamp(drip * 2))
                place = mid + (edge - mid) * (1 - drip)
                p.translate(place)
                p.scale(.2 + .8 * drip, .2 + .8 * drip)
                p.translate(-mid)
                self.paint_peer(p, rect, key, title, kind)
                p.restore()
            else:
                self.paint_peer(p, rect, key, title, kind)
        if self.flight and fly >= 1:
            self.paint_waves(p, now - self.flight[1] - .45)

    def peer_mid(self, key):
        for number, target in enumerate(self.targets):
            if target[0] == key:
                rect = self.row_rect(number)
                return QPointF(rect.center().x(), rect.y() + BUBBLE + 3)
        return None

    def paint_waves(self, p, age):
        """Три волны от устройства, куда влетели файлы — только внутри карточки."""
        mid = self.peer_mid(self.flight[0])
        if mid is None or age > 1.0:
            return
        p.save()
        p.setBrush(Qt.NoBrush)
        for number in range(3):
            share = clamp((age - number * .11) / .7)
            if 0 < share < 1:
                ring = QColor(T["ac"])
                ring.setAlphaF(.7 * (1 - share))
                p.setPen(QPen(ring, 2))
                radius = BUBBLE + 6 + (34 + number * 12) * ease(share)
                p.drawEllipse(mid, radius, radius)
        p.restore()

    def paint_radar(self, p, body, middle):
        """Расходящиеся круги — как в AirDrop: видно, что поиск идёт."""
        p.save()
        clip = QPainterPath()
        clip.addRoundedRect(body, 24, 24)
        p.setClipPath(clip)
        p.setBrush(Qt.NoBrush)
        now = time.monotonic() / 2.6
        for number in range(3):
            share = (now + number / 3) % 1.0
            ring = QColor(T["ac"])
            ring.setAlphaF(.38 * (1 - share) * min(1.0, share * 4))
            p.setPen(QPen(ring, 1.6))
            p.drawEllipse(middle, 40 + 120 * share, 40 + 120 * share)
        p.restore()

    def paint_stack(self, p, centre):
        shown = self.files[:3]
        for number, path in enumerate(shown):
            p.save()
            p.translate(centre + QPointF((number - (len(shown) - 1) / 2) * 14, 0))
            p.rotate((number - (len(shown) - 1) / 2) * 9)
            kind = dropclip.kind_of(path)
            ext = "ПАПКА" if os.path.isdir(path) else os.path.splitext(path)[1][1:5].upper() or "ФАЙЛ"
            tint = {"link": dropclip.LINK_COLOUR, "text": dropclip.TEXT_COLOUR}.get(kind)
            p.setPen(QPen(QColor(T["card"]), 2))
            p.setBrush(QColor(tint) if tint else QColor.fromHsv(sum(map(ord, ext)) * 37 % 360, 150, 180))
            p.drawRoundedRect(QRectF(-23, -29, 46, 58), 9, 9)
            if tint:  # ссылка и текст: значок вместо расширения
                draw(p, kind, QPointF(0, 0), 22, QColor("#ffffff"), 2.0)
            else:
                p.setPen(QColor("#ffffff"))
                p.setFont(font(10))
                p.drawText(QRectF(-23, -29, 46, 58), Qt.AlignCenter, ext)
            p.restore()

    def paint_peer(self, p, rect, key, title, kind):
        share, text = self.status.get(key, (0.0, ""))
        done = text.startswith("Доставлено")
        lit = self.lit == key
        mid = QPointF(rect.center().x(), rect.y() + BUBBLE + 3)
        size = BUBBLE + (2.5 if lit else 0)
        p.setPen(Qt.NoPen)
        for spread, shade in ((5, 14), (2, 24)):  # мягкая тень под кружком
            p.setBrush(QColor(0, 0, 0, shade))
            p.drawEllipse(mid + QPointF(0, 3), size + spread, size + spread)
        p.setBrush(QColor(T["ok" if done else "soft"]))
        p.setPen(QPen(QColor(T["ac"]), 2) if lit else QPen(QColor(T["line"]), 1))
        p.drawEllipse(mid, size, size)
        if done:
            p.setPen(QColor("#ffffff"))
            p.setFont(font(18))
            p.drawText(QRectF(mid.x() - 20, mid.y() - 20, 40, 40), Qt.AlignCenter, "✓")
        else:
            renderer(picture(kind), "48 48").render(p, QRectF(mid.x() - 14, mid.y() - 14, 28, 28))
        if share and not done:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(mid.x() - size - 3, mid.y() - size - 3, 2 * size + 6, 2 * size + 6),
                      90 * 16, -int(360 * 16 * share))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(11))
        p.drawText(QRectF(rect.x(), mid.y() + BUBBLE + 4, rect.width(), 16), Qt.AlignCenter,
                   QFontMetricsF(p.font()).elidedText(text or title, Qt.ElideRight, rect.width()))


class Probe(QWidget):
    """Невидимое окошко под мышью: тащат ли вообще что-то, что можно передать.

    Зажатая кнопка и движение у края бывают и у ползунка, и у рамки выделения, и у окна.
    Отличить их может только система: перетаскивание с файлом, ссылкой или текстом войдёт
    в окошко под мышью, всё остальное — никогда. Бросить в него нельзя, оно только слушает."""

    def __init__(self, spot):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.spot = spot
        self.area, self.place = None, "r"
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAcceptDrops(True)
        self.resize(FEEL, FEEL)

    def follow(self, point, area, place):
        self.area, self.place = area, place
        self.move(point.x() - FEEL // 2, point.y() - FEEL // 2)
        if not self.isVisible():
            self.show()
            self.raise_()

    def dragEnterEvent(self, event):
        event.ignore()      # сам файл не берём: бросок достанется капле или программе под нами
        if dropclip.can_take(event.mimeData()):
            QTimer.singleShot(0, self.spot, self.spot.found)    # не прятать окно изнутри события

    def paintEvent(self, _):   # совсем прозрачное окно Windows не считает целью
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 3))


class Spot(QObject):
    """Следит за мышью и решает, когда показать карточку."""
    selected = Signal(list)

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.card = None
        self.goo = None          # стеклянная капля у края, пока файл тащат к точке
        self.probe = None        # слушает, есть ли в перетаскивании что передать
        self.probed = 0.0        # с какого момента слушаем это нажатие
        self.origin = None       # где зажали кнопку
        self.since = self.away = 0.0
        self.asked = self.reading = False
        self.kept = False        # карточка с файлами ждёт выбора и после отпускания кнопки
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.selected.connect(self.offer)
        host.radar.moved.connect(self.progress)

    def get(self, key):
        return option(self.host.settings, key)

    def refresh(self):
        """Включить или выключить слежение по настройкам."""
        if supported() and (self.get("drop_drag") or self.get("drop_hover")):
            self.timer.start(50)
        else:
            self.timer.stop()
            self.hush()
            self.dismiss()

    def shown(self):
        return bool(self.card and self.card.isVisible())

    def area_at(self, point):
        screen = QGuiApplication.screenAt(point) or QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def tick(self):
        point, down, now = QCursor.pos(), pressed(), time.monotonic()
        if down and self.origin is None:
            self.origin = point
        elif not down:
            self.origin = None
        if self.shown():
            return self.watch(point, down, now)
        area, place = self.area_at(point), self.get("drop_place")
        if down and self.get("drop_drag") and self.dragging_near(point, area, place):
            self.since, self.asked = 0.0, False
            return self.sense(point, area, place, now)
        self.hush()
        if down:
            self.since, self.asked = 0.0, False
        elif self.get("drop_hover") and hot_zone(area, place).contains(point):
            self.since = self.since or now
            if not self.asked and now - self.since >= float(self.get("drop_delay")):
                self.asked = True
                self.ask()
        else:
            self.since, self.asked = 0.0, False

    def dragging_near(self, point, area, place):
        start = self.origin
        if (point - start).manhattanLength() < 40:
            return False
        # тянут от самого края — это полоса прокрутки или край окна, а не файл
        edge = min(start.x() - area.left(), area.right() - start.x(),
                   start.y() - area.top(), area.bottom() - start.y())
        if edge < 24:
            return False
        gap = point - anchor(area, place)
        if gap.x() ** 2 + gap.y() ** 2 > WAKE ** 2:
            return False
        return not (self.get("drop_quiet") and fullscreen())

    def sense(self, point, area, place, now):
        """Тянут что-то у точки: прежде чем показаться, узнать, файл ли это."""
        if self.probed and now - self.probed > SENSE:   # не отозвалось: ползунок или рамка
            self.probe.hide()                           # молчим, пока мышь не отпустят или не уведут
            return
        self.probed = self.probed or now
        self.probe = self.probe or Probe(self)
        self.probe.follow(point, area, place)

    def hush(self):
        self.probed = 0.0
        if self.probe:
            self.probe.hide()

    def found(self):
        """Пробник дождался: тащат то, что можно передать."""
        if not self.probed or self.shown():
            return
        area, place = self.probe.area, self.probe.place
        self.hush()
        self.open(area, place)

    def watch(self, point, down, now):
        if self.host.radar.sending:
            return
        gap = 40 if self.card.dot else 70
        near = self.card.geometry().adjusted(-gap, -gap, gap, gap).contains(point)
        if not self.kept:  # идёт перетаскивание
            if down:
                self.away = 0.0
                if not near and (point - anchor(self.card.area, self.card.place)).manhattanLength() > WAKE + 120:
                    self.dismiss()
                return
            self.away = self.away or now
            if now - self.away > .5:  # отпустили мимо: событие drop уже не придёт
                self.dismiss()
            return
        if near:
            self.away = 0.0
            return
        self.away = self.away or now
        if down or now - self.away > 1.5:
            self.dismiss()

    def ask(self):
        if self.reading or (self.get("drop_quiet") and fullscreen()):
            return
        source = selection_source()
        if not source:
            return
        self.reading = True
        threading.Thread(target=lambda: self.selected.emit(read_selection(source)), daemon=True).start()

    def offer(self, files):
        """Пришло выделение: показать, если мышь всё ещё ждёт у точки."""
        self.reading = False
        point = QCursor.pos()
        area, place = self.area_at(point), self.get("drop_place")
        if files and not self.shown() and hot_zone(area, place).adjusted(-40, -40, 40, 40).contains(point):
            self.open(area, place, files)

    def open(self, area, place, files=None):
        self.card = self.card or Card(self)
        self.kept, self.away = bool(files), 0.0
        self.host.radar.wake()
        self.card.set_targets(self.targets())
        if not files:   # файл ещё тянут: сначала капля, карточка разольётся из неё
            self.goo = self.goo or Goo()
            self.goo.start(area, anchor(area, place))
        self.card.appear(area, place, files)
        QTimer.singleShot(400, self, self.follow)

    def targets(self):
        service = self.host.radar.service
        peers = service.peers()[:4] if service and service.running else []
        found = [(p["id"], p["name"], f"LOVI · {p['os']}", p["os"]) for p in peers]
        return found + [(PHONE, "Телефон", "по QR-коду", PHONE),
                        (FULL, "Drop", "большой экран", FULL)]

    def follow(self):
        """Пока карточка на экране, соседи появляются в ней по мере нахождения."""
        if self.shown():
            if not self.host.radar.sending:
                self.card.set_targets(self.targets())
            QTimer.singleShot(700, self, self.follow)

    def dropped(self):
        self.kept, self.away = True, 0.0

    def unfolded(self):
        if self.goo:
            self.goo.swallow()

    def send(self, key):
        files = [p for p in self.card.files if os.path.exists(p)]
        if not files:
            return self.dismiss()
        if key == FULL:  # большой экран Drop с этими файлами, не мост с телефоном
            self.dismiss()
            self.host.wake()
            return self.host.open_radar(files, errand=True)
        if key == PHONE:
            files = [p for p in files if os.path.isfile(p)]
            self.dismiss()
            self.host.wake()
            return self.host.to_phone(files)
        self.card.launch(key)
        self.host.radar.send(key, files)

    def progress(self, key, share, text):
        if not self.shown():
            return
        self.card.status[key] = (share, text)
        self.card.update()
        if text.startswith("Доставлено"):
            QTimer.singleShot(1200, self, self.finish)

    def finish(self):
        if not self.host.radar.sending:
            self.dismiss()

    def dismiss(self):
        if self.goo:
            self.goo.retract()
        if not self.shown():
            return
        self.card.hide()
        radar = self.host.radar
        if radar.isHidden() and not radar.sending:
            radar.rest()

    def shutdown(self):
        self.timer.stop()
        if self.probe:
            self.probe.hide()
            self.probe.deleteLater()
            self.probe = None
        if self.goo:
            self.goo.hide()
            self.goo.deleteLater()
            self.goo = None
        if self.card:
            self.card.hide()
            self.card.deleteLater()
            self.card = None


class PlacePicker(QAbstractButton):
    """Маленький экран с восемью точками: где ждать файлы."""
    picked = Signal(str)

    def __init__(self, place):
        super().__init__()
        self.place = place if place in PLACES else "r"
        self.setFixedSize(150, 96)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.label()

    def label(self):
        self.setAccessibleName(f"Место точки: {NAMES[self.place]}")
        self.setToolTip(f"Сейчас: {NAMES[self.place]}")

    def spot(self, key):
        fx, fy = PLACES[key]
        return QPointF(14 + fx * (self.width() - 28), 14 + fy * (self.height() - 28))

    def choose(self, key):
        self.place = key
        self.label()
        self.update()
        self.picked.emit(key)

    def mousePressEvent(self, event):
        at = event.position()
        gap = {key: (self.spot(key) - at).manhattanLength() for key in PLACES}
        self.choose(min(gap, key=gap.get))

    def keyPressEvent(self, event):
        step = {Qt.Key_Right: 1, Qt.Key_Down: 1, Qt.Key_Left: -1, Qt.Key_Up: -1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        keys = list(PLACES)
        self.choose(keys[(keys.index(self.place) + step) % len(keys)])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["fg" if self.hasFocus() else "line"]), 1.5))
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 14, 14)
        p.setPen(Qt.NoPen)
        for key in PLACES:
            on = key == self.place
            p.setBrush(QColor(T["ac" if on else "mu"]))
            p.drawEllipse(self.spot(key), 7 if on else 3.5, 7 if on else 3.5)
