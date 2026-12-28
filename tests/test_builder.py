"""Конструктор персонажа: выборы складываются в описание и промпт, помощник держится правил."""
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"), QT_QPA_PLATFORM="offscreen")

from types import SimpleNamespace

from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])
from lovi.pet import builder, forge, muse, rights, tell


def shop():
    room = QWidget()
    room.page = SimpleNamespace(clear_paper=lambda: QImage(8, 8, QImage.Format_RGB32))
    room.kept = {"look": "flat", "face": "usual", "build": "puffy"}
    room.desk = None
    one = forge.Forge(room)
    one.browse = lambda name: None
    room.resize(1100, 700)
    one.resize(1100, 700)
    room.show()
    app.processEvents()
    return room, one


class Builder(unittest.TestCase):
    def test_choices_become_the_prompt(self):
        room, one = shop()
        build = one.build
        self.assertTrue(build.isVisible())
        build.pick("Зверёк")
        build.forward()
        self.assertIn("лис", build.options())
        build.pick("лис")
        build.forward()
        build.pick("хитрец")
        build.pick("мечтатель")
        build.pick("соня")                                        # не больше двух
        self.assertEqual(build.answers["temper"], ["мечтатель", "соня"])
        build.own.setText("Шрек")
        build.take_own()
        self.assertIn("не делаем", build.note)
        build.consult()                                           # модели нет: вопрос из запаса
        self.assertTrue(build.question)
        answer = build.question[1][0]
        build.answer(answer)
        for _ in range(len(builder.STEPS)):
            if build.step()[0] != "done":
                build.surprise()
                build.forward()
        self.assertEqual(build.step()[0], "done")
        for word in ("Это: Зверёк.", "Персонаж: лис.", "Вид:", answer):
            self.assertIn(word, one.idea.text())
        self.assertTrue(one.make.isEnabled())
        build.grab()
        build.forward()                                           # «Скопировать промпт»
        self.assertEqual(one.step, 1)
        board = QGuiApplication.clipboard().text()
        self.assertTrue(board.startswith(tell.START) and "лис" in board)
        one.clean()
        self.assertEqual((build.answers, one.idea.text()), ({}, ""))

    def test_every_option_is_an_original(self):
        for kind, names in builder.WHO.items():
            for word in (kind, *names.split(", ")):
                self.assertEqual(rights.found(word), "", word)
        for _, _, options, *_ in builder.STEPS:
            for word in options:
                self.assertEqual(rights.found(word), "", word)
        for ask, options in muse.SPARE:
            self.assertEqual(rights.found(ask + " " + " ".join(options)), "")

    def test_model_answer_is_filtered(self):
        self.assertEqual(muse.read('Вот: {"question": "Что в рюкзаке?", "options": ["карта", "пикачу", "компас"]}'), ("Что в рюкзаке?", ("карта", "компас")))
        for bad in ("не знаю", '{"question": "Как у Шрека?", "options": ["а", "б"]}', '{"question": "Что?", "options": "карта"}', '{"question": "Что?", "options": ["одно"]}'):
            self.assertIsNone(muse.read(bad), bad)

    def test_model_is_asked_with_the_rules(self):
        seen = []

        class Server:
            def await_warm(self, *a): pass
            def start(self, *a): pass

            def chat(self, messages, *a, **k):
                seen.extend(messages)
                return '{"question": "Что на голове?", "options": ["шапка", "венок", "ничего"]}', 1.0
        found = muse.think(Server(), "m", "Персонаж: лис.", ("Что в кармане?",), lambda: False)
        self.assertEqual(found[0], "Что на голове?")
        self.assertIn("настоящих людей", seen[0]["content"])
        self.assertIn("лис", seen[1]["content"])


if __name__ == "__main__":
    unittest.main()
