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


class MoreForms(unittest.TestCase):
    def test_cutout_vector_voice_forms(self):
        names = {"remove_background": ["background", "edge", "clean"],
                 "vectorize": ["style", "format"], "remove_voice": ["keep", "format"]}
        for key, keys in names.items():
            found = forms.form(key, {}, ["/tmp/a.png"], "")
            self.assertEqual([r["key"] for r in found["rows"]], keys, key)
        self.assertIsNone(forms.form("remove_voice", {"keep": "voice"}, ["/tmp/a.mp3"], ""))
        self.assertIsNone(forms.form("remove_background", {"background": "white"}, ["/tmp/a.png"], ""))
        args = forms.apply("remove_background", {}, {"background": "white", "edge": "-1", "clean": ""})
        self.assertEqual((args["background"], args["edge"]), ("white", "-1"))

    def test_vector_compare_and_listen_windows(self):
        from PIL import Image

        from lovi.llm import beforeafter, listen
        with tempfile.TemporaryDirectory() as folder:
            png = os.path.join(folder, "a.png")
            svg = os.path.join(folder, "a.svg")
            Image.new("RGB", (40, 30), "red").save(png)
            with open(svg, "w") as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" width="80" height="60">'
                        '<rect width="80" height="60" fill="blue"/></svg>')
            window = beforeafter.BeforeAfter(png, svg)
            window.show()
            app.processEvents()
            self.assertTrue(window.view.comparing())
            self.assertIn("вектор", window.sizes.text())
            window.close()
            wav = os.path.join(folder, "песня — минус.mp3")
            open(wav, "wb").close()
            heard = listen.Listen([wav])
            heard.show()
            app.processEvents()
            self.assertIn("Минус", heard.tracks[0].name.text())
            heard.close()


class Calm(unittest.TestCase):
    def test_calm_only_when_idle(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        self.assertTrue(page.is_calm())
        page.input.setPlainText("привет")
        self.assertFalse(page.is_calm())
        page.input.clear()
        self.assertTrue(page.is_calm())
        page.loading = "x"
        self.assertFalse(page.is_calm())
        page.loading = ""
        w.close()
