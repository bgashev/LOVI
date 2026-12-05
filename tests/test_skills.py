"""LOVI AI: просьбы словами и инструменты прямо из разговора."""
import math
import os
import struct
import tempfile
import time
import unittest
import wave
import zipfile
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi import toolwork  # noqa: E402
from lovi.llm import engine, forms, skills  # noqa: E402


class Understand(unittest.TestCase):
    def steps(self, words, *files):
        return skills.understand(words, list(files))

    def test_plain_requests(self):
        self.assertEqual(self.steps("Убери голос из песни и скинь только минусовку", "a.mp3"),
                         [("remove_voice", {"keep": "minus"})])
        self.assertEqual(self.steps("оставь только вокал", "a.mp3"),
                         [("remove_voice", {"keep": "voice"})])
        self.assertEqual(self.steps("убери фон", "a.jpg"), [("remove_background", {})])
        self.assertEqual(self.steps("увеличь в 4 раза", "a.png"), [("upscale", {"factor": 4})])
        self.assertEqual(self.steps("конвертируй в mp3", "a.mp4"), [("convert", {"format": "MP3"})])
        self.assertEqual(self.steps("сожми до 5 мб", "a.mp4"), [("compress", {"target_mb": 5.0})])
        self.assertEqual(self.steps("обрежь с 0:10 по 0:40", "a.mp3"),
                         [("trim", {"start": 10.0, "end": 40.0})])
        self.assertEqual([k for k, _ in self.steps("обрежь с 1 по 9 и убери голос", "a.mp3")],
                         ["trim", "remove_voice"])
        self.assertEqual(self.steps("склей в один", "a.pdf", "b.pdf"), [("pdf_join", {})])

    def test_links_and_places(self):
        url = "https://youtu.be/abc"
        self.assertEqual(self.steps(url), [("download", {"url": url, "what": "video"})])
        self.assertEqual(self.steps("скачай звук " + url)[0][1]["what"], "audio")
        self.assertEqual(self.steps("сделай qr код для https://lovi.voob.kz")[0][0], "make_qr")
        self.assertEqual(self.steps("запиши экран"), [("open_tool", {"tool": "record"})])
        self.assertEqual(self.steps("открой тачпад"), [("open_tool", {"tool": "touchpad"})])

    def test_talk_stays_talk(self):
        for words in ("как убрать фон в фотошопе?", "напиши пост про минуту тишины",
                      "что думаешь " + "https://example.com/статья", "убери фон"):
            self.assertEqual(self.steps(words), [], words)
        self.assertEqual(self.steps("раздели текст на абзацы", "a.pdf"), [])
        self.assertEqual(self.steps("убери голос", "a.jpg"), [])


