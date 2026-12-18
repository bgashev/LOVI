"""Быстрые правки (пакет A): шрифт чата, карточки «В разработке», диктовка без анимаций,
метроном в среднем темпе, запуск из архива и двойной щелчок в LOVI Drop."""
import math
import os
import random
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from lovi.viewers import arc  # noqa: E402

try:
    from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
    from PySide6.QtGui import QMouseEvent  # noqa: E402
    from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402
    APP = QApplication.instance() or QApplication([])
except ImportError:   # без Qt проверяем только распаковку
    APP = None

needs_qt = unittest.skipIf(APP is None, "нет PySide6")


class UnpackAll(unittest.TestCase):
    def test_program_comes_with_its_folder(self):
        with tempfile.TemporaryDirectory() as root:
            box = os.path.join(root, "app.zip")
            with zipfile.ZipFile(box, "w") as out:
                out.writestr("Игра/game.exe", b"MZ")
                out.writestr("Игра/data/level.bin", b"1")
            where = os.path.join(root, "peek")
            os.makedirs(where)
            arc.unpack_all(box, where)
            self.assertTrue(os.path.isfile(os.path.join(where, "Игра", "game.exe")))
            self.assertTrue(os.path.isfile(os.path.join(where, "Игра", "data", "level.bin")))


@needs_qt
class ChatFont(unittest.TestCase):
    def test_only_round_face_left(self):
        from lovi.llm import chatlook
        self.assertEqual([key for key, _, _ in chatlook.FACES], ["round"])
        chatlook.load({"llm_font": "onest", "llm_zoom": 130})
        self.assertEqual((chatlook.face, chatlook.zoom), ("round", 130))
        chatlook.load({})


@needs_qt
class SoonCards(unittest.TestCase):
    def test_soon_card_does_not_click(self):
        from lovi.home import Row
        from lovi.toolbox import SOON
        self.assertEqual(set(SOON), {"editor", "viewpdf", "gridcraft", "notes"})   # LOVI Word готов
        holder = QWidget()
        pressed = []
        for soon in (True, False):
            card = Row("wordcraft", "LOVI Word", "В разработке", holder, soon=soon)
            card.resize(240, 64)
            card.clicked.connect(lambda _=False, s=soon: pressed.append(s))
            card.grab()
            spot = QPointF(30, 30)
            for kind, handler in ((QEvent.MouseButtonPress, card.mousePressEvent),
                                  (QEvent.MouseButtonRelease, card.mouseReleaseEvent)):
                handler(QMouseEvent(kind, spot, spot, Qt.LeftButton,
                                    Qt.LeftButton if kind == QEvent.MouseButtonPress else Qt.NoButton,
                                    Qt.NoModifier))
        self.assertEqual(pressed, [False])


@needs_qt
class Dictation(unittest.TestCase):
    def test_no_typing_animation_settings(self):
        from lovi.dictate import overlay, service
        self.assertNotIn("dictate_type", service.DEFAULTS)
        self.assertNotIn("dictate_speed", service.DEFAULTS)
        self.assertFalse(hasattr(overlay, "TYPES"))

    def test_rest_of_phrase_goes_in_one_piece(self):
        from lovi.dictate import service
        window = QWidget()
        window.settings = {}
        made = service.Service(window)
        put = []
        old = service.typer.put
        service.typer.put = put.append
        self.addCleanup(lambda: setattr(service.typer, "put", old))
        made.hotkey.modifiers_up = lambda: True
        screen = type("Screen", (), {"typing": lambda self: None, "leave": lambda self: None})()
        made.screen = screen
        made.overlay = lambda: screen
        made.type_out("один два три", True)
        self.assertEqual(put, ["один два три"])
        self.assertEqual(made.state, "idle")


@needs_qt
class SteadyMetronome(unittest.TestCase):
    def beats(self):
        random.seed(3)
        found, t = [], 1.0
        for i in range(160):
            t += .5 * (1 + .06 * math.sin(i / 7)) + random.uniform(-.02, .02)   # живой темп гуляет
            if i != 40:   # одна доля не нашлась
                found.append(t)
        return found

    def test_one_average_tempo(self):
        from lovi.analysis import pulse
        beats = self.beats()
        times, numbers = pulse.steady(beats, beats[::4], 4)
        gaps = [b - a for a, b in zip(times, times[1:])]
        self.assertLess(max(gaps) - min(gaps), .001)          # шаг один на весь трек
        self.assertAlmostEqual(pulse.tempo(times), 120, delta=3)
        self.assertEqual(numbers[:5], [1, 2, 3, 4, 1])
        self.assertGreaterEqual(times[0], beats[0] - .06)     # в тишине до музыки не щёлкает

    def test_fragment_keeps_its_own_tempo(self):
        from lovi.analysis import pulse
        times, _ = pulse.steady(self.beats(), (), 4, 30, 40)
        self.assertTrue(30 - .03 <= times[0] and times[-1] <= 40 + .03)
        self.assertEqual(pulse.number_at(times, list(range(1, len(times) + 1)), times[2] + .01), 3)


@needs_qt
class DropDoubleClick(unittest.TestCase):
    def test_double_click_opens_received_file(self):
        from lovi.bridgepage import BridgePage
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "photo.jpg")
            Path(path).write_bytes(b"x")
            holder = QWidget()
            page = BridgePage(holder)
            page.resize(900, 600)
            item = {"id": 1, "name": "photo.jpg", "path": path, "done": True, "failed": False,
                    "active": False}
            page.state, page.show_code = "got", False
            page.shape = {"received": [item], "shared": []}
            rows = page.rows(False)[0]
            self.assertTrue(rows)
            opened = []
            page.opened.connect(opened.append)
            self.assertIs(page.file_at(rows[0][1].center()), item)
            self.assertIsNone(page.file_at(QPointF(-5, -5)))
            spot = rows[0][1].center()
            page.mouseDoubleClickEvent(QMouseEvent(QEvent.MouseButtonDblClick, spot, spot, Qt.LeftButton,
                                                   Qt.LeftButton, Qt.NoModifier))
            self.assertEqual(opened, [path])


if __name__ == "__main__":
    unittest.main()
