import os
import struct
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi import fileicons, shellmenu


class Registry:
    HKEY_CURRENT_USER, KEY_READ, KEY_WRITE, REG_SZ = 0, 1, 2, 1

    def __init__(self, names):
        self.values = {f"Software\\Classes\\LOVI.{n}\\DefaultIcon": "" for n in names}

    def OpenKey(self, _root, key, *_):
        if key not in self.values:
            raise OSError
        registry = self

        class Key:
            def __enter__(self):
                return key

            def __exit__(self, *_):
                registry.closed = True

        return Key()

    def QueryValueEx(self, key, _):
        return self.values[key], 1

    def SetValueEx(self, key, _name, _zero, _kind, value):
        self.values[key] = value


class FileIconsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_icons_are_written_and_switched(self):
        with tempfile.TemporaryDirectory() as folder:
            fileicons.write_all(folder)
            data = Path(folder, "torrent-light.ico").read_bytes()
            self.assertEqual(struct.unpack("<HHH", data[:6]), (0, 1, len(fileicons.SIZES)))
            registry, told = Registry(("mp4", "mp3", "magnet")), []
            self.assertTrue(fileicons.apply("light", folder, registry, lambda *a: told.append(a)))
            values = " ".join(registry.values.values())
            for name in ("mp4-light.ico", "mp3-light.ico", "torrent-light.ico"):
                self.assertIn(name, values)
            self.assertFalse(fileicons.apply("light", folder, registry, lambda *a: told.append(a)))
            self.assertEqual(len(told), 1)

    def test_tone(self):
        self.assertEqual(fileicons.tone_for("light", True, True), "light")
        self.assertEqual(fileicons.tone_for("app", True, False), "dark")
        self.assertEqual(fileicons.tone_for("system", True, False), "light")

    def test_every_registered_icon_exists(self):
        script = "\n".join(shellmenu.registry_lines())
        for key in fileicons.EXT:
            self.assertIn("icons\\" + fileicons.file_name(key, "dark"), script)
        for key in ("svg", "gif", "mkv", "flac", "rar", "7z", "heic"):
            self.assertIn("LOVI." + key, script)

    def test_every_icon_is_drawn(self):
        with tempfile.TemporaryDirectory() as folder:
            fileicons.write_all(folder)
            for key in fileicons.all_keys():
                for tone in fileicons.TONES:
                    self.assertTrue(Path(folder, fileicons.file_name(key, tone)).is_file(), key)


if __name__ == "__main__":
    unittest.main()
