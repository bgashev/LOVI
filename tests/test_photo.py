import os
import tempfile
import unittest

from PIL import Image, ImageChops, ImageStat

from lovi import photo


class Photo(unittest.TestCase):
    def setUp(self):
        self.image = Image.new("RGBA", (360, 240), (120, 90, 60, 255))

    def look(self, **values):
        return {**photo.neutral(), **values}

    def mean(self, image):
        return ImageStat.Stat(image.convert("RGB")).mean

    def test_neutral_changes_nothing(self):
        out = photo.apply(self.image, photo.neutral())
        self.assertIsNone(ImageChops.difference(out.convert("RGB"),
                                                self.image.convert("RGB")).getbbox())

    def test_light_warmth_and_gray(self):
        self.assertGreater(sum(self.mean(photo.apply(self.image, self.look(ex=50)))), 270 + 50)
        warm = self.mean(photo.apply(self.image, self.look(te=80)))
        self.assertTrue(warm[0] > 120 and warm[2] < 60)
        gray = self.mean(photo.apply(self.image, self.look(sa=-100)))
        self.assertLess(max(gray) - min(gray), 1.5)

    def test_three_grains_differ_and_repeat(self):
        made = [photo.apply(self.image, self.look(g=80, gt=kind)) for kind in range(3)]
        for first, second in ((0, 1), (1, 2), (0, 2)):
            self.assertIsNotNone(ImageChops.difference(made[first].convert("RGB"),
                                                       made[second].convert("RGB")).getbbox())
        again = photo.apply(self.image, self.look(g=80, gt=2))
        self.assertEqual(again.tobytes(), made[2].tobytes())
        r, g, _ = made[0].convert("RGB").split()  # плёночное зерно бесцветное
        self.assertLess(ImageStat.Stat(ImageChops.difference(
            ImageChops.subtract(r, g, 1, 128), Image.new("L", r.size, 158))).mean[0], 2)

    def test_filters_work_and_strength_zero_is_original(self):
        for index in range(1, len(photo.FILTERS)):
            self.assertTrue(photo.changed(self.look(filter=index)))
            self.assertFalse(photo.changed(self.look(filter=index, k=0)))
            photo.apply(self.image, self.look(filter=index))

    def test_six_sections_of_nine_distinct_filters(self):
        self.assertEqual([len(group) for _, group in photo.CATEGORIES], [9] * 6)
        self.assertEqual(len({name for name, _ in photo.FILTERS}), 55)
        picture = Image.new("RGBA", (48, 32), (180, 90, 60, 255))
        picture.paste((40, 120, 200, 255), (0, 0, 24, 32))
        made = {photo.apply(picture, self.look(filter=i)).tobytes() for i in range(55)}
        self.assertEqual(len(made), 55)

    def test_sharpness_raises_edges_only(self):
        picture = Image.new("RGBA", (80, 40), (90, 90, 90, 255))
        picture.paste((160, 160, 160, 255), (40, 0, 80, 40))
        out = photo.apply(picture, self.look(sp=100)).convert("L")
        self.assertLess(out.getpixel((39, 20)), 90)
        self.assertGreater(out.getpixel((40, 20)), 160)
        self.assertEqual((out.getpixel((5, 20)), out.getpixel((75, 20))), (90, 160))

    def test_strips_have_no_seams(self):
        tall = Image.new("RGBA", (64, photo.STRIP + 90), (100, 100, 100, 255))
        whole = photo.apply(tall, self.look(g=60, vg=40))
        before, photo.STRIP = photo.STRIP, 4096
        try:
            once = photo.apply(tall, self.look(g=60, vg=40))
        finally:
            photo.STRIP = before
        self.assertEqual(whole.tobytes(), once.tobytes())

    def test_save_keeps_transparency(self):
        folder = tempfile.mkdtemp()
        source = os.path.join(folder, "cat.png")
        Image.new("RGBA", (80, 60), (10, 200, 10, 0)).save(source)
        out = photo.save(source, folder, self.look(ex=20))
        self.assertTrue(out.endswith(".png"))
        self.assertEqual(Image.open(out).getchannel("A").getextrema(), (0, 0))
        Image.new("RGB", (80, 60), "red").save(os.path.join(folder, "dog.jpg"))
        self.assertTrue(photo.save(os.path.join(folder, "dog.jpg"), folder,
                                   self.look(filter=1)).endswith(".jpg"))

    def quarters(self):
        """Кадр 40×20: слева красный, справа синий."""
        image = Image.new("RGBA", (40, 20), (255, 0, 0, 255))
        image.paste((0, 0, 255, 255), (20, 0, 40, 20))
        return image

    def test_turn_mirror_and_crop(self):
        look = self.look()
        look.update(photo.turned(look))
        out = photo.frame(self.quarters(), look)
        self.assertEqual((out.size, out.getpixel((10, 2))[:3]), ((20, 40), (255, 0, 0)))
        seen = photo.frame(self.quarters(), look).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        look.update(photo.mirrored(look))  # зеркалит то, что видно, даже после поворота
        self.assertEqual(photo.frame(self.quarters(), look).tobytes(), seen.tobytes())
        left = photo.frame(self.quarters(), self.look(crop=(0, 0, .5, 1)))
        self.assertEqual(left.getcolors(), [(400, (255, 0, 0, 255))])

    def test_crop_follows_the_turn(self):
        look = self.look(crop=(0, 0, .5, .5))
        before = photo.frame(self.quarters(), look).transpose(Image.Transpose.ROTATE_270)
        look.update(photo.turned(look))
        self.assertEqual(photo.frame(self.quarters(), look).tobytes(), before.tobytes())

    def test_tilt_leaves_no_empty_corners(self):
        for size in ((600, 400), (300, 900)):
            for tilt in (-150, -7, 40, 150):
                out = photo.frame(Image.new("RGBA", size, (9, 99, 9, 255)), self.look(tilt=tilt))
                self.assertEqual(out.getchannel("A").getextrema(), (255, 255), (size, tilt))
                self.assertLess(out.width, size[0])
                self.assertAlmostEqual(out.width / out.height, size[0] / size[1], delta=.02)

    def test_ratio_fits_the_frame(self):
        for key, _, want in photo.RATIOS:
            x0, y0, x1, y1 = photo.fit(key, 600, 400)
            self.assertTrue(0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1)
            if want:
                self.assertAlmostEqual((x1 - x0) * 600 / ((y1 - y0) * 400), want, places=3)

    def test_crop_alone_is_saved(self):
        folder = tempfile.mkdtemp()
        source = os.path.join(folder, "a.jpg")
        Image.new("RGB", (80, 60), "red").save(source)
        look = self.look(crop=(0, 0, .5, 1))
        self.assertTrue(photo.changed(look))
        self.assertEqual(Image.open(photo.save(source, folder, look)).size, (40, 60))


if __name__ == "__main__":
    unittest.main()
