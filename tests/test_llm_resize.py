"""LOVI AI: при растягивании окна поле ввода стоит на месте в том же кадре, без отложенной перекладки."""
import os
import sys
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
home = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["LOCALAPPDATA"] = home

from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])


class Stretch(unittest.TestCase):
    def test_dock_is_final_right_after_resize(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.resize(1100, 760)
        w.show()
        self.addCleanup(w.hide)
        w.open_target("llm")
        for _ in range(20):
            app.processEvents()
        page = w.findChild(LlmPage)
        high = page.height()
        # вверх и вниз, в том числе там, где колонка стоит по центру (правый край и дёргался)
        for width in (1100, 1140, 1200, 1330, 1500, 1800, 1470, 1210, 1050, 960, 1300):
            page.resize(width, high)          # без processEvents: так же рисует Windows при растягивании
            wide = page.stack.width()
            room = wide - 140
            roomy = max(0.0, min(1.0, (wide - 1240) / 460))
            column = min(round(760 + 140 * roomy), room)
            left = page.dock.mapTo(page.stack, QPoint(0, 0)).x()
            self.assertEqual((left, page.dock.width()), (70 + (room - column) // 2, column), width)
        # микрофон и отправка: на одной оси и по середине высоты поля
        page.gate.locked = False           # без модели поле закрыто капсулой «Скачать»: открываем
        page.gate.unlock()
        page.resize(1100, high)
        page.dock.layout().activate()
        for _ in range(10):
            app.processEvents()
        mic, send = (b.geometry().center().y() for b in (page.mic_btn, page.send_btn))
        self.assertLessEqual(abs(mic - send), 1, (page.mic_btn.geometry(), page.send_btn.geometry(), page.dock.size()))
        self.assertLessEqual(abs(send - page.dock.height() / 2), 1.5)
        self.assertEqual(page.send_btn.goal, 0.0)          # пусто: стрелка тихая
        # временно: снимок поля с сугробом в журнал сборки, чтобы увидеть глазами
        import base64
        from PySide6.QtCore import QBuffer, QByteArray, QRect
        from lovi import snow, widgets
        from unittest import mock
        os.environ["LOVI_SEASON"] = "1"
        was = dict(widgets.T)
        widgets.T.update(widgets.THEMES["dark"], ac="#9296f8")
        mock.patch.object(snow, "reduced_motion", lambda: False).start()
        self.addCleanup(mock.patch.stopall)
        self.addCleanup(widgets.T.update, was)
        snow.switch(True)
        page.gate.locked = False           # пока крутились события, поле могли закрыть снова
        page.gate.unlock()
        page.drift.place()
        page.drift.heights = list(page.drift.limit)
        page.drift.changed()
        self.assertTrue(page.drift.isVisible())
        at = page.dock.mapTo(page, QPoint(0, 0))
        shot = page.grab(QRect(at.x() - 20, at.y() - 30, page.dock.width() + 40, page.dock.height() + 45))
        data = QByteArray()
        box = QBuffer(data)
        box.open(QBuffer.WriteOnly)
        shot.save(box, "PNG")
        print("SNAP" + base64.b64encode(bytes(data)).decode())
        page.input.setPlainText("привет")
        self.assertEqual(page.send_btn.goal, 1.0)


if __name__ == "__main__":
    unittest.main()
