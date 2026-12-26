"""«Открывать по умолчанию»: система не даёт программе назначить себя самой,
поэтому открываем нужное окно настроек и коротко объясняем, что нажать."""
import os
import sys

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from . import TITLES
from . import sheet


def ask(window):
    what = TITLES[window.kind]
    if sys.platform == "darwin":
        sheet.info(window, "Открывать по умолчанию",
                   f"Чтобы такие файлы всегда открывал LOVI {what}:\n\n"
                   "1. Выдели файл в Finder и нажми Cmd+I.\n"
                   "2. В разделе «Открывать в программе» выбери LOVI.\n"
                   "3. Нажми «Изменить все…».")
        return
    if sheet.confirm(window, "Открывать по умолчанию",
                     "Откроются настройки Windows «Приложения по умолчанию».\n\n"
                     "Найди нужное расширение (или программу LOVI) и выбери LOVI.\n"
                     "Сделать это за тебя Windows программам не разрешает.",
                     "Открыть настройки") and os.name == "nt":
        QDesktopServices.openUrl(QUrl("ms-settings:defaultapps?registeredAppUser=LOVI"))
