"""QR-код: чтение картинок, проверка кода и поиск на снимке экрана."""
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PIL import Image, ImageOps  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
import zxingcpp  # noqa: E402

from lovi import qreye  # noqa: E402


def code(text, size=300):
    made = zxingcpp.write_barcode(zxingcpp.BarcodeFormat.QRCode, text, 1, 1, 4)
    return Image.fromarray(made).convert("RGB").resize((size, size), Image.NEAREST)


def qt(image):
    raw = image.convert("RGBA").tobytes()
    return QImage(raw, image.width, image.height, QImage.Format_RGBA8888).copy()


class Read(unittest.TestCase):
    def test_small_dark_and_inverted(self):
        for image in (code("привет"), code("привет", 64), ImageOps.invert(code("привет"))):
            self.assertEqual(qreye.read(qt(image)), ["привет"])
        self.assertEqual(qreye.read(qt(Image.new("RGB", (200, 200), "white"))), [])

    def test_several_codes_once_each(self):
        sheet = Image.new("RGB", (900, 400), "white")
        for x, text in ((20, "a1"), (320, "b2"), (610, "a1")):
            sheet.paste(code(text, 260), (x, 60))
        self.assertEqual(sorted(qreye.read(qt(sheet))), ["a1", "b2"])

    def test_exam_is_fast_and_can_be_dropped(self):
        image = qt(code("https://lovi.voob.kz", 800))
        start = time.time()
        res = qreye.exam(image, "https://lovi.voob.kz")
        self.assertLess(time.time() - start, 2)
        self.assertEqual((len(res), sum(ok for _, ok in res)), (10, 10))
        self.assertFalse(any(ok for _, ok in qreye.exam(image, "другое")))
        self.assertIsNone(qreye.exam(image, "x", lambda: True))
        self.assertIsNone(qreye.exam("data:image/png;base64,AAAA", "x"))


class Screen(unittest.TestCase):
    def shade(self):
        sheet = Image.new("RGB", (1600, 1000), "#445566")
        sheet.paste(code("один", 200), (100, 200))
        sheet.paste(code("два", 200), (1200, 500))
        found = qreye.marks(sheet)
        self.assertEqual(len(found), 2)
        shade, got = qreye.Shade(app.primaryScreen(), qt(sheet), found), []
        shade.resize(800, 500)              # экран с масштабом 200 %: точек на снимке вдвое больше
        shade.taken.connect(got.append)
        shade.show()
        self.addCleanup(shade.close)
        return shade, got

    def test_click_on_a_code(self):
        shade, got = self.shade()
        QTest.mouseMove(shade, QPoint(650, 300))
        app.processEvents()
        QTest.mouseClick(shade, Qt.LeftButton, Qt.NoModifier, QPoint(650, 300))
        self.assertEqual(got, [["два"]])

    def test_drag_an_area_and_escape(self):
        shade, got = self.shade()
        shade.codes = []
        QTest.mousePress(shade, Qt.LeftButton, Qt.NoModifier, QPoint(40, 90))
        QTest.mouseMove(shade, QPoint(170, 220))
        app.processEvents()
        QTest.mouseRelease(shade, Qt.LeftButton, Qt.NoModifier, QPoint(170, 220))
        self.assertEqual(qreye.read(got[0]), ["один"])
        QTest.keyClick(shade, Qt.Key_Escape)
        self.assertIsNone(got[1])

    def test_only_code_is_taken_without_questions(self):
        host, got = QWidget(), []
        eye = qreye.Eye(host)
        eye.found.connect(lambda codes, note: got.append(codes))
        sheet = Image.new("RGB", (900, 600), "#223344")
        sheet.paste(code("сам", 220), (300, 200))
        real = qreye.QGuiApplication
        pix = qt(sheet)

        class One:
            def geometry(self):
                return QGuiApplication.primaryScreen().geometry()

            def grabWindow(self, _):
                return type("P", (), {"toImage": lambda s: pix.copy()})()

        qreye.QGuiApplication = type("G", (), {"screens": staticmethod(lambda: [One()])})
        try:
            eye.freeze()
        finally:
            qreye.QGuiApplication = real
        self.assertEqual((got, eye.shades), ([["сам"]], []))


if __name__ == "__main__":
    unittest.main()
