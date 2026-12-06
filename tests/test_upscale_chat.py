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


class ShapeEdit(unittest.TestCase):
    def test_words_become_ops(self):
        from lovi.llm import shapeedit
        self.assertEqual(shapeedit.understand("Сделай объект чуть выше"),
                         [("stretch", ("y", 1.15))])
        self.assertEqual(shapeedit.understand("поверни на 45"), [("turn", 45.0)])
        self.assertEqual(shapeedit.understand("расскажи анекдот"), [])
        self.assertEqual(shapeedit.understand("верни как было"), [("undo", None)])

    def test_apply_keeps_table_and_height(self):
        from lovi.llm import mesh3d, shapeedit
        base = mesh3d.sample("ваза").centred(1.0)
        taller, said = shapeedit.apply(base, shapeedit.understand("сделай выше"))
        self.assertAlmostEqual(taller.size()[1], base.size()[1] * 1.3, places=3)
        self.assertAlmostEqual(float(taller.verts[:, 1].min()), 0.0, places=5)
        self.assertIn("высоту", said[0])
        mirrored, _ = shapeedit.apply(base, [("mirror", None)])
        self.assertEqual(mirrored.size(), base.size())

    def test_chat_edits_last_object_without_generation(self):
        from lovi.llm import mesh3d
        from lovi.llm.page import LlmPage
        import lovi.llm.shape3d as shape3d
        with tempfile.TemporaryDirectory() as folder:
            first = os.path.join(folder, "a.glb")
            mesh3d.save(mesh3d.sample("ваза").centred(1.0), first)
            page = LlmPage.__new__(LlmPage)
            page.chat = {"messages": [{"role": "assistant", "content": "x", "media": {
                "kind": "shape", "state": "done", "file": first, "prompt": "ваза"}}]}
            self.assertEqual(page.last_shape()["file"], first)
            page.chat["messages"].append({"role": "user", "content": "привет"})
            self.assertIsNotNone(page.last_shape())
            page.chat["messages"] = page.chat["messages"][-1:]
            self.assertIsNone(page.last_shape())


class DiskChat(unittest.TestCase):
    def test_phrases_and_form(self):
        from lovi.llm import skills
        self.assertEqual(skills.understand("что занимает место на диске?")[0][0], "disk_usage")
        self.assertEqual(skills.understand("чем забиты загрузки")[0], ("disk_usage", {"where": "downloads"}))
        self.assertIsNotNone(forms.form("disk_usage", {}, [], ""))
        self.assertIsNone(forms.form("disk_usage", {"where": "home"}, [], ""))

    def test_scan_card(self):
        from lovi.llm import plaque, skills
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "a.mp4"), "wb") as f:
                f.write(b"0" * 700_000)
            with open(os.path.join(folder, "b.txt"), "wb") as f:
                f.write(b"0" * 600_000)
            ctx = {"notes": []}
            skills.SKILLS["disk_usage"].run([], {"where": folder}, lambda *a: None, lambda: False, ctx)
            data = ctx["disk"]
            self.assertEqual(data["files"], 2)
            self.assertEqual(data["kinds"][0][0], "Видео")
            self.assertTrue(ctx["notes"])
            card = plaque.disk_card(data, lambda: None)
            card.show()
            app.processEvents()
            self.assertGreater(card.height(), 50)


class ShapeEditInChat(unittest.TestCase):
    def test_edit_in_page(self):
        from lovi import ui
        from lovi.llm import mesh3d
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        with tempfile.TemporaryDirectory() as folder:
            first = os.path.join(folder, "a.glb")
            mesh3d.save(mesh3d.sample("ваза").centred(1.0), first)
            page.chat["messages"] = [{"role": "assistant", "content": "x", "media": {
                "kind": "shape", "state": "done", "file": first, "prompt": "ваза"}}]
            self.assertFalse(page.edit_shape("расскажи анекдот"))
            self.assertTrue(page.edit_shape("сделай чуть выше"))
            made = page.chat["messages"][-1]["media"]
            self.assertEqual(made["parent"], first)
            old = mesh3d.load(first).size()[1]
            self.assertAlmostEqual(mesh3d.load(made["file"]).size()[1], old * 1.15, places=2)
            self.assertTrue(page.edit_shape("верни как было"))
            self.assertEqual(page.chat["messages"][-1]["media"]["file"], first)
        w.close()


