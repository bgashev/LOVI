"""Экран «Мост»: слева компьютер, справа гость, посередине код, который становится мостом."""
import math
import os
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import QAbstractButton, QFileDialog, QWidget

from . import bridge, stats, voiceparts
from .mosaic import blend, clamp, frac, glow, mix, noise, smooth, tile
from .parts import font
from .toolparts import painter
from .typeface import display
from .rail import HomeBack
from .voiceparts import badge, flat
from .widgets import T, WINDOW, button, window_shape

EDGE, TOP, ROW = 26, 150, 58
SHELF, WIDEST = 56, 1680  # полка с кнопками внизу; шире этого содержимое не растёт (весь экран)
HEADROOM = 62  # шапка плашки: иллюстрация и имя стороны


def _device_sign(p, name, rect, colour):
    """Значки сторон моста: компьютер, телефон, планшет и лоток для файлов."""
    kind = name.partition(":")[2]
    u = rect.width() / 20
    p.save()
    p.translate(rect.topLeft())
    p.setPen(QPen(QColor(colour), 1.6 * u, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)

    def box(x, y, w, h, r):
        p.drawRoundedRect(QRectF(x * u, y * u, w * u, h * u), r * u, r * u)

    def line(x, y, x2, y2):
        p.drawLine(QPointF(x * u, y * u), QPointF(x2 * u, y2 * u))

    if kind == "computer":
        box(2, 3, 16, 11, 2.5)
        line(10, 14, 10, 17)
        line(6.5, 17.5, 13.5, 17.5)
    elif kind == "phone":
        box(5.5, 1.5, 9, 17, 2.8)
        line(8.5, 15.5, 11.5, 15.5)
    elif kind == "tablet":
        box(3.5, 2, 13, 16, 2.8)
        line(8.5, 15, 11.5, 15)
    else:  # файл падает в лоток
        line(10, 2.5, 10, 11)
        line(6.5, 8, 10, 11.5)
        line(13.5, 8, 10, 11.5)
        line(3, 13, 3, 17)
        line(3, 17, 17, 17)
        line(17, 17, 17, 13)
    p.restore()


for _kind in ("computer", "phone", "tablet", "drop"):
    voiceparts.EXTRA.setdefault("br:" + _kind, _device_sign)
KINDS = {"photo": "#E0803A", "video": "#7B5CFF", "audio": "#2FA58F", "pdf": "#D9534F",
         "other": "#8A8178"}
EXT = {"photo": (".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif", ".avif", ".tif",
                 ".tiff", ".bmp"),
       "video": (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"),
       "audio": (".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus", ".aac"),
       "pdf": (".pdf",)}
ACTIONS = (("photo", "Фоторедактор"), ("cutout", "Удалить фон"), ("video", "Видеоредактор"),
           ("audio", "Обрезать звук"), ("voice", "Удалить голос"),
           ("convert", "Конвертер"),
           ("compress", "Сжать"))
WORDS = {"wait": ("Наведи камеру", "Или открой адрес в браузере другого компьютера. Сеть должна быть одна"),
         "on": ("{phone} на связи", "Забирай файлы там или кидай сюда свои"),
         "down": ("Улетает получателю", "Скачивается напрямую, без интернета и без сжатия"),
         "up": ("Летит сюда", "Не закрывай окно, пока идёт передача"),
         "got": ("Прилетело", "Куда отправить?"),
         "dead": ("Код сгорел", "Он живёт 10 минут без действий"),
         "none": ("Нет сети", "Подключи компьютер к Wi-Fi или кабелю и попробуй снова")}


def kind_of(name):
    ext = os.path.splitext(name)[1].lower()
    return next((kind for kind, group in EXT.items() if ext in group), "other")


def weight(size):
    for unit, step in (("ГБ", 1024 ** 3), ("МБ", 1024 ** 2), ("КБ", 1024)):
        if size >= step:
            return f"{size / step:.1f} {unit}".replace(".", ",")
    return f"{size} Б"


def ease(t):
    return 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2


ALLOW = "Не открывается? Разрешить доступ"

REVEAL = 1.2  # секунд на появление кода
HOLD = 1.4    # столько поток виден даже у крошечного файла


def spring(t):
    """0→1 с лёгким перелётом."""
    t = min(max(t, 0.0), 1.0) - 1
    return 1 + t * t * (2.7 * t + 1.7)


def eye_colour():
    """Глаза кода — в цвет программы; слишком светлый притемняем, иначе камера их не увидит."""
    tone = QColor(T["ac"])
    while 0.299 * tone.red() + 0.587 * tone.green() + 0.114 * tone.blue() > 140:
        tone = tone.darker(112)
    return tone


def draw_code(p, matrix, cell, born=1.0):
    """Мягкий QR: соседние точки сливаются в капли, три «глаза» — скруглённые."""
    count = len(matrix)
    eyes = ((0, 0), (count - 7, 0), (0, count - 7))
    ink = QColor("#1B1715")

    def dark(col, row):
        return (0 <= col < count and 0 <= row < count and matrix[row][col]
                and not any(x <= col < x + 7 and y <= row < y + 7 for x, y in eyes))

    shape = QPainterPath()
    shape.setFillRule(Qt.WindingFill)
    thick = cell * .86
    gap = (cell - thick) / 2
    middle = (count - 1) / 2

    def grown(col, row):  # точки всплывают волной от середины
        far = math.hypot(col - middle, row - middle) / (middle * 1.42)
        return min(max((born - .12 - far * .5) / .38, 0.0), 1.0)

    for row in range(count):
        for col in range(count):
            if not dark(col, row):
                continue
            x, y = col * cell + gap, row * cell + gap
            here = grown(col, row)
            if here <= 0:
                continue
            size = thick * spring(here)
            shift = (thick - size) / 2
            shape.addRoundedRect(QRectF(x + shift, y + shift, size, size), size / 2, size / 2)
            if here < 1:
                continue
            if dark(col + 1, row) and grown(col + 1, row) >= 1:  # перемычки к соседям
                shape.addRect(QRectF(x + thick / 2, y, cell, thick))
            if dark(col, row + 1) and grown(col, row + 1) >= 1:
                shape.addRect(QRectF(x, y + thick / 2, thick, cell))
    p.fillPath(shape, ink)
    for n, (col, row) in enumerate(eyes):
        at = QRectF(col * cell, row * cell, 7 * cell, 7 * cell)
        pop = spring((born - n * .1) / .45)
        if pop <= 0:
            continue
        p.save()
        p.translate(at.center())
        p.scale(pop, pop)
        p.translate(-at.center())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, cell))
        p.drawRoundedRect(at.adjusted(cell / 2, cell / 2, -cell / 2, -cell / 2),
                          2 * cell, 2 * cell)
        p.setPen(Qt.NoPen)
        p.setBrush(eye_colour())
        p.drawRoundedRect(at.adjusted(2 * cell, 2 * cell, -2 * cell, -2 * cell), cell, cell)
        p.restore()


