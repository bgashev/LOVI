import io
import os
import sys
import tarfile
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi.viewers import arc  # noqa: E402


class Arc(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.source = os.path.join(self.root, "Проект")
        os.makedirs(os.path.join(self.source, "пусто"))
        os.makedirs(os.path.join(self.source, "макеты"))
        Path(self.source, "заметки.txt").write_text("привет " * 5000, encoding="utf-8")
        Path(self.source, "макеты", "a b.bin").write_bytes(os.urandom(70000))

    def tree(self, folder):
        return {os.path.relpath(os.path.join(r, f), folder).replace("\\", "/"):
                Path(r, f).read_bytes() for r, _, files in os.walk(folder) for f in files}

    def test_edit_inside_the_archive(self):
        notes, bin_ = "Проект/заметки.txt", "Проект/макеты/a b.bin"
        for fmt, password in (("zip", ""), ("zip", "тайна1"), ("7z", "тайна1"), ("targz", "")):
            with self.subTest(fmt=fmt, password=password):
                out = tempfile.mkdtemp(dir=self.root)
                made = arc.create([self.source], os.path.join(out, "a" + arc.FORMATS[fmt]), fmt,
                                  5, password)

                def names():
                    return {e.name.rstrip("/") + ("/" if e.folder else "")
                            for e in arc.entries(made, password)}

                arc.rename(made, notes, "письмо.txt", password)
                self.assertIn("Проект/письмо.txt", names())
                arc.new_folder(made, "Проект", "новая", password)
                arc.move(made, [bin_], "Проект/новая", password)
                self.assertIn("Проект/новая/a b.bin", names())
                self.assertTrue(any(n.startswith("Проект/макеты") for n in names()), names())
                with self.assertRaises(arc.ArcError):
                    arc.move(made, ["Проект"], "Проект/новая", password)
                with self.assertRaises(arc.ArcError):
                    arc.rename(made, "Проект/письмо.txt", "новая", password)
                arc.remove(made, ["Проект/письмо.txt"], password)
                self.assertNotIn("Проект/письмо.txt", names())
                got = arc.extract(made, os.path.join(out, "сюда"), password=password)
                self.assertEqual(self.tree(got), {"новая/a b.bin": Path(
                    self.source, "макеты", "a b.bin").read_bytes()})
                self.assertEqual(os.listdir(out).count("a" + arc.FORMATS[fmt] + ".part"), 0)

    def test_every_format_comes_back_whole(self):
        for fmt, password in (("zip", ""), ("zip", "тайна1"), ("7z", ""), ("7z", "тайна1"),
                              ("targz", "")):
            with self.subTest(fmt=fmt, password=password):
                out = tempfile.mkdtemp(dir=self.root)
                made = arc.create([self.source], os.path.join(out, "a" + arc.FORMATS[fmt]), fmt,
                                  5, password)
                shares = []
                got = arc.extract(made, os.path.join(out, "сюда"), password=password,
                                  progress=shares.append)
                self.assertEqual(os.path.basename(got), "Проект")
                self.assertEqual(self.tree(got), self.tree(self.source))
                self.assertTrue(os.path.isdir(os.path.join(got, "пусто")))
                self.assertEqual(shares[-1], 1.0)
                if password:
                    for wrong in ("", "не тот"):
                        with self.assertRaises(arc.NeedPassword):
                            arc.test(made, wrong)

    def test_several_items_get_their_own_folder_and_nothing_is_overwritten(self):
        a, b = os.path.join(self.source, "заметки.txt"), os.path.join(self.source, "макеты")
        made = arc.create([a, b], os.path.join(self.root, "два.zip"))
        first = arc.extract(made, self.root)
        second = arc.extract(made, self.root)
        self.assertEqual(os.path.basename(first), "два")
        self.assertEqual(os.path.basename(second), "два (2)")
        self.assertEqual(arc.create([a], made), os.path.join(self.root, "два (2).zip"))
        only = arc.extract(made, tempfile.mkdtemp(dir=self.root), names=["макеты"])
        self.assertEqual(list(self.tree(only)), ["a b.bin"])

    def test_paths_never_leave_the_folder(self):
        path = os.path.join(self.root, "злой.zip")
        with zipfile.ZipFile(path, "w") as box:
            box.writestr("../../наружу.txt", "x")
            box.writestr("/abs.txt", "y")
            box.writestr("ok.txt", "z")
        tarred = os.path.join(self.root, "злой.tar")
        with tarfile.open(tarred, "w") as box:
            link = tarfile.TarInfo("ссылка")
            link.type, link.linkname = tarfile.SYMTYPE, "/etc"
            box.addfile(link)
            info = tarfile.TarInfo("../мимо")
            info.size = 1
            box.addfile(info, io.BytesIO(b"1"))
            info = tarfile.TarInfo("добро")
            info.size = 1
            box.addfile(info, io.BytesIO(b"1"))
        where = os.path.join(self.root, "x", "y")
        arc.extract(path, where)
        arc.extract(tarred, where)
        found = sorted(self.tree(os.path.join(self.root, "x")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "наружу.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "x", "мимо")))
        self.assertIn("y/добро", found)
        self.assertFalse(any("ссылка" in f for f in found))
        self.assertIsNone(arc.safe("C:\\win"))

    def test_old_russian_names_are_repaired(self):
        info = zipfile.ZipInfo("Отчёт.txt".encode("cp866").decode("cp437"))
        self.assertEqual(arc._russian(info), "Отчёт.txt")
        self.assertEqual(arc._russian(zipfile.ZipInfo("café.txt")), "café.txt")

    def test_cancel_and_junk_leave_nothing(self):
        stop = threading.Event()
        stop.set()
        with self.assertRaises(arc.Cancelled):
            arc.create([self.source], os.path.join(self.root, "no.zip"), cancel=stop)
        self.assertEqual(os.listdir(self.root), ["Проект"])
        for name in ("junk.zip", "junk.7z", "junk.tar.gz", "junk.txt"):
            path = os.path.join(self.root, name)
            Path(path).write_bytes(b"not an archive at all")
            with self.assertRaises(arc.ArcError):
                arc.entries(path)

    @unittest.skipUnless(arc.system_tar(), "нет bsdtar")
    def test_system_reader(self):
        import subprocess
        iso = os.path.join(self.root, "disk.iso")
        folder = "Проект/макеты"
        if sys.platform == "win32":  # tar.exe не создаёт диск из папки с кириллицей
            folder = "disk"
            os.makedirs(os.path.join(self.root, folder))
            Path(self.root, folder, "a.txt").write_text("a", encoding="utf-8")
        subprocess.run([arc.system_tar(), "--format", "iso9660", "-cf", iso, "-C", self.root,
                        folder], check=True)
        self.assertEqual(arc.kind(iso), "system")
        names = [e.name for e in arc.entries(iso) if not e.folder]
        self.assertEqual(len(names), 1, names)
        got = arc.extract(iso, os.path.join(self.root, "из диска"))
        self.assertEqual(len(self.tree(got) if os.path.isdir(got) else [got]), 1)


if __name__ == "__main__":
    unittest.main()
