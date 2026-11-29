"""«Что сделать после»: луна у кнопок, выбор действия, отсчёт и отмена.
Настоящие сон и выключение не выполняются: вместо них записывается название действия."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
home = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["XDG_CONFIG_HOME"] = os.environ["APPDATA"] = home
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])

from lovi import after, engine, prober, typeface, ui  # noqa: E402

typeface.load()


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(test, limit=30):
    end = time.time() + limit
    while not test():
        assert time.time() < end, "не дождались"
        wait(50)


info = {"kind": "video", "url": "https://youtu.be/x", "title": "Тест", "duration": 40,
        "thumb": None, "headers": {}, "aspect": 16 / 9, "audio": True, "audio_size": 0,
        "qualities": [("1080", "1080p", 27 * 1048576)]}
prober.probe = lambda url, settings: dict(info, url=url)
step = threading.Semaphore(0)


def run(job):
    step.acquire()
    path = os.path.join(home, "v.mp4")
    Path(path).write_bytes(b"0")
    return [path]


engine.Job.run = run
w = ui.Window()
w.missing = []
w.updating = lambda: False
w.warm_probe = lambda: None
done = []
a = w.after
a.perform = lambda key: done.append(key) or True
w.show()
wait(300)
w.skip_intro()
wait(900)
shots = os.environ.get("SHOTS")


def shot(name):
    if shots:
        w.grab().save(os.path.join(shots, name + ".png"))


def start():
    w.input.setText("https://youtu.be/x")
    w.submit()
    until(lambda: w.state == "sheet")
    wait(1500)
    w.act.click()
    wait(1500)


def pick(index):
    QTest.mouseClick(a.moon, Qt.LeftButton)
    wait(400)
    assert a.menu.isVisible() and w.rect().contains(a.menu.card.toRect()), a.menu.card
    shot("menu")
    QTest.mouseClick(a.menu, Qt.LeftButton, pos=a.menu.row(index).center().toPoint())
    wait(600)
    assert not a.menu.isVisible()


def finish():
    step.release()
    until(lambda: not a.busy)
    wait(700)


assert not a.moon.isVisible()
start()
assert a.moon.isVisible() and a.moon.width() == after.HIGH
act = w.act.rect().translated(w.act.mapTo(w, QPoint()))
assert not a.moon.geometry().intersects(act) and w.rect().contains(a.moon.geometry())
shot("download")
pick(2)  # выключить
assert a.key == "off" and a.moon.width() > 100 and w.rect().contains(a.moon.geometry())
shot("download-armed")
finish()
assert a.key == "none" and a.toast.isVisible() and a.toast.counting and not done
assert a.toast.left() > 27
shot("countdown")
w.escape()  # Esc отменяет
assert not a.toast.isVisible() and not done

# отсчёт дошёл до конца: действие выполнено ровно один раз
w.go_home()
wait(700)
start()
pick(1)
finish()
a.toast.end = time.monotonic()
wait(300)
assert done == ["sleep"] and not a.toast.isVisible()

# отменённая работа ничего не выполняет, выбор сбрасывается
w.go_home()
wait(700)
start()
pick(2)
w.current.stop()
step.release()
wait(900)
assert a.key == "none" and not a.toast.isVisible() and done == ["sleep"]

# новая работа во время отсчёта: отсчёт снят, выбор ждёт дальше
a.busy, a.key = False, "none"
a.fire("off")
w.go_home()
wait(700)
start()
assert not a.toast.isVisible() and a.key == "off"
w.go_home()  # ушли с экрана загрузки: луна переезжает в шапку
wait(900)
assert a.moon.isVisible() and a.moon.y() < 20
for button in (w.theme_btn, w.hist_btn, w.gear_btn):
    assert not a.moon.geometry().intersects(button.geometry())
shot("header")
finish()
assert a.toast.counting
a.toast.stop()
a.cancelled()

# мелодия и команды системы
assert Path(after.chime_file()).stat().st_size > 100_000
assert after.command("off", "win32") == ["shutdown", "/s", "/t", "0"]
assert after.command("sleep", "darwin") == ["pmset", "sleepnow"]
print("ПОСЛЕ OK")
w.close()
