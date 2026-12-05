"""Видеокарта включена по умолчанию, но выключенную человеком не включаем обратно."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lovi import store


class GpuDefault(unittest.TestCase):
    def test_default_and_upgrade_and_choice(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(store, "data_dir", lambda: Path(folder)):
            self.assertTrue(store.load_settings()["gpu"])          # новая установка
            (Path(folder) / "settings.json").write_text(json.dumps({"gpu": False, "theme": "dark"}))
            settings = store.load_settings()                       # обновление с 3.116
            self.assertTrue(settings["gpu"])
            self.assertEqual(settings["theme"], "dark")
            settings["gpu"] = False                                # выключил сам
            store.save_settings(settings)
            self.assertFalse(store.load_settings()["gpu"])


if __name__ == "__main__":
    unittest.main()
