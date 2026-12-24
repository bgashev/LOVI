"""Страница LOVI ID: имя правится на пропуске, строки ведут к шагам."""
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from lovi.account import page, session

app = QApplication.instance() or QApplication([])


class Account(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(session, "who", lambda: {"name": "Vlad", "email": "a@b.kz"})
        patch.start()
        self.addCleanup(patch.stop)
        self.page = page.AccountPage()
        self.page.show()
        self.addCleanup(self.page.close)

    def rows(self):
        return {row.text(): row for row in self.page.body.findChildren(page.Path)}

    def test_rename_on_the_card(self):
        said = []
        card = self.page.card
        card.named.disconnect()
        card.named.connect(said.append)
        card.rename()
        card.edit.setText("Neo")
        QTest.keyClick(card.edit, Qt.Key_Escape)
        self.assertEqual((said, card.name), ([], "Vlad"))
        card.rename()
        card.edit.setText("Neo")
        QTest.keyClick(card.edit, Qt.Key_Return)
        self.assertEqual((said, card.name), (["Neo"], "Neo"))
        self.assertTrue(card.edit.isHidden())

    def test_rows_lead_to_steps(self):
        self.rows()["Почта"].click()
        self.assertEqual(self.page.flow, "email")
        self.page.go("")
        self.rows()["Удалить аккаунт"].click()
        self.assertEqual(self.page.flow, "delete")
        self.assertIn("pass", self.page.fields)
        self.page.grab()


if __name__ == "__main__":
    unittest.main()
