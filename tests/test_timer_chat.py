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
        self.assertEqual(skills.understand("что такое метроном", []), [])
        # «выключи музыку» — это пауза плееру, а не таймер выключения
        self.assertEqual(skills.understand("выключи музыку", [])[0][0], "card_control")
        self.assertEqual(skills.understand("включи метроном на 100", [])[0][0], "metronome")



if __name__ == "__main__":
    unittest.main()


class Card(unittest.TestCase):
    def test_card_follows_timer(self):
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication([])
        from lovi.llm import glasscard
        from lovi.timer import engine as clock
        timer = clock.shared(None)
        timer.set_minutes(30)
        timer.start("off", "in")
        card = glasscard.TimerCard(None)
        self.assertEqual(card.state(), "run")
        card.cancel()
        self.assertEqual(card.state(), "off")
        self.assertTrue(card.gone)
        card.grab()
        app.processEvents()


if __name__ == "__main__":
    unittest.main()
