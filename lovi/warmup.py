"""Инструменты просыпаются заранее: их модули читаются с диска в фоне, пока человек осматривается.

Нажали раньше, чем успели: окно не стоит, а рой складывается в значок этого инструмента."""
import importlib
import os
import sys
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from . import pace
from .widgets import T
from . import journal

# сначала то, что читается дольше всего и открывается чаще
ORDER = ("scanner", "qr", "audio", "lphoto", "viewpdf", "analysis", "video", "record", "hotkey", "qwerty", "clicker", "visor", "locker", "widget", "dock",
         "vector", "webcam", "upscale", "disk", "timer", "touchpad", "dictate", "metro", "tuner")
BREATH = .12      # с: между модулями поток уступает окну
LEAST = 2.5       # с: заставку успевают рассмотреть
_gate = threading.Lock()
_asked = {}       # ключ → Event «прочитан»


def module_of(key):
    from .toolbox import FULL
    return "lovi." + FULL[key][0] if key in FULL else ""


def ready(key) -> bool:
    name = module_of(key)
    return not name or name in sys.modules and (key not in _asked or _asked[key].is_set())


def read(key):
    """Прочитать модуль инструмента; ошибку покажет сама страница, когда её откроют."""
    done = _asked.setdefault(key, threading.Event())
    if done.is_set():
        return
    with _gate:
        try:
            importlib.import_module(module_of(key))
        except Exception:
            journal.note()
    done.set()


def start():
    """Тихо прочитать всё по очереди. В проверках без экрана ничего не трогаем."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return None

    from PySide6.QtGui import QGuiApplication
    screen = QGuiApplication.primaryScreen()

    def paper():
        try:                                 # обои для Dock и под стекло виджетов: прочитать первыми, иначе первый показ с рывком
            from .widget import desk
            desk.PAPER.clear(screen)
            desk.PAPER.under(screen)
        except Exception:
            journal.note()

    def work():
        paper()
        from .bridge import NAMES
        NAMES.ask()                          # адрес для телефона: к открытию TouchPad и камеры он уже известен
        for key in ORDER:
            if not ready(key):
                read(key)
                time.sleep(BREATH)
    thread = threading.Thread(target=work, name="lovi-warmup", daemon=True)
    thread.start()
    return thread


def figure(draw, count, size=180):
    """Точки по контуру картинки, которую рисует draw(p, rect): (x, y) от -1 до 1."""
    import numpy as np
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    try:
        draw(p, QRectF(size * .08, size * .08, size * .84, size * .84))
    finally:
        p.end()
    bits = np.frombuffer(image.constBits(), np.uint8).reshape(size, image.bytesPerLine() // 4, 4)[:, :size].astype(int)
    edge = np.zeros((size, size), int)
    edge[1:-1, 1:-1] = (abs(bits[1:-1, 2:] - bits[1:-1, :-2]) + abs(bits[2:, 1:-1] - bits[:-2, 1:-1])).sum(axis=2)
    ys, xs = np.nonzero(edge > max(60, edge.max() * .3))
    if not len(xs):
        return []
    mixed = np.random.default_rng(3).permutation(len(xs))
    pick = mixed[np.arange(count) % len(xs)]
    return [(x / size * 2 - 1, y / size * 2 - 1) for x, y in zip(xs[pick].tolist(), ys[pick].tolist())]


def cut_sign(count):
    """Знак Cut на заставке: кадр, разрезанный наискось. Точки идут по самим линиям, а не по краям картинки."""
    import numpy as np
    path = QPainterPath()
    path.moveTo(13, 5)                       # левая половина кадра
    path.lineTo(5, 5)
    path.quadTo(3, 5, 3, 7)
    path.lineTo(3, 17)
    path.quadTo(3, 19, 5, 19)
    path.lineTo(9, 19)
    path.lineTo(13, 5)
    path.moveTo(17, 5)                       # правая
    path.lineTo(19, 5)
    path.quadTo(21, 5, 21, 7)
    path.lineTo(21, 17)
    path.quadTo(21, 19, 19, 19)
    path.lineTo(13, 19)
    path.lineTo(17, 5)
    path.moveTo(14.6, 3)                     # лезвие
    path.lineTo(9.6, 21)
    order = np.random.default_rng(3).permutation(count)
    spots = [path.pointAtPercent((i + .5) / count) for i in order.tolist()]
    return [((at.x() - 12) / 10, (at.y() - 12) / 10) for at in spots]


class Waking(QWidget):
    """Экран ожидания: рой собирается в значок инструмента, под ним его имя."""
    COUNT = 700

    def __init__(self, parent, key, name, then):
        super().__init__(parent)
        from .home import draw_thing
        from .llm import swarm
        self.key, self.name, self.then, self.born = key, name, then, time.monotonic()
        self.setAccessibleName(f"Открываю: {name}")
        try:
            spots = cut_sign(self.COUNT) if key == "editor" else figure(lambda p, box: self.thing(p, box, draw_thing), self.COUNT)
        except KeyError:     # у инструмента нет рисунка: остаётся сфера
            spots = []
        self.form = f"tool:{key}"
        if spots:
            swarm.SHAPES[self.form] = lambda i, n, t: (spots[i % len(spots)][0] * 1.05,
                                                       spots[i % len(spots)][1] * 1.05, .3)
        self.cloud, self.halo = swarm.Cloud(self.COUNT), swarm.paint_halo
        self.known = bool(spots)
        threading.Thread(target=read, args=(key,), daemon=True).start()
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)
        self.clock.start()
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()

    def thing(self, p, box, draw):
        p.save()
        p.translate(box.center())
        half = box.width() / 2
        draw(p, {"lphoto": "photo"}.get(self.key, self.key), QRectF(-half, -half, 2 * half, 2 * half))
        p.restore()

    def step(self):
        passed = time.monotonic() - self.born
        if passed > .12 and self.known:
            self.cloud.sign = self.form
        self.cloud.advance("idle")
        if passed > LEAST and _asked[self.key].is_set():
            self.clock.stop()
            return self.then()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(T["bg"]))
        passed = time.monotonic() - self.born
        p.setOpacity(min(1.0, passed / .25))
        centre = QPointF(self.width() / 2, self.height() / 2 - 22)
        self.halo(p, centre, 122)
        self.cloud.paint(p, centre, 84, .95)
        from .studio import text
        p.setOpacity(min(1.0, max(0.0, (passed - .15) / .3)))
        text(p, QRectF(0, centre.y() + 118, self.width(), 30), self.name, 17, T["fg"], 700, True)
