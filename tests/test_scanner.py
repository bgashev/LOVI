"""Сканер нот: глаз (лист, резкость, вклейка), разбор ответов сети, склейка страниц, ход съёмки."""
import io
import os
import struct
import sys
import tempfile
import time
import unittest
from unittest import mock

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image, ImageDraw, ImageFilter
from PySide6.QtWidgets import QApplication

from lovi.omr import join, paper, reading, session
from lovi.omr.reader import fingers, net
from lovi.phonecam import server

app = QApplication.instance() or QApplication([])
QUAD = ((.12, .10), (.86, .12), (.92, .91), (.06, .89))


def sheet(seed=1, size=(1000, 1414)):
    """Лист с шестью строками нот; seed — другие ноты."""
    rng = np.random.default_rng(seed)
    page = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(page)
    for row in range(6):
        for staff in (0, 80):
            top = 150 + row * 200 + staff
            for k in range(5):
                d.line((70, top + k * 10, size[0] - 70, top + k * 10), fill="black", width=2)
            for x in range(110, size[0] - 90, 42):
                y = top + int(rng.integers(-1, 10)) * 5
                d.ellipse((x - 7, y - 5, x + 7, y + 5), fill="black")
                d.line((x + 6, y, x + 6, y - 34), fill="black", width=2)
    return page


def shoot(page, quad=QUAD, size=(1080, 1440), light=1.0):
    """Фото листа на тёмном столе."""
    points = np.array(quad) * size
    w, h = page.size
    there = np.append(paper.solve(points, (w, h)), 1).reshape(3, 3)
    back = np.linalg.inv(there)
    back /= back[2, 2]
    how = (size, Image.PERSPECTIVE, back.ravel()[:8], Image.BICUBIC)
    table = Image.new("RGB", size, (70, 50, 38))
    table.paste(page.transform(*how), mask=Image.new("L", page.size, 255).transform(*how))
    return Image.fromarray((np.asarray(table, np.float32) * light).clip(0, 255).astype(np.uint8))


class Eye(unittest.TestCase):
    def test_corners(self):
        found = paper.find(paper.grey(shoot(sheet()), 720))
        self.assertLess(np.abs(found - np.array(QUAD)).max(), .02)
        self.assertIsNone(paper.find(np.full((300, 200), 90, np.float32)))

    def test_holds_then_waits_for_new_page(self):
        watch, frame = paper.Watcher(), paper.grey(shoot(sheet()), paper.LIVE)
        seen = [watch.look(frame) for _ in range(watch.HOLD + 2)]
        self.assertEqual((seen[-1]["hint"], seen[-1]["share"]), ("ok", 1.0))
        watch.taken([paper.face(frame, watch.quad)])
        for _ in range(5):              # тот же лист чуть иначе: молчим
            same = watch.look(paper.grey(shoot(sheet(), [(x + .02, y) for x, y in QUAD]), paper.LIVE))
        self.assertEqual((same["hint"], same["share"]), ("next", 0.0))
        for _ in range(watch.HOLD + 6):
            fresh = watch.look(paper.grey(shoot(sheet(2)), paper.LIVE))
        self.assertEqual(fresh["share"], 1.0)

    def test_advice(self):
        look = lambda image: paper.Watcher().look(paper.grey(image, paper.LIVE))["hint"]
        self.assertEqual(look(shoot(sheet(), light=.2)), "dark")
        self.assertEqual(look(Image.new("RGB", (1080, 1440), (120, 90, 70))), "page")
        cut = [(-.25, .10), (.62, .12), (.66, .91), (-.3, .89)]
        self.assertEqual(look(shoot(sheet(), cut)), "back")

    def test_same_sheet_is_recognised(self):
        faces = [paper.face(paper.grey(sheet(n), 900)) for n in (1, 1, 2)]
        self.assertGreater(paper.alike(faces[0], faces[1]), .95)
        self.assertLess(paper.alike(faces[0], faces[2]), paper.SAME)

    def test_foggy_place_is_found_and_mended(self):
        page = sheet(size=(1500, 2121)).resize((1500, 2121))
        page = sheet().resize((1500, 2121), Image.LANCZOS)
        hole = Image.new("L", page.size, 0)
        ImageDraw.Draw(hole).ellipse((700, 900, 1400, 1300), fill=255)
        foggy = Image.composite(page.filter(ImageFilter.GaussianBlur(11)), page, hole.filter(ImageFilter.GaussianBlur(20)))
        self.assertEqual(paper.spots(paper.quality(page)[0]), [])
        spots = paper.spots(paper.quality(foggy)[0])
        self.assertTrue(spots)
        self.assertEqual(spots[0][4], "размыто")
        close = page.crop((560, 760, 1500, 1460)).resize((1880, 1400), Image.LANCZOS)
        made = paper.patch(foggy, close, spots[0][:4])
        self.assertIsNotNone(made)
        self.assertEqual(made.size, foggy.size)
        middle = np.s_[960:1240, 800:1300]
        off = np.abs(paper.grey(made)[middle] - paper.grey(page)[middle]).mean()
        self.assertLess(off, np.abs(paper.grey(foggy)[middle] - paper.grey(page)[middle]).mean() * .75)
        self.assertIsNone(paper.patch(foggy, Image.new("RGB", (900, 700), "white"), spots[0][:4]))


