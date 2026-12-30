"""Персонаж на столе: поведение, парашют, зажатие, рисунок во всех стилях."""
import os
import random
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi.pet import body, looks, mind, props, scenes, shows, things

FLOOR = 640


def icons():
    return [mind.Stand("icon", x, y, 58, 48, "", n) for n, (x, y) in enumerate(((60, 70), (60, 186), (60, 302), (60, 418), (236, 250), (330, 414), (470, 150), (560, 330), (742, 470)))]


def walls():
    return [mind.Stand("wall", *box, "", f"w{n}") for n, box in enumerate(((760, 60, 290, 140), (880, FLOOR - 150, 170, 150), (420, FLOOR - 104, 190, 104)))]


def born(seed, hero=0, mood="usual"):
    one = mind.Mind(hero, mood, random.Random(seed))
    one.world(0, 0, 1090, FLOOR, icons(), walls())
    one.x, one.y = 180, FLOOR
    return one


class Behaviour(unittest.TestCase):
    def test_long_life(self):
        """Живёт долго: всё успевает, никуда не проваливается и не застревает."""
        for hero, mood in enumerate(mind.SPEED):
            one, seen, places = born(hero, hero, mood), set(), set()
            for _ in range(60 * 900):
                one.step(1 / 60)
                seen.add(one.st)
                places.add(one.on.key if one.on else None)
                self.assertTrue(5 < one.x < 1085 and -80 < one.y <= FLOOR + 30, (one.st, one.x, one.y))
            self.assertLessEqual({"walk", "sit", "air", "dance", "ball", "own0", "own4"} | ({"sleep"} if mood != "quick" else set()), seen)
            self.assertGreaterEqual(len(places), 9)        # из десяти: последнее место — дело случая

    def test_penguin_slides_on_belly(self):
        """Далеко едет на пузе и встаёт, прежде чем пойти дальше. Занятия играет целиком, а кто не умеет ездить, ходит пешком."""
        hero = next(n for n, h in enumerate(body.HEROES) if h.key == "penguin")
        one, slid, played = born(3, hero), 0, []
        for _ in range(60 * 900):
            was, age, slip = one.st, one.age, one.slip
            one.step(1 / 60)
            slid += was != "slide" and one.st == "slide"
            self.assertTrue(one.st == "slide" or not one.slip, one.st)
            if was == "slide" and one.st in ("idle", "gaze"):
                self.assertLess(slip, .2)                       # встал, а не прыгнул из лежачего в стоячее
            if was.startswith("own") and one.st != was and one.on is not None:
                played.append(age - body.HEROES[hero].data["acts"][int(was[3])]["loop"])
        self.assertGreater(slid, 20)
        self.assertTrue(played and all(abs(v) < .1 for v in played), played)
        self.assertFalse(born(3, 1).slick())

    def test_parachute_only_when_meant(self):
        """Купол — только если сам спрыгнул с высоты или его бросили сверху."""
        opened = 0
        for seed in range(6):
            one, start = born(seed), None
            for _ in range(60 * 600):
                stood, high, was = one.on, one.y, one.open
                one.step(1 / 60)
                if stood and one.on is None:
                    start = high, one.goal
                if one.open and not was:
                    opened += 1
                    self.assertTrue(start[1] and start[1][2].y - start[0] > mind.HIGH_DROP)
        self.assertGreater(opened, 10)
        for y, wanted in ((100, True), (520, False)):
            one, seen, fastest = born(1), False, 0
            one.x, one.y = 690, y
            one.grab()
            one.throw(0, 0)
            while one.on is None:
                one.step(1 / 60)
                seen |= one.open
                fastest = one.vy
            self.assertEqual(seen, wanted)
        one = born(2)                                       # папку забрали из-под ног: просто падает
        one.on, one.x, one.y = one.icons[6], 500, 150
        one.world(0, 0, 1090, FLOOR, one.icons[:6], one.walls)
        self.assertEqual(one.st, "air")
        while one.on is None:
            one.step(1 / 60)
            self.assertFalse(one.open)

    def test_stays_below_the_top(self):
        """Сам не забирается на значки и виджеты у верхнего края: там его теряют из виду."""
        for seed, mood in enumerate(mind.SPEED):
            one = born(seed, mood=mood)
            for _ in range(60 * 600):
                one.step(1 / 60)
                self.assertFalse(one.on is not None and one.lofty(one.on))
        one.x, one.y = 85, 40                               # бросили на самый верх: опустился ниже
        one.grab()
        one.throw(0, 0)
        while one.on is None:
            one.step(1 / 60)
        self.assertFalse(one.lofty(one.on))

    def test_somersault(self):
        one, flips = born(5), 0
        for _ in range(60 * 600):
            was = one.spin
            one.step(1 / 60)
            flips += bool(one.spin and not was)
            if one.on:
                self.assertEqual(one.flip, 0.0)
        self.assertGreater(flips, 5)

    def test_squeezed_by_widgets(self):
        """Виджеты летают и давят: сплющился, хлопнул, вылез в свободном месте."""
        rnd = random.Random(3)
        one, speed, gone, stuck, worst = born(3), [(rnd.uniform(-400, 400), rnd.uniform(-300, 300)) for _ in range(3)], 0, 0, 0
        boxes = [[w.x, w.y, w.w, w.h] for w in walls()]
        for _ in range(60 * 600):
            for n, box in enumerate(boxes):
                vx, vy = speed[n]
                box[0] += vx / 60
                box[1] += vy / 60
                if not 0 < box[0] < 1090 - box[2]:
                    vx, box[0] = -vx, min(max(box[0], 0), 1090 - box[2])
                if not 0 < box[1] < FLOOR - box[3]:
                    vy, box[1] = -vy, min(max(box[1], 0), FLOOR - box[3])
                speed[n] = vx, vy
            one.world(0, 0, 1090, FLOOR, one.icons, [mind.Stand("wall", *box, "", f"w{n}") for n, box in enumerate(boxes)])
            was = one.st
            one.step(1 / 60)
            gone += one.st == "poof" and was != "poof"
            self.assertTrue(-5 < one.x < 1095 and one.y <= FLOOR + 30)
            stuck = stuck + 1 if any(one.hits(w, one.x, one.y, -8, 14, 24) for w in one.walls) else 0
            worst = max(worst, stuck)
        self.assertGreater(gone, 5)
        self.assertLess(worst, 180)                         # в тесноте не дольше трёх секунд

    def test_mouse(self):
        one = born(4)
        one.go("sit", 5)
        one.mouse, one.rush = (200, FLOOR - 10), 60
        one.step(1 / 60)
        self.assertEqual((one.st, one.dir), ("air", 1))

    def test_empty_desk(self):
        """Ни значков, ни виджетов: ходит по полу и не падает с ошибкой."""
        one = mind.Mind(1, "quick", random.Random(1))
        one.world(0, 0, 400, 300, [], [])
        one.x, one.y = 200, 300
        for _ in range(60 * 300):
            one.step(1 / 60)


