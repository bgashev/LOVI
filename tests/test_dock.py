"""Dock: движение, закрепление, открытые окна, действия, панель задач, страница."""
import os
import tempfile
import time
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
from PySide6.QtCore import QCoreApplication, QMimeData, QPoint, QPointF, Qt, QUrl

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

app = QApplication.instance() or QApplication([])
from lovi import widgets
from lovi.dock import bar, faces, keeper, looks, row, service, shelf, win
from lovi.hotkey import system

widgets._still = False           # на серверах анимации выключены


DOOM = "x:" + os.path.normcase("/games/Doom.exe")       # на Windows путь станет строчным и с обратными чертами

class Tools:
    def __init__(self):
        self.sent, self.opened = [], []

    def send(self, paths, where):
        self.sent.append((paths, where))

    def open(self, key):
        self.opened.append(key)


class Host(QWidget):
    def __init__(self):
        super().__init__()
        self.settings, self.dock, self.tools, self.words = {}, None, Tools(), []

    def wake(self):
        pass

    def notice(self, words):
        self.words.append(words)


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.004)


class Motion(unittest.TestCase):
    def test_no_jerk_between_icons(self):
        """Мышь едет по доку ровно: ни один значок и край подложки не скачет, даже на границе двух значков и когда мышь ушла."""
        for size, gap in ((27, 9), (52, 9), (52, 20)):
            line = row.Row()
            line.put([f"d{n}" for n in range(6)])
            state = {"hover": "zoom", "size": size, "gap": gap, "power": 100}
            line.settle(state, 900)
            track = []
            for n in range(420):
                line.step(1 / 60, state, 900, 450 - line.whole * .45 + line.whole * .9 * n / 300 if n < 300 else None, True)
                track.append([line.cells[k].at for k in line.keys] + [line.end])
            late = track[30:]
            jerk = max(abs(a - 2 * b + c) for x, y, z in zip(late, late[1:], late[2:]) for a, b, c in zip(x, y, z))
            self.assertLess(jerk, size * .14, (size, gap))

    def state(self, **more):
        return {**shelf.usual(), **more}

    def test_zoom_keeps_point(self):
        """Под мышью растёт, а точка под ней не уезжает; порядок и зазоры сохраняются."""
        line, state = row.Row(), self.state()
        line.put([f"k{n}" for n in range(10)])
        line.settle(state, 1600)
        rest = (line.start, line.end)
        middle = line.cells["k4"].at + line.cells["k4"].size / 2
        for _ in range(90):
            line.step(1 / 60, state, 1600, middle, True)
            cells = [line.cells[k] for k in line.keys]
            for a, b in zip(cells, cells[1:]):
                self.assertGreater(b.at, a.at)
        self.assertEqual(line.under(middle), "k4")
        self.assertAlmostEqual(line.cells["k4"].at + line.cells["k4"].size / 2, middle, delta=1.5)
        self.assertGreater(line.cells["k4"].scale, 1.6)
        for _ in range(240):
            line.step(1 / 60, state, 1600, None, True)
        self.assertAlmostEqual(line.start, rest[0], delta=.5)
        self.assertAlmostEqual(line.end, rest[1], delta=.5)
        self.assertFalse(line.step(1 / 60, state, 1600, None, True))       # успокоился: рисовать больше нечего

    def test_many_icons_shrink(self):
        line, state = row.Row(), self.state(size=80, gap=20)
        line.put([f"k{n}" for n in range(60)])
        line.settle(state, 1366)
        self.assertGreaterEqual(line.start, 0)
        self.assertLessEqual(line.end, 1366)

    def test_hole(self):
        line, state = row.Row(), self.state()
        line.put(["a", "b", "c"])
        line.settle(state, 1000)
        wide = line.end - line.start
        line.hole = 1
        for _ in range(120):
            line.step(1 / 60, state, 1000, None, True)
        self.assertGreater(line.cells["b"].at - line.cells["a"].at, state["size"] * 2)
        self.assertAlmostEqual(line.end - line.start, wide + state["size"] + state["gap"], delta=1)


