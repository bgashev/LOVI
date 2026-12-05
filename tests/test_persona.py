import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from lovi import store as appstore
from lovi.llm import persona


class PersonaTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        patch = mock.patch.object(appstore, "data_dir", lambda: Path(self.temp.name))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.temp.cleanup)

    def test_five_personas_and_skills(self):
        book = persona.Book()
        made = [book.add() for _ in range(6)]
        self.assertIsNone(made[-1])
        first = made[0]
        skill = os.path.join(self.temp.name, "гармония.md")
        Path(skill).write_text("Предлагай два варианта", encoding="utf-8")
        book.attach(first, skill)
        with self.assertRaises(ValueError):
            book.attach(first, __file__)
        first.update(name="Маэстро", rules="Базу не объясняй")
        book.select(first["id"])
        text = persona.instructions(persona.Book(), persona.Memory())
        self.assertIn("Маэстро", text)
        self.assertIn("Предлагай два варианта", text)
        book.remove(first["id"])
        self.assertEqual((len(book.items), book.active), (4, None))

    def test_instructions_stay_small(self):
        book, memory = persona.Book(), persona.Memory()
        item = book.add()
        item.update(rules="п" * 4000, goal="ц" * 900,
                    facts=[{"text": "ф" * 300, "date": ""} for _ in range(50)])
        for n in range(3):
            path = os.path.join(self.temp.name, f"{n}.md")
            Path(path).write_text("н" * 5000, encoding="utf-8")
            book.attach(item, path)
        for n in range(80):
            memory.add("Основное", f"{n} " + "м" * 180)
        book.select(item["id"])
        text = persona.instructions(book, memory)
        self.assertLessEqual(len(text), persona.ALL_LIMIT)
        self.assertIn("Навык «0.md»", text)

    def test_memory_learns_and_replaces(self):
        memory = persona.Memory()
        got = persona.learn(memory, "Меня зовут Влад, я живу в Павлодаре. У меня есть айфон 16 Pro.")
        self.assertEqual({i["cat"] for i in got}, {"Личное", "Имущество"})
        persona.learn(memory, "я живу в Астане")
        self.assertEqual([i["text"] for i in memory.items if i["key"] == "city"], ["Живёт в Астане"])
        self.assertEqual(persona.sort_into("терпеть не могу воду в ответах"), "Предпочтения: не терпит")
        self.assertEqual(persona.sort_into("мой друг Арман"), "Окружение")
        self.assertEqual(persona.sort_into("я работаю дизайнером"), "Сфера деятельности")
        self.assertIsNone(memory.add("Основное", "мой пароль qwerty"))
        self.assertIsNone(memory.add("Основное", "карта 4400 4301 1234 5678"))
        self.assertEqual(persona.learn(memory, "какая погода?"), [])
        memory.auto = False
        self.assertEqual(persona.learn(memory, "я люблю джаз"), [])

    def test_remember_command(self):
        self.assertEqual(persona.asked_to_remember("Запомни: я пью кофе без сахара"),
                         "я пью кофе без сахара")
        self.assertEqual(persona.asked_to_remember("запомни, что мой брат — Ерлан"),
                         "мой брат — Ерлан")
        self.assertEqual(persona.asked_to_remember("запомни это"), "")
        self.assertEqual(persona.asked_to_remember("ты запомнил меня?"), "")

    def test_interview(self):
        self.assertEqual(len(persona.QUESTIONS), 30)
        talk = persona.Interview("x", "text")
        talk.hear("помогать с музыкой")
        talk.hear("пропусти")
        talk.hear("назад")
        self.assertEqual(talk.step, 1)
        talk.hear("хватит")
        self.assertTrue(talk.done)
        self.assertIn("помогать с музыкой", talk.plain_summary())

    def test_orbs(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QImage, QPainter
        from PySide6.QtWidgets import QApplication

        from lovi.llm import orbs
        app = QApplication.instance() or QApplication([])
        self.assertEqual(persona.fresh()["orb"], "swarm")
        self.assertEqual(set(orbs.DRAW), {key for key, _ in orbs.KINDS} - {"swarm"})
        for kind in orbs.DRAW:
            image = QImage(240, 210, QImage.Format_ARGB32)
            image.fill(0)
            painter = QPainter(image)
            orbs.paint(kind, painter, QPointF(120, 105), 72, 2.0, 1.0, .5, .5)
            painter.end()
            self.assertTrue(any(image.pixelColor(x, 105).alpha() for x in range(240)), kind)

    def test_avatar_prompt(self):
        item = persona.fresh(7)
        self.assertIn("realistic ID photo of an adult man", persona.avatar_prompt(item, "очки, свитер"))
        for bad in ("голая женщина", "ребёнок", "nude", ""):
            with self.assertRaises(ValueError):
                persona.avatar_prompt(item, bad)

    def test_avatar_is_small(self):
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QApplication
        from lovi.llm import media, personaui
        QApplication.instance() or QApplication([])
        model = media.IMAGE[0]
        files = {path.rsplit("/", 1)[-1]: path for _, path, _ in model["parts"]}
        line = media.command("sd", model, files, "x", "1:1", "o.png", side=persona.RENDER)
        self.assertEqual((line[line.index("-W") + 1], line[line.index("-H") + 1]), ("320", "320"))
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.png")
            image = QImage(320, 320, QImage.Format_RGB32)
            image.fill(0)
            image.save(path)
            personaui.shrink(path)
            self.assertEqual(QImage(path).width(), 300)


if __name__ == "__main__":
    unittest.main()
