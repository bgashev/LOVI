"""Visor на ходу: камера → рука → жесты → мышь.

Кадры берёт Qt в главном потоке, сети и мышь работают в своём, чтобы окно не тормозило. Наружу уходит
только снимок состояния для окна и капсулы. Один общий на программу: страницу закрыли, а он работает."""
import math
import struct
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QImage

from . import face, gestures, magnet, mouse
from .mover import Mover

WIDE = 640                 # ширина кадра для сетей
DOZE = .1                  # спящий смотрит 10 раз в секунду
PAUSE = 1.5                # тронули настоящую мышь: столько молчим
SILENT = 5.0               # камера не даёт кадров: ошибка
FISTS = 1.0                # два кулака держать столько


def settings_of(host):
    saved = getattr(host, "settings", None) or {}
    kept = saved.get("visor")
    kept = dict(kept) if isinstance(kept, dict) else {}
    out = {**gestures.DEFAULTS, "yield": True, "ring": True, "sound": False, "background": False, "camera": "",
           "magnet": True, "taught": False}
    for key, value in out.items():
        got = kept.get(key, value)
        if isinstance(value, bool):
            out[key] = got if isinstance(got, bool) else value
        elif isinstance(value, float):
            out[key] = float(got) if isinstance(got, (int, float)) and 0 <= got <= 1 else value
        elif key == "zone":
            good = (isinstance(got, list) and len(got) == 4 and all(isinstance(v, (int, float)) for v in got)
                    and got[2] - got[0] >= .05 and got[3] - got[1] >= .05)
            out[key] = list(got) if good else list(value)
        else:
            out[key] = got if isinstance(got, str) else value
    out["mode"] = "point" if out["mode"] == "point" else "pad"
    return out


def stiffness(smooth):
    """Жёсткость пружины курсора: больше плавности — мягче."""
    return 46 - 18 * smooth


def cameras():
    """[(id, название)] камер компьютера."""
    from PySide6.QtMultimedia import QMediaDevices
    return [(bytes(c.id()).decode("utf-8", "replace"), c.description()) for c in QMediaDevices.videoInputs()]


class Worker(threading.Thread):
    """Разбирает по одному кадру; пока занят, новые пропускаются."""

    def __init__(self, engine):
        super().__init__(daemon=True, name="visor")
        self.engine = engine
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.frame = None
        self.over = False
        self.busy = False
        self.paused_till = 0.0
        self.fists = 0.0
        self.count = 0
        self.last = 0.0
        self.faces, self.mouth, self.looked = None, None, 0.0
        self.told = ("", 0.0)       # после «тсс» чёлка недолго говорит, что стало со звуком

    def look(self, picture, found):
        """(палец у губ, рука у лица). Лицо ищем, только пока в кадре рука, и пять раз в секунду."""
        if found is None:
            return False, False
        now = time.monotonic()
        if now - self.looked > .2:
            if self.faces is None:
                self.faces = face.Faces()
            self.mouth, self.looked = self.faces.find(picture), now
        points, world = found.points, found.world
        shush = (gestures.straight(world, gestures.FINGERS[0]) and not gestures.straight(world, gestures.FINGERS[1])
                 and not gestures.straight(world, gestures.FINGERS[2]) and face.at_lips(points, self.mouth))
        return shush, not shush and face.touching(points, self.mouth)

    def give(self, image):
        with self.lock:
            self.frame = image
        self.ready.set()

    def stop(self):
        self.over = True
        self.ready.set()

    def run(self):
        engine = self.engine
        try:
            from .tracker import Tracker
            tracker = engine.tracker or Tracker()
            while not self.over:
                self.ready.wait(.25)
                self.ready.clear()
                with self.lock:
                    image, self.frame = self.frame, None
                if image is None or self.over:
                    continue
                self.busy = True
                self.step(tracker, image)
                self.busy = False
        except Exception as error:                  # сети не открылись или мышь отказала
            if not self.over:
                engine.broke.emit(f"Visor остановился: {error}")
        finally:
            if engine.mover is not None:
                engine.mover.stop()
            engine.mouse.release()

    def step(self, tracker, image):
        from PIL import Image
        engine, brain, system = self.engine, self.engine.brain, self.engine.mouse
        mover = engine.mover
        width, height = image.width(), image.height()
        picture = Image.frombytes("RGB", (width, height), bytes(image.constBits()), "raw", "RGB", image.bytesPerLine())
        now = time.monotonic()
        dt, self.last = now - self.last if self.last else 1 / 30, now
        settings = brain.settings
        if brain.awake and system.escape():
            engine.panicked.emit()
            self.over = True
            return
        found = tracker.find(picture)
        hand = None
        if found is not None:
            scale = (width, height)
            hand = (found.points / scale, found.world)
        # два кулака: выключить совсем
        self.count += 1
        if brain.awake and found is not None and self.count % 6 == 0:
            pair = tracker.both(picture)
            if len(pair) == 2 and all(gestures.pose(h.world) == "fist" for h in pair):
                self.fists = self.fists or now
                if now - self.fists >= FISTS:
                    engine.panicked.emit()
                    self.over = True
                    return
            else:
                self.fists = 0.0
        lips, at_face = self.look(picture, found)
        school = engine.school
        if school is not None:          # обучение: жесты идут в учебное поле, настоящую мышь не трогаем
            actions = brain.update(hand, now, dt, school.at, lips, at_face, width / height)
            engine.seen.emit({"image": image, "points": None if hand is None else hand[0], "state": brain.state,
                              "pose": brain.pose, "progress": brain.progress, "awake": brain.awake,
                              "click": any(a[0] in ("down", "click") for a in actions), "actions": actions})
            return
        paused = False
        if brain.awake and settings["yield"]:
            moved = mover.take()
            if moved or system.typing():
                self.paused_till = now + PAUSE
                mover.halt(brain.let_go())
            paused = now < self.paused_till
        click = False
        if paused:
            brain.seen = now
            brain.euro.reset()
            brain.last = None
            mover.halt()
        else:
            actions = brain.update(hand, now, dt, mover.target(), lips, at_face, width / height)
            if self.over:
                return
            if any(action[0] == "mute" for action in actions):
                actions = [action for action in actions if action[0] != "mute"]
                quiet = engine.toggle_sound()
                if quiet is not None:
                    self.told = ("muted" if quiet else "loud", now + 1.8)
            mover.apply(actions, now)
            click = any(action[0] in ("down", "click") for action in actions)
        state = "pause" if paused else self.told[0] if now < self.told[1] else brain.state
        engine.seen.emit({"image": image, "points": None if hand is None else hand[0], "state": state,
                          "pose": brain.pose, "progress": brain.progress, "awake": brain.awake,
                          "click": click})


