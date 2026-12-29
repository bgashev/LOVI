"""Лица на выбор: каждое рисуется у всех персонажей, во всех стилях и настроениях, и выбор переживает перезапуск."""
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
from lovi.pet import body, faces, kin, looks, own, tell  # noqa: F401  own добавляет своих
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


if __name__ == "__main__":
    unittest.main()
