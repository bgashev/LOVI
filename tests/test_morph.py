"""Живая починка слова: снимок разбирается по буквам, анимации рисуются от первого до последнего кадра."""
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
import numpy as np
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import widgets
from lovi.hotkey import guard, morph
from lovi.studio import face


def shot(words, ink="#FFFFFF", ground="#242F3D", size=19):
    """Слово, как оно выглядит в чужой программе."""
    from PySide6.QtGui import QFontMetricsF
    font = face(size, 500)
    m = QFontMetricsF(font)
    image = QImage(round(m.horizontalAdvance(words)) + 1, round(m.height()), QImage.Format_RGB32)
    image.fill(QColor(ground))
    p = QPainter(image)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.setFont(font)
    p.setPen(QColor(ink))
    p.drawText(0, round(m.ascent()), words)
    p.end()
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine() // 4, 4)[:, :image.width(), :3].copy()


class Morph(unittest.TestCase):
    def test_cut(self):
        for words, ink, ground in (("ghbdtn", "#FFFFFF", "#242F3D"), ("привет", "#111111", "#FFFFFF"), ("цщкв", "#D0E0FF", "#1E1E1E")):
            got = morph.cut(shot(words, ink, ground), words)
            self.assertEqual(len(got.masks), len(words))
            starts = [a for a, _ in got.places]
            self.assertEqual(starts, sorted(starts))
            self.assertLess(abs(got.ink.lightnessF() - QColor(ink).lightnessF()), .15)
            self.assertLess(abs(got.ground.lightnessF() - QColor(ground).lightnessF()), .03)
        noise = np.random.default_rng(1).integers(0, 255, (24, 80, 3), np.uint8)
        self.assertIsNone(morph.cut(noise, "привет"))              # под словом картинка: не трогаем
        self.assertIsNone(morph.cut(np.full((24, 80, 3), 40, np.uint8), "привет"))

    def test_kinds(self):
        a, b, typo = (morph.cut(shot(w), w) for w in ("ghbdtn", "привет", "првиет"))
        for kind in morph.LONG:
            for was in (a, typo):
                show = morph.Show(kind, was, b)
                first = last = None
                for n in range(24):
                    image = QImage(200, 90, QImage.Format_ARGB32_Premultiplied)
                    image.fill(0)
                    p = QPainter(image)
                    p.translate(30, 30)
                    show.draw(p, n / 23 * show.long)
                    p.end()
                    first, last = first or image, image
                self.assertNotEqual(first, last, kind)
                ink = lambda i: sum(i.pixelColor(x, y).alpha() for x in range(200) for y in range(0, 90, 2))
                self.assertGreater(ink(last), 2000, kind)
        self.assertEqual(morph.Show("swap", typo, b).pairs[0], [0, 1, 3, 2, 4, 5])      # переехали только две буквы

    def test_guard_waits_for_veil(self):
        """Сторож: снял, исправил, отпустил клавиши и только потом анимация. Не вышло снять — капля."""
        did = []

        class Board:
            def front(self): return 7
            def erase(self, n): did.append(("erase", n))
            def put(self, w): did.append(("put", w))
            def tap(self, *a): did.append(("tap",))
            def switch(self, lang): pass
            def current(self): return "ru"
            def held(self): return False, False
            def of(self, lang): return 1
            def sign(self, *a): return " "
            def down(self, *a): return False

        class Veil:
            good = True
            def before(self, was, now): did.append(("before", was)); return "снимок" if self.good else None
            def wait(self, now): did.append(("wait", now)); return 1, 2, 3, 4
            def after(self, shot, now, place): did.append(("after", place))
        g = guard.Guard(board=Board())
        g.veil, g.known, bare = Veil(), (True, True), []
        g.bare.connect(lambda a, b: bare.append((a, b)))
        for good in (True, False):
            did.clear()
            g.veil.good, g.hold, g.held = good, True, [(0x20, 57, False, False, ())]
            g.do_fix("ghbdtn", ("привет", False), [], " ", 7)
            self.assertEqual([d[0] for d in did], ["before", "erase", "put", "wait", "put", "after"] if good else ["before", "erase", "put", "put"])
        self.assertEqual(bare, [("ghbdtn", "привет")])

    def test_veil(self):
        """Накладка целиком на подделанном экране: накрыла, показала, убралась. Чужое не держит."""
        screen = {"now": shot("ghbdtn")}
        settings = {"layout_show": "spark"}
        veil = morph.Veil(lambda: settings)
        spot = lambda words: (100, 100, screen["now"].shape[1], screen["now"].shape[0])
        with mock.patch.object(widgets, "_still", False), mock.patch.object(morph, "snap", lambda box: screen["now"].copy()), mock.patch.object(veil, "where", spot), mock.patch.object(veil, "hide_from_camera", lambda on: None), \
                mock.patch.object(morph.system, "rect", lambda w: (veil.x(), veil.y(), veil.width(), veil.height())):
            def work():
                got = veil.before("ghbdtn", "привет")
                screen["now"] = shot("привет")
                veil.after(got, "привет", spot("привет"))
            for turn in range(2):
                screen["now"] = shot("ghbdtn")
                thread = threading.Thread(target=work)
                thread.start()
                end, seen = time.time() + 4, False
                while time.time() < end:
                    app.processEvents()
                    if veil.show_ is not None and not seen:
                        seen = True
                        veil.grab()
                        if turn:
                            screen["now"] = shot("другое")                # строка уехала: сразу показываем настоящее
                            left = time.time()
                    if seen and not veil.isVisible():
                        break
                    time.sleep(.004)
                self.assertTrue(seen)
                self.assertFalse(veil.isVisible())
                if turn:
                    self.assertLess(time.time() - left, .4)
            settings["layout_show"] = "drop"
            self.assertIsNone(veil.before("ghbdtn", "привет"))


if __name__ == "__main__":
    unittest.main()
