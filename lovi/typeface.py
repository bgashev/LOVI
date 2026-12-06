"""Шрифты программы: Onest для интерфейса, Geologica для крупных надписей, Unbounded только для логотипа.

Лежат в lovi/fonts под именами «LOVI Text», «LOVI Head» и «LOVI Display», чтобы не путаться
с установленными в системе. Лицензия SIL OFL, тексты рядом."""
import os

from PySide6.QtGui import QFont, QFontDatabase

TEXT, DISPLAY, LOGO = "LOVI Text", "LOVI Head", "LOVI Display"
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


def _large(family, size, weight):
    load()
    font = QFont()
    font.setFamilies([family, TEXT])
    font.setPixelSize(size)
    font.setWeight(weight)
    return font


def display(size, weight=QFont.ExtraBold):
    """Заголовки и крупные надписи."""
    return _large(DISPLAY, size, weight)


def logo(size, weight=QFont.Black):
    """Только для слова «LOVI» в логотипе: его вид не меняется."""
    return _large(LOGO, size, weight)
