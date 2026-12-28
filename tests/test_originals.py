"""Только новые персонажи: чужих и настоящих людей не создаём, кнопок «как в оригинале» и «из картинки» нет."""
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"), QT_QPA_PLATFORM="offscreen")

from PySide6.QtGui import QGuiApplication, QImage
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])
from lovi.pet import dream, kin, own, rights, tell


class Originals(unittest.TestCase):
    def test_names_are_caught_and_own_ideas_pass(self):
        for text in ("Шрек", "хочу шрека в шляпе", "Том и Джерри", "человек-паук", "робот из мультика", "кот как Пикачу", "Илон Маск",
                     "a mouse like Mickey", "воин из аниме", "губка боб", "нарисуй Чебурашку"):
            self.assertTrue(rights.found(text), text)
        for text in ("рыжий кот с сантиметром на шее", "енот-бариста в фартуке", "дракончик, который печёт хлеб", "маска на лице, марионетка", "стичка швов", "гном на трамплине", "мессия"):
            self.assertEqual(rights.found(text), "", text)
        idea = dream.Dream()
        for _ in range(200):
            words = idea.next()
            self.assertEqual(rights.found(words), "", words)

    def test_task_and_answer_refuse_copies(self):
        task = tell.rules("енот-бариста")
        self.assertIn('{"refused": true}', task)
        self.assertIn("RICHNESS AND CHARISMA", task)
        self.assertNotIn("FREE ART", task)
        for answer in ('{"refused": true}', '{"name": "Шрек", "parts": [{"id": "body", "draw": [{"oval": [0,-20,9,9], "fill": "#6B8E23"}]}]}'):
            with self.assertRaises(kin.Bad):
                own.read(answer)

    def test_workshop_stops_a_copy_and_has_no_copy_buttons(self):
        from types import SimpleNamespace
        from lovi.pet import forge
        room = QWidget()
        room.page = SimpleNamespace(clear_paper=lambda: QImage(8, 8, QImage.Format_RGB32))
        room.kept = {"look": "flat", "face": "usual", "build": "puffy"}
        room.desk = None
        shop = forge.Forge(room)
        shop.browse = lambda name: None
        room.resize(1100, 700)
        shop.resize(1100, 700)
        room.show()
        app.processEvents()
        self.assertFalse(hasattr(shop, "free") or hasattr(shop, "pic"))
        shop.idea.setText("весёлый шрек на болоте")
        shop.weigh()
        self.assertFalse(shop.make.isEnabled())
        self.assertIn("шрек", shop.banned)
        QGuiApplication.clipboard().setText("")
        shop.copy_task()
        self.assertEqual((shop.step, QGuiApplication.clipboard().text()), (0, ""))
        shop.grab()
        shop.idea.setText("весёлый болотный великан-садовник")
        shop.weigh()
        self.assertTrue(shop.make.isEnabled())
        shop.copy_task()
        self.assertTrue(QGuiApplication.clipboard().text().startswith(tell.START))


if __name__ == "__main__":
    unittest.main()
