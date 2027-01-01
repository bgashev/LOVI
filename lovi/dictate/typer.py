"""Куда печатать и чем: место курсора ввода в чужом окне и сами нажатия."""
import ctypes
import sys

from PySide6.QtCore import QPoint
from PySide6.QtGui import QCursor, QGuiApplication

from ..touchpad import inject

_keys = []


def put(text):
    if not _keys:
        _keys.append(inject.system())
    _keys[0].text(text)


def caret(guess=True):
    """Где мигает курсор ввода в чужом окне (низ слева), иначе рядом с мышью; с guess=False — тогда None."""
    where = None
    if sys.platform == "win32":
        try:
            from ctypes import wintypes

            class Info(ctypes.Structure):
                _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD),
                            ("active", wintypes.HWND), ("focus", wintypes.HWND),
                            ("capture", wintypes.HWND), ("menu", wintypes.HWND),
                            ("move", wintypes.HWND), ("caret", wintypes.HWND),
                            ("rect", wintypes.RECT)]

            user = ctypes.windll.user32
            info = Info()
            info.size = ctypes.sizeof(info)
            thread = user.GetWindowThreadProcessId(user.GetForegroundWindow(), None)
            if user.GetGUIThreadInfo(thread, ctypes.byref(info)) and info.caret:
                point = wintypes.POINT(info.rect.left, info.rect.bottom)
                user.ClientToScreen(info.caret, ctypes.byref(point))
                scale = QGuiApplication.primaryScreen().devicePixelRatio() or 1.0
                where = QPoint(round(point.x / scale), round(point.y / scale))
        except (OSError, AttributeError):
            where = None
    if where is None or not where.x() and not where.y():
        where = QCursor.pos() + QPoint(14, 26) if guess else None
    return where
