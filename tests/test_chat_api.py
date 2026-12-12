"""Команды чата без своей плашки: разбор фраз и сами действия на настоящих файлах."""
import os
import subprocess
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi import convert, toolwork  # noqa: E402
from lovi.llm import actions, skills  # noqa: E402

app = QApplication.instance() or QApplication([])


class Phrases(unittest.TestCase):
    def test_phrases(self):
        cases = [
            ("включи тёмную тему", (), [("app_settings", {"theme": "dark"})]),
            ("открой папку загрузок", (), [("app_settings", {"folder": "open"})]),
            ("убери значок из трея", (), [("app_settings", {"tray": "off"})]),
            ("открой диктовку", (), [("dictation", {"action": "open"})]),
            ("выключи диктовку", (), [("dictation", {"action": "off"})]),
            ("выключи комп в 23:30", (), [("timer", {"act": "off", "at": "23:30"})]),
            ("усыпи компьютер после загрузки", (), [("timer", {"act": "sleep", "after": True})]),
            ("склей эти видео", ("a.mp4", "b.mp4"), [("video_edit", {"op": "join"})]),
            ("склей", ("a.pdf", "b.pdf"), [("pdf_join", {})]),
            ("поверни видео влево", ("a.mp4",), [("video_edit", {"op": "rotate", "degrees": 270})]),
            ("поверни", ("a.pdf",), [("pdf_rotate", {})]),
            ("сделай вертикальным для рилс", ("a.mp4",), [("video_edit", {"op": "vertical"})]),
            ("убери звук", ("a.mp4",), [("video_edit", {"op": "mute"})]),
            ("убери голос", ("a.mp4",), [("remove_voice", {"keep": "minus"})]),
            ("вытащи звук из видео", ("a.mp4",), [("convert", {"format": "MP3"})]),
            ("сделай gif", ("a.mp4",), [("convert", {"format": "GIF"})]),
            ("переведи pdf в картинки", ("a.pdf",), [("convert", {"format": "JPG"})]),
            ("сделай вектор из лого", ("a.png",), [("vectorize", {})]),
            ("вытащи вектор из макета", ("a.cdr",), [("cdr_export", {})]),
            ("слайд-шоу", ("a.jpg", "b.jpg"), [("photo_show", {"action": "slideshow"})]),
            ("сравни эти два", ("a.jpg", "b.jpg"), [("photo_show", {"action": "compare"})]),
            ("выключи комп через час", (), [("timer", {"act": "off", "minutes": 60})]),
        ]
        for text, files, want in cases:
            with self.subTest(text=text):
                self.assertEqual(skills.understand(text, list(files)), want)

    def test_every_tool_has_a_skill(self):
        names = {s["function"]["name"] for s in skills.schemas()}
        for key in ("draw", "video_edit", "pdf_stamp", "cdr_export", "app_settings",
                    "photo_show", "dictation"):
            self.assertIn(key, names)
        self.assertEqual(skills.PLACES["phone"], "LOVI Drop")
        self.assertIn("dictate", skills.PLACES)


class Work(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ctx = {"folder": self.tmp.name, "settings": {}, "notes": []}

    def tearDown(self):
        self.tmp.cleanup()

    def video(self, name, size, sound=True):
        path = os.path.join(self.tmp.name, name)
        line = [convert.tool(), "-y", "-v", "error", "-f", "lavfi", "-i",
                f"testsrc=size={size}:rate=25:duration=1"]
        if sound:
            line += ["-f", "lavfi", "-i", "sine=duration=1", "-shortest"]
        subprocess.run([*line, "-pix_fmt", "yuv420p", path], check=True)
        return path

    def run_skill(self, key, files, **args):
        made = skills.SKILLS[key].run(files, args, lambda s, c="": None, lambda: False, self.ctx)
        self.assertTrue(all(os.path.getsize(p) for p in made))
        return made

    def test_video(self):
        a, b = self.video("a.mp4", "320x240"), self.video("b.mp4", "160x120", sound=False)
        joined = self.run_skill("video_edit", [a, b], op="join")[0]
        self.assertAlmostEqual(toolwork.media_info(joined)["duration"], 2, delta=.3)
        turned = self.run_skill("video_edit", [a], op="rotate", degrees=90)[0]
        self.assertEqual(actions._shown_size(turned), (240, 320))
        tall = self.run_skill("video_edit", [a], op="vertical")[0]
        self.assertEqual(actions._shown_size(tall), (1080, 1920))
        mute = self.run_skill("video_edit", [a], op="mute")[0]
        self.assertFalse(toolwork.media_info(mute)["audio"])

    def test_pdf(self):
        import pikepdf
        path = os.path.join(self.tmp.name, "doc.pdf")
        with pikepdf.new() as doc:
            doc.add_blank_page(page_size=(300, 400))
            doc.add_blank_page(page_size=(300, 400))
            doc.save(path)
        signed = self.run_skill("pdf_stamp", [path], text="Согласовано", pages="all")[0]
        self.assertEqual(toolwork.page_count(signed), 2)
        pictures = self.run_skill("convert", [signed], format="png")
        self.assertEqual(len(pictures), 2)
        from PySide6.QtGui import QImage
        sheet = QImage(pictures[0])
        dark = any(sheet.pixelColor(x, y).lightness() < 120
                   for x in range(0, sheet.width(), 2) for y in range(sheet.height() // 2, sheet.height(), 2))
        self.assertTrue(dark, "надписи не видно")

    def test_cdr_without_corel(self):
        with self.assertRaises(toolwork.Failed):
            self.run_skill("cdr_export", [os.path.join(self.tmp.name, "a.cdr")])


class Handlers(unittest.TestCase):
    """Обработчики чата на подставном окне: зовут нужное и отвечают одной строкой."""

    def chat(self):
        from unittest import mock

        from lovi.llm import page
        chat = mock.Mock()
        chat.said = []
        chat.note_here = chat.said.append
        chat.chat = {"messages": []}
        return page.LlmPage, chat

    def test_settings_and_dictation(self):
        Page, chat = self.chat()
        host = chat.box.host
        Page.settings_here(chat, {"theme": "dark"})
        host.set_theme.assert_called_with("dark")
        Page.settings_here(chat, {"tray": "off"})
        host.set_catch.assert_called_with(False)
        Page.dictation_here(chat, {"action": "off"})
        host.dictate.enable.assert_called_with(False)
        self.assertEqual(chat.said[-1], "Диктовка выключена")

    def test_timer_at_time(self):
        from unittest import mock

        from lovi.timer import engine as clock
        Page, chat = self.chat()
        timer = mock.Mock(running=False)
        timer.start.return_value = True
        with mock.patch.object(clock, "shared", return_value=timer), \
                mock.patch("lovi.llm.page.Message"):
            Page.timer_here(chat, {"act": "off", "at": "23:30"})
        timer.start.assert_called_with("off", "at")
        self.assertIn("в 23:30", chat.chat["messages"][-1]["content"])


if __name__ == "__main__":
    unittest.main()