class State(unittest.TestCase):
    def test_garbage(self):
        for raw in (None, 5, [], {"size": "big", "style": 7, "items": 3}, {"items": [1, {"k": "app"}, {"k": "gap"}, {"k": "app", "path": "x", "id": "1"}, {"k": "app", "path": "y", "id": "1"}], "size": 9999, "on": "yes"}):
            made = shelf.tidy(raw)
            self.assertEqual(set(made), set(shelf.usual()))
            self.assertFalse(made["on"])
        self.assertEqual((made["size"], [i["k"] for i in made["items"]]), (80, ["gap", "app"]))
        usual = shelf.usual()
        self.assertFalse(usual["bar"] or usual["file"] or usual["on"] or usual["keys"])       # чужое не трогаем, пока не попросят

    def test_pinned(self):
        box = tempfile.mkdtemp()
        lnk = os.path.join(box, "Игра.lnk")
        open(lnk, "wb").write(b"L")
        item = shelf.pinned(lnk, lambda p: "/games/play.exe")
        self.assertEqual((item["k"], item["name"], item["target"]), ("app", "Игра", "/games/play.exe"))
        os.remove(lnk)
        self.assertTrue(os.path.exists(item["path"]))                       # ярлык стёрли со стола, у дока своя копия
        shelf.forget(item)
        self.assertFalse(os.path.exists(item["path"]))
        doc = os.path.join(box, "Смета.pdf")
        open(doc, "wb").write(b"1")
        self.assertEqual(shelf.pinned(doc)["name"], "Смета.pdf")
        self.assertEqual(shelf.pinned(box)["k"], "folder")
        self.assertEqual((shelf.pinned("https://www.voob.kz/a")["k"], shelf.pinned("https://www.voob.kz/a")["name"]), ("site", "voob.kz"))
        self.assertIsNone(shelf.pinned(os.path.join(box, "нет.exe")))

    def test_titles(self):
        for title, want in {"(3) Telegram": 3, "[12] Почта": 12, "Входящие (7) - Gmail": 7, "Макет (2).cdr — CorelDRAW": 0, "Отчёт 2026": 0, "(99+) Чат": 99}.items():
            self.assertEqual(win.count_in(title), want, title)

    def test_pictures(self):
        box = tempfile.mkdtemp()
        photo = os.path.join(box, "a.png")
        made = QImage(300, 200, QImage.Format_RGB32)
        made.fill(0xFF3366)
        made.save(photo)
        for kind, path in (("app", "нет"), ("file", photo), ("folder", box), ("site", "https://a.kz"), ("tool", "qr"), ("tool", "нет такого"), ("file", os.path.join(box, "нет.txt"))):
            image = faces.picture(shelf.one(kind, path, "Имя", path))
            self.assertEqual((image.width(), image.isNull()), (faces.SIDE, False))
        self.assertGreater(faces.picture(shelf.one("file", photo, "a.png")).pixelColor(96, 96).red(), 200)
        small = QImage(256, 256, QImage.Format_ARGB32_Premultiplied)
        small.fill(0)
        for x in range(48):
            for y in range(48):
                small.setPixel(x, y, 0xFFFF0000)
        self.assertLess(faces.trimmed(small).width(), 60)                   # мелкий значок на большом листе


