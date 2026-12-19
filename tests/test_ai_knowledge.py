"""LOVI AI не должен отставать от программы: что есть в витрине и в навыках, то есть и в его описании."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi import toolbox  # noqa: E402
from lovi.llm import skills  # noqa: E402

# Инструменты, о которых чату знать не нужно (или которые описаны под другим именем)
NOT_NEEDED = {"llm", "editor", "notes", "photo", "cutout", "upscale"}   # сам чат, «в разработке», режимы LOVI Photo
SYNONYMS = {"audio": "Обрезать звук", "video": "Быстрая обрезка"}


class Fresh(unittest.TestCase):
    def test_every_tool_is_described(self):
        about = skills.ABOUT.lower()
        missing = [name for key, name, *_ in toolbox.TOOLS
                   if key not in NOT_NEEDED and name.lower() not in about
                   and SYNONYMS.get(key, name).lower() not in about and key not in about]
        self.assertEqual(missing, [], "в каталоге LOVI AI (skills.ABOUT) нет инструментов: " + ", ".join(missing))

    def test_every_skill_is_described(self):
        about = skills.ABOUT
        missing = [key for key in skills.SKILLS if key not in about]
        self.assertEqual(missing, [], "навыки есть, а в описании для модели их нет: " + ", ".join(missing))

    def test_audio_editor_features_are_described(self):
        """Что умеет студия: если функцию добавили, а чат о ней не знает, тест напомнит."""
        about = skills.ABOUT.lower()
        for word in ("lufs", "кроссфейд", "маркер", "метроном", "кривой", "убрать шум", "убрать паузы", "стерео", "предсчёт"):
            self.assertIn(word, about, f"Audio Editor умеет «{word}», но LOVI AI об этом не знает")

    def test_every_skill_has_a_working_schema(self):
        for key, skill in skills.SKILLS.items():
            schema = skill.schema()["function"]
            self.assertEqual(schema["name"], key)
            self.assertTrue(schema["description"], key)


class CleanVoice(unittest.TestCase):
    def test_noise_pauses_loudness(self):
        import tempfile

        import numpy as np

        from lovi.audiolab import core
        rng = np.random.default_rng(1)
        t = np.arange(core.RATE) / core.RATE
        word = (np.sin(2 * np.pi * 220 * t) * .3).astype(np.float32)
        hush = lambda n: (rng.standard_normal(n) * .01).astype(np.float32)
        mono = np.concatenate([word, hush(core.RATE * 2), word, hush(core.RATE * 2), word])
        mono = mono + hush(len(mono))
        audio = np.stack([mono, mono])
        with tempfile.TemporaryDirectory() as folder:
            src = os.path.join(folder, "голос.wav")
            core.write(audio, src)
            out = skills.SKILLS["clean_voice"].run(
                [src], {"noise": True, "pauses": True, "loudness": -16, "format": "wav"},
                lambda s, c="": None, lambda: False, {"folder": folder})
            self.assertEqual(len(out), 1)
            result = core.read(out[0])
            self.assertLess(result.shape[1] / core.RATE, 5.5)        # паузы вырезаны: было 7 с
            self.assertGreater(result.shape[1] / core.RATE, 2.8)     # речь осталась
            heard = core.loud_total(core.loud_blocks(result))
            self.assertAlmostEqual(heard, -16, delta=2.0)
            self.assertLess(float(np.abs(result).max()), .95)


class Words(unittest.TestCase):
    def ask(self, words):
        return skills.understand(words, ["/tmp/голос.wav"])

    def test_phrases(self):
        self.assertEqual(self.ask("убери шум и паузы")[0][0], "clean_voice")
        step = self.ask("убери шум и паузы и сделай громкость -14 LUFS")[0]
        self.assertEqual((step[1]["pauses"], step[1]["loudness"]), (True, -14.0))
        self.assertEqual(self.ask("почисти голос")[0][0], "clean_voice")
        self.assertEqual(self.ask("сделай запись подкаста почище, убери паузы")[0][0], "clean_voice")

    def test_not_stolen(self):
        self.assertNotEqual((self.ask("убери голос, нужен минус") or [("",)])[0][0], "clean_voice")
        self.assertNotEqual((self.ask("определи темп") or [("",)])[0][0], "clean_voice")
        self.assertEqual(skills.understand("убери шум", []), [])      # без файла это разговор
