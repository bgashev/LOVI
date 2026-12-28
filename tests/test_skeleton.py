"""Персонаж «один в один»: кости от ИИ, проверка целостности, пределы суставов и референсы в мастерской."""
import json
import os
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"), QT_QPA_PLATFORM="offscreen")

from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import mirror
from lovi.pet import body, bones, kin, looks, own, refs, tell


def box(x, y, w, h, fill="main"):
    return {"box": [x, y, w, h, min(w, h) / 2], "fill": fill}


def person(**more):
    """Человек спереди: ровно те кости, что просит задание."""
    parts = [("body", [0, -18], [box(-7, -34, 14, 18)]), ("head", [0, -33], [{"oval": [0, -41, 8, 9], "fill": "skin"}]),
             ("armL", [-7, -31], [box(-11, -33, 5, 12)]), ("foreL", [-9, -22], [box(-11.5, -24, 5, 12, "skin")]),
             ("armR", [7, -31], [box(6, -33, 5, 12)]), ("foreR", [9, -22], [box(6.5, -24, 5, 12, "skin")]),
             ("legL", [-4, -18], [box(-7, -20, 6, 12)]), ("shinL", [-4, -9], [box(-7, -11, 6, 11)]),
             ("legR", [4, -18], [box(1, -20, 6, 12)]), ("shinR", [4, -9], [box(1, -11, 6, 11)])]
    act = {"name": "Машет", "parts": {"armR": {"turn": [[0, 0], [.5, -300], [1, 0]], "x": [[0, 0], [.5, 40], [1, 0]]}, "shinR": {"turn": [[0, 0], [.5, -90], [1, 0]]}}}
    return {"name": "Аня", "free": True, "skeleton": "human", "view": "front", "colors": {"main": "#222222", "skin": "#F2C9A5"},
            "parts": [{"id": k, "at": at, "draw": d} for k, at, d in parts], "acts": [act], **more}


def part(raw, key):
    return next(p for p in raw["parts"] if p["id"] == key)


class Skeleton(unittest.TestCase):
    def test_whole_person_passes_and_is_hung_on_bones(self):
        data = kin.check(person())
        self.assertEqual(kin.limbs(data), [])
        holds = {p["id"]: p["in"] for p in data["parts"]}
        self.assertEqual((holds["foreL"], holds["shinR"], holds["head"], holds["armR"], holds["legL"], holds["body"]), ("armL", "legR", "body", "body", None, None))
        again = kin.check(json.loads(json.dumps({k: v for k, v in data.items() if not k.startswith("_")})))   # так читается с диска
        self.assertEqual((again["skeleton"], again["view"], kin.limbs(again)), ("human", "front", []))

    def test_missing_torn_and_stub_are_named(self):
        raw = person()
        raw["parts"] = [p for p in raw["parts"] if p["id"] != "shinL"]
        self.assertIn("(shinL)", " ".join(kin.limbs(kin.check(raw))))
        raw = person()
        part(raw, "armR")["draw"] = [box(30, -33, 5, 12)]
        self.assertIn("(armR): не соединяется", " ".join(kin.limbs(kin.check(raw))))
        raw = person()
        part(raw, "legR")["draw"] = [box(1, -20, 6, 3)]
        part(raw, "shinR")["draw"] = [box(1, -18, 6, 2)]
        said = " ".join(kin.limbs(kin.check(raw)))
        self.assertIn("обрубок", said)
        self.assertIn("разной длины", said)
        self.assertIn("skeleton", " ".join(kin.limbs(kin.check({k: v for k, v in person().items() if k != "skeleton"}))))
        self.assertTrue(kin.flaws(kin.check(raw)))

    def test_joints_never_leave_their_range(self):
        for what in bones.KINDS:
            for view in ("front", "side"):
                data = {"skeleton": what, "view": view}
                for bone in bones.bones(what):
                    low, high = bones.limits(data, bone)
                    self.assertLess(low, high)
                    for st in ("sit", "walk", "push", "dance", "sleep", "held", "air", "ball", "own0"):
                        for n in range(40):
                            o = body.Hero(st=st, ph=n / 3, par=n % 2, gz=(2, 0), look=True)
                            pose, more = bones.pose(data, bone, o, n / 7, {})
                            self.assertTrue(low <= pose["turn"] <= high and more == 0.0, (what, view, bone, st))
                    wild, _ = bones.pose(data, bone, o, 0, {"turn": 999, "x": 50, "grow": 3, "show": .5})
                    self.assertEqual(wild, {"turn": high, "show": .5})

    def test_pet_draws_in_every_state(self):
        key = own.put(kin.check(person()))
        n = next(i for i, h in enumerate(body.HEROES) if h.key == key)
        image = QImage(200, 200, QImage.Format_ARGB32)
        for st in ("sit", "walk", "push", "dance", "sleep", "held", "air", "ball", "own0"):
            image.fill(0)
            p = QPainter(image)
            p.translate(100, 170)
            p.scale(2.5, 2.5)
            looks.draw(p, n, body.Hero(st=st, t=1.0, sq=1.0, dir=1, ph=1.3, blink=1, vx=0, look=True, gz=(1, 0), flip=0.0, par=0.0, x=0, y=0, born=1.0), 1.1, "flat", 2.5)
            p.end()
            self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(0, 200, 4) for y in range(0, 200, 4)), st)
        own.drop(key)

    def test_task_asks_for_the_skeleton_and_the_reference(self):
        task = tell.rules("", True, 2)
        for word in ("skeleton", "foreL", "shinR", "REFERENCE 1 to 2", "no_picture"):
            self.assertIn(word, task)
        self.assertNotIn("foreL", tell.rules("кот", False))
        self.assertTrue(tell.ours(tell.refine(kin.check(person()))))
        with self.assertRaises(kin.Bad) as caught:
            own.read('{"no_picture": true}')
        self.assertIn("картинку", str(caught.exception))
        self.assertTrue(all(mirror.room(line) for line in tell.SIDE_BY_SIDE))


