"""Помощники плеера: главы, паузы, громкость, слова, отметки, повтор отрезка, пропуск тишины, таймер."""
import os
import subprocess
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())

from PySide6.QtWidgets import QApplication

from lovi import convert
from lovi.viewers import listen, subs


def ff(*args):
    subprocess.run([convert.tool(), "-v", "quiet", "-y", *args], check=True)


def film(folder):
    path, meta = os.path.join(folder, "film.mp4"), os.path.join(folder, "meta.txt")
    with open(meta, "w", encoding="utf-8") as file:
        file.write(";FFMETADATA1\n" + "".join(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={a}\nEND={b}\ntitle={t}\n"
                                              for a, b, t in ((0, 4000, "Начало"), (4000, 9000, "Дорога\\; ночь"), (9000, 14000, "Финал"))))
    ff("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=14", "-f", "lavfi", "-i",
       "sine=440:d=14,volume='if(between(t,5,8),0,1)':eval=frame", "-i", meta, "-map_metadata", "2", "-map", "0:v", "-map", "1:a",
       "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", path)
    return path


class Learn(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def test_file_tells_chapters_silence_and_level(self):
        path = film(self.folder)
        self.assertEqual(listen.chapters(path), [(0, "Начало"), (4000, "Дорога; ночь"), (9000, "Финал")])
        (a, b), = listen.silences(path)
        self.assertAlmostEqual(a, 5180, delta=120)
        self.assertAlmostEqual(b, 7820, delta=120)
        loud, calm = os.path.join(self.folder, "loud.wav"), os.path.join(self.folder, "calm.wav")
        ff("-f", "lavfi", "-i", "anoisesrc=a=.9:d=4", loud)
        ff("-f", "lavfi", "-i", "anoisesrc=a=.02:d=4", calm)
        self.assertLess(listen.loudness(loud), .6)
        self.assertEqual(listen.loudness(calm), 1.0)

    def test_lrc(self):
        found = listen.lrc("[ti:x]\n[00:01.50]Раз\n[00:05.00][00:15.00]Припев\n[00:09.00]<00:09.00>Два <00:09.80>три\n[00:12.00]\n")
        self.assertEqual([r[:3] for r in found.rows], [(1500, 5000, "Раз"), (5000, 9000, "Припев"), (9000, 12000, "Два три"), (15000, 21000, "Припев")])
        self.assertEqual(found.rows[2][3], [["Два", 9000, 9800], ["три", 9800, 10400]])
        self.assertEqual(found.at(10000), "Два три")

    def test_lyrics_from_tags(self):
        from mutagen.id3 import ID3, SYLT, USLT
        path = os.path.join(self.folder, "a.mp3")
        ff("-f", "lavfi", "-i", "sine=300:d=2", path)
        self.assertIsNone(listen.lyrics(path))
        tags = ID3()
        tags.add(USLT(encoding=3, lang="rus", desc="", text="Строка раз\nСтрока два"))
        tags.save(path)
        found = listen.lyrics(path)
        self.assertFalse(found.timed)
        self.assertEqual([r[2] for r in found.rows], ["Строка раз", "Строка два"])
        tags.add(SYLT(encoding=3, lang="rus", format=2, type=1, desc="", text=[("а", 100), ("б", 900), ("в", 1500)]))
        tags.save(path)
        self.assertEqual(listen.lyrics(path).starts, [100, 900, 1500])

    def test_words_make_subtitles(self):
        words = [[w, n * .4, n * .4 + .3] for n, w in enumerate("Привет, это проверка. Дальше идёт вторая фраза подлиннее, и она тоже влезает.".split())]
        found = listen.rows(words)
        self.assertEqual(found.rows[0][2], "Привет, это проверка.")
        self.assertTrue(all(a[1] <= b[0] for a, b in zip(found.rows, found.rows[1:])))
        again = subs.Subtitles(found.srt())
        self.assertEqual([c[2].replace("\n", " ") for c in again.cues], [r[2] for r in found.rows])

    def test_ass(self):
        text = ("[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
                "Dialogue: 0,0:00:01.50,0:00:03.00,Main,,0,0,0,,{\\i1}Привет,\\Nмир\nDialogue: 0,0:00:04.00,0:00:05.00,Main,,0,0,0,,{\\p1}m 0 0 l 9 9\n")
        self.assertEqual(subs.Subtitles(text).cues, [(1500, 3000, "Привет,\nмир")])


class Screen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        from lovi import widgets
        if hasattr(widgets, "load_fonts"):
            widgets.load_fonts()
        cls.path = film(tempfile.mkdtemp())

    def wait(self, ready, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not ready():
            self.app.processEvents()
            time.sleep(.01)
        return ready()

    def setUp(self):
        from lovi.viewers.player import Viewer
        self.v = Viewer()
        self.v.memory.clear()
        self.v.resize(1100, 700)
        self.v.show()
        self.v.load(self.path)
        self.assertTrue(self.wait(lambda: self.v.player.duration() > 0 and self.v.chapters))

    def tearDown(self):
        self.v.shutdown()
        self.v.close()

    def shot(self, name):
        if os.environ.get("SHOT"):
            self.app.processEvents()
            self.v.grab().save(os.environ["SHOT"] + name + ".png")

    def test_marks_and_chapters(self):
        v = self.v
        v.player.pause()
        v.player.setPosition(6000)
        self.assertTrue(self.wait(lambda: abs(v.player.position() - 6000) < 300))
        v.add_mark()
        v.add_mark()                                    # второй раз на том же месте не ставим
        self.assertEqual([r[2] for r in v.places.rows], [False, False, True, False])
        self.assertEqual(len(v.deck.wave.ticks), 3)     # самое начало точкой не помечаем
        v.open_page("marks")
        self.shot("marks")
        v.next_place(1)
        self.assertTrue(self.wait(lambda: abs(v.player.position() - 9000) < 300))
        v.drop_mark(v.marks()[0][0])
        self.assertEqual(v.marks(), [])

    def test_words_follow_and_become_subtitles(self):
        v = self.v
        v.player.pause()
        words = [[w, .5 + n * .5, .9 + n * .5] for n, w in enumerate(
            "Дорога уходит в ночь. Фонари считают шаги, и город молчит. Мы дойдём до утра. Свет уже близко, просто держись рядом.".split())]
        v.hearing_path = v.path
        v.heard((words, False), "", False)
        self.assertIs(v.subs, v.lines)
        v.open_page("words")
        v.player.setPosition(4200)
        self.assertTrue(self.wait(lambda: v.words.now >= 1))
        self.wait(lambda: not v.words.motion.isActive(), 3)
        self.shot("words")
        self.assertTrue(v.canvas.words)
        got = []
        v.words.seek.connect(got.append)
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        _, top, high, _ = v.words.laid[0]
        QTest.mouseClick(v.words, Qt.LeftButton, Qt.NoModifier, QPoint(20, round(top + high / 2 - v.words.scroll)))
        self.assertEqual(got, [500])

    def test_piece_repeats_and_silence_is_skipped(self):
        v = self.v
        v.breaks, v.memory["skip"] = [(5180, 7820)], True
        v.player.setPosition(4900)
        self.assertTrue(self.wait(lambda: v.player.position() > 7700))
        v.memory["skip"] = False
        v.ab = (1000, 1600)
        v.player.setPosition(1300)
        self.assertTrue(self.wait(lambda: 900 < v.player.position() < 1290))
        v.toggle_ab()
        self.assertIsNone(v.ab)

    def test_volume_levels_and_sleep(self):
        v = self.v
        v.volume.setValue(80)
        v.set_gain(.5)
        self.assertAlmostEqual(v.audio.volume(), .4, delta=.01)
        v.remember()
        self.assertEqual(v.memory["volume"], .8)        # помним ползунок, а не приглушённое
        v.set_gain(1.0)
        v.sleep_slider.setValue(1)
        self.shot_page("hear")
        v.sleep_at = time.monotonic() + 5
        v.doze()
        self.assertLess(v.audio.volume(), .25)
        v.sleep_at = time.monotonic() - 1
        v.doze()
        self.assertIsNone(v.sleep_at)
        self.assertAlmostEqual(v.audio.volume(), .8, delta=.01)

    def shot_page(self, name):
        self.v.open_page(name)
        self.shot(name)

    def test_peek_shows_the_frame(self):
        v = self.v
        v.look_ahead(.7)
        self.assertTrue(self.wait(lambda: v.peek.image is not None and not v.peek.image.isNull()))
        self.assertEqual(v.peek.name, "Финал")
        if os.environ.get("SHOT"):
            v.peek.grab().save(os.environ["SHOT"] + "peek.png")
            v.open_page("subs")
            self.shot("subs")
        v.look_ahead(-1)
        self.assertFalse(v.peek.isVisible())


if __name__ == "__main__":
    unittest.main()
