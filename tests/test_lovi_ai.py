"""Разговор LOVI AI: что распознаётся как просьба, список моделей, туман и проявка."""
import os
import tempfile
import unittest
import wave
import zipfile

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


class Documents(unittest.TestCase):
    TEXT = ("# План на неделю\n\nКоротко **о главном** <и> важном.\n\n- пункт один\n\n"
            "| День | Сумма | Телефон |\n|---|---|---|\n| Пн | 1 250,5 | 87001234567890 |\n| =1+1 | 007 | x |\n")

    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_asked_format(self):
        from lovi.llm import docs
        self.assertEqual(docs.wanted("Выдай мне план тренировок в Word"), ("docx", False))
        self.assertEqual(docs.wanted("составь смету, формат excel"), ("xlsx", False))
        self.assertEqual(docs.wanted("напиши письмо клиенту pdf-файлом"), ("pdf", False))
        self.assertEqual(docs.wanted("сохрани это в pdf"), ("pdf", True))
        self.assertEqual(docs.wanted("а теперь в txt"), ("txt", True))
        self.assertEqual(docs.wanted("сделай из этого конспект в word", True), ("docx", False))
        for other in ("переведи этот docx в pdf", "объедини pdf", "как сделать pdf?",
                      "сделай pdf из этих фото", "что такое excel"):
            self.assertIsNone(docs.wanted(other), other)
        self.assertIsNone(docs.wanted("сделай pdf", True))

    def test_files_open(self):
        from xml.dom import minidom

        from pypdf import PdfReader

        from lovi.llm import docs
        folder = tempfile.mkdtemp()
        made = {fmt: docs.write(self.TEXT, fmt, folder) for fmt in docs.TITLES}
        self.assertTrue(made["pdf"].endswith("План на неделю.pdf"))
        self.assertIn("План", PdfReader(made["pdf"]).pages[0].extract_text())
        with open(made["txt"], encoding="utf-8-sig") as file:
            self.assertIn("Пн\t1 250,5", file.read())
        for fmt in ("docx", "xlsx"):
            with zipfile.ZipFile(made[fmt]) as archive:
                for name in archive.namelist():
                    minidom.parseString(archive.read(name))
        with zipfile.ZipFile(made["xlsx"]) as archive:
            sheet = archive.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("<v>1250.5</v>", sheet)
        self.assertNotIn("<f>", sheet)
        self.assertIn(">007<", sheet)
        self.assertIn(">87001234567890<", sheet)
        self.assertTrue(docs.write(self.TEXT, "txt", folder).endswith("План на неделю 2.txt"))
