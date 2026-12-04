"""Трей: строка прогресса и пункт про скриншоты. Карточка сохранения снимка из буфера."""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
home = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = home
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QMimeData, QPoint, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QIcon, QImage, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from PIL import Image  # noqa: E402

from lovi import clip, shot, typeface, ui  # noqa: E402

typeface.load()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


shots = os.environ.get("SHOTS")
w = ui.Window()
w.missing = []
w.warm_probe = lambda: None
w.show()
wait(300)
w.skip_intro()
wait(900)

# снимок: только чистая картинка, без файлов и разметки
picture = QImage(1920, 1080, QImage.Format_RGB32)
picture.fill(QColor("#2d3a55"))
p = QPainter(picture)
p.fillRect(200, 180, 900, 600, QColor("#FF6B4A"))
p.end()
board = app.clipboard()
board.clear()
watcher = clip.Watcher()
found = []
watcher.shot.connect(found.append)
watcher.set_on(True)
active = QApplication.activeWindow
QApplication.activeWindow = staticmethod(lambda: None)
owns = type(board).ownsClipboard
type(board).ownsClipboard = lambda self: False
board.setImage(picture)
wait(200)
watcher.check()
assert len(found) == 1 and found[0].width() == 1920, len(found)
data = QMimeData()
data.setImageData(picture)
data.setHtml("<img>")
board.setMimeData(data)
wait(200)
assert len(found) == 1
data = QMimeData()
data.setImageData(picture)
data.setUrls([QUrl.fromLocalFile("/tmp/a.png")])
board.setMimeData(data)
wait(200)
assert len(found) == 1
watcher.shots = False
board.setImage(picture.mirrored())
wait(200)
assert len(found) == 1
type(board).ownsClipboard = owns
QApplication.activeWindow = active
watcher.set_on(False)

# карточка: вес каждого формата, сохранение
card = shot.ShotCard()
folder = os.path.join(home, "улов")
card.offer(picture, folder, "png")
end = time.time() + 30
while len(card.data) < 4:
    assert time.time() < end
    wait(100)
wait(500)
assert all(card.data.values()), {k: bool(v) for k, v in card.data.items()}
if shots:
    card.grab().save(os.path.join(shots, "card.png"))
for kind, _ in shot.FORMATS:
    card.saved = ""
    card.update()
    wait(60)
    QTest.mouseClick(card, Qt.LeftButton, pos=card.hits[kind].center().toPoint())
    wait(60)
    QTest.mouseClick(card, Qt.LeftButton, pos=card.hits["save"].center().toPoint())
    wait(100)
    assert card.saved.endswith("." + kind) and os.path.getsize(card.saved) > 500, card.error
    if kind != "pdf":
        with Image.open(card.saved) as made:
            assert made.size == (1920, 1080)
if shots:
    card.grab().save(os.path.join(shots, "card-saved.png"))
assert len(os.listdir(folder)) == 4
card.left = .01
card.unsetCursor()
card.underMouse = lambda: False
wait(300)
assert not card.isVisible()

# прозрачность: пустую от Windows выбрасываем, настоящую оставляем
clear = QImage(8, 8, QImage.Format_ARGB32)
clear.fill(QColor(10, 20, 30, 0))
assert shot.to_pil(clear).mode == "RGB"
clear.setPixelColor(0, 0, QColor(10, 20, 30, 255))
assert shot.to_pil(clear).mode == "RGBA" and shot.encode(shot.to_pil(clear), "jpg")

# трей: строка прогресса видна только во время работы
tray = clip.Tray(QIcon(), w)
assert not tray.row_action.isVisible() and not tray.stop_action.isVisible()
tray.status = lambda: ("Качаю 2", .64)
tray.menu.popup(QPoint(100, 100))
wait(300)
assert tray.row_action.isVisible() and tray.row.text == "Качаю 2 · 64%"
if shots:
    tray.menu.grab().save(os.path.join(shots, "tray.png"))
tray.menu.hide()
asked = []
tray.shots.connect(asked.append)
tray.shot_action.trigger()
assert asked == [False] and tray.shot_action.text() == "Ловить скриншоты: выкл"
assert w.work_status() is None


class Fake:
    status, progress, stopped = "run", .5, False

    def stop(self):
        self.stopped, self.status = True, "stopped"


w.tasks = [Fake(), Fake()]
assert w.work_status() == ("Качаю 2", .5)
fakes = list(w.tasks)
w.stop_all()
assert all(f.stopped for f in fakes)
w.tasks = []
print("СНИМОК И ТРЕЙ OK")
w.close()
