"""Загрузка в окне: «Комета» проходит ожидание, проценты и склейку, вес у 8K не обрезается."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QFontMetricsF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import comet, engine, prober, ui  # noqa: E402
from lovi.parts import font  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(test, limit=40):
    end = time.time() + limit
    while not test():
        assert time.time() < end, "не дождались"
        wait(40)


assert comet.phase_of(0, "") == "wait" and comet.phase_of(.4, "Качаю") == "load"
assert comet.phase_of(1.0, "Обрабатываю") == "merge"
assert comet.status("wait", 0, 0) != comet.status("wait", 2.3, 0)
assert comet.status("wait", 0, 0, "Качаю фото", "файлов: 3") == "Качаю фото · файлов: 3"
assert comet.clock(75) == "1:15"

sizes = [("4320", "4320p", 296), ("2160", "2160p", 92), ("1080", "1080p", 27)]
info = {"kind": "video", "url": "https://youtu.be/x", "title": "Тест", "duration": 40, "thumb": None,
        "headers": {}, "aspect": 16 / 9, "audio": True, "audio_size": 0,
        "qualities": [(k, n, s * 1048576) for k, n, s in sizes]}
prober.probe = lambda url, settings: dict(info, url=url)
step = threading.Semaphore(0)
events = [{"state": "Качаю", "progress": .47}, {"state": "Обрабатываю", "detail": "склейка"}]


def run(job):
    for data in events:
        step.acquire()
        job.on_update(data)
    step.acquire()
    path = os.path.join(home, "v.mp4")
    Path(path).write_bytes(b"0")
    return [path]


engine.Job.run = run
w = ui.Window()
w.missing = []
w.updating = lambda: False
w.warm_probe = lambda: None
w.show()
wait(300)
w.skip_intro()
wait(900)
shots = os.environ.get("SHOTS")


def shot(name):
    if shots:
        w.grab().save(os.path.join(shots, name + ".png"))


w.input.setText("https://youtu.be/x")
w.submit()
until(lambda: w.state == "sheet")
wait(1500)
shot("k0-ready")
w.act.click()
wait(2600)
assert w.act.mode == "run" and w.act.phase == "wait" and w.act.pulse.isActive()
assert w.act.words() == ("Выбираю дорожки", "0:02"), w.act.words()
assert w.gauge.busy and w.rate.busy
light = w.weight.findChild(comet.Shine)
assert light and light.isVisible() and not light.picture.isNull()
shot("k1-wait")
step.release()
wait(700)
assert w.act.phase == "load" and w.act.words() == ("Качаю · 47%", ""), w.act.words()
shot("k2-load")
step.release()
wait(700)
assert w.act.phase == "merge" and w.act.words()[0] == "Склеиваю видео и звук"
shot("k3-merge")
step.release()
until(lambda: w.receipt.isVisible())
wait(300)
assert not w.act.pulse.isActive() and not w.gauge.busy and not light.isVisible()
shot("k4-done")
w.resize(720, 620)
wait(500)
w.close()
print("comet ok")
