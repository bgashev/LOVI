"""Запуск программы с включённым «Оставлять после выхода»: настройки строятся раньше, чем Dock и виджеты (3.159 падала)."""
import os
import sys
import tempfile
import unittest

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"), TMPDIR=home,
                  QT_QPA_PLATFORM="offscreen", LOVI_ACCOUNT="0")
tempfile.tempdir = None

from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import alone, background, store, terms, ui, widgets
from lovi.widget import desk, shelf as deskshelf

widgets._still = True      # без анимаций: на экране-пустышке они иногда роняют тест


@unittest.skipIf(sys.platform == "darwin", "на Mac работы без окна пока нет")
class Start(unittest.TestCase):
    def test_window_opens_with_everything_kept(self):
        found = store.load_settings()
        found.update({"terms": terms.VERSION, background.KEY: list(background.PARTS), background.BOOT: True})
        store.save_settings(found)
        window = ui.Window()
        self.addCleanup(window.deleteLater)
        rows = window.alone_card.rows
        self.assertEqual([part for part in background.PARTS if rows[part].isChecked()], list(background.PARTS))
        for part in background.PARTS:
            alone.working(part, window)
        window.alone_card.sync()

    def test_desk_comes_one_by_one(self):
        state = deskshelf.load()
        state["on"], state["pet"]["on"] = True, True
        state["all"] = [deskshelf.new("clock", "S", None) | {"id": str(n), "screen": "", "x": n * 3, "y": 0} for n in range(3)]
        deskshelf.save(state)
        host = background.Host(store.load_settings(), background.PARTS, start=lambda ask: True)
        self.addCleanup(host.deleteLater)
        table = desk.Desk(host, gently=True)
        self.assertEqual((len(table.tiles), table.pet), (1, None))
        for _ in range(200):
            if table.pet is not None:
                break
            QTest.qWait(30)
        self.assertEqual((len(table.tiles), table.pet is not None), (3, True))
        table.shutdown()

        table = desk.Desk(host, gently=True)      # убрали сразу: ничего не всплывает вдогонку
        table.shutdown()
        QTest.qWait(1200)
        self.assertEqual((table.tiles, table.pet), ({}, None))


if __name__ == "__main__":
    unittest.main()
