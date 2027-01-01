import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi import compress, convert, shellmenu, viewers  # noqa: E402


class ShellMenu(unittest.TestCase):
    def test_installer_has_every_entry(self):
        script = (ROOT / "installer" / "lovi.iss").read_text("utf-8-sig")
        for line in shellmenu.registry_lines():
            self.assertIn(line, script)
        # кроме меню там автозапуск обновлятора и запись камеры (CLSID): они не отсюда
        menu = [row for row in script.splitlines() if row.startswith("Root: HKCU") and "CurrentVersion\\Run" not in row and "\\CLSID\\" not in row]
        self.assertEqual(len(menu), len(shellmenu.registry_lines()))

    def test_menu_offers_only_what_the_screen_takes(self):
        for ext in shellmenu.extensions("--convert"):
            self.assertIn(convert.kind_of("a" + ext), convert.KINDS, ext)
        for ext in shellmenu.extensions("--compress"):
            self.assertTrue(compress.kind_of("a" + ext), ext)

    def test_request_travels_between_copies(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "фото с пробелом.jpg")
            Path(path).write_bytes(b"1")
            wanted = shellmenu.request(["LOVI.exe", "--compress", path])
            self.assertEqual(wanted, (2, [path]))
            self.assertEqual(shellmenu.unpack(shellmenu.pack(wanted)), wanted)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "любой.zip")
            Path(path).write_bytes(b"1")
            wanted = shellmenu.request(["LOVI.exe", "--phone", path])
            self.assertEqual(wanted, (shellmenu.PHONE, [path]))
            self.assertEqual(shellmenu.unpack(shellmenu.pack(wanted)), wanted)
        self.assertIsNone(shellmenu.request(["LOVI.exe", "--tray"]))
        self.assertIsNone(shellmenu.request(["LOVI.exe", "--convert", "/нет/такого.jpg"]))
        for junk in (b"show", b"", b"{}", b"[1]", b"\xff"):
            self.assertIsNone(shellmenu.unpack(junk))


    def test_open_with_names(self):
        script = "\n".join(shellmenu.registry_lines())
        for kind, exe in shellmenu.LAUNCHERS.items():
            self.assertIn('""{app}\\%s"" ""%%1""' % exe, script)
        self.assertEqual(set(shellmenu.LAUNCHERS), set(viewers.KINDS))

    def test_bare_path_opens_viewer(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.mp3")
            open(path, "wb").close()
            self.assertEqual(shellmenu.request(["LOVI.exe", path]), (shellmenu.VIEW, [path]))
            self.assertIsNone(shellmenu.request(["LOVI.exe", "--tray"]))
            self.assertIsNone(shellmenu.request(["LOVI.exe"]))

if __name__ == "__main__":
    unittest.main()