def code_picture(matrix, side, ratio):
    """Готовый код картинкой: сотни капель не перерисовываются на каждом кадре."""
    cell = side / (len(matrix) + 6)
    wide = math.ceil(len(matrix) * cell * ratio)
    picture = QPixmap(wide, wide)
    picture.setDevicePixelRatio(ratio)
    picture.fill(Qt.transparent)
    p = QPainter(picture)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    draw_code(p, matrix, cell)
    p.end()
    return picture


class Cross(QAbstractButton):
    """Крестик у файла: убрать из списка."""

    def __init__(self, parent):
        super().__init__(parent)
        self.key = ""
        self.setFixedSize(22, 22)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip("Убрать из списка, файл останется")
        self.setAccessibleName("Убрать из списка")

    def paintEvent(self, _):
        p = painter(self)
        if self.underMouse() or self.hasFocus():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawEllipse(self.rect())
        p.setPen(QPen(QColor(T["mu"]), 1.5, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(8, 8, 14, 14)
        p.drawLine(14, 8, 8, 14)


class BridgePage(QWidget):
    closed = Signal()
    send = Signal(list, str)  # полученные файлы и куда их отнести
    reveal = Signal(str)
    opened = Signal(str)   # двойной щелчок по полученному файлу: открыть его
    status = Signal(int)   # для значка: 0 моста нет, 1 ждёт телефон, 2 телефон на связи
    arrived = Signal(str)  # файл прилетел, пока страница свёрнута

    def __init__(self, parent):
        super().__init__(parent)
        self.hub, self.matrix = None, []
        self.ips, self.ip_at = [], 0
        self.shape, self.state = {}, "none"
        self.clock = 0.0
        self.bridged = 0.0  # 0 — виден код, 1 — на его месте мост
        self.show_code = False
        self.moves = {}     # id файла → доля пути на сторону телефона
        self.flows = {}     # id файла → поток клеток между сторонами
        self.landed = {}    # id файла → когда долетел (для вспышки)
        self.born = {}      # id полученного → доля прилёта
        self.crosses = []
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMouseTracking(True)   # рука над полученным файлом: его можно открыть двойным щелчком
        self.close_btn = HomeBack("Назад: мост продолжит работать")  # та же «←», что на всех страницах
        self.close_btn.clicked.connect(lambda _=False: self.tuck())
        self.close_btn.setAccessibleName("Назад")
        self.end_btn = button("Отключить", "unplug", self.shut)
        self.end_btn.setToolTip("Разорвать мост: код перестанет работать")
        self.add_btn = button("+ Файлы", "go", self.browse)
        self.code_btn = button("Показать код", "unplug", self.flip_code)
        self.net_btn = button("Другой адрес", "chip", self.next_address)
        self.net_btn.setToolTip("Если страница не открывается: у компьютера несколько сетей")
        self.allow_btn = button(ALLOW, "chip", self.allow_access)
        self.allow_btn.setToolTip("Пустая страница на другом устройстве: Windows не впускает его. "
                                  "Появится запрос прав, нажми «Да»")
        self.can_allow = sys.platform == "win32"
        self.new_btn = button("Новый код", "go", self.restart)
        self.copy_btn = button("", "chip", self.copy_address)
        self.copy_btn.setToolTip("Вставь в браузер другого компьютера в той же сети")
        self.folder_btn = button("Папка", "soft", self.open_folder)
        self.chips = {key: button(title, "soft", lambda key=key: self.forward(key))
                      for key, title in ACTIONS}
        for item in (self.close_btn, self.add_btn, self.code_btn, self.net_btn, self.new_btn,
                     self.allow_btn, self.folder_btn, self.end_btn, self.copy_btn,
                     *self.chips.values()):
            item.setParent(self)
            item.setCursor(Qt.PointingHandCursor)
            tall = 40 if item in (self.add_btn, self.end_btn, self.new_btn, self.code_btn,
                                  self.copy_btn) else 32
            # высоту задаём стилем: общий стиль кнопок перебивает setFixedHeight
            item.setStyleSheet(f"QPushButton {{ border-radius: {tall // 2 - 2}px; min-height: {tall - 2}px; "
                               f"max-height: {tall - 2}px; padding: 0 14px; }}")
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        # страница закрывает всё окно: то, что под ней, не перерисовывается на каждом кадре
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.hide()

    # --- жизнь моста ---
    counted = frozenset()
    copied = False
    lamp = 0
    picture = (None, None)  # (ключ, готовый код)
    last_tick = 0.0
    shown_at = 0.0
    # перетаскивание: сколько файлов несут (0 — никто), насколько проявлена подсказка
    carried, hover, drop_time = 0, 0.0, -9.0
    pointer = drop_point = QPointF()

    def drag_enter(self, count, point):
        if self.state not in ("none", "dead"):
            self.carried, self.pointer = count, QPointF(point)

    def drag_move(self, point):
        self.pointer = QPointF(point)

    def drag_leave(self):
        self.carried = 0

    def dropped(self, point):
        if self.carried:
            self.drop_time, self.drop_point = time.monotonic(), QPointF(point)
        self.carried = 0

    def start(self, folder, paths=()):
        self.counted = set(self.counted)
        self.folder = folder
        if not self.hub or self.hub.closed.is_set() or self.hub.left() <= 0:
            self.ips = self.find_addresses()
            self.ip_at = 0
            self.launch(paths)
            if self.hub and self.needs_access():  # даём коду появиться и спрашиваем права
                QTimer.singleShot(1300, self.ask_access)
        elif paths:
            self.hub.add(paths)
        self.show()
        self.setFocus()
        self.timer.start(16)
        self.tick()

    def find_addresses(self):
        return bridge.addresses()

    def launch(self, paths=()):
        self.stop()
        self.moves, self.born = {}, {}
        self.flows, self.landed = {}, {}
        self.carried, self.hover = 0, 0.0
        self.bridged, self.show_code = 0.0, False
        if not self.ips:
            return
        try:
            import segno
            self.hub = bridge.Hub(self.folder, self.ips[self.ip_at])
            code = segno.make(self.hub.url, error="m", micro=False)
            self.matrix = [[bool(v) for v in row] for row in code.matrix]
            self.shown_at = time.monotonic()
        except (OSError, ImportError):
            self.stop()
            return
        self.hub.add(paths)

    def kept(self):
        return [item["path"] for item in self.hub.snapshot()["shared"]] if self.hub else []

    def restart(self):
        paths = self.kept()
        self.ips = self.find_addresses()
        self.ip_at = 0
        self.launch(paths)
        self.tick()

    def needs_access(self):
        """В установленной программе под Windows доступ просим, пока его не дали."""
        settings = getattr(self.parentWidget(), "settings", None)
        return bool(self.can_allow and getattr(sys, "frozen", False)
                    and settings is not None and settings.get("firewall") != sys.executable)

    def ask_access(self):
        if self.hub and not self.isHidden() and self.needs_access():
            self.allow_access()

    def allow_access(self):
        ok = bridge.allow_in_firewall()
        keep = getattr(self.parentWidget(), "set_option", None)
        if ok and keep:
            keep("firewall", sys.executable)
        self.allow_btn.setText("Готово: обнови страницу там" if ok else ALLOW)
        if ok and self.hub:
            self.hub.touch()
        self.arrange()

    def copy_address(self):
        if self.hub:
            QGuiApplication.clipboard().setText(self.hub.url)
            self.copied = True
            self.arrange()
            QTimer.singleShot(1600, lambda: (setattr(self, "copied", False), self.arrange()))

    def next_address(self):
        paths = self.kept()
        self.ip_at = (self.ip_at + 1) % max(len(self.ips), 1)
        self.launch(paths)
        self.tick()

    def stop(self):
        if self.hub:
            self.hub.close()
            self.hub = None

    def tuck(self):
        """Убрать страницу с экрана; мост, код и файлы остаются."""
        if self.isHidden():
            return
        self.carried = 0
        self.hide()
        if self.hub:
            self.timer.start(250)  # следим за телефоном без лишних кадров
        else:
            self.timer.stop()
        self.closed.emit()

    def shut(self):
        """Разорвать мост совсем."""
        shown = not self.isHidden()
        self.timer.stop()
        self.stop()
        self.hide()
        self.light(0)
        if shown:
            self.closed.emit()

    def light(self, value):
        if value != self.lamp:
            self.lamp = value
            self.status.emit(value)

    def add(self, paths):
        if self.hub:
            self.hub.add(paths)
            self.tick()

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Что отправить через «Мост»",
                                                self.folder)
        if paths:
            self.add(paths)

    def flip_code(self):
        self.show_code = not self.show_code
        self.tick()

    def received(self):
        return [i for i in self.shape.get("received", []) if i["done"] and os.path.isfile(i["path"])]

    def forward(self, where):
        paths = [item["path"] for item in self.received() if self.fits(where, item["name"])]
        if paths:
            self.send.emit(paths, where)

    @staticmethod
    def fits(where, name):
        kind, ext = kind_of(name), os.path.splitext(name)[1].lower()
        if where in ("photo", "cutout"):
            return kind == "photo"
        if where == "voice":
            return kind in ("audio", "video")
        if where == "viewpdf":
            return ext == ".pdf"
        if where in ("video", "audio"):
            return kind == where
        if where == "convert":
            return kind in ("photo", "video", "audio")
        return kind != "other" and ext != ".gif"

    def file_at(self, point):
        """Полученный и уже скачанный файл под курсором (карточка слева) или None."""
        if self.state in ("none", "dead") or self.show_code:
            return None
        for item, rect, incoming in self.rows(False)[0]:
            if incoming and item.get("done") and rect.contains(point) and os.path.isfile(item["path"]):
                return item
        return None

    def mouseDoubleClickEvent(self, event):
        item = self.file_at(event.position())
        if item is None:
            return super().mouseDoubleClickEvent(event)
        event.accept()
        self.opened.emit(item["path"])

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.PointingHandCursor if self.file_at(event.position()) else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def open_folder(self):
        done = self.received()
        if done:
            self.reveal.emit(done[-1]["path"])

    # --- каждый кадр ---
    def tick(self):
        now = time.monotonic()
        step = min(now - self.last_tick, .08)  # ход анимаций по часам, а не по числу кадров
        self.last_tick = now
        self.clock += step
        dead = self.hub and (self.hub.closed.is_set() or self.hub.left() <= 0)
        if dead:
            self.hub.close()
        if self.hub:
            self.shape = self.hub.snapshot()
        else:
            self.shape = {}
        shared, got = self.shape.get("shared", []), self.shape.get("received", [])
        moving = any(i["active"] for i in shared)
        coming = any(not i["done"] and not i["failed"] for i in got)
        if not self.hub:
            self.state = "none"
        elif dead:
            self.state = "dead"
        elif coming:
            self.state = "up"
        elif moving:
            self.state = "down"
        elif any(i["done"] for i in got):
            self.state = "got"
        elif self.shape["online"] or any(i["done"] for i in shared):
            self.state = "on"
        else:
            self.state = "wait"
        self.light(0 if not self.hub or dead else 2 if self.shape["online"] else 1)
        if dead and self.isHidden():
            self.timer.stop()
        connected = self.state in ("on", "down", "up", "got") and not self.show_code
        self.bridged = min(1.0, max(0.0, self.bridged + (step if connected else -step) / .7))
        for event, items in (("phone.sent", shared), ("phone.received", got)):
            for item in items:
                if item["done"] and item["id"] not in self.counted:
                    self.counted.add(item["id"])
                    stats.track(event)
                    now = time.monotonic()
                    if event == "phone.received" and self.isHidden():
                        self.arrived.emit(item["name"])
                    flow = self.flows.setdefault(item["id"], {
                        "up": event == "phone.received", "name": item["name"],
                        "strength": 0.0, "until": now + HOLD})  # быстрый файл тоже виден
                    flow["until"] = max(flow["until"], now + .15)
        for item in shared:
            if item["done"] and not item["active"]:
                self.moves[item["id"]] = min(1.0, self.moves.get(item["id"], 0.0) + step / .8)
        for item in got:
            self.born[item["id"]] = min(1.0, self.born.get(item["id"], 0.0) + step / .6)
        self.stream(shared, got, step)
        self.hover = min(1.0, max(0.0, self.hover + (step if self.carried else -step) * 5))
        self.arrange()
        self.update()

    def stream(self, shared, got, step):
        """Какие потоки клеток сейчас видны и насколько они разгорелись."""
        now = time.monotonic()
        busy = [(i, False) for i in shared if i["active"]]
        busy += [(i, True) for i in got if not i["done"] and not i["failed"]]
        live = set()
        for item, up in busy:
            live.add(item["id"])
            self.flows.setdefault(item["id"], {"up": up, "name": item["name"],
                                               "strength": 0.0, "until": now + HOLD})
        for key, flow in list(self.flows.items()):
            on = key in live or now < flow["until"]
            flow["strength"] = min(1.0, max(0.0, flow["strength"] + (step if on else -step) * 3))
            if not on and flow["strength"] <= 0:
                del self.flows[key]
                self.landed[key] = now

    # --- геометрия ---
    def content(self):
        """Левый край и ширина содержимого: на большом экране не шире WIDEST, по центру."""
        wide = min(self.width() - 2 * EDGE, WIDEST)
        return (self.width() - wide) / 2, wide

    def column_width(self):
        return int(max(188, min(420, self.content()[1] * .27)))

    def shelf(self):
        """Полка внизу во всю ширину содержимого: файлы слева, адрес в центре, код и выход справа."""
        left, wide = self.content()
        return QRectF(left, self.height() - 20 - SHELF, wide, SHELF)

    def column(self, right):
        wide = self.column_width()
        left, full = self.content()
        x = left + full - wide if right else left
        top = TOP + 22
        return QRectF(x, top, wide, self.shelf().top() - 16 - top)

    def send_lines(self):
        """«Открыть в…» в карточке «Компьютер»: кнопки по ширине карточки, каждая по своему тексту."""
        shown = [b for b in (*self.chips.values(), self.folder_btn) if not b.isHidden()] \
            if not self.chips_hidden else []
        room = self.column(False).width() - 20
        lines, line, used = [], [], 0
        for item in shown:
            item.setMinimumWidth(0)
            item.setMaximumWidth(16777215)
            item.adjustSize()
            if item.width() > room:
                item.setFixedWidth(int(room))
            if line and used + 6 + item.width() > room:
                lines.append(line)
                line, used = [], 0
            used += item.width() + (6 if line else 0)
            line.append(item)
        if line:
            lines.append(line)
        return lines

    def send_height(self):
        lines = self.send_lines()
        return 28 + 38 * len(lines) if lines else 0

    def middle(self):
        left, right = self.column(False), self.column(True)
        return QRectF(left.right() + 14, left.top(), right.left() - left.right() - 28,
                      left.height())

    def rows(self, right):
        """Карточки на стороне: (файл, прямоугольник, полученный ли), плюс сколько не влезло."""
        shared, got = self.shape.get("shared", []), self.shape.get("received", [])
        if right:
            items = [(i, False) for i in shared if self.moves.get(i["id"], 0) >= 1]
        else:
            items = [(i, True) for i in got if not i["failed"]][::-1]
            items += [(i, False) for i in shared if self.moves.get(i["id"], 0) < 1]
        area = self.column(right).adjusted(10, HEADROOM, -10, -10)
        room = max(int((area.height() - (self.send_height() if not right else 0)) // ROW), 1)
        hidden = max(len(items) - room, 0)
        if hidden:
            room -= 1
            hidden += 1
        placed = [(item, QRectF(area.x(), area.y() + n * ROW, area.width(), ROW - 8), incoming)
                  for n, (item, incoming) in enumerate(items[:room])]
        return placed, hidden

    chips_hidden = False
    centre = None   # (адрес, подпись) на полке: где рисовать

    def arrange(self):
        w = self.width()
        alive = self.state not in ("none", "dead")
        shelf = self.shelf()
        mid_y = shelf.center().y()
        waiting = alive and self.state == "wait" and bool(self.ips)
        self.copy_btn.setVisible(waiting)
        if waiting:  # адрес на полке сам и есть кнопка копирования
            self.copy_btn.setText("Адрес скопирован" if self.copied
                                  else f"●  {self.ips[self.ip_at]} · копировать")
            self.copy_btn.adjustSize()
        done = self.received()
        shown = [self.chips[key] for key, _ in ACTIONS
                 if any(self.fits(key, i["name"]) for i in done)]
        for item in self.chips.values():
            item.setVisible(alive and item in shown)
        self.folder_btn.setVisible(alive and bool(done))
        # полка: слева «+ Файлы» и «Папка», справа «Код» и «Отключить»
        self.add_btn.setVisible(alive and self.hover < .3)
        self.code_btn.setVisible(alive and self.state != "wait")
        self.code_btn.setText("Спрятать код" if self.show_code else "Показать код")
        self.end_btn.setVisible(alive)
        x = shelf.left() + 8
        for item in (self.add_btn,):
            item.adjustSize()
            item.move(int(x), int(mid_y - item.height() / 2))
            if not item.isHidden():
                x += item.width() + 8
        left_end = x
        x = shelf.right() - 8
        for item in (self.end_btn, self.code_btn):
            item.adjustSize()
            if not item.isHidden():
                x -= item.width()
                item.move(int(x), int(mid_y - item.height() / 2))
                x -= 8
        right_start = x
        # в центре адрес и срок кода; не влезает подпись — убираем её, адрес не трогаем
        self.centre = None
        if alive and self.ips:
            metrics = QFontMetricsF(font(12, False))
            address = f"●  {self.ips[self.ip_at]}"
            seconds = int(self.hub.left()) if self.hub else 0
            hint = ("мост открыт, пока работает программа" if self.hub and self.hub.phone
                    else f"код сгорит через {seconds // 60}:{seconds % 60:02}")
            first = self.copy_btn.width() if waiting else metrics.horizontalAdvance(address) + 28
            second = metrics.horizontalAdvance(hint) + 4
            free = right_start - left_end - 16
            if first + 12 + second > free:
                hint, second = "", 0
            total = first + (12 + second if hint else 0)
            start = max(left_end + 8, min(shelf.center().x() - total / 2, right_start - 8 - total))
            spot = QRectF(start, mid_y - 20, first, 40)
            self.centre = (spot, address, QRectF(spot.right() + 12, mid_y - 12, second, 24), hint)
            if waiting:
                self.copy_btn.move(int(spot.x()), int(mid_y - self.copy_btn.height() / 2))
        self.new_btn.setVisible(not alive)
        self.new_btn.setText("Новый код" if self.state == "dead" else "Попробовать снова")
        self.new_btn.adjustSize()
        middle = self.middle()
        self.new_btn.move(int((w - self.new_btn.width()) / 2), int(middle.center().y()))
        # «Другой адрес» и права Windows нужны, только пока ждём: под кодом, как раньше
        self.net_btn.setVisible(alive and self.state == "wait" and len(self.ips) > 1)
        self.net_btn.adjustSize()
        self.allow_btn.setVisible(alive and self.state == "wait" and self.can_allow)
        self.allow_btn.adjustSize()
        row = [b for b in (self.allow_btn, self.net_btn) if not b.isHidden()]
        x = middle.center().x() - (sum(b.width() for b in row) + 8 * (len(row) - 1)) / 2
        for item in row:
            item.move(int(x), int(middle.bottom() - item.height() - 12))
            x += item.width() + 8
        # «Открыть в…» внизу карточки «Компьютер»
        lines = self.send_lines()
        left = self.column(False)
        y = left.bottom() - 10 - 38 * len(lines) + 4
        for line in lines:
            x = left.x() + 10
            for item in line:
                item.move(int(x), int(y))
                x += item.width() + 6
            y += 38
        rows = [r for r in self.rows(False)[0] if not r[2]] if alive else []
        while len(self.crosses) < len(rows):
            cross = Cross(self)
            cross.clicked.connect(lambda _=False, c=cross: self.drop_file(c.key))
            self.crosses.append(cross)
        for n, cross in enumerate(self.crosses):
            show = n < len(rows) and not rows[n][0]["active"] and rows[n][0]["id"] not in self.moves
            cross.setVisible(show)
            if show:
                item, rect, _ = rows[n]
                cross.key = item["id"]
                cross.move(int(rect.right() - 28), int(rect.center().y() - 11))

    def drop_file(self, key):
        if self.hub:
            self.hub.remove(key)
            self.tick()

    def resizeEvent(self, _):
        self.arrange()

    # --- рисование ---
    def paintEvent(self, _):
        p = painter(self)
        radius = 0 if self.window().isMaximized() else WINDOW["radius"]
        p.setCompositionMode(QPainter.CompositionMode_Source)  # углы окна прозрачные
        p.fillRect(self.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.fillPath(window_shape(self.rect(), radius), QColor(T["bg"]))
        w = self.width()
        title, note = WORDS.get(self.state, WORDS["none"])
        title = title.format(phone=self.shape.get("phone") or "Устройство")
        if self.state == "got" and not self.received():
            note = ""
        p.setFont(display(25))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(60, 56, w - 120, 38), Qt.AlignCenter, title)
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(20, 98, w - 40, 22), Qt.AlignCenter, note)
        if self.state in ("none", "dead"):
            return
        device, browser = self.shape.get("device") or ("", "")
        kind = self.shape.get("kind", "phone") if device else "phone"
        for right in (False, True):
            area = self.column(right)
            flat(p, area, 26)
            if right and self.bridged > .5:  # мост наведён: сторона гостя в цвете программы
                p.setPen(QPen(QColor(T["ac"]), 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(area, 26, 26)
            name = (device or "Другое устройство") if right else "Компьютер"
            note = (("на связи" if self.shape.get("online") else "был здесь") if device
                    else "ждём подключения") if right else "этот, откуда отправляешь"
            p.drawImage(QRectF(area.x() + 10, area.y() + 9, 46, 46),
                        badge("br:" + (kind if right else "computer")))
            room = int(area.width() - 70)
            p.setFont(display(12))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(area.x() + 62, area.y() + 13, room, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(name, Qt.ElideRight, room))
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(area.x() + 62, area.y() + 33, room, 16), Qt.AlignLeft | Qt.AlignVCenter,
                       p.fontMetrics().elidedText(note, Qt.ElideRight, room))
        self.paint_bridge(p)
        flying = []
        left_rows, left_hidden = self.rows(False)
        right_rows, right_hidden = self.rows(True)
        if not right_rows:
            self.paint_device(p, self.column(True), device, browser)
        for item, rect, incoming in left_rows:
            move = self.moves.get(item["id"], 0.0)
            if not incoming and move > 0:  # улетает на сторону телефона по дуге
                k = ease(move)
                shift = self.column(True).x() - self.column(False).x()
                flying.append((item, rect.translated(shift * k, -math.sin(k * math.pi) * 46),
                               incoming))
                continue
            if incoming:
                born = ease(self.born.get(item["id"], 0.0))
                shift = self.column(True).x() - self.column(False).x()
                if born < 1:
                    flying.append((item, rect.translated(shift * (1 - born),
                                                         -math.sin(born * math.pi) * 46),
                                   incoming))
                    continue
            self.card(p, item, rect, incoming)
        for item, rect, incoming in right_rows:
            self.card(p, item, rect, incoming)
        for item, rect, incoming in flying:
            self.card(p, item, rect, incoming)
        if not self.show_code:
            self.paint_flows(p, left_rows + right_rows)
        self.paint_flashes(p, left_rows + right_rows)
        self.paint_drag(p, device)
        for right, hidden, rows in ((False, left_hidden, left_rows),
                                    (True, right_hidden, right_rows)):
            if hidden:
                area = self.column(right)
                p.setFont(font(12))
                p.setPen(QColor(T["mu"]))
                p.drawText(QRectF(area.x(), area.y() + HEADROOM + len(rows) * ROW, area.width(), 30),
                           Qt.AlignCenter, f"и ещё {hidden}")
        if not left_rows and self.hover < .3:
            self.paint_empty(p, self.column(False), "br:drop", "Брось сюда файлы",
                             "или нажми «+ Файлы»")
        self.paint_shelf(p)

    def paint_shelf(self, p):
        """Полка внизу и подпись «Открыть в…» над кнопками отправки в карточке «Компьютер»."""
        shelf = self.shelf()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(shelf, SHELF / 2, SHELF / 2)
        lines = self.send_lines()
        if lines:
            left = self.column(False)
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(left.x() + 14, left.bottom() - 10 - 38 * len(lines) - 20, left.width() - 28, 18),
                       Qt.AlignLeft | Qt.AlignVCenter, "Открыть в…")
        if not self.centre:
            return
        spot, address, under, hint = self.centre
        p.setFont(font(12, False))
        if self.copy_btn.isHidden():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(spot, 20, 20)
            p.setPen(QColor(T["fg"]))
            p.drawText(spot, Qt.AlignCenter, address)
        if hint:
            p.setPen(QColor(T["mu"]))
            p.drawText(under, Qt.AlignLeft | Qt.AlignVCenter, hint)

    def paint_bridge(self, p):
        middle = self.middle()
        k = ease(self.bridged)
        # на большом экране код крупнее: камере проще, середина не пустая
        side = min(middle.width() - 40, middle.height() - 100, max(300, min(460, self.height() * .32)))
        centre = QPointF(middle.center().x(), middle.top() + (middle.height() - 40) / 2)
        y = centre.y()
        if k > 0:
            a, b = self.column(False).right(), self.column(True).left()
            reach = (b - a) / 2 * k
            p.setPen(QPen(QColor(T["line"]), 2))
            p.drawLine(QPointF(centre.x() - reach, y), QPointF(centre.x() + reach, y))
        if k >= 1 or not self.matrix:
            return
        p.save()
        p.setOpacity(1 - k)
        flat(p, middle, 26)
        p.restore()
        p.save()
        born = min(1.0, (time.monotonic() - self.shown_at) / REVEAL)
        p.setOpacity((1 - k) * min(1.0, born * 4))
        size = side * (1 - .65 * k) * (.72 + .28 * spring(min(1.0, born * 2)))
        box = QRectF(centre.x() - size / 2, y - size / 2, size, size)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFDF9"))  # код всегда тёмный на светлом: так его читает камера
        p.drawRoundedRect(box, 18, 18)
        count = len(self.matrix)
        cell = size / (count + 6)
        p.translate(box.x() + 3 * cell, box.y() + 3 * cell)
        if born < 1:  # пока всплывает, рисуем по точкам
            draw_code(p, self.matrix, cell, born)
        else:
            ratio = self.devicePixelRatioF()
            key = (id(self.matrix), round(side, 1), ratio, T["ac"])
            if self.picture[0] != key:
                self.picture = (key, code_picture(self.matrix, side, ratio))
            ready = self.picture[1]
            wide = ready.width() / ratio * size / side
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(QRectF(0, 0, wide, wide), ready, QRectF(ready.rect()))
        p.restore()

    def paint_drag(self, p, device):
        """Пока несут файл: колонка компьютера зовёт его к себе, за курсором — кольца."""
        k = self.hover
        since = time.monotonic() - self.drop_time
        p.save()
        accent = QColor(T["ac"])

        def tone(alpha):
            ink = QColor(accent)
            ink.setAlphaF(min(max(alpha, 0.0), 1.0))
            return ink

        if k > .01:
            area = self.column(False)
            grow = 4 * (1 - (1 - k) ** 3)
            area = area.adjusted(-grow, -grow, grow, grow)
            back = QColor(T["bg"])
            back.setAlphaF(.94 * k)
            p.setPen(Qt.NoPen)
            p.setBrush(back)
            p.drawRoundedRect(area, 24, 24)
            pen = QPen(tone(k), 2, Qt.CustomDashLine, Qt.RoundCap)
            pen.setDashPattern([3, 4])
            pen.setDashOffset(-self.clock * 9)  # пунктир бежит по кругу
            p.setPen(pen)
            p.setBrush(tone(.08 * k))
            p.drawRoundedRect(area, 24, 24)
            centre = QPointF(area.center().x(), area.center().y() - 26)
            beat = (self.clock * .8) % 1
            p.setPen(QPen(tone((1 - beat) * .5 * k), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(centre, 30 + beat * 22, 30 + beat * 22)
            p.setPen(Qt.NoPen)
            p.setBrush(tone(k))
            p.drawEllipse(centre, 28, 28)
            dip = math.sin(self.clock * 5) * 3
            on = QColor(T["on"])
            on.setAlphaF(k)
            p.setPen(QPen(on, 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            tip = centre + QPointF(0, 10 + dip)
            p.drawLine(centre + QPointF(0, -11 + dip), tip)
            p.drawPolyline([tip + QPointF(-8, -8), tip, tip + QPointF(8, -8)])
            ink = QColor(T["fg"])
            ink.setAlphaF(k)
            p.setPen(ink)
            p.setFont(display(15))
            line = QRectF(area.x() + 8, centre.y() + 50, area.width() - 16, 24)
            p.drawText(line, Qt.AlignCenter, "Отпускай")
            soft = QColor(T["mu"])
            soft.setAlphaF(k)
            p.setPen(soft)
            p.setFont(font(11, False))
            many = f"{self.carried} шт. · " if self.carried > 1 else ""
            p.drawText(line.translated(0, 24), Qt.AlignCenter, p.fontMetrics().elidedText(
                f"{many}улетит на {device or 'другое устройство'}", Qt.ElideRight, int(line.width())))
            p.setBrush(Qt.NoBrush)
            for n in range(2):  # круги расходятся от курсора
                wave = (self.clock * .9 + n / 2) % 1
                p.setPen(QPen(tone((1 - wave) * .45 * k), 1.5))
                p.drawEllipse(self.pointer, 16 + wave * 34, 16 + wave * 34)
        if 0 <= since < .6:  # всплеск там, где отпустили
            t = since / .6
            far = 1 - (1 - t) ** 3
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tone(1 - t), 2.5 * (1 - t) + .5))
            p.drawEllipse(self.drop_point, 12 + far * 62, 12 + far * 62)
            p.setPen(Qt.NoPen)
            p.setBrush(tone(1 - t))
            for i in range(10):
                a = i / 10 * math.tau
                p.drawEllipse(self.drop_point + QPointF(math.cos(a), math.sin(a)) * (18 + far * 46),
                              3.5 * (1 - t), 3.5 * (1 - t))
        p.restore()

    def paint_flows(self, p, rows):
        """Клетки летят между файлом и телефоном, переворачиваясь и меняя цвет, как
        в конвертере и компрессоре."""
        places = {item["id"]: rect for item, rect, _ in rows}
        phone = self.column(True)
        shown = [(k, f) for k, f in self.flows.items() if f["strength"] > .02][-3:]
        p.save()
        p.setPen(Qt.NoPen)
        for number, (key, flow) in enumerate(shown):
            card = places.get(key)
            if card is None:
                card = QRectF(self.column(False).x() + 10, phone.center().y() - 30,
                              self.column_width() - 20, ROW - 8)
            strength = flow["strength"]
            first = QColor(KINDS[kind_of(flow["name"])])
            y = card.center().y()
            home = QPointF(card.right() - 6, y)
            away = QPointF(phone.x() + 8, phone.center().y() - 22)
            start, end = (away, home) if flow["up"] else (home, away)
            glow(p, start.x(), start.y(), 90, first, .14 * strength)
            glow(p, end.x(), end.y(), 90, "ac", .14 * strength)
            count = max(16, 40 // len(shown))
            for i in range(count):
                phase = self.clock * .55 + i / count + number * .31
                u, turn = frac(phase), math.floor(phase)

                def rnd(j, i=i, turn=turn, number=number):
                    return noise(i * 13 + turn * 7 + number * 29 + j)

                spread_a = 70 if flow["up"] else 34
                spread_b = 34 if flow["up"] else 70
                sx, sy = start.x() - rnd(1) * 8, start.y() + (rnd(2) - .5) * spread_a
                ex, ey = end.x() + rnd(3) * 8, end.y() + (rnd(4) - .5) * spread_b
                lift = (rnd(5) - .5) * 150 * strength
                for lag, alpha in ((.07, .16), (.035, .34), (0, 1.0)):
                    q = u - lag
                    if q < 0:
                        continue
                    e, arc = ease(q), math.sin(q * math.pi)
                    x = mix(sx, ex, e)
                    yy = mix(sy, ey, e) + arc * lift
                    size = (8 + arc * (6 + rnd(6) * 8)) * clamp((1 - q) * 9, .25, 1)
                    flip = math.cos(e * math.pi * 3)
                    tone = blend(first if i % 4 else "ac", "ac", smooth((q - .22) / .56))
                    tone.setAlphaF(clamp(alpha * min(1, q * 9) * strength))
                    tile(p, x, yy, size, tone, (rnd(7) - .5) * 2.4 * arc, max(.08, abs(flip)))
        p.restore()

    def paint_flashes(self, p, rows):
        """Вспышка вокруг файла, который долетел."""
        now = time.monotonic()
        for item, rect, _ in rows:
            since = now - self.landed.get(item["id"], -9)
            if not 0 <= since < .7:
                continue
            k = since / .7
            p.save()
            p.setBrush(Qt.NoBrush)
            ring = QColor(T["ac"])
            ring.setAlphaF(1 - k)
            p.setPen(QPen(ring, 2.5))
            p.drawRoundedRect(rect.adjusted(-k * 14, -k * 10, k * 14, k * 10),
                              14 + k * 10, 14 + k * 10)
            p.setPen(Qt.NoPen)
            p.setBrush(ring)
            for i in range(14):
                a = i / 14 * 7
                far = 20 + (1 - (1 - k) ** 3) * (50 + noise(i) * 40)
                dot = 7 * (1 - k)
                p.drawEllipse(QRectF(rect.center().x() + math.cos(a) * far * 1.7 - dot / 2,
                                     rect.center().y() + math.sin(a) * far * .7 - dot / 2,
                                     dot, dot))
            p.restore()

    def paint_device(self, p, area, device, browser):
        """Пока сторона гостя пуста: иллюстрация его устройства и что сейчас происходит."""
        kind = self.shape.get("kind", "phone") if device else "phone"
        self.paint_empty(p, area, "br:" + kind, "Готово к приёму" if device else "Наведи камеру",
                         browser if device else "на код посередине")

    def paint_empty(self, p, area, glyph, title, note):
        side = min(118.0, area.width() - 40, area.height() - 170)
        if side < 40:
            return
        middle = area.center().y() - 8
        p.drawImage(QRectF(area.center().x() - side / 2, middle - side * .78, side, side),
                    badge(glyph))
        p.setFont(display(12))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(area.x() + 8, middle + side * .3, area.width() - 16, 20), Qt.AlignCenter,
                   title)
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(area.x() + 8, middle + side * .3 + 22, area.width() - 16, 16),
                   Qt.AlignCenter, p.fontMetrics().elidedText(note, Qt.ElideRight,
                                                             int(area.width() - 16)))

    def card(self, p, item, rect, incoming):
        p.save()
        done = item["done"]
        total = item["size"] or 1
        share = min(1.0, item.get("got" if incoming else "sent", 0) / total)
        p.setBrush(QColor(T["soft"]))
        p.setPen(QPen(QColor(T["ok"] if done else T["line"]), 1.2))
        p.drawRoundedRect(rect, 14, 14)
        running = not done and (item.get("active") or incoming)
        if running and share > 0:  # карточка наполняется, по переднему краю бежит волна
            edge = QPainterPath()
            edge.addRoundedRect(rect, 14, 14)
            front = rect.x() + rect.width() * share
            wave = QPainterPath(QPointF(rect.x() - 2, rect.y()))
            for j in range(13):
                swing = math.sin(j * .7 + self.clock * 3.2) * 5
                wave.lineTo(front + swing, rect.y() + rect.height() * j / 12)
            wave.lineTo(rect.x() - 2, rect.bottom())
            wave.closeSubpath()
            fill = QColor(T["ac"])
            fill.setAlpha(62)
            p.fillPath(wave.intersected(edge), fill)
        kind = kind_of(item["name"])
        mark = QRectF(rect.x() + 8, rect.y() + 8, rect.height() - 16, rect.height() - 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(KINDS[kind]))
        p.drawRoundedRect(mark, 10, 10)
        p.setFont(display(8))
        p.setPen(QColor("#FFFFFF"))
        p.drawText(mark, Qt.AlignCenter, os.path.splitext(item["name"])[1][1:5].upper())
        x = mark.right() + 9
        wide = rect.right() - x - (10 if incoming else 30)
        p.setFont(font(12))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(x, rect.y() + 7, wide, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(item["name"], Qt.ElideMiddle, int(wide)))
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        note = f"{int(share * 100)}% из {weight(item['size'])}" if running else weight(item["size"])
        p.drawText(QRectF(x, rect.y() + 26, wide, 16), Qt.AlignLeft | Qt.AlignVCenter, note)
        p.restore()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.shut()
        else:
            super().keyPressEvent(event)


class PhoneButton(QAbstractButton):
    """Значок «Моста» рядом с кнопками окна."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(34, 34)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip("Мост: передать файлы по Wi-Fi")
        self.setAccessibleName("Мост")
        self.lamp = 0

    def set_lamp(self, value):
        self.lamp = value
        self.setToolTip(("Мост: передать файлы по Wi-Fi", "Мост открыт, ждёт устройство",
                         "Мост открыт: устройство на связи")[value])
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        lift = 1.0 if self.underMouse() or self.hasFocus() else 0.0
        if lift:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawEllipse(self.rect())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["fg"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawRoundedRect(QRectF(11.5, 8, 11, 18), 3.2, 3.2)
        p.drawLine(QPointF(15.5, 22.6), QPointF(18.5, 22.6))
        if self.lamp:  # лампочка: зелёная, когда телефон на связи
            p.setPen(QPen(QColor(T["bg"]), 1.5))
            p.setBrush(QColor("#2FC57E" if self.lamp == 2 else T["ac"]))
            p.drawEllipse(QPointF(24.5, 9), 4.2, 4.2)
