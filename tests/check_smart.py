"""Умный режим: настройки и путь «вставил ссылку — скачалось» без сети."""
import os
import sys
import tempfile
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QPoint, QTimer, Qt  # noqa: E402
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import engine, prober, smart, ui  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


assert smart.preset({}) == ("video", "best", "Видео Макс.")
assert smart.preset({"smart_type": "video", "smart_video": "4320"})[2] == "Видео 8K"
assert smart.preset({"smart_type": "audio", "smart_audio": "чушь"})[1] == "mp3-320"

INFO = {"kind": "video", "url": "https://youtu.be/x", "title": "Эфир", "duration": 10,
        "thumb": None, "headers": {}, "aspect": None, "qualities": [("best", "1080p", 0)],
        "audio": True, "audio_size": 0}
asked = []
prober.probe = lambda url, settings: dict(INFO, url=url)
engine.Job.run = lambda job: asked.append(job.quality) or []

w = ui.Window()
w.missing = []
w.updating = lambda: False
w.warm_probe = lambda: None
w.show()
wait(300)
shots = os.environ.get("SHOTS")


def shot(name):
    if shots:
        w.grab().save(os.path.join(shots, name + ".png"))


w.skip_intro()
w.smart_option("smart", True)
w.smart_option("smart_video", "2160")
wait(900)
assert w.field.height() == smart.HIGH
shot("on")
drum = w.field.levels
assert drum.width() == 300 and drum.options[drum.index][0] == "2160"
QTest.mouseClick(drum, Qt.LeftButton, pos=QPoint(150 + 76, 23))  # соседняя капсула справа
wait(500)
assert w.settings["smart_video"] == "1080" and abs(drum.pos_ - drum.index) < .01
QTest.keyClick(drum, Qt.Key_Left)
wait(500)
assert w.settings["smart_video"] == "2160"
QTest.mousePress(drum, Qt.LeftButton, pos=QPoint(200, 23))
QTest.mouseMove(drum, QPoint(48, 23))
QTest.mouseRelease(drum, Qt.LeftButton, pos=QPoint(48, 23))  # протянули на два деления
wait(500)
assert w.settings["smart_video"] == "720", w.settings["smart_video"]
w.smart_option("smart_video", "2160")
wait(500)
w.input.setText("https://youtu.be/x")
w.submit()
wait(700)
assert w.state == "smart" and w.field.height() == smart.LOW
shot("wait")
wait(1500)
assert asked == ["2160"] and w.state == "home" and w.panel is None, (asked, w.state)
assert w.tasks[0].label == "Видео 4K"
shot("done")
wait(5200)
assert w.field.height() == smart.HIGH

# «Изменить» открывает окно действий и ничего не качает
w.input.setText("https://youtu.be/y")
w.submit()
w.smart_change()
wait(2300)
assert w.state == "sheet" and w.panel and len(asked) == 1
w.go_home()
wait(900)
# не одиночное видео — тоже через окно
prober.probe = lambda url, settings: {"kind": "photos", "url": url, "title": "Фото",
                                      "headers": {}, "items": [{"n": 1, "url": None, "video": False}]}
w.input.setText("https://instagram.com/p/abc")
w.submit()
wait(2300)
assert w.state == "sheet" and len(asked) == 1
w.go_home()
wait(900)
# ошибка разбора: поле снова раскрыто


def broken(url, settings):
    raise RuntimeError("нет такого")


prober.probe = broken
w.input.setText("https://youtu.be/z")
w.submit()
wait(2300)
assert w.state == "home" and w.error.text() == "нет такого" and w.field.height() == smart.HIGH
w.smart_option("smart", False)
wait(900)
assert w.field.height() == smart.LOW
shot("off")
print("smart ok")
