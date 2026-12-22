"""Движение, которое сообщает: рой по файлу, полёт слов, работа на файле, провисшая нить."""
import math
import os
import sys
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])

from lovi import ui
from lovi.llm import chain, deed, flight, page as chat, shapes, swarm
from lovi.llm.plaque import Plaque

STEPS = [["download", {}], ["remove_voice", {}], ["piano_notes", {}]]


def run_card(state):
    return {"kind": "tool", "title": "x", "state": "run" if state == "live" else "fail", "plan": STEPS, "files": [],
            "notes": [], "at": 1, "chain": [{"key": "download", "state": "done"},
                                            {"key": "remove_voice", "state": state, "error": "Не хватило памяти"},
                                            {"key": "piano_notes", "state": "wait"}]}


class Shapes(unittest.TestCase):
    def test_file_kinds(self):
        for name, want in (("a.mp3", "sound"), ("a.MP4", "video"), ("a.jpg", "photo"), ("a.pdf", "sheet"),
                           ("a.xlsx", "table"), ("a.zip", "zip")):
            self.assertEqual(shapes.of([name]), "file:" + want)
        self.assertEqual(shapes.of([], "скачай https://youtu.be/x"), "file:link")
        self.assertEqual((shapes.of([], "привет"), shapes.of(["a.xyz"])), ("", ""))

    def test_every_shape_fits_and_stays_out_of_chooser(self):
        for name in shapes.LINES:
            key = "file:" + name
            self.assertNotIn(key, [form for form, *_ in swarm.FORMS])
            for count in (600, 130, 36):
                spots = [swarm.SHAPES[key](i, count, 1.0) for i in range(count)]
                self.assertEqual(len({(round(x, 5), round(y, 5)) for x, y, _ in spots}), count)
                self.assertLess(max(math.hypot(x, y) for x, y, _ in spots), 1.6)

    def test_cloud_goes_there_and_back(self):
        cloud = swarm.Cloud(60)
        list(cloud.spots(70))
        cloud.sign = "file:sound"
        list(cloud.spots(70))
        self.assertEqual(cloud.form, "file:sound")
        cloud.sign = ""
        list(cloud.spots(70))
        self.assertEqual(cloud.form, swarm.CHOSEN)


class Flights(unittest.TestCase):
    def test_words_that_mattered(self):
        said = "Сожми ролик до 25 мб и вытащи звук"
        found = flight.pieces(said, [("compress", {"target_mb": 25.0}), ("convert", {"format": "MP3"})])
        self.assertEqual(found, [("Сожми", 0), ("до 25 мб", 0), ("вытащи", 1)])
        self.assertIn(("jpg", 0), flight.pieces("нужен jpg", [("convert", {"format": "JPG"})]))
        self.assertLessEqual(len(flight.pieces("сожми " * 30, [("compress", {})] * 8)), flight.MOST)

    def test_flies_from_bubble_to_card(self):
        window = ui.Window()
        self.addCleanup(window.close)
        window.resize(1000, 760)
        window.show()
        window.skip_intro()
        window.open_target("llm")
        page = window.findChild(chat.LlmPage)
        page.new_chat()
        page.show()
        mine = page.place(chat.Message("user", "сожми до 25 мб"))
        made = {"kind": "tool", "title": "Сжимаю", "key": "compress", "state": "run", "files": [], "notes": []}
        card = page.place(chat.Message("assistant", made=made, page=page))
        QTest.qWait(200)
        layer = flight.launch(page, mine, card.plaque, "сожми до 25 мб", [("compress", {"target_mb": 25.0})])
        self.assertEqual([words for words, *_ in layer.flights], ["сожми", "до 25 мб"])
        first, second = (start for _, start, _ in layer.flights)
        self.assertGreater(second.left(), first.left())
        gone = []
        layer.destroyed.connect(lambda *_: gone.append(1))
        QTest.qWait(layer.whole + 300)
        self.assertEqual(gone, [1])


def lively(test, module):
    """На сборочных машинах анимации системы бывают выключены: здесь проверяем именно движение."""
    patch = mock.patch.object(module, "reduced_motion", return_value=False)
    patch.start()
    test.addCleanup(patch.stop)


class Deeds(unittest.TestCase):
    def setUp(self):
        lively(self, deed)

    def test_picture_sound_and_plain_bar(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            photo = os.path.join(folder, "фото.png")
            image = QImage(400, 300, QImage.Format_RGB32)
            image.fill(QColor("#3377aa"))
            image.save(photo)
            for key, src, kind in (("compress", photo, "squeeze"), ("upscale", photo, "sharp"),
                                   ("remove_background", photo, "scan"), ("clean_voice", "a.mp3", "sound"),
                                   ("compress", "a.mp4", ""), ("pack", photo, "")):
                card = Plaque({"kind": "tool", "title": "x", "key": key, "state": "run", "files": [], "notes": [],
                               "src": src})
                self.assertEqual(card.deed.kind, kind, key)
                self.assertEqual(card.bar.isVisibleTo(card.line), not kind)
                self.assertEqual(card.deed.isVisibleTo(card.line), bool(kind))
                card.resize(460, 260)
                for share in (0, .4, 1):
                    card.progress(share, "")
                    card.deed.shown = share
                    self.assertFalse(card.deed.grab().isNull())
                card.show_made(dict(card.last, state="done"))
                self.assertFalse(card.line.isVisibleTo(card))

    def test_quiet_system(self):
        with mock.patch.object(deed, "reduced_motion", return_value=True):
            self.assertFalse(deed.Deed().begin("clean_voice", "a.mp3"))


class Rope(unittest.TestCase):
    def setUp(self):
        lively(self, chain)

    def test_sags_on_failure_and_pulls_back(self):
        card = chain.Thread(run_card("live"))
        card.show()
        step = card.steps[1]
        card.show_made(run_card("err"))
        QTest.qWait(1100)
        self.assertAlmostEqual(step.slack, 1.0, places=2)
        self.assertFalse(card.grab().isNull())
        card.show_made(run_card("live"))
        QTest.qWait(900)
        self.assertAlmostEqual(step.slack, 0.0, places=2)

    def test_history_shows_it_already_slack(self):
        self.assertEqual(chain.Thread(run_card("err")).steps[1].slack, 1.0)


if __name__ == "__main__":
    unittest.main()
