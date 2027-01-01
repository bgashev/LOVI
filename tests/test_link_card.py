"""Плашка ссылки: ожидание и настоящая причина неудачи."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from lovi import engine


class Reason(unittest.TestCase):
    def test_second_method_does_not_hide_the_real_one(self):
        with mock.patch.object(engine, "probe_video", side_effect=RuntimeError("HTTP Error 403: Forbidden")), \
                mock.patch.object(engine, "probe_photos", side_effect=RuntimeError("Unsupported URL: x")), \
                mock.patch.object(engine, "expand", side_effect=lambda url, _: url):
            with self.assertRaises(engine.Failure) as caught:
                engine.probe("https://youtu.be/das7T6rHlmo", {})
        self.assertIn("отказала", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
