"""Cut: магнитная лента, слова, доли, цвет, субтитры, переходы и готовый ролик."""
import os
import random
import subprocess
import tempfile
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, QRectF, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import convert
from lovi.editor import anim, captions, colour, export, media
from lovi.editor.model import FPS, Project, q


def film(name="a.mp4", length=10.0, kind="video"):
    return {"path": name, "kind": kind, "length": length, "width": 1920, "height": 1080, "sound": True, "hdr": ""}


def check(case, project):
    """Главная дорожка без дыр и наложений, на остальных никто никого не накрыл."""
    now = 0.0
    for clip in project.on("main"):
        case.assertAlmostEqual(clip.start, now, delta=1e-4)
        now = clip.end
    for track in ("over", "over2", "text", "text2"):
        rows = project.on(track)
        for a, b in zip(rows, rows[1:]):
            case.assertLessEqual(a.end, b.start + 1e-4)
    for clip in project.clips:
        case.assertGreaterEqual(clip.start, 0)
        if not clip.still:
            case.assertGreaterEqual(clip.src, -1e-6)
            case.assertLessEqual(clip.src + clip.dur * clip.speed, clip.length + 1 / FPS * clip.speed + 1e-4)


class Magnet(unittest.TestCase):
    def born(self):
        p = Project()
        for name in "abc":
            p.add(film(name, 4.0), "main")
        self.title = p.add({"path": "t.png", "kind": "text"}, "text", at=5.0, dur=2.0)
        self.over = p.add(film("o", 2.0), "over", at=9.0)
        self.music = p.add(film("m", 60.0, "audio"), "sound", at=0.0, dur=12.0)
        return p

    def test_ripple(self):
        p = self.born()
        p.ripple(4.5, 6.0)                                   # середина второго клипа и начало титра
        check(self, p)
        self.assertEqual([(c.path, c.start, c.dur, c.src) for c in p.on("main")], [("a", 0, 4, 0), ("b", 4, .5, 0), ("b", 4.5, 2, 2), ("c", 6.5, 4, 0)])
        self.assertEqual((self.title.start, self.title.dur, self.over.start), (4.5, 1.0, 7.5))
        self.assertEqual((self.music.start, self.music.dur), (0, 10.5))       # музыку не режем, только укоротили под ролик

    def test_insert_and_reorder(self):
        p = self.born()
        p.insert(film("new", 3.0), 4.6)
        check(self, p)
        self.assertEqual([c.path for c in p.on("main")], ["a", "new", "b", "c"])
        self.assertEqual((self.title.start, self.over.start), (8.0, 12.0))
        b = next(c for c in p.on("main") if c.path == "b")
        self.assertTrue(p.reorder(b.id, 0.2))
        check(self, p)
        self.assertEqual([c.path for c in p.on("main")], ["b", "a", "new", "c"])
        self.assertEqual(self.title.start, 1.0)                                # титр уехал вместе со своим клипом
        self.assertFalse(p.reorder(b.id, .5))

    def test_random_life(self):
        """Тысяча правок подряд: лента целая."""
        rnd = random.Random(5)
        for seed in range(6):
            p = self.born()
            p.speech["b"] = [["раз", .5, .9], ["эм", 1.0, 1.3], ["два", 2.4, 2.8]]
            for _ in range(170):
                total, rows = p.duration(), p.on("main")
                kind = rnd.randrange(6)
                if kind == 0:
                    a = rnd.uniform(0, total)
                    p.ripple(a, a + rnd.uniform(0, 1.5))
                elif kind == 1:
                    p.insert(film(rnd.choice("abde"), rnd.uniform(1, 6)), rnd.uniform(0, total + 1))
                elif kind == 2 and rows:
                    p.reorder(rnd.choice(rows).id, rnd.uniform(0, total))
                elif kind == 3 and rows:
                    p.split(rnd.choice(rows).id, rnd.uniform(0, total))
                elif kind == 4 and rows:
                    p.set_speed(rnd.choice(rows).id, rnd.choice((.5, 1.0, 1.5, 2.0)))
                    p.pack()
                else:
                    p.tighten()
                check(self, p)
            again = Project.from_json(p.to_json())
            self.assertEqual(again.to_json(), p.to_json())

    def test_words(self):
        p = Project()
        p.add(film("a", 6.0), "main")
        p.speech["a"] = [["Кофейня", .5, 1.0], ["«Зерно»", 1.1, 1.6], ["эм,", 1.7, 2.0], ["открыта", 3.4, 4.0], ["с", 4.05, 4.15], ["семи.", 4.2, 4.7]]
        self.assertEqual(len(p.words()), 6)
        places, gone = p.tighten()
        self.assertEqual(places, 2)
        self.assertGreater(gone, 1.2)
        check(self, p)
        self.assertEqual([w[0] for w in p.words()], ["Кофейня", "«Зерно»", "открыта", "с", "семи."])
        self.assertEqual(p.tighten()[0], 0)
        a, b = p.words()[1][1:]
        p.ripple(a, b)                                       # стёрли слово — оно ушло из ролика и из субтитров
        self.assertNotIn("«Зерно»", [w[0] for w in p.words()])
        text = captions.srt(p)
        self.assertIn("Кофейня", text)
        self.assertRegex(text, r"00:00:00,500 --> ")
        rows = captions.moments(p)
        for one, two in zip(rows, rows[1:]):
            self.assertLessEqual(one[1], two[0] + 1e-6)

    def test_beat(self):
        p = self.born()
        p.beats["m"] = [n * .53 for n in range(60)]
        self.assertGreater(p.to_beat(), 0)
        check(self, p)
        beats = p.beat_times()
        for clip in p.on("main"):
            self.assertLess(min(abs(clip.end - b) for b in beats), .02 + 1 / FPS)
        self.assertEqual(p.to_beat(), 0)


