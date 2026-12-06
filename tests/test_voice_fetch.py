import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from lovi.llm import media, store
from lovi.toolwork import Failed


class Swallower:
    """Модель, которая проглатывает хвост длинной фразы."""
    def __init__(self):
        self.said = []

    def generate(self, text, sid=0, speed=1.0):
        self.said.append(text)
        keep = len(text) if len(text) < 40 else 10
        class Out:
            sample_rate = 22050
            samples = np.ones(int(22050 * keep / 15), np.float32) * .1
        return Out()


class Voice(unittest.TestCase):
    def test_speakable_drops_markup_links_emoji(self):
        text = media.speakable("# Привет **мир** 😀 https://x.kz/a `код`")
        self.assertNotIn("**", text)
        self.assertNotIn("http", text)
        self.assertNotIn("😀", text)
        self.assertIn("мир", text)

    def test_short_chunks_and_split_on_swallow(self):
        voice = Swallower()
        long = "это длинная фраза которую модель обрезает на середине слова и молчит дальше"
        out = media.say(voice, long, 0, 1.0)
        self.assertGreater(len(voice.said), 1)   # режем и говорим по кускам
        self.assertTrue(out)

    def test_sentences_limit(self):
        for part in media.sentences("слово " * 200):
            self.assertLessEqual(len(part), 160)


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


class MusicFallback(unittest.TestCase):
    def test_vulkan_out_of_memory_retries_on_cpu(self):
        out = os.path.join(tempfile.mkdtemp(), "m.wav")
        calls = []

        def fake(line, progress, cancelled, popen=None, env=None):
            calls.append(env)
            if env is None:
                raise Failed("движок не справился: ggml_vulkan: vk::Device::allocateMemory: ErrorOutOfDeviceMemory")
            open(out, "wb").write(b"x")

        class Model(dict):
            pass

        with mock.patch.object(media, "run_engine", fake), \
                mock.patch.object(media, "find", lambda k: {"x": 1}), \
                mock.patch.object(media, "model_files", lambda s, k: {}), \
                mock.patch.object(media, "music_command", lambda *a: ["x"]):
            media.make_music(None, "k", "jazz", 30, out, lambda *_: None, lambda: False, binary="b")
        self.assertEqual(len(calls), 2)
        self.assertIn("GGML_VK_VISIBLE_DEVICES", calls[1])


def test_voicer_skips_stale_phrase():
    from lovi.llm.voicer import Voicer
    v = Voicer("/x")
    started = []
    v.start = lambda: started.append(1)
    assert v.say("привет", lambda: True) == ""
    assert not started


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
