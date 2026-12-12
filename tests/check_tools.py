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
from lovi.toolbox import FULL, HIDDEN, INSIDE_PHOTO, PAGES, VIEWERS  # noqa: E402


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
# три раздела, редактор и просмотрщики в своих окнах
assert len(tools.cards) == len(PAGES) + len(FULL) - len(HIDDEN) + 6 + len(VIEWERS) - 3 - len(INSIDE_PHOTO) - 1 - 1  # PDF-тройка в LOVI PDF; режимы «LOVI Фото» без своих карточек; сама «LOVI Фото» открывается карточкой просмотрщика; «LOVI PDF» теперь и страница, и просмотрщик

def fits():
    items = tools.shown()
    assert items and all(c.isVisible() and c.geometry().bottom() <= w.height() - 70 for c in items)


# на главном экране пять папок: капсулы снизу нет
root = tools.shown()
assert len(tools.tiles) == 4 and root == [*tools.tiles], root
assert not w.island.isVisible()
fits()
for tile in tools.tiles:
    tile.click()
    wait(700)
    assert tools.group and len(tools.shown()) == tile.count, tools.group
    fits()
    w.escape()
    wait(700)
    assert tools.group is None and tools.shown() == root
inside = {c.key for c in tools.cards}
from lovi.toolbox import CATEGORIES
assert inside - {"llm"} == {k for c in CATEGORIES for k in c[4]}, "инструмент без категории"
tools.tiles[1].click()
wait(500)
tools.open("voice")
wait(400)
w.escape()
wait(700)
assert tools.group == "audio" and len(tools.shown()) == 11  # назад в ту же категорию
tools.home()
wait(700)
from lovi import craft
craft.supported = lambda: True   # «LOVI PDF» как на Windows и macOS: страницей, а не окном просмотрщика
for key in [k for k in (*PAGES, *FULL) if k not in HIDDEN and k not in ("split", "join", "order")]:
    tools.open(key)
    wait(250)
    assert tools.page.key == key and tools.page.isVisible(), key
    w.escape()
    wait(700 if key == "llm" else 250)   # разговор сворачивается шторкой, это дольше
    assert tools.page is None, key
assert not errors, errors

cards = {card.key: card for card in tools.cards}
w.island.choose(4)
wait(400)
for key in ("convert", "voice", "compress", "qr"):
    cards[key].click()
assert tools.picking == ["loader", "voice", "qr"], tools.picking
w.island.choose(4)
wait(400)
assert w.settings["pins"] == ["loader", "voice", "qr"]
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
