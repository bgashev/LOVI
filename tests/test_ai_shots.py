"""LOVI AI: фото и видео в разговоре показываются картинкой и открываются крупно."""
import os
import subprocess
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from lovi import convert  # noqa: E402
from lovi.llm import lens, page, shots  # noqa: E402


class Shots(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.photos = []
        for n, size in enumerate(((1600, 900), (600, 1200), (300, 300))):
            path = os.path.join(self.folder, f"фото {n}.jpg")
            Image.new("RGB", size, (200, 40 * n, 60)).save(path)
            self.photos.append(path)
        self.host = QWidget()
        self.host.resize(900, 600)
        self.host.show()
        self.addCleanup(self.host.close)

    def until(self, done, ms=8000):
        for _ in range(ms // 40):
            if done():
                return True
            app.processEvents()     # qWait не пускает к работе сторонний поток, поэтому ждём сном
            time.sleep(.04)
        return False

    def album(self, paths):
        album = shots.Album(paths)
        album.setParent(self.host)
        album.show()
        return album

    def test_one_photo_keeps_its_shape(self):
        for path, tall in ((self.photos[0], False), (self.photos[1], True)):
            album = self.album([path])
            self.assertTrue(self.until(lambda: not album.shots[0].image.isNull()))
            self.assertEqual(album.height() > album.width(), tall)
            self.assertEqual(album.size(), album.shots[0].size())

    def test_video_frame_and_length(self):
        path = os.path.join(self.folder, "ролик.mp4")
        subprocess.run([convert.tool(), "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:d=12:r=5", path], check=True)
        album = self.album([path, self.photos[0]])
        shot = album.shots[0]
        self.assertTrue(self.until(lambda: not shot.image.isNull()))
        self.assertEqual((shot.kind, round(shot.long)), ("video", 12))
        shot.grab()

    def test_broken_and_missing_do_not_crash(self):
        bad = os.path.join(self.folder, "сломан.png")
        with open(bad, "wb") as file:
            file.write(b"no")
        album = self.album([bad, "/нет/такого.jpg"])
        self.assertTrue(self.until(lambda: not album.shots[0].asked))
        album.grab()
        album.shots[1].click()
        self.assertFalse(self.host.findChildren(shots.Look))

    def test_look_turns_and_closes(self):
        album = self.album(self.photos)
        self.until(lambda: not any(s.asked for s in album.shots))
        album.shots[1].click()
        look = self.host.findChildren(shots.Look)[0]
        QTest.qWait(420)
        self.assertEqual(look.geometry(), self.host.rect())
        QTest.keyClick(look, Qt.Key_Right)
        QTest.keyClick(look, Qt.Key_Right)
        self.assertEqual(look.paths[look.at], self.photos[0])
        self.assertTrue(self.until(lambda: look.image.width() > shots.SMALL))      # крупно — резкая, а не растянутая маленькая
        look.grab()
        QTest.keyClick(look, Qt.Key_Escape)
        QTest.qWait(420)
        self.assertFalse(any(x.isVisible() for x in self.host.findChildren(shots.Look)))

    def test_message_shows_pictures_and_keeps_other_files(self):
        said = page.Message("user", "собери", "", f"📎 фото 0.jpg  📎 смета.xlsx  📎 удалённое.png")
        said.show_pictures([self.photos[0], "/нет/смета.xlsx", "/нет/удалённое.png"])
        self.assertEqual(said.album.paths, [self.photos[0]])
        self.assertEqual([c.name for c in said.chips if not c.isHidden()], ["смета.xlsx", "удалённое.png"])

    def test_icons_exist(self):
        for name in ("left", "right", "open", "close", "fit", "image", "video"):
            self.assertIn(name, lens.ICONS)


if __name__ == "__main__":
    unittest.main()
