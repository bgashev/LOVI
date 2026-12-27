import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
home = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"] = home

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])


class Pop(unittest.TestCase):
    def test_three_rows_old_models_and_close(self):
        from lovi import ui
        from lovi.llm import fitness
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.resize(1100, 760)
        w.show()
        w.open_target("llm")
        for _ in range(10):
            app.processEvents()
        page = w.findChild(LlmPage)
        for key in ("qwen35-4b", "qwen35-9b", "ocr-glm"):          # своя из трёх и две с прошлых версий
            place = page.models.place(key)
            place.mkdir(parents=True, exist_ok=True)
            (place / "m.gguf").write_bytes(b"x" * 1024)
            (place / "model.json").write_text(json.dumps({"files": [["m.gguf", 1024]]}))
        page.models.refresh()
        page.choose("qwen35-4b")
        page.open_models("text")
        app.processEvents()
        pop = page.panel
        for _ in range(4):
            app.processEvents()
        self.assertEqual([r.row["key"] for r in pop.rows], ["qwen35-08b", "qwen35-2b", "qwen35-4b"])
        self.assertEqual(pop.best, page.starter())
        titles = [fitness.ROWS[r.row["key"]][1] for r in pop.rows]
        self.assertIn("Самая умная · 4B", titles)                  # своя стоит под своим именем
        self.assertFalse(hasattr(pop, "modes") or hasattr(pop, "balance"))
        self.assertLessEqual(pop.body.width(), 720)
        for wide in (1100, 760, 720):
            w.resize(wide, 680)
            for _ in range(6):
                app.processEvents()
            pop.place()
            self.assertTrue(pop.rect().contains(pop.body.geometry()))
            pop.grab()
        if os.environ.get("SHOT"):
            w.resize(1100, 760)
            for _ in range(60):
                app.processEvents()
                time.sleep(.01)
            w.grab().save(os.environ["SHOT"] + "plain.png")

        page.check_legacy()
        ask = page.asking
        self.assertIsNotNone(ask)
        self.assertFalse(page.panel.isVisible())
        self.assertIn("Qwen 3.5 · 9B · 1 МБ", ask.lines)
        self.assertIn("GLM-OCR · 1 МБ", ask.lines)
        self.assertTrue(page.models.place("qwen35-9b").exists())    # без нажатия ничего не стирается
        page.check_legacy()
        self.assertIs(page.asking, ask)                             # второе окно поверх не встаёт
        if os.environ.get("SHOT"):
            for _ in range(60):
                app.processEvents()
                time.sleep(.01)
            w.grab().save(os.environ["SHOT"] + "old.png")
        ask.done(True)
        app.processEvents()
        self.assertFalse(page.models.place("qwen35-9b").exists() or page.models.place("ocr-glm").exists())
        self.assertTrue(page.models.place("qwen35-4b").exists())
        self.assertEqual(page.models.legacy(), [])
        w.close()

    def test_refusing_leaves_lovi_ai_and_keeps_files(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.resize(1100, 760)
        w.show()
        w.open_target("llm")
        for _ in range(10):
            app.processEvents()
        page = w.findChild(LlmPage)
        place = page.models.place("gemma4-12b")
        place.mkdir(parents=True, exist_ok=True)
        (place / "m.gguf").write_bytes(b"x")
        with mock.patch.object(w.tools, "back") as back:
            page.asking = None
            page.check_legacy()
            page.asking.done(False)
        back.assert_called_once()
        self.assertTrue((place / "m.gguf").exists())
        w.close()


if __name__ == "__main__":
    unittest.main()
