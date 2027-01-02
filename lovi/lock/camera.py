"""Камера для замка: свой глаз, чтобы не трогать Visor. Кадры берёт Qt в главном потоке, сети считают
в своём. Если Visor уже держит камеру, берём кадры у него: вторую камеру Windows не даст.
Наружу — тот же язык, что у Visor (seen, broke, changed), поэтому окно «Запомнить меня» общее."""
import sys
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QImage

from ..visor import enroll, face, facemesh, owner
from ..visor import engine as visor
from . import alive, core, eyes, liveness

SILENT = 6.0
# программные камеры: в них можно подсунуть любое видео, поэтому Face ID их не берёт (и свою тоже)
VIRTUAL = ("virtual", "obs", "lovi", "manycam", "xsplit", "snap camera", "droidcam", "iriun", "epoccam", "splitcam",
           "nvidia broadcast", "mmhmm", "camo", "ndi")


def real(name: str) -> bool:
    words = f" {name.lower()} "
    return not any((f" {mark} " in words) if len(mark) < 5 else mark in words for mark in VIRTUAL)


STEP, REST = 1 / 15, .012     # разбираем не чаще 15 раз в секунду и всегда отдыхаем между кадрами


def calm_thread():
    """Разбор лица уступает процессор окну (Windows: приоритет потока чуть ниже обычного)."""
    if sys.platform == "win32":
        import ctypes
        kernel = ctypes.WinDLL("kernel32")
        kernel.GetCurrentThread.restype = ctypes.c_void_p
        kernel.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
        kernel.SetThreadPriority(kernel.GetCurrentThread(), -1)


class Brains(threading.Thread):
    """Разбирает по одному кадру; пока занят, новые пропускаются."""

    def __init__(self, eye):
        super().__init__(daemon=True, name="lovi-faceid")
        self.eye = eye
        self.ready = threading.Event()
        self.lock = threading.Lock()
        self.frame = None
        self.over = self.busy = False

    def give(self, image):
        with self.lock:
            self.frame = image
        self.ready.set()

    def stop(self):
        self.over = True
        self.ready.set()

    def run(self):
        calm_thread()
        try:
            faces, mesh, numbers, live = face.Faces(), facemesh.Mesh(), owner.Numbers(), alive.Alive()
            lids = eyes.Eyes()
            while not self.over:
                self.ready.wait(.25)
                self.ready.clear()
                with self.lock:
                    image, self.frame = self.frame, None
                if image is None or self.over:
                    continue
                self.busy = True
                began = time.monotonic()
                if image.width() > visor.WIDE:
                    image = image.scaledToWidth(visor.WIDE, Qt.SmoothTransformation)
                shot = look(image, self.eye.task, faces, mesh, numbers, live, began, lids)
                if not self.over:
                    self.eye.seen.emit(shot)
                # передышка между кадрами: иначе разбор занимает процессор без остановки и картинка дёргается
                time.sleep(max(REST, STEP - (time.monotonic() - began)))
                self.busy = False
        except Exception as error:                  # сети не открылись
            if not self.over:
                self.eye.broke.emit(f"Face ID остановился: {error}")


def look(image, task, faces, mesh, numbers, live, now, lids=None):
    """Один кадр: лица, сетка и то, что сейчас спрашивают (запись лица или проверка)."""
    from PIL import Image
    picture = Image.frombytes("RGB", (image.width(), image.height()), bytes(image.constBits()), "raw", "RGB",
                              image.bytesPerLine())
    found = faces.every(picture)
    points = mesh.follow(picture, found)
    if points is not None and found:
        # сетка ведёт своё лицо сама: она обязана лежать на том же, которое узнаём, иначе одно лицо
        # могло бы отвечать за движения, а другое (например снимок) — за похожесть
        left, top, width, height = found[0]["box"]
        x, y = points.mean(0)
        if not (left < x < left + width and top < y < top + height):
            mesh.points = None
            points = mesh.follow(picture, found)
    shot = {"image": image, "skin": None if points is None else points / (picture.width, picture.height)}

    # открыты ли глаза по картинке: и для проверки, и для жестов при включении входа в Windows
    if lids is not None and points is not None and not isinstance(task, enroll.Enrollment):
        shot["eyes"] = lids.open(picture, points)

    def vector(marks):
        return numbers.of(picture, marks)
    if isinstance(task, enroll.Enrollment):
        state = shot["enroll"] = task.update(found, now, vector)
        if state["stage"] == "done":
            shot["enrolled"], shot["views"] = state["owner"], state["views"]
    elif isinstance(task, liveness.Check):
        gloss = None
        if points is not None:
            import numpy as np
            gloss = liveness.eye_gloss(np.asarray(picture.convert("L"), np.float32), points)
        shot["check"] = task.update(found, points, now, vector, lambda box: live.score(picture, box), gloss,
                                    shot.get("eyes"))
    return shot