class Decode(unittest.TestCase):
    def test_nms_and_records(self):
        boxes = np.array([[0, 0, 10, 10], [1, 0, 11, 10], [30, 0, 40, 10], [0, 0, 10, 10]], float)
        kept = net.nms(boxes, np.array([.9, .8, .7, .6]), np.array([1, 1, 1, 2]))
        self.assertEqual(list(kept), [0, 2, 3])
        self.assertEqual(net.side_for(0, 3000), 2048)
        self.assertEqual(net.side_for(10.6, 2048), 2048)

    def test_fingering_is_not_a_triplet(self):
        sign = lambda cls, x, y, w=10, h=10: {"cls": cls, "conf": .9, "xyxy": [x, y, x + w, y + h]}
        notes = [sign("note_eighth", x, 100) for x in (100, 130, 160)]
        bar = sign("measure", 80, 90, 200, 40)
        beam = sign("beam", 100, 70, 72, 6)
        over_first, over_middle = sign("tupletNum", 100, 50), sign("tupletNum", 130, 50)
        self.assertEqual(len(fingers.clean([bar, beam, *notes, over_first])), 5)
        self.assertEqual(len(fingers.clean([bar, beam, *notes, over_middle])), 6)      # середина группы — триоль

    def test_big_message_in_pieces(self):
        def piece(code, data, last):
            mask = b"\1\2\3\4"
            head = struct.pack("!BB", (128 if last else 0) | code, 128 | 126) + struct.pack("!H", len(data))
            return head + mask + server.unmask(data, mask)
        data = bytes(range(256)) * 20
        stream = io.BytesIO(piece(2, data[:2000], False) + piece(9, b"ping", True) + piece(0, data[2000:], True))
        self.assertEqual(server.read_message(stream), (2, data))
        with self.assertRaises(ConnectionError):
            server.read_message(io.BytesIO(piece(2, data, True)), 100)


XML = """<score-partwise version="3.1"><part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list>
<part id="P1">{}</part></score-partwise>"""


def music(bars, fifths=0, time_="4/4"):
    out = []
    for n in range(bars):
        a, b = time_.split("/")
        head = (f"<attributes><divisions>1</divisions><key><fifths>{fifths}</fifths></key><time><beats>{a}</beats>"
                f"<beat-type>{b}</beat-type></time><clef><sign>G</sign><line>2</line></clef></attributes>") if not n else ""
        notes = "".join(f"<note><pitch><step>{s}</step><octave>4</octave></pitch><duration>1</duration>"
                        "<type>quarter</type></note>" for s in "CDEF"[:int(a)])
        out.append(f'<measure number="{n + 1}">{head}{notes}</measure>')
    return XML.format("".join(out))


class Join(unittest.TestCase):
    def test_pages_follow_each_other(self):
        frame = (.1, .1, .5, .2)
        pages = [{"xml": music(3), "bars": [(frame, .99)] * 3, "head": {"title": "Вальс", "author": "Я"}},
                 {"xml": music(2), "bars": [(frame, .5)] * 2, "head": {}},
                 {"xml": music(2, 1, "3/4"), "bars": [(frame, .99)] * 2, "head": {}}]
        score, places = join.together(pages)
        self.assertEqual((score.title, score.author, score.bars), ("Вальс", "Я", 7))
        self.assertEqual(len(score.events), 3 * 4 + 2 * 4 + 2 * 3)
        self.assertEqual([k[0] for k in score.keys], [0, 5])             # одинаковые знаки не повторяются
        self.assertEqual([m for m in score.meters], [(0, 4, 4), (5, 3, 4)])
        self.assertEqual([n for n, *_ in places], [0, 0, 0, 1, 1, 2, 2])
        self.assertLess(places[3][2], reading.DOUBT)
        starts = score.starts()
        self.assertEqual(sorted(e.t for e in score.events)[-3], starts[6])
        self.assertEqual(len({e.id for e in score.events}), len(score.events))


class Shoot(unittest.TestCase):
    """Ход съёмки без сети и телефона: снимки кладём прямо в очередь."""

    def setUp(self):
        self.box = tempfile.TemporaryDirectory()
        self.addCleanup(self.box.cleanup)
        for one in (mock.patch.object(reading, "ready", lambda: True),
                    mock.patch.object(reading, "page", lambda *_: {"xml": music(2), "bars": [((.1, .1, .5, .2), .9)] * 2, "head": {}})):
            one.start()
            self.addCleanup(one.stop)
        self.session = session.Session()
        self.addCleanup(self.session.close)

    def wait(self, ready, seconds=20):
        end = time.monotonic() + seconds
        while not ready() and time.monotonic() < end:
            app.processEvents()
            time.sleep(.01)
        self.assertTrue(ready())

    def snap(self, image):
        out = io.BytesIO()
        image.save(out, "JPEG", quality=95)
        self.session.got_photo(out.getvalue())

    def test_photo_becomes_score(self):
        self.snap(shoot(sheet(), size=(1800, 2400)))
        self.wait(lambda: self.session.good)
        self.snap(shoot(sheet(), [(x + .01, y) for x, y in QUAD], size=(1800, 2400)))      # тот же лист второй раз
        self.wait(lambda: self.session.photos.empty())
        self.snap(shoot(sheet(2), size=(1800, 2400)))
        self.wait(lambda: len(self.session.good) == 2)
        self.assertEqual(len(self.session.pages), 2)
        score, places = self.session.gather()
        self.assertEqual((score.bars, len(places)), (4, 4))

    def test_files_and_order(self):
        paths = []
        for n in (1, 2):
            paths.append(os.path.join(self.box.name, f"{n}.png"))
            sheet(n).save(paths[-1])
        self.session.bring([*paths, os.path.join(self.box.name, "нет.png")])
        self.wait(lambda: len(self.session.good) == 2)
        first, second = self.session.pages
        self.session.move(second, 0)
        self.assertEqual(self.session.pages, [second, first])
        self.session.drop(first)
        self.assertEqual(self.session.pages, [second])


if __name__ == "__main__":
    unittest.main()
