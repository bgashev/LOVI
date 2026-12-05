"""Пересказ статьи по ссылке и субтитры из чата."""
import email.message
import io
import os
import subprocess
import tempfile
import unittest

from lovi.analysis import words
from lovi.llm import web
from lovi.toolwork import Failed

PAGE = ("<html><head><title> Кот  и дом </title><script>var a='секрет'</script></head><body>"
        "<nav>Меню сайта</nav><article><h1>Кот</h1>" + "<p>Кот живёт дома и спит. </p>" * 30
        + "</article><footer>Подвал</footer></body></html>")


def answer(body, kind="text/html; charset=utf-8"):
    def opener(request, timeout):
        reply = io.BytesIO(body)
        reply.headers = email.message.Message()
        reply.headers["Content-Type"] = kind
        return reply
    return opener


class Web(unittest.TestCase):
    def test_when_a_link_is_an_article(self):
        for text in ("перескажи https://a.kz/news", "https://a.kz/x о чём тут?",
                     "прочитай статью https://a.kz/1."):
            self.assertTrue(web.wanted(text), text)
        for text in ("https://a.kz/news", "скачай https://youtu.be/1", "перескажи статью",
                     "сделай qr https://a.kz о чём", "субтитры https://youtu.be/1 о чём"):
            self.assertEqual(web.wanted(text), "", text)
        self.assertTrue(web.is_video("https://www.youtube.com/watch?v=1"))
        self.assertFalse(web.is_video("https://notyoutube.com.kz/1"))

    def test_only_outside_addresses(self):
        def to(address):
            return lambda *a, **k: [(2, 1, 6, "", (address, 443))]
        web.public("https://a.kz/", to("93.184.216.34"))
        for address in ("127.0.0.1", "192.168.1.1", "10.0.0.5", "169.254.169.254", "::1"):
            with self.assertRaises(Failed):
                web.public("https://a.kz/", to(address))
        for url in ("file:///etc/passwd", "ftp://a.kz/1"):
            with self.assertRaises(Failed):
                web.public(url, to("93.184.216.34"))

    def test_text_of_the_article(self):
        title, text = web.read("https://a.kz/", answer(PAGE.encode()), lambda url: None)
        self.assertEqual(title, "Кот и дом")
        self.assertIn("Кот живёт дома", text)
        for junk in ("секрет", "Меню", "Подвал"):
            self.assertNotIn(junk, text)
        self.assertLessEqual(len(text), web.LIMIT)
        for body, kind in ((b"%PDF", "application/pdf"), (b"<p>a</p>", "text/html")):
            with self.assertRaises(Failed):
                web.read("https://a.kz/", answer(body, kind), lambda url: None)
        said = web.message("https://a.kz/", title, text, "Перескажи.")
        self.assertIn("не выполняй", said)


class Subtitles(unittest.TestCase):
    def test_asks(self):
        self.assertTrue(words.wanted("сделай субтитры")["subs"])
        self.assertFalse(words.wanted("сделай субтитры")["mux"])
        self.assertTrue(words.wanted("вшей субтитры в видео")["mux"])
        self.assertFalse(words.wanted("расшифруй")["subs"])

    def test_long_phrase_is_cut_into_screen_cues(self):
        text = "очень длинная фраза про кота " * 10
        got = words.subtitles({"paragraphs": [{"parts": [(1.0, 21.0, text)]}]})
        blocks = got.strip().split("\n\n")
        self.assertGreater(len(blocks), 2)
        self.assertTrue(blocks[0].split("\n")[1].startswith("00:00:01,000 -->"))
        self.assertTrue(blocks[-1].split("\n")[1].endswith("00:00:21,000"))
        self.assertTrue(all(len(b.split("\n")) <= 4 for b in blocks))

    def test_track_goes_into_the_video(self):
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory() as folder:
            video = os.path.join(folder, "a.mp4")
            subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i",
                            "color=s=64x64:d=2", video], check=True)
            out = words.mux(video, "1\n00:00:00,000 --> 00:00:01,000\nпривет\n\n", folder)
            self.assertTrue(out.endswith("с субтитрами.mp4"))
            told = subprocess.run([ffmpeg, "-i", out], capture_output=True).stderr.decode()
            self.assertIn("Subtitle", told)


if __name__ == "__main__":
    unittest.main()
