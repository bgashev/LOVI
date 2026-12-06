"""3D-объекты: сетка, запись и чтение GLB/OBJ/STL, правки, плашка «Рой» и окно просмотра."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.llm import mesh3d, shape3d, shapecard, viewer3d  # noqa: E402


class Meshes(unittest.TestCase):
    def test_round_trip(self):
        mesh = mesh3d.sample("узел")
        folder = tempfile.mkdtemp()
        for suffix in (".glb", ".obj", ".stl"):
            path = mesh3d.save(mesh, os.path.join(folder, "a" + suffix))
            back = mesh3d.load(path)
            self.assertEqual(len(back.faces), len(mesh.faces))
            self.assertAlmostEqual(back.size()[1], mesh.size()[1], places=3)

    def test_edits(self):
        mesh = mesh3d.sample("ваза")
        self.assertAlmostEqual(mesh.scaled_to(100).size()[1], 100, places=2)
        self.assertEqual(len(mesh.smooth().verts), len(mesh.verts))
        self.assertAlmostEqual(float(mesh.verts[:, 1].min()), 0.0, places=5)

    def test_job_saves_file(self):
        os.environ["LOVI_DATA"] = tempfile.mkdtemp()
        shape3d.BUILD = lambda prompt, progress, cancelled: mesh3d.sample(prompt)
        seen = []
        path = shape3d.generate("ваза", lambda s, c: seen.append(c), lambda: False)
        self.assertTrue(path.endswith(".glb") and os.path.exists(path))
        self.assertEqual(seen[-1], "Готово")


class Looks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_card_and_viewer(self):
        path = mesh3d.save(mesh3d.sample("узел"), os.path.join(tempfile.mkdtemp(), "a.glb"))
        card = shapecard.ShapeCard({"kind": "shape", "prompt": "узел", "state": "run"})
        self.assertEqual(card.state, "stopped")   # из прошлого запуска
        card.progress(.4, "Собираю")
        card.grab()
        card.finish(str(path))
        self.assertEqual(card.state, "done")
        card.grab()
        view = viewer3d.Viewer(mesh3d.load(path).centred(), "Узел", str(path))
        view.show()
        view.smooth()
        view.undo()
        view.toggle_wire()
        self.assertFalse(view.history)
        view.grab()
        view.close()


if __name__ == "__main__":
    unittest.main()


class Memport(unittest.TestCase):
    def test_parse(self):
        from lovi.llm import memport
        text = ("**Основное**\n- Меня зовут Влад\nИнтересы:\n1. Музыка\n"
                "Предпочтения: любит — кофе\nОкружение: брат Данияр\n")
        got = memport.parse(text)
        self.assertIn(("Основное", "Меня зовут Влад"), got)
        self.assertIn(("Интересы", "Музыка"), got)
        self.assertIn(("Предпочтения: любит", "кофе"), got)
        self.assertIn(("Окружение", "брат Данияр"), got)
        self.assertEqual(memport.parse("   \n"), [])


class Engine(unittest.TestCase):
    def test_command_and_flow(self):
        from unittest import mock
        from lovi.llm import triposg
        os.environ["LOVI_DATA"] = tempfile.mkdtemp()
        cmd = triposg.command("a.png", "b.glb")
        self.assertIn("scripts.inference_triposg", cmd)
        self.assertEqual(cmd[cmd.index("--output-path") + 1], "b.glb")
        made = []

        def fake_from_image(image, output, progress, cancelled, popen=None):
            progress(.5, "x")
            mesh3d.save(mesh3d.sample("ваза"), output)
            made.append(image)

        with mock.patch.object(triposg, "from_image", fake_from_image), \
                mock.patch.object(triposg, "install", lambda p, c: p(1.0, "ok")):
            seen = []
            plan = {"real": True, "install": True, "image": None,
                    "make_image": lambda progress, cancelled: "ref.png"}
            path = shape3d.generate("ваза", lambda s, c: seen.append(s), lambda: False, plan)
        self.assertEqual(made, ["ref.png"])
        self.assertTrue(os.path.exists(path))
        self.assertEqual(seen[-1], 1.0)
        self.assertTrue(all(0 <= s <= 1 for s in seen))

    def test_stream_progress(self):
        import io
        from lovi.llm import triposg

        class Fake:
            def __init__(self, *a, **k):
                self.stdout = io.StringIO("start\n 10%|#| 5/50 [00:01<00:09, 5.0it/s]\n"
                                          " 100%|#| 50/50 [00:09<00:00, 5.0it/s]\n")

            def wait(self):
                return 0

            def poll(self):
                return 0

        seen = []
        triposg.stream(["x"], lambda s, c: seen.append(s), lambda: False, .1, .9, "t", popen=Fake)
        self.assertAlmostEqual(seen[-1], .9, delta=.01)
        self.assertEqual(seen, sorted(seen))
