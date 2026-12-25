"""Смена темы «Рассвет»: кромка идёт куда надо, в конце ничего не остаётся."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from lovi import dawn  # noqa: E402


class Show(unittest.TestCase):
    def test_edge_and_end(self):
        for light in (True, False):
            host, over = QWidget(), []
            host.resize(400, 300)
            host.setStyleSheet("background: #101010" if light else "background: #f0f0f0")
            host.show()
            show = dawn.Dawn(host)
            host.setStyleSheet("background: #f0f0f0" if light else "background: #101010")
            show.start(light, lambda: over.append(1))
            show.anim.pause()
            show.t = .5
            shot = show.grab().toImage()
            top, low = shot.pixelColor(5, 3).lightness(), shot.pixelColor(5, 296).lightness()
            self.assertLess(top, low)               # утро снизу; вечер сверху: светлое всегда внизу
            show.anim.resume()
            QTest.qWait(dawn.DURATION + 250)
            self.assertEqual(over, [1])
            host.close()


if __name__ == "__main__":
    unittest.main()
