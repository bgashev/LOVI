import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
home = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"] = home

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])


class Pop(unittest.TestCase):
    def test_two_rows_and_close(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.resize(1100, 760)
        w.show()
        w.open_target("llm")
        for _ in range(10):
            app.processEvents()
        page = w.findChild(LlmPage)
        page.open_models("text")
        app.processEvents()
        self.assertTrue(page.panel.isVisible())
        self.assertEqual(len(page.panel.rows), 2)
        self.assertEqual([r.kind for r in page.panel.rows], ["text", "image"])
        page.panel.hide()
        self.assertFalse(page.panel.isVisible())
        w.close()


if __name__ == "__main__":
    unittest.main()