class Engine(QObject):
    seen = Signal(object)        # снимок: кадр, точки, состояние
    changed = Signal(bool)       # включён или выключен
    broke = Signal(str)          # не получилось: причина словами
    panicked = Signal()          # Esc или два кулака

    def __init__(self, host=None, mouse_=None, tracker=None):
        super().__init__()
        self.host, self.tracker = host, tracker
        self.mouse = mouse_
        self.brain = None
        self.on = False
        self.camera = self.session = self.sink = self.worker = self.mover = None
        self.school = self.magnet = None
        self.last_frame = 0.0
        self.given = 0.0
        self.shot = None
        self.sound = None
        self.watch = QTimer(self)
        self.watch.setInterval(1000)
        self.watch.timeout.connect(self._silence)
        self.broke.connect(lambda _: self.stop())
        self.panicked.connect(self.stop)
        self.seen.connect(self._keep)

    # --- настройки ---
    def settings(self):
        return self.brain.settings if self.brain else settings_of(self.host)

    def set(self, key, value):
        data = settings_of(self.host)
        data[key] = value
        self.apply(key, value)
        if self.host is not None:
            self.host.set_option("visor", data)
        if key == "camera" and self.on:
            self.stop()
            self.start()

    def apply(self, key, value):
        """Поменять на ходу, не сохраняя: пока тянут ползунок."""
        if self.brain:
            self.brain.settings[key] = value
        if key == "smooth" and self.mover:
            self.mover.glide.stiff = stiffness(value)

    # --- включить и выключить ---
    def start(self):
        if self.on:
            return
        if self.mouse is None:
            self.mouse = mouse.system()
        if not self.mouse.ask():
            self.broke.emit("Разреши LOVI управлять мышью: Настройки → Конфиденциальность → Универсальный доступ")
            return
        try:
            from PySide6.QtCore import QCameraPermission
            from PySide6.QtWidgets import QApplication
            app, need = QApplication.instance(), QCameraPermission()
            status = app.checkPermission(need)
            if status == Qt.PermissionStatus.Undetermined:
                app.requestPermission(need, self, lambda *_: self.start())
                return
            if status == Qt.PermissionStatus.Denied:
                self.broke.emit("Нет доступа к камере: разреши его LOVI в настройках системы")
                return
        except (ImportError, AttributeError):
            pass
        self._open()

    def _open(self):
        from PySide6.QtMultimedia import QCamera, QMediaCaptureSession, QMediaDevices, QVideoSink
        devices = QMediaDevices.videoInputs()
        if not devices:
            self.broke.emit("Камера не найдена")
            return
        wanted = self.settings()["camera"]
        device = next((c for c in devices if bytes(c.id()).decode("utf-8", "replace") == wanted),
                      QMediaDevices.defaultVideoInput())
        self.camera = QCamera(device, self)
        # чем чаще кадры, тем лучше (до 60); из таких берём самый маленький: сетям хватает 640
        formats = [f for f in device.videoFormats() if f.resolution().width() >= 600]
        if formats:
            self.camera.setCameraFormat(min(formats, key=lambda f: (-min(round(f.maxFrameRate()), 60),
                                                                   f.resolution().width() * f.resolution().height())))
        self.camera.errorOccurred.connect(lambda _e, text: self.broke.emit(f"Камера не отвечает: {text}"))
        self.session = QMediaCaptureSession(self)
        self.sink = QVideoSink(self)
        self.session.setCamera(self.camera)
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._grab)
        self.run()
        self.camera.start()

    def run(self):
        """Всё, кроме камеры: мозг и поток. Отдельно, чтобы проверять без камеры."""
        self.brain = gestures.Brain(settings_of(self.host), self.mouse.screen())
        self.mover = Mover(self.mouse, stiffness(self.brain.settings["smooth"]))
        self.mover.start()
        if magnet.AVAILABLE:
            self.magnet = magnet.Magnet(lambda glide=self.mover.glide: (glide.x, glide.y), self._pulling)
            self.mover.glide.magnet = self.magnet
            self.magnet.start()
        self.worker = Worker(self)
        self.worker.start()
        self.on = True
        self.last_frame = time.monotonic()
        self.watch.start()
        self.changed.emit(True)

    def stop(self):
        was, self.on = self.on, False
        self.watch.stop()
        if self.camera is not None:
            self.sink.videoFrameChanged.disconnect(self._grab)
            self.camera.stop()
            for item in (self.camera, self.session, self.sink):
                item.deleteLater()
            self.camera = self.session = self.sink = None
        if self.worker is not None:
            self.worker.stop()
            if self.worker.is_alive() and threading.current_thread() is not self.worker:
                self.worker.join(1.5)
            self.worker = None
        if self.magnet is not None:
            self.magnet.stop()
            self.magnet = None
        if self.mover is not None:
            self.mover.stop()
            self.mover = None
        if self.mouse is not None:
            self.mouse.release()
        self.brain, self.shot, self.school = None, None, None
        if was:
            self.changed.emit(False)

    def _pulling(self):
        brain = self.brain
        return bool(brain and brain.awake and brain.settings["magnet"] and self.school is None)

    def practise(self, school):
        """Обучение: school с полями size (ширина, высота) и at (где учебный курсор) или None — вернуть мышь."""
        self.school = school
        if self.brain is None:
            return
        held = self.brain.let_go()
        self.brain.screen = (0, 0, *school.size) if school is not None else self.mouse.screen()
        self.mover.halt(held)

    def toggle_sound(self):
        """«Тсс»: выключить или вернуть звук компьютера. Возвращает, выключен ли он теперь."""
        try:
            from ..hotkey import system
            return system.set_mute(None)
        except Exception:               # динамиков нет или система не дала
            return None

    def _silence(self):
        if self.on and time.monotonic() - self.last_frame > SILENT:
            self.broke.emit("Камера молчит. Возможно, её занял созвон или другая программа")

    def _grab(self, frame):
        now = time.monotonic()
        self.last_frame = now
        worker = self.worker
        if worker is None or worker.busy or not self.brain.awake and now - self.given < DOZE:
            return
        image = frame.toImage()
        if image.isNull():
            return
        self.given = now
        if image.width() > WIDE:
            image = image.scaledToWidth(WIDE, Qt.FastTransformation)
        worker.give(image.mirrored(True, False).convertToFormat(QImage.Format_RGB888))

    def _keep(self, shot):
        if not self.on:
            return
        self.shot = shot
        if shot["click"] and self.settings()["sound"]:
            self._tick()

    def _tick(self):
        try:
            if self.sound is None:
                from PySide6.QtMultimedia import QSoundEffect
                path = Path(tempfile.gettempdir()) / "lovi-visor-tick.wav"
                with wave.open(str(path), "wb") as file:
                    file.setparams((1, 2, 22050, 0, "NONE", ""))
                    file.writeframes(b"".join(struct.pack("<h", int(5000 * math.sin(i * .9) * math.exp(-i / 60)))
                                              for i in range(330)))
                self.sound = QSoundEffect(self)
                self.sound.setSource(QUrl.fromLocalFile(str(path)))
            self.sound.play()
        except (ImportError, OSError):
            pass


_shared = None


def shared(host=None):
    global _shared
    if _shared is None:
        _shared = Engine(host)
    elif host is not None:
        _shared.host = host
    return _shared
