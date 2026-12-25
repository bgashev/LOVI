"""Окно меняет размер бесшовно: ничего не летит вдогонку, а анимации не ждут фоновой работы."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage, QPixmap
from PySide6.QtWidgets import QApplication, QWidget

from lovi import shadow, ui
from lovi.llm import edges

app = QApplication.instance() or QApplication([])


def spin(ready, seconds=5):
    end = time.monotonic() + seconds
    while not ready() and time.monotonic() < end:
        app.processEvents()
        time.sleep(.004)
    return ready()


class Seamless(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {"LOVI_DATA": folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        self.window = ui.Window()
        self.addCleanup(self.window.close)
        self.window.resize(1100, 760)
        self.window.show()
        self.window.skip_intro()
        app.processEvents()

    def places(self):
        found = {}
        for item in self.window.findChildren(QWidget):
            if item.isVisible() and not item.parentWidget().objectName() == "dropdown":
                spot = item.mapTo(self.window, item.rect().topLeft())
                found[item] = (spot.x(), spot.y(), item.width(), item.height())
        return found

    def test_nothing_flies_after_resize(self):
        window = self.window
        window.set_section(ui.TOOLS)
        window.tools.enter("photo")
        window.taskdock.kept.keys = ['convert', 'loader']           # капсула открытых инструментов в шапке
        window.taskdock.refresh(time.monotonic())
        spin(lambda: False, .8)
        self.assertTrue(window.taskdock.button.isVisible())
        for size in ((1700, 1000), (1100, 760)):
            window.resize(*size)
            app.processEvents()
            line = window.tools.drop_line
            self.assertIsNone(line.anim)                            # точка раздела уже под своим словом
            self.assertLess(abs((line.left + line.right) / 2 - line.goal), .01)
            before = self.places()
            spin(lambda: False, .5)
            after = self.places()
            flown = {type(w).__name__: (before[w], after[w]) for w in before if w in after and before[w] != after[w]}
            self.assertEqual(flown, {})

    def test_zoom_ends_with_the_window_back(self):
        window = self.window
        window.halo = shadow.Halo(window)
        window.toggle_max()
        self.assertTrue(spin(lambda: window.zoom is None))
        self.assertEqual(window.windowOpacity(), 1.0)
        self.assertTrue(window.isMaximized())
        window.toggle_max()
        self.assertTrue(window.zoom)
        window.halo.follow()
        self.assertFalse(window.halo.isVisible())                   # пока окно летит, тени нет
        self.assertTrue(spin(lambda: window.zoom is None))
        self.assertEqual(window.windowOpacity(), 1.0)
        spin(lambda: False, .5)


class Blur(unittest.TestCase):
    def test_colour_survives_and_edge_melts(self):
        flat = QPixmap(200, edges.DEEP)
        flat.fill(QColor("#ece5da"))
        for layer in edges.Edges.blurred(flat):
            self.assertEqual(layer.size(), flat.size())
            seen = layer.toImage().convertToFormat(QImage.Format_ARGB32).pixelColor(100, 40)
            for got, want in zip(seen.getRgb(), QColor("#ece5da").getRgb()):
                self.assertLessEqual(abs(got - want), 2)
        self.assertEqual(sum(edges.CURVE[0][1]), 0)                 # у самого края ничего не остаётся
        self.assertEqual(edges.CURVE[-1][1], [1, 0, 0, 0])          # внутри — чёткий текст
        for _, part in edges.CURVE:
            self.assertLessEqual(sum(part), 1.0001)


if __name__ == "__main__":
    unittest.main()
