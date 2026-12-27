"""Экран условий закрылся — переключатель «LOVI AI / Инструменты» на месте сразу, без захода в настройки."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from lovi import terms, ui

app = QApplication.instance() or QApplication([])


class SwitchAfterGate(unittest.TestCase):
    def setUp(self):
        self.window = ui.Window()
        self.addCleanup(self.window.deleteLater)
        self.window.show()
        self.window.open_start()
        self.window.skip_intro()

    def test_terms_accepted(self):
        window = self.window
        with mock.patch.object(terms, "accepted", return_value=False), \
                mock.patch.object(ui.account, "enforced", return_value=False):
            self.assertTrue(window.require_terms())
            self.assertTrue(window.switch.isHidden())
            with mock.patch.object(window, "set_option"), mock.patch.object(window, "gates_passed"):
                window.accept_terms()
        self.assertIsNone(window.gate)
        self.assertFalse(window.switch.isHidden())

    def test_failed_link(self):
        """Ссылка не открылась, а пока она грузилась, заглянули в настройки."""
        window = self.window
        window.state = "busy"
        window.raise_chrome()
        self.assertTrue(window.switch.isHidden())
        window.fail("не вышло")
        self.assertFalse(window.switch.isHidden())


if __name__ == "__main__":
    unittest.main()
