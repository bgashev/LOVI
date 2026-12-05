"""Разговор LOVI AI: что распознаётся как просьба, список моделей, туман и проявка."""
import os
import tempfile
import unittest
import wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.llm import catalog, media, page, parts  # noqa: E402
from lovi.llm.ask import Card  # noqa: E402


class Ask(unittest.TestCase):
    def test_auto(self):
        self.assertEqual(page.intent("Нарисуй кота в шляпе"), ("image", "кота в шляпе"))
        self.assertEqual(page.intent("Сними ролик: волны"), ("video", "волны"))
        self.assertEqual(page.intent("Озвучь: добрый день"), ("voice", "добрый день"))
        self.assertEqual(page.intent("озвучь это"), ("voice", ""))
        self.assertEqual(page.intent("Что умеет нейросеть?")[0], "text")
        self.assertEqual(page.intent("нарисуйка мне")[0], "text")

    def test_forced_mode(self):
        self.assertEqual(page.intent("нарисуй кота", "text"), ("text", "нарисуй кота"))
        self.assertEqual(page.intent("кот в шляпе", "image"), ("image", "кот в шляпе"))

    def test_ratings_for_every_model(self):
        for model in catalog.models():
            self.assertEqual(len(catalog.RATES[model["key"]]), len(catalog.RATE_NAMES))
        for group in media.KINDS.values():
            for model in group:
                self.assertTrue(model["rate"] and model["about"] and model["tip"])


class Looks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_fog_ends_with_solid_text(self):
        view = page.Markdown("fg")
        view.set("раз два три")
        fog = parts.Fog(view)
        fog.reveal(now=10.0)
        self.assertEqual(len(fog.words), 3)
        fog.apply(20.0)
        self.assertFalse(fog.words)

    def test_develop_reaches_picture(self):
        widget = parts.Develop(120, 90)
        picture = QImage(120, 90, QImage.Format_RGB32)
        picture.fill(QColor("#204060"))
        for share in (.1, .5, .9):
            widget.share = share
            widget.grab()
        widget.finish(picture, animate=False)
        self.assertEqual(widget.grab().toImage().pixelColor(60, 45).name(), "#204060")

    def test_choice_card(self):
        card = Card({"ask": "download", "args": {"url": "https://youtu.be/a", "what": "video"}})
        self.assertFalse(card.ready())
        card.describe({"title": "Ролик", "duration": 60, "audio_size": 0,
                       "qualities": [("best", "1440p", 0), ("1080", "1080p", 0)]})
        self.assertEqual(card.result()["quality"], "1080")
        card.pick("format", 1)
        self.assertEqual(card.result()["quality"], "1080.mkv")
        card.pick("format", 2)
        self.assertEqual((card.result()["what"], card.result()["quality"]), ("audio", "mp3"))
        qr = Card({"ask": "qr", "args": {"text": "https://lovi.voob.kz"}})
        qr.pick("style", 2)
        self.assertEqual(qr.result()["style"], "creative")

    def test_wave(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.wav")
            with wave.open(path, "wb") as sound:
                sound.setnchannels(1)
                sound.setsampwidth(2)
                sound.setframerate(8000)
                sound.writeframes(b"\x00\x10" * 8000)
            values, seconds = parts.peaks(path, 10)
        self.assertEqual((len(values), seconds), (10, 1.0))


if __name__ == "__main__":
    unittest.main()


class Shelf(unittest.TestCase):
    def test_groups_search_and_limit(self):
        from lovi.llm import history
        now = 1_800_000_000
        talk = lambda title, text, **extra: {"title": title, "messages": [{"content": text}], **extra}
        chats = [talk("Старый", "привет"), talk("Свежий", "сожми ролик", at=now),
                 talk("Важный", "план", at=now - 9 * 86400, pin=True)]
        self.assertEqual([head for head, _ in history.arranged(chats, now=now)],
                         ["Закреплённые", "Сегодня", "Раньше"])
        self.assertEqual(history.arranged(chats, "ролик", now)[0][1][0]["title"], "Свежий")
        history.trim(chats, keep=1)
        self.assertEqual([c["title"] for c in chats], ["Важный"])
        old = talk("Из прошлой версии", "a")
        history.stamp(old)
        before = old["at"] = 5
        history.stamp(old)  # открыли и сохранили без новых сообщений
        self.assertEqual(old["at"], before)

    def test_typing_fades_in(self):
        from PySide6.QtTest import QTest

        from lovi.llm.smooth import SmoothInput
        field = SmoothInput()
        field.show()
        QTest.keyClicks(field, "da")
        self.assertEqual(field.toPlainText(), "da")
        self.assertTrue(field.extraSelections())
        QTest.qWait(400)
        self.assertFalse(field.extraSelections())
        field.setPlainText("x" * 200)  # крупная вставка видна сразу
        self.assertFalse(field.extraSelections())
        field.close()
