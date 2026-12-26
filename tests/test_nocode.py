"""LOVI AI не пишет код, а сжатие разговора показывает настоящий ход."""
import os
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())
from PySide6.QtWidgets import QApplication

from lovi.llm import ctxring, nocode, persona, ready, squeeze
from lovi.pet import tell
from lovi.widget import ask

app = QApplication.instance() or QApplication([])


def spin(seconds, till=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not till():
        app.processEvents()
        time.sleep(.004)


class Rule(unittest.TestCase):
    def test_what_counts_as_code(self):
        for words in ("напиши скрипт для переименования фото", "сделай сайт для маникюра", "напиши код на python", "можешь написать html страницу", "сделай мне виджет погоды",
                      "исправь этот код", "создай лендинг", "напиши макрос для корела"):
            self.assertTrue(nocode.asked(words), words)
        for words in ("сделай qr-код на сайт", "сделай qr код", "напиши сценарий ролика", "сделай баннер для сайта", "что значит код ошибки 0x80070005", "объясни что делает этот код",
                      "напиши промокод красиво", "скачай видео с сайта https://a.b", "сделай штрихкод", "переведи сайт в pdf", "как поставить виджет", "привет"):
            self.assertFalse(nocode.asked(words), words)
        self.assertTrue(nocode.task(ask.words("погода", "M")) and nocode.task(tell.rules("лис")))
        self.assertTrue(nocode.started("Вот:\n```html\n<div>") and nocode.started("```python\nimport os"))
        self.assertFalse(nocode.started("```\nПривет, это текст\n```"))

    def test_rule_is_in_both_openings(self):
        for slow in (False, True):
            self.assertIn("ChatGPT, Claude или Gemini", ready.opening(slow))
        self.assertIn("КОД НЕ ПИШИ", persona.PERSONA)

    def test_answer_without_model(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        window = ui.Window()
        window.resize(1000, 700)
        window.show()
        window.open_target("llm")
        spin(.4)
        page = window.findChild(LlmPage)
        page.new_chat()
        with mock.patch.object(page.reply, "start") as start:
            for words, answer in (("напиши скрипт на python", nocode.WORDS), (ask.words("погода", "M"), nocode.TASK)):
                page.input.setPlainText(words)
                page.send()
                self.assertEqual(page.chat["messages"][-1]["content"], answer)
        start.assert_not_called()
        # модель всё же начала писать код: останавливаем и говорим то же самое
        from lovi.llm.page import Message
        page.buffer, page.answer = ["", ""], page.place(Message("assistant"))
        with mock.patch.object(page.reply, "cancel") as stop:
            page.on_piece("", "Конечно!\n```html\n<!DOCTYPE html>")
            page.on_piece("", "<body>")
        stop.assert_called_once()
        page.reply_done(None, "", True)
        self.assertEqual(page.chat["messages"][-1]["content"], nocode.WORDS)
        # сжатие: капсула и кольцо идут вместе и сами уходят
        page.squeezing_shown(0)
        self.assertTrue(page.ctx_ring.work and page.squeeze.state == "run")
        page.squeezing_shown(.4)
        spin(.4)
        if os.environ.get("SHOT"):
            window.grab().save(os.environ["SHOT"] + "sq1.png")
        page.squeezed(.9, .2)
        spin(.5)
        self.assertIn("90%", page.squeeze.note)
        if os.environ.get("SHOT"):
            window.grab().save(os.environ["SHOT"] + "sq2.png")
        spin(6, lambda: page.squeeze.isHidden() and not page.ctx_ring.beat.isActive())
        self.assertTrue(page.squeeze.isHidden())
        self.assertFalse(page.ctx_ring.work)
        window.close()


class Look(unittest.TestCase):
    def test_strip(self):
        shot = os.environ.get("SHOT")
        ring, bar = ctxring.CtxRing(lambda: None), squeeze.Squeeze()
        ring.set(.86)
        ring.show()
        bar.resize(420, squeeze.HIGH)
        bar.begin()
        bar.tell(.35)
        ring.press(True)
        for n in range(4):
            spin(.45)
            if shot:
                ring.grab().scaled(144, 144).save(f"{shot}ring{n}.png")
                bar.grab().save(f"{shot}bar{n}.png")
        ring.set(.5)
        ring.press(False)
        bar.end("Готово, суть сохранил", "Память разговора: было 86%, стало 50%")
        spin(.3)
        if shot:
            ring.grab().scaled(144, 144).save(f"{shot}ring4.png")
            bar.grab().save(f"{shot}bar4.png")
        spin(4, lambda: not ring.beat.isActive())
        self.assertAlmostEqual(ring.arc, .5, places=2)


if __name__ == "__main__":
    unittest.main()
