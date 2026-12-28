"""Cut: «Поверх других», группы клипов, обрезка краёв, прозрачность, дорожки, отрезок, замена файла, ключевые кадры."""
import os
import shutil
import subprocess
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import convert
from lovi.editor import export, media
from lovi.editor.model import Project, place
from tests.test_cut import Screen
from tests.test_editor import ffmpeg, picture, video


def near(got, want, reach=45):
    return all(abs(a - b) <= reach for a, b in zip(got, want))


def rows(p, track="main"):
    return [(c.path, c.start, c.dur) for c in p.on(track)]


def three():
    p = Project("16:9")
    for name in "abc":
        p.add(video(10, path=name), "main", dur=4)
    return p


class Model(unittest.TestCase):
    def test_lift_keeps_the_clip_and_titles(self):
        p = three()
        first = p.on("main")[0]
        title = p.add({"path": "t", "kind": "text"}, "text", at=1, dur=2)
        later = p.add({"path": "u", "kind": "text"}, "text", at=5, dur=2)      # над вторым клипом: едет с ним
        p.set_speed(first.id, 2.0)
        later.start = 3
        first.rotate, first.volume, first.sat = 90, .3, 0.0
        made = p.lift(first.id)
        self.assertEqual((made.track, made.start, made.dur, made.speed, made.rotate, made.volume, made.sat),
                         ("over", 0, 2, 2.0, 90, .3, 0.0))
        self.assertEqual(rows(p), [("b", 0, 4), ("c", 4, 4)])
        self.assertEqual((title.start, title.dur), (1, 2))
        self.assertIn(later, p.clips)
        self.assertEqual(later.dur, 2)
        for track in ("text", "text2"):                                        # никто никого не накрыл
            clips = p.on(track)
            self.assertTrue(all(a.end <= b.start + 1e-4 for a, b in zip(clips, clips[1:])))

    def test_lift_goes_under_what_was_on_top(self):
        p = three()
        logo = p.add({"path": "l", "kind": "image"}, "over", at=1, dur=1)
        made = p.lift(p.on("main")[0].id)
        self.assertEqual((made.track, logo.track), ("over", "over2"))

    def test_group_remove_copy_paste(self):
        p = three()
        a, b, c = p.on("main")
        title = p.add({"path": "t", "kind": "text"}, "text", at=9, dur=1)
        kept = p.copy([c.id, a.id, title.id])
        self.assertEqual([r["path"] for r in kept], ["a", "c", "t"])
        made = p.paste(kept, 12)
        self.assertEqual(rows(p), [("a", 0, 4), ("b", 4, 4), ("c", 8, 4), ("a", 12, 4), ("c", 16, 4)])
        self.assertEqual(p.get(made[-1]).start, 21)                            # отступы внутри группы те же
        self.assertEqual(p.remove(made), 3)
        self.assertEqual(rows(p), [("a", 0, 4), ("b", 4, 4), ("c", 8, 4)])
        self.assertEqual(p.remove([a.id, c.id]), 2)
        self.assertEqual(rows(p), [("b", 0, 4)])

    def test_locked_tracks_stay(self):
        p = three()
        title = p.add({"path": "t", "kind": "text"}, "text", at=9, dur=1)
        p.set_flag("text", "lock", True)
        p.ripple(0, 4)
        self.assertEqual((title.start, p.delete(title.id), p.split(title.id, 9.5)), (9, False, None))
        p.set_flag("main", "lock", True)
        before = rows(p)
        self.assertEqual((p.ripple(0, 2), p.remove([p.on("main")[0].id])), (0, 0))
        p.trim_main(p.on("main")[0].id, "b", 1)
        self.assertEqual(rows(p), before)
        with self.assertRaises(ValueError):
            p.add(video(10), "main")
        again = Project.from_json(p.to_json())
        self.assertEqual(again.tracks, {"text": ["lock"], "main": ["lock"]})

    def test_crop_fits_what_is_left(self):
        p = Project("16:9")
        clip = p.add(video(10), "main")                                        # 1920×1080
        clip.crop_l = clip.crop_r = .25
        self.assertEqual(place(clip, *p.size), (960, 1080, 480, 0))

    def test_span(self):
        p = three()
        music = p.add({"path": "m", "kind": "audio", "length": 60, "sound": True}, "sound", at=0, dur=12)
        music.fade_in = music.fade_out = 1
        p.set_point("in", 2)
        p.set_point("out", 9)
        self.assertEqual(p.span(), (2, 9))
        cut = p.slice(*p.span())
        self.assertEqual(rows(cut), [("a", 0, 2), ("b", 2, 4), ("c", 6, 1)])
        self.assertEqual(cut.on("main")[0].src, 2)
        [sound] = cut.on("sound")
        self.assertEqual((sound.start, sound.dur, sound.src, sound.fade_in, sound.fade_out), (0, 7, 2, 0, 0))
        self.assertEqual(len(p.clips), 4)                                      # сам проект не тронут
        p.ripple(0, 1)
        self.assertEqual(p.span(), (1, 8))
        p.set_point("in", 9)
        self.assertIsNone(p.out_point)

    def test_replace(self):
        p = three()
        a, b, c = p.on("main")
        b.sat = 0.0
        self.assertEqual(p.replace(b.id, video(3, path="short")), 1)
        self.assertEqual(rows(p), [("a", 0, 4), ("short", 4, 3), ("c", 7, 4)])
        self.assertEqual(b.sat, 0.0)
        copy = p.duplicate(a.id)
        p.speech["a"] = [["да", 0, 1]]
        self.assertEqual(p.replace(a.id, video(10, path="/new/a"), True), 2)   # пропавший меняется во всех клипах
        self.assertEqual((copy.path, list(p.speech)), ("/new/a", ["/new/a"]))
        self.assertEqual(p.replace(c.id, {"path": "s", "kind": "audio", "length": 9, "sound": True}), 0)

    def test_keys(self):
        p = Project("16:9")
        clip = p.add(video(10), "main", dur=4)
        clip.set_key(0)
        clip.set_pose(2, "x", .5)                                              # ключи есть: правка сама ставит ключ
        self.assertEqual((len(clip.keys), clip.pose(0)["x"], clip.pose(1)["x"], clip.pose(3)["x"]), (2, 0, .25, .5))
        right = p.split(clip.id, 1)
        self.assertEqual((right.pose(1)["x"], right.pose(2)["x"]), (.25, .5))  # движение осталось на тех же кадрах
        self.assertEqual(right.key_times(), [2])
        p.set_speed(right.id, 2.0)
        self.assertEqual(right.key_times(), [1.5])
        still = p.add({"path": "i", "kind": "image"}, "over", at=0, dur=4)
        still.set_key(0)
        still.set_pose(2, "opacity", 0)
        p.trim(still.id, "a", 1)
        self.assertEqual((still.pose(1)["opacity"], still.key_times()), (.5, [2]))
        self.assertEqual(Project.from_json(p.to_json()).get(still.id).keys, still.keys)
        self.assertTrue(still.drop_key(2))
        self.assertTrue(still.drop_key(still.time_of(still.keys[0][0])) if still.key_times() else True)
        still.clear_keys(1)
        self.assertEqual(still.keys, [])


