"""Лёгкость: запуск без numpy, паузы на полном экране, лишнее не попадает в сборку."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "installer"))

import trim  # noqa: E402

from lovi import cores, quiet  # noqa: E402


class Light(unittest.TestCase):
    def test_window_does_not_need_numpy_to_import(self):
        code = "import sys, lovi.ui; sys.exit('numpy' in sys.modules)"
        done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                              env=dict(os.environ, QT_QPA_PLATFORM="offscreen"), timeout=180)
        self.assertEqual(done.returncode, 0, done.stderr[-2000:] or "numpy читается при запуске")

    def test_one_core_is_left_free(self):
        for count, want in ((1, 1), (2, 2), (4, 3), (8, 6), (16, 14)):
            with mock.patch.object(cores, "physical", lambda: count):
                self.assertEqual(cores.calm(), want, count)
        self.assertGreaterEqual(cores.physical(), 1)

    def test_resting_after_five_minutes(self):
        with mock.patch.dict(os.environ, {"QT_QPA_PLATFORM": "windows"}):
            with mock.patch.object(quiet, "idle_seconds", lambda: 299.0):
                self.assertFalse(quiet.resting())
            with mock.patch.object(quiet, "idle_seconds", lambda: 301.0):
                self.assertTrue(quiet.resting())

    def test_trim_removes_only_extras(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            names = ["qtwebengine_locales/ru.pak", "qtwebengine_locales/en-US.pak", "qtwebengine_locales/fr.pak",
                     "resources/qtwebengine_resources.pak", "resources/qtwebengine_devtools_resources.pak",
                     "translations/qtbase_ru.qm", "translations/qtbase_de.qm"]
            for name in names:
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(b"x")
            trim.main(folder)
            left = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
        self.assertEqual(left, sorted(["qtwebengine_locales/ru.pak", "qtwebengine_locales/en-US.pak",
                                       "resources/qtwebengine_resources.pak", "translations/qtbase_ru.qm"]))


if __name__ == "__main__":
    unittest.main()
