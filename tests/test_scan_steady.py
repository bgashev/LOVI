"""Рамка сканера не дёргается под фонариком, а «Готово» на телефоне отпускает его сразу."""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtWidgets import QApplication, QWidget

from lovi.omr import leaf, paper, reading, session as notes
from lovi.scan import desk, session as papers

APP = QApplication.instance() or QApplication([])
HERE = os.path.dirname(os.path.abspath(__file__))
PAGE = os.path.join(HERE, "..", "lovi", "omr", "camera.html")
QUAD = np.array([(.15, .15), (.855, .152), (.857, .897), (.14, .897)])
WIDE, HIGH = 540, 720


def torch(count=40):
    """[(кадр 180×240, где лист)] — серый лист на бежевом столе; фонарик светит пятном, рука чуть дрожит."""
    yy, xx = np.mgrid[:HIGH, :WIDE]
    light = np.exp(-(((xx / WIDE - .5) / .62) ** 2 + ((yy / HIGH - .5) / .72) ** 2))[..., None]
    rng, made = np.random.default_rng(5), []
    for n in range(count):
        quad = QUAD + [.0035 * np.sin(n * .31), .0035 * np.sin(n * .27 + 2)]
        mask = Image.new("L", (WIDE, HIGH), 0)
        ImageDraw.Draw(mask).polygon([tuple(p) for p in quad * [WIDE, HIGH]], fill=255)
        ink = Image.new("L", (WIDE, HIGH), 255)
        pen, (x0, y0) = ImageDraw.Draw(ink), quad[0] * [WIDE, HIGH]
        for row in range(22):
            pen.line((x0 + 50, y0 + 60 + row * 19, x0 + 310, y0 + 60 + row * 19), fill=120, width=3)
        cover = np.asarray(mask, np.float32)[..., None] / 255
        image = (np.array([214, 206, 188]) * (1 - cover) + np.array([204, 208, 214]) * np.asarray(ink, np.float32)[..., None] / 255 * cover) * light
        image += rng.normal(0, 3, image.shape)
        made.append((Image.fromarray(image.clip(0, 255).astype(np.uint8)).resize((180, 240), Image.BOX), quad))
    return made


def node(source, folder, name="steps.js"):
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as file:
        file.write(source)
    return path


