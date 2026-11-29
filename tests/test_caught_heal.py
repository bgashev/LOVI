import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())

from lovi import caught, engine, healer, store, updater  # noqa: E402


class Caught(unittest.TestCase):
    def setUp(self):
        (store.data_dir() / caught.NAME).unlink(missing_ok=True)

    def test_same_media(self):
        for a, b in (
                ("https://youtu.be/dQw4w9WgXcQ?si=abc",
                 "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30s"),
                ("https://youtube.com/shorts/dQw4w9WgXcQ",
                 "https://m.youtube.com/watch?v=dQw4w9WgXcQ"),
                ("https://www.instagram.com/reel/Cx1_ab-2/?igsh=1",
                 "https://instagram.com/p/Cx1_ab-2"),
                ("https://www.tiktok.com/@a/video/123?_t=x",
                 "https://tiktok.com/@a/video/123"),
                ("https://vk.com/video-1_2?utm_source=x", "https://m.vk.com/video-1_2/")):
            self.assertEqual(caught.media_key(a), caught.media_key(b), a)
        self.assertNotEqual(caught.media_key("https://youtu.be/aaaaaaaa"),
                            caught.media_key("https://youtu.be/bbbbbbbb"))
        self.assertNotEqual(caught.media_key("https://vk.com/wall?w=1"),
                            caught.media_key("https://vk.com/wall?w=2"))

    def test_remember_and_forget_missing(self):
        path = os.path.join(tempfile.mkdtemp(), "a.mp4")
        open(path, "w").close()
        url = "https://youtu.be/dQw4w9WgXcQ"
        caught.remember(url, "1080", "Видео 1080p", [path])
        caught.remember(url, "1080", "Видео 1080p", [path])
        self.assertEqual(len(caught.find(url + "?si=1")), 1)
        os.remove(path)  # файл удалили: не предупреждаем
        self.assertEqual(caught.find(url), [])


class Heal(unittest.TestCase):
    def test_stale(self):
        self.assertTrue(engine.failure("ERROR: Unable to extract player response").stale)
        self.assertTrue(engine.failure("HTTP Error 403: Forbidden").stale)
        for raw in ("Sign in to confirm your age", "HTTP Error 404: Not Found",
                    "Unable to extract data: connection timed out", "unsupported url"):
            self.assertFalse(engine.failure(raw).stale, raw)

    def patched(self, outdated=True):
        return (mock.patch.object(updater, "outdated", return_value=outdated),
                mock.patch.object(updater, "fetch", return_value="yt-dlp 9"),
                mock.patch.object(updater, "verify"), mock.patch.object(updater, "swap"),
                mock.patch.object(updater, "reload"))

    def test_waits_for_downloads(self):
        one = healer.Healer()
        one.enabled = True
        a, b, c, d, e = self.patched()
        with a, b as fetch, c, d as swap, e:
            with engine.gate.use():
                self.assertEqual(one.heal(), "")
            swap.assert_not_called()
            self.assertEqual(one.heal(), "yt-dlp 9")
            swap.assert_called_once()
            fetch.assert_called_once()

    def test_broken_set_is_not_installed(self):
        one = healer.Healer()
        one.enabled = True
        a, b, c, d, e = self.patched()
        with a, b, c as verify, d as swap, e:
            verify.side_effect = RuntimeError("сломан")
            self.assertEqual(one.quiet(), "")
            swap.assert_not_called()

    def test_retry_once(self):
        job = mock.Mock()
        job.cancel.is_set.return_value = False
        job.run.side_effect = [engine.Failure("x", True), ["file"]]
        with mock.patch.object(healer.healer, "enabled", True), \
                mock.patch.object(healer.healer, "quiet", return_value="yt-dlp 9"):
            self.assertEqual(healer.run(job), ["file"])
        job.run.side_effect = engine.Failure("x", False)
        with self.assertRaises(engine.Failure):
            healer.run(job)


if __name__ == "__main__":
    unittest.main()
