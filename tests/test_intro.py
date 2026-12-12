import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi import intro

app = QApplication.instance() or QApplication([])


class IntroTest(unittest.TestCase):
    def test_nothing_touches_the_canvas_edge(self):
        """Всё, что дошло до края холста, на экране выглядит обрезанным."""
        widget = intro.Intro(None, lambda x, y, w, h, k: self.shape(x, y, w, h))
        widget.timer.stop()
        for step in range(0, 41):
            t = intro.LEAVE * step / 40
            image = widget.scene(t)
            w, h = image.width(), image.height()
            edge = [(x, y) for x in range(w) for y in (0, h - 1)]
            edge += [(x, y) for y in range(h) for x in (0, w - 1)]
            self.assertFalse(any(image.pixelColor(x, y).alpha() for x, y in edge), f"t={t:.2f}")
        widget.deleteLater()

    @staticmethod
    def shape(x, y, w, h):
        from PySide6.QtGui import QPainterPath
        path = QPainterPath()
        path.addEllipse(x - w / 2, y - h / 2, w, h)
        return path


if __name__ == "__main__":
    unittest.main()
