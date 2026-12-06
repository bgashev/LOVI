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
