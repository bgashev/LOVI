"""Шторка выбора нижних кнопок."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi import pinsheet  # noqa: E402
from lovi.island import SHORT  # noqa: E402
from lovi.toolbox import SECTIONS, TOOLS  # noqa: E402


class Pins(unittest.TestCase):
    def test_every_tool_has_one_place(self):
        keys = [k for _, group in pinsheet.GROUPS for k in group]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(keys), {t[0] for t in (*SECTIONS, *TOOLS)})
        self.assertTrue(set(keys) <= set(SHORT))
        self.assertTrue(all(len(group) <= 6 for _, group in pinsheet.GROUPS))


if __name__ == "__main__":
    unittest.main()
