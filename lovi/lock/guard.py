"""Сторож замка: запирает окно при запуске, при уходе в трей, после простоя, сна и Win+L; открывает по экрану."""
import sys
import time

from PySide6.QtCore import QAbstractNativeEventFilter, QEvent, QObject, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QWidget

from .. import journal, quiet
from . import core

LOOK = 5000         # как часто проверяем простой, мс
ASLEEP = 45         # с: проверка опоздала настолько, значит компьютер спал
WTS_CHANGE, WTS_LOCKED = 0x02B1, 7


class SessionWatch(QAbstractNativeEventFilter):
    """Windows говорит окну, что человек нажал Win+L или сменил пользователя."""

    def __init__(self, locked):
        super().__init__()
        self.locked, self.hwnd = locked, 0

    def watch(self, hwnd):
        if hwnd == self.hwnd:       # Qt мог пересоздать окно: подписываемся на новое
            return
        import ctypes
        from ctypes import wintypes
        register = ctypes.WinDLL("wtsapi32").WTSRegisterSessionNotification
        register.argtypes = (wintypes.HWND, wintypes.DWORD)
        if register(hwnd, 0):
            self.hwnd = hwnd

    def nativeEventFilter(self, kind, message):
        if bytes(kind) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            from ctypes import wintypes
            one = wintypes.MSG.from_address(int(message))
            if one.message == WTS_CHANGE and one.wParam == WTS_LOCKED:
                QTimer.singleShot(0, self.locked)
        return False, 0


class Guard(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self.screen = None
        self.hidden = []                 # отдельные окна, спрятанные на время замка
        self.seen = time.time()          # часы идут и во сне: по разрыву видно, что компьютер спал
        self.session = None
        if sys.platform == "win32":
            self.session = SessionWatch(self.away)
            QApplication.instance().installNativeEventFilter(self.session)
            QTimer.singleShot(0, self, self._watch)
        self.idle = QTimer(self)
        self.idle.setInterval(LOOK)
        self.idle.timeout.connect(self._rested)
        self.idle.start()
        self.on_top = QTimer(self)
        self.on_top.setInterval(120)
        self.on_top.timeout.connect(self.restack)
        QShortcut(QKeySequence("Ctrl+L"), window, activated=self.lock)

    def locked(self):
        return self.screen is not None

    def lock(self):
        if self.screen is not None or not core.enabled():
            return
        window = self.window_
        self.hidden = [view for view in (*window.viewers.values(), *self._others()) if view.isVisible()]
        for view in self.hidden:
            view.hide()
        window.setAcceptDrops(False)
        section = getattr(window, "lock_prefs", None)
        if section is not None and getattr(section, "faceid", None) is not None:
            section.faceid.quit()           # запись лица и замок не делят камеру
        from .screen import LockScreen     # за ним камера и numpy: только когда замок и правда нужен
        self.screen = LockScreen(window)
        self.screen.opened.connect(self._opened)
        self.screen.reset.connect(self._reset)
        self.screen.open()
        self.restack()
        self.on_top.start()
        app = QApplication.instance()
        app.focusChanged.connect(self._focus)
        app.installEventFilter(self)

    def _others(self):
        """Свои окна вне главного: торрент, подтверждение выхода."""
        return [w for w in (getattr(self.window_, "leaving", None),) if w is not None]

    def _release(self):
        if self.screen is None:
            return
        app = QApplication.instance()
        app.focusChanged.disconnect(self._focus)
        app.removeEventFilter(self)
        self.on_top.stop()
        self.screen = None
        self.window_.setAcceptDrops(True)
        hidden, self.hidden = self.hidden, []
        for view in hidden:
            try:
                view.show()
            except RuntimeError:        # окно успели закрыть насовсем
                pass

    def _opened(self):
        self._release()
        window = self.window_
        if window.gate:
            window.gate.setFocus()
        elif window.sheet.opened:
            window.sheet.setFocus()
        elif window.state == "home":
            window.focus_main()

    def _reset(self):
        """PIN сбросили: открываем настройки замка, чтобы сразу задать новый."""
        self._opened()
        window = self.window_
        if not window.gate:
            window.skip_intro()
            window.open_settings()
            window.sheet.show_page(window.sheet.keys.index("Блокировка"))
            window.lock_prefs.refresh()
            window.lock_prefs.say("Замок снят. Задай новый PIN-код.")

    def hid(self):
        """Окно ушло в трей."""
        if core.option("tray") and core.enabled():
            self.lock()

    def _watch(self):
        if self.session is not None and core.enabled():
            try:
                self.session.watch(int(self.window_.winId()))
            except OSError:
                journal.note()

    def away(self):
        """Заблокировали компьютер или он поспал."""
        if core.enabled() and core.option("system"):
            self.lock()

    def _rested(self):
        now = time.time()
        slept, self.seen = now - self.seen > ASLEEP, now
        self._watch()
        if slept:
            self.away()
        minutes = core.option("idle") if self.screen is None and core.enabled() else 0
        if minutes and quiet.idle_seconds() >= minutes * 60 and not self._busy():
            self.lock()

    def _busy(self):
        """Смотрят фильм или идёт запись экрана: руки на месте не лежат, но человек тут."""
        window = self.window_
        if window.recording():
            return True
        page = window.tools.pages.get("viewplayer")
        return bool(page and page.isVisible() and getattr(page, "playing", lambda: False)())

    def restack(self):
        """Замок выше всего в окне, кроме заставки и кнопок самого окна."""
        screen, window = self.screen, self.window_
        if screen is None:
            return
        above = {window.intro, window.drops, window.update_line, *window.grips}
        order = [w for w in window.children() if isinstance(w, QWidget) and not w.isWindow() and not w.isHidden()]
        if screen not in order or all(w in above for w in order[order.index(screen) + 1:]):
            return
        screen.raise_()
        for widget in (window.update_line, window.intro, window.drops, *window.grips):
            if widget is not None:
                widget.raise_()

    def _inside(self, widget):
        screen = self.screen
        return widget is screen or (isinstance(widget, QWidget) and screen.isAncestorOf(widget))

    def _focus(self, _old, now):
        screen = self.screen
        if (screen is not None and isinstance(now, QWidget) and now.window() is self.window_
                and not self._inside(now) and now is not self.window_.intro):
            QTimer.singleShot(0, screen, lambda: (screen.panel or screen.pad).setFocus())

    def eventFilter(self, watched, event):
        # кто-то в окне поднял себя наверх (переключатель в шапке, подпись, остров): сразу накрываем обратно,
        # пока это не успели нарисовать, иначе оно мигает поверх замка
        if (event.type() == QEvent.ZOrderChange and isinstance(watched, QWidget) and watched is not self.screen
                and watched.parent() is self.window_):
            self.restack()
            return False
        if event.type() == QEvent.Shortcut and isinstance(watched, QShortcut):
            owner = watched.parent()
            if isinstance(owner, QWidget) and owner.window() is self.window_ and not self._inside(owner):
                return True
        return False
