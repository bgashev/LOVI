"""Чат на процессоре: короткие указания; окно без мелькания при растягивании."""
import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication, QWidget

from lovi import frame
from lovi.llm import engine, persona, skills

APP = QApplication.instance() or QApplication([])


class Short(unittest.TestCase):
    def test_greeting_is_cheap(self):
        self.assertFalse(skills.ASKS_LOVI.search("Привет ты тут?"))
        self.assertTrue(skills.ASKS_LOVI.search("Чего не хватает в LOVI STUDIO?"))
        self.assertLess(engine.tokens(persona.BRIEF), 400)
        self.assertLess(engine.tokens(persona.BRIEF + skills.BRIEF), 700)

    def test_only_fitting_actions(self):
        def names(*args):
            return [s["function"]["name"] for s in skills.near(*args)]
        self.assertIn("compress", names("сожми это видео", ["a.mp4"]))
        self.assertIn("remove_voice", names("удали голос из песни", ["a.mp3"]))
        self.assertIn("download", names("скачай https://youtu.be/abc"))
        self.assertIn("timer", names("выключи компьютер через час"))
        self.assertLessEqual(len(names("сожми это видео", ["a.mp4"])), 10)
        self.assertEqual(len(names("ъъъ")), len(skills.schemas()))


class Whole(unittest.TestCase):
    def test_animation_during_resize_paints_the_whole_window(self):
        window = QWidget()
        window.resize(400, 300)
        child = QWidget(window)
        child.setGeometry(10, 10, 20, 20)
        window.show()
        for _ in range(5):
            APP.processEvents()
        seen = []

        class Spy(QObject):
            def eventFilter(self, _, event):
                if event.type() == QEvent.Paint:
                    seen.append(event.region().boundingRect().size().toTuple())
                return False
        spy = Spy()
        window.installEventFilter(spy)

        def frame_of_child():
            seen.clear()
            child.update()
            for _ in range(4):
                APP.processEvents()
            return list(seen)
        held = [True]
        self.assertEqual(frame_of_child(), [(20, 20)])
        steady = frame.Steady(window, lambda: held[0])
        steady.begin()
        self.assertEqual(frame_of_child(), [(400, 300)])    # один полный кадр, без бесконечного цикла
        held[0] = False
        steady.check()
        frame_of_child()
        self.assertEqual(frame_of_child(), [(20, 20)])


if __name__ == "__main__":
    unittest.main()
