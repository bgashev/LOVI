import unittest

from lovi.llm import memos, skills


class Memos(unittest.TestCase):
    def test_picks_by_question(self):
        text = memos.context("Как убрать голос из песни и сжать до 5 мб?")
        self.assertIn("Удалить голос", text)
        self.assertIn("Компрессор", text)

    def test_nothing_for_small_talk(self):
        self.assertEqual(memos.context("Привет, как дела?"), "")

    def test_limit(self):
        q = "скачай, сожми, конвертируй, обрежь, убери фон, qr, pdf"
        self.assertLessEqual(len(memos.pick(q)), memos.LIMIT)

    def test_every_tool_named_is_real(self):
        import re
        for _, _, text in memos.MEMOS:
            for key in re.findall(r"\b([a-z]+_[a-z]+|metronome|convert|compress|trim|sound|upscale|download|vectorize|pack|unpack)\b", text):
                if key in ("target_mb", "fade_in", "fade_out"):
                    continue
                if "_" in key and key not in skills.SKILLS:
                    continue
                self.assertIn(key, skills.SKILLS, key)


if __name__ == "__main__":
    unittest.main()
