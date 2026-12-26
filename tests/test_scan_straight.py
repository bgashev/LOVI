"""Лист ровный, даже когда край потерян, рука дёрнулась или бумага мятая; серия и крупный кусок не двоят буквы."""
import io
import os
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PySide6.QtWidgets import QApplication
from scipy import ndimage

from lovi.omr import leaf, paper, rows
from lovi.omr import session as notes
from lovi.scan import eye, flat, session, stack

APP = QApplication.instance() or QApplication([])
WIDE, HIGH = 1000, 1414
QUAD = np.array([(.13, .09), (.88, .11), (.93, .92), (.07, .90)])


def letters(seed=1, blocks=True):
    """Страница слов: абзацы с отступами и рваным правым краем."""
    rng, page = np.random.default_rng(seed), Image.new("L", (WIDE, HIGH), 248)
    pen, font = ImageDraw.Draw(page), ImageFont.load_default(19)
    for n, y in enumerate(range(110, 1300, 30)):
        if blocks and n % 7 == 6:
            continue
        x, end, line = 90 + 30 * (n % 7 == 0), 900 - int(rng.integers(0, 260)), ""
        while font.getlength(line) < end - x - 60:
            line += "".join(rng.choice(list("aeinorstlcdumhp"), int(rng.integers(2, 9)))) + " "
        pen.text((x, y), line, font=font, fill=30)
    return page


def staves():
    page = Image.new("L", (WIDE, HIGH), 248)
    pen, rng = ImageDraw.Draw(page), np.random.default_rng(2)
    for y in range(120, 1250, 130):
        for k in range(5):
            pen.line((80, y + k * 9, 920, y + k * 9), fill=30, width=2)
        for x in range(150, 900, 41):
            spot = y + int(rng.integers(0, 9)) * 4
            pen.ellipse((x, spot, x + 12, spot + 9), fill=20)
            pen.line((x + 12, spot + 4, x + 12, spot - 26), fill=20, width=2)
    return page


def shoot(page, quad=QUAD, bend=lambda u, v: 0 * u, size=(1200, 1600)):
    """(снимок на тёмном столе, где на нём какая высота листа). bend — на сколько точка листа съехала вниз, в долях."""
    back = np.linalg.inv(np.append(paper.solve(np.array(quad) * size, (1, 1)), 1).reshape(3, 3))
    y, x = np.mgrid[:size[1], :size[0]].astype(float)
    w = back[2, 0] * x + back[2, 1] * y + back[2, 2]
    u, low = (back[0, 0] * x + back[0, 1] * y + back[0, 2]) / w, (back[1, 0] * x + back[1, 1] * y + back[1, 2]) / w
    v = low.copy()
    for _ in range(12):
        v = low - bend(np.clip(u, 0, 1), np.clip(v, 0, 1))
    inside = (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1)
    data = ndimage.map_coordinates(np.asarray(page, float), [v.clip(0, 1) * (HIGH - 1), u.clip(0, 1) * (WIDE - 1)], order=1)
    data = np.where(inside, data, 62) + np.random.default_rng(1).normal(0, 2, data.shape)
    return Image.fromarray(data.clip(0, 255).astype(np.uint8)).convert("RGB"), np.where(inside, v, np.nan)


def waves(photo, truth, quad, **more):
    """Насколько строки готовой страницы не ровны, в процентах её высоты (худшие 5 %)."""
    lay = flat.settle(photo, quad, flat.size_of(photo, quad), **more)
    x, y = lay.at(*np.meshgrid(np.linspace(.03, .97, 200), np.linspace(.03, .97, 260)))
    seen = ndimage.map_coordinates(np.nan_to_num(truth, nan=-9), [y, x], order=0, cval=-9)
    seen = np.where(seen < 0, np.nan, seen)
    return 100 * float(np.nanpercentile(np.abs(seen - np.nanmedian(seen, 1, keepdims=True)), 95))


lift = lambda u, v: -.12 * v ** 1.5 * (1 - u) ** 2                 # приподнят левый низ, как на скане Влада
crease = lambda u, v: .012 * np.sin(7 * u + 3 * v) + .008 * np.sin(4 * u - 9 * v)


class Edge(unittest.TestCase):
    def test_lost_edge_does_not_fly_away(self):
        """Раньше на потерянной половине края кривая уходила на четверть листа."""
        rng, t = np.random.default_rng(4), np.linspace(-.97, .97, flat.SAMPLES)
        worst = []
        for _ in range(200):
            true = rng.uniform(-.02, .02) * (1 - t ** 2) + rng.uniform(-.006, .006) * np.sin(3 * t)
            trust, gone = np.ones(len(t)), int(.45 * len(t))
            place, side = true + rng.normal(0, .0008, len(t)), rng.random() < .5
            cut = slice(0, gone) if side else slice(-gone, None)
            trust[cut], place[cut] = 0, rng.uniform(-.05, .05, gone)
            worst.append(np.abs(flat.curve(place, trust) - true).max())
        self.assertLess(np.median(worst), .012)
        self.assertLess(max(worst), .035)

    def test_edge_of_the_photo_is_not_the_edge_of_the_paper(self):
        photo, _ = shoot(letters())
        cut = photo.crop((190, 0, 1200, 1600))              # лист слева не влез
        quad = (QUAD * [1200, 1600] - [190, 0]) / [1010, 1600]
        self.assertLess(flat.sides(cut, np.clip(quad, 0, 1))[1][2], .5)
        self.assertGreater(flat.sides(photo, QUAD)[1][2], .9)


