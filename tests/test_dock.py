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
from lovi.dock import bar, faces, keeper, life, looks, row, service, shelf, win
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
        self.assertEqual(win.sight("", [(0, 0, 1366, 768, False, False)], (0, 0, 1367, 768)), "full")      # масштаб 175 %: экран «шире» на точку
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
        for hide in (False, True):                                               # режим главнее мыши у края, прячется док сам или нет
            for show, blocked in (("big", ("big",)), ("desk", ("window", "big"))):
                d.set(show=show, hide=hide)
                for now[0] in ("desk", "window", "big"):
                    lives()
                    self.assertEqual(lives(edge), now[0] not in blocked, (show, hide, now[0]))
        d.set(anyway=True)                                                       # разрешили явно: мышь зовёт и поверх развёрнутого
        now[0] = "big"
        lives()
        self.assertTrue(lives(edge))
        d.set(anyway=False, hide=False)
        lives()
        now[0] = None                                                            # открыли «Пуск»: остаётся как было
        self.assertFalse(lives())
        self.assertNotIn("peek", shelf.tidy({"peek": True}))                    # старая включённая «мышь к краю» режим не перебивает
        self.assertFalse(shelf.tidy({"peek": True})["anyway"])
        d.set(show="always", top=False)
        now[0] = "window"
        self.assertTrue(lives())
        self.assertFalse(b.over)
        lives(edge)
        self.assertTrue(b.over)
        d.set(on=False)

    def ready(self, **state):
        """Док с тремя значками, который двигаем сами: at — мышь на экране, отдаём, насколько он выехал на каждом кадре."""
        d = self.dock
        d.pin_paths([self.file(n) for n in ("a.exe", "b.exe", "c.exe")])
        d.set(on=True, **state)
        b = d.bar
        b.timer.stop()
        b.alive = False
        b.heard.disconnect()                                                     # список окон задаёт сам тест
        app.processEvents()

        def go(at, seconds, step=.016):
            out = []
            with mock.patch.object(bar.QCursor, "pos", return_value=at):
                for _ in range(max(1, round(seconds / step))):
                    b.last = time.monotonic() - step
                    b.tick()
                    out.append(b.row.shown)
            return out
        return d, b, go

    def edge(self, b, x, depth=1):
        """Точка экрана: x от начала ряда, depth вглубь от края."""
        along = round(b.row.start + x)
        return b.mapToGlobal({"t": QPoint(along, depth), "b": QPoint(along, b.height() - depth), "l": QPoint(depth, along), "r": QPoint(b.width() - depth, along)}[b.state["pos"]])

    AWAY = QPoint(400, 400)

    def test_never_trembles(self):
        """Где бы ни стояла мышь, док либо едет в одну сторону, либо стоит. Раньше в стороне от центра он дрожал на полпути."""
        for pos, wild_ in (("t", ""), ("b", ""), ("l", ""), ("r", ""), ("t", "lava")):
            d, b, go = self.ready(hide=True, pos=pos, wild=wild_)
            wide = b.row.end - b.row.start
            go(self.AWAY, 2)
            for x in (-330, -200, -90, -41, -39, 5, wide / 2, wide + 39, wide + 41, wide + 90, wide + 200, wide + 330):
                for depth, step in ((1, .008), (4, .03), (8, .016), (60, .03), (140, .03)):
                    go(self.AWAY, 1.2, .05)
                    self.assertEqual((b.row.shown, b.phase()), (0.0, life.HIDDEN))
                    path = go(self.edge(b, x, depth), 1, step)
                    self.assertTrue(all(q >= p for p, q in zip(path, path[1:])), (pos, x, depth, step))
                    self.assertIn(path[-1], (0.0, 1.0), (pos, x, depth, step))
            d.set(on=False)
            d.state["items"].clear()

    def test_stages(self):
        """Спрятан → появляется → держится → прячется → спрятан; соскользнувшую мышь ждёт, а с полпути возвращается без скачка."""
        d, b, go = self.ready(hide=True)
        go(self.AWAY, 3)
        self.assertEqual(b.phase(), life.HIDDEN)
        spot, seen = self.edge(b, 20), []
        go(spot, .06)                                                            # пролетела мимо
        self.assertEqual(max(go(self.AWAY, .5)), 0.0)
        for at, seconds in ((spot, 1), (self.AWAY, 1.5)):
            for _ in range(round(seconds / .016)):
                go(at, .016)
                if not seen or seen[-1] != b.phase():
                    seen.append(b.phase())
        self.assertEqual(seen, [life.HIDDEN, life.COMING, life.HELD, life.LEAVING, life.HIDDEN])
        go(spot, 1)
        self.assertEqual(min(go(self.AWAY, .25)), 1.0)                           # соскользнула на миг
        go(spot, .1)
        path = go(self.AWAY, .45)
        self.assertTrue(.2 < path[-1] < .97, path[-1])
        path += go(spot, .8)
        self.assertEqual(path[-1], 1.0)
        steps = [q - p for p, q in zip(path, path[1:])]
        self.assertLess(max(abs(q - p) for p, q in zip(steps, steps[1:])), .08)  # скорость меняется плавно и на развороте

    def test_end_of_the_way(self):
        """Пока док едет, кадры идут часто до самого конца. Раньше последняя четверть пути шла по 14 кадров в секунду."""
        for shown in (False, True):
            line = row.Row()
            line.put(["a", "b"])
            line.settle(shelf.usual(), 1600, not shown)
            while line.step(1 / 120, shelf.usual(), 1600, None, shown):
                pass
            self.assertEqual(line.shown, float(shown))

    def test_busy_holds(self):
        """Меню, миниатюры и перенос держат док, даже если мышь далеко; кончились — он уходит."""
        d, b, go = self.ready(hide=True)
        go(self.edge(b, 20), 1)
        b.menu_ = mock.Mock()
        self.assertEqual(min(go(self.AWAY, 2)), 1.0)
        b.menu_ = None
        self.assertEqual(go(self.AWAY, 2)[-1], 0.0)

    def test_fan_goes_away(self):
        """Веер загрузок открыли и забыли: он закрывается сам и отпускает док."""
        d, b, go = self.ready(hide=True)
        go(self.edge(b, 20), 1)
        b.press("@down")
        self.assertTrue(b.fan.isVisible())
        go(self.edge(b, 20), 2)
        self.assertTrue(b.fan.isVisible())                                       # мышь у дока: не торопим
        go(QPoint(5, 5), 1.4)
        spin(.4)
        self.assertFalse(b.fan.isVisible())
        self.assertEqual(go(QPoint(5, 5), 2)[-1], 0.0)

    def test_blink_of_windows(self):
        """Окно мелькнуло развёрнутым на один взгляд — док не дёргается. Развернулось всерьёз — прячется, фильм убирает его даже из-под мыши."""
        d, b, go = self.ready(show="big")
        now = ["desk"]
        with mock.patch.object(win, "look", lambda *_: now[0]):
            go(self.AWAY, 1)
            now[0] = "big"
            path = go(self.AWAY, .26)
            now[0] = "desk"
            self.assertEqual(min(path + go(self.AWAY, 1)), 1.0)
            on = self.edge(b, 20, 40)
            go(on, .5)
            now[0] = "big"
            self.assertEqual(min(go(on, 2)), 1.0)                                # окно развернулось, а мышь на доке: ждёт, пока уйдёт
            self.assertEqual(go(self.AWAY, 2)[-1], 0.0)
            self.assertEqual(go(self.edge(b, 20), 2)[-1], 0.0)                   # спрятан режимом: мышь у края его не зовёт
            now[0] = "desk"
            go(self.edge(b, 20), 1)
            now[0] = "full"
            self.assertEqual(go(self.edge(b, 20), 2)[-1], 0.0)
            now[0] = "desk"
            self.assertEqual(go(self.AWAY, 2)[-1], 1.0)

    def test_start_without_flash(self):
        """LOVI запустилась под развёрнутым окном: док не выскакивает на миг. А когда его включил человек, показывается."""
        d = self.dock
        d.state.update(on=True, show="big")
        with mock.patch.object(win, "look", lambda *_: "big"):
            d.refresh(False)
            self.assertEqual((d.bar.shown, d.bar.row.shown), (False, 0.0))
            d.set(on=False)
            d.set(on=True)
            self.assertTrue(d.bar.shown)

    def test_under_windows(self):
        """Док живёт под окнами: мышь у края поднимает его один раз, а не каждый кадр."""
        d, b, go = self.ready(top=False)
        ranks = []
        # настоящее окно впереди на сборке Windows не мешает: смена окна сама по себе заново ставит док на место
        with mock.patch.object(win, "WINDOWS", False), mock.patch.object(win, "top", lambda _: ranks.append("top")), mock.patch.object(win, "low", lambda _: ranks.append("low")):
            for x in (20, -100):
                go(self.edge(b, x), 1.5)
                go(self.AWAY, 1.5)
        self.assertEqual(ranks, ["top", "low"] * 2)

    def test_previews_do_not_blink(self):
        """Мышь соскользнула со значка и вернулась: миниатюры остались."""
        d, b, go = self.ready()
        key = d.state["items"][0]["id"]
        b.run = {key: [(1, "Чат")]}
        on = self.edge(b, b.row.size / 2, 40)
        go(on, 1)
        self.assertEqual(b.preview.key, key)
        with mock.patch.object(b.preview, "shut") as shut:
            go(self.AWAY, .05)
            self.assertTrue(b.preview.away.isActive())
            go(on, .05)
            spin(.3)
            shut.assert_not_called()

    def test_look(self):
        """Что впереди, а что на экране: свернули окно с панели задач, открыли «Пуск», щёлкнули по столу соседнего экрана."""
        screen, front, name, open_ = (0, 0, 1920, 1080), [0], [""], {}
        # окно → (место, развёрнуто, стиль, свёрнуто)
        frame, thick = 0x00C00000, 0x00040000
        user = mock.Mock(GetForegroundWindow=lambda: front[0], IsWindow=lambda w: w in open_, IsWindowVisible=lambda w: True, IsIconic=lambda w: open_[w][3], IsZoomed=lambda w: open_[w][1],
                         GetWindowLongW=lambda w, what: open_[w][2] if what == -16 and w in open_ else 0, GetClassNameW=lambda w, buffer, size: setattr(buffer, "value", name[0]))
        seen = []
        with mock.patch.object(win, "WINDOWS", True), mock.patch.object(system, "user", user, create=True), mock.patch.object(system, "rect", lambda w: open_[w][0], create=True), \
                mock.patch.object(system, "owner", lambda w: "app", create=True), mock.patch.object(win, "facing", lambda *_: seen), mock.patch.object(win, "wide_own", lambda: []):
            small, big = ((200, 100, 900, 700), False, frame, False), ((-8, -8, 1936, 1096), True, frame, False)
            open_.update({1: small, 2: big})
            front[0] = 1
            self.assertEqual(win.look(screen, [1, 2], "desk"), "big")
            open_[2] = (*big[:3], True)                                          # свернули щелчком по панели задач: впереди осталась она
            front[0], name[0] = 9, "Shell_TrayWnd"
            self.assertEqual(win.look(screen, [1, 2], "big"), "window")
            open_[1] = (*small[:3], True)
            self.assertEqual(win.look(screen, [1, 2], "window"), "desk")
            open_[2] = big
            self.assertEqual(win.look(screen, [2], "big"), "big")                # «Пуск» поверх развёрнутого окна
            self.assertEqual(win.look(screen, [2], "desk"), "desk")              # «показать стол»: окно есть, но его не видно
            name[0] = "Progman"
            self.assertEqual(win.look(screen, [2], "big"), "desk")
            seen.append(2)                                                       # щёлкнули по столу другого экрана, а здесь окно
            self.assertEqual(win.look(screen, [2], "desk"), "big")
            film = 99003                                                         # номер, которого нет у наших окон
            front[0], name[0] = film, "App"
            open_[film] = ((0, 0, 1920, 1080), False, 0, False)
            self.assertEqual((win.look(screen, [film], "desk"), win.covered(screen)), ("full", True))       # фильм
            open_[film] = ((0, 0, 1920, 1080), True, thick, False)
            self.assertEqual((win.look(screen, [film], "desk"), win.covered(screen)), ("big", False))       # просто развёрнутое без рамки, панель задач убрана

    def test_new_resolution(self):
        """Сменили разрешение: док переезжает к новому краю сам."""
        d, b, go = self.ready()
        b.setGeometry(5, 5, 300, 200)
        b.desk_ = None
        go(self.AWAY, .5)
        self.assertEqual(b.geometry().bottom(), b.screen_().geometry().bottom())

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
            b.real += 5
            b.slow()
            gaps = []
            for _ in range(60):                                                  # доезжает плавно, а не прыжком
                b.last -= .016
                b.tick()
                gaps.append(area.bottom() + 1 - slab().bottom())
            self.assertAlmostEqual(gaps[-1], 58, delta=1.5)
            self.assertLess(max(abs(q - p) for p, q in zip(gaps, gaps[1:])), 14)
        d.set(on=False)

    def test_taskbar(self):
        """Панель прячем только со сторожем и всегда возвращаем: выключили, закрыли, прошлый раз упали."""
        calls, dog = [], mock.Mock(poll=mock.Mock(return_value=None))
        with mock.patch.object(win, "WINDOWS", True), mock.patch.object(service.win, "WINDOWS", True), mock.patch.object(keeper, "show", lambda on, was=0: calls.append((on, was))), \
                mock.patch.object(keeper, "state", return_value=2), mock.patch.object(keeper, "post", return_value=dog) as post, mock.patch.object(keeper, "seen", return_value=False), \
                mock.patch.object(service.Dock, "keys"), mock.patch.object(win.Room, "take"), mock.patch.object(win.Room, "give"), mock.patch.object(win, "top"), mock.patch.object(service.Dock, "remember"), \
                mock.patch.object(win, "opened", return_value=[]), mock.patch.object(win, "covered", return_value=False), mock.patch.object(win, "bin_full", return_value=False), \
                mock.patch.object(win, "look", return_value="desk"), mock.patch.object(win, "pressed", return_value=False), mock.patch.object(win, "hauling", return_value=False), mock.patch.object(win, "buried", return_value=False), \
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
        self.assertEqual(page.dock.state["wild"], grid.names[2])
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