class Making(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.box = tempfile.mkdtemp()
        for name, tone in (("red", "0xC03020"), ("blue", "0x2040C0")):
            subprocess.run([convert.tool(), "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={tone}:s=640x360:r=30:d=2", "-f", "lavfi", "-i", "sine=440:d=2", "-pix_fmt", "yuv420p", "-c:a", "aac",
                            os.path.join(cls.box, name + ".mp4")], check=True)

    def add(self, p, name, **more):
        return p.add(media.probe(os.path.join(self.box, name + ".mp4"), self.box), "main", **more)

    def shot(self, path, t):
        run = subprocess.run([convert.tool(), "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True)
        return QImage.fromData(run.stdout)

    def near(self, a, b, far=16):
        for one, two in zip(a.getRgb()[:3], b.getRgb()[:3]):
            self.assertLess(abs(one - two), far, (a.getRgb(), b.getRgb()))

    def test_colour_matches(self):
        """Цвет в окне и в готовом ролике один и тот же."""
        for _, _, look in colour.MOODS:
            p = Project("led")
            clip = self.add(p, "red", dur=.2)
            clip.bright, clip.contrast, clip.sat, clip.warm = look
            plain = QImage(8, 8, QImage.Format_ARGB32)
            plain.fill(self.shot(clip.path, 0).pixelColor(300, 180))
            out = export.render(p, os.path.join(self.box, "tone.mp4"))
            self.near(colour.apply(plain, clip).pixelColor(3, 3), self.shot(out, .1).pixelColor(640, 360), 12)

    def test_joins_captions_layers(self):
        p = Project("led")
        self.add(p, "red", dur=1.0)
        blue = self.add(p, "blue", dur=1.0)
        blue.join, blue.join_dur = "wipe", .6
        top = p.add(media.probe(os.path.join(self.box, "red.mp4"), self.box), "over", at=1.7, dur=.2)
        top.x, top.y, top.scale = -.3, -.3, .3
        second = p.add(media.probe(os.path.join(self.box, "red.mp4"), self.box), "over2", at=1.7, dur=.2)
        second.x, second.y, second.scale = .3, -.3, .3
        p.speech[blue.path] = [["Привет", .5, 1.0]]
        p.captions = {"on": True, "style": "chip", "y": .3}
        out = export.render(p, os.path.join(self.box, "joins.mp4"))
        info = convert.probe(out)
        self.assertAlmostEqual(info["duration"], 2.0, delta=.08)
        red, blue_ = self.shot(out, .4).pixelColor(640, 200), self.shot(out, 1.95).pixelColor(640, 200)
        mid = self.shot(out, 1.3)
        self.near(mid.pixelColor(30, 200), blue_)              # шторка прошла половину: слева новый, справа ещё старый
        self.near(mid.pixelColor(1250, 200), red)
        late = self.shot(out, 1.8)
        for x in (256, 1024):
            self.near(late.pixelColor(x, 144), red)
        said = lambda image: sum(image.pixelColor(x, 576).red() > 200 and image.pixelColor(x, 576).blue() < 120 for x in range(400, 880, 4))
        self.assertGreater(said(late), 5)                      # плашка субтитра на месте
        self.assertEqual(said(self.shot(out, .5)), 0)

    def test_captions_fit(self):
        for wide, high in ((1080, 1920), (1920, 1080), (1080, 1080), (1280, 720)):
            for key, *_ in captions.STYLES:
                image = QImage(wide, high, QImage.Format_ARGB32_Premultiplied)
                image.fill(0)
                p = QPainter(image)
                captions.draw(p, QRectF(0, 0, wide, high), ["Удовлетворительно-преудивительный", "сорокалетний", "экспериментатор"], 1, {**captions.USUAL, "style": key})
                p.end()
                self.assertFalse(any(image.pixelColor(x, y).alpha() for x in (4, wide - 5) for y in range(0, high, 7)), (wide, high, key))
                self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(0, wide, 5) for y in range(high // 2, high * 9 // 10, 5)))

    def test_joined(self):
        p = Project("led")
        self.add(p, "red", dur=1.0)
        two = self.add(p, "blue", dur=1.0)
        two.join, two.join_dur = "fade", .5
        self.assertEqual([round(anim.joined(two, t), 2) for t in (1.0, 1.25, 1.5, 1.9)], [0, .5, 1, 1])
        self.assertEqual(q(1.0), 1.0)
        self.assertTrue(QColor("#fff").isValid())


class Screen(unittest.TestCase):
    """Страница целиком: стартовый экран, три режима, правки, сохранение."""

    def spin(self, seconds, until=None):
        import time
        end = time.time() + seconds
        while time.time() < end and not (until and until()):
            app.processEvents()
            time.sleep(.005)

    def shot(self, name):
        if os.environ.get("SHOT"):
            self.page.grab().save(os.environ["SHOT"] + name + ".png")

    def setUp(self):
        from PySide6.QtWidgets import QWidget
        from lovi.editor import page, shelfstore
        self.home = tempfile.mkdtemp()
        patch = unittest.mock.patch.object(shelfstore, "data_dir", lambda: __import__("pathlib").Path(self.home))
        patch.start()
        self.addCleanup(patch.stop)
        self.store = shelfstore
        self.host = QWidget()
        self.host.settings = {}
        self.box = QWidget(self.host)
        self.box.host, self.box.back = self.host, lambda: None
        self.page = page.CutPage(self.box)
        self.host.resize(1240, 820)
        self.box.resize(1240, 820)
        self.page.setGeometry(0, 0, 1240, 820)
        self.host.show()
        self.page.show()
        self.addCleanup(self.page.shutdown)
        for name, tone, more in (("Рассвет", "0xE08050", "testsrc2=s=960x540:r=30:d=6"), ("Кофе", "0x80503A", "mandelbrot=s=960x540:r=30"), ("Улица", "0x4080A0", "testsrc=s=960x540:r=30:d=5")):
            subprocess.run([convert.tool(), "-v", "error", "-y", "-f", "lavfi", "-i", more, "-f", "lavfi", "-i", "sine=330:d=5", "-t", "5", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-c:a", "aac", os.path.join(self.home, name + ".mp4")], check=True)
        subprocess.run([convert.tool(), "-v", "error", "-y", "-f", "lavfi", "-i", "aevalsrc='.5*sin(2*PI*110*t)*exp(-6*mod(t,.5))':d=30", os.path.join(self.home, "Бит.mp3")], check=True)

    def file(self, name):
        return os.path.join(self.home, name)

    def test_materials_are_chosen_not_thrown(self):
        """Щелчок по материалу только выбирает; рамка, Ctrl и Shift берут несколько; на ленту они встают по порядку одной правкой."""
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent
        from PySide6.QtTest import QTest
        from lovi.editor.bin import Bar, Bin
        from lovi.editor.ribbon import MIME, Ribbon
        page = self.page
        page.new("16:9")
        page.take([self.file(n) for n in ("Улица.mp4", "Кофе.mp4", "Рассвет.mp4")])
        self.spin(15, lambda: len(page.library) == 3)
        self.spin(.4)
        [grid], [bar] = page.shelf.findChildren(Bin)[-1:], page.shelf.findChildren(Bar)[-1:]
        names = [row["key"] for row in grid.rows]
        at = lambda n: grid.cell(n).center().toPoint()
        QTest.mouseClick(grid, Qt.LeftButton, pos=at(0))
        self.assertEqual((page.project.clips, grid.picked()), ([], names[:1]))
        QTest.mouseClick(grid, Qt.LeftButton, Qt.ControlModifier, at(2))
        self.assertEqual(grid.picked(), [names[0], names[2]])
        QTest.mouseClick(grid, Qt.LeftButton, pos=at(1))
        QTest.mouseClick(grid, Qt.LeftButton, Qt.ShiftModifier, at(2))
        self.assertEqual(grid.picked(), names[1:])
        self.assertGreater(grid.height(), grid.cell(2).bottom() + 30)                         # пустое место под плитками тоже ловит рамку
        low = QPointF(grid.width() - 2, grid.height() - 4)
        QTest.mousePress(grid, Qt.LeftButton, pos=low.toPoint())
        self.assertEqual(grid.picked(), [])
        far = QPointF(2, 2)
        grid.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, far, far, Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        self.assertEqual(grid.picked(), names)
        self.spin(.3)
        self.shot("materials")
        QTest.mouseRelease(grid, Qt.LeftButton, pos=far.toPoint())
        self.assertIsNone(grid.frame)
        self.assertEqual(bytes(Ribbon.parcel(*names).data(MIME)).decode().split("\n"), names)
        QTest.mouseClick(bar, Qt.LeftButton, pos=bar.cells()["put"].center().toPoint())
        self.assertEqual([c.path for c in page.project.on("main")], names)
        page.do_undo()
        self.assertEqual(page.project.clips, [])                       # всё ушло одной отменой
        page.drop_on(tuple(names[:2]), "main", 0.0)
        self.assertEqual([c.path for c in page.project.on("main")], names[:2])
        page.throw(names)
        self.assertEqual(list(page.library), names[:2][::-1])
        page.new("16:9")
        page.take([self.file("Кофе.mp4"), self.file("Рассвет.mp4")], ("main", 0.0))
        self.spin(15, lambda: len(page.project.clips) == 2)
        self.assertEqual([os.path.basename(c.path) for c in page.project.on("main")], ["Кофе.mp4", "Рассвет.mp4"])      # из Проводника тоже по порядку

    def test_overview_pane_is_dragged_and_stretched(self):
        """Окошко на полосе обзора тащится, а за края меняет масштаб; противоположный край стоит на месте."""
        from PySide6.QtCore import QPoint
        from PySide6.QtTest import QTest
        page = self.page
        page.new("16:9")
        page.take([self.file("Улица.mp4"), self.file("Рассвет.mp4")], ("main", 0.0))
        self.spin(15, lambda: len(page.project.clips) == 2)
        ribbon, total = page.ribbon, page.project.duration()
        ribbon.fit()
        end = lambda: ribbon.time(ribbon.width() - 10)
        t = page.engine.t

        def pull(a, b):
            QTest.mousePress(ribbon, Qt.LeftButton, pos=QPoint(round(a), 13))
            for k in (.5, 1):
                QTest.mouseMove(ribbon, QPoint(round(a + (b - a) * k), 13))
            QTest.mouseRelease(ribbon, Qt.LeftButton, pos=QPoint(round(b), 13))
        bar = ribbon.bar()
        pull(ribbon.pane().right(), bar.left() + bar.width() * .4)              # правый край внутрь: крупнее, начало на месте
        self.assertAlmostEqual(ribbon.offset, 0, delta=.02)
        self.assertAlmostEqual(end(), total * .4, delta=.15)
        scale = ribbon.scale
        pull(ribbon.pane().center().x(), ribbon.pane().center().x() + bar.width() * .3)      # само окошко: едет, масштаб прежний
        self.assertEqual(ribbon.scale, scale)
        self.assertAlmostEqual(ribbon.offset, total * .3, delta=.15)
        was = end()
        pull(ribbon.pane().left(), bar.left() + bar.width() * .1)               # левый край наружу: мельче, конец на месте
        self.assertAlmostEqual(end(), was, delta=.05)
        self.assertAlmostEqual(ribbon.offset, total * .1, delta=.15)
        self.assertLess(ribbon.scale, scale)
        pull(ribbon.pane().center().x(), 5000)                                  # за край не уезжает
        self.assertAlmostEqual(end(), total, delta=.05)
        self.assertEqual(page.engine.t, t)                                      # головка при этом стоит
        self.shot("pane")
        QTest.mouseDClick(ribbon, Qt.LeftButton, pos=QPoint(round(ribbon.pane().center().x()), 13))
        self.assertTrue(ribbon.fitted)

    def test_props_never_overlap(self):
        """Правая панель в низком окне прокручивается, а не сплющивает разделы."""
        from lovi.editor.side import Fold
        page = self.page
        page.new("9:16")
        page.take([self.file("Улица.mp4")], ("main", 0.0))
        self.spin(15, lambda: page.project.clips)
        page.pick(page.project.clips[0].id)
        page.props.resize(page.props.width(), 300)
        self.spin(.3)
        for key in ("frame", "tone", "sound"):
            page.props.open_ = key
            page.props.build(page.ribbon.selected)
            self.spin(.2)
            [fold] = [f for f in page.props.findChildren(Fold) if f.open_ and f.isVisible()]
            items = [w for w in fold.children() if hasattr(w, "geometry") and hasattr(w, "isVisible") and w.isVisible()]
            boxes = sorted((w.geometry() for w in items), key=lambda b: b.top())
            self.assertGreater(len(boxes), 3)
            for a, b in zip(boxes, boxes[1:]):
                self.assertGreaterEqual(b.top() - a.bottom(), 7, key)
        page.set_anim(page.ribbon.selected, "in", anim.KINDS[5][0])
        page.props.open_ = "anim_in"
        page.props.build(page.ribbon.selected)
        self.spin(.2)
        area = page.props.area
        bar = area.verticalScrollBar()
        self.assertGreater(bar.maximum(), 100)                          # список анимаций длиннее панели
        from PySide6.QtCore import QPoint, QPointF
        from PySide6.QtGui import QWheelEvent
        for spot in (QPoint(60, 60), QPoint(60, 200)):
            was = bar.value()
            target = area.viewport().childAt(spot) or area.viewport()
            while target is not area:                                   # как в жизни: кто колесо не взял, отдаёт выше
                at = QPointF(target.mapFrom(area.viewport(), spot))
                event = QWheelEvent(at, QPointF(target.mapToGlobal(at.toPoint())), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
                app.sendEvent(target, event)
                if event.isAccepted():
                    break
                target = target.parentWidget()
            self.spin(.3)
            self.assertGreater(bar.value(), was, type(target).__name__)
        self.shot("anims")
        kept = bar.value()
        page.set_anim(page.ribbon.selected, "in", anim.KINDS[7][0])               # выбрали анимацию: список не прыгает наверх
        self.spin(.2)
        self.assertEqual(page.props.area.verticalScrollBar().value(), kept)

    def test_whole_way(self):
        page = self.page
        self.spin(.8)
        self.shot("start")
        self.assertTrue(page.starting and page.modes.isHidden())
        with unittest.mock.patch.object(page, "choose_files") as asked:
            page.start.asked.disconnect()
            page.start.asked.connect(asked)
            from PySide6.QtTest import QTest
            QTest.mouseClick(page.start, Qt.LeftButton, pos=page.start.frames()["o:"].center().toPoint())
            asked.assert_called_once()
        page.take([self.file("Рассвет.mp4")], ("main", 0.0))           # бросили на стартовый экран: проект родился сам
        self.spin(10, lambda: page.project.clips)
        self.assertEqual((page.starting, page.project.fmt), (False, "16:9"))
        for name in ("Кофе.mp4", "Улица.mp4"):
            count = len(page.project.clips)
            page.take([self.file(name)], ("main", 99.0))
            self.spin(10, lambda: len(page.project.clips) > count)
        page.take([self.file("Бит.mp3")], ("sound", 0.0))
        self.spin(10, lambda: page.project.on("sound"))
        project = page.project
        check(self, project)
        self.assertAlmostEqual(project.on("sound")[0].end, project.duration(), delta=.05)
        first = project.on("main")[0]
        project.speech[first.path] = [["Доброе", .4, .8], ["утро,", .85, 1.2], ["эм,", 1.3, 1.5], ["город.", 2.6, 3.1]]
        project.beats[project.on("sound")[0].path] = [n * .5 for n in range(60)]
        page.scrub(1.0)
        page.add_title("plate")
        page.typed(page.ribbon.selected, "С 7 утра")
        page.scrub(6.0)
        page.put(self.file("Улица.mp4"), "over", 6.0)
        page.set_join("circle")
        page.engine.pause()
        self.spin(.2)
        page.set_captions(on=True)
        self.spin(1.2)
        for mode in ("table", "film", "reel"):
            page.modes.select(mode)
            page.turn_mode(mode)
            page.pick(project.on("main")[1].id)
            page.scrub(5.3)
            self.spin(1.0)
            self.shot(mode)
            for tab in ("text", "trans", "fx", "music", "say", "film"):
                page.shelf_asked(tab)
                self.spin(.25)
                if tab in ("text", "say", "fx") and mode != "reel":
                    self.shot(f"{mode}_{tab}")
        page.modes.select("table")
        page.turn_mode("table")
        words, total = len(project.words()), project.duration()
        page.do_tight()
        self.assertLess(page.project.duration(), total)
        self.assertEqual(len(page.project.words()), words - 1)
        check(self, page.project)
        page.do_undo()
        self.assertAlmostEqual(page.project.duration(), total, places=3)
        page.do_redo()
        page.scrub(1.0)
        page.pick(None)
        page.do_split()
        page.do_copy()
        page.do_delete()
        check(self, page.project)
        page.tweak(page.project.on("main")[0].id, "bright", 1.3)
        steps = len(page.history.past)
        page.tweak(page.project.on("main")[0].id, "bright", 1.4)
        self.spin(.6)
        self.assertEqual(len(page.history.past), steps + 1)              # ползунок — один шаг истории
        page.to_beat()
        page.duck()
        self.assertTrue(any(c.volume < .5 for c in page.project.on("sound")))
        clip = page.project.on("main")[-1]
        for size in ((980, 680), (1600, 980)):
            page.setGeometry(0, 0, *size)
            for mode in ("table", "film", "reel"):
                page.turn_mode(mode)
                self.spin(.1)
                items = [i for i in (page.view, page.ribbon, page.play_bar, page.edit_bar, page.look_bar, page.smart_bar) if i.isVisible()]
                if mode != "film":
                    items += [page.shelf, page.props]
                for n, a in enumerate(items):
                    self.assertTrue(page.rect().contains(a.geometry()), (mode, size, a, a.geometry()))
                    for b in items[n + 1:]:
                        self.assertFalse(a.geometry().intersects(b.geometry()), (mode, size, a, b, a.geometry(), b.geometry()))
        out = self.file("out.mp4")
        page.make(out, "small")
        self.spin(90, lambda: not page.work.running)
        self.assertAlmostEqual(convert.probe(out)["duration"], page.project.duration(), delta=.15)
        self.assertTrue(clip.id)
        self.assertTrue(page.escape())
        self.assertFalse(page.escape())
        self.spin(.7)
        self.shot("recent")
        self.assertEqual(len(page.start.rows), 1)
        ident = page.start.rows[0][0]
        kept = page.project.to_json()
        page.open(ident)
        self.assertEqual(Project.from_json(page.project.to_json()).duration(), Project.from_json(kept).duration())
        page.escape()
        self.store.place(ident).write_text("{обрыв", encoding="utf-8")
        page.open(ident)
        self.assertTrue(page.starting and "не открывается" in page.message)

    def test_ribbon_hand(self):
        """Мышь на ленте: тянем край, несём клип, стык и отмена."""
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QMouseEvent
        page = self.page
        page.new("16:9")
        for name in ("Рассвет.mp4", "Кофе.mp4", "Улица.mp4"):
            page.take([self.file(name)], ("main", 99.0))
            count = len(page.project.clips)
            self.spin(10, lambda: len(page.project.clips) > count)
        self.spin(.3)
        tape = page.ribbon
        tape.fit()

        def mouse(kind, at):
            event = QMouseEvent(kind, at, tape.mapToGlobal(at), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
            {QEvent.MouseButtonPress: tape.mousePressEvent, QEvent.MouseMove: tape.mouseMoveEvent, QEvent.MouseButtonRelease: tape.mouseReleaseEvent}[kind](event)
        names = lambda: [os.path.basename(c.path)[:-4] for c in page.project.on("main")]
        self.assertEqual(names(), ["Рассвет", "Кофе", "Улица"])
        box = tape.box(page.project.on("main")[0])
        edge = QPointF(box.right() - 3, box.center().y() + 12)
        mouse(QEvent.MouseButtonPress, edge)
        for n in range(1, 6):
            mouse(QEvent.MouseMove, edge - QPointF(tape.scale * .4 * n, 0))
        mouse(QEvent.MouseButtonRelease, edge - QPointF(tape.scale * 2, 0))
        self.assertAlmostEqual(page.project.on("main")[0].dur, 3.0, delta=.15)
        check(self, page.project)
        box = tape.box(page.project.on("main")[2])
        at = box.center() + QPointF(0, 14)
        mouse(QEvent.MouseButtonPress, at)
        mouse(QEvent.MouseMove, at - QPointF(40, 0))
        mouse(QEvent.MouseMove, QPointF(tape.x(.2), at.y()))
        page.grab()
        mouse(QEvent.MouseButtonRelease, QPointF(tape.x(.2), at.y()))
        self.assertEqual(names(), ["Улица", "Рассвет", "Кофе"])
        check(self, page.project)
        page.do_undo()
        self.assertEqual(names(), ["Рассвет", "Кофе", "Улица"])
        page.do_undo()
        self.assertAlmostEqual(page.project.on("main")[0].dur, 5.0, delta=.1)
        joint = page.project.on("main")[1]
        top, high = tape.lanes()["main"]
        mouse(QEvent.MouseButtonPress, QPointF(tape.x(joint.start), top + high / 2))
        self.assertEqual((page.shelf.key, page.ribbon.selected), ("trans", joint.id))


class Sheet(unittest.TestCase):
    def test_sizes_and_weight(self):
        from lovi.editor import exportview as view
        self.assertEqual(view.sized((1080, 1920), 720), (720, 1280))
        self.assertEqual(view.sized((1920, 1080), "own"), (1920, 1080))
        self.assertLess(view.weight((1920, 1080), 30, 10, "h264", "small"), view.weight((1920, 1080), 30, 10, "h264", "high"))


if __name__ == "__main__":
    unittest.main()


def test_fix_word_keeps_punctuation_and_can_replace_everywhere():
    from lovi.editor.model import Clip, Project, swap
    assert swap("Serou!", "zero") == "Zero!"
    p = Project()
    p.clips = [Clip(id=1, track="main", path="a.mp4", kind="video", length=10, start=0, dur=10)]
    p.speech = {"a.mp4": [["Serou", 1, 1.4], ["сахара.", 2, 2.4], ["serou!", 3, 3.4]]}
    assert p.rename(1, "Zero") == 1 and p.speech["a.mp4"][2][0] == "serou!"
    p.speech["a.mp4"][0][0] = "Serou"
    assert p.rename(1, "zero", everywhere=True) == 2
    assert [w for w, _, _ in p.speech["a.mp4"]] == ["Zero", "сахара.", "zero!"]
