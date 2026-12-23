"""LOVI AI знает каждый инструмент: визитка, готовые просьбы и карточка в разговоре."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi import toolbox
from lovi.llm import chain, memos, route, skills, toolbook

app = QApplication.instance() or QApplication([])
SAMPLES = ["a.mp3", "a.mp4", "a.jpg", "a.pdf", "a.cdr", "a.zip"]


class Book(unittest.TestCase):
    def test_every_tool_has_a_card(self):
        missing = [key for key, *_ in toolbox.TOOLS
                   if key not in ("llm", "editor") and toolbook.key_of(key) not in toolbook.BOOK]
        self.assertEqual(missing, [])
        self.assertLessEqual(set(toolbook.BOOK), set(skills.PLACES))

    def test_every_tool_is_found_by_its_name(self):
        for key in toolbook.BOOK:
            name = skills.PLACES[key]
            for said in (name, f"где {name}?", f"что умеет {name}"):
                self.assertEqual(toolbook.key_of(toolbook.named(said)), key, said)
        for said in ("привет", "как убрать фон", "сделай ноты из этой песни", "напиши пост про таймер для кухни"):
            self.assertEqual(toolbook.named(said), "", said)

    def test_ready_wishes_are_understood(self):
        """Кнопка на карточке не должна уходить в пустоту: каждую просьбу чат выполняет без модели."""
        for key, (_, wishes, _) in toolbook.BOOK.items():
            for title, wish in wishes:
                words, need = wish.removeprefix(":file").strip(), wish.startswith(":file")
                sets = [[p] for p in SAMPLES] + [["a.pdf", "b.pdf"]] if need else [[]]
                done = [skills.understand(words, files) or route.guess(words, files)[1] for files in sets]
                self.assertTrue(any(done), (key, title, words))

    def test_advice_brings_one_card(self):
        self.assertEqual(toolbook.advised("Открой «Анализ звука» и смотри аккорды.", "как узнать аккорды песни"), "analysis")
        self.assertEqual(toolbook.advised("Возьми Конвертер или Компрессор.", "чем сжать видео"), "")
        self.assertEqual(toolbook.advised("Возьми Конвертер.", "расскажи анекдот"), "")

    def test_every_skill_has_look_and_memo(self):
        self.assertEqual([k for k in skills.SKILLS if k not in chain.LOOKS], [])
        text = " ".join(row[2] for row in memos.MEMOS)
        self.assertEqual([k for k in skills.SKILLS if k not in text and k != "card_control"], [])


if __name__ == "__main__":
    unittest.main()
