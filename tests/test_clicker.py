"""Clicker: находит место по картинке, жмёт куда надо, ждёт, пропускает и останавливается."""
import os
import random
import tempfile
import time
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
from PIL import Image, ImageDraw
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from lovi.clicker import eye, page, run, steps, watch
from lovi.clicker import hands
from lovi.clicker.hands import Hands
from lovi.touchpad import inject

hands.WINDOWS = hands.MAC = False                   # настоящую мышь сервера не трогаем: руки только записывают
hands.inject = type("Dry", (), {"system": staticmethod(inject.Record)})

app = QApplication.instance() or QApplication([])


def window(moved=(0, 0), colours=("#2d6fe0", "#1e9d5a"), noise=0):
    """Чужая программа: две кнопки, таблица, текст."""
    image = Image.new("RGB", (1920, 1080), "#4a5d75")
    d = ImageDraw.Draw(image)
    x, y = 300 + moved[0], 160 + moved[1]
    d.rounded_rectangle((x, y, x + 1100, y + 700), 14, "#ffffff")
    for k in range(9):
        d.text((x + 30, y + 150 + k * 44), f"10{k}  Мадина Павлодар {k * 731}", fill="#222222")
        d.line((x + 20, y + 180 + k * 44, x + 1080, y + 180 + k * 44), "#e5e8ee")
    for n, c in enumerate(colours):
        bx = x + 420 + n * 200
        d.rounded_rectangle((bx, y + 60, bx + 150, y + 104), 9, c)
        d.text((bx + 48, y + 75), "Show" if n == 0 else "Save", fill="#ffffff")
    if noise:
        r = random.Random(1)
        for _ in range(noise):
            image.putpixel((r.randrange(1920), r.randrange(1080)), (r.randrange(256),) * 3)
    return image


def button(image, n=0, moved=(0, 0)):
    x, y = 300 + moved[0] + 420 + n * 200, 160 + moved[1] + 60
    return image.crop((x - 6, y - 6, x + 156, y + 50))


class Eye(unittest.TestCase):
    def test_finds_after_window_moved(self):
        for moved in ((0, 0), (137, 93), (-211, 41)):
            x, y, score = eye.look(window(moved, noise=9000), button(window()))
            self.assertEqual((x, y), (714 + moved[0], 214 + moved[1]))
            self.assertGreater(score, .9)

    def test_other_colour_is_other_button(self):
        page = window(colours=("#c23a2b", "#1e9d5a"))
        self.assertLess(eye.look(page, button(window()))[2], .8)

    def test_same_look_other_word(self):
        page = Image.new("RGB", (800, 600), "#ffffff")
        d = ImageDraw.Draw(page)
        d.rounded_rectangle((100, 100, 250, 144), 9, "#2d6fe0")
        d.text((148, 115), "Save", fill="#ffffff")
        self.assertLess(eye.look(page, button(window()))[2], .9)

    def test_absent(self):
        self.assertLess(eye.look(Image.new("RGB", (1920, 1080), "#888888"), button(window()))[2], .3)

    def test_speed(self):
        page, one = window(noise=5000), button(window())
        start = time.perf_counter()
        for _ in range(3):
            eye.look(page, one)
        self.assertLess((time.perf_counter() - start) / 3, 1.2)


