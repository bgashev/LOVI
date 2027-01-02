"""LOVI.exe --face-signin: его запускает модуль экрана блокировки (копию из Program Files, от системы).

Держит камеру, проверяет лицо тем же кодом, что Lovi Face ID, и пишет модулю строки:
F картинка плитки · S слова · NO слова (не узнал) · OK логин домен пароль. Всё в base64."""
import base64
import sys
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen

from . import store

SIDE = 192
BACK, ACCENT, GOOD, BAD = QColor(22, 20, 18), QColor("#9194ff"), QColor("#5fd38d"), QColor("#ff8a70")
REASONS = {"nobody": "Не вижу лица", "lost": "Лицо пропало", "stranger": "Не узнаю тебя",
           "dark": "Слишком темно", "screen": "Похоже на снимок или экран", "flat": "Похоже на снимок",
           "jump": "Лицо сменилось", "slow": "Не дождался моргания", "wrong": "Не то движение"}
ASK = {"blink": "Моргни разок", "left": "Поверни голову влево", "right": "Поверни голову вправо",
       "mouth": "Открой рот", "straight": "Смотри прямо"}
HINTS = {"lost": "Не вижу лица", "far": "Придвинься ближе", "straight": "Смотри прямо в камеру",
         "open": "Теперь открой глаза"}


def tile(frame, state, turn):
    """Круглая плитка: кадр и кольцо из делений, как у Lovi Face ID."""
    image = QImage(SIDE, SIDE, QImage.Format_ARGB32)
    image.fill(BACK)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    middle = QPointF(SIDE / 2, SIDE / 2)
    circle = QPainterPath()
    circle.addEllipse(middle, 74, 74)
    p.save()
    p.setClipPath(circle)
    p.fillPath(circle, QColor(45, 43, 41))
    if frame is not None and not frame.isNull():
        side = min(frame.width(), frame.height())
        p.drawImage(QRectF(SIDE / 2 - 74, SIDE / 2 - 74, 148, 148), frame,
                    QRectF((frame.width() - side) / 2, (frame.height() - side) / 2, side, side))
    p.restore()
    colour = GOOD if state == "done" else BAD if state == "failed" else ACCENT
    for i in range(48):
        p.save()
        p.translate(middle)
        p.rotate(i * 7.5)
        shade = QColor(colour)
        if state in ("find", "act"):
            shade.setAlphaF(.25 + .75 * max(0.0, 1 - ((i - turn) % 48) / 18))
        p.setPen(QPen(shade, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(0, -82), QPointF(0, -92))
        p.restore()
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

    def picture(self, state=None):
        self.turn = (self.turn + 2) % 48
        shot = self.eye.shot or {}
        state = state or (shot.get("check") or {}).get("stage", "find")
        image = tile(self.eye.preview, state, self.turn)
        self.send("F " + b64(bytes(image.constBits())[:SIDE * SIDE * 4]))

    def seen(self, shot):
        check = shot.get("check")
        if not check or self.over:
            return
        if check["stage"] == "done":
            self.over = True
            self.clock.stop()
            self.picture("done")
            store.count(False)
            domain, _, user = self.record["user"].rpartition("\\")
            self.send(f"OK {b64(user)} {b64(domain or '.')} {b64(self.record['password'])}")
            self.leave()
        elif check["stage"] == "failed":
            self.refuse(REASONS.get(check["reason"], "Не узнаю") + ". Пароль или PIN",
                        count=check["reason"] in ("stranger", "screen", "flat", "jump", "wrong"))
        elif check["hint"] in HINTS:
            self.say(HINTS[check["hint"]])
        else:
            self.say(ASK.get(check.get("action"), "Моргни разок") if check["stage"] == "act" else "LOVI смотрит…")

    def refuse(self, words, count=True):
        if self.over:
            return
        self.over = True
        self.clock.stop()
        self.picture("failed")
        if count:
            store.count(True)
        self.send("NO " + b64(words))
        self.leave()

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
