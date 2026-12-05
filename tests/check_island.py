"""Остров: разделы, раскрытие под курсором и перехват файла."""
import os
import sys
import tempfile
from pathlib import Path

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QEventLoop, QMimeData, QPoint, QPointF, Qt, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication([])
from lovi import island, ui  # noqa: E402


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


w = ui.Window()
w.missing = []
w.warm_probe = lambda: None
w.show()
wait(300)
w.skip_intro()
wait(900)
shots = os.environ.get("SHOTS")


def shot(name):
    if shots:
        w.grab().save(os.path.join(shots, name + ".png"))


isle = w.island
# в приложении капсула спрятана и всплывает только под брошенный файл; здесь проверяем саму капсулу
assert isle.retired and not isle.isVisible()
isle.retired = False
isle.place(*isle.area)
wait(300)
assert isle.isVisible() and isle.body() == island.REST
shot("1-rest")

# раскрытие под курсором и выбор раздела
QTest.mouseMove(isle, isle.shape().center().toPoint())
wait(800)
assert isle.opened and round(isle.body()[0]) == isle.wide
assert isle.geometry().bottom() <= w.height() and isle.x() >= 0
shot("2-open")
QTest.mouseClick(isle, Qt.LeftButton, pos=isle.item_rect(1).center().toPoint())
wait(1500)
assert w.section == 1 and not isle.opened and isle.body() == island.REST
assert not w.field_holder.isVisible() and w.soon.isVisible() and w.pick_btn.isVisible()
assert w.phrase.text == ui.SECTION_PHRASES[1]
shot("3-converter")
w.next_phrase()
assert w.phrase.text == ui.SECTION_PHRASES[1]
w.escape()
wait(900)
assert w.section == 0 and w.field_holder.isVisible() and not w.soon.isVisible()
assert abs(w.form) < .01

# «Инструменты»: витрина поверх главного, остров остаётся
assert isle.wide + 2 * island.PAD <= w.minimumWidth()
isle.set_open(True)
wait(800)
gap = isle.item_rect(island.TOOLS).left() - isle.item_rect(island.COMPRESSOR).right()
assert gap > island.GAP + 10, "перед «Инструментами» нет просвета под черту"
QTest.mouseClick(isle, Qt.LeftButton, pos=isle.item_rect(island.TOOLS).center().toPoint())
wait(1500)
assert w.section == island.TOOLS and isle.current == island.TOOLS
assert w.tools.isVisible() and isle.isVisible() and not w.pick_btn.isVisible()
shot("3-tools")
w.escape()
wait(900)
assert w.section == 0 and not w.tools.isVisible()

# файл поверх окна: две цели
path = os.path.join(home, "отпуск.mov")
Path(path).write_bytes(b"0" * 3_000_000)
data = QMimeData()
data.setUrls([QUrl.fromLocalFile(path)])
args = (Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)


def send(event):
    QApplication.sendEvent(w, event)


send(QDragEnterEvent(QPoint(300, 300), *args))
wait(700)
assert isle.hunting
target = QPointF(isle.pos()) + isle.zone_rect(1).center()
send(QDragMoveEvent(target.toPoint(), *args))
wait(300)
assert isle.over == 1
shot("4-hunt")
send(QDropEvent(target, *args))
wait(1100)
assert w.section == 2 and not isle.hunting
assert w.compressor.isVisible() and w.compressor.entry().name == "отпуск.mov" and isle.isVisible()
shot("5-compressor")

# увели файл: остров возвращается
send(QDragEnterEvent(QPoint(300, 300), *args))
send(QDragLeaveEvent())
wait(500)
assert not isle.hunting and isle.body() == island.REST

# мимо целей в загрузчике файл никуда не уходит
w.set_section(0)
send(QDragEnterEvent(QPoint(300, 300), *args))
send(QDropEvent(QPointF(40, 300), *args))
wait(600)
assert w.section == 0

# вставка ссылки из другого раздела возвращает в загрузчик
w.set_section(1)
QApplication.clipboard().setText("просто текст")
w.paste()
assert w.section == 0

# тёмная тема, узкое окно, окно действий прячет остров
w.set_theme("dark")
w.resize(720, 620)
w.set_section(1)
wait(1100)
isle.set_open(True)
wait(800)
shot("6-dark-narrow")
isle.set_open(False)
w.state = "catch"
w.home_to(0)
wait(700)
assert not isle.isVisible()
w.go_home()
wait(900)
assert isle.isVisible() and w.section == 1

assert island.describe_files([path, path]).startswith("2 файла")
print("OK")
w.close()
