"""Photo: история правок, «Авто», пипетка, кривая, свои фильтры и одно фото на все режимы."""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PIL import Image
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from lovi import photo, toolbox  # noqa: E402


def spin(ready, seconds=12):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not (ready() if callable(ready) else False):
        app.processEvents()
        time.sleep(.01)
    return ready() if callable(ready) else True


def scene(cast=(0, 0, 0), dark=1.0):
    """Серая стена, тёмный пол и красный мяч, сдвинутые в нужный оттенок."""
    data = np.zeros((240, 360, 3), np.float32)
    data[:150] = 170
    data[150:] = 70
    data[90:190, 130:230] = (190, 50, 40)
    data += np.linspace(-25, 25, 360)[None, :, None]
    return Image.fromarray(np.clip(data * dark + np.array(cast), 0, 255).astype(np.uint8)).convert("RGBA")


class Colour(unittest.TestCase):
    def test_curve_goes_through_its_points_without_bumps(self):
        self.assertTrue(np.allclose(photo.bend(photo.LINE), np.linspace(0, 255, 1024), atol=.01))
        points = ((0, 10), (60, 30), (70, 120), (200, 130), (255, 250))
        line = photo.bend(points)
        for x, y in points:
            self.assertAlmostEqual(float(line[round(x / 255 * 1023)]), y, delta=2.5)
        self.assertGreaterEqual(float(np.diff(line).min()), -1e-3)

    def test_curve_changes_picture_and_channel(self):
        look = photo.neutral()
        self.assertFalse(photo.changed(look))
        look["curve"] = (photo.LINE, ((0, 0), (128, 190), (255, 255)), photo.LINE, photo.LINE)
        self.assertTrue(photo.colored(look))
        before, after = np.asarray(scene())[..., :3].astype(int), np.asarray(photo.apply(scene(), look))[..., :3].astype(int)
        self.assertGreater((after - before)[..., 0].mean(), 15)
        self.assertLess(abs((after - before)[..., 1:]).max(), 2)

    def test_pipette_makes_the_spot_grey(self):
        for cast in ((30, 0, -28), (-22, 4, 30), (8, 26, 5)):
            picture = scene(cast)
            look = photo.neutral()
            look.update(photo.white(picture.getpixel((40, 60)), look))
            r, g, b, _ = photo.apply(picture, look).getpixel((40, 60))
            self.assertLess(max(r, g, b) - min(r, g, b), 5, cast)

    def test_auto_helps_and_stays_calm(self):
        dark = scene(dark=.4)
        made = photo.auto(dark)
        self.assertGreater(made["ex"], 25)
        self.assertGreater(np.asarray(photo.apply(dark, {**photo.neutral(), **made}))[..., :3].mean(),
                           np.asarray(dark)[..., :3].mean() * 1.25)
        warm = photo.auto(scene((26, 0, -26)))
        self.assertLess(warm["te"], -8)
        fine = photo.auto(scene())
        self.assertLess(abs(fine["ex"]), 30)
        self.assertLess(abs(fine.get("te", 0)), 6)
        self.assertEqual(photo.auto(Image.new("RGBA", (50, 50), (0, 0, 0, 0))), {})

    def test_own_filter_survives_settings(self):
        import json
        look = photo.neutral()
        look.update(ex=20, hs3=-40, filter=7, k=60, crop=(0, 0, .5, 1), curve=(((0, 0), (90, 120), (255, 255)), *photo.STRAIGHT[1:]))
        saved = json.loads(json.dumps(photo.recipe(look)))
        self.assertNotIn("crop", saved)
        self.assertEqual({**look, **photo.cooked(saved)}, look)
        broken = photo.cooked({"curve": [[1]], "ex": "много", "filter": 999, "чужое": 1})
        self.assertEqual(broken, photo.cooked({}))


