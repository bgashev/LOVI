"""Сторож: ни один ползунок в программе не растягивается через весь экран. Хозяин просил об этом много раз."""
import os
import re
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

app = QApplication.instance() or QApplication([])
MOST = 262
ROOT = Path(__file__).resolve().parents[1] / "lovi"
# где рисуют линзу «Стекло» сами. Новый файл в списке не значится — сначала проверь, что ползунок в нём не длиннее MOST
KNOWN = """accent compressor converter cutoutparts dictate/page dock/page glide llm/cards/kit llm/chain llm/deed llm/erasecard llm/miniplayer llm/modelpop metro/orbit notation/parts
notation/soundlook office/details office/ribbon omr/tempoask prefs/kit scan/desk screenrec/keys showcase trimparts viewers/eqpanel viewers/stage visor/page voiceparts""".split()


class Short(unittest.TestCase):
    def stretched(self, item):
        """Ползунок в окне шириной 1500."""
        box = QWidget()
        column = QVBoxLayout(box)
        column.addWidget(item)
        box.resize(1500, 200)
        box.show()
        app.processEvents()
        self.addCleanup(box.close)
        return item

    def test_no_slider_is_wide(self):
        from lovi.cutoutparts import Slide as LayerSlide
        from lovi.glide import Glide
        from lovi.llm.cards.kit import Slide as CardSlide
        from lovi.omr.tempoask import Slide as TempoSlide
        from lovi.viewers.stage import Fader
        same = lambda v: str(v)
        for made, lane in ((Fader("Сила", 0, 100, 50, same, same), lambda s: s.groove().width()), (Glide("cut:soft", "Цветов", 0, 1, 0, 0, same), lambda s: s.track().width()),
                           (LayerSlide("soft", "Край", -4, 4, 0), lambda s: s.track().width()), (CardSlide(0, 9, 3), lambda s: s.width()), (TempoSlide(90), lambda s: s.width())):
            self.assertLessEqual(lane(self.stretched(made)), MOST, type(made))

    def test_fader_in_a_row(self):
        from lovi.viewers.stage import Fader
        one = self.stretched(Fader("Сила", 0, 100, 50, str, lambda _: None))
        QTest.mouseClick(one, Qt.LeftButton, pos=QPoint(40, 25))             # слово слева: значение на месте
        self.assertEqual(one.value(), 50)
        lane = one.groove()
        for x, want in ((lane.left() + 22, 0), (lane.center().x(), 50), (lane.right() - 22, 100)):
            QTest.mouseClick(one, Qt.LeftButton, pos=QPoint(round(x), 25))
            self.assertAlmostEqual(one.value(), want, delta=1)
        one.setMinimumWidth(0)
        one.resize(230, 50)                                                 # узко: как прежде, под словами
        self.assertEqual((one.groove().left(), one.groove().width()), (0, 230))

    def test_switch_lens_stays_inside(self):
        """Плашка выбора не вылетает за край переключателя, даже когда перелёт пружинит на крайнем слове."""
        import time
        from lovi.screenrec.keys import ModeSwitch
        from lovi.voiceparts import Segments
        words = (("a", "Все"), ("b", "Качаются"), ("c", "Готовые"), ("d", "Пауза"))
        for one, seat in ((ModeSwitch(words, marks=False), "place"), (Segments(words, "b", 90, 34, True), "pos_")):
            one.show()
            app.processEvents()
            for key in ("d", "a", "d"):
                one.select(key)
                seen, end = [], time.monotonic() + .5
                while time.monotonic() < end:
                    app.processEvents()
                    seen.append(getattr(one, seat))
                self.assertTrue(0 <= min(seen) and max(seen) <= 3, (type(one), min(seen), max(seen)))
                self.assertAlmostEqual(seen[-1], "abcd".index(key), delta=.02)
            one.close()

    def test_new_lenses_are_checked(self):
        found = {str(f.relative_to(ROOT).with_suffix("")).replace("\\", "/") for f in ROOT.rglob("*.py") if re.search(r"(?<!def )\bglass_lens\(", f.read_text(encoding="utf-8"))}
        self.assertEqual(sorted(found - set(KNOWN)), [], "новый ползунок: ограничь длину и добавь сюда")


if __name__ == "__main__":
    unittest.main()
