"""Системная стрелка, пока Visor ведёт курсор: на её месте капля. Меняется только на Windows.

Замена живёт в самой Windows, а не в LOVI, поэтому стрелку возвращаем при любом уходе: капля спряталась, программу закрыли,
а после аварии — при следующем включении."""
import atexit
import ctypes
import sys

# стрелка, текст, ожидание, крестик, вверх, растяжки, перемещение, запрет, рука, запуск, справка
KINDS = (32512, 32513, 32514, 32515, 32516, 32642, 32643, 32644, 32645, 32646, 32648, 32649, 32650, 32651)
hidden = False


def windows():
    return sys.platform == "win32"


def api():
    user = ctypes.WinDLL("user32")
    user.CreateCursor.restype = ctypes.c_void_p
    user.CreateCursor.argtypes = [ctypes.c_void_p, *[ctypes.c_int] * 4, ctypes.c_char_p, ctypes.c_char_p]
    user.SetSystemCursor.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    user.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    return user


def hide():
    """Поставить вместо всех стрелок пустую."""
    global hidden
    if hidden or not windows():
        return
    user = api()
    for kind in KINDS:                                  # SetSystemCursor забирает курсор себе: каждому виду свой
        blank = user.CreateCursor(None, 0, 0, 32, 32, b"\xff" * 128, b"\x00" * 128)
        if blank:
            user.SetSystemCursor(blank, kind)
    hidden = True


def restore(force=False):
    """Вернуть стрелки человека. force — даже если мы их в этот запуск не прятали (прошлый упал)."""
    global hidden
    if (hidden or force) and windows():
        api().SystemParametersInfoW(0x0057, 0, None, 0)         # SPI_SETCURSORS: перечитать из настроек
        hidden = False


atexit.register(restore)
