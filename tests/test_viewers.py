import io
import os
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402

from lovi import shellmenu, viewers  # noqa: E402
from lovi.viewers import cdrfile  # noqa: E402


def picture(kind, size=(64, 48)):
    out = io.BytesIO()
    Image.new("RGB", size, "red").save(out, kind)
    return out.getvalue()


class Kinds(unittest.TestCase):
    def test_every_kind_is_found_by_extension(self):
        self.assertEqual(viewers.kind_of("a/Фото.JPG"), "photo")
        self.assertEqual(viewers.kind_of("x.mp3"), "player")
        self.assertEqual(viewers.kind_of("x.mkv"), "player")
        self.assertEqual(viewers.kind_of("x.pdf"), "pdf")
        self.assertEqual(viewers.kind_of("x.cdr"), "cdr")
        self.assertIsNone(viewers.kind_of("x.exe"))

    def test_view_request_travels_between_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "док с пробелом.pdf")
            Path(path).write_bytes(b"1")
            wanted = shellmenu.request(["LOVI.exe", "--view", path])
            self.assertEqual(wanted, (shellmenu.VIEW, [path]))
            self.assertEqual(shellmenu.unpack(shellmenu.pack(wanted)), wanted)


class Cdr(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def path(self, data):
        path = os.path.join(self.folder.name, "a.cdr")
        Path(path).write_bytes(data)
        return path

    def test_new_file_gives_pages_in_order_and_version(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as box:
            box.writestr("content/riffData.cdr", b"RIFF\0\0\0\0CDRHvrsn")
            box.writestr("previews/thumbnail.png", picture("PNG", (10, 10)))
            for number in (10, 2, 1):
                box.writestr(f"previews/page{number}.png", picture("PNG", (number * 10, 10)))
        found = cdrfile.read(self.path(out.getvalue()))
        self.assertEqual(found["version"], "CorelDRAW X7")
        widths = [Image.open(io.BytesIO(data)).width for data in found["images"]]
        self.assertEqual(widths, [10, 20, 100])

    def test_only_a_thumbnail(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as box:
            box.writestr("metadata/thumbnails/thumbnail.bmp", picture("BMP"))
        self.assertEqual(len(cdrfile.read(self.path(out.getvalue()))["images"]), 1)

    def test_old_file_gives_the_stored_bitmap(self):
        disp = struct.pack("<I", 8) + picture("BMP")[14:]
        chunk = b"DISP" + struct.pack("<I", len(disp)) + disp + b"\0" * (len(disp) & 1)
        body = b"CDR9vrsn" + struct.pack("<I", 2) + b"\0\0" + chunk
        found = cdrfile.read(self.path(b"RIFF" + struct.pack("<I", len(body)) + body))
        self.assertEqual(found["version"], "CorelDRAW 9")
        self.assertEqual(Image.open(io.BytesIO(found["images"][0])).size, (64, 48))

    def test_junk_is_refused(self):
        for junk in (b"", b"hello world, not corel", b"PK\x03\x04broken"):
            with self.assertRaises(ValueError):
                cdrfile.read(self.path(junk))
        short = b"RIFF\x10\0\0\0CDR9DISP\xff\xff\xff\x7f"
        self.assertEqual(cdrfile.read(self.path(short))["images"], [])


class Eq(unittest.TestCase):
    def level(self, gains, frequency):
        import numpy as np
        from lovi.viewers.eqdsp import Equalizer
        eq = Equalizer(48000)
        eq.set(gains)
        wave = (.1 * np.sin(2 * np.pi * frequency * np.arange(48000) / 48000)).astype(np.float32)
        sound = np.stack([wave, wave], 1)
        out = np.concatenate([eq.process(sound[i:i + 1254]) for i in range(0, 48000, 1254)])
        self.assertEqual(out.shape, sound.shape)
        self.assertLess(np.abs(np.diff(out[8000:, 0])).max(), .5)  # без щелчков на стыках
        return 20 * np.log10(np.sqrt((out[8000:, 0] ** 2).mean()) / np.sqrt((wave ** 2).mean()))

    def test_flat_keeps_level_and_bands_work(self):
        self.assertAlmostEqual(self.level((0,) * 7, 1000), 0, delta=.2)
        self.assertAlmostEqual(self.level((0, 0, 0, -12, 0, 0, 0), 1000), -12, delta=1.5)
        bass = (12, 0, 0, 0, 0, 0, 0)  # с запасом от перегруза: подъём 12 − 7,2
        self.assertAlmostEqual(self.level(bass, 60) - self.level(bass, 6000), 12, delta=2.5)


class Pdf(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        import pikepdf
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.source = os.path.join(self.folder.name, "a.pdf")
        document = pikepdf.new()
        for width in (200, 210, 220):
            document.add_blank_page(page_size=(width, 300))
        document.save(self.source)

    def widths(self, path):
        import pikepdf
        with pikepdf.open(path) as document:
            return [int(page.mediabox[2]) for page in document.pages]

    def test_edits_never_touch_the_source(self):
        from lovi.viewers.pdf import Edits
        edits = Edits(self.source)
        self.addCleanup(edits.close)
        edits.move(0, 1)
        self.assertEqual(self.widths(edits.current), [210, 200, 220])
        edits.move(2, -1)
        self.assertEqual(self.widths(edits.current), [210, 220, 200])
        edits.remove(1)
        self.assertEqual(self.widths(edits.current), [210, 200])
        edits.insert(self.source, 0)
        self.assertEqual(self.widths(edits.current), [210, 200, 210, 220, 200])
        out = os.path.join(self.folder.name, "part.pdf")
        edits.extract([3, 0], out)
        self.assertEqual(self.widths(out), [220, 210])
        for bad in (lambda: edits.move(0, -1), lambda: edits.move(4, 1)):
            with self.assertRaises(ValueError):
                bad()
        while edits.undo():
            pass
        self.assertFalse(edits.changed)
        self.assertEqual(self.widths(self.source), [200, 210, 220])

    def test_stamp_lands_where_clicked_on_turned_pages(self):
        from PySide6.QtCore import QRectF, QSize
        from PySide6.QtGui import QColor
        from PySide6.QtPdf import QPdfDocument
        from lovi.viewers.pdf import Edits
        edits = Edits(self.source)
        self.addCleanup(edits.close)
        for turns in range(4):
            if turns:
                edits.turn(0)
            document = QPdfDocument()
            document.load(edits.current)
            size = document.pagePointSize(0)
            document.close()
            edits.stamp(0, QRectF(20, 30, 40, 40),
                        lambda p, box: p.fillRect(box, QColor("#FF0000")),
                        (size.width(), size.height()))
            document = QPdfDocument()
            document.load(edits.current)
            image = document.render(0, QSize(int(size.width()), int(size.height())))
            inside, outside = image.pixelColor(40, 50), image.pixelColor(90, 120)
            document.close()
            self.assertEqual((inside.red(), inside.green(), inside.alpha()), (255, 0, 255), turns)
            self.assertNotEqual((outside.red(), outside.green(), outside.alpha()), (255, 0, 255))
            edits.undo()

    def test_page_numbers(self):
        from lovi.viewers.pdf import parse_pages
        self.assertEqual(parse_pages("1-3, 5", 6), [0, 1, 2, 4])
        self.assertEqual(parse_pages("2,2", 3), [1])
        for bad in ("0", "4", "3-1", "a", ""):
            self.assertEqual(parse_pages(bad, 3), [], bad)


if __name__ == "__main__":
    unittest.main()
