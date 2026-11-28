"""Ссылка из буфера: отбор ссылок, трей, капля от предложения до готового файла."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen",
                  USER="lovi-test")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import clip, engine, prober, ui  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(test, limit=40):
    end = time.time() + limit
    while not test():
        assert time.time() < end, "не дождались"
        wait(40)


SHOTS = os.environ.get("SHOTS")
assert clip.link_in(" https://youtu.be/abc ") == "https://youtu.be/abc"
assert clip.link_in("смотри https://vm.tiktok.com/ZM1/ огонь")
for bad in ("https://example.com/a", "https://youtube.com", "просто текст", "",
            "https://youtu.be/a https://youtu.be/b", "x" * 400 + " https://youtu.be/a"):
    assert not clip.link_in(bad), bad

info = {"kind": "video", "url": "https://youtu.be/x", "title": "Выходные в горах", "duration": 202,
        "thumb": None, "headers": {}, "aspect": 16 / 9, "audio": True, "audio_size": 0,
        "qualities": [(k, n, s * 1048576) for k, n, s in
                      (("2160", "4K", 296), ("1080", "1080p", 90), ("720", "720p", 48),
                       ("480", "480p", 20))]}
assert [c[0] for c in clip.offers(info, {"quality": "1080"})] == ["1080p", "720p", "480p", "Звук"]
low = dict(info, qualities=[(k, k + "p", 1) for k in ("1080", "720", "480", "360", "240", "144")])
assert [c[0] for c in clip.offers(low, {"quality": "360"})] == ["720p", "360p", "144p", "Звук"]
photo = {"kind": "photo", "items": [{"url": "", "video": False}] * 3}
assert clip.offers(photo, {})[0][2] == [1, 2, 3]
assert not clip.offers({"kind": "playlist", "items": [1]}, {})
prober.probe = lambda url, settings: dict(info, url=url)
gate = threading.Semaphore(0)
asked = []


def run(job):
    asked.append(job.url)
    job.on_update({"state": "Качаю", "progress": .47})
    gate.acquire()
    path = os.path.join(home, "v.mp4")
    Path(path).write_bytes(b"0")
    return [path]


engine.Job.run = run
from lovi import store  # noqa: E402

store.save_settings({**store.load_settings(), "clip": False})  # тест сам включает тумблер
w = ui.Window()
w.missing = []
w.updating = lambda: False
w.warm_probe = lambda: None
w.tray_ready = lambda: True
w.show()
wait(300)
w.skip_intro()
wait(900)
assert not w.tray
w.tray_switch.click()
assert w.tray and w.settings["clip"] and not app.quitOnLastWindowClosed()
w.close()  # крестик прячет в трей
wait(200)
assert not w.isVisible() and w.tray
board = app.clipboard()
board.ownsClipboard = lambda: False
w.watcher.last = ""
board.setText("https://youtu.be/x")
w.watcher.last = ""
w.watcher.seen.clear()
w.watcher.check()
until(lambda: w.drop.state == "ask")
drop = w.drop
assert drop.isVisible() and not w.isVisible()
wait(1100)
drop.grab()
assert drop.button_face()[0] == "Скачать · 296 МБ", drop.button_face()
if SHOTS:
    drop.grab().save(os.path.join(SHOTS, "drop-ask.png"))
drop.press("chip1")
assert drop.button_face()[0] == "Скачать · 48 МБ"
drop.press("go")
until(lambda: drop.state == "load" and drop.progress > 0)
assert w.tasks[0].key == "720" and asked == ["https://youtu.be/x"]
if SHOTS:
    drop.grab().save(os.path.join(SHOTS, "drop-load.png"))
gate.release()
until(lambda: drop.state == "done")
opened = []
w.open_file = opened.append
drop.grab()
drop.press("go")
assert opened and opened[0] is w.tasks[0]
until(lambda: drop.state == "gone")
drop.offer("https://youtu.be/y")
wait(150)
drop.grab()  # кадр в середине превращения
drop.press("head")
until(lambda: w.isVisible() and w.state == "sheet")
assert w.info["url"] == "https://youtu.be/y"
assert clip.wake_running()
assert not w.auto_switch.isEnabled()  # из исходников автозапуск недоступен
w.tray_switch.click()
wait(200)
assert not w.tray and app.quitOnLastWindowClosed() and not w.settings["clip"]
w.close()
print("clip ok")
