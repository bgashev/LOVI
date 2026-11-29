import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

try:
    import numpy
    from lovi import brush, toolwork
except ImportError:
    numpy = None

from PIL import Image  # noqa: E402


@unittest.skipIf(numpy is None, "нет numpy")
class Brush(unittest.TestCase):
    def setUp(self):
        # слева красное, справа синее
        self.photo = numpy.zeros((100, 200, 3), numpy.uint8)
        self.photo[:, :100] = (200, 30, 30)
        self.photo[:, 100:] = (30, 30, 200)
        self.edits = brush.Edits(200, 100)

    def stroke(self, points, **how):
        stroke = brush.Stroke(self.edits, self.photo, **how)
        for point in points:
            stroke.to(*point)
        stroke.finish()

    def test_plain_takes_everything_under_it(self):
        self.stroke([(70, 50), (130, 50)], erase=True, radius=15, soft=0)
        self.assertEqual((self.edits.cut[50, 80], self.edits.cut[50, 120]), (255, 255))
        self.assertEqual(self.edits.cut[5, 100], 0)

    def test_smart_stops_at_the_edge(self):
        self.stroke([(85, 20), (85, 80)], erase=True, radius=30, smart=True, grip=5)
        self.assertEqual(self.edits.cut[50, 70], 255)
        self.assertEqual(int(self.edits.cut[:, 100:].max()), 0)

    def test_smart_does_not_jump_to_same_color_elsewhere(self):
        self.photo[:, 120:] = (200, 30, 30)  # тот же красный за синей полосой
        self.stroke([(80, 50)], erase=True, radius=60, smart=True, grip=5)
        self.assertEqual(self.edits.cut[50, 80], 255)
        self.assertEqual(int(self.edits.cut[:, 122:].max()), 0)

    def test_restore_cancels_erase_and_undo(self):
        self.stroke([(50, 50)], erase=True, radius=20, soft=0)
        self.stroke([(50, 50)], erase=False, radius=10, soft=0)
        self.assertEqual((self.edits.cut[50, 50], self.edits.add[50, 50]), (0, 255))
        self.assertEqual(self.edits.cut[50, 65], 255)
        self.edits.undo()
        self.assertEqual((self.edits.cut[50, 50], self.edits.add[50, 50]), (255, 0))
        self.edits.clear()
        self.assertTrue(self.edits.empty())
        self.edits.undo()
        self.edits.undo()
        self.assertTrue(self.edits.empty())

    def test_edits_reach_the_saved_file(self):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "a.png")
        Image.fromarray(self.photo).resize((400, 200)).save(path)
        masks = {path: Image.new("L", (1024, 1024), 255)}
        self.stroke([(50, 50)], erase=True, radius=20, soft=0)
        out = Image.open(toolwork.cutout(path, folder, net=object(), masks=masks, edits=self.edits))
        self.assertEqual((out.getpixel((100, 100))[3], out.getpixel((300, 100))[3]), (0, 255))

    def test_click_with_stand_in_network(self):
        class Net:
            def __init__(self, out):
                self.out = out

            def get_inputs(self):
                return [type("In", (), {"name": "input_image"})]

            def run(self, _, feed):
                return [self.out(feed)]

        def decode(feed):
            height, width = (int(v) for v in feed["orig_im_size"])
            out = numpy.full((1, 1, height, width), -20, numpy.float32)
            out[..., 20:60, 20:90] = 20
            return out

        clicker = brush.Clicker(Image.fromarray(self.photo),
                                (Net(lambda feed: numpy.zeros((1, 256, 64, 64))), Net(decode)))
        box = brush.click(self.edits, clicker, 50, 40, erase=True)
        self.assertEqual(box, (19, 19, 91, 61))
        self.assertEqual((self.edits.cut[40, 50], self.edits.cut[80, 150]), (255, 0))
        self.edits.undo()
        self.assertTrue(self.edits.empty())

    def test_bad_download(self):
        folder = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {"LOVI_DATA": folder}):
            with self.assertRaises(toolwork.Failed):
                brush.fetch(opener=lambda url: io.BytesIO(b"junk"))
            self.assertFalse(brush.ready())


if __name__ == "__main__":
    unittest.main()
