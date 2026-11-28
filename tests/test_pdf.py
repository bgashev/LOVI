"""Движок «картинки в один PDF»."""
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from lovi import pdfmaker  # noqa: E402


def boxes(path):
    data = Path(path).read_bytes()
    return [(round(float(w)), round(float(h))) for w, h in
            re.findall(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)]


class PdfTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def picture(self, name, size=(300, 200), mode="RGB", color="orange", **options):
        path = os.path.join(self.folder, name)
        Image.new(mode, size, color).save(path, **options)
        return path

    def build(self, paths, **options):
        return pdfmaker.make_pdf(paths, self.folder, "итог", **options)

    def test_order_and_page_by_photo(self):
        a = self.picture("a.png", (96, 192))
        b = self.picture("b.png", (192, 96))
        self.assertEqual(boxes(self.build([b, a]).path), [(144, 72), (72, 144)])

    def test_user_turn_adds_to_exif(self):
        exif = Image.Exif()
        exif[274] = 6
        lying = self.picture("r.jpg", (300, 100), exif=exif.tobytes())  # видна стоя
        flat = self.picture("f.png", (300, 100))
        result = self.build([lying, flat], turns=[1, 1])
        (w1, h1), (w2, h2) = boxes(result.path)
        self.assertGreater(w1, h1)
        self.assertLess(w2, h2)
        self.assertEqual([pdfmaker.turned(1, n) for n in range(5)], [1, 6, 3, 8, 1])

    def test_shrink_is_lighter_and_keeps_sheet(self):
        path = os.path.join(self.folder, "big.png")
        Image.effect_noise((3000, 2000), 60).convert("RGB").save(path)
        full = self.build([path])
        small = self.build([path], shrink="screen")
        self.assertLess(os.path.getsize(small.path) * 4, os.path.getsize(full.path))
        self.assertEqual(boxes(small.path), boxes(full.path))
        self.assertIn(b"/Width 1920", Path(small.path).read_bytes())
        self.assertLess(pdfmaker.estimate(path, "mail"), pdfmaker.estimate(path, "screen"))

    def test_shrink_never_makes_heavier(self):
        path = os.path.join(self.folder, "мал.jpg")
        Image.effect_noise((400, 300), 60).convert("RGB").save(path, quality=40)
        self.assertIn(Path(path).read_bytes(),
                      Path(self.build([path], shrink="screen").path).read_bytes())

    def test_jpeg_goes_in_untouched(self):
        path = self.picture("фото.jpg", quality=70)
        result = self.build([path])
        self.assertIn(Path(path).read_bytes(), Path(result.path).read_bytes())

    def test_rotation_swaps_page(self):
        exif = Image.Exif()
        exif[274] = 6
        path = self.picture("r.jpg", (300, 100), exif=exif.tobytes())
        width, height = boxes(self.build([path]).path)[0]
        self.assertLess(width, height)

    def test_a4_auto_turn_and_margins(self):
        wide = self.picture("w.png", (400, 100))
        tall = self.picture("t.png", (100, 400))
        result = self.build([wide, tall], page="a4", margin="normal")
        self.assertEqual(boxes(result.path), [(842, 595), (595, 842)])
        self.assertEqual(boxes(self.build([wide], page="a4", turn="port").path), [(595, 842)])

    def test_every_kind_of_image(self):
        paths = [self.picture("a.png", mode="RGBA", color=(255, 0, 0, 80)),
                 self.picture("b.png", mode="P", color=3),
                 self.picture("c.png", mode="1", color=1),
                 self.picture("d.png", mode="I;16", color=40000),
                 self.picture("e.jpg", mode="CMYK", color=(0, 80, 90, 0)),
                 self.picture("f.tif", mode="CMYK", color=(0, 80, 90, 0)),
                 self.picture("g.webp"), self.picture("h.bmp"), self.picture("i.gif")]
        result = self.build(paths)
        self.assertEqual((result.pages, result.skipped), (9, []))

    def test_multipage_tiff(self):
        path = os.path.join(self.folder, "scan.tif")
        first = Image.new("RGB", (50, 60), "red")
        first.save(path, save_all=True, append_images=[Image.new("RGB", (50, 60), "blue")] * 2)
        self.assertEqual(self.build([path]).pages, 3)
        self.assertEqual(pdfmaker.thumbnail(path)[5], 3)

    def test_broken_files_are_named(self):
        bad = os.path.join(self.folder, "bad.jpg")
        Path(bad).write_bytes(b"not a picture")
        cut = self.picture("cut.jpg", (900, 900))
        Path(cut).write_bytes(Path(cut).read_bytes()[:900])
        result = self.build([bad, self.picture("ok.png"), cut, "/нет/такого.png"])
        self.assertEqual(result.pages, 1)
        self.assertEqual([p for p, _ in result.skipped], [bad, cut, "/нет/такого.png"])

    def test_nothing_readable_leaves_no_files(self):
        bad = os.path.join(self.folder, "bad.png")
        Path(bad).write_bytes(b"x")
        with self.assertRaises(ValueError):
            self.build([bad])
        self.assertEqual(os.listdir(self.folder), ["bad.png"])

    def test_cancel_leaves_no_files(self):
        path = self.picture("a.png")
        done = []
        with self.assertRaises(pdfmaker.Cancelled):
            self.build([path, path], progress=lambda a, b: done.append(a),
                       cancelled=lambda: bool(done))
        self.assertEqual(os.listdir(self.folder), ["a.png"])

    def test_names_and_no_overwrite(self):
        path = self.picture("a.png")
        first, second = self.build([path]), self.build([path])
        self.assertEqual(os.path.basename(second.path), "итог (2).pdf")
        self.assertTrue(os.path.exists(first.path))
        self.assertEqual(pdfmaker.clean_name(' a/b:c?.pdf '), "abc")
        self.assertEqual(pdfmaker.clean_name("..."), "Документ")
        self.assertEqual(pdfmaker.clean_name("CON"), "_CON")


if __name__ == "__main__":
    unittest.main()