class Work(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.folder = box.name
        self.out = os.path.join(box.name, "out")
        os.makedirs(self.out)
        self.ctx = {"folder": self.out, "settings": {}, "notes": []}

    def run_skill(self, key, files, **args):
        shares = []
        made = skills.SKILLS[key].run(files, args, lambda s, c="": shares.append(s),
                                      lambda: False, self.ctx)
        for path in made:
            self.assertTrue(os.path.exists(path), path)
        return made

    def picture(self, name="кот.png", size=(120, 80)):
        path = os.path.join(self.folder, name)
        image = Image.new("RGB", size, "white")
        image.paste("red", (20, 20, 80, 60))
        image.save(path)
        return path

    def sound(self, seconds=10):
        path = os.path.join(self.folder, "песня.wav")
        with wave.open(path, "wb") as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(44100)
            data = bytearray()
            for n in range(44100 * seconds):
                v = int(8000 * math.sin(2 * math.pi * 440 * n / 44100)
                        * (1 if n % 22050 < 4000 else .3))
                data += struct.pack("<hh", v, v)
            out.writeframes(bytes(data))
        return path

    def test_pictures_pdf_and_archives(self):
        a, b = self.picture(), self.picture("пёс.png")
        self.assertTrue(self.run_skill("convert", [a], format="jpg")[0].endswith(".jpg"))
        pdf = self.run_skill("convert", [a, b], format="PDF")[0]
        self.assertEqual(toolwork.page_count(pdf), 2)
        sheets = self.run_skill("pdf_split", [pdf])
        self.assertEqual(len(sheets), 2)
        joined = self.run_skill("pdf_join", sheets)[0]
        self.assertEqual(toolwork.page_count(joined), 2)
        self.run_skill("pdf_rotate", [joined], degrees=180)
        self.run_skill("compress", [self.picture("big.jpg", (1600, 1200))], strength="strong")
        self.assertEqual(len(self.run_skill("vectorize", [a], format="both")), 2)
        self.assertEqual(len(self.run_skill("make_qr", [], text="привет")), 2)
        self.assertTrue(self.run_skill("photo_filter", [a],
                                       filter=__import__("lovi.photo").photo.FILTERS[1][0]))
        packed = self.run_skill("pack", [a, b])[0]
        self.assertEqual(len(zipfile.ZipFile(packed).namelist()), 2)
        self.assertEqual(len(self.run_skill("unpack", [packed])), 1)

    def test_sound(self):
        song = self.sound()
        self.assertTrue(self.run_skill("trim", [song], start=1, end=3))
        with mock.patch("lovi.analysis.beatnet.maker", return_value=None), \
                mock.patch("lovi.analysis.chordnet.maker", return_value=None):  # сети не качаем
            made = self.run_skill("analyze_audio", [song])
        self.assertEqual(len(made), 3)
        self.assertIn("BPM", self.ctx["notes"][0])
        self.assertTrue(self.run_skill("convert", [song], format="mp3")[0].endswith(".mp3"))

    def test_voice_gives_only_what_was_asked(self):
        from lovi import voice

        def split(path, folder, kind, *a, **k):
            made = [os.path.join(folder, n) for n in ("минус.mp3", "голос.mp3")]
            for name in made:
                open(name, "wb").close()
            return made

        with mock.patch.object(voice, "split", split):
            made = self.run_skill("remove_voice", [self.sound(1)])
        self.assertEqual([os.path.basename(p) for p in made], ["минус.mp3"])
        self.assertEqual(os.listdir(self.out), ["минус.mp3"])


class Calls(unittest.TestCase):
    def test_tool_calls_are_collected_from_the_stream(self):
        lines = [b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":'
                 b'{"name":"compress","arguments":"{\\"strength\\":"}}]}}]}\n',
                 b'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":'
                 b'{"arguments":"\\"strong\\"}"}}]}}]}\n', b"data: [DONE]\n"]

        class Answer(list):
            def __enter__(self):
                return self

            def __exit__(self, *_):
                return False

        server = engine.Server()
        with mock.patch.object(engine.LOCAL, "open", return_value=Answer(lines)):
            server.chat([{"role": "user", "content": "сожми"}], False, lambda *_: None,
                        lambda: False, tools=skills.schemas())
        self.assertEqual(server.calls, [("compress", {"strength": "strong"})])


class Chat(unittest.TestCase):
    """Весь путь в окне разговора, без модели."""

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_dropped_file_comes_back_done_without_a_model(self):
        from lovi import store as appstore
        from lovi.ui import Window
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        with mock.patch.dict(os.environ, {"LOVI_DATA": folder.name}):
            picture = os.path.join(folder.name, "кот.png")
            Image.new("RGB", (40, 40), "red").save(picture)
            window = Window()
            self.addCleanup(window.close)
            window.settings["folder"] = folder.name
            window.tools.open("llm")
            chat = window.tools.page
            with mock.patch.object(appstore, "_write"):
                chat.chat = chat.fresh_chat()
                chat.add([picture])
                self.assertEqual(chat.loose, [picture])
                chat.input.setPlainText("конвертируй в jpg")
                chat.send()
                until = time.monotonic() + 20
                while chat.task and time.monotonic() < until:
                    self.app.processEvents()
                    time.sleep(.02)
                made = chat.chat["messages"][-1]["media"]
                self.assertEqual((made["state"], made["kind"]), ("done", "tool"))
                self.assertTrue(made["files"][0].endswith(".jpg"))
                # следующая просьба без файла берёт только что сделанный
                self.assertEqual(chat.earlier_files(), made["files"])
                chat.show_chat()


class Settings(unittest.TestCase):
    def test_words(self):
        files = ["a.wav"]
        self.assertEqual(skills.understand("выровняй громкость и убери тишину", files),
                         [("sound", {"normalize": True, "silence": True})])
        self.assertEqual(skills.understand("обработай звук", files), [("sound", {})])
        self.assertEqual(skills.understand("переверни порядок страниц", ["d.pdf"]),
                         [("pdf_pages", {"reverse": True})])
        self.assertEqual(skills.understand("удали страницы 2 и 4", ["d.pdf"]),
                         [("pdf_pages", {"delete": "2,4"})])
        self.assertEqual([k for k, _ in skills.understand("сожми и отправь на телефон", ["p.jpg"])],
                         ["compress", "to_phone"])

    def test_card_only_when_unsaid(self):
        self.assertIsNone(forms.form("sound", {"normalize": True}, ["a.wav"], ""))
        self.assertIsNone(forms.form("compress", {"target_mb": 8}, ["p.jpg"], ""))
        self.assertIsNotNone(forms.form("convert", {}, ["p.jpg"], "конвертируй"))
        self.assertEqual(forms.apply("sound", {}, {"ops": ["mono", "fade_out"], "speed": "",
                                                  "volume": "2", "format": ""}),
                         {"mono": True, "fade_out": 3, "volume": "2"})


class Wave2(unittest.TestCase):
    def test_qr_words(self):
        one = skills.understand("сделай qr с круглыми точками синий для https://lovi.voob.kz")[0][1]
        self.assertEqual((one["text"], one["dots"], one["color"]),
                         ("https://lovi.voob.kz", "dots", "#1d3f9e"))
        net = skills.understand("qr для wifi Home пароль 12345678")[0][1]
        self.assertEqual(net["text"], "WIFI:T:WPA;S:Home;P:12345678;;")
        card = skills.understand("сделай qr визитка: Влад Бгашев, +7 700 000 00 00, a@b.kz")[0][1]
        self.assertIn("TEL:+77000000000", card["text"])
        many = skills.understand("сделай qr для https://a.kz и https://b.kz")[0][1]
        self.assertEqual(len(many["items"]), 2)

    def test_loader_words(self):
        cut = skills.understand("https://youtu.be/a скачай фрагмент с 1:00 по 2:30")[0][1]
        self.assertEqual(cut["cut"], [60, 150])
        subs = skills.understand("https://youtu.be/a скачай субтитры на русском")[0][1]
        self.assertEqual((subs["what"], subs["lang"], subs["sub_format"]), ("subs", "ru", "srt"))
        some = skills.understand("https://youtube.com/playlist?list=x скачай первые 5 роликов")[0][1]
        self.assertEqual(some["pick"], "first:5")
        videos = [{"n": n} for n in range(1, 9)]
        self.assertEqual([v["n"] for v in skills.picked("1-3,7", videos)], [1, 2, 3, 7])
        self.assertEqual([v["n"] for v in skills.picked("last:2", videos)], [7, 8])

    def test_find_by_words(self):
        import numpy as np
        from PIL import Image

        from lovi.neural import findobject
        self.assertEqual(skills.understand("сотри машину на фото", ["a.jpg"]),
                         [("erase_object", {"what": "машину"})])
        self.assertEqual((findobject.english("машину"), findobject.english("водяной знак"),
                          findobject.english("абракадабру")), ("car", "watermark", ""))
        bpe = findobject.Bpe({"<|startoftext|>": 1, "<|endoftext|>": 2, "car</w>": 7},
                             "#v\nc a\nca r</w>\n")
        self.assertEqual(bpe.encode("car"), [1, 7, 2])
        picture = Image.new("RGB", (80, 40))
        half = np.full((352, 352), -9.0)
        half[:, :176] = 9
        mask = findobject.find(picture, "car", run=lambda *_: half)
        self.assertEqual((mask.size, mask.getpixel((5, 5)), mask.getpixel((70, 5))), ((80, 40), 255, 0))
        self.assertIsNone(findobject.find(picture, "car", run=lambda *_: np.full((352, 352), -9.0)))

    def test_erase_words(self):
        self.assertEqual(skills.understand("убери прохожего", ["a.jpg"])[0][0], "erase_object")
        self.assertEqual(skills.understand("убери фон", ["a.jpg"])[0][0], "remove_background")


if __name__ == "__main__":
    unittest.main()
