"""Ответ LOVI AI печатается по кусочкам: недописанная разметка не мелькает чертой или заголовком."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QTextDocument, QTextFormat  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.llm import chatlook  # noqa: E402

app = QApplication.instance() or QApplication([])

ANSWER = ("Я - LOVI AI.\n\nВот мои ключевые возможности:\n\n"
          "🎬 **Работа с Видео**\n"
          "* **Монтаж**: склейка и обрезка\n"
          "* **Звук**: громкость, шум\n\n"
          "## Документы\n"
          "- PDF и картинки\n"
          "1. Первое\n"
          "2. Второе\n\n"
          "| Что | Где |\n|---|---|\n| Видео | Монтаж |\n\n"
          "---\n\n"
          "Спрашивай!\n\n---")


def render(text):
    """Как Markdown.set в page.py."""
    document = QTextDocument()
    document.setMarkdown(chatlook.airy(text),
                         QTextDocument.MarkdownNoHTML | QTextDocument.MarkdownDialectGitHub)
    rules, heads = 0, 0
    block = document.firstBlock()
    while block.isValid():
        look = block.blockFormat()
        rules += look.hasProperty(QTextFormat.BlockTrailingHorizontalRulerWidth)
        heads += bool(look.headingLevel())
        block = block.next()
    return rules, heads


class Steady(unittest.TestCase):
    def test_loose_tail_hidden(self):
        for tail in ("-", "- ", "--", "---", "*", "* **", "**", "***", "___", "#", "## ",
                     "|", "|---|--", "1", "1.", "> ", "```", "  * **"):
            self.assertEqual(chatlook.steady("Текст\n" + tail), "Текст\n", tail)
        self.assertEqual(chatlook.steady("* **"), "")

    def test_words_kept(self):
        for text in ("Текст", "Текст\n* **Мон", "Текст\n- пункт", "Текст\n2026 год",
                     "Текст\n| Видео | Мон", "Текст\n"):
            self.assertEqual(chatlook.steady(text), text)

    def test_stream_never_flashes(self):
        """Знак за знаком: черт и заголовков на экране не больше, чем в уже дописанных строках."""
        final_rules, final_heads = render(ANSWER)
        self.assertEqual((final_rules, final_heads), (2, 1))   # в готовом ответе всё на месте
        for end in range(1, len(ANSWER) + 1):
            part = ANSWER[:end]
            done = part[:part.rfind("\n") + 1]   # строки, которые уже закончились
            rules, heads = render(chatlook.steady(part))
            self.assertLessEqual(rules, done.count("\n---\n"), repr(part[-30:]))
            self.assertLessEqual(heads, part.count("## "), repr(part[-30:]))   # «## Д» пишется: можно

    def test_old_way_flashed(self):
        """Без steady «* **» в начале пункта рисовалось чертой: тест ловит именно это."""
        rules, _ = render(ANSWER[:ANSWER.index("* **Монтаж") + 4])
        self.assertEqual(rules, 1)


if __name__ == "__main__":
    unittest.main()
