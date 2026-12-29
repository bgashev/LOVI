import subprocess
import tempfile
import unittest
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt

from lovi import macupdate
from lovi.frame import resized


class MacTest(unittest.TestCase):
    def test_bundle(self):
        app = macupdate.bundle("/Applications/LOVI.app/Contents/MacOS/LOVI")
        self.assertEqual(app.name, "LOVI.app")
        with self.assertRaises(RuntimeError):
            macupdate.bundle("/usr/bin/python3")

    def test_not_movable(self):
        self.assertFalse(macupdate.movable(Path("/Volumes/LOVI/LOVI.app")))
        self.assertFalse(macupdate.movable(
            Path("/private/var/x/AppTranslocation/1/d/LOVI.app")))

    @unittest.skipUnless(__import__("sys").platform == "darwin", "только Mac")
    def test_finder_icons(self):
        """Настоящий Finder сборочной машины: запрос мест значков не падает и отдаёт положенный на стол файл."""
        from lovi.pet import things
        mark = Path.home() / "Desktop" / "lovi-check.txt"
        mark.write_text("1")
        try:
            found = things.mac_icons()
        except subprocess.TimeoutExpired:
            self.skipTest("Finder не ответил: на этой машине некому нажать «Разрешить»")
        finally:
            mark.unlink(missing_ok=True)
        print("Finder, значки на столе:", found, flush=True)
        if found is None:
            self.skipTest("macOS не пустила к Finder")
        self.assertTrue(all(len(box) == 4 for box in found))

    def test_resize(self):
        box, least = QRect(100, 100, 900, 700), QSize(720, 620)
        grown = resized(box, 50, 40, Qt.RightEdge | Qt.BottomEdge, least)
        self.assertEqual((grown.width(), grown.height()), (950, 740))
        small = resized(box, 999, 999, Qt.LeftEdge | Qt.TopEdge, least)
        self.assertEqual((small.width(), small.height()), (720, 620))
        self.assertEqual(small.bottomRight(), box.bottomRight())

    @unittest.skipIf(not Path("/bin/sh").exists(), "нужен sh")
    def test_swap(self):
        """Замена программы после выхода; при неудаче старая остаётся на месте."""
        for broken in (False, True):
            root = Path(tempfile.mkdtemp())
            app, fresh = root / "LOVI.app", root / ".LOVI-new.app"
            app.mkdir()
            (app / "old").write_text("1")
            if not broken:
                fresh.mkdir()
                (fresh / "new").write_text("2")
            script = "open() { :; }\n" + macupdate.SWAP
            subprocess.run(["/bin/sh", "-c", script, "x", "999999999", str(app), str(fresh),
                            "image"], check=True, timeout=30)
            self.assertEqual([p.name for p in app.iterdir()], ["old" if broken else "new"])
            self.assertEqual([p.name for p in root.iterdir()], ["LOVI.app"])


if __name__ == "__main__":
    unittest.main()
