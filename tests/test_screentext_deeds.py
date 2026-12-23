"""«Текст с экрана»: готовые действия, проверка ответа модели и карточка без разговоров."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

app = QApplication.instance() or QApplication([])

from lovi.screentext import card, deeds, smart  # noqa: E402

SOURCE = "Скидка на окна 20 процентов\nЗвоните +7 (701) 123-45-67\nСайт voob.kz, почта mia@mail.kz"


class Server:
    alive, model, wire, eyes = True, "m.gguf", None, ""

    def __init__(self, answer):
        self.answer = answer

    def chat(self, messages, *_, **__):
        self.messages = messages
        return self.answer, 5.0


def work(kind, answer, text=SOURCE):
    server = Server(answer)
    return deeds.work(kind, text, "m.gguf", server, lambda *_: None, lambda: False), server


class Deeds(unittest.TestCase):
    def test_finds(self):
        self.assertEqual({f[0]: f[2] for f in deeds.finds(SOURCE)},
                         {"mail": "mailto:mia@mail.kz", "open": "https://voob.kz", "phone": "tel:+77011234567"})
        self.assertEqual(deeds.finds("2 сл/с, 7,2 ГБ, версия 3.138, 12.05.2026"), [])

    def test_chatter_is_cut_and_own_text_is_kept(self):
        made, server = work("to:en", "Конечно, вот перевод:\n\n20 percent off windows\n\nЕсли нужно, могу ещё помочь!")
        self.assertEqual(made, "20 percent off windows")
        self.assertEqual(server.messages[0]["role"], "system")
        self.assertEqual(deeds.strip("Готово:\nпункт", "Готово:\nпункт"), "Готово:\nпункт")
        self.assertEqual(deeds.strip("а\n" * 40), "а\nа\nа")

    def test_answer_instead_of_text_is_refused(self):
        with self.assertRaises(deeds.Odd):
            work("fix", "Привет! Я LOVI AI, твой помощник. Какая задача сейчас перед тобой стоит?")
        self.assertTrue(deeds.same_text(SOURCE.replace("Скидка", "Скидкa"), SOURCE))
        self.assertFalse(deeds.same_text("На картинке изображён список моделей", SOURCE))

    def test_language(self):
        self.assertEqual([deeds.language(t) for t in ("Привет, мир", "Қалайсың, әлем", "Hello")], ["ru", "kk", "en"])


class Window(unittest.TestCase):
    def words(self, c):
        return [b.text() for b in c.findChildren(QPushButton) if b.text() and not b.isHidden()
                and b.isVisibleTo(c)]

    def test_result_buttons_deed_and_undo(self):
        c = card.Card()
        c.result(SOURCE, [], False, {"think": True, "refine": "go"})
        self.assertIn("Точнее", self.words(c))
        self.assertIn("Перевести", self.words(c))
        c.begin("to:en")
        self.assertEqual(self.words(c), ["Стоп"])
        self.assertEqual(c.edit.toPlainText(), SOURCE)   # пока модель пишет, текст прежний
        c.end("Windows, 20% off")
        self.assertEqual((c.edit.toPlainText(), c.title.text()), ("Windows, 20% off", "Перевёл"))
        c.undo()
        self.assertEqual(c.edit.toPlainText(), SOURCE)
        c.begin("fix")
        c.end("", "LOVI AI ответил не по делу")
        self.assertEqual((c.edit.toPlainText(), c.title.text()), (SOURCE, "Оставил как было"))
        c.dismiss()

    def test_without_model_only_instant_buttons(self):
        c = card.Card()
        c.result("просто текст", [], False, {})
        self.assertEqual(self.words(c), ["Копия", "В строку"])
        c.dismiss()

    def test_quiet_polish_never_touches_edited_text(self):
        c = card.Card()
        c.result("исходный текст", [], False, {"think": True, "refine": "go"})
        c.edit.setPlainText("правлю сам")
        c.polish("уточнённый текст")
        self.assertEqual(c.edit.toPlainText(), "правлю сам")
        c.dismiss()


if __name__ == "__main__":
    unittest.main()
