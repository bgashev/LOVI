"""Партитура редактора: правила записи, правки, файл, раскладка и звук."""
import os
import random
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6.QtWidgets import QApplication

APP = QApplication.instance() or QApplication([])

from lovi.analysis.score import arrange  # noqa: E402
from lovi.notation import derive, edit, model, paper, sound  # noqa: E402
from lovi.notation.model import Q, WHOLE  # noqa: E402
from test_score import result  # noqa: E402

NAMES = {WHOLE: "1", WHOLE // 2: "2", Q: "4", Q // 2: "8", Q // 4: "16", Q // 8: "32", Q // 16: "64"}


def shown(score, bar=0, staff=0, voice=0):
    return " ".join(("" if i.event else "r") + NAMES[i.base] + "." * i.dots + ("~" if i.tied else "")
                    for i in derive.bar(score, bar, staff, voice))


def score_of(*lengths, meter=(4, 4), bars=2):
    score, t = model.Score(bars=bars, meters=[(0, *meter)]), 0
    for d in lengths:
        if d > 0:
            edit.put(score, 0, 0, t, d, [model.spell(72, 0)])
        t += abs(d)
    return score


class Writing(unittest.TestCase):
    def test_rules(self):
        for lengths, meter, want in (
                ((Q // 2, Q, Q // 2, 2 * Q), (4, 4), "8 4 8 2"),                 # синкопа одной нотой
                ((Q, 2 * Q, Q), (4, 4), "4 2 4"),
                ((Q // 2, 3 * Q), (4, 4), "8 8~ 4~ 4. r8"),                      # середина такта видна
                ((3 * Q, 3 * Q), (4, 4), "2. 4~"),
                ((-Q // 2, Q // 2), (4, 4), "r8 8 r4 r2"),
                ((Q // 2,), (6, 8), "8 r4 r4."),
                ((3 * Q // 2,), (6, 8), "4. r4."),
                ((-Q, 2 * Q), (3, 4), "r4 2"),
                ((Q,), (3, 4), "4 r2")):
            self.assertEqual(shown(score_of(*lengths, meter=meter)), want, (lengths, meter))

    def test_beams(self):
        groups = lambda score: [i.beam for i in derive.bar(score, 0, 0, 0)]
        self.assertEqual(groups(score_of(*[Q // 2] * 8)), [1] * 4 + [2] * 4)
        self.assertEqual(groups(score_of(*[Q // 2] * 6, meter=(6, 8))), [1] * 3 + [2] * 3)
        self.assertEqual(groups(score_of(*[Q // 2] * 6, meter=(3, 4))), [1] * 6)
        self.assertEqual(groups(score_of(*[Q // 4] * 4, *[Q // 2] * 2, meter=(2, 4)))[:4], [1] * 4)

    def test_long_note_is_tied_over_the_bar(self):
        score = score_of(-3 * Q, 3 * Q)
        self.assertEqual((shown(score, 0), shown(score, 1)), ("r2 r4 4~", "2 r2"))


class Editing(unittest.TestCase):
    def test_tuplet_there_and_back(self):
        score = score_of(Q, Q)
        edit.tuplet(score, 0, 0, Q, Q)
        self.assertEqual([(e.t, e.d) for e in score.line(0, 0)], [(0, Q), (Q, Q // 3)])
        edit.untuplet(score, score.tuplets[0])
        self.assertEqual([(e.t, e.d) for e in score.line(0, 0)], [(0, Q), (Q, Q // 2)])

    def test_accidentals(self):
        score = model.Score(keys=[(0, -3, True)])
        e = edit.put(score, 0, 0, 0, Q, [model.spell(72, -3, True)])
        up = edit.half(score, e, e.pitches[0], 1)
        self.assertEqual((up.step, up.alter), ("C", 1))
        self.assertEqual((edit.respell(up).step, edit.respell(up).alter), ("D", -1))
        self.assertEqual(edit.half(score, e, model.spell(74, -3, True), 1), model.spell(75, -3, True))   # свой ми-бемоль

    def test_transpose_whole_piece_moves_key(self):
        score = model.from_arranged(arrange.arrange(result([("Куплет", "A", "Cm Ab Eb Bb")], key="Eb"), 5))
        key = score.keys[0]
        edit.transpose(score, None, 2)
        self.assertNotEqual(score.keys[0], key)
        self.assertEqual([m.text for m in score.marks if m.kind == "chord"], ["Dm", "Bb", "F", "C"])
        self.assertTrue(all(p.alter in (-1, 0, 1) for e in score.events for p in e.pitches))

    def test_bars_in_and_out(self):
        score = score_of(*[Q] * 8, bars=3)
        edit.insert_bars(score, 1)
        self.assertEqual([e.t // WHOLE for e in score.line(0, 0)], [0] * 4 + [2] * 4)
        edit.delete_bars(score, 1, 1)
        self.assertEqual([e.t for e in score.line(0, 0)], [k * Q for k in range(8)])

    def test_file_round_trip(self):
        score = model.from_arranged(arrange.arrange(result(), 6, flair=5), "Песня «Ä»", "Влад")
        edit.tuplet(score, 0, 1, 0, Q)
        edit.slur(score, {e.id for e in score.line(0, 0)[:4]})
        again = model.Score.parse(score.dump())
        self.assertEqual(again.snapshot(), score.snapshot())
        for bad in ("{}", '{"lovi":"notes","format":99}', "[]", "не json"):
            with self.assertRaises((ValueError, KeyError, AttributeError)):
                model.Score.parse(bad)

    def test_thousands_of_random_edits_keep_it_whole(self):
        """Что бы ни делали: голоса не накладываются, такты сходятся, отмена возвращает ровно то же."""
        rng = random.Random(7)
        score = model.Score(bars=6)
        for turn in range(2500):
            before = score.snapshot()
            t = rng.randrange(0, score.end, Q // 4)
            staff, voice = rng.randrange(2), rng.randrange(2)
            d = rng.choice((Q // 4, Q // 2, Q * 3 // 4, Q, Q * 3 // 2, 2 * Q, 3 * Q, 5 * Q))
            some = rng.choice(score.events) if score.events else None
            act = rng.randrange(14)
            if act < 5 or not some:
                x = score.tuplet_at(staff, voice, t)
                if x:
                    size = x.d // x.num
                    t, d = x.t + (t - x.t) // size * size, size
                edit.put(score, staff, voice, t, d, [model.spell(rng.randrange(40, 90), score.key_at(t)[0])])
            elif act == 5:
                edit.join(score, some, model.spell(rng.randrange(40, 90), 0))
            elif act == 6:
                edit.remove(score, {some.id: rng.choice((None, {some.pitches[0].midi}))})
            elif act == 7 and not score.tuplet_at(some.staff, some.voice, some.t):
                edit.resize(score, some, d)
            elif act == 8:
                edit.shift(score, some, t, staff, voice)
            elif act == 9 and some.d % 3 == 0 and some.d >= Q // 2:
                edit.tuplet(score, some.staff, some.voice, some.t, some.d)
            elif act == 10 and score.tuplets:
                edit.untuplet(score, rng.choice(score.tuplets))
            elif act == 11:
                piece = edit.copy(score, {e.id for e in rng.sample(score.events, min(4, len(score.events)))})
                edit.paste(score, piece, t - t % Q)
            elif act == 12:
                bar = rng.randrange(score.bars)
                rng.choice((lambda: edit.insert_bars(score, bar), lambda: score.bars > 4 and edit.delete_bars(score, bar, bar)))()
            elif act == 13:
                edit.slur(score, {e.id for e in rng.sample(score.events, min(3, len(score.events)))})
            if score.bars > 14:
                edit.delete_bars(score, 8, score.bars - 1)
            for s in (0, 1):
                for v in (0, 1):
                    line = score.line(s, v)
                    for a, b in zip(line, line[1:]):
                        self.assertLessEqual(a.end, b.t, (turn, act))
                    for bar in range(score.bars):
                        items = derive.bar(score, bar, s, v)
                        if items and not items[0].whole:
                            total = sum(i.d * i.tuplet.den / i.tuplet.num if i.tuplet else i.d for i in items)
                            self.assertAlmostEqual(total, score.size(bar), delta=Q / 12, msg=(turn, act, bar))
            if turn % 50 == 0:
                after = score.snapshot()
                score.restore(before)
                self.assertEqual(score.snapshot(), before)
                score.restore(after)
                paper.Layout(PRESS, score)


PRESS = paper.Press()


class Sheet(unittest.TestCase):
    def long(self, repeats=12):
        line = "Cm Ab Eb Bb " * 4
        return model.from_arranged(arrange.arrange(result([("Куплет", "A", line)] * repeats, bpm=100, key="Eb"), 6, flair=4))

    def test_edit_touches_only_its_line(self):
        score, press = self.long(4), paper.Press()
        paper.Layout(press, score)
        made = press.made
        e = score.line(0, 0)[40]
        edit.pitch_to(score, e, e.pitches[-1].midi, edit.half(score, e, e.pitches[-1], 1))
        paper.Layout(press, score)
        self.assertLessEqual(press.made - made, 1)

    def test_two_hundred_bars_stay_quick(self):
        score, press = self.long(), paper.Press()
        self.assertGreaterEqual(score.bars, 190)
        paper.Layout(press, score)
        e = score.line(0, 0)[400]
        spent = []
        for _ in range(5):
            e = edit.pitch_to(score, e, e.pitches[-1].midi, edit.half(score, e, e.pitches[-1], 1))
            start = time.perf_counter()
            paper.Layout(press, score)
            spent.append(time.perf_counter() - start)
        print(f"правка в пьесе на {score.bars} тактов: {min(spent) * 1000:.0f} мс")
        self.assertLess(min(spent), .15)

    def test_every_head_is_found(self):
        score = self.long(2)
        layout = paper.Layout(PRESS, score)
        for e in score.events:
            for k in range(len(e.pitches)):
                self.assertIsNotNone(layout.head(f"n{e.id}_0_{k}"), e)


class Mixer(unittest.TestCase):
    def test_plays_on_time(self):
        line = sound.notes(score_of(Q, Q))
        self.assertAlmostEqual(line[1][0], .6, 3)
        player = sound.Piano()
        try:
            key = player.key(.5, 60, .6)
            player.tones[key] = np.full((2, 4000), .3, np.float32)
            player.queue = [(1000, key)]
            made = np.frombuffer(player.mix(3000), "<i2").reshape(-1, 2)
            self.assertEqual(int(np.argmax(np.abs(made[:, 0]) > 0)), 1000)
            self.assertGreater(abs(int(np.frombuffer(player.mix(1000), "<i2")[0])), 5000)
        finally:
            player.shutdown()

    def test_dynamics(self):
        score = score_of(*[Q] * 8)
        score.marks = [model.Mark(0, "dynam", "p"), model.Mark(4 * Q, "dynam", "f")]
        line = sound.notes(score)
        self.assertLess(line[0][3] + .2, line[4][3])


if __name__ == "__main__":
    unittest.main()
