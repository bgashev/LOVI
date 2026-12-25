"""«Текст с экрана»: готовые действия, проверка ответа модели и карточка без разговоров."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from lovi.screentext import deeds  # noqa: E402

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


if __name__ == "__main__":
    unittest.main()
