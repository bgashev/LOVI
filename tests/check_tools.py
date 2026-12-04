"""Витрина инструментов: каждый экран открывается, три нижних пункта выбираются."""
import os
import sys
import tempfile
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
errors = []
sys.excepthook = lambda *a: (errors.append(a), sys.__excepthook__(*a))
from lovi import ui  # noqa: E402
from lovi.island import TOOLS  # noqa: E402
from lovi.toolbox import PAGES  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


w = ui.Window()
w.missing = []
w.warm_probe = lambda: None
w.resize(720, 620)
w.show()
wait(300)
w.skip_intro()
wait(900)
w.set_section(TOOLS)
wait(900)
tools = w.tools
assert len(tools.cards) == len(PAGES) + 4  # три раздела и QR в своём окне
assert all(card.geometry().bottom() <= w.height() - 70 for card in tools.cards)
for key in PAGES:
    tools.open(key)
    wait(250)
    assert tools.page.key == key and tools.page.isVisible(), key
    w.escape()
    wait(250)
    assert tools.page is None, key
assert not errors, errors

cards = {card.key: card for card in tools.cards}
w.island.choose(4)
wait(400)
for key in ("convert", "voice", "compress", "order"):
    cards[key].click()
assert tools.picking == ["loader", "voice", "order"], tools.picking
w.island.choose(4)
wait(400)
assert w.settings["pins"] == ["loader", "voice", "order"]
w.island.choose(1)
wait(900)
assert w.section == TOOLS and tools.page.key == "voice" and w.island.current == 1
w.island.choose(TOOLS)
wait(900)
assert tools.page is None and w.island.current == TOOLS
cards["convert"].click()
wait(900)
assert w.section == 1 and w.island.current == TOOLS
assert not errors, errors
print("OK")
os._exit(0)
