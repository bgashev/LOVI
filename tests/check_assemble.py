"""«Сборка»: сцена долгой загрузки. Быстрые файлы её не открывают."""

import os
import sys
import tempfile
import time
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QBuffer, QByteArray, QEventLoop, QIODevice, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import engine, prober, ui  # noqa: E402

SHOTS = os.environ.get("SHOTS")


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(test, limit=40):
    end = time.time() + limit
    while not test():
        assert time.time() < end, "не дождались"
        wait(40)


def shot(name):
    if SHOTS:
        w.grab().save(os.path.join(SHOTS, name + ".png"))


def cover():
    image = QImage(960, 540, QImage.Format_RGB32)
    p = QPainter(image)
    sky = QLinearGradient(0, 0, 960, 540)
    sky.setColorAt(0, QColor("#26357a"))
    sky.setColorAt(1, QColor("#e0627a"))
    p.fillRect(image.rect(), sky)
    p.setBrush(QColor("#ffd98a"))
    p.drawEllipse(420, 140, 220, 220)
    p.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data.data())


length = [6.0]  # сколько «качается» файл
fail = [False]
path = os.path.join(home, "Ролик про горы.mp4")


def run(job):
    if job.playlist:
        videos = job.playlist["videos"]
        for done, video in enumerate(videos):
            began = time.time()
            while True:
                if job.cancel.is_set():
                    raise engine.Cancelled()
                time.sleep(.15)
                part = min((time.time() - began) / 2.2, 1.0)
                job.on_update({"item": video["n"], "mark": "run" if part < 1 else "ok",
                               "part": part, "step": (done + 1, len(videos)),
                               "progress": (done + part) / len(videos), "state": "Качаю",
                               "bytes": int(part * 90 * 1048576), "speed": 40 * 1048576,
                               "eta": 1})
                if part >= 1:
                    break
        with open(path, "wb") as f:
            f.truncate(1048576)
        return [path]
    total = 400 * 1048576
    for stream, part in ((total, length[0]), (total // 20, .5)):  # видео, потом звук
        began = time.time()
        while time.time() - began < part:
            if job.cancel.is_set():
                raise engine.Cancelled()
            time.sleep(.15)
            done = min((time.time() - began) / part, 1.0)
            job.on_update({"progress": done, "state": "Качаю", "bytes": int(stream * done),
                           "speed": stream / part, "eta": part * (1 - done), "detail": ""})
        if fail[0]:
            raise RuntimeError("Площадка не ответила")
    job.on_update({"state": "Обрабатываю"})
    time.sleep(.4)
    with open(path, "wb") as f:
        f.truncate(total)
    return [path]


engine.Job.run = run
info = {"kind": "video", "url": "https://youtu.be/x", "title": "Ролик про горы", "duration": 202,
        "thumb": "t", "headers": {}, "aspect": 16 / 9, "audio": True, "audio_size": 0,
        "qualities": [("2160", "4K", 400 * 1048576), ("1080", "1080p", 90 * 1048576)]}
prober.probe = lambda url, settings: dict(info, url=url)
w = ui.Window()
w.missing = []
w.updating = lambda: False
w.warm_probe = lambda: None
w.show()
wait(300)
w.skip_intro()
wait(900)
w.input.setText(info["url"])
w.submit()
until(lambda: w.state == "sheet")
wait(800)
w.poster.load(cover())
wait(900)
shot("a0-pick")

# долгий файл: сначала меряем, потом сцена
w.act.click()
wait(400)
assert w.scene is None, "сцена не должна открываться раньше секунды"
until(lambda: w.scene is not None, 6)
scene = w.scene
assert scene.isVisible() and scene.geometry() == w.panel.rect()
wait(450)
shot("a1-enter")
wait(1600)
shot("a2-load")
assert 0 < scene.eased.show < 1 and scene.downloaded() > 0
until(lambda: scene.merging(), 10)
wait(500)
shot("a3-merge")
assert w.receipt.isHidden()
until(lambda: scene.leaving is not None, 10)
wait(300)
shot("a4-leave")
until(lambda: w.scene is None, 5)
wait(900)
assert w.receipt.isVisible()
shot("a5-receipt")

# отмена убирает сцену и возвращает выбор
w.go_home()
wait(900)
length[0] = 9.0
w.input.setText("https://youtu.be/y")
w.submit()
until(lambda: w.state == "sheet")
wait(900)
w.resize(720, 620)
wait(500)
w.act.click()
until(lambda: w.scene is not None, 8)
wait(1500)
shot("a6-small")
assert w.scene.rect().contains(w.scene.cancel_btn.geometry())
w.scene.cancel_btn.click()
until(lambda: w.scene is None, 5)
assert w.current.status == "stopped" and w.body.isVisible() and w.act.isVisible()
w.resize(936, 640)
wait(400)

# уход назад во время загрузки и возвращение
w.act.click()
until(lambda: w.scene is not None, 8)
task = w.current
w.back_btn.click()
wait(900)
assert w.state == "home" and task.status == "run"
task.stop()

# быстрый файл обходится без сцены
length[0] = 1.6
w.input.setText("https://youtu.be/z")
w.submit()
until(lambda: w.state == "sheet")
wait(900)
seen = []
w.act.click()
task = w.current
while task.status == "run":
    wait(50)
    seen.append(w.scene is not None)
assert not any(seen) and task.status == "done", (task.status, seen)
wait(900)
assert w.receipt.isVisible()
# плейлист: очередь снизу, обложка меняется с каждым роликом
items = [{"n": n, "url": f"https://youtu.be/p{n}", "title": f"Урок {n}", "duration": 60,
          "thumb": "t", "dead": False} for n in range(1, 8)]
book = {"kind": "playlist", "url": "https://youtube.com/playlist?list=1", "title": "Уроки цвета",
        "items": items, "aspect": 16 / 9, "headers": {}, "thumb": "t"}
prober.probe = lambda url, settings: dict(book, url=url)
w.go_home()
wait(900)
w.input.setText(book["url"])
w.submit()
until(lambda: w.state == "sheet" and w.videos)
wait(900)
for row in w.videos.rows:
    row.set_picture(cover()) if hasattr(row, "set_picture") else row.pix.loadFromData(cover())
w.sync()
w.act.click()
until(lambda: w.scene is not None, 8)
scene = w.scene
assert len(scene.items) == 7
assert any(b.accessibleName() == "Новая ссылка" and b.isVisible()
           for b in scene.findChildren(ui.IconButton))
until(lambda: scene.current() >= 2, 10)
wait(900)
shot("a7-playlist")
until(lambda: w.current.status == "done", 25)
until(lambda: w.scene is None, 6)
wait(900)
shot("a8-playlist-done")
w.close()
wait(200)
print("assemble ok")
