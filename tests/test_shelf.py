"""Полка моделей: свежий список, пропавшие и обновлённые модели."""
import json
import tempfile
import unittest
import urllib.error
from unittest import mock

from lovi.llm import catalog, shelf, store

KEY = "qwen35-08b"


def listing(size=10, sha="aa", name="m-Q4_K_M.gguf"):
    return [{"type": "file", "path": name, "lfs": {"size": size, "oid": sha}}]


class Shelf(unittest.TestCase):
    def setUp(self):
        self.models = store.Store(tempfile.mkdtemp())
        self.addCleanup(catalog.overlay, shelf.clean({}))

    def install(self):
        place = self.models.place(KEY)
        place.mkdir(parents=True)
        (place / "m-Q4_K_M.gguf").write_bytes(b"x" * 10)
        (place / "model.json").write_text(json.dumps(
            {"files": [["m-Q4_K_M.gguf", 10]], "sha": {"m-Q4_K_M.gguf": "aa"}}))

    def test_only_safe_entries_pass(self):
        good = {"key": "new-9b", "name": "Новая", "repo": "who/Model-GGUF", "quant": "Q4_0", "gb": 5}
        data = shelf.clean({"add": [good, dict(good, key="bad", repo="http://evil/x"),
                                    dict(good, key=KEY)],
                            "moved": {KEY: {"repo": "../..", "quant": "Q4_0"}}})
        self.assertEqual([m["key"] for m in data["add"]], ["new-9b"])
        self.assertEqual(data["moved"], {})
        catalog.overlay(data)
        self.assertIsNone(catalog.find("new-9b"))      # моделей всегда три: список с сервера их не добавляет
        self.assertEqual(len(catalog.models()), 3)

    def test_marks(self):
        self.install()
        model = catalog.find(KEY)
        for tree, mark in ((listing(), ""), (listing(sha="bb"), shelf.UPDATE),
                           (listing(size=11), shelf.UPDATE), ([], shelf.GONE)):
            with mock.patch.object(shelf, "tree", return_value=tree):
                self.assertEqual(shelf.look(self.models, model, {}), mark)
        with mock.patch.object(shelf, "tree", side_effect=shelf.Gone()):
            self.assertEqual(shelf.look(self.models, model, {}), shelf.GONE)

    def test_offline_keeps_old_marks(self):
        shelf.write(self.models.folder, {"checked": 5.0, "list": {}, "state": {KEY: shelf.GONE}})
        down = urllib.error.URLError("нет сети")
        with mock.patch.object(store, "_open", side_effect=down):
            result = shelf.check(self.models)
        self.assertFalse(result["reached"])
        self.assertEqual((result["checked"], result["state"]), (5.0, {KEY: shelf.GONE}))
        self.assertTrue(shelf.due(self.models.folder))

    def test_four_times_a_day(self):
        shelf.write(self.models.folder, {"checked": 1000.0, "list": {}, "state": {}})
        self.assertFalse(shelf.due(self.models.folder, now=1000 + 5 * 3600))
        self.assertTrue(shelf.due(self.models.folder, now=1000 + 6 * 3600))


if __name__ == "__main__":
    unittest.main()
