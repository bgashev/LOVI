"""Экзамен понимания: фразы из exam_phrases.py проходят тот же путь, что в чате.

Запустить и увидеть разбор: python tests/test_exam.py"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, ".."), HERE]

import exam_phrases as phrases
from lovi.llm import route, skills

CLEAR, ASKED, MODEL, WRONG, LOST = "сразу", "кнопки", "модель", "мимо", "потеряно"


def answer(question, files, wanted):
    """Что вышло с фразой."""
    steps = [] if route.talk(question) else skills.understand(question, files)
    mode = "do"
    if not steps:
        mode, steps = route.guess(question, files)
    keys = [key for key, _ in steps]
    if not wanted:
        return WRONG if keys else CLEAR
    if mode == "ask":
        return ASKED if wanted & set(keys) else WRONG
    if keys:
        return CLEAR if keys[0] in wanted else WRONG
    return MODEL if wanted & set(route.kit(question, files)) else LOST


def marks(text):
    out = {}
    for question, files, wanted in phrases.rows(text):
        out.setdefault(answer(question, files, wanted), []).append(question)
    return out


class Exam(unittest.TestCase):
    """Планку только поднимаем. Упало — правка сломала понимание вот этих фраз."""

    def check(self, text, clear, wrong):
        got = marks(text)
        self.assertEqual(got.get(LOST, []), [], "модель не получит нужного действия")
        self.assertLessEqual(len(got.get(WRONG, [])), wrong, got.get(WRONG))
        self.assertGreaterEqual(len(got[CLEAR]), clear, {k: v for k, v in got.items() if k != CLEAR})

    def test_tune(self):
        self.check(phrases.TUNE, 112, 0)

    def test_control(self):
        self.check(phrases.CONTROL, 69, 2)

    def test_chat_starts_nothing(self):
        self.check(phrases.CHAT, 31, 0)

    def test_settings_from_words(self):
        def one(question, name):
            return route.guess(question, [name])[1][0]
        self.assertEqual(one("второй лист вверх ногами", "a.pdf"), ("pdf_rotate", {"degrees": 180, "pages": "2"}))
        self.assertEqual(one("нужен jpg", "a.png"), ("convert", {"format": "JPG"}))
        self.assertEqual(one("не лезет в почту, макс 25 мегабайт", "a.mp4"), ("compress", {"target_mb": 25.0}))

    def test_no_but_still_yes(self):
        self.assertTrue(route.talk("громче не надо"))
        self.assertFalse(route.talk("сожми, но качество не меняй"))
        self.assertFalse(route.talk("привет, сожми видео"))

    def test_kit_is_short_and_steady(self):
        song = ["a.mp3"]
        first = route.kit("слишком тихо", song)
        self.assertLessEqual(len(first), route.MOST)
        self.assertEqual(route.kit("и что дальше", song, first), first)
        self.assertEqual(route.kit("как дела", [], first), first)


if __name__ == "__main__":
    for name, text in (("Настройка", phrases.TUNE), ("Контроль", phrases.CONTROL), ("Разговор", phrases.CHAT)):
        got = marks(text)
        print(f"{name}: " + ", ".join(f"{key} {len(found)}" for key, found in got.items()))
        for key in (WRONG, LOST, ASKED, MODEL):
            for question in got.get(key, []):
                print(f"   {key}: {question}")
