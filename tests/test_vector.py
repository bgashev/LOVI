"""Растр в вектор: палитра без близнецов, фон убирается только снаружи, SVG в размер оригинала."""
import os
import tempfile
import unittest

from PIL import Image, ImageDraw

from lovi import vectorize


def logo():
    image = Image.new("RGB", (240, 160), (255, 255, 255))
    draw = ImageDraw.Draw(image)
    draw.ellipse((40, 20, 160, 140), fill=(232, 89, 48))
    draw.ellipse((75, 55, 125, 105), fill=(255, 255, 255))
    draw.rectangle((180, 40, 220, 120), fill=(28, 26, 24))
    return image.convert("RGBA")


class Vector(unittest.TestCase):
    def test_palette_finds_three_inks(self):
        flat, used = vectorize.flatten(vectorize.prepared(logo()), "logo")
        self.assertEqual(len(used), 3, used)

    def test_black_and_white(self):
        _, used = vectorize.flatten(vectorize.prepared(logo()), "bw")
        self.assertEqual(sorted(used), ["#100e0c", "#ffffff"])

    def test_backdrop_keeps_inner_white(self):
        out = vectorize.drop_backdrop(logo())
        self.assertEqual(out.getpixel((2, 2))[3], 0)
        self.assertEqual(out.getpixel((100, 80))[3], 255)  # белое внутри кольца остаётся

    def test_svg_keeps_size(self):
        flat, _ = vectorize.flatten(vectorize.prepared(logo()), "logo")
        svg = vectorize.trace(flat, "logo", 2, (240, 160))
        self.assertIn('width="240" height="160" viewBox="0 0 ', svg)
        self.assertGreaterEqual(vectorize.count_paths(svg), 3)
        self.assertNotIn("<image", svg)

    def test_pdf_is_curves(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        import pikepdf
        flat, _ = vectorize.flatten(vectorize.prepared(logo()), "logo")
        path = os.path.join(tempfile.mkdtemp(), "a.pdf")
        vectorize.write_pdf(vectorize.trace(flat, "logo", 2, (240, 160)), path)
        with pikepdf.open(path) as pdf:
            page = pdf.pages[0]
            self.assertEqual([round(float(v)) for v in page.mediabox], [0, 0, 180, 120])
            self.assertEqual(list(page.images.keys()), [])


if __name__ == "__main__":
    unittest.main()
