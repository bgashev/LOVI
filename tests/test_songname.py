"""Названия песен без мусора из имён скачанных файлов."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi import songname


class Names(unittest.TestCase):
    def test_real_files(self):
        for name, want in (
                ("Alphaville - Forever Young ~Official Video [t1TcDHrkQYg] audio-mp3 — ноты.pdf", ("Forever Young", "Alphaville")),
                ("Bruno_Mars_-_Versace_on_the_Floor_Official_Music_Video_-FyjEnoIgTM_audio-mp3.mp3", ("Versace on the Floor", "Bruno Mars")),
                ("Marco_Mengoni_-_Ti_ho_voluto_bene_veramente_Videoclip_ARqpqyA49y0_audio-mp3.mp3", ("Ti ho voluto bene veramente", "Marco Mengoni")),
                ("Moments_In_Time_DIvOXEaOFY0_audio-mp3.mp3", ("Moments In Time", "")),
                ("OneRepublic - Apologize (Official Video) [HD].mp4", ("Apologize", "OneRepublic")),
                ("Кино - Группа крови (2019 Remaster) (минус).mp3", ("Группа крови", "Кино")),
                ("Моя песня.mp3", ("Моя песня", ""))):
            self.assertEqual(songname.split(name), want, name)

    def test_honest_names_stay(self):
        for name in ("Imagination", "Video Killed The Radio Star", "Transatlantic", "Clair de Lune", "1979", "Live Forever", "HD", "Соната K. 545",
                     "Queen - Live Aid (Wembley)"):
            self.assertEqual(songname.tidy(name), name)
        self.assertEqual(songname.short("/a/Песня [abcDEF12345].mp3"), "Песня.mp3")
        self.assertEqual(songname.short("/a/Договор — правка.docx"), "Договор — правка.docx")


if __name__ == "__main__":
    unittest.main()