class Steady(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = torch()

    def check(self, seen):
        off = [np.abs(np.array(q) - true).max() for q, (_, true) in zip(seen, self.frames) if q is not None]
        self.assertGreater(len(off), len(self.frames) - 4)
        self.assertLess(max(off), .015)             # раньше рамка уходила по столу на 5–9 % кадра

    def test_computer(self):
        self.check([leaf.look(image)["quad"] for image, _ in self.frames])

    @unittest.skipUnless(shutil.which("node"), "нет Node")
    def test_phone(self):
        from test_scan_edges import on_phone
        self.check(on_phone([image for image, _ in self.frames]))

    @unittest.skipUnless(shutil.which("node"), "нет Node")
    def test_frame_glides(self):
        """То, что видит человек: рамка на лежащем листе стоит, на ходу едет без рывков, одинокий промах и моргание сети её не дёргают."""
        page = open(PAGE, encoding="utf-8").read()
        cut = lambda a, b: page[page.index(a):page.index(b, page.index(a))]
        source = """
let clock = 0; const performance = {now:() => clock};
let goal = null, speed = null, quad = null, pace = null, share = 0, fixing = false, shooting = false, seenAt = 0, still = 0, trail = [], calm = false, calmAt = 0, can = false, canAt = 0, holdOff = 0, doubt = 0, auto = false;
const hint = () => {}, shoot = () => {}, mix = (a, b, k) => a + (b - a) * k;
""" + cut("function ahead(now)", "function paint(now)") + cut("let mark = null", "async function frames(") + """
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, noise = s => (rnd() + rnd() + rnd() - 1.5) * s;
const base = [[.2,.15],[.8,.16],[.82,.85],[.18,.84]];
function run(place, miss) {
  goal = speed = quad = pace = mark = null; seenAt = clock; const rows = [];
  for (let f = 0; f < 420; f++) { clock += 1000 / 60;
    if (f % 4 === 0) { const kind = miss(f), at = place(f); follow(kind === "blink" ? null : base.map((p, i) => [p[0] + at + noise(.008) + (kind === "jump" && i === 1 ? .2 : 0), p[1] + noise(.008)])); }
    if (goal) { pull(ahead(clock), 1 / 60, 420, 41); rows.push([place(f), quad.map(p => p.slice())]); } else rows.push(null); }
  return rows.slice(90);
}
const step = rows => { let top = 0; for (let n = 2; n < rows.length; n++) for (let i = 0; i < 4; i++) for (let j = 0; j < 2; j++) top = Math.max(top, Math.abs(rows[n][1][i][j] - 2 * rows[n-1][1][i][j] + rows[n-2][1][i][j])); return top; };
const roam = rows => Math.max(...[0,1,2,3].flatMap(i => [0,1].map(j => { const v = rows.map(r => r[1][i][j]); return Math.max(...v) - Math.min(...v); })));
const lag = rows => Math.max(...rows.map(r => Math.abs(r[1].reduce((s, p) => s + p[0], 0) / 4 - .5 - r[0])));
const calmed = run(() => 0, () => ""), moved = run(f => .1 * Math.sin(f / 60 * 2.2), () => ""), hurt = run(() => 0, f => f % 60 === 0 ? "jump" : f % 100 > 80 ? "blink" : "");
console.log(JSON.stringify({calm:roam(calmed), jerk:step(calmed), moveJerk:step(moved), lag:lag(moved), hurt:hurt.every(Boolean) ? roam(hurt) : 9}));
"""
        with tempfile.TemporaryDirectory() as folder:
            got = json.loads(subprocess.run(["node", node(source, folder)], capture_output=True, text=True, check=True, timeout=60).stdout)
        self.assertLess(got["calm"], .007, got)           # сеть шумит на ±0,012, рамка гуляет меньше чем на 0,7 % кадра
        self.assertLess(got["jerk"], .0006, got)
        self.assertLess(got["moveJerk"], .0030, got)
        self.assertLess(got["lag"], .035, got)
        self.assertLess(got["hurt"], .010, got)

    def test_new_place_is_noticed(self):
        """Лист переложили: рамка сразу на новом месте, а не держится за пустой стол."""
        for shift in (0, 26):
            image, quad = self.frames[3]
            moved = Image.fromarray(np.roll(np.asarray(image), (0, -shift), (0, 1)))
            self.assertLess(np.abs(leaf.look(moved)["quad"] - quad + [shift / 180, 0]).max(), .015)

    def test_breath_does_not_reset_the_ring(self):
        watch = paper.Watcher()
        self.assertEqual([watch.steady(s) for s in (.005, .006, .005, .02, .006)], [True] * 5)
        self.assertFalse(any([watch.steady(.2) for _ in range(3)]))


@unittest.skipUnless(shutil.which("node"), "нет Node")
class Phone(unittest.TestCase):
    def play(self, steps):
        with tempfile.TemporaryDirectory() as folder:
            made = subprocess.run(["node", os.path.join(HERE, "phone_page.js"), PAGE, node(steps, folder)], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(made.returncode, 0, made.stderr)
        return json.loads(made.stdout)

    def test_done_frees_the_phone_at_once(self):
        out = self.play("""const out = [];
            got({t:"page", n:1, img:""}); done(); done(); out.push([screen(), told("done")]);
            beat(); out.push(told("done")); got({t:"rest"}); beat(); out.push([screen(), told("done")]);
            await more(); out.push(screen()); return out;""")
        self.assertEqual((out[0][0]["lit"], out[0][0]["covered"], out[0][1]), (0, True, 1))      # двойное нажатие — одно «Готово»
        self.assertEqual((out[1], out[2][1]), (2, 2))                   # повторяет, пока компьютер не услышал
        self.assertEqual((out[3]["lit"], out[3]["covered"]), (1, False))        # вернулись доснять

    def test_photo_on_the_way_is_not_lost(self):
        out = self.play("""const out = [];
            shoot(); done(); await sleep(250); out.push([screen().lit, told("done")]);
            wire.onclose(); beat(); got({t:"ok"}); await sleep(10); out.push(sent.filter(m => m.photo === 3).length, told("done"));
            got({t:"got"}); out.push(told("done")); got({t:"again", hint:"blur"}); out.push(screen().title);
            got({t:"end"}); out.push(screen()); return out;""")
        self.assertEqual(out[0], [0, 0])
        self.assertEqual(out[1:4], [2, 0, 1])           # связь оборвалась: снимок ушёл снова, «Готово» — только после него
        self.assertEqual(out[4], "Последний лист не вышел")
        self.assertEqual((out[5]["gone"], out[5]["lit"]), (True, 0))

    def test_burst_keeps_the_sharpest_frame(self):
        """Кадры серии отличаются резкостью: уходит самый чёткий, а смаз в одну сторону чётким не считается."""
        out = self.play("""const grid = (sx, sy) => { const d = new Uint8ClampedArray(128 * 128 * 4);
              for (let y = 0; y < 128; y++) for (let x = 0; x < 128; x++) d[(y * 128 + x) * 4 + 1] = 128 + 60 * Math.sin(x * sx) + 60 * Math.sin(y * sy); return {data:d}; };
            const mark = (sx, sy) => crisp({getImageData: () => grid(sx, sy)}, 3000, 4000);
            const sharp = mark(1.2, 1.2), soft = mark(.3, .3), side = mark(1.2, .2);
            view.currentTime = 0; let n = 0; const shots = [soft, side, sharp, soft, side, soft];
            const timer = setInterval(() => { view.currentTime++; }, 15), one = await burst(); clearInterval(timer);
            return [sharp > 2 * soft, sharp > 2 * side, one.width];""")
        self.assertEqual(out, [True, True, 3000])


class Shake(unittest.TestCase):
    def test_smear_is_seen_in_both_directions(self):
        page = Image.new("L", (1200, 1700), 245)
        pen, rng = ImageDraw.Draw(page), np.random.default_rng(3)
        for top in range(140, 1500, 190):
            for line in range(5):
                pen.line((90, top + line * 14, 1110, top + line * 14), fill=20, width=2)
            for x in range(140, 1090, 46):
                y = top + int(rng.integers(0, 9)) * 7
                pen.ellipse((x, y - 6, x + 17, y + 6), fill=15)
                pen.line((x + 16, y, x + 16, y - 46), fill=15, width=2)
        self.assertEqual(paper.shaken(page), "")
        data = np.asarray(page, np.float32)
        for axis, name in ((1, "вбок"), (0, "вверх")):
            moved = sum(np.roll(data, k, axis) for k in range(-4, 5)) / 9
            self.assertEqual(paper.shaken(Image.fromarray(moved.astype(np.uint8))), name)

    def test_missing_page_is_seen_by_printed_numbers(self):
        from lovi.omr.session import holes
        one = {"bars": [0] * 15, "numbers": [(3, 4), (6, 7), (9, 10)]}
        two = {"bars": [0] * 15, "numbers": [(4, 20), (8, 24)]}
        far = {"bars": [0] * 13, "numbers": [(3, 34), (6, 37)]}
        self.assertEqual(holes([one, two]), [])
        self.assertEqual(holes([one, far]), [(2, 16, 30)])
        self.assertEqual(holes([one, {"bars": [0] * 13, "numbers": [(3, 81)]}]), [])       # один номер мог прочитаться криво


def jpeg(seed=1):
    page = Image.new("RGB", (900, 1270), "white")
    pen, rng = ImageDraw.Draw(page), np.random.default_rng(seed)
    for y in range(120, 1100, 32):
        for x in range(90, 800, 17):
            if rng.random() < .8:
                pen.rectangle((x, y, x + int(rng.integers(5, 13)), y + 14), outline="black", width=3)
    table = Image.new("RGB", (1200, 1600), (70, 52, 40))
    table.paste(page, (150, 160))
    out = io.BytesIO()
    table.save(out, "JPEG", quality=94)
    return out.getvalue()


class Link:
    """Вместо сервера: помнит, что сказали телефону."""
    active, asking, url, rate = mock.Mock(), None, "", 0

    def __init__(self):
        self.said = []

    def tell(self, message):
        self.said.append(message["t"])

    def stop(self):
        self.said.append("off")

    expire = lambda self: None


class Done(unittest.TestCase):
    def setUp(self):
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, True)
        for one in (mock.patch.dict(os.environ, {"LOVI_DATA": home}), mock.patch.object(reading, "ready", lambda: True)):
            one.start()
            self.addCleanup(one.stop)

    def until(self, done, limit=30):
        end = time.monotonic() + limit
        while not done() and time.monotonic() < end:
            APP.processEvents()
            time.sleep(.01)
        self.assertTrue(done())

    def test_papers_wait_for_the_last_photo(self):
        host = QWidget()
        view = desk.Desk(host, {})
        self.addCleanup(host.deleteLater)
        self.addCleanup(view.shutdown)
        work, link = view.session, Link()
        work.hub = link
        work.got_photo(jpeg())
        work.heard({"t": "done"})                       # снимок ещё разбирается
        work.heard({"t": "done"})
        self.assertEqual(link.said[:3], ["got", "rest", "rest"])
        self.assertIsNone(work.phone)
        self.until(lambda: view.picked is not None and not work.busy)
        self.assertEqual(len(work.pages), 1)
        self.assertIs(work.hub, link)                   # связь держим: вдруг доснимет
        work.heard({"t": "ready", "own": True})
        self.until(lambda: view.picked is None)
        self.assertIs(work.phone, link.active)

    def test_notes_do_not_wait_for_a_foggy_piece(self):
        work, link = notes.Session(), Link()
        self.addCleanup(work.close)
        work.hub = link
        page = mock.Mock(spots=[(0, 0, .2, .2, "размыто")], tries=0, state="wait", stop=mock.Mock(), face=None)
        work.pages.append(page)
        with mock.patch.object(reading, "page", lambda *_: {"xml": "", "bars": [], "head": {}}):
            page.stop.is_set.return_value = False
            work.settle(page)
            self.assertIs(work.fixing, page)            # раньше «Готово» здесь ждало вечно
            work.heard({"t": "done"})
            self.until(lambda: not work.busy)
        self.assertIsNone(work.fixing)
        self.assertEqual(page.state, "done")

    def test_failure_reaches_the_phone(self):
        from lovi.omr.desk import Desk
        host = QWidget()
        view = Desk(host)
        self.addCleanup(host.deleteLater)
        self.addCleanup(view.shutdown)
        view.session.hub = link = Link()
        view.session.heard({"t": "done"})
        self.until(lambda: "sorry" in link.said)


if __name__ == "__main__":
    unittest.main()
