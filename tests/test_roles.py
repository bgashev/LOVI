"""Помощники со своими именами в диспетчере задач: выбор файла и сборка."""
import importlib.util
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from lovi import roles  # noqa: E402

spec = importlib.util.spec_from_file_location("roles_build", Path(ROOT, "installer", "roles.py"))
making = importlib.util.module_from_spec(spec)
spec.loader.exec_module(making)


class Choice(unittest.TestCase):
    def frozen(self, folder, system="win32"):
        return (mock.patch.object(sys, "frozen", True, create=True), mock.patch.object(sys, "platform", system),
                mock.patch.object(sys, "executable", os.path.join(folder, "LOVI.exe")))

    def test_own_file_when_it_is_there(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b, c = self.frozen(folder)
            with a, b, c:
                self.assertEqual(roles.command("dock", "--dock-keeper", "1"), [sys.executable, "--dock-keeper", "1"])
                own = Path(folder, "LOVI-Dock.exe")
                own.touch()
                self.assertEqual(roles.command("dock", "--dock-keeper", "1"), [str(own), "--dock-keeper", "1"])
                self.assertEqual(roles.program("scan"), sys.executable)

    def test_mac_and_sources_as_before(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "LOVI-Dock.exe").touch()
            a, b, c = self.frozen(folder, "darwin")
            with a, b, c:
                self.assertEqual(roles.command("dock"), [sys.executable])
        self.assertEqual(roles.command("loader", "--probe"), [sys.executable, os.path.join(ROOT, "main.py"), "--probe"])

    def test_names_are_different(self):
        menu = Path(ROOT, "lovi", "shellmenu.py").read_text(encoding="utf-8")       # запускатели просмотрщиков
        files = [file for file, _ in roles.ROLES.values()] + re.findall(r'"(LOVI-\w+\.exe)"', menu) + ["LOVI.exe"]
        self.assertEqual(len(files), len({file.lower() for file in files}))
        self.assertEqual(len(roles.ROLES), len({title for _, title in roles.ROLES.values()}))
        self.assertLessEqual(set(roles.JOBS.values()), set(roles.ROLES))


class Build(unittest.TestCase):
    def test_code_is_left_in_main_program(self):
        head, code = b"MZ" + bytes(500), b"PYZ\0" + bytes(range(256)) * 40
        parts = [(b"m", b"struct", 0, 3, 0, b"abc"), (b"s", b"main", 0, 4, 0, b"body"),
                 (b"o", b"pyi-contents-directory _internal", 0, 0, 0, b""), (b"z", b"PYZ.pyz", 0, len(code), 0, code)]
        whole = head + making.pack(parts, 313, b"python313.dll".ljust(64, b"\0"))
        base, small = making.slim(whole, "LOVI.exe")
        self.assertEqual(base, head)
        start, entries, python, library = making.unpack(base + small)
        self.assertEqual((start, python, library.rstrip(b"\0")), (len(head), 313, b"python313.dll"))
        self.assertEqual([entry[1] for entry in entries], [b"struct", b"lovi_role", b"main", parts[2][1], b"PYZ.pyz"])
        self.assertLess(len(small), len(code))
        import marshal
        space = {}
        with mock.patch.object(sys, "executable", os.path.join("папка", "LOVI-Dock.exe")):
            try:
                exec(marshal.loads(entries[1][5]), space)
                file, _, offset = sys._pyinstaller_pyz.rpartition("?")
            finally:
                del sys._pyinstaller_pyz
        self.assertEqual(file, os.path.join("папка", "LOVI.exe"))
        self.assertEqual(whole[int(offset):int(offset) + len(code)], code)

    def test_strange_program_stops_build(self):
        with self.assertRaises(SystemExit):
            making.slim(b"MZ" + bytes(100), "LOVI.exe")


if __name__ == "__main__":
    unittest.main()