class Live(unittest.TestCase):
    def setUp(self):
        shelf.path().unlink(missing_ok=True)
        self.host = Host()
        self.dock = service.shared(self.host)
        self.box = tempfile.mkdtemp()
        self.addCleanup(self.dock.shutdown)

    def file(self, name):
        path = os.path.join(self.box, name)
        open(path, "wb").write(b"1")
        return path

    def items(self):
        return [i["name"] for i in self.dock.state["items"]]

    def test_drop_pins(self):
        """Бросили файл на док — он закрепился там, где показывала щель. Файл остался на месте."""
        d = self.dock
        for n in range(4):
            d.pin_paths([self.file(f"{n}.exe")])
        d.set(on=True)
        b = d.bar
        b.row.settle(d.state, b.length())
        path, data = self.file("Макет.psd"), QMimeData()
        data.setUrls([QUrl.fromLocalFile(path)])
        ids = [i["id"] for i in d.state["items"]]
        at = QPoint(round((b.middle(ids[1]) + b.middle(ids[2])) / 2), b.height() - 40)
        b.dragEnterEvent(QDragEnterEvent(at, Qt.CopyAction | Qt.MoveAction, data, Qt.LeftButton, Qt.NoModifier))
        self.assertFalse(b.deeds)                                           # действия сначала выключены
        b.dragMoveEvent(QDragMoveEvent(at, Qt.CopyAction | Qt.MoveAction, data, Qt.LeftButton, Qt.NoModifier))
        self.assertEqual(b.row.hole, 2)
        drop = QDropEvent(QPointF(at), Qt.CopyAction | Qt.MoveAction, data, Qt.LeftButton, Qt.NoModifier)
        b.dropEvent(drop)
        self.assertEqual(self.items(), ["0", "1", "Макет.psd", "2", "3"])
        self.assertNotEqual(drop.dropAction(), Qt.MoveAction)               # перенос не просим никогда: файл мог бы исчезнуть
        self.assertTrue(os.path.exists(path))
        self.assertIsNone(b.row.hole)
        d.pin_paths([path], 0)                                              # второй раз тот же: переехал, а не задвоился
        self.assertEqual(self.items(), ["Макет.psd", "0", "1", "2", "3"])
        d.shutdown()
        self.assertEqual([i["name"] for i in shelf.load()["items"]], ["Макет.psd", "0", "1", "2", "3"])

    def test_deeds(self):
        d = self.dock
        d.set(on=True, file=True)
        b, path, data = d.bar, self.file("Фото.jpg"), QMimeData()
        data.setUrls([QUrl.fromLocalFile(path)])
        b.row.settle(d.state, b.length())
        at = QPoint(b.width() // 2, b.height() - 40)
        b.dragEnterEvent(QDragEnterEvent(at, Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
        self.assertEqual(len(b.deed_boxes()), 1)                            # сначала одна маленькая кнопка
        b.dragMoveEvent(QDragMoveEvent(b.deed_boxes()[0].center().toPoint(), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
        b.deed_go(1.0)
        boxes = b.deed_boxes()
        self.assertEqual(len(boxes), 5)
        for one, two in zip(boxes, boxes[1:]):
            self.assertFalse(one.intersects(two))
        spot = boxes[2].center()
        b.dragMoveEvent(QDragMoveEvent(spot.toPoint(), Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
        b.dropEvent(QDropEvent(spot, Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier))
        self.assertEqual([([os.path.normpath(p) for p in paths], key) for paths, key in self.host.tools.sent], [([os.path.normpath(path)], "compress")])
        self.assertEqual(self.items(), [])

    def mouse(self, kind, at, button=Qt.LeftButton, held=Qt.LeftButton):
        b = self.dock.bar
        event = QMouseEvent(kind, QPointF(at), QPointF(b.mapToGlobal(at)), button, held, Qt.NoModifier)
        {QMouseEvent.MouseButtonPress: b.mousePressEvent, QMouseEvent.MouseMove: b.mouseMoveEvent, QMouseEvent.MouseButtonRelease: b.mouseReleaseEvent}[kind](event)

    def test_carry_and_throw(self):
        d = self.dock
        for n in range(4):
            d.pin_paths([self.file(f"{n}.exe")])
        d.set(on=True)
        b = d.bar
        b.row.settle(d.state, b.length())
        low, ids = b.height() - 40, [i["id"] for i in d.state["items"]]
        spot = lambda n: QPoint(round(b.middle(ids[n])), low)
        self.mouse(QMouseEvent.MouseButtonPress, spot(0))
        self.mouse(QMouseEvent.MouseMove, spot(0) + QPoint(20, 0))
        self.mouse(QMouseEvent.MouseMove, spot(2) + QPoint(6, 0))
        self.mouse(QMouseEvent.MouseButtonRelease, spot(2) + QPoint(6, 0))
        self.assertEqual(self.items(), ["1", "2", "0", "3"])
        b.row.settle(d.state, b.length())
        key = d.state["items"][0]["id"]
        self.mouse(QMouseEvent.MouseButtonPress, QPoint(round(b.middle(key)), low))
        self.mouse(QMouseEvent.MouseMove, QPoint(300, 5))
        self.assertTrue(b.drag["far"])
        self.mouse(QMouseEvent.MouseButtonRelease, QPoint(300, 5))
        self.assertEqual(self.items(), ["2", "0", "3"])
        end = time.time() + 5                       # хлопок длится полсекунды, на загруженном сервере дольше
        while b.ghost.isVisible() and time.time() < end:
            spin(.05)
        self.assertFalse(b.ghost.isVisible())

    def test_windows_and_click(self):
        d, calls = self.dock, []
        for name in ("Chrome.exe", "Notes.exe"):
            d.pin_paths([self.file(name)])
        d.set(on=True)
        b, (chrome, notes) = d.bar, [i["id"] for i in d.state["items"]]
        road = lambda name: os.path.join(self.box, name)
        b.windows([(11, "(4) Чат", road("Chrome.exe")), (12, "Почта", road("Chrome.exe")), (13, "Игра", "/games/Doom.exe")])
        self.assertEqual({k: len(v) for k, v in b.run.items()}, {chrome: 2, DOOM: 1})
        self.assertIn(DOOM, b.row.keys)
        with mock.patch.object(b, "raise_window", calls.append), mock.patch.object(system, "launch", lambda *a, **k: calls.append(a[0])), mock.patch.object(system, "user", mock.Mock(), create=True) as user:
            b.press(chrome)
            b.front = 11
            b.press(chrome)                                                # впереди уже она: следующее окно
            b.press(DOOM)
            b.front = 13
            b.press(DOOM)                                   # одно окно и оно впереди: свернуть
            b.press(notes)
            b.press(chrome, True)
        self.assertEqual(calls, [11, 12, 13, road("Notes.exe"), road("Chrome.exe")])
        user.ShowWindow.assert_called_once_with(13, 6)
        self.assertIn(notes, b.jumps)
        b.windows([])
        self.assertNotIn(DOOM, b.row.keys)
        self.assertTrue(b.belongs({"target": "/a/Discord/Update.exe", "path": ""}, "/a/Discord/app-1/Discord.exe"))

    def test_lost_file(self):
        d = self.dock
        path = self.file("Был.pdf")
        d.pin_paths([path])
        os.remove(path)
        d.launch(d.state["items"][0])
        self.assertIn("не нашёлся", self.host.words[-1])

    def test_draws_everything(self):
        d = self.dock
        for name in ("a.exe", "b.txt", "c.exe"):
            d.pin_paths([self.file(name)])
        d.pin(shelf.one("gap"), 1)
        d.pin(shelf.one("tool", "qr", "QR-код"))
        d.set(on=True, media=True, clock=True)
        b = d.bar
        b.run = {d.state["items"][0]["id"]: [(1, "(3) x"), (2, "y")]}
        for style, _ in shelf.STYLES:
            for pos, _ in shelf.PLACES:
                for hover, _ in shelf.HOVERS:
                    for mark, _ in shelf.MARKS:
                        d.state.update(style=style, pos=pos, hover=hover, mark=mark, mono=mark == "bar")
                        b.restyle()
                        b.row.settle(d.state, b.length())
                        b.jump(d.state["items"][0]["id"], "ring")
                        b.dwell, b.row.hot = d.state["items"][0]["id"], 1.0
                        image = b.grab().toImage()
                        self.assertTrue(any(image.pixelColor(x, y).alpha() > 40 for x in range(0, image.width(), 9) for y in range(0, image.height(), 9)), (style, pos))

    def test_wild(self):
        """Необычные доки: рисуются все, ловят мышь и щелчок, живут снизу, лава любого цвета, значки читаются на ней."""
        from lovi.dock import wild
        d = self.dock
        for name in ("a.exe", "b.exe", "c.exe", "d.txt"):
            d.pin_paths([self.file(name)])
        d.set(on=True, clock=True, media=True, pos="l")
        b, first = d.bar, d.state["items"][0]["id"]
        for name in wild.SCENES:
            d.set(wild=name)
            self.assertEqual((d.state["pos"], type(b.odd())), ("b", wild.SCENES[name]))
            b.row.settle(d.state, b.length())
            b.run = {first: [(1, "(3) x")]}
            for _ in range(12):
                b.clock += .016
                b.grab()
            self.assertEqual(set(b.places), {k for k in b.row.keys if k[0] != "|"}, name)
            for key in b.places:
                box = b.cell_box(key)
                self.assertTrue(QPointF(b.rect().center()).x() - 900 < box.center().x() and b.rect().contains(box.center().toPoint()), (name, key))
                self.assertEqual(b.under(box.center().x()), key, name)
            b.press(first, True)
            b.row.hot, b.dwell = 1.0, first
            b.mouse_ = b.cell_box(first).center()
            image = b.grab().toImage()
            self.assertGreater(sum(image.pixelColor(x, y).alpha() > 40 for x in range(0, image.width(), 9) for y in range(0, image.height(), 9)), 20, name)
        for tone, ink in (("#000000", "#FFFFFF"), ("#FFFFFF", "#1B1512"), ("#F2D632", "#1B1512"), ("#2F2FE8", "#FFFFFF")):
            self.assertEqual(wild.ink_on(tone), ink)
        d.set(pos="r")
        self.assertEqual(d.state["wild"], "")                    # сбоку необычных нет: вернулся обычный
        d.set(wild="lava")
        d.set(style="black")
        self.assertEqual((d.state["wild"], b.odd()), ("", None))
        self.assertEqual(shelf.tidy({"wild": "lava", "pos": "l", "lava": "red", "tint": "#12345"})["lava"], shelf.TONES["lava"])
        for theme in ("dark", "light", "auto"):
            for tint in ("", "#2F7DE8"):
                d.set(theme=theme, tint=tint, shade=60, edge=70, clear=20, round=100, pad=20, style="glass")
                b.row.settle(d.state, b.length())
                b.grab()
        self.assertGreater(shelf.slab({**d.state, "theme": "light", "tint": ""}).lightnessF(), .9)

    def test_top(self):
        """Док сверху: обычный и необычные стоят у верхнего края, значки не вверх ногами, мышь их находит."""
        from lovi.dock import wild
        d = self.dock
        for name in ("a.exe", "b.exe", "c.exe"):
            d.pin_paths([self.file(name)])
        d.set(on=True, pos="t")
        b = d.bar
        b.row.settle(d.state, b.length())
        self.assertEqual(b.geometry().top(), b.screen_().geometry().top())
        for key in b.row.keys:
            if key[0] != "|":
                self.assertLess(b.cell_box(key).bottom(), 90)
        for name in wild.SCENES:
            d.set(wild=name)
            self.assertEqual(d.state["pos"], "t")
            b.row.settle(d.state, b.length())
            for _ in range(40):
                b.clock += .016
                b.grab()
            if os.environ.get("SHOT"):
                b.grab().save(os.environ["SHOT"] + "top_" + name + ".png")
            for key, (place, size) in b.places.items():
                self.assertTrue(-size * .5 < place.y() < b.thick() + b.away() + size * .4, (name, place))
                self.assertEqual(b.under(place.x()), key)
        d.set(wild="lava", pos="b")
        self.assertEqual(d.state["wild"], "lava")
        self.assertEqual(shelf.tidy({"wild": "lava", "pos": "t"})["pos"], "t")

    def test_called_over_taskbar(self):
        """Спрятан, а у края панель задач: зовём мышью у самого края или у верха панели, и не ровно по центру."""
        d = self.dock
        d.pin_paths([self.file("a.exe")])
        with mock.patch.object(win, "panel", lambda *_: 48):
            d.set(on=True, hide=True)
            b = d.bar
            b.panel = 48

            def lives(x, up, times=30):
                at = b.mapToGlobal(QPoint(round(b.row.start + x), b.height() - 1 - up))
                with mock.patch.object(bar.QCursor, "pos", return_value=at):
                    for _ in range(times):
                        b.last -= .03
                        b.tick()
                return b.row.shown > .5
            away = lambda: lives(0, b.height() - 5, 80)
            self.assertFalse(away())
            self.assertTrue(lives(20, 0))                        # самый край экрана
            self.assertFalse(away())
            self.assertTrue(lives(20, 52))                       # чуть выше панели задач
            self.assertFalse(away())
            self.assertTrue(lives(-100, 52))                     # немного в стороне
            self.assertFalse(away())
            self.assertFalse(lives(20, 24))                      # на самой панели человек занят своим
            self.assertFalse(lives(20, 52, 2))                   # проехал мимо

    def test_lava_is_smooth(self):
        """Лава — контур, а не точки: медленная капля сдвигается на доли точки каждый кадр."""
        from lovi.dock import wild
        import numpy as np
        tops = []
        for n in range(12):
            y, x = np.mgrid[0:40, 0:60].astype(np.float32) * 4
            q = np.clip(1 - ((x - 120 - n * .13) ** 2 + (y - 80) ** 2) / 900, 0, 1)
            field = q * q * (3 - 2 * q)
            box = wild.Contour.path(field, .4, 0, 0, 4).boundingRect()
            tops.append(box.center().x())
        steps = [b - a for a, b in zip(tops, tops[1:])]
        self.assertTrue(all(.02 < s < .30 for s in steps), steps)
        self.assertEqual(wild.Contour.path(np.zeros((9, 9), np.float32), .4, 0, 0, 4).elementCount(), 0)

    def test_wheel_scrolls_page(self):
        """Колесо над ползунком листает страницу, а не меняет настройку."""
        from PySide6.QtGui import QWheelEvent
        from PySide6.QtWidgets import QScrollArea
        from lovi.viewers.stage import Fader
        roll = lambda item: item.wheelEvent(QWheelEvent(QPointF(20, 30), QPointF(20, 30), QPoint(0, 0), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
        inside, free = (Fader("x", 0, 100, 50, str, lambda v: None) for _ in range(2))
        area = QScrollArea()
        area.setWidget(inside)
        roll(inside)
        roll(free)
        self.assertEqual((inside.value(), free.value()), (50, 49))

    def test_nothing_glows_without_mouse(self):
        """Мышь ушла: каждая сцена успокаивается и ни один значок не выделен."""
        from lovi.dock import wild
        for name, made in wild.SCENES.items():
            scene, shots = made(), []
            for near in (False, True, False):
                v = wild.View(600, 180, 48, 12)
                v.keys = list("abcd")
                for n in range(150):
                    for i, key in enumerate(v.keys):
                        v.x[key], v.big[key], v.near[key] = 200 + i * 60, 48, float(near and i == 2)
                    v.hot, v.mouse, v.t, v.dt = float(near), (320, 140) if near else None, 5.0 + n * 0, .016
                    image = QImage(600, 190, QImage.Format_ARGB32_Premultiplied)
                    image.fill(0)
                    p = faces.brush(image)
                    scene.paint(p, v)
                    p.end()
                shots.append(image)
            if name in ("lens", "dots", "fold", "light", "horizon", "neon"):
                self.assertNotEqual(shots[1], shots[0], name)
                far = sum(shots[0].pixelColor(x, y) != shots[2].pixelColor(x, y) for x in range(0, 600, 3) for y in range(0, 190, 3))
                self.assertLess(far, 12, name)

    def test_ink(self):
        """Знак вырезается из плитки: фон уходит, буква остаётся."""
        sheet = faces.signed("", "#5A7BFF", "P")
        mark = faces.ink(sheet)
        solid = lambda image: sum(image.pixelColor(x, y).alpha() > 120 for x in range(0, 192, 6) for y in range(0, 192, 6)) / 1024
        self.assertGreater(solid(sheet), .6)
        self.assertTrue(.05 < solid(mark) < .5)

    def test_hides(self):
        d = self.dock
        d.pin_paths([self.file("a.exe")])
        d.set(on=True, hide=True)
        with mock.patch.object(bar.QCursor, "pos", return_value=QPoint(10, 10)):
            for _ in range(90):
                d.bar.last -= .03
                d.bar.tick()
        self.assertLess(d.bar.row.shown, .02)
        edge = d.bar.mapToGlobal(QPoint(d.bar.width() // 2, d.bar.height() - 1))
        with mock.patch.object(bar.QCursor, "pos", return_value=edge):
            for _ in range(60):
                d.bar.last -= .03
                d.bar.tick()
        self.assertGreater(d.bar.row.shown, .9)

    def test_when_shown(self):
        """Всегда, кроме развёрнутых окон или только на столе. Мышь у края зовёт док, если разрешили."""
        screen = 0, 0, 1920, 1080
        small, big, film, other = (200, 100, 900, 700, False, True), (-8, -8, 1936, 1056, True, True), (0, 0, 1920, 1080, False, False), (1920, 0, 1920, 1080, True, True)
        for front, rows, wanted in (("", [], "desk"), ("desk", [big], "desk"), ("", [small, big], "big"), ("", [small, film], "big"), ("", [big, small], "big"), ("", [film], "full"), ("", [other], "desk"), ("", [other, small], "window")):
            self.assertEqual(win.sight(front, rows, screen), wanted, (front, rows))
        d = self.dock
        d.pin_paths([self.file("a.exe")])
        d.set(on=True)
        b, now = d.bar, ["desk"]

        def lives(at=QPoint(10, 10)):
            with mock.patch.object(win, "look", lambda *_: now[0]), mock.patch.object(bar.QCursor, "pos", return_value=at):
                for _ in range(80):
                    b.last -= .03
                    b.tick()
            return b.row.shown > .5
        table = {"always": (True, True, True), "big": (True, True, False), "desk": (True, False, False)}
        for show, answers in table.items():
            d.set(show=show)
            for now[0], wanted in zip(("desk", "window", "big"), answers):
                self.assertEqual(lives(), wanted, (show, now[0]))
        edge = b.mapToGlobal(QPoint(b.width() // 2, b.height() - 1))
        self.assertTrue(lives(edge))                                             # спрятан, но мышь позвала
        d.set(peek=False)
        self.assertFalse(lives(edge))
        now[0] = None                                                            # открыли «Пуск»: остаётся как было
        self.assertFalse(lives())
        d.set(show="always", peek=True, top=False)
        now[0] = "window"
        self.assertTrue(lives())
        self.assertFalse(b.over)
        lives(edge)
        self.assertTrue(b.over)
        d.set(on=False)

    def test_place(self):
        """Высота над краем, сдвиг вдоль края и панель задач: док стоит где просили и весь на экране."""
        d = self.dock
        d.pin_paths([self.file(n) for n in ("a.exe", "b.exe", "c.exe")])
        d.set(on=True, name=False)
        b, area = d.bar, d.bar.screen_().geometry()

        def slab():
            b.row.settle(b.state, b.length())
            box = b.slabs()[0]
            return box.translated(b.geometry().topLeft())
        for pos in "lbr":
            for rise in (0, 10, 160, 300):
                for along in (0, 50, 100):
                    d.set(pos=pos, rise=rise, along=along)
                    box = slab()
                    gap = {"b": area.bottom() + 1 - box.bottom(), "l": box.left() - area.left(), "r": area.right() + 1 - box.right()}[pos]
                    self.assertAlmostEqual(gap, rise, delta=1.5)
                    self.assertTrue(area.adjusted(-1, -1, 1, 1).contains(box.toAlignedRect()), (pos, rise, along, box))
                    a, z, whole = (box.left() - area.left(), box.right() - area.left(), area.width()) if pos == "b" else (box.top() - area.top(), box.bottom() - area.top(), area.height())
                    if along == 50:
                        self.assertAlmostEqual(a, whole - z, delta=3)
                    else:
                        self.assertLess(a if along == 0 else whole - z, 45)
        d.set(pos="b", rise=10, along=50)
        with mock.patch.object(win, "panel", return_value=48):                   # панель задач на месте: док над ней
            b.clock += 5
            b.slow()
            self.assertAlmostEqual(area.bottom() + 1 - slab().bottom(), 58, delta=1.5)
        d.set(on=False)

    def test_taskbar(self):
        """Панель прячем только со сторожем и всегда возвращаем: выключили, закрыли, прошлый раз упали."""
        calls, dog = [], mock.Mock(poll=mock.Mock(return_value=None))
        with mock.patch.object(win, "WINDOWS", True), mock.patch.object(service.win, "WINDOWS", True), mock.patch.object(keeper, "show", lambda on, was=0: calls.append((on, was))), \
                mock.patch.object(keeper, "state", return_value=2), mock.patch.object(keeper, "post", return_value=dog) as post, mock.patch.object(keeper, "seen", return_value=False), \
                mock.patch.object(service.Dock, "keys"), mock.patch.object(win.Room, "take"), mock.patch.object(win.Room, "give"), mock.patch.object(win, "top"), mock.patch.object(service.Dock, "remember"), \
                mock.patch.object(win, "opened", return_value=[]), mock.patch.object(win, "covered", return_value=False), mock.patch.object(win, "bin_full", return_value=False), \
                mock.patch.object(system, "user", mock.Mock(GetForegroundWindow=lambda: 0), create=True), mock.patch.object(win.Meter, "now", return_value=0.0):
            self.dock.set(on=True, bar=True)
            self.assertEqual((calls, post.call_count), ([(False, 0)], 1))
            self.assertEqual(self.host.settings[service.HIDDEN], 2)
            self.dock.set(size=60)
            self.assertEqual(post.call_count, 1)                            # второй сторож не нужен
            calls.clear()
            self.dock.set(bar=False)
            self.assertEqual(calls, [(True, 2)])
            self.assertNotIn(service.HIDDEN, self.host.settings)
            dog.terminate.assert_called_once()
            calls.clear()
            post.side_effect = OSError("нельзя")
            self.dock.set(bar=True)                                         # сторож не встал: панель не тронута
            self.assertEqual((calls, self.dock.state["bar"]), ([], False))
            self.host.settings[service.HIDDEN] = 2                          # прошлый запуск упал
            self.dock.state["bar"] = False
            self.dock.heal()
            self.assertEqual(calls, [(True, 2)])
            self.dock.set(on=False)


class Icons(unittest.TestCase):
    """Значки чужих программ: окно их не ждёт, сначала то, что видно."""

    def test_scrolled_list(self):
        order = []

        def slow(item):
            order.append(item["id"])
            time.sleep(.03)
            image = faces.blank()
            image.fill(0xFFAA3311)
            return image
        items = [{**shelf.one("app", f"/нет/{n}", f"Программа {n}"), "id": f"m:{n}"} for n in range(300)]
        with mock.patch.object(faces, "picture", slow), mock.patch.object(faces.Album, "file", lambda self, item: None):
            album = faces.Album(True)
            for item in items:                                          # пролистали всё разом
                album.get(item)
            self.assertLessEqual(len(album.queue), album.LINE)
            seen = {i["id"] for i in items[-12:]}
            album.only(seen)
            worst, end = 0.0, time.time() + 5
            while album.waits() and time.time() < end:
                began = time.perf_counter()
                album.work()
                worst = max(worst, time.perf_counter() - began)
                time.sleep(.004)
            self.assertEqual({k for k, mono in album.kept if not mono}, seen)
            self.assertLessEqual(len(order), 13)
            self.assertLess(worst, .02)                                 # шаг в окне короче кадра, хотя один значок делается 30 мс

    def test_one_bad_program(self):
        def bad(item):
            raise OSError("нет доступа")
        with mock.patch.object(faces, "picture", bad), mock.patch.object(faces.Album, "file", lambda self, item: None):
            album = faces.Album(True)
            item = shelf.one("app", "/нет", "Кривая")
            album.get(item)
            end = time.time() + 3
            while album.waits() and time.time() < end:
                album.work()
                time.sleep(.01)
            self.assertIsNotNone(album.get(item))


class Page(unittest.TestCase):
    def test_page(self):
        from lovi.dock.page import DockPage
        shelf.path().unlink(missing_ok=True)
        host = Host()
        box = QWidget(host)
        box.host, box.back = host, lambda: None
        host.resize(1180, 780)
        page = DockPage(box)
        box.resize(1180, 780)
        page.setGeometry(0, 0, 1180, 780)
        host.show()
        box.show()
        page.show()
        folder = tempfile.mkdtemp()
        for name in ("Макет.exe", "Смета.pdf", "Заметки.txt"):
            open(os.path.join(folder, name), "wb").write(b"1")
            page.add([os.path.join(folder, name)])
        for where in ("look", "wild", "move", "act", "mix"):
            (page.looks if where == "wild" else page.tabs).select(where)
            page.turn(where)
            spin(.6)
            if os.environ.get("SHOT"):
                page.grab().save(os.environ["SHOT"] + where + ".png")
            self.assertGreater(page.area.height(), 200)
        page.turn("wild")
        tones = next(t for t in page.body_.findChildren(looks.Tones))
        QTest.mouseClick(tones, Qt.LeftButton, Qt.NoModifier, tones.strip(1).topLeft().toPoint() + QPoint(4, 12))
        self.assertEqual((page.dock.state["lava"], page.dock.state["wild"]), ("#000000", "lava"))      # до чисто чёрного
        grid = page.body_.findChildren(looks.Wilds)[1]
        grid.mouseMoveEvent(QMouseEvent(QMouseEvent.MouseMove, grid.cell(2).center(), grid.cell(2).center(), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        QTest.mouseClick(grid, Qt.LeftButton, Qt.NoModifier, grid.cell(2).center().toPoint())
        self.assertEqual(page.dock.state["wild"], "lens")
        spin(.3)
        page.turn("move")
        self.assertFalse(page.looks.isVisible())
        page.turn("look")                                        # вернулись в «Вид»: снова «Темы», где и были
        self.assertEqual(page.where, "wild")
        page.turn("look")
        self.assertEqual(page.where, "look")
        page.turn("mix")
        item = next(i for i in page.library.rows if i["path"] == "timer")
        page.toggle(item)
        self.assertTrue(page.has(item))
        page.toggle(item)
        self.assertFalse(page.has(item))
        page.find.setText("метроном")
        page.search()
        self.assertEqual([i["name"] for i in page.library.rows], ["Метроном"])
        page.power.setChecked(True)
        self.assertIsNotNone(page.dock.bar)
        page.power.setChecked(False)
        self.assertIsNone(page.dock.bar)
        page.setGeometry(0, 0, *DockPage.least)
        page.retheme()
        spin(.2)
        if os.environ.get("SHOT"):
            page.grab().save(os.environ["SHOT"] + "small.png")
        page.dock.shutdown()
        page.close()


if __name__ == "__main__":
    unittest.main()
