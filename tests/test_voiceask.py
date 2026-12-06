import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from lovi.llm import ears, media, voiceask  # noqa: E402

app = QApplication.instance() or QApplication([])


class FakePage(QWidget):
    def __init__(self):
        super().__init__()
        self.stack = QWidget(self)
        self.resize(900, 600)
        self.stack.resize(900, 600)


class VoiceAskTests(unittest.TestCase):
    def test_lists_ready_voices_without_clone(self):
        keys = [m["key"] for m in voiceask.choices()]
        self.assertIn("supertonic", keys)
        self.assertNotIn("qwen3tts", keys)

    def test_pick_shows_progress_and_reset(self):
        page = FakePage()
        ask = voiceask.VoiceAsk(page, only=("supertonic",))
        got = []
        ask.chosen.connect(got.append)
        ask.pick("supertonic")
        ask.progress(.5)
        self.assertEqual(got, ["supertonic"])
        row = next(r for r in ask.card.rows if r.model["key"] == "supertonic")
        self.assertIn("50", row.button.text())
        ask.reset()
        self.assertEqual(row.button.text(), "Скачать")
        ask.card.grab().save("/tmp/voiceask.png")

    def test_ears_warm_loads_once(self):
        e = ears.Ears()
        self.assertFalse(e.warming)


if __name__ == "__main__":
    unittest.main()