class RecordChat(unittest.TestCase):
    def test_phrases_and_form(self):
        from lovi.llm import skills
        self.assertEqual(skills.understand("запиши экран")[0][0], "record_screen")
        self.assertEqual(skills.understand("запиши экран без звука")[0][1], {"sound": "none"})
        self.assertEqual(skills.understand("открой запись экрана")[0][0], "open_tool")
        found = forms.form("record_screen", {}, [], "")
        self.assertEqual([r["key"] for r in found["rows"]], ["what", "sound", "wait"])
        self.assertIsNone(forms.form("record_screen", {"what": "screen", "sound": "none", "wait": 0}, [], ""))

    def test_result_returns_to_chat(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        from lovi.screenrec.page import RecordPage
        w.open_target("record")
        rec = w.findChild(RecordPage)
        got = []
        rec.chat_done = lambda path, error: got.append((path, error))
        rec.abort()
        self.assertEqual(got, [("", "запись отменена")])
        rec.abort()
        self.assertEqual(len(got), 1)
        w.close()


class BridgeChat(unittest.TestCase):
    def test_card_lists_and_opens_received(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPixmap
        from lovi.llm.bridgecard import BridgeCard

        class Hub:
            closed = type("E", (), {"is_set": lambda self: False})()

            def snapshot(self):
                return {"shared": [], "online": True, "device": "iPhone", "phone": "x", "kind": "",
                        "received": [{"name": "фото.jpg", "path": got, "done": True, "size": 1}]}

            def add(self, paths):
                added.extend(paths)

        class Page:
            matrix, hub = [[1, 0], [0, 1]], Hub()

            def isHidden(self):
                return True

            def needs_access(self):
                return False

            def __bool__(self):
                return True

        added = []
        with tempfile.TemporaryDirectory() as folder:
            got = os.path.join(folder, "фото.jpg")
            open(got, "wb").write(b"x")
            host = type("H", (), {"settings": {"folder": folder}, "phone_page": Page()})()
            card = BridgeCard(host, [], False)
            card.mine = Page.hub
            card.hub = lambda: Page.hub
            card.page = lambda: Page()
            card.show()
            card.tick()
            card.grab()
            self.assertTrue(card.rows)
            self.assertFalse(card.add_btn.isHidden())
            self.assertFalse(card.folder_btn.isHidden())
            card.close()


class ViewerToChat(unittest.TestCase):
    def test_send_files_attaches(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.jpg")
            open(path, "wb").write(b"x")
            page.send_files([path])
            self.assertIn(path, page.paths + page.loose)
        w.close()


class TypeAnywhere(unittest.TestCase):
    def test_key_goes_to_input(self):
        from PySide6.QtCore import QEvent, Qt
        from PySide6.QtGui import QKeyEvent
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.resize(900, 700)
        w.show()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        app.processEvents()
        filt = page.typer
        # окно офскрина может не быть «активным»: проверяем сам фильтр напрямую
        import lovi.llm.page as pg
        real = pg.QApplication.activeWindow
        pg.QApplication.activeWindow = staticmethod(lambda: page.window())
        try:
            event = QKeyEvent(QEvent.KeyPress, Qt.Key_H, Qt.NoModifier, "h")
            self.assertTrue(filt.eventFilter(page, event))
            self.assertIn("h", page.input.toPlainText())
            ctrl = QKeyEvent(QEvent.KeyPress, Qt.Key_H, Qt.ControlModifier, "h")
            self.assertFalse(filt.eventFilter(page, ctrl))
            self.assertFalse(filt.eventFilter(page.input, event))
        finally:
            pg.QApplication.activeWindow = real
        w.close()


class MetroChat(unittest.TestCase):
    def test_phrases(self):
        from lovi.llm import skills
        self.assertEqual(skills.understand("включи метроном на 120bpm")[0],
                         ("metronome", {"bpm": 120}))
        got = skills.understand("поставь метроном 90 в 3/4 звук дерево")[0][1]
        self.assertEqual((got["bpm"], got["signature"], got["sound"]), (90, "3/4", "wood"))
        self.assertEqual(skills.understand("выключи метроном")[0][1], {"action": "stop"})
        self.assertEqual(skills.understand("сделай метроном быстрее")[0][1], {"action": "faster"})
        self.assertEqual(skills.understand("открой метроном")[0][0], "open_tool")

    def test_engine_ticks_exact(self):
        from lovi.metro import engine as eng
        e = eng.Engine()
        e.set_bpm(120)
        e.pcm(eng.SR * 2)
        self.assertEqual([ev[0] for ev in e.events], [0, 22050, 44100, 66150])
        e.set_signature(3, 4)
        self.assertEqual(e.accents, [3, 1, 1])
        e.cycle(1)
        self.assertEqual(e.accents[1], 0)

    def test_trainer_and_silent_bars(self):
        from lovi.metro import engine as eng
        e = eng.Engine()
        e.set_bpm(240)
        e.beats, e.accents, e.play_bars, e.mute_bars = 4, [3, 1, 1, 1], 1, 1
        pcm = e.pcm(eng.SR * 8 // 4)   # 8 долей: такт играет, такт молчит
        half = len(pcm) // 2
        self.assertGreater(abs(pcm[:half]).max(), 1000)
        self.assertEqual(int(abs(pcm[half + 200:]).max()), 0)
        e = eng.Engine()
        e.set_bpm(100)
        e.climb_bars, e.climb_step, e.climb_to = 1, 10, 120
        e.pcm(eng.SR * 20)
        self.assertEqual(e.bpm, 120)

    def test_chat_card_and_page(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        page.metro_here({"bpm": 132, "signature": "6/8", "sound": "bell"})
        from lovi.metro import player as sound
        engine = sound.shared().engine
        self.assertEqual((engine.bpm, engine.beats, engine.unit, engine.sound), (132, 6, 8, "bell"))
        self.assertEqual(page.chat["messages"][-1]["media"]["kind"], "metro")
        sound.shared().stop()
        w.open_target("metro")
        w.close()


class InlinePlayer(unittest.TestCase):
    def test_plaque_shows_watch_and_expands(self):
        from lovi.llm import miniplayer, plaque
        with tempfile.TemporaryDirectory() as folder:
            song = os.path.join(folder, "a.mp3")
            clip = os.path.join(folder, "b.mp4")
            for path in (song, clip):
                open(path, "wb").write(b"0")
            self.assertEqual((miniplayer.kind(song), miniplayer.kind(clip)), ("audio", "video"))
            made = {"state": "done", "title": "x", "files": [song, clip], "notes": []}
            card = plaque.Plaque(made, in_player=lambda p, ms: None)
            card.show()
            card.watch(song)
            card.watch(clip)
            self.assertEqual(set(card.players), {song, clip})
            self.assertIsNotNone(card.players[clip].video)
            card.watch(song)
            self.assertEqual(set(card.players), {clip})
            card.close()


class PhotoZoomGlide(unittest.TestCase):
    def test_zoom_glides_and_keeps_point(self):
        import time as clock

        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QImage
        from lovi.viewers.photo import Canvas
        c = Canvas()
        c.resize(800, 600)
        c.set(QImage(1600, 1200, QImage.Format_RGB32))
        c.show()
        at = QPointF(600, 200)
        spot = lambda: (at - (QPointF(400, 300) + c.center)) / c.scale()   # точка картинки под курсором
        before = spot()
        c.zoom_by(2.0, at)
        c.zoom_by(2.0, at)            # второе колесо складывается с первым
        self.assertAlmostEqual(c.goal(), c.scale() * 4, delta=c.scale() * 4 * .01 + 1e-9) \
            if c.scale() == c.move_["from"] else None
        mid = []
        t = clock.monotonic()
        while clock.monotonic() - t < .6:
            app.processEvents()
            if c.move_:
                mid.append(c.scale())
        self.assertIsNone(c.move_)
        self.assertGreater(len(set(round(x, 4) for x in mid)), 5)   # были промежуточные кадры
        self.assertAlmostEqual(c.scale(), c.fit_zoom() * 4, places=3)
        self.assertLess((spot() - before).manhattanLength(), 1.5)
        c.fit()
        t = clock.monotonic()
        while clock.monotonic() - t < .6:
            app.processEvents()
        self.assertIsNone(c.zoom)
        c.close()


class AnalysisStraightAway(unittest.TestCase):
    def test_analysis_runs_without_card(self):
        from lovi import ui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        page = w.findChild(LlmPage)
        calls = []
        page.notes_run = lambda pick, path: calls.append(("run", pick["task"]))
        page.add_note_step = lambda step, pick, path: calls.append(("card", pick["task"]))
        with tempfile.TemporaryDirectory() as folder:
            song = os.path.join(folder, "song.mp3")
            open(song, "wb").write(b"0")
            for words, want in (("сделай анализ песни", ("run", "info")),
                                ("какие аккорды в песне", ("run", "chords")),
                                ("сделай ноты песни", ("card", "notes"))):
                calls.clear()
                page.paths = [song]
                page.run_steps(words, [("analyze_audio", {})])
                self.assertEqual(calls, [want], words)
        w.close()


class MemoryPanelMeet(unittest.TestCase):
    def test_memory_interview_needs_no_persona_and_fills_memory(self):
        from lovi import ui
        from lovi.llm import persona, personaui
        from lovi.llm.page import LlmPage
        w = ui.Window()
        w.open_target("llm")
        host = w.findChild(LlmPage).persona
        host.book.items.clear()
        host.book.active_id = ""
        host.memory.items.clear()
        panel = personaui.MemoryPanel(host)
        for tab in ("about", "meet", "import", "commands"):
            panel.tab = tab
            panel.build()
        host.meet("text", me=True)
        self.assertTrue(host.meeting.me)
        host.answer("Влад")
        host.answer("пропусти")
        host.answer("Павлодар")
        host.answer("хватит")
        self.assertIsNone(host.meeting)
        texts = [i["text"] for i in host.memory.items]
        self.assertIn("Зовут: Влад", texts)
        self.assertEqual(len(texts), 2)
        self.assertEqual(len(persona.ME_QUESTIONS), 14)
        w.close()
