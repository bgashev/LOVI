"""«Сканер»: фото бумаги → чистый лист → PDF с текстом внутри."""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtWidgets import QApplication, QWidget

from lovi.llm import route, skills, toolbook
from lovi.omr import paper
from lovi.omr import leaf as paper_net
from lovi.scan import book, desk, eye, flat, ink, session

APP = QApplication.instance() or QApplication([])


def leaf(seed=1, size=(1050, 1485)):
    """Лист со строчками «букв», цветной плашкой и подписью."""
    rng = np.random.default_rng(seed)
    page = Image.new("RGB", size, (250, 249, 246))
    draw = ImageDraw.Draw(page)
    for y in range(150, 1050, 34):
        x = 90
        while x < 900:
            wide = int(rng.integers(5, 14))
            draw.rectangle((x, y, x + wide, y + 15), outline=(30, 30, 34), width=3)
            x += wide + int(rng.integers(5, 16))
    draw.rectangle((90, 1100, 400, 1300), fill=(200, 50, 40))
    draw.line((600, 1250, 700, 1180, 780, 1260), fill=(40, 60, 190), width=6)
    return page


def shoot(page, quad=((.13, .09), (.88, .11), (.93, .92), (.07, .90)), size=(1200, 1600), shade=True, curve=0.0):
    """Снимок листа на тёмном столе; curve — насколько верх и низ загнулись дугой."""
    wide, high = page.size
    data, mask = np.asarray(page), np.ones((high, wide), np.uint8) * 255
    if curve:
        pad = int(high * curve)
        bent, cover = np.zeros((high + 2 * pad, wide, 3), np.uint8), np.zeros((high + 2 * pad, wide), np.uint8)
        for x in range(wide):
            top = int(pad * (1 - np.sin(np.pi * x / wide)))
            bent[top:top + high, x], cover[top:top + high, x] = data[:, x], 255
        data, mask = bent, cover
    sheet = Image.fromarray(data)
    back = np.append(paper.solve(np.array(quad) * size, sheet.size), 1).reshape(3, 3)
    way = np.linalg.inv(back)
    way = (way / way[2, 2]).ravel()[:8]
    photo = Image.new("RGB", size, (70, 52, 40))
    photo.paste(sheet.transform(size, Image.PERSPECTIVE, way, Image.BICUBIC),
                mask=Image.fromarray(mask).transform(size, Image.PERSPECTIVE, way, Image.BICUBIC))
    out = np.asarray(photo, np.float32)
    if shade:
        yy, xx = np.mgrid[:size[1], :size[0]]
        out = out * (1 - .4 * np.clip((xx + yy - 1500) / 120, 0, 1))[..., None] * [1, .97, .9]
    return Image.fromarray(out.clip(0, 255).astype(np.uint8))


