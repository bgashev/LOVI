import os
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageDraw
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.02)


class GenFillFlow(unittest.TestCase):
    def setUp(self):
        from lovi import toolbox, ui
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "a.jpg")
        image = Image.new("RGB", (600, 400), (70, 110, 130))
        ImageDraw.Draw(image).ellipse((250, 150, 350, 300), fill=(20, 20, 20))
        image.save(self.src)
        self.win = ui.Window()
        self.win.resize(1280, 820)
        self.win.show()
        self.win.open_target("photo")
        self.page = self.win.findChild(toolbox.PhotoEdit)
        self.page.add([self.src])
        app.processEvents()

    def tearDown(self):
        self.win.close()

    def draw(self, tool, points):
        fill = self.page.fill
        fill.layer.tool = tool
        area = self.page.view.area()
        layer = fill.layer

        def at(f):
            return QPointF(area.left() + area.width() * f[0], area.top() + area.height() * f[1])

        def send(kind, f, down=True):
            point = at(f)
            event = QMouseEvent(kind, point, layer.mapToGlobal(point), Qt.LeftButton,
                                Qt.LeftButton if down else Qt.NoButton, Qt.NoModifier)
            QApplication.sendEvent(layer, event)

        send(QEvent.MouseButtonPress, points[0])
        for f in points[1:]:
            send(QEvent.MouseMove, f)
        send(QEvent.MouseButtonRelease, points[-1], False)
        app.processEvents()

    def test_lasso_makes_selection_and_island(self):
        fill = self.page.fill
        fill.toggle()
        self.assertTrue(fill.on)
        self.assertFalse(fill.layer.has())
        self.draw("lasso", [(.4, .3), (.6, .3), (.6, .8), (.4, .8), (.38, .5)])
        self.assertTrue(fill.layer.has())
        self.assertTrue(fill.island.shown)
        spin(.7)
        self.assertTrue(fill.island.isVisible())
        self.assertGreater(fill.island.width(), 150)   # «Убрать» и крестик

    def test_rect_and_brush(self):
        fill = self.page.fill
        fill.toggle()
        self.draw("rect", [(.2, .2), (.5, .6)])
        self.assertTrue(fill.layer.has())
        fill.layer.clear()
        self.assertFalse(fill.layer.has())
        self.draw("brush", [(.45, .4), (.5, .5), (.55, .6)])
        self.assertTrue(fill.layer.has())

    def test_rubber_takes_part_of_selection_back(self):
        fill = self.page.fill
        fill.toggle()
        self.draw("rect", [(.3, .3), (.7, .7)])
        fill.tools.chosen.emit("rubber")
        self.assertTrue(fill.layer.rubber)
        self.assertEqual(fill.layer.tool, "brush")
        fill.layer.size = 120
        self.draw("brush", [(.3, .3), (.4, .4), (.5, .5)])
        mask = fill.layer.full_mask((600, 400))
        self.assertEqual(mask.getpixel((190, 125)), 0)      # сняли
        self.assertEqual(mask.getpixel((400, 270)), 255)    # осталось
        fill.tools.chosen.emit("lasso")
        self.assertFalse(fill.layer.rubber)

    def test_brush_slider_and_wheel_stay_in_sync(self):
        fill = self.page.fill
        fill.toggle()
        fill.tools.tool = "brush"
        fill.tools.fit()
        self.assertTrue(fill.tools.has_slider())
        fill.tools.set_size(90)
        self.assertEqual(fill.layer.size, 90)
        fill.layer.size = 50
        fill.layer.sized.emit(50)
        self.assertEqual(fill.tools.size, 50)
        fill.tools.tool = "lasso"
        fill.tools.fit()
        self.assertFalse(fill.tools.has_slider())

    def test_full_mask_matches_photo_size(self):
        fill = self.page.fill
        fill.toggle()
        self.draw("rect", [(.3, .3), (.7, .7)])
        mask = fill.layer.full_mask((600, 400))
        self.assertEqual(mask.size, (600, 400))
        self.assertEqual(mask.getpixel((300, 200)), 255)
        self.assertEqual(mask.getpixel((5, 5)), 0)

    def test_blocked_when_cropped(self):
        self.page.look["turn"] = 1
        self.assertIn("сбрось", self.page.fill.blocked())

    def test_erase_flow_and_revert(self):
        from lovi.neural import inpaint
        old = inpaint.prepare, inpaint.erase

        def fake(picture, selection, progress=lambda *_: None, cancelled=lambda: False, run=None, strong=False, variant=0):
            progress(.5, "Дорисовываю фон")
            out = picture.copy()
            ImageDraw.Draw(out).rectangle((0, 0, out.width, out.height), fill=(70, 110, 130))
            return out

        inpaint.prepare, inpaint.erase = (lambda *a, **k: None), fake
        try:
            fill = self.page.fill
            fill.toggle()
            self.draw("rect", [(.3, .3), (.7, .7)])          # 16% кадра: столько нейросеть не потянет
            self.assertTrue(fill.island.heavy)
            fill.start()                                     # быстрая не берёт: предлагаем сильную
            self.assertEqual(fill.island.state, "choose")
            from lovi.llm.sure import Ask
            asks = self.page.window().findChildren(Ask)
            self.assertEqual(len(asks), 1)
            asks[0].hide()
            asks[0].deleteLater()
            fill.layer.clear()
            self.draw("rect", [(.3, .3), (.6, .65)])         # 10%: быстрой много, сильной в самый раз
            self.assertTrue(fill.island.heavy)
            fill.apply_strong(True)
            self.assertFalse(fill.island.heavy)
            fill.apply_strong(False)
            fill.layer.clear()
            self.draw("rect", [(.4, .4), (.55, .6)])
            self.assertFalse(fill.island.heavy)
            before = self.page.paths[0]
            fill.start()
            self.assertEqual(fill.island.state, "busy")
            spin(5.5)
            self.assertEqual(fill.island.state, "done")
            self.assertNotEqual(self.page.paths[0], before)
            fill.revert()
            self.assertEqual(self.page.paths[0], before)
            self.assertFalse(fill.island.shown)
        finally:
            inpaint.prepare, inpaint.erase = old

    def test_leave_hides_everything(self):
        fill = self.page.fill
        fill.toggle()
        self.draw("rect", [(.2, .2), (.5, .6)])
        fill.toggle()
        self.assertFalse(fill.on)
        self.assertFalse(fill.layer.isVisible())
        self.assertFalse(fill.tools.isVisible())


if __name__ == "__main__":
    unittest.main()
