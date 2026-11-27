import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lovi import engine

LINK = "https://youtube.com/playlist?list=PL7ggY075LIJS1_9sLjeq8c7CyTKr5YjjX&si=2J4kc3H9Bru_LYbB"


class PlaylistTest(unittest.TestCase):
    def test_link(self):
        self.assertEqual(engine.playlist_of(LINK), "PL7ggY075LIJS1_9sLjeq8c7CyTKr5YjjX")
        self.assertTrue(engine.playlist_of("https://music.youtube.com/playlist?list=abc"))
        for other in ("https://www.youtube.com/watch?v=x&list=abc", "https://youtu.be/x",
                      "https://vk.com/playlist?list=abc", "https://youtube.com/playlist"):
            self.assertIsNone(engine.playlist_of(other), other)

    def test_describe(self):
        info = engine.describe_playlist(LINK, {"title": "Мой", "entries": [
            {"id": "a", "title": "Раз", "url": "https://youtu.be/a", "duration": 61.0},
            {"id": "b", "title": "[Private video]"}, None, {"id": "c", "title": "Три"}]})
        self.assertEqual([i["n"] for i in info["items"]], [1, 2, 3, 4])
        self.assertEqual([i["dead"] for i in info["items"]], [False, True, True, False])
        self.assertIn("/a/hqdefault", info["thumb"])
        with self.assertRaises(RuntimeError):
            engine.describe_playlist(LINK, {"entries": []})

    def test_channel_link(self):
        base = "https://www.youtube.com/@lovi"
        self.assertEqual(engine.channel_of("https://youtube.com/@lovi"), (base, None))
        self.assertEqual(engine.channel_of(base + "/shorts?si=1"), (base, "shorts"))
        self.assertEqual(engine.channel_of(base + "/featured"), (base, None))
        self.assertEqual(engine.channel_of("https://m.youtube.com/channel/UC1/streams"),
                         ("https://www.youtube.com/channel/UC1", "streams"))
        for other in (LINK, "https://youtube.com/watch?v=x", "https://youtube.com/shorts/x",
                      "https://youtu.be/@x", "https://tiktok.com/@lovi", "https://youtube.com/@"):
            self.assertIsNone(engine.channel_of(other), other)

    def test_channel_tabs(self):
        def fake(url, settings, limit):
            if url.endswith("/videos"):
                raise RuntimeError("This channel does not have a videos tab")
            return {"channel": "Лови", "entries": [
                {"id": "a", "title": "Раз"},
                {"id": "b", "title": "Скоро", "live_status": "is_upcoming"}]}

        with mock.patch.object(engine, "flat_list", fake):
            info = engine.probe_channel("https://youtube.com/@lovi", {})
        self.assertEqual((info["title"], info["channel"]["tab"]), ("Лови", "shorts"))
        self.assertEqual([i["dead"] for i in info["items"]], [False, True])

    def test_folder_name(self):
        self.assertEqual(engine.folder_name('a/b: "c"? <d>|*..'), "a b c d")
        self.assertEqual(engine.folder_name("CON"), "_CON")
        self.assertEqual(engine.folder_name(" ... "), "Плейлист")
        self.assertLessEqual(len(engine.folder_name("я" * 500)), 80)

    def run_job(self, fail=(), stop_after=None):
        folder = tempfile.mkdtemp()
        events = []
        videos = [{"n": n, "url": f"u{n}", "title": str(n)} for n in (2, 5, 9)]
        job = engine.Job(LINK, "720", {"folder": folder}, events.append, [2, 5, 9],
                         {"title": "100% хиты", "videos": videos, "total": 12})

        def fake(target, url=None, prefix=""):
            if url in fail:
                raise RuntimeError("HTTP Error 404")
            job._progress({"total_bytes": 10, "downloaded_bytes": 5})
            path = Path(target) / f"{prefix}{url}.mp4"
            path.write_bytes(b"x")
            job.files.append(str(path))
            if url == stop_after:
                job.stop()

        with mock.patch.object(job, "_video", fake):
            return job, job.run(), events, folder

    def test_all(self):
        job, files, events, folder = self.run_job()
        self.assertEqual([os.path.basename(f) for f in files],
                         ["02. u2.mp4", "05. u5.mp4", "09. u9.mp4"])
        self.assertEqual(Path(files[0]).parent, Path(folder) / "100% хиты")
        self.assertEqual(job.note, "")
        self.assertEqual(events[-1]["progress"], 1)
        progress = [e["progress"] for e in events]
        self.assertEqual(progress, sorted(progress))

    def test_one_fails(self):
        job, files, events, _ = self.run_job(fail={"u5"})
        self.assertEqual(len(files), 2)
        self.assertIn("1 из 3", job.note)
        self.assertEqual([e["item"] for e in events if e["mark"] == "fail"], [5])

    def test_all_fail_and_cancel(self):
        with self.assertRaises(RuntimeError):
            self.run_job(fail={"u2", "u5", "u9"})
        with self.assertRaises(engine.Cancelled):
            self.run_job(stop_after="u2")

    def test_template(self):
        job = engine.Job(LINK, "best", {"folder": "x"}, print)
        template = job.video_options(Path("100% x"), engine._Log(), "01. ")["outtmpl"]
        self.assertTrue(template.startswith("100%% x"))
        self.assertIn("01. %(title)", template)


if __name__ == "__main__":
    unittest.main()
