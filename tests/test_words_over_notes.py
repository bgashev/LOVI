"""«Расшифровка» и экран нот не показываются одновременно."""
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi.analysis.page import AnalysisPage
from lovi.ui import Window


class Layers(unittest.TestCase):
    def test_words_hide_notes_and_bring_them_back(self):
        app = QApplication.instance() or QApplication([])
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        with mock.patch.dict(os.environ, {"LOVI_DATA": folder.name}):
            window = Window()
            self.addCleanup(window.close)
            window.tools.open("analysis")
            page = window.tools.page
            self.assertIsInstance(page, AnalysisPage)
            app.processEvents()
            page.score.show()
            with mock.patch.object(page, "open_notes") as reopen:
                page.open_words()
                self.assertTrue(page.score.isHidden())
                self.assertTrue(page.writing())
                page.words.close_view()
                reopen.assert_called_once()
            self.assertFalse(page.writing())


if __name__ == "__main__":
    unittest.main()