class Eye(QObject):
    seen = Signal(object)        # снимок: кадр, сетка и состояние записи или проверки
    changed = Signal(bool)
    broke = Signal(str)
    brain = None                 # как у Visor; у замка рук нет

    def __init__(self, host=None, parent=None):
        super().__init__(parent)
        self.host = host
        self.task = None
        self.on = False
        self.camera = self.session = self.sink = self.worker = None
        self.shot = self.preview = None
        self.last_frame = 0.0
        self.borrowing = QTimer(self)
        self.borrowing.setInterval(33)
        self.borrowing.timeout.connect(self._borrow)
        self.watch = QTimer(self)
        self.watch.setInterval(1000)
        self.watch.timeout.connect(self._silence)
        self.seen.connect(self._keep)
        self.broke.connect(lambda _: self.stop())

    # --- язык окна «Запомнить меня» ---
    def remember(self):
        self.task = enroll.Enrollment(time.monotonic())
        self.start()

    def cancel_enroll(self):
        self.stop()

    def verify(self, known, views, strict=None):
        """strict — свой выбор входа в Windows; у замка LOVI берётся его настройка."""
        strict = core.option("strict") if strict is None else strict
        self.task = liveness.Check(known, views, time.monotonic(), "random" if strict else None)
        self.start()

    # --- камера ---
    def start(self):
        if self.on:
            return
        lent = visor._shared
        used = getattr(lent, "camera", None) if lent is not None else None
        if lent is not None and lent.on and (used is None or real(used.cameraDevice().description())):
            return self._run(self.borrowing.start)
        try:
            from PySide6.QtCore import QCameraPermission
            from PySide6.QtWidgets import QApplication
            app, need = QApplication.instance(), QCameraPermission()
            status = app.checkPermission(need)
            if status == Qt.PermissionStatus.Undetermined:
                asked = self.task
                app.requestPermission(need, self, lambda *_: self.task is asked and self.start())
                return
            if status == Qt.PermissionStatus.Denied:
                self.broke.emit("Нет доступа к камере")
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
        wanted = visor.settings_of(self.host)["camera"]      # та же камера, что выбрана в Visor
        device = next((c for c in devices if bytes(c.id()).decode("utf-8", "replace") == wanted),
                      QMediaDevices.defaultVideoInput())
        if not real(device.description()):
            device = next((c for c in devices if real(c.description())), None)
            if device is None:
                self.broke.emit("Для Face ID нужна настоящая камера, не виртуальная")
                return
        self.camera = QCamera(device, self)
        formats = [f for f in device.videoFormats() if f.resolution().width() >= 600]
        if formats:
            self.camera.setCameraFormat(min(formats, key=lambda f: (
                *visor.best(f.resolution().width(), f.resolution().height(), f.maxFrameRate()),
                "jpeg" not in str(f.pixelFormat()).lower())))
        self.camera.errorOccurred.connect(lambda _e, _text: self.broke.emit("Камера занята или не отвечает"))
        self.session = QMediaCaptureSession(self)
        self.sink = QVideoSink(self)
        self.session.setCamera(self.camera)
        self.session.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self._grab)
        self._run(self.camera.start)

    def _run(self, source):
        self.worker = Brains(self)
        self.worker.start()
        self.on = True
        self.last_frame = time.monotonic()
        self.watch.start()
        source()

    def stop(self):
        self.on = False
        self.task = None
        self.watch.stop()
        self.borrowing.stop()
        if self.camera is not None:
            self.sink.videoFrameChanged.disconnect(self._grab)
            self.camera.stop()
            for item in (self.camera, self.session, self.sink):
                item.deleteLater()
            self.camera = self.session = self.sink = None
        if self.worker is not None:
            worker, self.worker = self.worker, None
            worker.stop()
            if worker.is_alive() and threading.current_thread() is not worker:
                worker.join(1.5)
        self.shot = self.preview = None

    def _grab(self, frame):
        image = frame.toImage()
        if image.isNull():
            return
        if image.width() > visor.SHOW:
            image = image.scaledToWidth(visor.SHOW, Qt.SmoothTransformation)
        self._feed(image.mirrored(True, False).convertToFormat(QImage.Format_RGB888))

    def _borrow(self):
        lent = visor._shared
        if lent is None or not lent.on:
            return
        if lent.preview is not None:
            self._feed(lent.preview)

    def _feed(self, image):
        self.last_frame = time.monotonic()
        self.preview = image
        if self.worker is not None and not self.worker.busy:
            self.worker.give(image)

    def _keep(self, shot):
        if self.on:
            self.shot = shot
            if shot.get("enrolled"):
                self.task = None          # запись кончилась: второй раз не сохраняем

    def _silence(self):
        if self.on and time.monotonic() - self.last_frame > SILENT:
            self.broke.emit("Камера молчит: возможно, её занял созвон")
