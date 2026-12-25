"""Откуда открыл, там и работаешь: просмотрщики страницами программы и отдельными окнами."""
import os
import subprocess
import tempfile
import time
import unittest
import zipfile

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen", QTWEBENGINE_DISABLE_SANDBOX="1", LOVI_QUIET="1")
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
app = QApplication.instance() or QApplication([])
from lovi import engine, opened, ui, viewers
from lovi.island import COMPRESSOR, TOOLS


def spin(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.processEvents()
        time.sleep(.005)


class Inside(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.photo, cls.zip, cls.song, cls.film = (os.path.join(cls.dir, n) for n in ("Фото.png", "Архив.zip", "Песня.wav", "Фильм.mp4"))
        image = QImage(400, 300, QImage.Format_RGB32)
        image.fill(QColor("#c03050"))
        image.save(cls.photo)
        with zipfile.ZipFile(cls.zip, "w") as z:
            z.write(cls.photo, "внутри.png")
        ff = [engine.ffmpeg_path(), "-v", "error", "-y"]
        subprocess.run([*ff, "-f", "lavfi", "-i", "sine=440:d=30", cls.song], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "color=red:s=320x180:d=30:r=25", "-f", "lavfi", "-i", "sine=300:d=30", "-shortest", "-pix_fmt", "yuv420p", cls.film], check=True)
        cls.w = ui.Window()
        cls.w.gate = False
        cls.w.show()
        cls.w.skip_intro()
        spin(.4)
        cls.w.go_home() if cls.w.state != "home" else None

    def tearDown(self):
        for window in list(self.w.viewers.values()):
            window.returning = False
            window.close()
        while self.w.tools.page:
            self.w.tools.back(False)

    def windows(self):
        return [k for k, v in self.w.viewers.items() if v.isVisible()]

    def test_from_the_shelf_everything_opens_inside(self):
        self.w.set_section(TOOLS)
        for key in ("viewplayer", "viewcdr", "viewarchive", "viewtorrent"):
            self.w.tools.open(key)
            spin(.1)
            self.assertEqual(self.w.tools.page.key, key)
            self.assertEqual(self.windows(), [])
            page = self.w.tools.page
            self.assertTrue(page.viewer.isVisible(), (key, page.isVisible(), self.w.isVisible(), self.w.tools.isVisible(), self.w.state, page.viewer.isHidden()))
            self.assertFalse(page.viewer.isWindow())
            self.assertTrue(page.rect().contains(page.viewer.geometry()))
            self.assertFalse(page.viewer.drops.isVisible())            # вторых кнопок окна нет
            head = page.viewer.header
            if head.parentWidget() is page:
                self.assertFalse(head.geometry().intersects(page.out_btn.geometry()))
            self.w.tools.back()
            self.assertIsNone(self.w.tools.page)

    def test_file_from_system_opens_in_its_window(self):
        self.w.set_section(COMPRESSOR)
        for path, kind in ((self.photo, "photo"), (self.zip, "archive"), (self.song, "player")):
            self.w.view([path])
            spin(.2)
            self.assertIn(kind, self.windows())
            self.assertTrue(self.w.viewers[kind].isWindow())
        self.assertEqual(self.w.section, COMPRESSOR)                    # главное окно не трогали

    def test_back_returns_where_it_was(self):
        self.w.set_section(COMPRESSOR)
        viewers.open_here(self.w, "photo", self.photo)
        spin(.2)
        self.assertEqual((self.w.section, self.w.tools.page.key), (TOOLS, "lookphoto"))
        self.w.tools.back()
        self.assertEqual(self.w.section, COMPRESSOR)
        self.w.set_section(TOOLS)
        self.w.tools.open("metro")
        viewers.open_here(self.w, "archive", self.zip)
        spin(.3)
        self.w.tools.escape()
        self.assertEqual(self.w.tools.page.key, "metro")
        self.w.tools.back()
        self.assertIsNone(self.w.tools.page)

    def test_file_inside_a_viewer_stays_on_its_side(self):
        self.w.set_section(COMPRESSOR)
        here = viewers.open_here(self.w, "archive", self.zip)
        here.show_other("photo", self.photo)
        spin(.1)
        self.assertEqual((self.w.tools.page.key, self.windows()), ("lookphoto", []))
        self.w.tools.back()
        self.assertEqual(self.w.tools.page.key, "viewarchive")
        self.w.tools.back()
        self.assertEqual(self.w.section, COMPRESSOR)                    # цепочка размоталась до начала
        apart = viewers.open_viewer(self.w, "archive", self.zip)
        apart.show_other("photo", self.photo)
        spin(.1)
        self.assertEqual(sorted(self.windows()), ["archive", "photo"])

    def test_music_goes_on_and_film_waits(self):
        here = viewers.open_here(self.w, "player", self.song)
        spin(3, lambda: here.player.duration() > 0)
        self.assertTrue(self.w.tools.page.playing())
        self.w.tools.back()
        self.assertTrue(here.home.playing())
        look = opened.Opened(self.w)
        look.keys = ["viewplayer"]
        self.assertEqual(look.state("viewplayer").note, "Играет")
        here = viewers.open_here(self.w, "player", self.film)
        spin(3, lambda: here.player.duration() > 0 and here.path == self.film)
        self.assertTrue(here.home.playing())
        self.w.tools.back()
        self.assertFalse(here.home.playing())

    def test_moves_out_and_in_on_the_same_second(self):
        here = viewers.open_here(self.w, "player", self.film)
        spin(3, lambda: here.player.duration() > 0)
        here.player.setPosition(12000)
        here.player.pause()
        page = here.home
        window = page.out()
        self.assertIsNone(self.w.tools.page)
        self.assertIsNone(here.path)                                    # файл внутри отпущен
        spin(3, lambda: window.player.position() >= 11500)
        self.assertAlmostEqual(window.player.position(), 12000, delta=600)
        self.assertFalse(window.player.isPlaying())
        window.go_inside()
        self.assertEqual((self.w.tools.page.key, self.windows()), ("viewplayer", []))
        spin(3, lambda: here.player.position() >= 11500)
        self.assertAlmostEqual(here.player.position(), 12000, delta=600)

    def test_full_screen_from_inside_comes_back(self):
        here = viewers.open_here(self.w, "photo", self.photo)
        spin(.2)
        here.toggle_full()
        spin(.3)
        window = self.w.viewers["photo"]
        self.assertTrue(window.isFullScreen())
        window.toggle_full()
        spin(.5)
        self.assertEqual((self.w.tools.page.key, self.windows()), ("lookphoto", []))
        self.assertEqual(here.path, self.photo)

    def test_mini_player_frees_the_program(self):
        here = viewers.open_here(self.w, "player", self.song)
        spin(3, lambda: here.player.duration() > 0)
        here.enter_mini()
        self.assertIsNone(self.w.tools.page)
        self.assertTrue(here.mini.isVisible() and here.home.playing())
        here.mini.close()
        spin(.2)
        self.assertEqual(self.w.tools.page.key, "viewplayer")
        self.assertIsNone(here.mini)

    def test_closing_from_dispatcher_lets_the_file_go(self):
        here = viewers.open_here(self.w, "player", self.song)
        spin(1, lambda: here.player.duration() > 0)
        look = opened.Opened(self.w)
        look.look()
        self.assertEqual(look.keys, ["viewplayer"])
        look.close("viewplayer")
        self.assertNotIn("viewplayer", self.w.tools.pages)
        self.assertIsNone(here.path)


if __name__ == "__main__":
    unittest.main()
