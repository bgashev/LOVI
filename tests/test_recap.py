"""Долгий разговор: конспект начала. И «умная» память."""
import tempfile
import unittest
from unittest import mock

from lovi import store as appstore
from lovi.llm import persona, recap


def talk(count, size):
    return {"messages": [{"role": "user" if i % 2 == 0 else "assistant", "content": "а" * size}
                         for i in range(count)]}


class Recap(unittest.TestCase):
    def test_short_talk_is_left_alone(self):
        self.assertIsNone(recap.cut(talk(6, 500)))
        self.assertIsNone(recap.cut(talk(1, 20000)))

    def test_old_part_is_folded(self):
        chat = talk(21, 700)
        upto = recap.cut(chat)
        self.assertEqual(chat["messages"][upto]["role"], "user")
        self.assertLessEqual(len(recap.request(chat, upto)[1]["content"]), recap.INPUT + 2000)
        recap.keep(chat, upto, "  решили: синий  ")
        self.assertEqual(recap.start(chat), upto)
        self.assertIn("решили: синий", recap.note(chat))
        self.assertIn("Прежний конспект", recap.request(chat, upto + 2)[1]["content"])
        recap.forget(chat, upto + 1)
        self.assertIn("recap", chat)
        recap.forget(chat, upto - 1)
        self.assertNotIn("recap", chat)


class Smart(unittest.TestCase):
    def test_only_grounded_facts(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(appstore, "data_dir", return_value=__import__("pathlib").Path(folder)):
            memory = persona.Memory()
            said = "Вообще я по вечерам монтирую ролики для радио, а мой пароль не спрашивай"
            self.assertFalse(persona.worth_reading(said))  # про пароль не читаем вовсе
            said = "Вообще я по вечерам монтирую ролики для радио"
            self.assertTrue(persona.worth_reading(said))
            self.assertFalse(persona.worth_reading("Сколько будет два плюс два?"))
            answer = ("- Интересы | по вечерам монтирует ролики для радио\n"
                      "Личное | женат, двое детей\nЧушь | монтирует ролики\nНЕТ")
            found = persona.extracted(memory, said, answer)
            self.assertEqual([i["cat"] for i in found], ["Интересы"])
            self.assertFalse(persona.extracted(memory, said, answer))  # повтор не добавляем


if __name__ == "__main__":
    unittest.main()
