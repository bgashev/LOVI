"""Все форматы конвертера на настоящем FFmpeg."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from lovi import convert, engine  # noqa: E402


class PictureTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def run_job(self, path, fmt, kind="img", **options):
        return convert.convert(convert.Job([path], kind, fmt, self.folder, options=options))

    def test_every_picture_format(self):
        sources = []
        for name, mode, color in (("a.png", "RGBA", (9, 90, 200, 90)), ("b.jpg", "CMYK", (0, 90, 80, 0)),
                                  ("c.gif", "P", 4), ("d.png", "I;16", 30000), ("e.png", "LA", (90, 100))):
            sources.append(os.path.join(self.folder, name))
            Image.new(mode, (320, 200), color).save(sources[-1])
        for path in sources:
            for fmt, _ in convert.FORMATS["img"]:
                if fmt == "PDF":
                    continue
                for quality in ("max", "light"):
                    done = self.run_job(path, fmt, quality=quality, size="orig")
                    self.assertEqual(done.error, "", (path, fmt))
                    with Image.open(done.outputs[0]) as image:
                        image.load()
                        self.assertEqual(image.size, (256, 256) if fmt == "ICO" else (320, 200))
        self.assertFalse([n for n in os.listdir(self.folder) if n.startswith(".lovi")])

    def test_sizes_names_and_originals(self):
        path = os.path.join(self.folder, "фото.jpg")
        Image.new("RGB", (4000, 1000), "red").save(path)
        before = Path(path).read_bytes()
        for size, want in (("2048", 2048), ("1080", 1080), ("half", 2000), ("orig", 4000)):
            done = self.run_job(path, "JPG", size=size)
            with Image.open(done.outputs[0]) as image:
                self.assertEqual(image.width, want)
            self.assertNotEqual(done.outputs[0], path)
        self.assertEqual(Path(path).read_bytes(), before)

    def test_multipage_tiff_and_broken(self):
        path = os.path.join(self.folder, "scan.tif")
        Image.new("RGB", (50, 60)).save(path, save_all=True, append_images=[Image.new("RGB", (50, 60))])
        self.assertEqual(len(self.run_job(path, "JPG").outputs), 2)
        bad = os.path.join(self.folder, "bad.png")
        Path(bad).write_bytes(b"zz")
        self.assertIn("повреждён", self.run_job(bad, "JPG").error)


@unittest.skipUnless(engine.ffmpeg_path(), "нет FFmpeg")
class MediaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = tempfile.mkdtemp()
        cls.video = os.path.join(cls.source, "ролик 1.mov")
        cls.audio = os.path.join(cls.source, "вокал.wav")
        cls.mute = os.path.join(cls.source, "немой.mp4")
        ff = [engine.ffmpeg_path(), "-v", "error", "-y"]
        picture = ["-f", "lavfi", "-i", "testsrc=size=641x361:rate=25:duration=3"]
        tone = ["-f", "lavfi", "-i", "sine=frequency=440:duration=3"]
        subprocess.run([*ff, *picture, *tone, "-c:v", "mpeg4", "-c:a", "aac", cls.video], check=True)
        subprocess.run([*ff, *tone, cls.audio], check=True)
        subprocess.run([*ff, "-f", "lavfi", "-i", "testsrc=size=360x640:rate=25:duration=2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", cls.mute], check=True)

    def setUp(self):
        self.folder = tempfile.mkdtemp()

    def run_job(self, path, kind, fmt, **options):
        seen = []
        done = convert.convert(convert.Job([path], kind, fmt, self.folder, options=options), seen.append)
        self.assertTrue(all(0 <= v <= 1 for v in seen))
        return done

    def test_every_video_format(self):
        for fmt, _ in convert.FORMATS["vid"]:
            for quality, size in (("great", "orig"), ("light", "480")):
                done = self.run_job(self.video, "vid", fmt, quality=quality, size=size)
                self.assertEqual(done.error, "", fmt)
                info = convert.probe(done.outputs[0])
                self.assertTrue(info["audio"] if fmt == "MP3" else info["video"], fmt)

    def test_every_audio_format(self):
        for fmt, _ in convert.FORMATS["aud"]:
            for rate in ("orig", "44100"):
                done = self.run_job(self.audio, "aud", fmt, bitrate="256", rate=rate)
                self.assertEqual(done.error, "", fmt)
                info = convert.probe(done.outputs[0])
                self.assertAlmostEqual(info["duration"], 3, delta=.2)

    def test_vertical_size_copy_and_gif(self):
        done = self.run_job(self.mute, "vid", "MP4", quality="great", size="720")
        self.assertIn("360x640", convert.probe(done.outputs[0])["video"][0])
        done = self.run_job(self.mute, "vid", "MKV", quality="max", size="orig")
        self.assertEqual(done.error, "")
        done = self.run_job(self.video, "vid", "GIF", start=1, end=2, width="320", fps="10")
        with Image.open(done.outputs[0]) as image:
            self.assertEqual((image.width, image.n_frames), (320, 10))
        self.assertEqual(convert.kind_of(done.outputs[0]), "vid")
        done = self.run_job(self.mute, "vid", "GIF", start=20, end=22, width="720", fps="10")
        self.assertEqual(done.error, "")

    def test_errors_and_cancel_leave_nothing(self):
        self.assertIn("нет звука", self.run_job(self.mute, "vid", "MP3").error)
        bad = os.path.join(self.source, "битый.mp4")
        Path(bad).write_bytes(b"zz" * 100)
        self.assertIn("повреждён", self.run_job(bad, "vid", "MP4").error)
        job = convert.Job([self.video], "vid", "WEBM", self.folder)
        with self.assertRaises(convert.pdfmaker.Cancelled):
            convert.convert(job, cancelled=lambda: True)
        self.assertEqual(os.listdir(self.folder), [])


if __name__ == "__main__":
    unittest.main()
