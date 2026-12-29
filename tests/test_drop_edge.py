"""Точка Drop у края: ползунки и рамки её не будят, файл, ссылка и текст — будят."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QObject, QPoint, QUrl, Signal
from PySide6.QtWidgets import QApplication

from lovi import dropclip, dropspot

app = QApplication.instance() or QApplication([])


class Radar(QObject):
    moved = Signal(str, float, str)
    sending, service = False, None

    def wake(self):
        pass

    rest = wake

    def isHidden(self):
        return True


class Host(QObject):
    def __init__(self):
        super().__init__()
        self.settings, self.radar = {"drop_quiet": False}, Radar()


class Edge(unittest.TestCase):
    def setUp(self):
        self.spot = dropspot.Spot(Host())
        area = app.primaryScreen().availableGeometry()
        self.near = dropspot.anchor(area, "r") - QPoint(100, 0)     # у точки справа
        self.start = self.near - QPoint(120, 0)
        self.at, self.down, self.now = self.start, False, 100.0

    def tearDown(self):
        self.spot.shutdown()

    def tick(self, at=None, down=None, wait=.05):
        self.at = self.at if at is None else at
        self.down = self.down if down is None else down
        self.now += wait
        with mock.patch.object(dropspot.QCursor, "pos", return_value=self.at), \
                mock.patch.object(dropspot, "pressed", return_value=self.down), \
                mock.patch.object(dropspot.time, "monotonic", return_value=self.now):
            self.spot.tick()

    def drag_to_edge(self):
        self.tick(self.start, True)
        self.tick(self.near)

    def test_slider_never_shows_the_drop(self):
        self.drag_to_edge()
        self.assertTrue(self.spot.probe.isVisible())      # слушаем, но ничего не рисуем
        self.assertFalse(self.spot.shown())
        self.tick(wait=1.0)
        for _ in range(10):
            self.tick(self.near + QPoint(3, 3))
        self.assertFalse(self.spot.probe.isVisible())
        self.assertFalse(self.spot.shown())
        self.assertIsNone(self.spot.goo)

    def test_a_file_opens_it(self):
        self.drag_to_edge()
        with mock.patch.object(dropspot.time, "monotonic", return_value=self.now):
            self.spot.found()                             # система впустила перетаскивание в пробник
        self.assertTrue(self.spot.shown() and self.spot.card.dot)
        self.assertFalse(self.spot.probe.isVisible())

    def test_release_forgets_and_next_drag_listens_again(self):
        self.drag_to_edge()
        self.tick(wait=1.0)
        self.tick(down=False)
        self.tick(self.start, True)
        self.tick(self.near)
        self.assertTrue(self.spot.probe.isVisible())

    def test_late_answer_after_release_is_ignored(self):
        self.drag_to_edge()
        self.tick(down=False)
        self.spot.found()
        self.assertFalse(self.spot.shown())

    def test_what_can_be_sent(self):
        def mime(text=None, url=None):
            data = QMimeData()
            if url:
                data.setUrls([QUrl(url)])
            if text is not None:
                data.setText(text)
            return data

        self.assertTrue(dropclip.can_take(mime(url="file:///tmp/a.png")))
        self.assertTrue(dropclip.can_take(mime(url="https://example.com/")))
        self.assertTrue(dropclip.can_take(mime(text="привет")))
        self.assertFalse(dropclip.can_take(mime(text="  \n")))
        inner = QMimeData()
        inner.setData("application/x-inside-the-program", b"layer")
        self.assertFalse(dropclip.can_take(inner))
        self.assertFalse(dropclip.can_take(None))


if __name__ == "__main__":
    unittest.main()
