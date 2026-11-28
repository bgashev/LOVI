import io
import os
import subprocess
import tempfile
import unittest
import zlib

import pikepdf
from PIL import Image, ImageChops, ImageStat
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtPdf import QPdfDocument

from lovi import compress, convert, engine, pdfmaker


def photo(width=1800, height=1200, mode="RGB"):
    """«Фотография»: плавные переходы и зерно, хорошо реагирует на качество."""
    base = Image.merge("RGB", [Image.linear_gradient("L").rotate(a).resize((width, height))
                               for a in (0, 90, 180)])
    noise = Image.effect_noise((width, height), 28).convert("RGB")
    return Image.blend(base, noise, .25).convert(mode)


def render(path, page=0):
    """Страница PDF глазами того же движка, что рисует предпросмотр в программе."""
    document = QPdfDocument(None)
    try:
        assert document.load(path) == QPdfDocument.Error.None_, path
        size = (document.pagePointSize(page) * .5).toSize()
        shown = document.render(page, size)
        sheet = QImage(size, QImage.Format_RGBA8888)
        sheet.fill(Qt.white)
        painter = QPainter(sheet)
        painter.drawImage(0, 0, shown)
        painter.end()
        data = bytes(sheet.constBits())
        return Image.frombytes("RGBA", (sheet.width(), sheet.height()), data).convert("RGB")
    finally:
        document.close()


def difference(a, b):
    return sum(ImageStat.Stat(ImageChops.difference(a, b.resize(a.size))).mean) / 3


class PdfCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.folder = self.temp.name

    def tearDown(self):
        self.temp.cleanup()

    def make(self, count=3):
        paths = []
        for number in range(count):
            path = os.path.join(self.folder, f"{number}.jpg")
            photo().save(path, quality=96, dpi=(300, 300))
            paths.append(path)
        return pdfmaker.make_pdf(paths, self.folder, "album", page="a4").path

    def test_pdf_hits_target_and_keeps_pages(self):
        path = self.make()
        source = compress.load(path)
        self.assertEqual(source.pages, 3)
        self.assertEqual(source.curve, sorted(source.curve))
        self.assertLess(source.curve[0], source.size * .2)
        target = source.size // 5
        k = compress.level_for([source], target)
        result = compress.compress(source, k, self.folder, limit=target)
        self.assertEqual(result.error, "")
        self.assertLessEqual(result.size, target * 1.005)
        self.assertGreater(result.size, target * .5)
        self.assertIn("(сжатый)", result.path)
        with pikepdf.open(result.path) as pdf:
            self.assertEqual(len(pdf.pages), 3)
        self.assertLess(difference(render(path), render(result.path)), 12)

    def test_preview_is_the_same_as_result(self):
        source = compress.load(self.make(2))
        shown = compress.preview(source, .25, 1)
        result = compress.compress(source, .25, self.folder)
        with pikepdf.open(io.BytesIO(shown.after)) as one, pikepdf.open(result.path) as full:
            a = [i.read_raw_bytes() for i in one.pages[0].images.values()]
            b = [i.read_raw_bytes() for i in full.pages[1].images.values()]
        self.assertEqual(a, b)
        self.assertGreater(len(shown.before), len(shown.after))

    def raw_pdf(self, image, space, filtered="flate"):
        pdf = pikepdf.new()
        if filtered == "flate":
            data, name = zlib.compress(image.tobytes()), pikepdf.Name.FlateDecode
        else:
            buffer = io.BytesIO()
            image.save(buffer, "JPEG", quality=98)
            data, name = buffer.getvalue(), pikepdf.Name.DCTDecode
        item = pikepdf.Stream(pdf, b"")
        item.write(data, filter=name)
        item.Type, item.Subtype = pikepdf.Name.XObject, pikepdf.Name.Image
        item.Width, item.Height, item.BitsPerComponent = image.width, image.height, 8
        item.ColorSpace = pikepdf.Name(space)
        if filtered == "jpeg" and image.mode == "CMYK":
            item.Decode = pikepdf.Array([1, 0] * 4)
        page = pdf.add_blank_page(page_size=(300, 200))
        page.obj.Resources = pikepdf.Dictionary(XObject=pikepdf.Dictionary(Im=item))
        page.obj.Contents = pdf.make_stream(b"q 300 0 0 200 0 0 cm /Im Do Q")
        path = os.path.join(self.folder, f"{space[1:]}-{filtered}.pdf")
        pdf.save(path)
        return path

    def test_colors_survive(self):
        cases = (("RGB", "/DeviceRGB"), ("L", "/DeviceGray"), ("CMYK", "/DeviceCMYK"))
        for mode, space in cases:
            for filtered in ("flate", "jpeg"):
                with self.subTest(mode=mode, filtered=filtered):
                    path = self.raw_pdf(photo(1200, 800, mode), space, filtered)
                    source = compress.load(path)
                    result = compress.compress(source, .4, self.folder)
                    self.assertEqual(result.error, "")
                    self.assertLess(result.size, source.size * .6)
                    self.assertLess(difference(render(path), render(result.path)), 14)

    def test_text_only_pdf_is_left_alone(self):
        pdf = pikepdf.new()
        pdf.add_blank_page()
        path = os.path.join(self.folder, "empty.pdf")
        pdf.save(path, compress_streams=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
        source = compress.load(path)
        self.assertTrue(source.warn)
        first = compress.compress(source, 0, self.folder)
        if not first.error:  # пустышку ещё можно было переупаковать, второй раз уже нечего
            os.replace(first.path, path)
        again = compress.compress(compress.load(path), 0, self.folder)
        self.assertIn("уже сжат", again.error)
        self.assertEqual(sorted(os.listdir(self.folder)), ["empty.pdf"])

    def test_password_and_broken(self):
        pdf = pikepdf.new()
        pdf.add_blank_page()
        locked = os.path.join(self.folder, "locked.pdf")
        pdf.save(locked, encryption=pikepdf.Encryption(owner="a", user="b"))
        broken = os.path.join(self.folder, "broken.pdf")
        with open(broken, "wb") as file:
            file.write(b"not a pdf at all")
        for path, word in ((locked, "паролем"), (broken, "повреждён")):
            with self.assertRaises(convert.Failed) as caught:
                compress.load(path)
            self.assertIn(word, str(caught.exception))

    def test_cancel_leaves_nothing(self):
        source = compress.load(self.make(2))
        before = sorted(os.listdir(self.folder))
        with self.assertRaises(pdfmaker.Cancelled):
            compress.compress(source, .3, self.folder, cancelled=lambda: True)
        self.assertEqual(sorted(os.listdir(self.folder)), before)


class PhotoCase(unittest.TestCase):
    def test_formats_and_target(self):
        with tempfile.TemporaryDirectory() as folder:
            cases = (("a.jpg", "JPG"), ("b.png", "JPG"), ("c.webp", "WEBP"), ("d.tif", "JPG"))
            for name, fmt in cases:
                path = os.path.join(folder, name)
                photo().save(path, **({"quality": 98} if name[-3:] in ("jpg", "ebp") else {}))
                source = compress.load(path)
                self.assertEqual(source.fmt, fmt, name)
                target = int(source.size * .35)
                k = compress.level_for([source], target)
                result = compress.compress(source, k, folder, limit=target)
                self.assertEqual(result.error, "", name)
                self.assertLessEqual(result.size, target * 1.005, name)
                shown = compress.preview(source, k)
                self.assertEqual(shown.before.size, (1800, 1200))


    def test_multipage_tiff_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "m.tif")
            photo(200, 150).save(path, save_all=True, append_images=[photo(200, 150)])
            with self.assertRaises(convert.Failed):
                compress.load(path)


