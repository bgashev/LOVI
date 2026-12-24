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

from lovi.omr import edges, paper, reading, session as notes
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
        hold = edges.Holder()
        self.check([hold.look(image, lambda: paper.find(paper.grey(image))) for image, _ in self.frames])

    @unittest.skipUnless(shutil.which("node"), "нет Node")
    def test_phone(self):
        with open(PAGE, encoding="utf-8") as file:
            source = re.search(r'id="eye">(.*?)</script>', file.read(), re.S)[1].replace('"use strict";', "")
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "all.bin"), "wb") as file:
                file.write(b"".join(image.convert("RGBA").tobytes() for image, _ in self.frames))
            script = node(source + "\nconst all = require('fs').readFileSync(require('path').join(__dirname, 'all.bin')), out = [];"
                          "for (let i = 0; i < all.length; i += 172800) out.push(look(all.subarray(i, i + 172800), 180, 240));"
                          "console.log(JSON.stringify(out));", folder)
            made = subprocess.run(["node", script], capture_output=True, encoding="utf-8", timeout=120)
        self.check(json.loads(made.stdout))

    def test_new_place_is_noticed(self):
        """Лист переложили: рамка уходит за ним, а не держится за пустой стол."""
        hold = edges.Holder()
        for shift in (0, 26):
            for image, quad in self.frames[:14]:
                moved = Image.fromarray(np.roll(np.asarray(image), (0, -shift), (0, 1)))
                got = hold.look(moved, lambda: paper.find(paper.grey(moved)))
            self.assertLess(np.abs(got - quad + [shift / 180, 0]).max(), .03)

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
            shoot(); done(); await sleep(40); out.push([screen().lit, told("done")]);
            wire.onclose(); beat(); got({t:"ok"}); await sleep(10); out.push(sent.filter(m => m.photo === 3).length, told("done"));
            got({t:"got"}); out.push(told("done")); got({t:"again", hint:"blur"}); out.push(screen().title);
            got({t:"end"}); out.push(screen()); return out;""")
        self.assertEqual(out[0], [0, 0])
        self.assertEqual(out[1:4], [2, 0, 1])           # связь оборвалась: снимок ушёл снова, «Готово» — только после него
        self.assertEqual(out[4], "Последний лист не вышел")
        self.assertEqual((out[5]["gone"], out[5]["lit"]), (True, 0))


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
