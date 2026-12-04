import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi.disk import scan  # noqa: E402


class Disk(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        same = os.urandom(2_000_000)
        for name, body in (("Видео/a.mp4", same), ("копии/a (2).mp4", same),
                           ("Видео/b.mov", os.urandom(1_000_000)), ("x/note.txt", b"hi" * 100)):
            path = Path(self.root, name)
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(body)
        try:
            os.symlink(self.root, os.path.join(self.root, "x", "круг"))
        except (OSError, NotImplementedError):
            pass

    def test_sizes_kinds_top_duplicates_forget(self):
        result = scan.scan(self.root)
        self.assertEqual((result.root.size, result.root.files), (5_000_200, 4))
        self.assertEqual(result.kinds["video"], [5_000_000, 3])
        self.assertEqual(result.top()[0].size, 2_000_000)
        self.assertEqual(result.root.children[0].name, "Видео")
        groups = scan.duplicates(result.root)
        self.assertEqual([len(g) for g in groups], [2])
        self.assertTrue(all(os.path.isfile(n.path) for n in groups[0]))
        video = result.root.children[0]
        scan.forget(result, video)
        self.assertEqual((result.root.size, result.root.files), (2_000_200, 2))
        self.assertEqual(len(result.top()), 1)
        self.assertEqual(result.kinds["video"], [2_000_000, 1])

    def test_cancel(self):
        self.assertTrue(scan.scan(self.root, cancel=lambda: True).cancelled)

    def test_squarify(self):
        rects = scan.squarify([6, 6, 4, 3, 2, 2, 1], 0, 0, 600, 400)
        self.assertEqual(len(rects), 7)
        self.assertAlmostEqual(sum(w * h for _, _, w, h in rects), 240000, delta=1)
        for x, y, w, h in rects:
            self.assertTrue(x >= -.01 and y >= -.01 and x + w <= 600.01 and y + h <= 400.01)

    def test_protected(self):
        self.assertTrue(scan.protected(str(Path.home())))
        self.assertTrue(scan.protected(os.path.abspath(os.sep)))
        self.assertFalse(scan.protected(os.path.join(self.root, "x")))
        if sys.platform == "win32":
            self.assertTrue(scan.protected("C:\\Windows\\System32"))
        elif sys.platform == "darwin":
            self.assertTrue(scan.protected("/System/Library"))
            self.assertFalse(scan.protected("/Applications/Some.app"))

    def test_human_and_volumes(self):
        self.assertEqual(scan.human(1536), "2 КБ")
        self.assertTrue(scan.volumes())


if __name__ == "__main__":
    unittest.main()
