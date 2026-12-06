"""Шрифты программы: Onest для интерфейса, Unbounded для крупных надписей, Geologica для входа.

Лежат в lovi/fonts под именами «LOVI Text», «LOVI Display» и «LOVI Head», чтобы не путаться
с установленными в системе. Лицензия SIL OFL, тексты рядом."""
import os

from PySide6.QtGui import QFont, QFontDatabase

TEXT, DISPLAY, HEAD = "LOVI Text", "LOVI Display", "LOVI Head"
FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
_loaded = None


def load():
    """Регистрирует шрифты (нужен уже созданный QApplication); возвращает их семейства."""
    global _loaded
    if _loaded is None:
        _loaded = set()
        for name in sorted(os.listdir(FOLDER) if os.path.isdir(FOLDER) else []):
            if name.endswith(".ttf"):
                number = QFontDatabase.addApplicationFont(os.path.join(FOLDER, name))
                _loaded.update(QFontDatabase.applicationFontFamilies(number) if number >= 0 else [])
    return _loaded


def display(size, weight=QFont.ExtraBold):
    load()
    font = QFont()
    font.setFamilies([DISPLAY, TEXT])
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def head(size):
    """Заголовки и крупный ввод на экране входа."""
    load()
    font = QFont()
    font.setFamilies([HEAD, TEXT])
    font.setPixelSize(size)
    font.setWeight(QFont.ExtraBold)
    return font