class Rows(unittest.TestCase):
    def test_bent_and_creased(self):
        for name, page in (("буквы", letters()), ("ноты", staves())):
            for bend in (lift, crease):
                photo, truth = shoot(page, bend=bend)
                self.assertLess(waves(photo, truth, QUAD), .45, name)

    def test_old_frame_is_forgiven(self):
        """Рамка стоит мимо листа на 3 %: строки всё равно ровные."""
        photo, truth = shoot(letters(), bend=lift)
        self.assertLess(waves(photo, truth, np.clip(QUAD + [.03, .012], 0, 1)), 1)

    def test_flat_scan_is_not_touched(self):
        for page in (letters(), letters(3, False), staves()):
            page = page.convert("RGB")
            self.assertIs(flat.settle(page, flat.WHOLE, page.size, bend=False).move, None)
            made, quad = flat.sheet(page)
            self.assertIsNone(quad)
            self.assertEqual(made.tobytes(), page.tobytes())

    def test_picture_is_not_text(self):
        data = ndimage.gaussian_filter(np.random.default_rng(3).normal(0, 1, (900, 760)), 40)
        page = np.full((HIGH, WIDE), 248.)
        page[200:1100, 120:880] = 40 + 180 * (data - data.min()) / np.ptp(data)
        self.assertIsNone(rows.level(rows.ink(Image.fromarray(page.astype(np.uint8)))))

    def test_margins_stand_up(self):
        page = letters()
        leaned = page.transform(page.size, Image.AFFINE, (1, .05, -.05 * HIGH / 2, 0, 1, 0), Image.BICUBIC, fillcolor=248)
        self.assertIsNone(rows.lean(rows.ink(page)))
        self.assertAlmostEqual(rows.lean(rows.ink(leaned))[0], -.05 * HIGH / WIDE, delta=.012)

    def test_lying_sheet_comes_out_upright(self):
        photo, _ = shoot(staves(), bend=lift)
        lying = photo.transpose(Image.ROTATE_90)
        made, quad = flat.sheet(lying)
        self.assertIsNotNone(quad)
        self.assertGreater(made.height, made.width)
        straight = np.asarray(flat.sheet(photo)[0].convert("L").resize((300, 424)), float)
        self.assertGreater(np.corrcoef(straight.ravel(), np.asarray(made.convert("L").resize((300, 424)), float).ravel())[0, 1], .6)


def jpeg(image):
    out = io.BytesIO()
    image.save(out, "JPEG", quality=92)
    return out.getvalue()


class Jerk(unittest.TestCase):
    def work(self, kind):
        self.home = mock.patch.dict(os.environ, {"LOVI_DATA": tempfile.mkdtemp()})
        self.home.start()
        self.addCleanup(self.home.stop)
        work, told = kind(), []
        self.addCleanup(work.close)
        work.tell = told.append
        return work, told

    def test_frame_from_the_past_is_checked(self):
        """Сеть лист на снимке не узнала, а рамка живого кадра уже не там: просим повторить, а не тянем страницу за угол."""
        for kind in (session.Session, notes.Session):
            work, told = self.work(kind)
            photo, _ = shoot(letters() if kind is session.Session else staves())
            with mock.patch.object(leaf, "find", return_value=None), mock.patch.object(leaf, "near", return_value=None):
                work.given = np.clip(QUAD + [.12, .07], 0, 1)
                work.take(photo)
                self.assertEqual((len(work.pages), told[-1]), (0, {"t": "again", "hint": "hold"}))
                work.given = QUAD
                work.take(photo)
                self.assertEqual(len(work.pages), 1)            # а верной рамке верим

    def test_sheet_is_found_next_to_the_old_frame(self):
        photo, _ = shoot(letters())
        quad = leaf.near(photo, np.clip(QUAD + [.05, -.03], 0, 1))
        self.assertLess(np.abs(quad - QUAD).max(), .02)
        self.assertIsNone(leaf.near(Image.new("RGB", (1200, 1600), (70, 60, 50)), QUAD))

    def test_second_frame_travels_with_the_photo(self):
        work, _ = self.work(session.Session)
        work.photos = mock.Mock()
        work.got_spare(b"2")
        work.got_photo(b"1")
        work.got_photo(b"3")
        self.assertEqual([c.args[0] for c in work.photos.put.call_args_list], [(b"1", b"2"), (b"3", None)])


    def test_foggy_piece_is_asked_for_and_pasted(self):
        work, told = self.work(session.Session)
        sharp = letters(5)
        data = np.asarray(sharp, np.float32)
        mask = np.zeros(data.shape, np.float32)
        mask[500:860, 90:560] = 1
        mask = ndimage.gaussian_filter(mask, 8)
        page = Image.fromarray((data * (1 - mask) + ndimage.uniform_filter1d(data, 11, axis=1) * mask).astype(np.uint8))
        photo, _ = shoot(page, size=(1800, 2400))
        work.given = QUAD
        work.take(photo)
        self.assertEqual([m["t"] for m in told], ["page", "fix"])
        self.assertIs(work.fixing, work.pages[0])
        x0, y0, x1, y1 = told[-1]["spots"][0][:4]
        self.assertLess(abs((x0 + x1) / 2 - .325) + abs((y0 + y1) / 2 - .48), .15)
        corners = np.array([(0, 380), (720, 385), (715, 930), (5, 925)], float)
        work.mend(sharp.convert("RGB").transform((1800, 1360), Image.PERSPECTIVE, paper.solve(corners, (1800, 1360)), Image.BICUBIC))
        self.assertIsNone(work.fixing)
        self.assertEqual((work.pages[0].spots, told[-1]), ([], {"t": "fix", "spots": []}))


