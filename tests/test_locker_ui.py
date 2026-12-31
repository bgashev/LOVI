"""Экран Locker: путь человека целиком в настоящем окне. Всё — во временных папках."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
from PySide6.QtWidgets import QApplication, QCheckBox

app = QApplication.instance() or QApplication([])

from lovi import typeface, ui  # noqa: E402
from lovi.locker import flows, keeper, keys as keymod, parts, store  # noqa: E402
from lovi.locker import page as locker_page  # noqa: E402

typeface.load()
SHOTS = os.environ.get("LOVI_SHOTS")


def wait(done, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        if done():
            return True
        time.sleep(.01)
    return False


def rest(seconds=.6):
    wait(lambda: False, seconds)


class Screen(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        patched = mock.patch.dict(os.environ, {"LOVI_DATA": os.path.join(self.root, "data"), "HOME": home, "USERPROFILE": home})
        patched.start()
        self.addCleanup(patched.stop)
        # временная папка на Windows лежит в LOCALAPPDATA, а системные места Locker не запирает
        for name in ("APPDATA", "LOCALAPPDATA"):
            os.environ.pop(name, None)
        for patch in (mock.patch.object(keeper, "spawn", lambda: True), mock.patch.object(locker_page, "reveal", lambda _: None),
                      mock.patch.object(keeper, "hold_alive", lambda _: None)):
            patch.start()
            self.addCleanup(patch.stop)
        if sys.platform == "darwin":        # на сборке нет открытой связки ключей
            for name in ("protect", "unprotect"):
                patch = mock.patch.object(keymod, name, lambda data: data)
                patch.start()
                self.addCleanup(patch.stop)
        self.window = ui.Window()
        self.window.resize(1040, 700)
        self.window.show()
        self.addCleanup(self.window.close)
        self.window.tools.open("locker")
        self.page = self.window.tools.page
        self.work = os.path.join(self.root, "work", "Отпуск 2026")
        os.makedirs(self.work)
        with open(os.path.join(self.work, "фото.txt"), "w", encoding="utf-8") as out:
            out.write("secret" * 100)
        rest()

    def expect(self, done, seconds=30):
        if not wait(done, seconds):
            sheet = self.sheet()
            words = [w.text() for w in sheet.findChildren(parts.QLabel)] if sheet else []
            self.fail(f"не дождался: слова «{self.page.message}», дела {self.page.working}, "
                      f"карточка {words}, записи {self.page.vault.items()}")

    def shot(self, name):
        if SHOTS:
            os.makedirs(SHOTS, exist_ok=True)
            rest(.7)
            self.window.grab().save(os.path.join(SHOTS, f"{name}.png"))

    def sheet(self):
        found = [s for s in self.page.findChildren(parts.Sheet) if not s.isHidden()]
        return found[-1] if found else None

    def click(self, words):
        sheet = self.sheet()
        for item in sheet.findChildren(parts.QWidget):
            if getattr(item, "text", None) and callable(item.text) and item.text() == words and item.isEnabled():
                item.click()
                rest(.2)
                return
        self.fail(f"нет кнопки «{words}»")

    def type_pin(self, digits, confirm=True):
        pad = self.sheet().findChild(parts.PinPad)
        for digit in digits:
            pad.press(digit)
        if confirm:
            pad.press("enter")
        rest(.2)

    def test_whole_way(self):
        self.shot("1-empty")
        self.page.add([self.work])                      # первый раз: сначала PIN и код
        rest()
        self.shot("2-pin")
        self.type_pin("2580")
        self.type_pin("2580")
        self.expect(lambda: self.sheet() is not None and self.sheet().findChild(QCheckBox) is not None)
        self.assertFalse(self.page.vault.keys.ready)    # пока код не сохранён, ничего не записано
        self.shot("3-code")
        self.sheet().findChild(QCheckBox).setChecked(True)
        self.click("Готово")
        self.expect(lambda: self.sheet() is not None)
        self.shot("4-confirm")
        self.assertTrue(os.path.isdir(self.work))       # без «Запереть» не трогаем
        self.click("Запереть")
        self.expect(lambda: not os.path.exists(self.work) and not self.page.working)
        self.assertTrue(os.path.isfile(self.work + ".lovilock"))
        self.expect(lambda: self.sheet() is not None)
        self.shot("4b-locked-card")
        self.click("Понятно")
        (ident,) = self.page.vault.items()
        self.shot("5-locked")
        self.page.press(ident)
        rest()
        self.shot("6-open-ask")
        self.type_pin("1111")
        self.assertFalse(os.path.exists(self.work))
        rest(1.5)
        self.type_pin("2580")
        self.expect(lambda: os.path.isdir(self.work) and not self.page.working)
        rest(1.2)
        self.shot("7-opened")
        self.page.press(ident)
        self.expect(lambda: not os.path.exists(self.work) and not self.page.working)
        self.page.unlock_for_good(ident)
        rest()
        self.type_pin("2580")
        self.expect(lambda: os.path.isdir(self.work) and not self.page.working and not self.page.vault.items())
        self.assertFalse(os.path.exists(self.work + ".lovilock"))
        with open(os.path.join(self.work, "фото.txt"), encoding="utf-8") as back:
            self.assertEqual(back.read(), "secret" * 100)

    def test_tabs_settings_and_forgotten_pin(self):
        keys = self.page.vault.keys
        code, _private = keys.create("2580")
        self.page.reload()
        flows.settings(self.page)
        rest()
        self.shot("8-settings")
        self.sheet().close_()
        rest(.2)
        self.page.tab.select("apps")
        rest()
        self.assertIsNotNone(self.page.shown_empty())
        self.shot("9-apps")
        got = []
        flows.forgot(self.page, got.append)
        rest()
        fields = self.sheet().findChildren(flows.QLineEdit)
        fields[0].setText(code.lower())
        fields[1].setText("135790")
        self.click("Открыть")
        self.assertTrue(got)
        self.assertTrue(keys.open_pin("135790"))

    def test_program_picker(self):
        programs = [(sys.executable, "Claude"), (os.path.join(self.root, "нет такой.exe"), "Twinkle Tray")]
        with mock.patch.object(locker_page.windows, "programs", lambda: programs):
            self.page.vault.keys.create("2580")
            self.page.pick_app()
            rest()
            self.shot("11-pick")
            names = [w.text() for w in self.sheet().card.findChildren(parts.Option)]
            self.assertEqual(names, ["Claude", "Twinkle Tray", "Выбрать другой файл .exe"])
            self.sheet().close_()

    def test_face_ring_fits_the_card(self):
        with mock.patch.object(parts.lovi_lock, "face_allowed", lambda: True), \
                mock.patch.object(parts.FaceRing, "start", lambda _: None):
            card = flows.ask_pin(self.page, "Открыть", "Test", lambda _: True, lambda _: None, face=lambda: True)
            rest()
            card.look()
            rest()
            self.shot("10-face")
            sheet = self.sheet()
            ring = card.ring.geometry()
            self.assertLessEqual(ring.bottom(), sheet.card.height())
            for item in sheet.card.findChildren(parts.QWidget):
                if item.isVisible() and getattr(item, "text", None) and callable(item.text) and item.text() == "Отмена":
                    self.assertGreater(item.geometry().top(), ring.bottom())
            sheet.close_()


if __name__ == "__main__":
    unittest.main()