class Shows(unittest.TestCase):
    """Номера: порталы, пушка, фокус, рисунок на стекле, вор курсора, рыбалка, жонглирование, селфи и самолётик."""

    def ready(self, kind, hero=1, seed=1):
        one = mind.Mind(hero, "usual", random.Random(seed))
        one.world(0, 0, 1090, FLOOR, [mind.Stand("icon", 330, FLOOR - 170, 58, 48, "", 0)], [mind.Stand("wall", 600, FLOOR - 150, 170, 150, "", "w")])
        one.x, one.y, one.on = 250, FLOOR, one.floor
        one.tall, one.half = props.size(hero)
        one.mouse = (430, FLOOR - 80) if kind == "thief" else None
        self.assertTrue(one.trick(kind), (kind, hero))
        for _ in range(60 * 20):                        # фокуснику ещё дойти до значка
            if one.scene is not None:
                break
            one.step(1 / 60)
        self.assertIsInstance(one.scene, shows.Show, (kind, hero))
        return one

    def test_every_show_ends_on_screen(self):
        for hero, _ in enumerate(body.HEROES):
            for kind in shows.KINDS:
                one = self.ready(kind, hero)
                for _ in range(60 * 30):
                    if one.scene is None:
                        break
                    one.step(1 / 60)
                    self.assertTrue(0 < one.x < 1090 and 0 < one.y <= FLOOR + 90, (kind, hero, one.x, one.y))
                self.assertIsNone(one.scene, (kind, hero))
                self.assertTrue(one.on is not None and one.y == one.on.y, (kind, hero))

    def test_every_show_drawn(self):
        from PySide6.QtCore import QRectF
        area = QRectF(0, 0, 1090, 700)
        for hero, _ in enumerate(body.HEROES):
            for look in (name for name, _ in looks.LOOKS) if hero < 2 else ("flat",):
                for kind in shows.KINDS:
                    one = self.ready(kind, hero)
                    for moment in range(6):
                        for _ in range(75):
                            one.step(1 / 60)
                        if one.scene is None:
                            break
                        image = QImage(545, 350, QImage.Format_ARGB32_Premultiplied)
                        image.fill(0)
                        p = QPainter(image)
                        p.scale(.5, .5)
                        props.act(p, one.scene, hero, one.scene.t, look, .5, area)
                        p.end()
                        self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(0, 545, 3) for y in range(0, 350, 3)), (hero, look, kind, moment))

    def test_grabbed_or_target_gone(self):
        for kind in shows.KINDS:
            one = self.ready(kind)
            for _ in range(90):
                one.step(1 / 60)
            one.grab()
            self.assertIsNone(one.scene)
            self.assertEqual(one.st, "held")

    def test_no_room(self):
        one = born(1)
        one.world(0, 0, 160, 200, [], [])
        one.x, one.y, one.on = 80, 200, one.floor
        for kind in ("portal", "cannon", "thief"):
            self.assertFalse(one.trick(kind), kind)

    def test_all_numbers_get_their_turn(self):
        one = self.ready("paint")
        seen = set()
        one.scene, one.on, one.y = None, one.floor, FLOOR
        for _ in range(40):
            one.x, one.scene, one.errand, one.on, one.y, one.mouse = 250, None, None, one.floor, FLOOR, (430, FLOOR - 80)
            if one.trick():
                seen.add(type(one.scene).__name__ if one.scene else one.errand[0])
        self.assertGreaterEqual(len(seen), 6, seen)