class Flow(unittest.TestCase):
    def setUp(self):
        from lovi import ui
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        patch = mock.patch.object(ui.store, "save_settings", lambda *_: None)
        patch.start()
        self.addCleanup(patch.stop)
        self.src = os.path.join(self.tmp, "стена.jpg")
        scene().convert("RGB").save(self.src, quality=95)
        self.win = ui.Window()
        self.addCleanup(self.win.close)
        self.win.resize(1280, 860)
        self.win.show()
        self.win.open_target("photo")
        self.page = self.win.findChild(toolbox.PhotoEdit)
        self.hub = self.page.parentWidget()
        self.hub.add([self.src])
        spin(lambda: self.page.small is not None and self.win.tools.curtain is None)      # инструмент открылся до конца

    def set(self, key, value):
        self.page.moved(key, value)
        self.page.note()

    def test_steps_back_and_forth(self):
        page = self.page
        self.assertFalse(page.undo_btn.isEnabled())
        self.set("ex", 30)
        self.set("co", -20)
        page.turn()
        page.note()
        self.assertEqual(len(page.past), 3)
        page.undo()
        self.assertEqual((page.look["turn"], page.look["co"], page.look["ex"]), (0, -20, 30))
        page.undo()
        page.undo()
        self.assertFalse(photo.changed(page.look))
        self.assertFalse(page.undo_btn.isEnabled())
        page.redo()
        self.assertEqual(page.look["ex"], 30)
        self.set("sa", 10)
        self.assertFalse(page.redo_btn.isEnabled())
        page.reset()
        page.note()
        page.undo()
        self.assertEqual((page.look["ex"], page.look["sa"]), (30, 10))

    def test_drag_is_one_step_and_removed_object_returns(self):
        page = self.page
        for value in range(1, 30):
            page.moved("ex", value)
        spin(lambda: len(page.past) == 1, 3)
        self.assertEqual(len(page.past), 1)
        page.swap_picture(0, Image.new("RGB", (360, 240), "white"))
        self.assertNotEqual(page.paths, [self.src])
        page.undo()
        self.assertEqual(page.paths, [self.src])
        self.assertEqual(page.look["ex"], 29)
        page.redo()
        self.assertIn(page.paths[0], page.erased)

    def test_two_photos_keep_own_frames(self):
        other = os.path.join(self.tmp, "б.jpg")
        scene().convert("RGB").save(other)
        page = self.page
        self.hub.add([other])
        page.turn()
        page.note()
        page.show_at(1)
        self.set("ex", 12)
        page.undo()
        self.assertEqual(page.look["ex"], 0)
        page.undo()
        page.show_at(0)
        self.assertEqual(page.look["turn"], 0)

    def test_auto_toggles(self):
        page = self.page
        page.auto()
        made = dict(page.look)
        self.assertTrue(photo.changed(made))
        page.auto()
        self.assertFalse(photo.changed(page.look))

    def test_own_filters(self):
        page = self.page
        page.tab.select("filters")
        page.pick_tab("filters")
        self.set("ex", 25)
        page.own_name.setText("Закатный")
        page.keep_mine()
        page.pick_kind(len(photo.CATEGORIES))
        self.assertEqual([t.name for t in page.own_tiles], ["Закатный"])
        page.reset()
        page.own_tiles[0].click()
        self.assertEqual(page.look["ex"], 25)
        page.own_tiles[0].gone.emit()
        self.assertEqual(page.own_tiles, [])

    def test_one_photo_for_all_modes(self):
        page, hub = self.page, self.hub
        self.set("ex", 60)
        hub.open_mode("cutout")
        self.assertTrue(spin(lambda: hub.mode == "cutout"))
        cut = hub.active()
        self.assertEqual(len(cut.paths), 1)
        self.assertNotEqual(cut.paths[0], self.src)
        self.assertGreater(np.asarray(Image.open(cut.paths[0])).mean(), np.asarray(Image.open(self.src)).mean() + 15)
        self.assertEqual(os.path.basename(cut.paths[0]), "стена.jpg")
        self.assertEqual(cut.folder(cut.paths[0]), self.tmp)              # «рядом» — рядом с настоящим фото
        hub.open_mode("photo")                                            # ничего не сделали: правки живы
        self.assertEqual((page.paths, page.look["ex"]), ([self.src], 60))
        hub.open_mode("cutout")
        self.assertEqual(hub.mode, "cutout")                              # второй раз печь нечего
        done = os.path.join(self.tmp, "стена — без фона.png")
        scene().save(done)
        cut.outputs = [done]
        hub.open_mode("photo")
        self.assertEqual((page.paths, page.look["ex"]), ([done], 0))
        page.undo()                                                       # прежнее фото с правками рядом
        self.assertEqual((page.paths, page.look["ex"]), ([self.src], 60))
        page.redo()
        hub.open_mode("upscale")
        self.assertEqual([i["path"] for i in hub.active().items], [done])

    def test_folds(self):
        """Раскрыта одна складка, у остальных видно, сколько изменено; «сбросить» чистит только свою."""
        page = self.page
        self.assertEqual(page.folds.now, "light")
        self.set("ex", 20)
        self.set("co", 5)
        self.set("hs2", 30)
        counts = {key: fold.count for key, fold in page.folds.items.items()}
        self.assertEqual((counts["light"], counts["hsl"], counts["color"]), (2, 1, 0))
        page.folds.toggle("crop")
        self.assertEqual((page.tab.key(), page.cropper.isVisible()), ("crop", True))
        self.assertEqual([k for k, f in page.folds.items.items() if f.open], ["crop"])
        page.folds.toggle("crop")
        self.assertEqual((page.folds.now, page.tab.key(), page.cropper.isVisible()), ("", "edit", False))
        page.wipe("light")
        self.assertEqual((page.look["ex"], page.look["hs2"]), (0, 30))
        page.tab.select("filters")
        self.assertEqual(page.folds.now, "filters")

    def test_one_frame_for_all_modes(self):
        """Снимок и колонка стоят на тех же местах во всех режимах, и ничего не налезает. Главная кнопка — тоже,
        кроме «Убрать фон»: пока фон на месте, она в главной карточке вверху колонки."""
        hub = self.hub
        for size in ((1280, 860), (1000, 700)):
            hub.setGeometry(0, 0, *size)
            places = []
            for mode in ("photo", "upscale", "cutout"):
                hub.open_mode(mode)
                self.assertTrue(spin(lambda: hub.mode == mode))
                page = hub.active()
                page.refresh()
                go = page.run_btn if mode == "upscale" else page.go_btn
                places.append((page.view.geometry(), go.geometry().bottomRight()))
                side = page.folds.geometry() if mode != "cutout" else page.panel()
                self.assertFalse(hub.seg.geometry().intersects(side))
                self.assertFalse(page.view.geometry().intersects(side))
                self.assertLessEqual(go.geometry().bottom(), size[1])
                if mode == "cutout" and page.invites():
                    self.assertTrue(page.hero.geometry().contains(go.geometry()))
            self.assertEqual(places[0], places[1])
            self.assertEqual(places[1][0], places[2][0])
        hub.open_mode("photo")
        page, wide = self.page, self.page.view.width()
        page.handle.flip()
        self.assertTrue(spin(lambda: hub.gone_ == 1.0, 3))
        self.assertGreater(page.view.width(), wide + 250)
        page.handle.flip()
        self.assertTrue(spin(lambda: hub.gone_ == 0.0, 3))
        self.assertEqual(page.view.width(), wide)


if __name__ == "__main__":
    unittest.main()
