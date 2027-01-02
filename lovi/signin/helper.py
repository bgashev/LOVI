"""LOVI.exe --face-signin: его запускает модуль экрана блокировки (копию из Program Files, от системы).

Держит камеру, проверяет лицо тем же кодом, что Lovi Face ID, и пишет модулю строки:
F картинка плитки · S слова · NO слова (не узнал) · OK логин домен пароль. Всё в base64."""
import base64
import math
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

from . import store

SIDE = 192
FACE, TICK_AT, TICKS = 66, 75, 60        # радиус лица, где начинаются штрихи и сколько их
BACK, IDLE, GOOD, BAD = QColor(19, 28, 51), QColor("#ffffff"), QColor("#5fd497"), QColor("#ff7a70")
ENDING = 8                                # кадров финала по 50 мс: кольцо смыкается, рисуется знак
REASONS = {"nobody": "Не вижу лица", "lost": "Лицо пропало", "stranger": "Не узнаю тебя",
           "dark": "Слишком темно", "screen": "Похоже на снимок или экран", "flat": "Похоже на снимок",
           "jump": "Лицо сменилось", "slow": "Не дождался моргания", "wrong": "Не то движение"}
ASK = {"blink": "Моргни разок", "left": "Поверни голову влево", "right": "Поверни голову вправо",
       "mouth": "Открой рот", "straight": "Смотри прямо"}
HINTS = {"lost": "Не вижу лица", "far": "Придвинься ближе", "straight": "Смотри прямо в камеру",
         "open": "Теперь открой глаза"}


