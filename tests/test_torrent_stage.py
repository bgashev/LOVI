"""Стадии загрузки: после паузы должно быть видно, что программа ищет участников, а не зависла."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from lovi.torrent import engine
except ImportError:
    engine = None


@unittest.skipIf(engine is None, "нет libtorrent")
class Stages(unittest.TestCase):
    def test_after_resume(self):
        self.assertEqual(engine.stage_of("downloading", 0, 0), "search")
        self.assertEqual(engine.stage_of("downloading", 3, 0), "wait")
        self.assertEqual(engine.stage_of("downloading", 3, 500_000), "load")
        self.assertEqual(engine.stage_of("checking_files", 0, 0), "check")
        self.assertEqual(engine.stage_of("downloading", 0, 0, paused=True), "pause")
        self.assertIn("ищу участников", engine.stage_text("search", .4, "Качаю"))


if __name__ == "__main__":
    unittest.main()
