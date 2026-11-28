"""«Квитанция» после загрузки и «Проявка» в лупе компрессора."""

import os
import sys
import tempfile
import threading
import time
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QPointF, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import compress, engine, prober, receipt, ui  # noqa: E402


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

assert receipt.weight_parts(296 * 1048576) == ("296", "МБ")
assert receipt.weight_parts(int(4.2 * 1048576)) == ("4,2", "МБ")
assert receipt.weight_parts(2 * 1073741824) == ("2,0", "ГБ")

path = os.path.join(home, "Ролик про горы.mp4")


def run(job):
    with open(path, "wb") as f:
        f.truncate(296 * 1048576)
    return [path]


engine.Job.run = run
compress.load = lambda p: p
compress.size_at = lambda source, k: 84 * 1048576
info = {"kind": "video", "url": "https://youtu.be/x", "title": "Ролик про горы", "duration": 202,
        "thumb": None, "headers": {}, "aspect": 16 / 9, "audio": True, "audio_size": 0,
        "qualities": [("2160", "4K", 296 * 1048576), ("1080", "1080p", 90 * 1048576)]}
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
wait(1500)
assert w.receipt.isHidden() and w.body.isVisible()
w.act.click()
until(lambda: w.receipt.isVisible())
wait(1600)
r = w.receipt
assert r.isVisible() and w.body.isHidden()
assert r.zip_tile.isVisible() and r.zip_tile.kind == "hot", r.zip_tile.kind
assert "84 МБ" in r.zip_tile.note, r.zip_tile.note
for tile in (r.open_tile, r.folder_tile, r.zip_tile, r.other_tile, r.new_tile):
    assert r.rect().contains(tile.geometry()) and tile.height() >= 30, (tile.text(), tile.geometry())
if SHOTS:
    w.grab().save(os.path.join(SHOTS, "receipt.png"))
    w.resize(720, 620)
    wait(800)
    w.grab().save(os.path.join(SHOTS, "receipt-small.png"))
    w.resize(936, 640)
    wait(500)
r.other_tile.click()
wait(300)
assert r.isHidden() and w.body.isVisible()
w.set_aside = None
w.sync()
wait(800)
taken = []
w.take_files = lambda index, files: taken.append((index, files))
r.zip_tile.click()
assert taken == [(ui.COMPRESSOR, [path])], taken

# «Проявка»
from lovi.compressor import Loupe

loupe = Loupe(None)
loupe.resize(520, 340)


def picture(colour):
    image = QImage(640, 360, QImage.Format_RGB32)
    image.fill(QColor(colour))
    return image


loupe.show_pair(picture("#203050"), picture("#305080"))
loupe.show()
loupe.set_busy(True)
wait(1300)
assert loupe.timer.isActive()
if SHOTS:
    loupe.grab().save(os.path.join(SHOTS, "develop.png"))
loupe.set_busy(False)
loupe.show_pair(picture("#203050"), picture("#508050"))
loupe.point = QPointF(260, 170)
wait(150)
loupe.grab()
wait(1000)
if SHOTS:
    loupe.grab().save(os.path.join(SHOTS, "developed.png"))
wait(2000)
assert not loupe.timer.isActive()
loupe.progress = .5
loupe.grab()
w.close()
print("receipt ok")
