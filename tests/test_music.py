"""«Музыка» в LOVI AI и памятки по моделям."""
import tempfile
import unittest
from pathlib import Path

from lovi.llm import catalog, guides, hear, media
from lovi.llm.page import intent
from lovi.toolwork import Failed

FILES = {"ace-step-1.5-turbo-bf16.gguf": "/m/a.gguf", "heartmula-q8_0.gguf": "/m/h.gguf"}


def line(key, prompt):
    return media.music_command("cli", media.find(key), FILES, prompt, 60, "out.wav", "vulkan")


def after(command, flag):
    return command[command.index(flag) + 1]


class Music(unittest.TestCase):
    def test_instrumental(self):
        made = line("acestep", "тёплый lo-fi")
        self.assertEqual(after(made, "--lyrics"), "[Instrumental]")
        self.assertEqual(after(made, "--model"), "/m/a.gguf")
        self.assertEqual(after(made, "--duration-seconds"), "60")

    def test_song_in_russian(self):
        made = line("acestep", "поп, женский вокал\nСлова:\n[verse]\nУтро пришло")
        self.assertEqual(after(made, "--text"), "поп, женский вокал")
        self.assertEqual(after(made, "--lyrics"), "[verse]\nУтро пришло")
        self.assertEqual(after(made, "--language"), "ru")

    def test_heartmula_needs_words_it_can_sing(self):
        for prompt in ("pop", "pop\nСлова: утро пришло"):
            with self.assertRaises(Failed):
                line("heartmula", prompt)
        made = line("heartmula", "pop, bright drums\nLyrics: we rise")
        self.assertIn("tags=pop,bright drums", made)

    def test_run_writes_file(self):
        class Store:
            def place(self, _):
                return Path(folder)

        class Process:
            def __init__(self, command, **_):
                Path(after(command, "--out")).write_bytes(b"RIFF")
                self.stdout = tempfile.TemporaryFile()

            def wait(self):
                return 0

            def poll(self):
                return 0

        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "ace-step-1.5-turbo-bf16.gguf").write_bytes(b"x")
            out = str(Path(folder) / "song.wav")
            self.assertEqual(media.make_music(Store(), "acestep", "jazz", 30, out,
                                              lambda *_: None, lambda: False,
                                              popen=Process, binary="cli"), out)

    def test_asks(self):
        self.assertEqual(intent("Сгенерируй музыку для ролика, джаз"),
                         ("music", "для ролика, джаз"))
        self.assertEqual(intent("Напиши песню про маму")[0], "text")


class Guides(unittest.TestCase):
    def test_every_model_has_one(self):
        keys = [m["key"] for items in media.KINDS.values() for m in items]
        keys += [row[0] for row in catalog.MODELS] + [hear.KEY]
        for key in keys:
            self.assertTrue(key in guides.MEDIA or key in guides.TEXT, key)
            self.assertIn("Умеет", guides.page(key))

    def test_context_only_when_asked(self):
        self.assertEqual(guides.context("Придумай слоган для кофейни"), "")
        self.assertIn("HeartMuLa", guides.context("Какой моделью сделать песню?"))
        self.assertIn("ACE-Step 1.5:", guides.context("Что умеет ACE-Step?"))
        self.assertIn("LTX-2.3:", guides.context("а ltx-2.3 делает звук?"))
        self.assertLess(len(guides.context("Какую модель выбрать?")), 4000)
