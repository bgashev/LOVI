"""«Улов»: строки, действия капсулы, уход строки, поиск, клавиши."""
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from lovi import catchlist, feed

app = QApplication.instance() or QApplication([])


class Record(SimpleNamespace):
    __hash__, __eq__ = object.__hash__, object.__eq__


def task(path, title="Forever Young (Official Video)", status="done", **more):
    from collections import deque
    made = Record(url="https://youtu.be/x", title=title, label="Звук MP3", key="mp3-320", files=[path] if path else [],
                           status=status, message="", progress=0.0, detail="", speed=None, eta=None, speeds=deque(maxlen=28),
                           at=time.time(), thumb="", size=5 << 20)
    made.__dict__.update(more)
    return made


class Window(QWidget):
    def __init__(self, tasks):
        super().__init__()
        self.tasks, self.log = tasks, []
        self.catcher = QWidget(self)
        self.catcher.setGeometry(700, 10, 34, 34)
        self.resize(1000, 700)
        for name in ("open_file", "show_in_folder", "again", "cancel_task", "open_peek"):
            setattr(self, name, lambda item, name=name: self.log.append((name, item)))
        self.to_phone = lambda files: self.log.append(("to_phone", files))
        self.clear_history = lambda: self.log.append("clear")
        self.close_drawer = lambda: self.drawer.shut()
        self.drawer = feed.Feed(self)

    def forget(self, item):
        self.tasks.remove(item)
        self.drawer.fill()


def spin(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(.003)


class CatchList(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files = []
        for i in range(3):
            path = os.path.join(folder.name, f"{i}.mp3")
            open(path, "wb").close()
            self.files.append(path)
        self.tasks = [task(None, "Качаю", "run", progress=.4, key="1080")] + [task(f, f"Песня {i}") for i, f in enumerate(self.files)]
        self.window = Window(list(self.tasks))
        self.window.show()
        self.drawer = self.window.drawer
        self.drawer.open()
        end = time.monotonic() + 6
        while not self.drawer.settled and time.monotonic() < end:
            spin(.05)
        self.list = self.drawer.list
        self.addCleanup(self.window.close)

    def spot(self, item, action):
        return next(box for key, _, _, box in self.list.tray(self.list.slots[item])[1] if key == action).center().toPoint()

    def test_rows_and_actions(self):
        self.assertEqual(self.list.tasks(), self.tasks)
        song = self.tasks[1]
        for action, said in (("open", "open_file"), ("folder", "show_in_folder")):
            QTest.mouseClick(self.list, Qt.LeftButton, pos=self.spot(song, action))
            self.assertEqual(self.window.log[-1], (said, song))
        QTest.mouseClick(self.list, Qt.LeftButton, pos=self.spot(self.tasks[0], "cancel"))
        self.assertEqual(self.window.log[-1], ("cancel_task", self.tasks[0]))
        QTest.mouseClick(self.list, Qt.LeftButton, pos=self.list.cover_box(self.list.slots[self.tasks[0]]).center().toPoint())
        self.assertEqual(self.window.log[-1], ("open_peek", self.tasks[0]))

    def test_removed_row_melts_and_neighbours_slide(self):
        still = mock.patch.object(catchlist, "reduced_motion", lambda: False)    # на серверах анимации выключены
        still.start()
        self.addCleanup(still.stop)
        song, after = self.tasks[1], self.list.slots[self.tasks[2]]
        was = after.y
        QTest.mouseClick(self.list, Qt.LeftButton, pos=self.spot(song, "forget"))
        self.assertIn(song, self.list.slots)          # ещё тает
        self.assertEqual(after.y, was)
        self.assertLess(after.goal, was)
        end = time.monotonic() + 10
        while (song in self.list.slots or self.list.clock.isActive()) and time.monotonic() < end:
            spin(.05)
        self.assertNotIn(song, self.list.slots)
        self.assertAlmostEqual(after.y, after.goal)
        self.assertFalse(self.list.clock.isActive())  # всё доехало: кадры не жжём

    def test_search_and_filter(self):
        self.drawer.search.setText("песня 2")
        self.assertEqual(self.list.tasks(), [self.tasks[3]])
        self.drawer.search.setText("нет такого")
        self.assertEqual(self.list.empty[0], "Не нашлось")
        self.drawer.search.clear()
        self.drawer.tabs.select("run")
        self.assertEqual(self.list.tasks(), [self.tasks[0]])

    def test_keys(self):
        QTest.keyClick(self.list, Qt.Key_Down)
        QTest.keyClick(self.list, Qt.Key_Down)
        self.assertIs(self.list.picked, self.tasks[1])
        QTest.keyClick(self.list, Qt.Key_Return)
        self.assertEqual(self.window.log[-1], ("open_file", self.tasks[1]))

    def test_clear_asks_first(self):
        self.drawer.clear.click()
        self.assertEqual(self.window.log, [])
        self.drawer.clear.click()
        self.assertEqual(self.window.log, ["clear"])

    def test_words(self):
        self.assertEqual(catchlist.names(task(None)), "Forever Young")
        self.assertEqual(catchlist.stamp(self.tasks[1]), "MP3")
        self.assertIn("осталось 5 с", catchlist.line(task(None, status="run", eta=5)))


if __name__ == "__main__":
    unittest.main()
