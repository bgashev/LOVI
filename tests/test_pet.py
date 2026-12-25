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
from lovi.pet import body, looks, mind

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
            self.assertGreater(len(places), 9)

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
        d.pet_set(who="cloud", look="clay", mood="quick")
        self.run_for(.2)
        self.assertEqual((pet.mind.hero, pet.mind.mood), (9, "quick"))
        kept = self.shelf.load()["pet"]
        self.assertEqual((kept["on"], kept["who"], kept["look"], kept["mood"]), (True, "cloud", "clay", "quick"))
        d.turn(False)                                                   # спрятали виджеты: он остаётся
        self.assertIs(d.pet, pet)
        d.pet_set(on=False)
        self.assertIsNone(d.pet)
        self.run_for(1)
        self.assertFalse(self.shelf.load()["pet"]["on"])

    def test_broken_settings(self):
        path = self.shelf.store.data_dir() / self.shelf.FILE
        for words in ('{"pet": 5}', '{"pet": {"who": "дракон", "look": 7, "mood": null, "on": 1}}'):
            path.write_text(words, encoding="utf-8")
            kept = self.shelf.load()["pet"]
            self.assertEqual((kept["who"], kept["look"], kept["mood"]), ("cat", "pixel", "usual"))

    def test_icons_of_finder(self):
        from lovi.pet import things
        self.assertEqual(things.pairs("132, 64, 1200, 300"), [(100, 32, 64, 64), (1168, 268, 64, 64)])
        self.assertEqual(things.pairs(""), [])


if __name__ == "__main__":
    unittest.main()
