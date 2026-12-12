"""Живые плашки чата: фразы, проводка в разговор и сами действия на настоящих файлах."""
import os
import subprocess
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi import convert, photo  # noqa: E402
from lovi.llm import cards, skills  # noqa: E402
from lovi.llm.cards import track, trim  # noqa: E402

app = QApplication.instance() or QApplication([])


def ffmpeg(*args):
    subprocess.run([convert.tool(), "-y", "-v", "error", *args], check=True, timeout=120)


def wait(done, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if done():
            return True
        time.sleep(.03)
    return False


class Page:
    def __init__(self, folder):
        self.folder, self.saved = folder, 0

    def out_folder(self):
        return self.folder

    def save_chats(self):
        self.saved += 1


class Phrases(unittest.TestCase):
    def test_phrases(self):
        cases = [
            ("включи музыку", (), [("play_music", {})]),
            ("включи музыку из загрузок", (), [("play_music", {"where": "downloads"})]),
            ("проиграй это", ("a.mp3",), [("play_music", {})]),
            ("что там качается?", (), [("torrent_status", {})]),
            ("как там мои торренты", (), [("torrent_status", {})]),
            ("что там качается?", ("a.mp3",), [("torrent_status", {})]),     # после файла в разговоре
            ("запиши экран", ("a.mp3",), [("record_screen", {})]),
            ("какая тональность у трека", ("a.mp3",), [("track_card", {})]),
            ("паспорт трека", ("a.wav",), [("track_card", {})]),
            ("обрежь это видео", ("a.mp4",), [("trim_card", {})]),
        ]
        for text, files, want in cases:
            with self.subTest(text=text):
                self.assertEqual(skills.understand(text, list(files)), want)

    def test_control_and_device_phrases(self):
        cases = [
            ("пауза", ("", "pause")), ("Поставь на паузу.", ("", "pause")),
            ("следующий трек", ("player", "next")), ("стоп запись", ("record", "stop")),
            ("останови запись экрана", ("record", "stop")), ("останови торрент", ("torrent", "pause")),
            ("выключи музыку", ("player", "pause")),
        ]
        for text, (card, action) in cases:
            with self.subTest(text=text):
                self.assertEqual(skills.understand(text, ["a.mp3"]),
                                 [("card_control", {"card": card, "action": action})])
        for text in ("продолжи", "стоп", "пауза в переговорах — это приём?", "следующий пункт"):
            self.assertNotIn("card_control", [k for k, _ in skills.understand(text, [])], text)
        for text in ("включи вебкамеру", "сделай телефон вебкой"):
            self.assertEqual(skills.understand(text, ["a.mp3"]), [("open_tool", {"tool": "webcam"})], text)
        self.assertEqual(skills.understand("подключи тачпад", []), [("open_tool", {"tool": "touchpad"})])
        self.assertEqual(skills.understand("запиши это окно", []), [("record_screen", {"what": "window"})])
        self.assertEqual(skills.understand("вырежи середину", ["a.mp3"]), [("trim_card", {})])

    def test_old_requests_stay(self):
        self.assertEqual(skills.understand("обрежь с 0:10 по 0:20", ["a.mp4"])[0][0], "trim")
        self.assertNotIn(("play_music", {}), skills.understand("убери голос из этого трека", ["a.mp3"]))
        self.assertEqual(skills.understand("как включить музыку?", []), [])


class Actions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.video = os.path.join(cls.dir, "clip.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=8", "-f", "lavfi",
               "-i", "sine=frequency=330:duration=8", "-pix_fmt", "yuv420p", "-shortest", cls.video)
        cls.silent = os.path.join(cls.dir, "mute.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=6", "-pix_fmt", "yuv420p", cls.silent)
        cls.photo = os.path.join(cls.dir, "photo.jpg")
        image = QImage(640, 420, QImage.Format_RGB32)
        p = QPainter(image)
        shade = QLinearGradient(0, 0, 640, 420)
        shade.setColorAt(0, QColor("#1b3a5c"))
        shade.setColorAt(1, QColor("#e8a15a"))
        p.fillRect(image.rect(), shade)
        p.end()
        image.save(cls.photo)

    def test_cut_joined_and_separate(self):
        parts = [(1.0, 2.5), (4.0, 6.0)]
        for name, path in (("with sound", self.video), ("silent", self.silent)):
            with self.subTest(name=name):
                info = convert.probe(path)
                folder = tempfile.mkdtemp()
                one = trim.cut(path, parts, True, folder, info, lambda v: None, lambda: False)
                self.assertEqual(len(one), 1)
                self.assertAlmostEqual(convert.probe(one[0])["duration"], 3.5, delta=.3)
                many = trim.cut(path, parts, False, folder, info, lambda v: None, lambda: False)
                self.assertEqual(len(set(many)), 2)

    def test_key_helpers(self):
        self.assertEqual(track.camelot("Am"), "8A")
        self.assertEqual(track.camelot("C"), "8B")
        self.assertEqual(track.moved("Am", 2), "Bm")
        self.assertEqual(track.moved("C/E", -1), "B/D#" if "D#" in track.harmony.NAMES else "B/Eb")
        self.assertEqual(track.main_key([[0, 10, "Am", "sure"], [10, 14, "C", "sure"]]), "Am")

    def test_every_card_opens(self):
        page = Page(tempfile.mkdtemp())
        trimmed = cards.build("trim", {"files": [self.video]}, page)
        self.assertTrue(wait(lambda: trimmed.strip.shots and trimmed.strip.levels))
        trimmed.add()
        trimmed.cut()
        self.assertTrue(wait(lambda: trimmed.cut_key.isEnabled()))
        self.assertTrue(os.path.isfile(trimmed.made["out"]))

        developed = cards.build("develop", {"files": [self.photo]}, page)
        self.assertTrue(wait(lambda: developed.compare.after is not None))
        developed.auto()
        developed.turn()
        developed.square()
        self.assertTrue(wait(lambda: not developed.busy))
        developed.save()
        self.assertTrue(wait(lambda: developed.save_key.isEnabled()))
        self.assertEqual(len([n for n in os.listdir(page.folder) if n.startswith("photo")]), 1)
        self.assertEqual(photo.neutral()["ex"], 0)

        for name, made in (("player", {"files": []}), ("trim", {"files": ["нет.mp4"]}),
                           ("develop", {"files": []}), ("track", {"files": []})):
            with self.subTest(empty=name):
                self.assertIsNotNone(cards.build(name, made, page))


if __name__ == "__main__":
    unittest.main()