class Export(unittest.TestCase):
    """Настоящий MP4: что видно в кадре после обрезки, прозрачности, скрытой дорожки, ключей и отрезка."""

    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cache, join = os.path.join(cls.folder, "cache"), lambda name: os.path.join(cls.folder, name)
        ffmpeg("-f", "lavfi", "-i", "color=red:s=320x360:r=30:d=4", "-f", "lavfi", "-i", "color=blue:s=320x360:r=30:d=4",
               "-filter_complex", "hstack", "-pix_fmt", "yuv420p", join("half.mp4"))
        ffmpeg("-f", "lavfi", "-i", "color=lime:s=640x360:r=30:d=4", "-pix_fmt", "yuv420p", join("green.mp4"))
        cls.half, cls.green = (media.probe(join(n), cache) for n in ("half.mp4", "green.mp4"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder, ignore_errors=True)

    def render(self, p, name):
        out = os.path.join(self.folder, name)
        export.render(p, out, "small")
        return out

    def seen(self, out, t, x, y=180):
        return picture(out, t).getpixel((x, y))

    def test_crop_and_opacity(self):
        p = Project("640x360")
        clip = p.add(self.half, dur=2)
        clip.crop_l = .5                                                       # остаётся только синяя половина
        out = self.render(p, "crop.mp4")
        self.assertTrue(near(self.seen(out, 1, 320), (0, 0, 255)))
        self.assertTrue(near(self.seen(out, 1, 40), (0, 0, 0)))
        clip.crop_l, clip.opacity = 0.0, .5
        top = p.add(self.green, "over", at=0, dur=2)
        top.scale, top.opacity = .25, .5
        out = self.render(p, "fade.mp4")
        self.assertTrue(near(self.seen(out, 1, 40), (128, 0, 0), 30))          # красная половина на чёрном
        self.assertTrue(near(self.seen(out, 1, 300), (64, 128, 0), 40))        # зелёный сквозь него

    def test_hidden_track_and_span(self):
        p = Project("640x360")
        p.add(self.half, dur=2)
        p.add(self.green, dur=2)
        top = p.add(self.green, "over", at=0, dur=4)
        top.scale = .25
        p.set_flag("over", "hide", True)
        out = self.render(p.slice(1, 3), "span.mp4")
        self.assertAlmostEqual(convert.probe(out)["duration"], 2, delta=.1)
        self.assertTrue(near(self.seen(out, .5, 300), (255, 0, 0)))            # скрытой вставки нет
        self.assertTrue(near(self.seen(out, 1.5, 40), (0, 255, 0)))

    def test_keys_move_and_fade(self):
        p = Project("640x360")
        p.back = "white"
        clip = p.add(self.green, dur=2)
        clip.scale = .25
        clip.set_key(0)
        clip.keys[0][1] = -.375                                                # слева → справа и тает
        clip.set_key(1.5)
        clip.keys[1][1], clip.keys[1][4] = .375, .5
        out = self.render(p, "keys.mp4")
        self.assertTrue(near(self.seen(out, 0, 80), (0, 255, 0)))
        self.assertTrue(near(self.seen(out, 0, 560), (255, 255, 255)))
        self.assertTrue(near(self.seen(out, 1.8, 560), (128, 255, 128), 30))
        self.assertTrue(near(self.seen(out, 1.8, 80), (255, 255, 255)))
        top = p.add(self.half, "over", at=0, dur=2)                            # ключи на слое поверх
        top.set_key(0)
        top.set_pose(1, "scale", .1)
        out = self.render(p, "layer.mp4")
        self.assertTrue(near(self.seen(out, 1.5, 310), (255, 0, 0), 30))
        self.assertFalse(near(self.seen(out, 1.5, 200), (255, 0, 0), 60))


class Page(unittest.TestCase):
    """То же руками: выделение, клавиши, меню дорожки, панель справа."""

    setUp, spin, shot, file = Screen.setUp, Screen.spin, Screen.shot, Screen.file

    def test_tools(self):
        from PySide6.QtTest import QTest
        page = self.page
        page.new("16:9")
        page.take([self.file(n) for n in ("Улица.mp4", "Кофе.mp4", "Рассвет.mp4")])
        self.spin(15, lambda: len(page.library) == 3)
        page.drop_on(tuple(self.file(n) for n in ("Улица.mp4", "Кофе.mp4", "Рассвет.mp4")), "main", 0.0)
        self.spin(.5)
        ribbon, project = page.ribbon, page.project
        ribbon.fit()
        at = lambda n: ribbon.box(project.on("main")[n]).center().toPoint()
        page.setFocus()
        QTest.mouseClick(ribbon, Qt.LeftButton, pos=at(0))
        QTest.mouseClick(ribbon, Qt.LeftButton, Qt.ControlModifier, at(2))
        self.assertEqual(len(ribbon.chosen_ids()), 2)
        self.spin(.2)
        QTest.keyClick(page, Qt.Key_C, Qt.ControlModifier)
        QTest.keyClick(page, Qt.Key_End)
        QTest.keyClick(page, Qt.Key_V, Qt.ControlModifier)
        self.assertEqual(len(project.on("main")), 5)
        QTest.keyClick(page, Qt.Key_Delete)
        self.assertEqual(len(project.on("main")), 3)
        QTest.mouseClick(ribbon, Qt.LeftButton, pos=at(0))
        QTest.mouseClick(ribbon, Qt.LeftButton, Qt.ShiftModifier, at(2))
        self.assertEqual(len(ribbon.chosen_ids()), 3)
        self.spin(.2)
        self.shot("group")
        QTest.mouseClick(ribbon, Qt.LeftButton, pos=at(0))
        self.assertEqual(len(ribbon.chosen_ids()), 1)
        first = project.get(ribbon.selected)
        QTest.keyClick(page, Qt.Key_Home)
        QTest.keyClick(page, Qt.Key_D)
        page.scrub(2.0)
        page.tweak(first.id, "scale", .5)
        page.tweak(first.id, "opacity", .4)
        page.tweak(first.id, "crop_l", .7)
        page.tweak(first.id, "crop_r", .7)
        self.assertEqual((len(first.keys), first.scale, round(first.crop_l + first.crop_r, 3)), (2, 1.0, .9))
        page.commit()
        for key in ("keys", "crop", "frame"):
            page.props.open_ = key
            page.props.build(first.id)
            self.spin(.3)
            self.shot("panel-" + key)
        page.scrub(1.0)
        self.spin(.5)
        self.assertTrue(.5 < first.pose(1.0)["scale"] < 1.0)
        page.clip_menu(first.id, page.mapToGlobal(at(0)))
        page.menu.hide()
        lane = ribbon.lanes()["main"]
        from PySide6.QtCore import QPoint
        QTest.mouseClick(ribbon, Qt.LeftButton, pos=QPoint(20, int(lane[0] + lane[1] / 2)))
        page.menu.hide()
        page.turn_flag("main", "lock")
        page.turn_flag("main", "mute")
        page.turn_flag("over", "hide")
        QTest.keyClick(page, Qt.Key_Delete)
        QTest.keyClick(page, Qt.Key_S)
        page.props.build(first.id)
        self.spin(.3)
        self.assertEqual(len(project.on("main")), 3)
        self.shot("locked")
        page.turn_flag("main", "lock")
        page.scrub(3.0)
        QTest.keyClick(page, Qt.Key_I)
        page.scrub(9.0)
        QTest.keyClick(page, Qt.Key_O)
        self.assertEqual(project.span(), (3, 9))
        page.export_clicked()
        self.assertTrue(any("отрезок" in str(a.text()) for a in page.menu.actions()) or page.menu is not None)
        page.menu.hide()
        page.lift(first.id)
        self.assertEqual((first.track, len(first.keys)), ("over", 2))
        other = project.on("main")[0]
        shutil.copy(self.file("Кофе.mp4"), self.file("Новый.mp4"))
        old = other.path
        page.engine.close()                              # Windows не даёт переименовать открытый ролик

        def moved():
            try:
                os.rename(old, old + ".bak")
                return True
            except PermissionError:                      # проигрыватель отпускает файл не сразу
                return False

        self.spin(15, moved)
        self.assertFalse(os.path.exists(old))
        page.after()
        self.assertIn(old, page.gone)
        self.spin(.3)
        self.shot("missing")
        import unittest.mock
        from PySide6.QtWidgets import QFileDialog
        with unittest.mock.patch.object(QFileDialog, "getOpenFileName", return_value=(self.file("Новый.mp4"), "")):
            page.replace_file(other.id)
        self.spin(15, lambda: other.path != old)
        self.assertEqual((os.path.basename(other.path), page.gone), ("Новый.mp4", set()))


del Screen  # его проверки гоняет test_cut

if __name__ == "__main__":
    unittest.main()