class Run(unittest.TestCase):
    def setUp(self):
        self.page = window((60, 30))
        eye.fake = lambda: self.page
        self.hands = Hands()
        self.done = self.hands.own.done
        self.runner = run.Runner(hands=self.hands)
        self.told = []
        self.runner.ended.connect(lambda line, good: self.told.append((line, good)))

    def tearDown(self):
        eye.fake = None

    def go(self, chain, times=1, limit=30.0):
        self.runner.start(chain, times)
        self.runner.thread.join(limit)
        app.processEvents()
        return self.told[-1] if self.told else None

    def place(self, kind="click", n=0, **more):
        return steps.new(kind, pic=steps.pack(button(window(), n)), spot=[81, 28], at=[795, 242], name="Показать", **more)

    def test_whole_chain(self):
        chain = [self.place(), steps.new("text", value="Павлодар\nАксу"), steps.new("keys", value="ctrl+s"),
                 steps.new("wheel", lines=-3), self.place("double", 1)]
        self.assertEqual(self.go(chain, 2), ("Готово: 2 раза", True))
        self.assertIn(("at", 855, 272), self.done)           # окно уехало на 60×30, и клик вместе с ним
        self.assertIn(("at", 1055, 272), self.done)
        self.assertEqual(sum(d[0] == "button" and d[2] for d in self.done), 2 * 3)
        self.assertEqual("".join(d[1] for d in self.done if d[0] == "text"), "Павлодар\nАксу" * 2)
        self.assertEqual(self.done.count(("combo", "ctrl+s")), 2)

    def test_missing(self):
        self.page = Image.new("RGB", (1200, 800), "#777777")
        self.assertEqual(self.go([self.place(miss="skip"), steps.new("keys", value="f5")])[1], True)
        self.assertEqual(self.go([self.place(miss="stop")]), ("Шаг 1: не нашёл «Показать»", False))

    def test_waits_until_it_appears(self):
        ready, self.page = self.page, Image.new("RGB", (1920, 1080), "#777777")
        self.runner.start([self.place("see"), self.place()])
        time.sleep(.6)
        self.assertFalse(any(d[0] == "button" for d in self.done))
        self.page = ready
        self.runner.thread.join(6)
        self.assertTrue(any(d[0] == "button" for d in self.done))

    def test_corner_and_stop(self):
        self.runner.start([steps.new("wait", seconds=20)])
        time.sleep(.15)
        self.hands.spot = (0, 0)
        self.runner.thread.join(1)
        app.processEvents()
        self.assertEqual(self.told[-1], ("Остановлено: мышь в углу", False))
        self.hands.spot = (400, 300)
        self.runner.start([steps.new("wait", seconds=20)], 0)
        time.sleep(.1)
        self.runner.stop()
        self.runner.thread.join(1)
        self.assertFalse(self.runner.on)

    def test_drag_never_sticks(self):
        chain = [self.place("drag", to=[995, 442])]
        self.assertTrue(self.go(chain)[1])
        self.assertIn(("at", 1055, 472), self.done)
        self.assertFalse(self.hands.own.held)

    def test_twin_buttons_nearest_wins(self):
        """Две одинаковые кнопки: берём ту, что ближе к записанному месту."""
        self.page = window(colours=("#1e9d5a", "#1e9d5a"))
        d = ImageDraw.Draw(self.page)
        for bx in (720, 920):
            d.rounded_rectangle((bx, 220, bx + 150, 264), 9, "#1e9d5a")
            d.text((bx + 48, 235), "Save", fill="#ffffff")
        for at in (795, 995):
            pic = self.page.crop((at - 81, 214, at + 81, 270))
            self.done.clear()
            self.go([steps.new("click", pic=steps.pack(pic), spot=[81, 28], at=[at, 242])])
            self.assertIn(("at", at, 242), self.done)

    def test_moving_window_is_waited_for(self):
        """Окно ещё выезжает: нажатие ждёт, пока оно встанет."""
        began = time.monotonic()
        eye.fake = lambda: window((max(0, 300 - int((time.monotonic() - began) * 400)), 0))
        self.assertTrue(self.go([self.place()])[1])
        self.assertIn(("at", 795, 242), self.done)

    def test_wheel_turns_where_it_was_recorded(self):
        self.go([self.place(), steps.new("wheel", lines=-2, at=[900, 500])])
        self.assertIn(("at", 960, 530), self.done)           # окно съехало на 60×30, и прокрутка вместе с ним

    def test_recorded_group(self):
        group = steps.new("rec", steps=[steps.new("text", value="а"), steps.new("text", value="б")])
        seen = []
        self.runner.stepped.connect(lambda n, inside, _: seen.append((n, inside)))
        self.go([group])
        self.assertEqual(seen, [(0, 0), (0, 1)])


class Keep(unittest.TestCase):
    def test_words(self):
        self.assertEqual(steps.title(steps.new("rec", steps=[steps.new("wait")] * 7)), "Запись, 7 действий")
        self.assertEqual(steps.under(steps.new("wait", seconds=1.5)), "1,5 с")
        self.assertEqual(steps.ready(steps.new("click")), "место не выбрано")

    def test_names_make_sense(self):
        for good in ("Сохранить", "Save as", "Войти"):
            self.assertTrue(steps.sound(good), good)
        for bad in ("268", "okla - 1ло", "2b8", "l1", "—"):
            self.assertFalse(steps.sound(bad), bad)
        part = Image.new("RGB", (132, 44), "#222222")
        d = ImageDraw.Draw(part)
        d.rectangle((0, 12, 20, 30), fill="#dddddd")          # обрезанное слово у края
        self.assertIsNone(watch.whole_words(part))
        d.rectangle((60, 12, 90, 30), fill="#dddddd")
        self.assertGreater(watch.whole_words(part).width, 80)

    def test_disk(self):
        one = {"id": "a", "name": "Отчёт", "times": 3, "steps": [steps.new("text", value="привет"), {"kind": "чужое"}]}
        steps.save([one])
        back = steps.load()
        self.assertEqual((back[0]["name"], back[0]["times"], len(back[0]["steps"])), ("Отчёт", 3, 1))
        (steps.store.data_dir() / steps.FILE).write_text("{", encoding="utf-8")
        self.assertEqual(steps.load(), [])


