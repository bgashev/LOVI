"""Лица и телосложения на выбор: каждое рисуется у всех персонажей, во всех стилях и настроениях, и выбор переживает перезапуск."""
import copy
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi.pet import body, builds, faces, kin, looks, own, tell  # noqa: F401  own добавляет своих
from lovi.widget import shelf


def shot(hero, st, look, blink=1):
    o = body.Hero(st=st, t=1.0, sq=1.0, dir=1, ph=1.0, blink=blink, vx=0, look=True, gz=(1.0, -.4), flip=0.0, par=0.0, x=0, y=0)
    image = QImage(328, 292, QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    p.scale(2, 2)
    p.translate(looks.FOOT_X, looks.FOOT_Y)
    looks.draw(p, hero, o, 1.0, look, 2.0)
    p.end()
    return bytes(image.constBits())


class Faces(unittest.TestCase):
    def tearDown(self):
        faces.use("usual")

    def test_every_hero_in_every_look(self):
        for key, _ in faces.KINDS:
            faces.use(key)
            for hero in range(len(body.HEROES)):
                for look, _ in looks.LOOKS:
                    self.assertTrue(any(shot(hero, "sit", look)), (key, body.HEROES[hero].key, look))
                for st in ("walk", "sleep", "dance", "air", "squish", "own0", "own1", "own2", "own3", "own4"):
                    shot(hero, st, "flat", -1)

    def test_face_really_changes(self):
        for hero in range(len(body.HEROES)):
            if body.HEROES[hero].key in ("eye", "cube", "robot"):          # один глаз и квадратные глаза остаются своими
                continue
            faces.use("usual")
            usual = shot(hero, "sit", "flat")
            faces.use("spark")
            self.assertNotEqual(usual, shot(hero, "sit", "flat"), body.HEROES[hero].key)

    def test_choice_is_kept_and_cleaned(self):
        self.assertEqual(shelf.pet({})["face"], "usual")
        self.assertEqual(shelf.pet({"face": "volume"})["face"], "volume")
        self.assertEqual(shelf.pet({"face": "anime"})["face"], "usual")


class Builds(unittest.TestCase):
    def tearDown(self):
        builds.use("puffy")

    def test_every_build_draws_and_fits(self):
        for hero in [n for n, h in enumerate(body.HEROES) if h.data]:
            data = body.HEROES[hero].data
            for kind, _ in builds.NAMES:
                builds.use(kind)
                for st in ("sit", "walk", "air", "sleep", "own0", "own4"):
                    self.assertTrue(any(shot(hero, st, "flat")), (kind, body.HEROES[hero].key, st))
                self.assertLess(-kin.bounds(builds.of(data)).top(), 80)

    def test_build_changes_body_and_keeps_the_original(self):
        hero = next(n for n, h in enumerate(body.HEROES) if h.key == "bear")
        data = body.HEROES[hero].data
        before = repr(data["parts"])
        usual = shot(hero, "sit", "flat")
        for kind in ("slim", "athlete"):
            builds.use(kind)
            made = builds.of(data)
            self.assertNotEqual(usual, shot(hero, "sit", "flat"), kind)
            self.assertGreater(made["legs"]["h"], data["legs"]["h"])
            a, b = data["eyes"]["r"], made["eyes"]["r"]
            self.assertAlmostEqual(a[0] / a[1], b[0] / b[1])            # голова и лицо пропорций не меняют
        self.assertEqual(repr(data["parts"]), before)

    def test_figure_and_sample_survive(self):
        for raw in (tell.SAMPLE,):
            one = kin.check(copy.deepcopy({**raw, "acts": [{"name": f"Прыг {n}", "icon": "M3 3h4", "parts": {"hero": {"y": [[0, 0], [1, -4]]}}} for n in range(5)]}))
            for kind in builds.KINDS:
                self.assertTrue(builds.shape(one, kind)["parts"])

    def test_choice_is_kept_and_cleaned(self):
        self.assertEqual(shelf.pet({})["build"], "puffy")
        self.assertEqual(shelf.pet({"build": "slim"})["build"], "slim")
        self.assertEqual(shelf.pet({"build": "giant"})["build"], "puffy")


if __name__ == "__main__":
    unittest.main()
