"""После сканера: вопросы только по делу, паузы не наслаиваются, форшлаг-аккорд, педаль там, где её забыли, подсказки капсулой."""
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
from PySide6.QtCore import QPoint, QRect, QRectF
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])
from lovi import tips
from lovi.notation import derive, files, mei, sound
from lovi.notation.model import LEFT, Q, RIGHT, Event, Pitch, Score, Span
from lovi.omr.check import Check
from lovi.omr.reader import trace

C, E, G = Pitch(60, "C", 0), Pitch(64, "E", 0), Pitch(67, "G", 0)


def piece(bars=4):
    out = Score("Проба", "", 80, bars)
    out.meters = [(0, 4, 4)]
    return out


class Ask(unittest.TestCase):
    def test_only_what_matters(self):
        """Триоли без цифры, номера голосов и знаки вопроса не стоят; одинаковые правки — один вопрос; на сборник — не больше десятка."""
        plain = [trace.fix(0, 0, "length", ["ми"], "восьмая", "восьмая триоль"), trace.fix(0, 0, "voice", ["ми"], "1", "2"), trace.fix(0, 0, "sign", was="оттенок", now="педаль", why="знак понят иначе")]
        lost, cut = [trace.fix(0, 0, "gone", ["до"], "четверть")], [trace.fix(0, 0, "cut", ["ре"], "целая", "половинная")]
        box = (0, 0, 1, 1)
        places = [(0, box, .95, plain)] * 30 + [(0, box, .95, cut)] * 5 + [(0, box, .3, [])] * 20 + [(0, box, .95, lost)] * 3 + [(0, box, .97, [])] * 30
        main, rest = Check.sift(places)
        self.assertLessEqual(len(main), 10)
        self.assertEqual(max(row[4] for row in main + rest), 4)          # пять одинаковых «укорочено» — один вопрос
        self.assertTrue(any("не вошло" in " ".join(row[3]) for row in main))
        self.assertEqual(len(main) + len(rest), 1 + 20 + 1)
        self.assertEqual(Check.sift([(0, box, .95, plain)] * 57), ([], []))


class Paper(unittest.TestCase):
    def test_no_layers_of_rests(self):
        one = piece(1)
        one.events = [Event(1, 0, 4 * Q, RIGHT, 0, (G,)), Event(2, Q, Q, RIGHT, 1, (C,))]
        text = mei.Writer(one, 0, 1).measure(derive.bars(one, 0, 1)[0])
        self.assertEqual(text.count("<rest "), 0)                      # у левой руки пауза на весь такт, у второго голоса — пустое место
        self.assertEqual(text.count("<mRest"), 1)
        self.assertGreater(text.count("<space"), 0)

    def test_double_dot(self):
        items = derive.split(0, Q * 7 // 4, 4, 4)
        self.assertEqual(items, [(0, Q, 2)])
        self.assertTrue(all(dots < 2 for _, _, dots in derive.split(0, Q * 7 // 4, 4, 4, True)))

    def test_grace_chord(self):
        one = piece(1)
        one.events = [Event(1, 0, 4 * Q, RIGHT, 0, (G,), 0.0, ("gch",), (C, E))]
        path = os.path.join(home, "форшлаг.musicxml")
        open(path, "w", encoding="utf-8").write(files.musicxml(one))
        back = files.from_musicxml(path)
        self.assertEqual((back.events[0].arts, len(back.events[0].grace)), (("gch",), 2))
        starts = {round(x, 3) for x, _, midi, _ in sound.notes(back) if midi in (60, 64)}
        self.assertEqual(len(starts), 1)


class Foot(unittest.TestCase):
    def test_missing_pedal(self):
        """Та же фигура рядом стоит под педалью — держим её и здесь, а в другую фигуру не лезем."""
        one, figure = piece(3), (40, 47, 55, 52, 60, 59)
        for half in range(6):
            for n, midi in enumerate(figure if half < 5 else figure[::-1]):
                one.events.append(Event(one.fresh(), (half * 6 + n) * Q // 3, Q // 3, LEFT, 0, (Pitch(midi, "C", 0),)))
        one.spans = [Span(4 * Q, 6 * Q, "pedal", LEFT)]
        self.assertEqual([(s.t // Q, s.end // Q) for s in sound.feet(one)], [(0, 2), (2, 4), (4, 6), (6, 8), (8, 10)])
        one.spans = []
        self.assertEqual(sound.feet(one), [])


class Tips(unittest.TestCase):
    def test_zone_and_window(self):
        """У нарисованных кнопок у каждой свои слова, а капсула не вылезает за своё окно."""
        class Board(QWidget):
            def tip_at(self, point):
                return ("Повернуть", QRectF(780, 560, 40, 40)) if point.x() < 830 else ("Убрать", QRectF(840, 560, 40, 40)) if point.y() > 500 else ("", None)
        board = Board()
        board.setGeometry(100, 100, 900, 610)
        board.show()
        self.assertEqual(tips.said(board, QPoint(790, 570))[0], "Повернуть")
        self.assertEqual(tips.said(board, QPoint(850, 570)), ("Убрать", QRect(840, 560, 40, 40)))
        self.assertEqual(tips.said(board, QPoint(850, 10)), ("", None))
        hub = tips.Tips(app)
        hub.say(board, "Повернуть и ещё несколько слов, чтобы стало широко", QPoint(870, 590), QRect(860, 570, 40, 40))
        own, frame = hub.tip.geometry().adjusted(tips.PAD, tips.PAD, -tips.PAD, -tips.PAD), board.frameGeometry()
        self.assertTrue(frame.adjusted(-8, -8, 8, 8).contains(own), (own, frame))
        hub.look.stop()
        hub.tip.vanish()
        board.close()


if __name__ == "__main__":
    unittest.main()
