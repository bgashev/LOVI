"""Снимки основных экранов на Mac (подставные данные, без сети)."""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.getcwd())
os.environ["LOVI_DATA"] = tempfile.mkdtemp()

from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi import engine, prober  # noqa: E402
from lovi.ui import Window  # noqa: E402

out = sys.argv[1]
app = QApplication([])
app.setStyle("Fusion")
engine.fetch_image = lambda url, headers=None: b""
entries = [{"id": f"v{i}", "title": f"Ролик номер {i} с довольно длинным названием",
            "duration": 200 + i} for i in range(20)]
window = Window()
window.missing = []
window.settings["theme"] = "dark"
window.resize(936, 640)
window.apply_theme(False)
window.show()
window.skip_intro()
QTest.qWait(1500)


def shot(name):
    window.grab().save(f"{out}/{name}.png")


shot("home")
window.toggle_settings()
QTest.qWait(1500)
shot("settings")
window.escape()
QTest.qWait(900)


def slow(url, settings):
    time.sleep(6)  # не держит интерпретатор, окно продолжает двигаться
    return engine.describe_playlist(url, {"title": "Вечерний плейлист", "entries": entries})


prober.probe = slow
window.input.setText("https://youtube.com/playlist?list=PLx")
window.submit()
QTest.qWait(3500)
shot("waiting")
QTest.qWait(6000)
shot("playlist")
window.showMinimized()
QTest.qWait(1500)
print("свёрнуто:", window.isMinimized(), flush=True)
window.showNormal()
QTest.qWait(1500)
window.toggle_max()
QTest.qWait(1500)
print("развёрнуто:", window.isMaximized(), window.size(), flush=True)
os._exit(0)