class Paper(unittest.TestCase):
    def test_shadow_goes_picture_stays(self):
        made, quad = flat.sheet(shoot(leaf()))
        self.assertIsNotNone(quad)
        page = np.asarray(ink.finish(ink.prepare(made), ink.Look()).resize((1050, 1485)), float)
        self.assertGreater(page[1330:1450, 100:950].mean(), 250)        # угол под тенью белый
        self.assertGreater(page[5:140, 5:-5].mean(), 250)               # по краям нет стола
        red = page[1130:1270, 130:360].mean((0, 1))
        self.assertGreater(red[0] - red[1], 80)                         # плашка осталась красной
        blue = page[1170:1270, 590:790].reshape(-1, 3)
        self.assertGreater((blue[:, 2] - blue[:, 0]).max(), 80)         # подпись синей

    def test_views(self):
        sheet = ink.prepare(leaf())
        for view, _ in ink.VIEWS:
            image = ink.finish(sheet, ink.Look().turned(view))
            self.assertEqual(image.size, (1050, 1485), view)
        dark = np.asarray(ink.finish(sheet, ink.Look().turned("bw")))
        self.assertGreater(((dark < 8) | (dark > 247)).mean(), .93)
        self.assertEqual(ink.look_of({"view": "нет такого"}), ink.Look())
        self.assertEqual(ink.look_of(ink.Look().moved("sharp", 80).pack()).sharp, 80)

    def test_bent_sheet_is_straightened(self):
        photo = shoot(leaf(), shade=False, curve=.03)
        quad = paper.find(paper.grey(photo, 720))
        rows = lambda image: np.diff(flat.ink_rows(image).mean(1)).std()
        self.assertGreater(rows(flat.straighten(photo, quad)), 1.25 * rows(flat.straighten(photo, quad, bend=False)))

    def test_tilted_scan_and_sideways(self):
        page = leaf()
        self.assertAlmostEqual(flat.tilt(page.rotate(2, Image.BICUBIC, fillcolor=(250, 249, 246))), -2, delta=.2)
        self.assertEqual(flat.tilt(page), 0)
        self.assertFalse(flat.sideways(page))
        self.assertTrue(flat.sideways(page.rotate(90, expand=True)))

    def test_dust_goes_letters_stay(self):
        page = leaf()
        pen, rng = ImageDraw.Draw(page), np.random.default_rng(4)
        spots = [(int(x), int(y)) for x, y in zip(rng.integers(12, 60, 40), rng.integers(300, 1200, 40))]
        for x, y in spots:
            pen.ellipse((x, y, x + 3, y + 3), fill=(150, 150, 150))
        sheet = ink.prepare(page)
        clean = sheet.light(True)
        self.assertGreater(np.mean([clean[y:y + 4, x:x + 4].min() > .9 for x, y in spots]), .9)
        inside = np.s_[120:-120, 90:-90]
        self.assertLess(np.abs(clean - sheet.tone)[inside].mean(), .002)         # текст не тронут

    def test_star_sets_the_usual_view(self):
        host = QWidget()
        view = desk.Desk(host, {"look": ink.Look().turned("fine").pack()})
        self.assertEqual(view.session.look.view, "fine")
        kept = []
        view.remember.connect(kept.append)
        page = mock.Mock(look=ink.Look().turned("bold"))
        view.shown_page = lambda: page
        view.act("star")
        self.assertEqual(kept[-1]["look"]["view"], "bold")
        view.shutdown()

    def test_empty_table_is_not_a_sheet(self):
        rng = np.random.default_rng(3)
        table = np.repeat(rng.normal(80, 9, (640, 1)), 480, 1) + rng.normal(0, 2, (640, 480))
        self.assertIsNone(paper_net.find(Image.fromarray(table.clip(0, 255).astype(np.uint8))))

    def test_empty_shot_and_same_sheet_add_nothing(self):
        """Снимок без листа в скан не попадает, а второй снимок того же листа не становится новой страницей."""
        with mock.patch.dict(os.environ, {"LOVI_DATA": tempfile.mkdtemp()}):
            work = session.Session()
            self.addCleanup(work.close)
            told = []
            work.tell = told.append
            wall = Image.fromarray(np.random.default_rng(2).normal(170, 4, (1200, 900, 3)).clip(0, 255).astype(np.uint8))
            for _ in range(4):
                work.take(wall)
            self.assertEqual((len(work.pages), {m["t"] for m in told}), (0, {"again"}))
            work.take(shoot(leaf(1)))
            work.take(shoot(leaf(1), ((.16, .13), (.90, .12), (.92, .95), (.10, .94))))
            self.assertEqual(len(work.pages), 1)
            self.assertEqual(told[-1], {"t": "again", "hint": "next"})
            work.by_hand = True
            work.take(shoot(leaf(1)))
            self.assertEqual(len(work.pages), 1)                 # нажали сами: новый снимок на месте старого
            work.take(shoot(leaf(2)))
            self.assertEqual(len(work.pages), 2)


class Eye(unittest.TestCase):
    def test_twins_are_different_pages(self):
        one, two = (paper.grey(shoot(leaf(n)), 1080) for n in (1, 2))
        moved = paper.grey(shoot(leaf(1), ((.16, .13), (.90, .12), (.92, .95), (.10, .94))), 1080)
        faces = [eye.face(x, paper.find(x)) for x in (one, two, moved)]
        self.assertGreater(eye.alike(faces[2], faces[0]), eye.SAME)
        self.assertLess(eye.alike(faces[1], faces[0]), eye.SAME)

    def test_shoots_waits_and_shoots_next(self):
        watch = eye.Watcher()
        one, two = (paper.grey(shoot(leaf(n)), 1080) for n in (1, 2))
        for _ in range(9):
            seen = watch.look(one)
        self.assertEqual((seen["hint"], seen["share"]), ("ok", 1.0))
        watch.taken([eye.face(one, paper.find(one))])
        self.assertEqual({watch.look(one)["hint"] for _ in range(4)}, {"next"})
        table = np.full_like(one, 60)
        for _ in range(8):
            watch.look(table)
        self.assertEqual({watch.look(one)["hint"] for _ in range(6)}, {"next"})     # вернули тот же лист
        for _ in range(8):
            watch.look(table)
        self.assertEqual([watch.look(two) for _ in range(12)][-1]["share"], 1.0)


