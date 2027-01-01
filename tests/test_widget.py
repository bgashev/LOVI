"""Widget: сетка, стол, размеры, готовые виджеты, свой код и задание для ИИ."""
import os
import tempfile
import time
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen", QTWEBENGINE_DISABLE_SANDBOX="1")
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QMouseEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from lovi import widgets
from lovi import mirror
from lovi.widget import ask, desk, kinds, page, shelf, steps

widgets._still = False           # на серверах анимации выключены

app = QApplication.instance() or QApplication([])


def spin(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.processEvents()
        time.sleep(.005)


class Host(QWidget):
    def __init__(self):
        super().__init__()
        self.settings, self.hotkey, self.devices, self.woken = {}, None, None, 0

    def wake(self):
        self.woken += 1


class Grid(unittest.TestCase):
    def test_sizes_lie_on_grid(self):
        for w, h in shelf.SIZES.values():
            self.assertEqual(((w + shelf.GAP) % shelf.CELL, (h + shelf.GAP) % shelf.CELL), (0, 0))

    def test_spots(self):
        one, two = dict(shelf.new("clock", "S"), x=10, y=0), shelf.new("ai", "T")
        self.assertFalse(shelf.free([one], two, 3, 0, "T", (12, 8)))
        self.assertTrue(shelf.free([one], two, 2, 0, "T", (12, 8)))
        self.assertEqual(shelf.spot([one], two, "T", (12, 8)), (4, 2))
        self.assertIsNone(shelf.spot([one], two, "X", (6, 8)))

    def test_any_shape(self):
        for name, size in shelf.SIZES.items():
            self.assertEqual((shelf.points(name), shelf.preset(shelf.cells(name)), shelf.plan(shelf.SIZES, *size)), (size, name, (name, 1.0)))
        for one in kinds.KINDS.values():                                 # любой можно хотя бы раз растянуть
            self.assertGreater(len(shelf.shapes(one.sizes)), len(one.sizes), one.key)

    def test_old_grid_moves_to_the_finer_one(self):
        """Сетка стала вдвое мельче: виджеты остаются на тех же точках экрана."""
        path = shelf.store.data_dir() / shelf.FILE
        path.write_text('{"all": [{"id": "a", "k": "clock", "s": "M", "x": 1, "y": 1}, {"id": "b", "k": "mic", "s": "S", "x": 0, "y": 0, "w": 3, "h": 99}]}', encoding="utf-8")
        area = QApplication.primaryScreen().availableGeometry()
        right = area.right() + 1 - shelf.EDGE - (shelf.room(area.width(), area.height(), 170)[0] * 170 - shelf.GAP)
        d = desk.Desk(Host())
        self.assertEqual([t.pos() for t in d.tiles.values()], [QPoint(right + 170, area.top() + shelf.EDGE + 170), QPoint(right, area.top() + shelf.EDGE)])
        d.shutdown()
        again = shelf.load()
        self.assertEqual((again["cell"], "w" in again["all"][1]), (shelf.CELL, False))
        d = desk.Desk(Host())
        self.assertEqual([one["x"] for one in d.state["all"]], [one["x"] for one in again["all"]])          # второй раз не двигаем
        d.shutdown()
        path.unlink()

    def test_broken_file(self):
        path = shelf.store.data_dir() / shelf.FILE
        for body in ("{", "[]", '{"all": 5, "mine": [1], "look": 3}', '{"all": [{"id": 1}], "look": "card"}'):
            path.write_text(body, encoding="utf-8")
            self.assertEqual(shelf.load()["all"], [])
        path.unlink()


class Ready(unittest.TestCase):
    def draw(self, one, size, look, style):
        w, h = shelf.SIZES[size]
        image = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        one.paint(p, QRectF(0, 0, w, h), size, kinds.Look(look, one.hero, style))
        p.end()
        box = QRectF(0, 0, w, h)
        for key, spot in one.spots.items():
            self.assertTrue(box.contains(spot), (style, one.key, size, key))
        for _, spot, _, _ in one.fields(box, size, style):
            self.assertTrue(box.contains(spot), (style, one.key, size))
        return image

    def test_every_kind_draws_in_every_size_look_and_style(self):
        host = Host()
        for style in dict(shelf.STYLES):
            for kind in kinds.KINDS.values():
                for size in kind.sizes:
                    for look in dict(shelf.LOOKS):
                        for demo in (True, False):
                            one = kind(host, {}, demo)
                            one.look_up()
                            still = self.draw(one, size, look, style)
                            one.phase = 1.3
                            self.draw(one, size, look, style)
                            self.assertFalse(still.isNull())

    def test_every_state_draws(self):
        """Пусто, много, неизвестно сколько, выключено: рисунок есть для каждого случая."""
        host = Host()
        long = "Очень длинное название, которое никуда не влезет"
        for style in dict(shelf.STYLES):
            for size in ("M", "L"):
                for rows in ([], [(long, None)], [(long, 0.0), ("б", 1.0)], [(long, .5)] * 9):
                    one = kinds.Jobs(host, {})
                    one.rows = rows
                    self.draw(one, size, "black", style)
            for size in ("M", "T"):
                for rows in ([], [(long, "Спит", False, True, None)], [(long, "Занят, 100%", True, False, 1.0)] * 5):
                    one = kinds.Computers(host, {})
                    one.rows = rows
                    self.draw(one, size, "glass", style)
            for off in (None, True, False):
                one = kinds.Mic(host, {})
                one.off = off
                self.draw(one, "S", "black", style)
            for size in ("S", "M"):
                for n in range(6):
                    one = kinds.Scene(host, {"n": 3})
                    one.plans = lambda n=n: [{"id": str(i), "name": long, "steps": [{"do": "sites"}, {"do": "нет такого"}]} for i in range(n)]
                    self.draw(one, size, "black", style)
                one = kinds.Disk(host, {})
                one.free, one.total, one.share = 12345.0, 24000.0, .999
                one.look_up = lambda: None
                self.draw(one, size, "black", style)

    def test_timer(self):
        from lovi.timer import engine
        one = kinds.Off(Host(), {})
        one.act("60")
        clock = engine._shared
        self.assertTrue(clock.running)
        one.act("more")
        self.assertAlmostEqual(clock.left() / 60, 75, delta=.2)
        one.act("stop")
        self.assertFalse(clock.running)

    def test_link(self):
        one = kinds.Link(Host(), {})
        self.assertFalse(one.entered("link", "привет"))
        self.assertEqual(one.line(""), "Это не ссылка")


class Desktop(unittest.TestCase):
    def setUp(self):
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        self.desk = desk.Desk(Host())

    def tearDown(self):
        self.desk.shutdown()

    def test_widgets_give_way_to_fullscreen_game(self):
        d = self.desk
        d.add("clock", "S")
        tile = next(iter(d.tiles.values()))
        spin(.3)
        d.give_way(lambda screen: True)
        self.assertFalse(tile.isVisible())
        d.give_way(lambda screen: False)
        self.assertTrue(tile.isVisible())
        d.give_way(lambda screen: True)
        d.turn(False)                       # выключил виджеты во время игры: сами не вылезут
        d.give_way(lambda screen: False)
        self.assertFalse(tile.isVisible())

    def test_add_move_resize_remove(self):
        d = self.desk
        self.assertEqual(d.add("clock", "S"), "")
        self.assertEqual(d.add("note", "M"), "")
        clock, note = d.tiles.values()
        self.assertFalse(clock.geometry().intersects(note.geometry()))
        note.grab_it(QPoint(0, 0))
        note.move(clock.pos() + QPoint(9, 7))                   # бросили прямо на часы
        d.settle(note)
        spin(6, lambda: note.pos() == d.corner(note.one))       # доехал
        self.assertFalse(clock.geometry().intersects(note.geometry()))
        self.assertTrue(d.resize(note, "L"))
        self.assertEqual((note.width(), note.height()), (330, 330))
        self.assertFalse(clock.geometry().intersects(note.geometry()))
        note.inputs["note"].setPlainText("Визитки до пятницы")
        spin(.8)
        again = shelf.load()["all"]
        self.assertEqual(again[1]["data"]["text"], "Визитки до пятницы")
        d.remove(note)
        self.assertEqual(len(shelf.load()["all"]), 1)
        d.back()
        self.assertEqual(len(d.tiles), 2)

    def test_grid_shows_where_it_lands(self):
        from unittest import mock
        from lovi.widget import field
        d = self.desk
        d.add("clock", "S")
        d.add("note", "M")
        clock, note = d.tiles.values()
        self.assertIsNone(d.field)                              # пока ничего не несут, сетки нет вовсе
        for calm in (False, True):
            with mock.patch.object(field, "reduced_motion", lambda calm=calm: calm):
                note.grab_it(QPoint(0, 0))
                note.move(clock.pos() + QPoint(30, 40))
                d.carry(note)
                grid = d.field
                spin(.5)
                self.assertTrue(grid.isVisible() and grid.testAttribute(Qt.WA_TranslucentBackground))
                self.assertTrue(grid.windowFlags() & Qt.WindowTransparentForInput)
                goal = grid.goal.translated(QPointF(grid.pos())).toRect()
                self.assertFalse(goal.intersects(clock.geometry()))       # на занятое место не зовёт
                self.assertEqual(grid.slot, grid.goal)
                self.assertTrue(3 < len([1 for dot in grid.dots() if dot[4]]) < 160)          # только рядом, не весь стол
                shot = QImage(grid.size(), QImage.Format_ARGB32_Premultiplied)
                shot.fill(0)
                grid.render(shot)
                d.settle(note)
                spin(1.0)
                self.assertEqual(note.geometry(), goal)                   # встал ровно туда, куда показывали
                self.assertFalse(grid.isVisible() or grid.timer.isActive())
                self.assertIs(d.field, grid)

    def test_pull_by_the_edge(self):
        """Тянем за угол: край идёт за мышью, виджет садится на сетку, соседа не задевает, размер помнит."""
        d = self.desk
        d.add("clock", "S")
        tile = next(iter(d.tiles.values()))
        spin(.4)
        rim = next(r for r in tile.rims if r.edges == "lb")
        old, at = tile.geometry(), QPointF(tile.geometry().bottomLeft())
        d.pull(tile, "lb", at)
        d.pulled(tile, at + QPointF(-2, 2))
        self.assertIsNone(d.effect)                                       # дрогнула рука: ещё не тянем
        for n in range(1, 11):
            d.pulled(tile, at + QPointF(-16 * n, 1.4 * n))
            spin(.02)
        show = d.effect
        self.assertTrue(show.isVisible() and d.field.isVisible() and tile.windowOpacity() < .01)
        self.assertAlmostEqual(show.box().left() + show.x(), old.left() - 160, delta=2)
        self.assertEqual((tile.width(), tile.height(), tile.geometry().right()), (330, 160, old.right()))       # правый край на месте
        if os.environ.get("SHOT"):
            show.grab().save(os.environ["SHOT"] + "pull.png")
        d.let_go(tile)
        spin(3, lambda: d.effect is None)
        self.assertEqual((d.effect, tile.windowOpacity(), tile.preset(), tile.pos()), (None, 1.0, "M", d.corner(tile.one)))
        d.pull(tile, "r", QPointF(0, 0))                                   # вправо некуда: край экрана
        d.pulled(tile, QPointF(400, 0))
        d.let_go(tile)
        spin(3, lambda: d.effect is None)
        self.assertEqual(tile.preset(), "M")
        d.pull(tile, "lb", QPointF(0, 0))
        d.pulled(tile, QPointF(-150, 80))
        d.let_go(tile)
        spin(3, lambda: d.effect is None)
        self.assertEqual((tile.preset(), tile.inside()[0], tile.width() / tile.k), ("", "M", tile.inside()[1].width()))
        self.assertGreater(tile.k, 1.3)
        kept = shelf.load()["all"][0]
        self.assertEqual((kept["w"], kept["h"]), (tile.one["w"], tile.one["h"]))
        d.add("mic", "S")
        d.pull(tile, "l", QPointF(0, 0))
        for n in range(0, -900, -60):
            d.pulled(tile, QPointF(n, 0))
            boxes = [t.geometry() for t in d.tiles.values()]
            self.assertFalse(boxes[0].intersects(boxes[1]))
        d.let_go(tile)
        self.assertIsNotNone(rim)

    def test_lost_release_and_corners(self):
        """Отпускание кнопки потерялось: виджет всё равно садится. Углы подложки круглятся вместе с виджетом."""
        from lovi.pet import things
        d = self.desk
        d.add("note", "M")
        tile = next(iter(d.tiles.values()))
        spin(.4)
        d.pull(tile, "lb", QPointF(0, 0))
        d.pulled(tile, QPointF(-200, 100))
        show = d.effect
        self.assertTrue(show.held)
        held = [True]
        with mock.patch.object(things, "WINDOWS", True), mock.patch.object(things, "pressed", lambda: held[0]):
            spin(.2)
            held[0] = False                                    # отпустили, а события не пришло
            spin(3, lambda: d.effect is None)
        self.assertEqual((d.effect, d.pulling, tile.windowOpacity()), (None, None, 1.0))
        self.assertAlmostEqual(tile.corner_of(QRectF(tile.rect())), desk.ROUND * tile.k)

    def test_hidden_plate_leaves_no_rim(self):
        """Под «Картиной» подложка не просвечивает: краска по краю не темнее самого рисунка."""
        look = kinds.Look("card", style="scene", tones=dict(desk.THEMES["dark"]))
        image = QImage(416, 204, QImage.Format_RGB32)
        image.fill(Qt.white)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(1.25, 1.25)
        desk.plate(p, QRectF(0, 0, 330, 160), look, hidden=True)
        kinds.Note(None, {"text": ""}).paint(p, QRectF(0, 0, 330, 160), "M", look)
        p.end()
        self.assertGreater(min(image.pixelColor(x, y).lightness() for x in range(38) for y in range(38)), 205)

    def test_size_list(self):
        d = self.desk
        d.add("clock", "S")
        tile = next(iter(d.tiles.values()))
        spin(.4)
        hands = tile.handles
        hands.appear(True)
        at = hands.cells()["size"].center()
        hands.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, at, at, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        spin(.5)
        self.assertTrue(hands.list.isVisible() and hands.list.rows == ["S", "M"] and hands.list.can["M"])
        self.assertTrue(tile.screen().availableGeometry().contains(hands.list.geometry()))
        at = QPointF(60, hands.list.PAD + hands.list.ROW * 1.5)
        hands.list.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, at, at, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        spin(.3)
        if os.environ.get("SHOT"):
            hands.list.grab().save(os.environ["SHOT"] + "list.png")
        QTest.mouseClick(hands.list, Qt.LeftButton, pos=at.toPoint())
        self.assertIsNotNone(d.effect)                                     # перетекает, а не прыгает
        wide = set()
        while d.effect is not None:
            wide.add(round(d.effect.box().width()))
            spin(.01)
        self.assertGreater(len([w for w in wide if 165 < w < 325]), 3)     # шаг кадра ограничен 50 мс: и на занятой машине промежуточные размеры видны
        self.assertEqual((tile.preset(), tile.width(), hands.list.isVisible()), ("M", 330, False))

    def test_full_desk_says_so(self):
        while not (line := self.desk.add("drop", "L")):
            pass
        self.assertIn("нет места", line)
        boxes = [t.geometry() for t in self.desk.tiles.values()]
        self.assertFalse(any(a.intersects(b) for n, a in enumerate(boxes) for b in boxes[n + 1:]))

    def test_removed_tile_melts(self):
        """Со стола виджет уходит дымком: окно с дымом не ловит мышь и само себя убирает."""
        from lovi import haze
        shot = QImage(300, 200, QImage.Format_ARGB32_Premultiplied)
        shot.fill(0xff336699)
        cloud = haze.Cloud(shot, 1.0)
        whole = cloud.frame(0.0)
        self.assertEqual(whole.pixel(haze.SIDE + 150, haze.UP + 100), 0xff336699)        # в первый миг это та же картинка
        middle = cloud.frame(haze.SPAN)
        self.assertEqual(middle.pixel(haze.SIDE + 150, haze.UP + 199) >> 24, 0)          # низ уже растаял
        self.assertIsNone(cloud.frame(cloud.long))
        d = self.desk
        d.add("clock", "S")
        tile = next(iter(d.tiles.values()))
        spin(.3)
        place = tile.geometry()
        with mock.patch.object(haze, "reduced_motion", lambda: False):
            d.remove(tile)
        self.assertFalse(d.tiles)
        smoke = d.dust
        self.assertTrue(smoke.isVisible() and smoke.windowFlags() & Qt.WindowTransparentForInput)
        self.assertTrue(smoke.geometry().contains(place))
        spin(3.0)
        self.assertIsNone(d.dust)

    def test_remove_one_by_one(self):
        from lovi import haze
        d = self.desk
        for _ in range(3):
            d.add("clock", "S")
        first, second, third = list(d.tiles.values())
        spin(.3)
        with mock.patch.object(haze, "reduced_motion", lambda: False):
            d.remove(first)
            smoke = d.dust
            d.remove(second)
            d.remove(third)
            d.remove(third)                                     # двойной щелчок не в счёт
            self.assertIs(d.dust, smoke)                        # прежний дымок не оборвали
            self.assertEqual(d.leaving, [second, third])
            self.assertEqual(shelf.load()["all"], [])           # записано сразу, не дожидаясь очереди
            d.back()                                            # вернули тот, что ещё ждёт
            self.assertEqual(d.leaving, [second])
            self.assertTrue(third.isEnabled())
            spin(8.0, lambda: d.dust is None and not d.leaving)
        self.assertEqual(list(d.tiles.values()), [third])

    def test_hide_and_show(self):
        self.desk.add("clock", "M")
        self.desk.turn(False)
        self.assertEqual((len(self.desk.tiles), len(self.desk.state["all"])), (0, 1))
        self.desk.turn(True)
        self.assertEqual(len(self.desk.tiles), 1)

    def test_press_a_button(self):
        self.desk.add("drop", "L")
        tile = next(iter(self.desk.tiles.values()))
        tile.grab()
        QTest.mouseClick(tile, Qt.LeftButton, pos=tile.kind.spots["phone"].center().toPoint())
        self.assertEqual(tile.one["data"]["way"], "phone")


class Tone(unittest.TestCase):
    def test_own_theme(self):
        """Тема виджетов не зависит от темы программы и переживает перезапуск."""
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        d = desk.Desk(Host())
        was = d.tones()
        self.assertEqual(d.state["tone"], "lovi")
        for tone, dark in (("light", False), ("dark", True)):
            d.restyle(tone=tone)
            self.assertEqual(kinds.Look("card", tones=d.tones()).dark, dark)
            self.assertEqual(shelf.load()["tone"], tone)
        d.restyle(tone="system")
        self.assertIn("ac", d.tones())
        d.restyle(tone="lovi")
        self.assertEqual(d.tones(), was)
        d.shutdown()


class Own(unittest.TestCase):
    TIMER = ("<!DOCTYPE html><html><head><title>Таймер</title><style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100vh;overflow:hidden}body{padding:18px;display:flex;"
             "flex-direction:column;justify-content:space-between;font:600 12px sans-serif;color:#fff}.m{display:flex;justify-content:space-between}#n{font-size:44px;line-height:1}button{width:40px;height:40px}"
             "</style></head><body><div>ФОКУС</div><div class=m><div id=n>25:00</div><div><button>1</button><button>2</button></div></div><div>Готов к запуску</div></body></html>")

    def test_big_sizes_are_filled(self):
        """Виджет с твёрдыми пикселями: в больших плитках растёт, а не тонет в пустоте; продуманный автором не трогаем."""
        from lovi.widget import web
        got = []
        ruler = web.Measure()
        ruler.done.connect(got.append)
        for _ in range(3):                      # на перегруженной машине браузер порой не успевает за отведённые 3,6 с
            got.clear()
            ruler.take(self.TIMER)
            spin(20, lambda: got)
            if got[0] and got[0]["zoom"]:
                break
        self.assertGreaterEqual(got[0]["zoom"]["X"], 1.7)
        self.assertGreater(got[0]["zoom"]["L"], 1.1)
        w, h, x, y, k = web.place(got[0], "X")
        self.assertEqual((round(w * k), round(h * k), x, y), (670, 330, 0, 0))
        self.assertEqual(web.place(got[0], "M")[4], 1.0)
        ruler.take(self.TIMER.replace("font-size:44px", "font-size:clamp(30px,14vw,120px)"))
        spin(20, lambda: len(got) > 1)
        self.assertEqual(got[1]["zoom"], {})
        ruler.deleteLater()

    def test_cut_text_is_eased_and_reported(self):
        from lovi.widget import web
        page_ = ("<!DOCTYPE html><style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100vh;overflow:hidden;font:700 15px sans-serif}.r{display:flex;gap:8px;width:46vw}"
                 ".r span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}</style><div class=r><span>Павлодар</span><span DROP>переменная облачность</span></div></html>")
        got = []
        ruler = web.Measure()
        ruler.done.connect(got.append)
        ruler.take(page_.replace("DROP", 'data-drop="2"'))
        spin(20, lambda: got)
        self.assertNotIn("M", got[0].get("cut", {}))                     # второстепенное уступило место
        self.assertIn("«переменная облачность»", ask.troubles({"M": ["переменная облачность"]}))
        self.assertTrue(ask.ours(ask.tweak("<b>1</b>", ask.troubles({"M": ["а"]}), "M")))
        ruler.deleteLater()

    def test_entrance_slide_is_not_measured(self):
        """Виджет выезжает снизу при появлении: это не повод считать, что он не влезает."""
        from lovi.widget import web
        got = []
        ruler = web.Measure()
        ruler.done.connect(got.append)
        ruler.take("<!DOCTYPE html><style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100vh;overflow:hidden}"
                   ".s{height:100%;animation:in 2s both}@keyframes in{from{transform:translateY(5px)}}</style><body><div class=s>12°</div></body></html>")
        spin(20, lambda: got)
        self.assertEqual(got[0]["ad"], ["S", "M", "L", "T", "X"])
        ruler.deleteLater()

    def test_answer_is_seen_in_clipboard(self):
        chats = mock.patch.object(steps.QDesktopServices, "openUrl")  # настоящий браузер в проверке не открываем
        chats.start()
        self.addCleanup(chats.stop)
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        host = Host()
        box = QWidget(host)
        box.host, box.back = host, lambda: None
        host.resize(1180, 780)
        one = page.WidgetPage(box)
        one.setGeometry(0, 0, 1180, 780)
        host.show()
        one.turn("own")
        shop = one.shop
        one.grab()                                                     # раскладка без показа на экране
        for words, good in (("", False), ("таймер", False), ("  а б ", False), ("таймер помодоро", True)):
            shop.idea.setText(words)
            self.assertEqual(shop.make.isEnabled(), good, words)
        host.activateWindow()
        if os.environ.get("SHOT"):
            one.grab().save(os.environ["SHOT"] + "start.png")
        one.grab()                                                     # раскладка без показа на экране
        self.assertTrue(shop.idea.geometry().adjusted(2, 2, -2, -2).contains(shop.muse.geometry()), (shop.idea.geometry(), shop.muse.geometry()))
        shop.idea.setFocus()
        shop.idea.setText("")
        shop.idea.insertPlainText("сколько дней до моря")             # QTest кириллицу набирать не умеет
        QTest.keyClick(shop.idea, Qt.Key_Return)                       # Enter — это кнопка, а не новая строка
        self.assertEqual(shop.idea.text(), "сколько дней до моря")
        self.assertTrue(ask.ours(QApplication.clipboard().text()))
        shop.idea.insertPlainText("")
        shop.idea.stamp -= .02
        shop.idea.step()
        self.assertIsNotNone(shop.idea.spot)                           # курсор свой и едет сам
        if os.environ.get("SHOT"):
            one.grab().save(os.environ["SHOT"] + "type.png")
        shop.copy_task()
        self.assertFalse(shop.fresh)                                   # своё задание за ответ не принимаем
        shot = os.environ.get("SHOT")
        if shot:
            spin(.6)
            one.grab().save(shot + "a.png")
        QApplication.clipboard().setText("Вот:\n```html\n" + self.TIMER + "\n```")
        spin(.6)
        self.assertTrue(shop.fresh and shop.paste.main)
        if shot:
            one.grab().save(shot + "b.png")
        shop.paste_code()
        spin(15, lambda: shop.found is not None)
        spin(1.2)
        self.assertEqual(shop.title(), "Таймер")
        self.assertEqual((shop.code.isHidden(), shop.wish.isHidden(), shop.raw, bool(shop.ready_code)), (True, False, False, True))
        shop.size_row.pick("X")
        shop.show_it()
        shop.sync()
        spin(1)
        self.assertGreater(shop.stage.now[8], shop.stage.zoom() * 1.5)
        if shot:
            one.grab().save(shot + "c.png")
        for size in ((960, 660), (1500, 900)):
            one.setGeometry(0, 0, *size)
            spin(.2)
            boxes = [w.geometry() for w in (shop.idea, shop.make, shop.wish, shop.mend) if not w.isHidden()]
            self.assertFalse(any(a.intersects(b) for n, a in enumerate(boxes) for b in boxes[n + 1:]))
            if shot:
                one.grab().save(shot + f"{size[0]}.png")
        one.setGeometry(0, 0, 1180, 780)
        box.resize(1180, 780)
        box.show()
        one.show()
        spin(.4)
        shop.copy_shot()                                               # снимок для ИИ: все пять размеров на одном листе, и размер возвращается
        home = shop.size
        shop.copy_shot()                                               # второй щелчок ничего не ломает
        spin(12, lambda: shop.shooting is None)
        sheet = QApplication.clipboard().image()
        self.assertEqual((sheet.width(), shop.size, shop.stage.size_, shop.waiting), (1500, home, home, True))
        self.assertGreater(sheet.height(), 1200)
        self.assertTrue(all(mirror.room(line) for line in ask.LOOKS))
        if shot:
            sheet.save(shot + "sheet.png")
            one.grab().save(shot + "c2.png")
        QApplication.clipboard().setText(self.TIMER.replace("Таймер", "Таймер два") + " " * 3)
        spin(4, lambda: "Таймер два" in shop.ready_code)                # исправленный ответ подхватился сам
        self.assertIn("Таймер два", shop.ready_code)
        shop.start_over()
        spin(.8)
        self.assertFalse(shop.code.isHidden() or shop.ready_code)

    def test_answer_of_ai_is_cleaned(self):
        code = "<!DOCTYPE html><html><b>7</b></html>"
        for words in (code, f"Вот виджет:\n```html\n{code}\n```\nГотово!", f"```\n{code}\n```", f"Держи {code} и пояснение"):
            self.assertEqual(page.Shop.tidy(words), code)
        self.assertEqual(page.Shop.tidy("<style>b{}</style><b>7</b>"), "<style>b{}</style><b>7</b>")
        self.assertEqual(page.Shop.tidy("Вот виджет:\n\n<div>7</div>"), "<div>7</div>")            # без обёртки и <!DOCTYPE>
        self.assertEqual(page.Shop.tidy("<div class=“a”>Пьёт “чай”</div>"), '<div class="a">Пьёт “чай”</div>')

    def test_task(self):
        words = ask.words("погода", "T", "black", False)
        for part in ("погода", "670×160", "638×128", "no libraries", "solid white", "CONCEPT FIRST", "MOTION", "BEFORE YOU ANSWER"):
            self.assertIn(part, words)
        fit = (330, 160)
        for made in (words, ask.remake("<b>1</b>", "M", fit), ask.tweak("<b>1</b>", "живее", "M"), ask.real("<b>1</b>", "погода", "M"), "Ты опытный дизайнер интерфейсов…"):
            self.assertTrue(ask.ours(made))                              # своё задание за ответ не примем, и старое тоже
        self.assertIn("живее", ask.tweak("<b>1</b>", "живее", "M"))
        self.assertFalse(ask.ours("<!DOCTYPE html><html></html>"))

    WEATHER = ("<!DOCTYPE html><html><head><title>Погода</title><style>html,body{margin:0;width:100%;height:100vh;overflow:hidden;color:#fff;font:600 30px sans-serif}</style></head>"
               "<body><div id=t>нет данных</div><script>async function go(){const k=await lovi.load();try{const d=await lovi.get('https://api.open-meteo.com/v1/forecast?latitude=51');"
               "t.textContent=d.current.t+'/'+(k?k.n:0);await lovi.save({n:(k?k.n:0)+1})}catch(e){t.textContent=e.message}}go()</script></body></html>")

    def test_live_data_are_real(self):
        """Погода приходит от программы, чужой адрес не пускаем, память переживает перезапуск."""
        from unittest import mock

        from lovi.widget import net, web
        self.assertEqual(net.hosts(self.WEATHER), ["api.open-meteo.com"])
        self.assertFalse(net.invents(self.WEATHER))
        self.assertTrue(net.invents(self.WEATHER.replace("lovi.get", "fake")))
        self.assertFalse(net.invents(self.TIMER))
        view = web.View()
        view.resize(330, 160)
        kept, said = [], []
        view.keep = kept.append
        run = view.run
        view.run = lambda line: (said.append(line), run(line))
        with mock.patch.object(net, "get", lambda url, allowed: '{"current":{"t":-16}}'):
            view.put(self.WEATHER, (330, 160, 0, 0, 1.0))
            view.show()
            spin(15, lambda: kept)
        self.assertEqual(kept, [{"n": 1}])
        self.assertTrue(any("-16" in line for line in said))
        view.deleteLater()

    def test_net_is_strict(self):
        from unittest import mock

        from lovi.widget import net
        inside = lambda *a, **k: [(2, 1, 6, "", ("192.168.1.1", 443))]
        outside = lambda *a, **k: [(2, 1, 6, "", ("8.8.8.8", 443))]
        mine = ["api.open-meteo.com"]
        with mock.patch.object(net.socket, "getaddrinfo", outside):
            for bad in ("http://api.open-meteo.com/a", "https://evil.kz/a", "https://api.open-meteo.com:8080/a", "https://u@api.open-meteo.com/a", "file:///etc/passwd"):
                with self.assertRaises(net.Refused, msg=bad):
                    net.check(bad, mine)
            net.check("https://api.open-meteo.com/v1", mine)
        with mock.patch.object(net.socket, "getaddrinfo", inside), self.assertRaises(net.Refused):
            net.check("https://api.open-meteo.com/v1", mine)
        self.assertIn("%D0%90", net.tidy("https://a.kz/v?name=Астана&x=1"))
        self.assertIsNone(net.clean("я" * 30_000))

    def test_buttons_stand_outside(self):
        """Кнопки стоят за краем виджета и ничего в нём не закрывают."""
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        d = desk.Desk(Host())
        self.assertEqual(d.add("html", "M", {"name": "Погода", "code": self.WEATHER, "fit": {"w": 330, "h": 160, "ad": ["M"], "m": 12, "zoom": {}}, "part": None}), "")
        self.assertEqual(d.add("clock", "S"), "")
        for tile in d.tiles.values():
            tile.handles.appear(True)
            spin(.4)
            self.assertFalse(tile.handles.geometry().intersects(tile.geometry()))
            boxes = list(tile.handles.cells().values())
            self.assertFalse(any(a.intersects(b) for n, a in enumerate(boxes) for b in boxes[n + 1:]))
            if os.environ.get("SHOT"):
                tile.handles.grab().save(os.environ["SHOT"] + f"caps_{tile.one['k']}.png")
            was = tile.handles.pos()
            tile.move(tile.pos() + QPoint(40, 200))
            self.assertNotEqual(tile.handles.pos(), was)                # едет вместе с виджетом
        d.shutdown()

    def test_edit_keeps_the_place(self):
        """«Изменить» на столе: новый код встаёт туда же, второй виджет не появляется."""
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        host = Host()
        host.tools = type("Tools", (), {"open": lambda self, key: None})()
        box = QWidget(host)
        box.host, box.back = host, lambda: None
        one = page.WidgetPage(box)
        one.setGeometry(0, 0, 1180, 780)
        d = one.desk
        fake = self.WEATHER.replace("lovi.get", "fake")
        d.add("html", "M", {"name": "Погода", "code": fake, "fit": {"w": 330, "h": 160, "ad": ["M"], "m": 12, "zoom": {}}, "part": None})
        tile = next(iter(d.tiles.values()))
        d.edit(tile)
        shop = one.shop
        one.grab()                                                     # раскладка без показа на экране
        self.assertEqual(one.where, "own")
        spin(15, lambda: shop.found is not None)
        self.assertEqual(shop.verdict()[0], "Данные выдуманы")
        self.assertEqual((shop.go.text(), shop.go.width()), ("Обновить на столе", shop.go.needs("Обновить на столе")))   # слова влезли
        if os.environ.get("SHOT"):
            spin(.8)
            one.grab().save(os.environ["SHOT"] + "fake.png")
        shop.copy_fix()
        self.assertIn("Rebuild this widget on real data", QApplication.clipboard().text())
        shop.code.setPlainText(self.WEATHER)
        spin(1)
        spin(15, lambda: shop.found is not None)
        self.assertNotEqual(shop.verdict()[0], "Данные выдуманы")
        if os.environ.get("SHOT"):
            spin(.8)
            one.grab().save(os.environ["SHOT"] + "real.png")
        spin(3, lambda: shop.stage.birth is None)
        shop.finish()
        self.assertEqual([t["data"]["code"] for t in d.state["all"]], [self.WEATHER])
        self.assertEqual(len(d.state["mine"]), 1)
        d.shutdown()
        one.shutdown()

    def test_whole_way(self):
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        host = Host()
        box = QWidget(host)
        box.host, box.back = host, lambda: None
        host.resize(1180, 780)
        one = page.WidgetPage(box)
        one.setGeometry(0, 0, 1180, 780)
        host.show()
        box.resize(1180, 780)
        box.show()
        one.show()
        one.turn("own")
        shop = one.shop
        code = ("<!DOCTYPE html><style>*{box-sizing:border-box}html,body{margin:0;width:100%;height:100vh;overflow:hidden}body{padding:18px;background:#b01030;color:#fff;font:600 13px sans-serif}"
                "</style>Привет<script>fetch('https://example.com').catch(()=>{});try{localStorage.a=1}catch(e){}</script></html>")
        shop.code.setPlainText(code)
        spin(12, lambda: shop.found is not None)
        self.assertEqual(shop.found["ad"], list(shelf.SIZES))
        self.assertEqual((shop.size, shop.verdict()[2]), ("M", False))
        self.assertIsNotNone(shop.stage.birth)                          # появляется красиво
        shop.finish()                                                  # а нажали раньше конца: дождётся целого
        spin(2, lambda: one.where == "ready")
        self.assertEqual(one.where, "ready")
        tile = next(iter(one.desk.tiles.values()))
        spin(6, lambda: tile.grab().toImage().pixelColor(165, 100).red() > 150)
        seen = tile.grab().toImage()
        self.assertGreater(seen.pixelColor(165, 100).red(), 150)          # код виден на столе
        self.assertLess(seen.pixelColor(1, 1).red(), 120)                  # а углы скруглены
        shop.code.setPlainText("<style>body{margin:0;width:2800px;height:750px;font:16px sans-serif}</style>много")
        spin(12, lambda: shop.found is not None and shop.found["w"] == 2800)
        self.assertTrue(shop.verdict()[2])
        shop.turn_part()
        shop.drag_part(-90000, 50)
        self.assertEqual(shop.part[1], 0.0)
        self.assertGreater(shop.part[0], -2800)
        one.desk.shutdown()
        one.shutdown()



class Tabs(unittest.TestCase):
    """Вкладки: значки на месте, ничего не наезжает, смена тает и убирает за собой."""

    def test_nothing_overlaps_and_melt_is_gone(self):
        host = Host()
        box = QWidget(host)
        box.host, box.back = host, lambda: None
        host.resize(*page.WidgetPage.least)
        one = page.WidgetPage(box)
        box.resize(host.size())
        one.resize(host.size())
        host.show()
        one.show()
        for where in ("own", "pet", "ready", "own"):
            one.turn(where)
            spin(.6)
            one.arrange()
            self.assertEqual(one.where, where)
            self.assertIsNone(getattr(one, "melting", None))
            seen = [w for w in (one.tabs, one.looks, one.styles, one.tone) if w.isVisible()]
            for n, a in enumerate(seen):
                self.assertTrue(one.rect().contains(a.geometry()), where)
                for b in seen[n + 1:]:
                    self.assertFalse(a.geometry().intersects(b.geometry()), where)
        self.assertEqual([b.text().strip() for b in one.tabs.buttons], ["Виджеты", "Персонажи"])
        self.assertTrue(one.leave_shop.isVisible() and not one.area.isVisible())
        one.tabs.select("pet")                                        # заглянули к персонажам и вернулись: мастерская на месте
        spin(.6)
        one.tabs.select("ready")
        spin(.6)
        self.assertEqual(one.where, "own")
        one.leave_shop.click()
        spin(.6)
        self.assertEqual((one.where, one.crafting), ("ready", False))
        if os.environ.get("SHOT"):
            one.grab().save(os.environ["SHOT"] + "gallery.png")
        with mock.patch("lovi.widget.page.reduced_motion", lambda: False):                         # карточка отзывается плавно и так же успокаивается
            at = one.gallery.cell(1).center()
            one.gallery.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, at, at, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
            spin(2, lambda: one.gallery.warm[1] > 0)                                                # ждём первый кадр, а не доли секунды: машина бывает занята
            self.assertTrue(0 < one.gallery.warm[1] < .9)
            spin(5, lambda: one.gallery.warm[1] > .95)
            self.assertGreater(one.gallery.warm[1], .9)
            at = one.gallery.phases[1]
            one.gallery.leaveEvent(None)
            self.assertGreater(one.gallery.warm[1], .9)
            spin(8, lambda: not one.gallery.warm)
            self.assertFalse(one.gallery.warm)
            self.assertGreaterEqual(one.gallery.phases[1], at)                                     # рисунок замер на месте, а не прыгнул в начало
        from lovi.llm.sure import Ask
        from lovi.widget import shelf
        one.desk.state["mine"] = [{"id": "m1", "name": "Погода", "s": "M", "shot": "", "code": ""}]
        one.gallery.fit()
        gone = one.gallery.zones(1, one.gallery.items()[1])["gone"].center().toPoint()
        with mock.patch.object(shelf, "save"):
            QTest.mouseClick(one.gallery, Qt.LeftButton, pos=gone)                                    # случайный щелчок ничего не удаляет
            self.assertEqual(len(one.desk.state["mine"]), 1)
            [ask] = one.window().findChildren(Ask)
            from lovi import haze
            with mock.patch("lovi.widget.page.reduced_motion", lambda: False), mock.patch("lovi.haze.reduced_motion", lambda: False):
                ask.on_yes()
        self.assertFalse(one.desk.state["mine"])
        ask.hide()
        self.assertEqual(len(one.window().findChildren(haze.Haze)), 1)                                # карточка уходит дымком…
        was = one.gallery.cell(1).left()
        spin(.4)
        if os.environ.get("SHOT"):
            one.window().grab().save(os.environ["SHOT"] + "dust.png")
        self.assertEqual(one.gallery.cell(1).left(), was)
        spin(12, lambda: one.gallery.hole is None and not one.window().findChildren(haze.Haze))
        self.assertIsNone(one.gallery.hole)                                                           # …соседи съехались, следов нет
        self.assertLess(one.gallery.cell(1).left() + one.gallery.cell(1).top() * 9, was + one.gallery.seat(2).top() * 9 + 1)
        self.assertFalse(one.window().findChildren(haze.Haze))
        ask.deleteLater()
        QTest.mouseClick(one.gallery, Qt.LeftButton, pos=one.gallery.cell(0).center().toPoint())      # первая карточка «Создать»
        spin(.6)
        self.assertEqual(one.where, "own")
        one.desk.shutdown()


if __name__ == "__main__":
    unittest.main()
