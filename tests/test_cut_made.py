import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.editor import made  # noqa: E402

APP = QApplication.instance() or QApplication([])


class Made(unittest.TestCase):
    def test_every_preset_draws(self):
        for _, own in made.GRADS:
            image = made.picture({**made.GRAD, **own}, (320, 180))
            self.assertEqual((image.width(), image.height()), (320, 180))
        for _, own, _at in made.SHAPES:
            image = made.picture({**made.SHAPE, **own}, (320, 180))
            self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(0, image.width(), 2) for y in range(0, image.height(), 2)), own["form"])

    def test_bottom_gradient_fades_upwards(self):
        image = made.picture(made.GRAD, (200, 200))
        self.assertEqual(image.pixelColor(100, 5).alpha(), 0)
        self.assertGreater(image.pixelColor(100, 199).alpha(), 190)

    def test_every_texture_and_foreign_values(self):
        for key, _ in made.TEXTURES:
            made.picture({**made.SHAPE, "texture": key, "second": "#4DA3FF", "tilt": 30}, (320, 180))
        spec = made.clean({"made": "shape", "form": "дом", "wide": 900, "high": "x"})
        self.assertEqual((spec["form"], spec["wide"], spec["high"]), ("rect", 100, made.SHAPE["high"]))

    def test_render_is_a_material(self):
        info = made.render(made.GRAD, (320, 180), tempfile.mkdtemp())
        self.assertEqual((info["kind"], info["width"]), ("image", 320))
        self.assertTrue(os.path.isfile(info["path"]))
