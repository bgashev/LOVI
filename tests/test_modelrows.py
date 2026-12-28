"""«AI Модели» строками: вопрос в самой строке, удаление стирает её, очередь скачивания."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOCALAPPDATA=home, LOVI_DATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi.prefs import modelrows, models
from lovi.toolwork import Cancelled


def spin(seconds, until=lambda: False):
    end = time.time() + seconds
    while time.time() < end and not until():
        app.processEvents()
        time.sleep(.004)


class Page(unittest.TestCase):
    def setUp(self):
        self.disk = {"a", "b"}
        self.slow = {}
        self.ai = [("qwen", "Qwen 3.5 · 4B", "Чат и ответы", 3 << 30)]
        self.dropped = []

        def net(key, size):
            def fetch(progress, cancelled):
                for n in range(20):
                    if cancelled():
                        raise Cancelled()
                    progress(n / 20)
                    time.sleep(self.slow.get(key, .005))
                self.disk.add(key)
            return dict(key=key, name=f"Инструмент {key}", role="роль", size=size, files=[key + ".onnx"], ready=lambda: key in self.disk, fetch=fetch, lose="Не заработает")
        self.nets = [net(k, s << 20) for k, s in (("a", 100), ("b", 40), ("c", 60), ("d", 900))]
        for patch in (mock.patch.object(models, "tools", lambda: self.nets), mock.patch.object(models, "local_models", lambda _: list(self.ai)),
                      mock.patch.object(modelrows, "reduced_motion", lambda: False)):
            patch.start()
            self.addCleanup(patch.stop)
        real = models.Path.unlink

        def gone(path, missing_ok=False):
            self.disk.discard(path.stem)
            return real(path, missing_ok=True)
        patch = mock.patch.object(models.Path, "unlink", gone)
        patch.start()
        self.addCleanup(patch.stop)
        self.live = None
        self.page = models.ModelsPage(lambda: "", None, self.forget, lambda: self.live)
        self.page.resize(620, 900)
        self.page.build()
        self.page.show()
        self.rows = self.page.rows
        self.rows.toggle("photo")                            # набор «Фото» закрыт, пока не нажали
        spin(.6)
        self.addCleanup(self.page.close)

    def forget(self, key):
        self.dropped.append(key)
        self.ai = [one for one in self.ai if one[0] != key]
        return ""

    def click(self, box):
        QTest.mouseMove(self.rows, box.center().toPoint())
        QTest.mouseClick(self.rows, Qt.LeftButton, pos=box.center().toPoint())

    def state(self, key):
        row = self.rows.find(key)
        return row and row.state

    def test_question_lives_in_the_row(self):
        row = self.rows.find("a")
        self.click(self.rows.round_(row))
        spin(.4)
        self.assertEqual(self.rows.ask, "a")
        self.rows.grab()
        self.click(self.rows.round_(row))                    # крестик: передумал
        self.assertEqual((self.rows.ask, self.state("a")), ("", "have"))
        self.click(self.rows.round_(row))
        QTest.mouseClick(self.rows, Qt.LeftButton, pos=QPoint(5, 5))
        self.assertEqual(self.rows.ask, "")                  # щелчок мимо тоже отменяет
        self.assertIn("a", self.disk)

    def test_erase_tool(self):
        before = self.page.total_size
        row = self.rows.find("a")
        self.click(self.rows.round_(row))
        spin(.3)
        self.click(self.rows.yes(row))
        spin(.5)
        self.assertEqual(self.state("a"), "erase")
        self.assertTrue(self.rows.dust)
        self.page.build()                                    # список перечитали посреди удаления
        self.assertEqual(self.state("a"), "erase")
        self.rows.grab()
        spin(3, lambda: self.state("a") == "no")
        self.assertEqual(self.state("a"), "no")
        self.assertNotIn("a", self.disk)
        self.assertLess(self.page.total_size, before)
        spin(2, lambda: not self.rows.timer.isActive())
        self.assertFalse(self.rows.timer.isActive())         # в покое не рисуем
        self.assertAlmostEqual(self.rows.shown, self.page.total_size, delta=1 << 20)

    def test_erase_ai_model_folds_the_row(self):
        tall = self.rows.height()
        self.rows.question("qwen")
        self.rows.confirm("qwen")
        spin(4, lambda: self.rows.find("qwen") is None)
        self.assertEqual(self.dropped, ["qwen"])
        self.assertIsNone(self.rows.find("qwen"))
        self.assertLess(self.rows.height(), tall)

    def test_busy_file_brings_the_row_back(self):
        self.page.remove_llm = lambda key: "LOVI AI занята"
        self.rows.question("qwen")
        self.rows.confirm("qwen")
        spin(3, lambda: self.page.problem)
        self.assertEqual((self.state("qwen"), self.page.problem), ("have", "LOVI AI занята"))
        self.rows.grab()

    def test_queue(self):
        self.slow["c"] = .03
        self.click(self.rows.round_(self.rows.find("c")))
        self.rows.press("d")
        self.assertEqual((self.state("c"), self.state("d")), ("load", "wait"))
        self.rows.press("d")                                 # вышел из очереди
        self.assertEqual(self.state("d"), "no")
        self.rows.press("d")
        self.assertEqual(self.state("d"), "wait")
        spin(5, lambda: self.state("d") == "have")
        self.assertEqual((self.state("c"), self.state("d")), ("have", "have"))
        self.assertEqual(self.rows.button("photo")[3], "")   # всё скачано: «Готово», нажимать нечего

    def test_stop_all(self):
        self.slow["c"] = .05
        self.click(self.rows.button("photo")[0])
        self.assertEqual((self.state("c"), self.state("d")), ("load", "wait"))
        spin(.2)
        self.click(self.rows.button("photo")[0])
        spin(2, lambda: not self.page.now)
        self.assertEqual((self.state("c"), self.state("d")), ("no", "no"))

    def test_chat_download_is_seen(self):
        stopped = []
        self.live = ("qwen9", "Qwen 3.5 · 9B", 6 << 30, .3, "Скачиваю", lambda: stopped.append(1))
        self.page.tick()
        self.assertEqual(self.state("qwen9"), "load")
        self.live = (*self.live[:3], .6, *self.live[4:])
        self.page.tick()
        self.assertAlmostEqual(self.rows.find("qwen9").share, .6)
        self.rows.press("qwen9")
        self.assertEqual(stopped, [1])

    def test_keyboard(self):
        self.rows.setFocus()
        for key in (Qt.Key_Down, Qt.Key_Down, Qt.Key_Down, Qt.Key_Down, Qt.Key_Delete):
            QTest.keyClick(self.rows, key)
        self.assertEqual(self.rows.ask, "a")
        QTest.keyClick(self.rows, Qt.Key_Escape)
        self.assertEqual(self.rows.ask, "")

    def test_sets_open_and_close(self):
        box = self.rows.box(self.rows.find("a"))
        self.rows.toggle("photo")
        spin(.6)
        self.assertNotEqual(self.rows.hit(box.center()), ("row", "a"))     # в закрытом наборе строк не нажать
        self.click(self.rows.button("photo")[0])                          # кнопка набора сама его раскрывает
        self.assertTrue(self.rows.opened["photo"])
        spin(5, lambda: self.state("d") == "have")
        self.rows.grab()

    def test_keep_ready_lives_in_the_ai_set(self):
        kept = {"on": False}
        page = models.ModelsPage(lambda: "", None, self.forget, None,
                                 (lambda: kept["on"], lambda: "подпись", lambda on: kept.update(on=on)))
        self.addCleanup(page.close)
        page.resize(620, 900)
        page.build()
        page.show()
        spin(.3)
        rows = page.rows
        QTest.mouseClick(rows, Qt.LeftButton, pos=rows.keep_box.center().toPoint())
        self.assertEqual((kept["on"], rows.keep), (True, (True, "подпись")))
        spin(.5)
        self.assertEqual(rows.knobs.at("keep", True), 1.0)
        rows.grab()


if __name__ == "__main__":
    unittest.main()
