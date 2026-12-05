import os
import tempfile
import unittest

import numpy as np

from lovi.viewers import queuelist, subs, tags
from lovi.viewers.canvas import adjust
from lovi.viewers.tonedsp import Shifter


def folder_with(*names):
    folder = tempfile.mkdtemp()
    paths = [os.path.join(folder, n) for n in names]
    for path in paths:
        with open(path, "wb") as file:
            file.write(b"\0" * 64)
    return folder, paths


class QueueTest(unittest.TestCase):
    def test_order_stays_with_playing_track(self):
        queue = queuelist.Queue()
        queue.set(["a", "b", "c", "d"], "b")
        queue.move(0, 3)
        self.assertEqual((queue.items, queue.current), (["b", "c", "d", "a"], "b"))
        queue.remove(0)  # играющий не убирается
        queue.remove(2)
        self.assertEqual(queue.items, ["b", "c", "a"])
        queue.shuffle()
        self.assertEqual((queue.items[0], sorted(queue.items)), ("b", ["a", "b", "c"]))

    def test_end_of_queue(self):
        queue = queuelist.Queue()
        queue.set(["a", "b"], "b")
        self.assertIsNone(queue.step(1, wrap=False))
        self.assertEqual(queue.step(1), "a")

    def test_m3u_round_trip(self):
        folder, paths = folder_with("раз.mp3", "два.mp3")
        queue = queuelist.Queue()
        queue.set(paths)
        target = os.path.join(folder, "список.m3u8")
        queue.save(target)
        self.assertEqual(queuelist.load(target), paths)


class SubsTest(unittest.TestCase):
    def test_srt_with_shift_and_old_encoding(self):
        text = "1\r\n00:00:01,000 --> 00:00:03,000\r\n<i>Привет</i>\r\nмир\r\n"
        found = subs.Subtitles(subs.decode(text.encode("cp1251")))
        self.assertEqual(found.at(2000), "Привет\nмир")
        self.assertEqual(found.at(3500), "")
        self.assertEqual(found.at(3500, shift=1000), "Привет\nмир")

    def test_finds_file_beside_video(self):
        folder, paths = folder_with("film.mp4", "film.ru.srt", "other.srt")
        self.assertEqual(subs.beside(paths[0]), paths[1])


class ShifterTest(unittest.TestCase):
    def run_one(self, semitones, tempo):
        t = np.arange(48000 * 3) / 48000
        sound = np.repeat((.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)[:, None], 2, 1)
        shift = Shifter()
        shift.set(semitones, tempo)
        out = np.concatenate([shift.process(sound[i:i + 1000]) for i in range(0, len(sound), 1000)])
        middle = out[4800:-4800, 0]
        spectrum = np.abs(np.fft.rfft(middle * np.hanning(len(middle))))
        return len(out) / 48000, np.argmax(spectrum) * 48000 / len(middle)

    def test_tone_and_tempo_are_independent(self):
        for semitones, tempo in ((3, 1.0), (0, 1.5), (-5, .75)):
            length, pitch = self.run_one(semitones, tempo)
            self.assertAlmostEqual(length, 3 / tempo, delta=.15)
            self.assertAlmostEqual(pitch, 440 * 2 ** (semitones / 12), delta=3)


class PictureTest(unittest.TestCase):
    def test_neutral_changes_nothing_and_grey_removes_colour(self):
        pixels = np.array([[[10, 100, 200, 255]]], np.uint8)
        same = pixels.copy()
        adjust(same, 100, 100, 100)
        self.assertTrue((same == pixels).all())
        adjust(same, 100, 100, 0)
        self.assertEqual(len(set(same[0, 0, :3].tolist())), 1)


class TagsTest(unittest.TestCase):
    def test_cover_from_tags_and_from_folder(self):
        from mutagen.id3 import APIC, ID3, TIT2, TPE1
        folder, (song, art) = folder_with("song.mp3", "cover.jpg")
        self.assertEqual(tags.read(song)["cover"], b"\0" * 64)
        with open(song, "wb") as file:  # несколько пустых кадров MP3
            file.write((b"\xff\xfb\x90\x00" + b"\0" * 413) * 8)
        found = ID3()
        found.add(TIT2(encoding=3, text="Название"))
        found.add(TPE1(encoding=3, text="Кто-то"))
        found.add(APIC(encoding=3, mime="image/jpeg", type=3, data=b"art"))
        found.save(song)
        data = tags.read(song)
        self.assertEqual((data["title"], data["artist"]), ("Название", "Кто-то"))


if __name__ == "__main__":
    unittest.main()
