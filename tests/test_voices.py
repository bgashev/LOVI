import tempfile
import unittest
from unittest import mock

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from lovi.llm import voices
from lovi.llm.voicedock import Dock

app = QApplication.instance() or QApplication([])


class VoicesTest(unittest.TestCase):
    def test_names_cover_all_ten_voices_once(self):
        listed = [*voices.PAIR, *(n for _, group in voices.GROUPS for n in group)]
        self.assertEqual(sorted(listed), list(range(10)))
        self.assertEqual((voices.name(0), voices.name(7)), ("LOVIENNA", "LOVIER"))
        self.assertTrue(all(voices.female(n) for n in voices.GROUPS[0][1]))
        self.assertFalse(any(voices.female(n) for n in voices.GROUPS[1][1]))

    def test_persona_speaks_in_own_gender_and_name_is_pronounced(self):
        self.assertIn("в женском роде", voices.persona(0))
        self.assertIn("в мужском роде", voices.persona(7))
        self.assertEqual(voices.pronounce("Я Lovier, а не LOVIENNA."), "Я Ловиэр, а не Ловиенна.")

    def test_dock_picks_voices_and_limits_speed(self):
        host = QWidget()
        host.resize(800, 700)
        dock = Dock(host, (QPushButton("a"), QPushButton("b")))
        dock.show_voice(0)
        picked, paced = [], []
        dock.picked.connect(picked.append)
        dock.paced.connect(paced.append)
        self.assertEqual(set(dock.cells()), set(voices.PAIR))  # остальные спрятаны
        QTest.mouseClick(dock, Qt.LeftButton, Qt.NoModifier, dock.cells()[7].center().toPoint())
        dock.show_voice(5)  # не из пары: список открыт сразу
        self.assertEqual(len(dock.cells()), 10)
        track = dock.track()
        for x in (dock.bars(track).left() + 1, dock.bars(track).right() - 1):
            QTest.mouseClick(dock, Qt.LeftButton, Qt.NoModifier,
                             QPoint(int(x), int(track.center().y())))
        self.assertEqual((picked, paced), ([7], [.5, 1.5]))
        felt, track = [], dock.mood_track()
        dock.felt.connect(felt.append)
        for x in (dock.bars(track).left() + 1, dock.bars(track).right() - 1):
            QTest.mouseClick(dock, Qt.LeftButton, Qt.NoModifier,
                             QPoint(int(x), int(track.center().y())))
        self.assertEqual(felt, [0, len(voices.MOODS) - 1])
        # тянем плавно, отпустили — волна примагнитилась к шагу
        bars = dock.bars(dock.track())
        y = int(dock.track().center().y())
        spot = QPoint(int(bars.left() + bars.width() * .73), y)
        QTest.mousePress(dock, Qt.LeftButton, Qt.NoModifier, spot)
        self.assertAlmostEqual(dock.at["speed"], .73, delta=.02)
        QTest.mouseRelease(dock, Qt.LeftButton, Qt.NoModifier, spot)
        self.assertEqual((dock.speed, round(dock.at["speed"], 2)), (1.2, .7))

    def test_mood_changes_words_not_the_voice(self):
        self.assertEqual(voices.tone("Ура!! Готово!", 0), "Ура. Готово.")
        self.assertEqual(voices.tone("Ура!", 2), "Ура!")
        self.assertIn("Ловиэр", voices.hello(7, 3))
        self.assertIn(voices.MOODS[3][1], voices.persona(0, 3))


if __name__ == "__main__":
    unittest.main()