@unittest.skipUnless(engine.ffmpeg_path(), "нет FFmpeg")
class MediaCase(unittest.TestCase):
    def make(self, folder, name, *arguments):
        path = os.path.join(folder, name)
        subprocess.run([engine.ffmpeg_path(), "-y", "-v", "error", *arguments, path], check=True)
        return path

    def test_video(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as work:
            path = self.make(folder, "v.mp4", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=8",
                             "-f", "lavfi", "-i", "sine=d=8", "-vf", "noise=alls=12:allf=t",
                             "-c:v", "libx264", "-crf", "14", "-c:a", "aac", "-shortest")
            source = compress.load(path)
            target = int(source.size * .2)
            k = compress.level_for([source], target)
            shown = compress.preview(source, k, .5, work)
            self.assertTrue(shown.before.startswith(b"\x89PNG") and shown.after.startswith(b"\x89PNG"))
            seen = []
            result = compress.compress(source, k, folder, limit=target, progress=seen.append)
            self.assertEqual(result.error, "")
            self.assertLessEqual(result.size, target * 1.01)
            self.assertGreater(result.size, target * .7)
            self.assertEqual(seen[-1], 1.0)
            self.assertAlmostEqual(convert.probe(result.path)["duration"], 8, delta=.3)

    def test_audio(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as work:
            for name, fmt in (("a.wav", "MP3"), ("b.mp3", "MP3"), ("c.m4a", "M4A"),
                              ("d.ogg", "OGG"), ("e.opus", "OPUS")):
                rate = [] if name.endswith("wav") else ["-b:a", "256k"]
                path = self.make(folder, name, "-f", "lavfi", "-i",
                                 "anoisesrc=d=12:a=0.3:r=48000", "-ac", "2", *rate)
                source = compress.load(path)
                self.assertEqual(source.fmt, fmt)
                target = int(source.size * (.15 if name.endswith("wav") else .5))
                k = compress.level_for([source], target)
                shown = compress.preview(source, k, .3, work)
                self.assertTrue(all(os.path.getsize(p) > 1000 for p in shown.sound))
                result = compress.compress(source, k, folder, limit=target)
                self.assertEqual(result.error, "", name)
                self.assertLessEqual(result.size, target * 1.02, name)


if __name__ == "__main__":
    unittest.main()
