import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi.llm import forms

app = QApplication.instance() or QApplication([])


class UpscaleChat(unittest.TestCase):
    def test_form_asks_model_and_factor(self):
        found = forms.form("upscale", {}, ["/tmp/a.jpg"], "улучши фото")
        keys = [r["key"] for r in found["rows"]]
        self.assertEqual(keys, ["model", "factor"])
        self.assertEqual(found["sub"], "Улучшение качества")

    def test_form_skips_what_is_said(self):
        self.assertIsNone(forms.form("upscale", {"model": "fast"}, ["/tmp/a.jpg"], ""))
        found = forms.form("upscale", {"factor": 4}, ["/tmp/a.jpg"], "")
        self.assertEqual([r["key"] for r in found["rows"]], ["model"])

    def test_apply_keeps_choice(self):
        args = forms.apply("upscale", {}, {"model": "hat", "factor": "4"})
        self.assertEqual((args["model"], args["factor"]), ("hat", "4"))

    def test_window_opens_with_pair(self):
        from PIL import Image

        from lovi.llm import beforeafter
        with tempfile.TemporaryDirectory() as folder:
            small, big = os.path.join(folder, "a.png"), os.path.join(folder, "b.png")
            Image.new("RGB", (40, 30), "red").save(small)
            Image.new("RGB", (160, 120), "blue").save(big)
            window = beforeafter.BeforeAfter(small, big)
            window.show()
            app.processEvents()
            self.assertTrue(window.view.comparing())
            self.assertIn("160×120", window.sizes.text())
            window.close()


if __name__ == "__main__":
    unittest.main()


class PlusMenu(unittest.TestCase):
    def test_plus_without_persons_starts_chat(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        page.persona.book.items.clear()
        before = page.chat
        page.pick_start()
        self.assertIsNot(page.chat, before)
        w.close()


class SheetShape(unittest.TestCase):
    def test_shape_tab_and_rise(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.resize(900, 700)
        w.show()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        page.panel.hide()
        page.open_models("shape")
        self.assertEqual([r["key"] for r in page.rows("shape")], ["triposg"])
        self.assertIsNotNone(page.panel.still)   # шторка всплывает снимком
        page.panel.rise_tick()
        for _ in range(40):
            page.panel.rise_began -= 0.05
            page.panel.rise_tick()
        self.assertIsNone(page.panel.still)
        self.assertTrue(page.panel.body.isVisible())
        w.close()


class FactsPopup(unittest.TestCase):
    def test_one_popup_and_dismiss(self):
        from lovi.llm import lens
        row = dict(key="k", name="Модель", tag="тег", license="MIT", tip="Подсказка",
                   facts=("Вес ≈ 500 МБ", "Память от 6 ГБ"), works=("Текст", "Код"),
                   rate=(("Скорость", 5), ("Код", 1)))
        host = lens.QWidget()
        host.show()
        first, second = lens.Facts(row, host), lens.Facts(row, host)
        first.popup(host)
        second.popup(host)
        self.assertEqual(lens.Facts.DONE, [second])   # прежняя закрыта
        second.dismiss()
        self.assertEqual(lens.Facts.DONE, [])
        self.assertEqual(first.sizes(row)[0][0], "500 МБ")
