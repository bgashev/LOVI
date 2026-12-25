"""Новое в чтении нот: выпрямление изогнутого листа, бледная октава, отменённые знаки при ключе."""
import types
import unittest

import numpy as np
from PIL import Image

from lovi.omr import unbend
from lovi.omr.reader import signs
from test_omr_signs import page, put


def staves(bend=0.0):
    """Белый лист с пятью станами; bend — на сколько точек середина линеек ушла вниз."""
    data = np.full((1100, 800), 255, np.uint8)
    x = np.arange(60, 740)
    drop = np.round(bend * np.sin(np.pi * (x - 60) / 680)).astype(int)
    for top in range(120, 1000, 180):
        for line in range(5):
            data[top + line * 12 + drop, x] = data[top + line * 12 + drop + 1, x] = 30
        for spot in range(100, 720, 60):
            data[top + 14:top + 24, spot:spot + 13] = 20
    return Image.fromarray(data)


def waviness(image):
    data = np.asarray(image) < 128
    first = [np.flatnonzero(data[100:, x])[0] for x in range(80, 720, 20) if not data[100:, x][14:20].all()]
    return float(np.std(first))


class Bent(unittest.TestCase):
    def test_bent_lines_become_straight(self):
        bent = staves(9)
        self.assertGreater(waviness(bent), 2)
        self.assertLess(waviness(unbend.straight(bent)), 1.2)

    def test_straight_page_is_left_alone(self):
        flat = staves()
        self.assertLess(np.abs(np.asarray(unbend.straight(flat)).astype(int) - np.asarray(flat)).mean(), 3)


class Faint(unittest.TestCase):
    def draw(self, dots):
        grey = np.full((800, 600), 250, np.uint8)
        grey[300:306, 50:550] = 10                      # чтобы на листе были и настоящие чернила
        grey[300:420, 560:580] = 10
        for x in dots:
            grey[59:61, x:x + 3] = 205                  # бледнее порога чернил
        return grey

    def look(self, grey):
        rd, mask = page((100, 0), (400, 0)), grey < 160
        mask[52:70, 38:50] = True                       # «8»
        for x in (80, 200, 280, 400, 480):
            put(rd, "note_quarter", x, 95, pos=5)
        signs.octaves(rd, mask, signs.faint(grey, 10.0), grey)
        return [s for s in rd.layout.syms if s.cls == "octave_8a"]

    def test_pale_dots_are_an_octave(self):
        found = self.look(self.draw(range(56, 520, 6)))
        self.assertEqual(len(found), 1)
        self.assertGreater(found[0].box[2], 480)

    def test_letters_are_not(self):
        random = np.random.default_rng(1)
        self.assertEqual(self.look(self.draw(np.cumsum(random.integers(4, 13, 50)) + 56)), [])


class Keys(unittest.TestCase):
    def sheet(self, second):
        """Две строки по стану; second — ключевые знаки во второй (None — напечатан голый ключ)."""
        syms = []
        front = signs.front
        for k in range(2):
            for bar in range(3):
                syms.append(front.Sym(i=len(syms), cls="measure", post={}, p=1.0, n=1, box=(bar * 200, 100 + k * 200, bar * 200 + 200, 140 + k * 200), staff=k, bar=bar))
        made = [front.Staff(bars=[k * 3, k * 3 + 1, k * 3 + 2], sp=10, y0=100 + k * 200, y1=140 + k * 200, x0=0, x1=600, system=k) for k in range(2)]
        layout = front.Layout(syms=syms, staves=made, systems=[front.System(staves=[k], columns=[[0, 1, 2]]) for k in range(2)], sp=10, width=600, height=500)
        rd = types.SimpleNamespace(layout=layout, tok={})
        for k in range(2):
            for bar in range(3):
                head = {"real": {"p": 1.0}, "cls": {"v": "measure"}, "key": {"v": (-3 if k == 0 else second) if bar == 0 else None, "p": 1.0}, "clef": {"v": "G2" if bar == 0 else None}}
                rd.tok[k * 3 + bar] = head
        for bar in range(3):
            put(rd, "note_quarter", bar * 200 + 120, 120, staff=0, pos=0)
            rd.layout.syms[-1].bar = bar
        return rd

    def test_bare_clef_after_naturals_cancels_the_key(self):
        rd = self.sheet(None)
        put(rd, "accid_natural", 395, 110, staff=0)
        rd.layout.syms[-1].bar = 1
        signs.cancelled(rd)
        self.assertEqual(rd.tok[2]["key"]["v"], 0)

    def test_printed_key_stays(self):
        rd = self.sheet(-3)
        signs.cancelled(rd)
        self.assertEqual([rd.tok[n]["key"]["v"] for n in range(6)], [-3, None, None, -3, None, None])

    def test_style_that_prints_the_key_once_is_not_touched(self):
        rd = self.sheet(None)
        signs.cancelled(rd)
        self.assertEqual(rd.tok[3]["key"]["v"], None)


if __name__ == "__main__":
    unittest.main()
