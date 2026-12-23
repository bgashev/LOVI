"""Фоновая отрисовка листов PDF: без экрана и без QtPdf, на поддельном документе."""
import os
import threading
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from lovi.office.pdfrender import Renderer  # noqa: E402


class Fake:
    """Документ, который «рисует» долго и помнит, в каком потоке и в каком порядке его просили."""
    log = []
    threads = set()

    def __init__(self):
        self.path = ""

    def close(self):
        pass

    def load(self, path):
        self.path = path

    def render(self, page, size):
        Fake.threads.add(threading.get_ident())
        Fake.log.append(page)
        time.sleep(.05)
        image = QImage(size, QImage.Format_ARGB32)
        image.fill(0xFF000000 + page)
        return image


class Broken(Fake):
    def render(self, page, size):
        raise RuntimeError("нет QtPdf")


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.005)


class Background(unittest.TestCase):
    def setUp(self):
        Fake.log, Fake.threads = [], set()

    def test_draws_off_the_gui_thread(self):
        got = []
        r = Renderer(make_doc=Fake)
        r.arrived.connect(got.append)
        r.reset("a.pdf", 1)
        t0 = time.time()
        self.assertIsNone(r.get(3, 100, 140))       # сразу вернулся, не ждал рендера
        self.assertLess(time.time() - t0, .03)
        end = time.time() + 10
        while not got and time.time() < end:
            spin(.05)
        self.assertEqual(got, [3])
        self.assertIsNotNone(r.get(3, 100, 140))
        self.assertNotIn(threading.get_ident(), Fake.threads)
        r.close()

    def test_newest_first_and_low_priority_last(self):
        r = Renderer(make_doc=Fake)
        r.reset("a.pdf", 1)
        r.get(0, 50, 50)                  # этот поток возьмёт сразу
        time.sleep(.01)
        r.get(1, 50, 50)
        r.get(2, 50, 50)
        r.get(9, 50, 50, low=True)        # соседний лист «про запас»
        end = time.time() + 10            # медленная машина сборки: ждём дела, а не часов
        while len(Fake.log) < 4 and time.time() < end:
            spin(.05)
        self.assertEqual(Fake.log[0], 0)
        self.assertEqual(Fake.log[1:], [2, 1, 9])
        r.close()

    def test_stale_and_reset(self):
        r = Renderer(make_doc=Fake)
        r.reset("a.pdf", 1)
        r.get(4, 80, 80)
        spin(.3)
        self.assertIsNotNone(r.stale(4))         # другой размер — берём прежнюю картинку
        self.assertIsNone(r.get(4, 160, 160))
        r.reset("a.pdf", 2)                      # правка: старое не годится
        self.assertIsNone(r.stale(4))
        spin(.3)
        self.assertIsNone(r.stale(4))            # опоздавший результат прежней версии выброшен
        r.close()

    def test_falls_back_to_window_when_thread_fails(self):
        main = Fake()
        r = Renderer(main_doc=main, make_doc=Broken)
        r.reset("a.pdf", 1)
        r.get(0, 40, 40)
        r.get(1, 40, 40)
        r.get(2, 40, 40)
        spin(.4)
        self.assertTrue(r.broken)
        picture = r.get(5, 40, 40)               # теперь рисует само окно
        self.assertIsNotNone(picture)
        r.close()


if __name__ == "__main__":
    unittest.main()