class Watch(unittest.TestCase):
    def setUp(self):
        self.b = watch.Builder(lambda part: "")
        self.page = window()

    def press(self, x, y, now, to=None, button="left"):
        self.b.down(button, x, y, now, self.page)
        self.b.up(button, *(to or (x, y)), now + .08)

    def test_day(self):
        self.press(795, 242, 1.0)
        self.press(995, 242, 5.0); self.press(995, 243, 5.2)
        for k, letter in enumerate("Приветт"):
            self.b.char(letter, 6 + k / 10)
        self.b.key("backspace", 6.8)
        self.b.key("enter", 7.0)
        self.b.key("ctrl+s", 7.5)
        self.b.wheel(-1, 8); self.b.wheel(-2, 8.1)
        self.press(400, 340, 9, (700, 500))
        self.press(400, 340, 10, button="right")
        self.b.key("f5", 14)
        self.assertEqual([s["kind"] for s in self.b.steps], ["click", "double", "text", "keys", "wheel", "drag", "right", "wait", "keys"])
        self.assertEqual(self.b.steps[2]["value"], "Привет\n")
        self.assertEqual(self.b.steps[4]["lines"], -3)
        self.assertEqual(self.b.steps[5]["to"], [700, 500])

    def test_recorded_place_is_found_again(self):
        """Записали нажатие, окно уехало, цвет кнопки рядом другой: нажмёт туда же."""
        self.press(1000, 245, 1)
        step = self.b.steps[0]
        moved = window((-120, 77), noise=4000)
        x, y, score = eye.look(moved, steps.unpack(step["pic"]))
        self.assertGreater(score, .9)
        self.assertEqual((x + step["spot"][0], y + step["spot"][1]), (880, 322))

    def test_rows_of_table_are_not_mixed(self):
        """Строки таблицы похожи: рамка растёт, пока место не станет единственным."""
        self.press(400, 340, 1)
        step = self.b.steps[0]
        x, y, _ = eye.look(self.page, steps.unpack(step["pic"]))
        self.assertEqual((x + step["spot"][0], y + step["spot"][1]), (400, 340))

    def test_clean_frame(self):
        """На место уже навели мышь, и кнопка подсветилась: берём кадр до этого."""
        w = watch.Watcher()
        plain, lit = window(), window(colours=("#5b8ff0", "#1e9d5a"))
        w.shots = [(1, plain, (0, 0), (100, 900)), (2, lit, (0, 0), (800, 240))]
        self.assertIs(w.clean(795, 242)[0], plain)
        w.shots = [(1, Image.new("RGB", (1920, 1080), "#ffffff"), (0, 0), (100, 900)), (2, lit, (0, 0), (800, 240))]
        self.assertIs(w.clean(795, 242)[0], lit)             # раньше там было совсем другое окно