def tile(frame, state, turn, t=1.0):
    """Плитка «Кольцо»: лицо в круге, вокруг штрихи. Пока смотрит — бегут, узнал — смыкаются зелёным.

    turn — где сейчас голова бегущей волны (0…TICKS), t — секунд с тех пор, как стало done или failed."""
    image = QImage(SIDE, SIDE, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    over = state in ("done", "failed")
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    if state == "failed" and t < .5:
        p.translate(math.sin(t * 60) * 5 * (1 - t * 2), 0)
    middle = QPointF(SIDE / 2, SIDE / 2)
    circle = QPainterPath()
    circle.addEllipse(middle, FACE, FACE)
    p.save()
    p.setClipPath(circle)
    p.fillPath(circle, BACK)
    if frame is not None and not frame.isNull():
        side = min(frame.width(), frame.height())
        p.drawImage(QRectF(SIDE / 2 - FACE, SIDE / 2 - FACE, FACE * 2, FACE * 2), frame,
                    QRectF((frame.width() - side) / 2, (frame.height() - side) / 2, side, side))
    if over:
        p.setOpacity(.72 * min(1.0, t / .25))
        p.fillPath(circle, BACK)
    p.restore()
    colour = GOOD if state == "done" else BAD if state == "failed" else IDLE
    closed = min(1.0, t / .35)
    for i in range(TICKS):
        share = i / TICKS
        length, strength = 8.0, .28
        if state in ("find", "act"):
            wave = (1 - ((turn / TICKS - share) % 1)) ** 3
            length, strength = 7 + 7 * wave, .25 + .75 * wave
        elif over:
            length = 8 - 3 * max(0.0, min(1.0, (t - .35) * 4))
            strength = 1.0 if share <= closed else .25
        shade = QColor(colour)
        shade.setAlphaF(strength)
        p.save()
        p.translate(middle)
        p.rotate(share * 360)
        p.setPen(QPen(shade, 2.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, -TICK_AT), QPointF(0, -TICK_AT - length))
        p.restore()
    if over:
        k = min(1.0, t / .3)
        p.setPen(QPen(colour, 7.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        if state == "done":
            a, b_, c = QPointF(73, 98), QPointF(88, 113), QPointF(120, 81)
            first, second = min(1.0, k * 2), max(0.0, k * 2 - 1)
            mark = QPainterPath(a)
            mark.lineTo(a + (b_ - a) * first)
            if second:
                mark.lineTo(b_ + (c - b_) * second)
            p.strokePath(mark, p.pen())
        else:
            p.drawLine(QPointF(78, 78), QPointF(78 + 36 * k, 78 + 36 * k))
            p.drawLine(QPointF(114, 78), QPointF(114 - 36 * k, 78 + 36 * k))
    p.end()
    return image


def _write(row: str):
    """Прямо в трубу: у собранной программы без консоли sys.stdout может не быть."""
    data = (row + "\n").encode("ascii")
    if sys.platform != "win32":
        sys.stdout.write(row + "\n")
        sys.stdout.flush()
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.restype = wintypes.HANDLE
    kernel.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_char_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    handle, written = kernel.GetStdHandle(-11), wintypes.DWORD()
    while data:
        if not kernel.WriteFile(handle, data, len(data), ctypes.byref(written), None) or not written.value:
            raise OSError("pipe")
        data = data[written.value:]


def b64(value) -> str:
    return base64.b64encode(value.encode("utf-8") if isinstance(value, str) else value).decode("ascii")


class Watch:
    """Связывает камеру с трубой. eye и send можно подменить в тестах."""

    def __init__(self, record, eye, send, quit_):
        self.record, self.eye, self.send, self.quit = record, eye, send, quit_
        self.turn, self.words, self.over = 0, "", False
        eye.seen.connect(self.seen)
        eye.broke.connect(lambda words: self.refuse(words, count=False))
        self.clock = QTimer()
        self.clock.setInterval(66)
        self.clock.timeout.connect(self.picture)

    def start(self):
        left = store.paused()
        if left:
            return self.refuse(f"Подожди {left // 60 + 1} мин или войди паролем", count=False)
        self.clock.start()
        self.eye.verify(self.record["owner"], self.record.get("views") or [], bool(self.record.get("strict")))

    def say(self, words):
        if words != self.words:
            self.words = words
            self.send("S " + b64(words))

    def picture(self, state=None, t=1.0):
        self.turn = (self.turn + 2) % TICKS
        shot = self.eye.shot or {}
        state = state or (shot.get("check") or {}).get("stage", "find")
        image = tile(self.eye.preview, state, self.turn, t)
        self.send("F " + b64(bytes(image.constBits())[:SIDE * SIDE * 4]))

    def finale(self, state, then, n=1):
        """Доиграть «узнал» или «не узнал» и только потом отдать ответ модулю."""
        self.picture(state, n * .05)
        if n >= ENDING:
            return then()
        QTimer.singleShot(50, lambda: self.finale(state, then, n + 1))

    def seen(self, shot):
        check = shot.get("check")
        if not check or self.over:
            return
        if check["stage"] == "done":
            self.over = True
            self.clock.stop()
            store.count(False)
            self.finale("done", self.enter)
        elif check["stage"] == "failed":
            self.refuse(REASONS.get(check["reason"], "Не узнаю") + ". Пароль или PIN",
                        count=check["reason"] in ("stranger", "screen", "flat", "jump", "wrong"))
        elif check["hint"] in HINTS:
            self.say(HINTS[check["hint"]])
        else:
            self.say(ASK.get(check.get("action"), "Моргни разок") if check["stage"] == "act" else "LOVI смотрит…")

    def enter(self):
        domain, _, user = self.record["user"].rpartition("\\")
        self.send(f"OK {b64(user)} {b64(domain or '.')} {b64(self.record['password'])}")
        self.leave()

    def refuse(self, words, count=True):
        if self.over:
            return
        self.over = True
        self.clock.stop()
        if count:
            store.count(True)
        self.finale("failed", lambda: (self.send("NO " + b64(words)), self.leave()))

    def leave(self):
        self.eye.stop()
        QTimer.singleShot(150, self.quit)


def main() -> int:
    record = store.load()
    if not record:
        _write("NO " + b64("Вход по лицу не настроен: включи заново в LOVI"))
        return 1
    record["password"] = store.unpack(record["password"])["password"]
    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    from ..lock import camera

    host = type("Host", (), {"settings": {"visor": {"camera": record.get("camera", "")}}})()
    eye = camera.Eye(host)

    def send(row):
        try:
            _write(row)
        except OSError:
            app.quit()          # модуль ушёл: камеру отпускаем

    watch = Watch(record, eye, send, app.quit)
    QTimer.singleShot(0, watch.start)
    QTimer.singleShot(55000, app.quit)
    started = time.monotonic()
    app.exec()
    eye.stop()
    return 0 if time.monotonic() >= started else 1
