"""Cut: магнитная лента, слова, доли, цвет, субтитры, переходы и готовый ролик."""
import os
import random
import subprocess
import tempfile
import unittest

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
                self.assertTrue(any(image.pixelColor(x, round(high * .8)).alpha() for x in range(0, wide, 5)))

    def test_joined(self):
        p = Project("led")
        self.add(p, "red", dur=1.0)
        two = self.add(p, "blue", dur=1.0)
        two.join, two.join_dur = "fade", .5
        self.assertEqual([round(anim.joined(two, t), 2) for t in (1.0, 1.25, 1.5, 1.9)], [0, .5, 1, 1])
        self.assertEqual(q(1.0), 1.0)
        self.assertTrue(QColor("#fff").isValid())


if __name__ == "__main__":
    unittest.main()