class Book(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        self.flat = os.path.join(self.home, "лист.jpg")
        leaf().save(self.flat, quality=95)

    def make(self, view="color", **more):
        return book.make({"pages": [{"flat": self.flat, "look": ink.Look().turned(view).pack()}] * 2,
                          "folder": os.path.join(self.home, "готово"), "name": "Проба", **more})

    def test_pdf_with_words_inside(self):
        words = [("Договор", .1, .05, .4, .09, 1), ("№", .42, .05, .45, .09, 1), ("148", .47, .05, .6, .09, 1),
                 ("қағаз", .1, .2, .2, .22, 2), ("строка", .3, .2, .5, .22, 2)]
        reader = mock.Mock(**{"words.return_value": words})
        with mock.patch.object(book, "languages", return_value=["rus"]), mock.patch.object(book, "Reader", return_value=reader):
            made = self.make(text=True, name="")
        self.assertEqual(os.path.basename(made["files"][0]), "Договор № 148.pdf")
        self.assertEqual((made["pages"], made["words"]), (2, 10))
        import pikepdf
        with pikepdf.open(made["files"][0]) as saved:
            self.assertEqual(len(saved.pages), 2)
            self.assertAlmostEqual(float(saved.pages[0].MediaBox[3]), 841.89, delta=.1)
        from PySide6.QtPdf import QPdfDocument
        document = QPdfDocument()
        document.load(made["files"][0])
        text = document.getAllText(0).text()
        document.close()
        for word in ("Договор", "148", "қағаз"):
            self.assertIn(word, text)

    def test_two_colours_look_the_same(self):
        """Факсовое сжатие не перепутало чёрное с белым."""
        made = self.make("bw", size="own")
        from PySide6.QtCore import QSize
        from PySide6.QtPdf import QPdfDocument
        document = QPdfDocument()
        document.load(made["files"][0])
        image = document.render(0, QSize(300, 424))
        document.close()
        self.assertGreater(image.pixelColor(150, 20).lightness(), 240)
        self.assertLess(self.make("bw", quality="light")["bytes"], self.make("color", quality="best")["bytes"])

    def test_pictures_and_free_names(self):
        first, second = self.make(kind="jpg"), self.make(kind="jpg")
        self.assertEqual([os.path.basename(f) for f in first["files"]], ["Проба 1.jpg", "Проба 2.jpg"])
        self.assertEqual(os.path.basename(second["files"][0]), "Проба 1 (2).jpg")

    def test_stop_leaves_nothing(self):
        from lovi import toolwork
        with self.assertRaises(toolwork.Cancelled):
            book.make({"pages": [{"flat": self.flat, "look": {}}], "folder": self.home, "name": "х"}, cancelled=lambda: True)
        self.assertEqual(os.listdir(self.home), ["лист.jpg"])


class Screen(unittest.TestCase):
    def test_whole_way(self):
        with tempfile.TemporaryDirectory() as home, mock.patch.dict(os.environ, {"LOVI_DATA": home}):
            photo, out = os.path.join(home, "фото.jpg"), os.path.join(home, "сканы")
            shoot(leaf()).save(photo, quality=92)
            host = QWidget()
            host.resize(1100, 740)
            view = desk.Desk(host, {"text": False, "folder": out, "look": {"view": "bw"}})
            view.session.find = lambda: []
            view.setGeometry(host.rect())
            host.show()
            view.start()
            view.session.bring([photo])

            def until(done, limit=60):
                end = time.monotonic() + limit
                while not done() and time.monotonic() < end:
                    APP.processEvents()
                    time.sleep(.01)
                self.assertTrue(done())
            until(lambda: view.picked and not view.session.busy)
            page = view.picked
            self.assertEqual((view.mode, page.look.view), ("page", "bw"))
            view.grab()
            view.act("view.warm")
            view.act("tool.turn")
            until(lambda: page.state == "done" and page.wide.width() > page.wide.height())
            view.act("tool.frame")
            view.grab()
            view.act("frame.whole")
            until(lambda: page.state == "done" and page.quad is not None)
            view.act("tool.curtain")
            view.act("gear")
            view.grab()
            view.gather()
            until(lambda: view.result)
            view.grab()
            self.assertEqual(len(os.listdir(out)), 1)
            place = view.session.home
            view.act("done.more")
            self.assertFalse(view.session.pages)
            view.shutdown()
            host.close()
            self.assertFalse(os.path.exists(place))

    def test_phone_page_talks_about_documents(self):
        page = session.phone_words(session.base.PAGE.read_bytes()).decode()
        for gone in ("нот<", "ноты", "партитур", "линеек", "<!--art-->"):
            self.assertNotIn(gone, page)
        self.assertIn("Сканер", page)


class Chat(unittest.TestCase):
    def test_phrases(self):
        photo = ["чек.jpg", "чек2.jpg"]
        self.assertEqual(skills.understand("сделай скан", photo), [("scan_document", {})])
        self.assertEqual(skills.understand("отсканируй это чёрно-белым", photo), [("scan_document", {"view": "bw"})])
        self.assertEqual(skills.understand("сделай скан ч/б с деталями", photo), [("scan_document", {"view": "fine"})])
        self.assertEqual(skills.understand("отсканируй документ"), [("open_tool", {"tool": "scanner"})])
        self.assertEqual(skills.understand("открой сканер"), [("open_tool", {"tool": "scanner"})])
        self.assertNotEqual(skills.understand("распознай скан", photo)[0][0], "scan_document")
        self.assertEqual(toolbook.named("что умеет сканер"), "scanner")
        self.assertEqual(toolbook.named("сканер нот"), "notes")

    def test_skill_makes_pdf(self):
        with tempfile.TemporaryDirectory() as home:
            photo = os.path.join(home, "лист.jpg")
            shoot(leaf()).save(photo, quality=92)
            ctx = {"folder": home, "settings": {}}
            made = skills.scan_document([photo], {"name": "Чек", "text": False}, lambda *_: None, lambda: False, ctx)
            self.assertEqual([os.path.basename(f) for f in made], ["Чек.pdf"])


if __name__ == "__main__":
    unittest.main()
