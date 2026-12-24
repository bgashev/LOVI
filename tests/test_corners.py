"""Скруглённые углы окон — со сглаживанием; съехавшие карточки и дёрганье кнопок плеера."""
import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from lovi import frame, shadow
from lovi.widgets import T, window_shape


class Filled(QWidget):
    """Как окна LOVI: сами заливают весь прямоугольник."""

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor("white"))


class Corners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_way_by_system(self):
        self.assertEqual(frame.corner_way(False, "win32", 19045), "smooth")
        self.assertEqual(frame.corner_way(False, "win32", 22631), "smooth")
        self.assertEqual(frame.corner_way(True, "win32", 22631), "system")
        self.assertEqual(frame.corner_way(True, "win32", 19045), "mask")
        self.assertEqual(frame.corner_way(True, "darwin"), "smooth")
        for build in (19045, 22631):        # плеер не ждёт скругления от системы
            self.assertEqual(frame.corner_way(True, "win32", build, rim=True), "rim")
        self.assertEqual(frame.corner_way(True, "darwin", rim=True), "smooth")

    def test_edge_is_antialiased(self):
        window = Filled()
        # проверяется наш способ: на Windows 11 (и на сборочной машине) углы гладит сама система
        with mock.patch.object(frame, "corner_way", return_value="smooth"):
            frame.prepare_corners(window, 20)
        window.resize(200, 150)
        window.show()
        frame.round_corners(window, False)
        QApplication.processEvents()
        # свой холст с прозрачностью: grab() на Windows отдаёт картинку без альфа-канала
        image = QImage(window.size(), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        window.render(image, QPoint(), QRegion(), QWidget.DrawChildren)
        alpha = [image.pixelColor(x, y).alpha() for x in range(20) for y in range(20)]
        window.close()
        self.assertEqual(alpha[0], 0)
        self.assertTrue(any(10 < a < 245 for a in alpha), "край без полутонов — это маска")


class Player(unittest.TestCase):
    """Углы плеера на Windows: маска окна, а поверх её зубцов — гладкая кайма в окне тени."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def window(self):
        from lovi.viewers.player import Viewer
        with mock.patch.object(frame, "corner_way", return_value="rim"):
            window = Viewer()
        self.addCleanup(window.close)
        if getattr(window, "halo", None) is None:       # на Linux тени нет
            window.halo = shadow.Halo(window)
            window.installEventFilter(shadow.Follower(window, window.halo))
        window.resize(700, 520)
        window.show()
        QApplication.processEvents()
        window.halo.follow()
        QApplication.processEvents()
        return window

    def picture(self, widget):
        image = QImage(widget.size(), QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        widget.render(image, QPoint(), QRegion(), QWidget.DrawChildren)
        return image

    def test_rim_hides_every_tooth_of_the_mask(self):
        window = self.window()
        halo, mask, r = self.picture(window.halo), window.mask(), window.corner_radius
        w, h, partly = window.width(), window.height(), 0
        shape = window_shape(QRectF(window.rect()), r)
        for near_x in range(r):
            for near_y in range(r):
                for x, y in ((near_x, near_y), (w - 1 - near_x, near_y),
                             (near_x, h - 1 - near_y), (w - 1 - near_x, h - 1 - near_y)):
                    over = halo.pixelColor(x + shadow.REACH, y + shadow.REACH).alpha()
                    if mask.contains(QPoint(x, y)):     # окно видно только целиком внутри дуги
                        self.assertTrue(shape.contains(QRectF(x, y, 1, 1)), (x, y))
                    elif shape.contains(QRectF(x, y, 1, 1)):    # срезано лишнее — закрыто каймой
                        self.assertGreaterEqual(over, 250, (x, y))
                    else:
                        partly += 60 < over < 240
        self.assertGreater(partly, 20, "край без полутонов")
        for point in (QPoint(r + 12, 0), QPoint(0, h // 2), QPoint(w - 1, h // 2)):
            self.assertTrue(mask.contains(point))       # прямые стороны маска не трогает
            self.assertEqual(halo.pixelColor(point + QPoint(shadow.REACH, shadow.REACH)).alpha(), 0)

    def test_colour_follows_what_is_playing(self):
        window = self.window()
        self.assertEqual(window.halo.rim(), T["bg"])
        window.path, window.sound = "film.mp4", False
        window.arrange()
        self.assertEqual(window.halo.rim(), "#000000")      # над видео окно чёрное
        window.path, window.sound = "song.mp3", True
        window.arrange()
        self.assertEqual(window.halo.rim(), T["bg"])
        window.path = None

    def test_whole_screen_is_square(self):
        window = self.window()
        self.assertFalse(window.mask().isEmpty())
        for grow in (window.showMaximized, window.showFullScreen):
            grow()
            QApplication.processEvents()
            self.assertTrue(window.mask().isEmpty())
            window.showNormal()
            QApplication.processEvents()
            self.assertFalse(window.mask().isEmpty())

    def test_rim_does_not_lag_behind_the_window(self):
        window = self.window()
        window.move(window.pos() + QPoint(37, 21))      # без оборота цикла событий
        self.assertEqual(window.halo.pos(), window.pos() - QPoint(shadow.REACH, shadow.REACH))

    def test_mini_player_and_back(self):
        window = self.window()
        window.path, window.sound = "song.mp3", True
        window.enter_mini()
        QApplication.processEvents()
        self.assertFalse(window.halo.isVisible())
        window.leave_mini()
        QApplication.processEvents()
        self.assertTrue(window.halo.isVisible())
        self.assertFalse(window.mask().isEmpty())
        window.path = None


class StillButtons(unittest.TestCase):
    def test_hover_does_not_move_neighbours(self):
        QApplication.instance() or QApplication([])
        from lovi.editor.controls import IconButton
        button = IconButton("play", "Следующий", still=True)
        button.step(1.0)
        self.assertEqual(button.width(), button.H)


if __name__ == "__main__":
    unittest.main()
