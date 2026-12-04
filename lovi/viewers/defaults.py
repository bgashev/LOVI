"""«Открывать по умолчанию»: система не даёт программе назначить себя самой,
поэтому открываем нужное окно настроек и коротко объясняем, что нажать."""
import os
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from . import TITLES


def ask(window):
    box = QMessageBox(window)
    box.setWindowTitle("Открывать по умолчанию")
    what = TITLES[window.kind]
    if sys.platform == "darwin":
        box.setText(f"Чтобы такие файлы всегда открывал LOVI {what}:\n\n"
                    "1. Выдели файл в Finder и нажми Cmd+I.\n"
                    "2. В разделе «Открывать в программе» выбери LOVI.\n"
                    "3. Нажми «Изменить все…».")
        box.addButton("Понятно", QMessageBox.AcceptRole)
        box.exec()
        return
    box.setText(f"Откроются настройки Windows «Приложения по умолчанию».\n\n"
                f"Найди нужное расширение (или программу LOVI) и выбери LOVI.\n"
                "Сделать это за тебя Windows программам не разрешает.")
    go = box.addButton("Открыть настройки", QMessageBox.AcceptRole)
    box.addButton("Отмена", QMessageBox.RejectRole)
    box.exec()
    if box.clickedButton() is go and os.name == "nt":
        QDesktopServices.openUrl(QUrl("ms-settings:defaultapps?registeredAppUser=LOVI"))
