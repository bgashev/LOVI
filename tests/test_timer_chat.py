import unittest

from lovi.llm import skills


class TimerChat(unittest.TestCase):
    def test_phrases(self):
        cases = {
            "выключи комп через час": {"act": "off", "minutes": 60},
            "усыпи ноутбук через 40 минут": {"act": "sleep", "minutes": 40},
            "перезагрузи компьютер через полтора часа": {"act": "restart", "minutes": 90},
            "не давай компьютеру спать 2 часа": {"act": "awake", "minutes": 120},
            "выключи мой комп": {"act": "off"},
        }
        for text, args in cases.items():
            self.assertEqual(skills.understand(text, []), [("timer", args)], text)

    def test_not_timer(self):
        for text in ("выключи музыку", "что такое метроном"):
            self.assertEqual(skills.understand(text, []), [], text)
        self.assertEqual(skills.understand("включи метроном на 100", [])[0][0], "metronome")



if __name__ == "__main__":
    unittest.main()