class Sharp(unittest.TestCase):
    def setUp(self):
        self.page = letters(5).resize((1500, 2121), Image.LANCZOS)
        self.data = np.asarray(self.page, np.float32)

    def smear(self, box, size=15):
        """Смазать кусок (доли листа) вбок."""
        soft = ndimage.uniform_filter1d(self.data, size, axis=1)
        mask, (high, wide) = np.zeros(self.data.shape, np.float32), self.data.shape
        mask[int(box[1] * high):int(box[3] * high), int(box[0] * wide):int(box[2] * wide)] = 1
        mask = ndimage.gaussian_filter(mask, 12)
        return self.data * (1 - mask) + soft * mask

    def off(self, image, box):
        high, wide = self.data.shape
        cut = np.s_[int(box[1] * high):int(box[3] * high), int(box[0] * wide):int(box[2] * wide)]
        mine = np.asarray(image.convert("L"), np.float32)        # точка-другая вбок глазу не видна
        return min(float(np.abs(np.roll(mine, k, 1) - self.data)[cut].mean()) for k in range(-3, 4))

    def test_best_pieces_of_two_frames(self):
        top, low = (0, 0, 1, .5), (0, .5, 1, 1)
        one = Image.fromarray(self.smear(top).astype(np.uint8)).convert("RGB")
        two = Image.fromarray(self.smear(low).astype(np.uint8)).convert("RGB")
        two = two.transform(two.size, Image.AFFINE, (1, .004, 9, -.004, 1, -6), Image.BICUBIC, fillcolor=(248, 248, 248))
        made, share = stack.merge([one, two])
        box = .1, .1, .85, .4
        self.assertGreater(share, .15)
        self.assertLess(self.off(made, box), .5 * self.off(one, box))
        self.assertLess(self.off(made, (.1, .6, .85, .9)), 3)             # где и так чётко, ничего не поменялось

    def test_another_page_is_not_mixed_in(self):
        one = Image.fromarray(self.smear((0, 0, 1, .5)).astype(np.uint8)).convert("RGB")
        other = letters(9).resize(one.size, Image.LANCZOS).convert("RGB")
        self.assertEqual(stack.merge([one, other])[1], 0)

    def test_fog_is_seen_in_one_direction(self):
        spot = .1, .35, .6, .6
        page = Image.fromarray(self.smear(spot).astype(np.uint8))
        self.assertEqual(eye.foggy(eye.fog(paper.grey(self.page, 1100))), [])
        found = eye.foggy(eye.fog(paper.grey(page, 1100)))
        self.assertEqual(len(found), 1)
        self.assertLess(np.abs(np.array(found[0][:4]) - spot).max(), .17)

    def test_close_shot_lands_in_its_place(self):
        spot = .1, .35, .6, .6
        page = Image.fromarray(self.smear(spot).astype(np.uint8)).convert("RGB")
        corners = np.array([(.02, .28), (.72, .29), (.71, .66), (.03, .65)]) * self.page.size
        close = self.page.convert("RGB").transform((1600, 1200), Image.PERSPECTIVE, paper.solve(corners, (1600, 1200)), Image.BICUBIC)
        close = Image.fromarray((np.asarray(close, float) * [.85, .8, .72]).astype(np.uint8))
        made, share = stack.close(page, close, spot)
        box = .15, .4, .55, .55
        self.assertLess(self.off(made, box), .6 * self.off(page, box))
        self.assertLess(self.off(made, (.1, .75, .85, .9)), 1)
        self.assertIsNone(stack.close(page, letters(11).crop((100, 300, 800, 800)).resize((1400, 1000)).convert("RGB"), spot))


if __name__ == "__main__":
    unittest.main()
