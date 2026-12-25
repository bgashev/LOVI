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
        self.assertEqual({r.kind for r in page.panel.rows}, {"text"})   # рисования больше нет
        pop = page.panel
        for _ in range(4):
            app.processEvents()
        places = pop.columns(pop.holder.width())
        order = sorted(places, key=lambda k: places[k][0])
        self.assertEqual(order[:2], ["name", "size"])                   # вес сразу после названия
        for a, b in zip(order, order[1:]):
            self.assertLess(sum(places[a]), places[b][0])               # столбцы не наезжают
        pop.balance.go(1.0)
        smart = [r.row["key"] for r in pop.ordered()]
        pop.balance.go(0.0)
        self.assertNotEqual(smart, [r.row["key"] for r in pop.ordered()])
        self.assertEqual(pop.chosen, pop.best)
        pop.sort("size")
        gb = [__import__("lovi.llm.fitness", fromlist=["x"]).weight(r.row["key"]) for r in pop.ordered()]
        self.assertEqual(gb, sorted(gb, reverse=True))
        pop.sort("size")
        self.assertEqual([r.row["key"] for r in pop.ordered()][0], min(pop.rows, key=lambda r: __import__("lovi.llm.fitness", fromlist=["x"]).weight(r.row["key"])).row["key"])
        pop.balance.go(.5)
        self.assertEqual(pop.sorting, ("", True))                        # ползунок возвращает свой порядок
        for wide in (1100, 760, 720):
            w.resize(wide, 680)
            for _ in range(6):
                app.processEvents()
            pop.place()
            self.assertTrue(pop.rect().contains(pop.body.geometry()))
            pop.grab()
        page.panel.hide()
        self.assertFalse(page.panel.isVisible())
        w.close()


if __name__ == "__main__":
    unittest.main()