class Workshop(unittest.TestCase):
    """Мастерская: референс файлом и из буфера, в буфере сперва картинка, потом промпт, и доводка."""

    def setUp(self):
        from types import SimpleNamespace
        from PySide6.QtWidgets import QWidget
        from lovi.pet import forge
        self.room = QWidget()
        self.room.page = SimpleNamespace(clear_paper=lambda: QImage(8, 8, QImage.Format_RGB32))
        self.room.kept = {"look": "flat", "face": "usual", "build": "puffy"}
        self.room.desk = None
        self.forge = forge.Forge(self.room)
        self.forge.browse = lambda name: None
        self.room.resize(1100, 700)
        self.forge.resize(1100, 700)
        self.room.show()
        app.processEvents()
        self.board = QGuiApplication.clipboard()
        self.board.clear()

    def picture(self, name, colour):
        image = QImage(300, 500, QImage.Format_RGB32)
        image.fill(QColor(colour))
        path = os.path.join(home, name)
        image.save(path)
        return path

    def test_reference_goes_in_as_picture_then_prompt(self):
        forge = self.forge
        self.assertFalse(forge.make.isEnabled())
        mime = QMimeData()                                          # перетащили файл
        mime.setUrls([QUrl.fromLocalFile(self.picture("a.png", "#336699"))])
        self.assertTrue(forge.attach(mime))
        pasted = QMimeData()                                        # вставили из буфера
        image = QImage(200, 200, QImage.Format_RGB32)
        image.fill(QColor("#993333"))
        pasted.setImageData(image)
        forge.idea.insertFromMimeData(pasted)
        forge.add([self.picture("c.png", "#339933"), self.picture("d.png", "#000000")])
        self.assertEqual(len(forge.refs), refs.MOST)
        forge.detach(2)
        self.assertEqual((len(forge.refs), forge.free.isChecked(), forge.make.isEnabled()), (2, True, True))
        forge.copy_task()
        self.assertEqual(forge.step, 1)
        self.assertFalse(self.board.image().isNull())               # в буфере картинка с обоими
        self.assertGreater(self.board.image().width(), 500)
        self.assertFalse(forge.snap.isHidden())
        forge.copy_again()
        self.assertIn("REFERENCE 1 to 2", self.board.text())
        forge.copy_picture()
        forge.paste_code()                                          # картинку за ответ не принимаем
        self.assertEqual(forge.code.toPlainText(), "")
        self.board.setText(json.dumps(person(), ensure_ascii=False))
        forge.paste_code()
        forge.take()
        self.assertEqual((forge.step, kin.limbs(forge.data)), (2, []))
        self.assertEqual(forge.show_ai.text(), "Сверить с референсом")
        forge.copy_shot()
        self.assertEqual(forge.step, 1)
        self.assertFalse(self.board.image().isNull())
        forge.copy_again()
        self.assertTrue(self.board.text().startswith(tell.REFINE))
        forge.clean()
        self.assertEqual((forge.refs, forge.snapshot), ([], None))

    def test_without_reference_it_is_text_only(self):
        self.forge.idea.setText("рыжий кот в шляпе")
        self.forge.copy_task()
        self.assertTrue(self.board.text().startswith(tell.START))
        self.assertTrue(self.forge.snap.isHidden())


if __name__ == "__main__":
    unittest.main()
