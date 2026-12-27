"""Три строки окна моделей LOVI AI и сохранность настроек."""
import os
import tempfile
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi import store as app
from lovi.llm import catalog, fitness


class Words(unittest.TestCase):
    def test_every_offered_model_has_its_own_row(self):
        keys = [m["key"] for m in catalog.models()]
        self.assertEqual(list(fitness.ROWS), keys)
        self.assertEqual(list(fitness.WORDS), keys)
        titles = [title for _, title, _ in fitness.ROWS.values()]
        self.assertEqual(len(set(titles)), 3)
        for key, (_, title, _) in fitness.ROWS.items():
            self.assertTrue(title.endswith(catalog.find(key)["name"].split("· ")[1]), title)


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
