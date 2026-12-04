"""Горячие клавиши должны работать и на русской раскладке."""
from PySide6.QtCore import Qt

RUSSIAN = dict(zip("ЙЦУКЕНГШЩЗФЫВАПРОЛДЯЧСМИТЬ", "QWERTYUIOPASDFGHJKLZXCVBNM"))


def letter(event):
    """Латинская буква клавиши, какой бы язык ни был включён."""
    code = event.key()
    if code >= Qt.Key_Escape:  # служебные клавиши буквами не бывают
        return ""
    char = chr(code).upper() if code > 0 else ""
    return RUSSIAN.get(char, char)
