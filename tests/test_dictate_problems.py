"""Понятные ошибки «Диктовки везде»: каждому случаю — заголовок, подсказка и кнопка."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lovi.dictate import problems  # noqa: E402

KINDS = ("nomodel", "broken", "denied", "nomic", "busy", "silent", "stuck", "hotkey", "part",
         "offline", "nospace", "dlfail", "failed", "chat", "prev", "loading", "ready", "micset",
         "pick", "opened")


class Describe(unittest.TestCase):
    def test_every_case_on_both_systems(self):
        for mac in (False, True):
            for kind in KINDS:
                found = problems.describe(kind, mac=mac, mic="AirPods Pro", detail="тест", back="denied")
                self.assertTrue(found.title, kind)
                self.assertIn(found.tone, problems.TONES, kind)
                # ошибка без кнопок только мягкая: сама уходит и говорит, что нажать
                if not found.soft and kind != "pick":
                    self.assertTrue(found.actions, kind)

    def test_missing_model_offers_download(self):
        fresh = problems.describe("nomodel")
        self.assertEqual(fresh.actions[0][1], "download")
        self.assertIn("520", fresh.actions[0][0])
        half = problems.describe("nomodel", partial=300_000_000)
        self.assertIn("220", half.actions[0][0])

    def test_settings_links_per_system(self):
        self.assertEqual(problems.link("mic", mac=False), "ms-settings:privacy-microphone")
        self.assertEqual(problems.link("sound", mac=False), "ms-settings:sound")
        self.assertIn("Privacy_Microphone", problems.link("mic", mac=True))
        self.assertIn("Privacy_Accessibility", problems.link("keys", mac=True))
        acts = [a for _, a in problems.describe("hotkey", mac=True).actions]
        self.assertIn("open:keys", acts)
        acts = [a for _, a in problems.describe("hotkey", mac=False).actions]
        self.assertIn("key", acts)

    def test_silent_names_microphone(self):
        self.assertIn("Realtek", problems.describe("silent", mic="Realtek Audio").hint)

    def test_loading_shows_percent(self):
        found = problems.describe("loading", share=.415, line="214 из 520 МБ")
        self.assertIn("42%", found.title)
        self.assertEqual(found.share, .415)


class Classify(unittest.TestCase):
    def test_known_errors(self):
        cases = {
            "модель распознавания не открылась, скачай её ещё раз": "broken",
            "модель распознавания повреждена, скачай её ещё раз": "broken",
            "не хватает компонента распознавания речи": "part",
            "Микрофон не найден": "nomic",
            "Не получилось открыть микрофон": "busy",
            "Ещё дописываю прошлую фразу, подожди секунду": "prev",
            "что-то непонятное": "failed",
        }
        for text, kind in cases.items():
            self.assertEqual(problems.classify(text)[0], kind, text)

    def test_download_errors(self):
        self.assertEqual(problems.classify_download("на диске не хватит места: нужно 0.6 ГБ")[0], "nospace")
        self.assertEqual(problems.classify_download("нет связи с хранилищем моделей, проверь интернет")[0],
                         "offline")
        self.assertEqual(problems.classify_download("хранилище моделей ответило 500")[0], "dlfail")


if __name__ == "__main__":
    unittest.main()
