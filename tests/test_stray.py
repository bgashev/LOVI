"""Ни при запуске, ни при открытии инструментов не мелькают лишние системные окна."""
import os
import tempfile
import time
import traceback
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])


class Watch:
    """Запоминает каждый виджет, который наш код показал голым отдельным окном."""

    def __init__(self, case):
        self.seen = []
        for name in ("show", "setVisible"):
            real = getattr(QWidget, name)

            def spy(item, *args, real=real):
                if (args[0] if args else True) and item.isWindow() and item.windowFlags() & Qt.WindowType_Mask == Qt.Window and type(item).__name__ != "Window":
                    path = [f"{os.path.basename(f.filename)}:{f.lineno}" for f in traceback.extract_stack() if f"{os.sep}lovi{os.sep}" in f.filename][-4:-1]
                    self.seen.append((type(item).__name__, path))
                return real(item, *args)
            patch = mock.patch.object(QWidget, name, spy)
            patch.start()
            case.addCleanup(patch.stop)


class Stray(unittest.TestCase):
    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(.004)

    def test_start_and_tools(self):
        from lovi import toolbox, ui
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {"LOVI_DATA": folder.name})
        patch.start()
        self.addCleanup(patch.stop)
        watch = Watch(self)
        window = ui.Window()
        self.addCleanup(window.close)
        window.open_start()
        window.play_intro()
        window.show()
        self.spin(2.5)
        self.assertEqual(watch.seen, [])
        window.set_section(ui.TOOLS)
        for key in (*toolbox.FULL, *toolbox.PAGES):
            if key in ("llm", "editor", *os.environ.get("SKIP", "").split()):
                continue
            window.tools.back(False)
            window.tools.open(key)
            self.spin(.15)
        self.assertEqual(watch.seen, [])


if __name__ == "__main__":
    unittest.main()