class Drawing(unittest.TestCase):
    def test_every_hero_look_and_act(self):
        states = ("idle", "walk", "air", "push", "sit", "sleep", "dance", "ball", "held", "squish", "poof", "pop", "crouch", *(f"own{n}" for n in range(5)))
        for hero, _ in enumerate(body.HEROES):
            for look, _ in looks.LOOKS:
                for st in states:
                    one = born(1, hero)
                    one.go(st, .2)
                    one.par, one.flip = (.7, 1.0) if st == "air" else (0, 0)
                    image = QImage(360, 360, QImage.Format_ARGB32_Premultiplied)
                    image.fill(0)
                    p = QPainter(image)
                    p.translate(180, 300)
                    p.scale(1.3, 1.3)
                    looks.draw(p, hero, one.pose(), 2.7, look, 1.3)
                    p.end()
                    if st not in ("poof", "pop"):
                        self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(100, 260, 6) for y in range(180, 310, 6)), (hero, look, st))


class Scenes(unittest.TestCase):
    """Сценки с файлами и виджетами."""

    def ready(self, hero=1, seed=1, **more):
        one = born(seed, hero, **more)
        one.tall, one.half = props.size(hero)
        one.fun = 9999
        return one

    def play(self, one, kind, most=40):
        """Досмотреть сценку; заодно проверить, что он всё время на экране и в кадре."""
        self.assertIsInstance(one.scene, kind)
        for n in range(60 * most):
            now = one.scene
            if not isinstance(now, kind):
                return n / 60
            self.assertTrue(-60 < one.x < 1150 and -100 < one.y <= FLOOR + 1, (one.x, one.y, now.t))
            self.assertTrue(all(abs(v) < 5000 for spot in now.points() for v in spot))
            one.step(1 / 60)
        self.fail("сценка не кончилась")

    def test_lasso_climbs_on_folder(self):
        for hero, _ in enumerate(body.HEROES):
            one = self.ready(hero)
            one.x = 360
            to = one.icons[4]
            one.scene = scenes.Lasso(one, to)
            self.play(one, scenes.Lasso)
            self.assertIs(one.on, to, body.HEROES[hero].key)
            self.assertEqual(one.y, to.y)

    def test_lasso_target_is_reachable(self):
        one = self.ready()
        seen = 0
        for x in range(30, 1080, 25):
            one.x = x
            to = scenes.lasso_for(one)
            if to:
                seen += 1
                self.assertGreater(one.y - to.y, one.tall)
                one.scene, one.on = None, one.floor
                one.scene = scenes.Lasso(one, to)
                self.play(one, scenes.Lasso)
                self.assertIs(one.on, to)
                one.y, one.on = FLOOR, one.floor
        self.assertGreater(seen, 5)

    def test_light_and_heavy(self):
        for size, heavy in ((2000, False), (8 * 2 ** 30, True), (0, True)):
            for hero, _ in enumerate(body.HEROES):
                one = self.ready(hero)
                to = one.icons[5]
                one.on, one.x, one.y = to, to.x + to.w / 2, to.y
                one.scene = scenes.Strong(one, to, {"size": size})
                self.assertEqual(one.scene.heavy, heavy)
                self.play(one, scenes.Strong)
                self.assertIs(one.on, to)

    def test_strong_walks_there_itself(self):
        came = 0
        for seed in range(12):
            one = self.ready(seed=seed)
            asked = []
            one.ask = lambda to: (asked.append(to.key), one.facts.update({to.key: {"size": 10}}))
            one.fun = 0
            self.assertTrue(one.trick("strong"))
            self.assertEqual(len(asked), 1)
            for _ in range(60 * 40):
                one.step(1 / 60)
                if isinstance(one.scene, scenes.Strong):
                    came += 1
                    self.assertFalse(one.scene.heavy)
                    break
        self.assertGreater(came, 8)

    def test_new_file(self):
        """Испугался, подкрался, потыкал и забрал себе."""
        claimed = 0
        for n in range(9):
            one = self.ready(seed=n)
            low = [i for i in one.icons if not one.lofty(i)]            # под самый верх за файлом не лезет
            new = low[n % len(low)]
            one.notice(new)
            self.play(one, scenes.Startle)
            for _ in range(60 * 45):
                one.step(1 / 60)
                if isinstance(one.scene, scenes.Poke):
                    self.play(one, scenes.Poke)
                    claimed += one.on is new
                    break
        self.assertGreater(claimed, 6)

    def test_hangs_on_dragged_file(self):
        import math
        for hero, _ in enumerate(body.HEROES):
            one = self.ready(hero)
            one.x, hung = 330, 0
            for n in range(60 * 4):
                one.drag = 300 + math.sin(n / 60 * 3) * 80, 400 if n < 200 else 380
                one.step(1 / 60)
                hung += isinstance(one.scene, scenes.Hang) and one.scene.mode == "hang"
            self.assertGreater(hung, 100, body.HEROES[hero].key)
            one.drag = None
            for _ in range(60 * 12):
                one.step(1 / 60)
                if one.on is not None:
                    break
            self.assertIsNotNone(one.on)
        one = self.ready()                                              # дёрнули изо всех сил: слетел, но цел
        one.x, flung = 330, False
        for n in range(60 * 6):
            one.drag = 540 + (420 if n // 12 % 2 else -420), 250
            one.step(1 / 60)
            flung |= one.miss > 0
            self.assertTrue(-60 < one.x < 1150)
        self.assertTrue(flung)

    def test_does_not_chase_a_far_file(self):
        """Файл тащат на другом конце экрана: не замечает; унесли далеко, пока бежал, — бросает погоню."""
        one = self.ready()
        one.x = 100
        for _ in range(60 * 3):
            one.drag = 900, 400
            one.step(1 / 60)
            self.assertNotIsInstance(one.scene, scenes.Hang)

    def test_easy_to_shake_off(self):
        """Тряхнул файлом туда-обратно, хоть вбок, хоть вверх-вниз: отцепился и за этот файл больше не хватается."""
        import math
        for side in (0, 1):
            one = self.ready()
            one.x, n = 330, 0
            one.drag = 300, 400
            while not (isinstance(one.scene, scenes.Hang) and one.scene.mode == "hang") and n < 400:
                one.step(1 / 60)
                n += 1
            began = 0
            while isinstance(one.scene, scenes.Hang) and began < 90:
                sway = math.sin(began / 60 * 2 * math.pi * 2.5) * 45           # неширокий взмах рукой, два с половиной раза в секунду
                one.drag = (300 + sway, 400) if side == 0 else (300, 400 + sway)
                one.step(1 / 60)
                began += 1
            self.assertLess(began, 60, side)                                   # меньше секунды
            for n in range(60 * 8):                                            # файл всё ещё в руке
                one.drag = 300 + n / 10, 400
                one.step(1 / 60)
                self.assertNotIsInstance(one.scene, scenes.Hang)
            one.drag = None
            one.step(1 / 60)
            self.assertFalse(one.let)

    def test_lasso_holds_the_icon_itself(self):
        """Петля охватывает значок, а верёвка идёт от неё, а не из воздуха между значками."""
        for x in (360, 900):
            one = self.ready()
            one.x, to = x, one.icons[4]
            one.scene = scenes.Lasso(one, to)
            for _ in range(60 * 5):
                one.step(1 / 60)
            cx, cy, a, b, _, half = one.scene.ring
            self.assertEqual((cx, half), (to.x + to.w / 2, True))
            self.assertTrue(to.x <= cx - a and cx + a <= to.x + to.w and to.y < cy < to.y + to.h)
            tx, ty = one.scene.tie
            self.assertTrue(to.x < tx < to.x + to.w)
            self.assertAlmostEqual(((tx - cx) / a) ** 2 + ((ty - cy) / b) ** 2, 1, places=2)

    def test_target_gone_or_grabbed(self):
        one = self.ready()
        one.x = 360
        one.scene = scenes.Lasso(one, one.icons[4])
        for _ in range(60 * 7):
            one.step(1 / 60)
        one.world(0, 0, 1090, FLOOR, one.icons[:4], one.walls)           # папку убрали, пока висел
        self.assertIsNone(one.scene)
        self.assertEqual(one.st, "air")
        one = self.ready()
        one.x = 360
        one.scene = scenes.Lasso(one, one.icons[4])
        one.step(1 / 60)
        one.grab()
        self.assertEqual((one.scene, one.st), (None, "held"))

    def test_drawn_for_everyone(self):
        """Каждый герой в каждом стиле, на нескольких мгновениях каждой сценки."""
        from PySide6.QtCore import QRectF
        area = QRectF(0, 0, 1090, 700)
        for hero, _ in enumerate(body.HEROES):
            for look, _ in looks.LOOKS:
                for kind in ("lasso", "light", "heavy", "poke"):
                    one = self.ready(hero)
                    to = one.icons[5]
                    if kind == "lasso":
                        one.x = 360
                        one.scene = scenes.Lasso(one, one.icons[4])
                    elif kind == "poke":
                        one.x = to.x - 40
                        one.on, one.y = one.floor, FLOOR
                        one.scene = scenes.Poke(one, to)
                    else:
                        one.on, one.x, one.y = to, to.x + to.w / 2, to.y
                        one.scene = scenes.Strong(one, to, {"size": 9 if kind == "light" else 2 ** 34})
                    for step in range(3):
                        for _ in range(110):
                            one.step(1 / 60)
                        if one.scene is None:
                            break
                        image = QImage(545, 350, QImage.Format_ARGB32_Premultiplied)
                        image.fill(0)
                        p = QPainter(image)
                        p.scale(.5, .5)
                        props.act(p, one.scene, hero, step, look, .5, area)
                        p.end()
                        x, y = round(one.x / 2), round((one.y - 14 * one.scene.ky) / 2)
                        self.assertTrue(any(image.pixelColor(x + a, y + b).alpha() for a in (-4, 0, 4) for b in (-4, 0, 4)), (hero, look, kind))

    def test_size_words(self):
        for words, wanted in (("1 234 КБ", 1234 * 1024), ("1,234 KB", 1234 * 1024), ("1,5 МБ", int(1.5 * 2 ** 20)), ("8 GB", 8 * 2 ** 30), ("512 байт", 512), ("", 0), ("Папка с файлами", None), ("?", None)):
            self.assertEqual(things.weight(words), wanted, words)
        self.assertEqual([things.heavy("12, missing value, 4,5E+6", n, 3) for n in range(3)], [12, 0, 4500000])
        self.assertIsNone(things.heavy("12, 5", 0, 3))
        self.assertEqual([props.weigh(v) for v in (300, 2048, int(1.5 * 2 ** 20), 8 * 2 ** 30)], ["300 Б", "2 КБ", "1,5 МБ", "8 ГБ"])

    def test_icon_is_cut_from_wallpaper(self):
        from PySide6.QtGui import QColor
        wall = QImage(60, 60, QImage.Format_RGB32)
        wall.fill(QColor("#4A6A8A"))
        shot = wall.copy()
        p = QPainter(shot)
        p.fillRect(14, 10, 30, 40, QColor("#FFD25E"))
        p.fillRect(24, 20, 6, 6, QColor("#4A6A8A"))                      # внутри цвет как у обоев: не дырка
        p.end()
        icon, _ = things.cut(shot, wall)
        self.assertEqual([icon.pixelColor(*at).alpha() for at in ((3, 3), (20, 14), (27, 23))], [0, 255, 255])
        wall.fill(QColor("#101010"))
        self.assertIsNone(things.cut(shot, wall))                       # обои другие: не выдумываем


class OnDesk(unittest.TestCase):
    """Настоящее окошко на столе вместе с виджетами."""

    def setUp(self):
        from test_widget import Host
        from lovi.widget import desk, shelf
        (shelf.store.data_dir() / shelf.FILE).unlink(missing_ok=True)
        self.shelf, self.desk = shelf, desk.Desk(Host())

    def tearDown(self):
        self.desk.shutdown()

    def run_for(self, seconds):
        import time
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(.004)

    def test_sees_dock(self):
        """Док для него преграда и опора: сквозь и позади не ходит, стоя наверху не проваливается."""
        from PySide6.QtCore import QRectF
        d = self.desk
        d.pet_set(on=True)
        pet = d.pet
        room = pet.area.availableGeometry()
        slab = QRectF(room.center().x() - 200, room.bottom() - 70, 400, 56)
        bar = type("Bar", (), {"footprint": lambda _: slab})()
        d.host.dock = type("Dock", (), {"bar": bar, "state": {"pos": "b"}})()
        pet.look_around()
        stand = next(w for w in pet.mind.walls if w.key == "dock")
        self.assertAlmostEqual(stand.y + stand.h, pet.mind.floor.y, delta=1)
        m = pet.mind
        m.scene, m.on, m.x, m.y = None, m.floor, stand.x - 60, m.floor.y
        m.dir, m.tx = 1, stand.x + stand.w + 60
        m.go("walk", 9)
        for _ in range(200):
            m.step(.03)
            self.assertFalse(m.hits(stand, m.x, m.y, -7, 12, 24) and m.on is m.floor, (m.x, m.y, m.st))
        d.host.dock = None

    def test_let_out_change_and_hide(self):
        d = self.desk
        self.assertIsNone(d.pet)
        d.add("clock", "M")
        d.pet_set(on=True, who="ghost")
        self.run_for(.6)
        pet = d.pet
        self.assertTrue(pet.isVisible())
        self.assertEqual(len(pet.mind.walls), 1)                        # виджет для него стена
        self.assertTrue(QApplication.primaryScreen().geometry().contains(pet.geometry().center()))
        d.pet_set(who="cloud", look="comic", mood="quick")
        self.run_for(.2)
        self.assertEqual((pet.mind.hero, pet.mind.mood), (9, "quick"))
        kept = self.shelf.load()["pet"]
        self.assertEqual((kept["on"], kept["who"], kept["look"], kept["mood"]), (True, "cloud", "comic", "quick"))
        d.turn(False)                                                   # спрятали виджеты: он остаётся
        self.assertIs(d.pet, pet)
        d.pet_set(on=False)
        self.assertIsNone(d.pet)
        self.run_for(1)
        self.assertFalse(self.shelf.load()["pet"]["on"])

    def test_mac_asks_before_icons(self):
        """Mac: значки включены, но сперва карточка; отказ системы не молчит."""
        from unittest import mock
        from lovi.pet import things
        with mock.patch.object(self.shelf.sys, "platform", "darwin"):
            self.assertTrue(self.shelf.pet({"folders": False})["folders"])              # старое «выключено» по умолчанию
            self.assertFalse(self.shelf.pet({"folders": False, "finder": True})["folders"])  # а выбор человека держим
        with mock.patch.object(things, "MAC", True), mock.patch.object(things, "WINDOWS", False), mock.patch.object(things, "icons", return_value=None) as asked:
            d = self.desk
            d.pet_set(on=True, who="cat", folders=True, finder=False)
            pet = d.pet
            pet.asked = -99.0
            pet.ask_icons(100.0)
            self.assertEqual(pet.card.kind, "ask")
            asked.assert_not_called()                                   # пока не согласился, macOS не тревожим
            pet.card.no.click()
            self.assertEqual((d.state["pet"]["folders"], d.state["pet"]["finder"]), (False, True))
            d.pet_set(folders=True)
            pet.placed(None)
            self.assertEqual(pet.card.kind, "denied")
            pet.card.close()
            pet.placed(None)                                            # второй раз не надоедаем
            self.assertFalse(pet.card.isVisible())
            d.pet_set(on=False)

    def test_scenes_on_desk(self):
        """Новый значок и перетаскивание замечены, окошко обнимает всю сценку, потом возвращается к своему размеру."""
        from unittest import mock
        d = self.desk
        d.pet_set(on=True, who="cat", folders=True)
        pet = d.pet
        self.run_for(1)
        usual = pet.size()
        pet.asked = 1e12
        spots = [(300, 200, 48, 48), (300, 300, 48, 48)]
        pet.placed(spots)
        keys = [k for k, _ in pet.boxes]
        pet.placed([spots[0], (300, 420, 48, 48)])                       # переложили: тот же значок, не новый
        self.assertEqual([k for k, _ in pet.boxes], keys)
        self.assertIsNone(pet.mind.errand)
        pet.mind.on, pet.mind.y, pet.mind.scene = pet.mind.floor, pet.mind.floor.y, None
        pet.mind.go("idle", 5)
        pet.placed([spots[0], (420, 300, 48, 48), (300, 420, 48, 48)])
        self.assertEqual(pet.boxes[0][0], keys[0])
        self.assertIsInstance(pet.mind.scene, scenes.Startle)
        pet.mind.scene = pet.mind.errand = None
        pet.mind.on = pet.mind.floor
        to = pet.mind.icons[0]
        pet.mind.x = to.x + 150
        pet.mind.scene = scenes.Lasso(pet.mind, to)
        self.run_for(.3)
        self.assertGreater(pet.height(), usual.height())
        self.assertTrue(pet.grab().toImage().pixelColor(5, 5).alpha() == 0)
        pet.mind.scene.drop()
        self.run_for(.2)
        self.assertEqual(pet.size(), usual)
        from PySide6.QtCore import QPoint
        pet.mind.scene, pet.mind.on, pet.mind.y = None, pet.mind.floor, pet.mind.floor.y        # подрос на том же месте и снова стал обычным
        pet.mind.go("idle", 5)
        place, k = pet.mind.x * pet.k, pet.k
        d.pet_set(size="huge")
        self.assertAlmostEqual(pet.k, k * 1.3)
        self.assertAlmostEqual(pet.mind.x * pet.k, place, delta=1)
        self.assertEqual(pet.mind.y, pet.mind.floor.y)
        self.assertGreater(pet.width(), usual.width())
        d.pet_set(size="usual")
        self.run_for(.1)
        self.assertEqual(pet.size(), usual)
        at = [QPoint(320, 220)]
        with mock.patch.object(things, "pressed", lambda: at[0] is not None and len(at) > 1), mock.patch("lovi.pet.roam.QCursor.pos", lambda: at[0]), mock.patch.object(things, "hidden", lambda *a: False):
            pet.covered = False                                          # на сервере стол закрыт чужим окном
            self.run_for(.1)
            at.append(1)
            self.run_for(.1)
            self.assertIsNone(pet.mind.drag)                             # просто нажали
            at[0] = QPoint(420, 260)
            self.run_for(.1)
            self.assertIsNotNone(pet.mind.drag)
            at.pop()
            self.run_for(.1)
            self.assertIsNone(pet.mind.drag)

    def test_broken_settings(self):
        path = self.shelf.store.data_dir() / self.shelf.FILE
        for words in ('{"pet": 5}', '{"pet": {"who": "дракон", "look": 7, "mood": null, "on": 1}}'):
            path.write_text(words, encoding="utf-8")
            kept = self.shelf.load()["pet"]
            self.assertEqual((kept["who"], kept["look"], kept["mood"], kept["size"]), ("cat", "comic", "usual", "usual"))

    def test_icons_of_finder(self):
        from lovi.pet import things
        self.assertEqual(things.pairs("132, 64, 1200, 300"), [(100, 32, 64, 64), (1168, 268, 64, 64)])
        self.assertEqual(things.pairs(""), [])


if __name__ == "__main__":
    unittest.main()
