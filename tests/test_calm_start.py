"""Запуск принадлежит человеку: модели LOVI AI открываются, не задерживая окно."""
import os
import sys
import threading
import time
import unittest
from fractions import Fraction
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np

from lovi.llm import engine, hear, hearing

CHILD = """
import sys, time
sys.path.insert(0, {root!r})
from lovi.llm import hear, hearing
class Fake:
    def __init__(self, folder):
        if folder == "bad": raise hear.Failed("модель битая")
        end = time.monotonic() + .6
        while time.monotonic() < end: pass      # держит замок, как настоящая загрузка
    def __call__(self, audio):
        if audio.size == 1: sys.exit()
        if audio.size == 2: raise RuntimeError("не расслышал")
        return f"звук {{audio.size}} {{audio.sum():.0f}}"
hear.Recognizer = Fake
sys.exit(hearing.serve(sys.argv[1]))
"""


def child(folder):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [sys.executable, "-c", CHILD.format(root=root), str(folder)]


class Hearing(unittest.TestCase):
    def test_window_lives_while_model_opens(self):
        with mock.patch.object(hearing, "command", child):
            made = []
            thread = threading.Thread(target=lambda: made.append(hearing.opened("ok")))
            worst, last = 0, time.monotonic()
            thread.start()
            while thread.is_alive():
                time.sleep(.002)
                now = time.monotonic()
                worst, last = max(worst, now - last), now
            model = made[0]
            self.assertIsInstance(model, hearing.Far)
            self.assertLess(worst, .4)
            self.assertEqual(model(np.ones(5, np.float32)), "звук 5 5")
            with self.assertRaises(hear.Failed):
                model(np.ones(2, np.float32))
            self.assertEqual(model(np.ones(4, np.float32)), "звук 4 4")     # одна неудача не рвёт работу
            model.process.kill()
            model.process.wait()
            self.assertEqual(model(np.ones(3, np.float32)), "звук 3 3")     # процесс упал — поднялся снова
            process = model.process
            model.close()
            process.wait(5)

    def test_trouble_is_told(self):
        with mock.patch.object(hearing, "command", child):
            with self.assertRaisesRegex(hear.Failed, "битая"):
                hearing.opened("bad")

    def test_without_process_listens_here(self):
        with mock.patch.object(hearing, "command", lambda folder: ["/нет/такой/программы"]), \
                mock.patch.object(hear, "Recognizer", lambda folder: "своя"):
            self.assertEqual(hearing.opened("x"), "своя")


class Stuck(unittest.TestCase):
    def test_hung_engine_is_let_go_at_once(self):
        server = engine.Server()
        import subprocess
        server.process = subprocess.Popen([sys.executable, "-c", "import time,signal\n"
                                           "signal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(60)"])
        time.sleep(.3)
        began = time.monotonic()
        server.let_go()
        self.assertLess(time.monotonic() - began, 1.5)
        self.assertFalse(server.alive)


class Square(unittest.TestCase):
    """Ложные триоли от цифр аппликатуры."""

    def bar(self, kinds):
        from lovi.omr.reader import square, write
        from lovi.omr.reader.vocab import TUPLETS
        order, at = [], Fraction(0)
        for typ, tup, sure in kinds:
            odds = [0.0] * len(TUPLETS)
            odds[TUPLETS.index(tup)] = sure
            e = write.Event(x=0, kind="note", typ=typ, tup=tup, onset=float(at), onset_p=1.0, dist={"tup": odds})
            at += write._duration(typ, 0, tup)
            order.append(e)
        return order, lambda bar: square.straighten(order, Fraction(bar), write._duration)

    def test_false_triplet_goes(self):
        order, go = self.bar([("16th", "3/2", .7), ("16th", "3/2", .8)] + [("16th", "none", .9)] * 4)
        self.assertTrue(go(Fraction(3, 2)))
        self.assertEqual([e.tup for e in order], ["none"] * 6)
        self.assertEqual([e.onset for e in order], [0, .25, .5, .75, 1, 1.25])

    def test_true_triplet_stays(self):
        order, go = self.bar([("eighth", "3/2", .8)] * 3 + [("quarter", "none", .9)] * 3)
        self.assertFalse(go(4))
        self.assertEqual(order[0].tup, "3/2")

    def test_sure_triplet_is_not_argued_with(self):
        order, go = self.bar([("eighth", "3/2", .99)] * 3 + [("eighth", "none", .9)] * 5)
        self.assertFalse(go(4))

    def test_only_false_group_goes(self):
        order, go = self.bar([("eighth", "3/2", .9)] * 3 + [("quarter", "none", .9)]
                             + [("eighth", "3/2", .6)] * 2 + [("quarter", "none", .9)])
        self.assertTrue(go(4))
        self.assertEqual([e.tup for e in order], ["3/2"] * 3 + ["none"] * 4)


if __name__ == "__main__":
    unittest.main()