class Page(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(steps.store.data_dir(), ignore_errors=True)
        steps.store.data_dir().mkdir(parents=True, exist_ok=True)
        self.host = QWidget()
        self.host.settings = {}
        box = QWidget(self.host)
        box.host, box.back = self.host, lambda: None
        self.host.resize(1120, 760)
        self.page = page.ClickerPage(box)
        self.page.setGeometry(0, 0, 1120, 760)
        self.host.show()
        eye.fake = lambda: window()
        self.page.aside = lambda then: then()

    def tearDown(self):
        eye.fake = None
        self.page.shutdown()

    def spin(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(.005)

    def test_place_then_run(self):
        one = self.page
        one.append("click")
        sheet = one.picker.sheets[0]
        z = sheet.photo.width() / sheet.width()
        spot = QPointF(740, 242) / z
        QTest.mouseClick(sheet, Qt.LeftButton, pos=spot.toPoint())
        self.assertTrue(sheet.ready())
        QTest.keyClick(sheet, Qt.Key_Return)
        step = one.one["steps"][0]
        self.assertTrue(step["pic"])
        self.assertLess(abs(step["at"][0] - 740), 4)
        one.append("text")
        one.one["steps"][1]["value"] = "Аксу"
        one.press("more")
        one.press("run")
        end = time.time() + 6
        while one.runner.on and time.time() < end:
            self.spin(.05)
        self.spin(.1)
        self.assertEqual(one.note, "Готово: 2 раза")
        self.assertIsNone(one.pill)
        self.assertEqual("".join(d[1] for d in one.runner.hands.own.done if d[0] == "text"), "АксуАксу")

    def test_dragged_row_never_hangs(self):
        """Отпустили мимо окна или окно спрятали: строка возвращается на место."""
        one = self.page
        for kind in ("click", "wheel", "text", "keys"):
            one.one["steps"].append(steps.new(kind))
        one.one["steps"][0].update(pic=steps.pack(button(window())), spot=[81, 28], at=[795, 242], name="Сохранить")
        one.sync()
        self.spin(.6)
        rows = one.list
        if os.environ.get("SHOT"):
            from lovi.widgets import T, THEMES
            T.update({**THEMES["dark"], "ac": "#9391ff"})
        send = lambda y, held: rows.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, QPointF(200, y), QPointF(200, y), Qt.NoButton, held, Qt.NoModifier))
        QTest.mousePress(rows, Qt.LeftButton, pos=rows.box(rows.rows[1]).center().toPoint())
        send(120, Qt.LeftButton)
        send(5000, Qt.LeftButton)
        self.assertLessEqual(max(rows.at.values()), max(rows.goal.values()) + 4)
        self.assertEqual([s["kind"] for s in one.one["steps"]], ["click", "text", "keys", "wheel"])
        send(90, Qt.LeftButton)
        self.spin(.3)
        if os.environ.get("SHOT"):
            one.grab().save(os.environ["SHOT"] + "clicker_drag.png")
        send(90, Qt.NoButton)
        self.assertIsNone(rows.drag)
        self.spin(.8)
        self.assertEqual(rows.at, rows.goal)
        one.choose(0)
        self.spin(.6)
        if os.environ.get("SHOT"):
            one.grab().save(os.environ["SHOT"] + "clicker.png")

    def test_failed_step_is_shown(self):
        one = self.page
        one.one["steps"] += [steps.new("wait", seconds=.1), steps.new("click", pic=steps.pack(Image.effect_noise((90, 40), 90).convert("RGB")), at=[5, 5], miss="stop")]
        one.press("run")
        end = time.time() + 6
        while one.runner.on and time.time() < end:
            self.spin(.05)
        self.spin(.1)
        self.assertEqual(one.now, (1, None))
        self.assertIn("не нашёл", one.note)

    def test_empty_step_is_told(self):
        self.page.append("keys")
        self.page.press("run")
        self.assertFalse(self.page.runner.on)
        self.assertEqual(self.page.note, "Шаг 1: сочетание не задано")

    def test_remove_and_back(self):
        for kind in ("wait", "keys", "wheel"):
            self.page.append(kind)
        self.page.remove(1)
        self.assertEqual([s["kind"] for s in self.page.one["steps"]], ["wait", "wheel"])
        self.page.restore()
        self.assertEqual([s["kind"] for s in self.page.one["steps"]], ["wait", "keys", "wheel"])
        self.page.shift(0, 2)
        self.assertEqual([s["kind"] for s in steps.load()[0]["steps"]], ["wait", "keys", "wheel"])
        self.spin(.5)                      # порядок сохраняется чуть позже, когда шаг отпустили
        self.assertEqual([s["kind"] for s in steps.load()[0]["steps"]], ["keys", "wheel", "wait"])

    def test_recording_into_step(self):
        one = self.page
        one.append("wait")
        one.watcher.start = lambda: True
        one.record()
        one.cancelled = False
        one.recorded([steps.new("text", value="а"), steps.new("wait")])
        self.assertEqual([s["kind"] for s in one.one["steps"]], ["wait", "rec"])
        one.fold(1)
        self.assertEqual(len(one.list.rows), 4)
        one.choose(1)
        one.whole("spread")
        self.assertEqual([s["kind"] for s in one.one["steps"]], ["wait", "text", "wait"])

    def test_scripts(self):
        one = self.page
        one.append("wait")
        one.whole("copy")
        self.assertEqual((len(one.all), one.one["name"]), (2, "Мой сценарий копия"))
        one.whole("drop")
        one.whole("drop")
        self.assertEqual((len(one.all), one.one["steps"]), (1, []))

    def test_combo(self):
        keys = page.Combo("")
        got = []
        keys.caught.connect(got.append)
        for key, mods in ((Qt.Key_Return, Qt.NoModifier), (Qt.Key_S, Qt.ControlModifier | Qt.ShiftModifier), (Qt.Key_F5, Qt.NoModifier)):
            keys.listen(True)
            keys.key(QKeyEvent(QEvent.KeyPress, key, mods))
        self.assertEqual(got, ["enter", "ctrl+shift+s", "f5"])


if __name__ == "__main__":
    unittest.main()
