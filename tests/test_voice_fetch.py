import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from lovi.llm import media, store
from lovi.toolwork import Failed


class Reconnect(unittest.TestCase):
    def test_lost_connection_is_retried(self):
        folder = Path(tempfile.mkdtemp())
        s = store.Store(folder)
        calls = []

        def once(*args):
            calls.append(1)
            if len(calls) < 3:
                raise Failed("связь оборвалась. Нажми «Продолжить»")
            return "ok"

        with mock.patch.object(s, "_fetch_once", once), mock.patch("time.sleep", lambda _: None):
            notes = []
            self.assertEqual(s._fetch("u", folder / "a", 1, "", 0, 1,
                                      lambda share, text: notes.append(text), lambda: False), "ok")
        self.assertEqual(len(calls), 3)
        self.assertTrue(any("Связь оборвалась" in n for n in notes))

    def test_other_errors_are_not_retried(self):
        s = store.Store(Path(tempfile.mkdtemp()))
        with mock.patch.object(s, "_fetch_once", side_effect=Failed("файл повреждён")) as once:
            with self.assertRaises(Failed):
                s._fetch("u", Path("a"), 1, "", 0, 1, lambda *_: None, lambda: False)
        self.assertEqual(once.call_count, 1)


if __name__ == "__main__":
    unittest.main()


class CompareZoom(unittest.TestCase):
    def test_wheel_zooms_and_resets(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtGui import QPixmap, QWheelEvent
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from lovi.toolparts import Compare
        view = Compare(None)
        view.resize(400, 300)
        view.show_pair(QPixmap(200, 100))
        up = QWheelEvent(QPointF(200, 150), QPointF(200, 150), QPoint(), QPoint(0, 120),
                         Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        view.wheelEvent(up)
        self.assertGreater(view.zoom, 1.0)
        down = QWheelEvent(QPointF(200, 150), QPointF(200, 150), QPoint(), QPoint(0, -2400),
                           Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        view.wheelEvent(down)
        self.assertEqual(view.zoom, 1.0)


class CdrVector(unittest.TestCase):
    def test_zoom_redraws_visible_part_from_pdf(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import time
        from PySide6.QtCore import QPointF, QSizeF
        from PySide6.QtGui import QColor, QPageSize, QPainter, QPdfWriter
        from PySide6.QtPdf import QPdfDocument
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from lovi.viewers import cdr
        path = os.path.join(tempfile.mkdtemp(), "a.pdf")
        writer = QPdfWriter(path)
        writer.setPageSize(QPageSize(QSizeF(200, 100), QPageSize.Millimeter))
        painter = QPainter(writer)
        painter.setBrush(QColor("red"))
        painter.drawEllipse(500, 300, 3000, 2000)
        painter.end()
        document = QPdfDocument(None)
        document.load(path)
        canvas = cdr.VectorCanvas()
        canvas.resize(800, 600)
        canvas.show()
        canvas.set(cdr.render_page(document, 0))
        canvas.use(path, 0)
        canvas.zoom_by(8, QPointF(400, 300))
        end = time.time() + 2
        while time.time() < end and canvas.detail is None:
            app.processEvents()
            time.sleep(.02)
        self.assertIsNotNone(canvas.detail)
        self.assertLessEqual(canvas.detail[0].width(), 4200)


class Catalog(unittest.TestCase):
    def test_catalog_phrases(self):
        from lovi.llm.page import CATALOG
        self.assertTrue(CATALOG.search("открой мне каталог ai моделей"))
        self.assertTrue(CATALOG.search("покажи список моделей"))
        self.assertFalse(CATALOG.search("напиши рассказ про модели одежды"))


def test_ears_reloads_model_if_forgotten():
    from lovi.llm import ears, hear
    e = ears.Ears()
    e.folder = "/x"
    ears.Ears._model = None
    made = []
    orig = hear.Recognizer
    hear.Recognizer = lambda folder: (made.append(folder) or (lambda audio: "привет"))
    try:
        assert e.recognize(None) == "привет"
        e.forget()
        assert ears.Ears._model is None
        assert e.recognize(None) == "привет" and len(made) == 2
    finally:
        hear.Recognizer = orig
        ears.Ears._model = None


def test_new_tray_icons_exist():
    from lovi import trayicon
    for key in "789ab":
        assert key in trayicon.NAMES and trayicon.clean(key) == key
        assert not trayicon.pixmap(key, 32).isNull()
