import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from lovi import convert, engine, toolwork  # noqa: E402


class Pdf(unittest.TestCase):
    def setUp(self):
        import pikepdf
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "док.pdf")
        document = pikepdf.Pdf.new()
        for i in range(5):
            document.add_blank_page(page_size=(100 + i, 200))
        document.save(self.path)

    def widths(self, path):
        import pikepdf
        with pikepdf.Pdf.open(path) as document:
            return [int(p.mediabox[2]) for p in document.pages]

    def test_ranges(self):
        self.assertEqual(toolwork.parse_ranges("1-3, 5", 5), [[0, 1, 2], [4]])
        self.assertEqual(toolwork.parse_ranges("4-; -2", 5), [[3, 4], [0, 1]])
        self.assertEqual(toolwork.parse_ranges("3–1", 5), [[2, 1, 0]])
        for bad in ("", "0", "6", "а", "1-9"):
            with self.assertRaises(toolwork.Failed):
                toolwork.parse_ranges(bad, 5)

    def test_split_into_folder(self):
        made = toolwork.split_pdf(self.path, [[0, 1], [4]], self.folder)
        self.assertEqual([self.widths(p) for p in made], [[100, 101], [104]])
        self.assertTrue(os.path.dirname(made[0]).endswith("страницы"))

    def test_order_rotate_and_join(self):
        import pikepdf
        result = toolwork.build_pdf([(self.path, 2, 0), (self.path, 0, 1), (self.path, 2, 0)],
                                    self.folder, "новый")
        self.assertEqual(self.widths(result), [102, 100, 102])
        with pikepdf.Pdf.open(result) as document:
            self.assertEqual(int(document.pages[1].obj.get("/Rotate", 0)), 90)
        self.assertEqual(self.widths(self.path), [100, 101, 102, 103, 104])

    def test_cancel_leaves_nothing(self):
        calls = iter([False, False, True])
        with self.assertRaises(toolwork.Cancelled):
            toolwork.split_pdf(self.path, [[0], [1], [2]], self.folder,
                               cancelled=lambda: next(calls, True))
        self.assertEqual(os.listdir(self.folder), ["док.pdf"])

    def test_broken(self):
        bad = os.path.join(self.folder, "x.pdf")
        Path(bad).write_bytes(b"not a pdf")
        with self.assertRaises(toolwork.Failed):
            toolwork.page_count(bad)


@unittest.skipUnless(engine.ffmpeg_path(), "нет FFmpeg")
class Cut(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.video = os.path.join(cls.folder, "v.mp4")
        subprocess.run([engine.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:r=25:d=6", "-f", "lavfi", "-i", "sine=d=6",
                        "-pix_fmt", "yuv420p", "-g", "25", "-shortest", cls.video], check=True)

    def length(self, path):
        return convert.probe(path)["duration"]

    def test_video_both_ways(self):
        for exact in (True, False):
            out = toolwork.trim(self.video, 1, 4, self.folder, exact=exact)
            self.assertAlmostEqual(self.length(out), 3, delta=.35)

    def test_audio_formats(self):
        for ext in ("mp3", "wav", "flac", "m4a", "ogg"):
            source = os.path.join(self.folder, "s." + ext)
            subprocess.run([engine.ffmpeg_path(), "-y", "-v", "error", "-f", "lavfi", "-i",
                            "sine=d=5", source], check=True)
            for fade in (False, True):
                out = toolwork.trim(source, .5, 2.5, self.folder, fade=fade)
                self.assertTrue(out.endswith(ext))
                self.assertAlmostEqual(self.length(out), 2, delta=.2, msg=(ext, fade))

    def test_pictures_of_timeline(self):
        self.assertTrue(toolwork.frame_at(self.video, 2).startswith(b"\x89PNG"))
        peaks = toolwork.waveform(self.video, 6, 60)
        self.assertGreater(len(peaks), 50)
        self.assertEqual(max(peaks), 1)

    def test_too_short(self):
        with self.assertRaises(toolwork.Failed):
            toolwork.trim(self.video, 3, 3.05, self.folder)


class Fake:
    """Вместо нейросети: передний план это левая половина."""

    def get_inputs(self):
        return [type("In", (), {"name": "x"})]

    def run(self, _, feed):
        import numpy
        out = numpy.zeros((1, 1, 1024, 1024), numpy.float32)
        out[..., :512] = 1
        return [out]


class Cutout(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "фото.jpg")
        Image.new("RGB", (80, 40), "orange").save(self.path)

    def test_transparent_and_white(self):
        try:
            import numpy  # noqa: F401
        except ImportError:
            self.skipTest("нет numpy")
        clear = Image.open(toolwork.cutout(self.path, self.folder, net=Fake()))
        self.assertEqual((clear.mode, clear.size), ("RGBA", (80, 40)))
        self.assertEqual((clear.getpixel((10, 20))[3], clear.getpixel((70, 20))[3]), (255, 0))
        white = Image.open(toolwork.cutout(self.path, self.folder, "white", net=Fake()))
        self.assertTrue(all(c > 245 for c in white.getpixel((70, 20))))

    def test_bad_download_is_removed(self):
        with mock.patch.dict(os.environ, {"LOVI_DATA": self.folder}):
            with self.assertRaises(toolwork.Failed):
                toolwork.fetch_model(opener=lambda url: io.BytesIO(b"junk"))
            self.assertEqual(os.listdir(os.path.join(self.folder, "models")), [])


if __name__ == "__main__":
    unittest.main()
