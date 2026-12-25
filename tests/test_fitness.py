"""Подбор модели LOVI AI: порядок под компьютер, замер скорости и сохранность настроек."""
import os
import tempfile
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi import store as app
from lovi.llm import catalog, fitness, store


def best(ram, balance, notes=None):
    return max(catalog.TOP, key=lambda k: fitness.score(k, balance, store.fit(catalog.find(k)["gb"], ram), notes))


class Fitness(unittest.TestCase):
    def test_seven_models_are_described(self):
        self.assertEqual(len(catalog.TOP), 7)
        for key in catalog.TOP:
            self.assertTrue(catalog.find(key) and key in fitness.FACTS and key in fitness.WORDS, key)

    def test_order_follows_computer_and_slider(self):
        self.assertEqual(best(16, 0), "qwen35-2b")
        self.assertEqual(best(16, .5), "qwen35-4b")
        self.assertEqual(best(16, 1), "qwen35-9b")
        self.assertEqual(best(32, 1), "gemma4-26b")   # на 16 ГБ она не влезает

    def test_plain_choice(self):
        """Обычный выбор: немного, без повторов, влезает в память, казахский есть."""
        keys = [m["key"] for m in catalog.models() if m["key"] not in catalog.OLD]
        for ram in (6, 8, 16, 32, 64):
            room = lambda k, ram=ram: store.fit(catalog.find(k)["gb"], ram)
            advised = catalog.starter(ram, store.fit)
            found = fitness.plain(keys, advised, room, "gpt-oss-20b")
            self.assertIn(advised, found)
            self.assertIn("gpt-oss-20b", found)
            self.assertTrue(3 <= len(found) <= 5, (ram, found))
            self.assertEqual(len({v[0] for v in found.values()}), len(found))
            for key in found:
                self.assertTrue(room(key) != "no" or key in (advised, "gpt-oss-20b"), (ram, key))
        for m in catalog.models():
            if m["key"] not in catalog.OLD:
                self.assertTrue(m["key"] in fitness.WORDS and fitness.facts(m["key"]), m["key"])

    def test_measured_speed_wins_and_corrects_the_rest(self):
        notes = fitness.remember(None, "qwen35-9b", 27.0, slow=False)
        self.assertEqual(fitness.speed("qwen35-9b", notes), (27.0, True))
        self.assertGreater(fitness.speed("qwen35-2b", notes)[0], 60)
        self.assertLess(fitness.speed("gemma4-26b", notes)[0], 27)   # в видеопамять целиком не влезет
        slow = fitness.remember(notes, "qwen35-4b", 9.0, slow=True)   # видеокарта отвалилась
        self.assertEqual(slow["seen"], {"qwen35-4b": 9.0})
        self.assertEqual(fitness.speed("нет такой"), (0.0, False))


class Settings(unittest.TestCase):
    def test_window_does_not_wipe_what_others_saved(self):
        """Условия HYPIR и MuScriptor терялись: окно затирало их своей старой копией."""
        with tempfile.TemporaryDirectory() as folder, \
                unittest.mock.patch.object(app, "data_dir", lambda: app.Path(folder)):
            window = app.load_settings()
            app.share_settings(window)
            try:
                app.save_settings({**app.load_settings(), "hypir_terms": True})
                window["theme"] = "dark"
                app.save_settings(window)
                kept = app.load_settings()
            finally:
                app.share_settings(None)
            self.assertTrue(kept["hypir_terms"])
            self.assertEqual(kept["theme"], "dark")


if __name__ == "__main__":
    unittest.main()
