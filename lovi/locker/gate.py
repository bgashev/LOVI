"""Маленькое окно PIN без самой LOVI: сюда Windows приводит запуск запертой программы
(main.py --locker-gate) и двойной щелчок по .lovilock (--locker-open)."""
import base64
import contextlib
import os
import sys

from PySide6.QtCore import QFileInfo, QSize, Qt, QTimer
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QFileIconProvider, QLabel, QWidget

from .. import accent, store as app_store, typeface
from ..widgets import FAMILIES, T, THEMES, style
from . import guard, keeper, store
from .parts import Lock, PinCard, Sheet
from .vault import EXT, Refused, read_header


def associate():
    """Двойной щелчок по .lovilock открывает окно PIN. Только в сборке под Windows."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    import winreg
    classes = r"Software\Classes"
    with contextlib.suppress(OSError):
        for sub, value in ((EXT, "LOVI.Locked"), ("LOVI.Locked", "Запертое LOVI Locker"),
                           (r"LOVI.Locked\DefaultIcon", f"{sys.executable},0"),
                           (r"LOVI.Locked\shell\open\command", f'"{sys.executable}" --locker-open "%1"')):
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{classes}\\{sub}") as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, value)


class Window(QWidget):
    takes_keys = True

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("LOVI Locker")
        self.setFixedSize(372, 600)
        self.grabbed = None

    def mousePressEvent(self, event):
        self.grabbed = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.grabbed is not None:
            self.move(event.globalPosition().toPoint() - self.grabbed)

    def mouseReleaseEvent(self, _):
        self.grabbed = None


class Host:
    def __init__(self):
        self.settings = app_store.load_settings()


def dress(app):
    typeface.load()
    face = app.font()
    face.setFamilies(FAMILIES)
    face.setHintingPreference(QFont.PreferNoHinting)
    app.setFont(face)
    settings = app_store.load_settings()
    mode = settings.get("theme", "light")
    dark = app.styleHints().colorScheme() == Qt.ColorScheme.Dark if mode == "system" else mode == "dark"
    T.update(THEMES["dark" if dark else "light"])
    T.update(accent.palette(settings.get("hue"), not dark))
    app.setStyleSheet(style())


def card(window, title, words, check, done, face=None, icon=None):
    sheet = Sheet(window, 340, keep=False)
    sheet.dim = False
    PinCard(sheet, title, words, check, done, face=face, host=Host(), icon=icon)
    sheet.closed.connect(lambda: QTimer.singleShot(0, window.close))
    return sheet


def program(window, ident, command, folder, app):
    """Запуск запертой программы: PIN проверяет служба, потом запускаем той же строкой."""
    rule = next((r for r in guard.ask("list")["rules"] if r["id"] == ident), None)
    if rule is None:
        raise Refused("Этого замка уже нет: запусти программу ещё раз")
    picture = QLabel()
    picture.setPixmap(QFileIconProvider().icon(QFileInfo(rule["path"])).pixmap(QSize(56, 56)))
    vault = store.Vault()

    def opened(_):
        try:
            guard.launch(command, folder)
        except OSError:
            pass                # замок уже снят на минуту: программу можно запустить самому
        window.hide()
        app.quit()

    face = None
    if vault.keys.face:
        face = lambda: guard.ask("open", id=ident, token=vault.keys.face_token() or "")
    return card(window, rule["name"], "Заперто LOVI Locker", lambda pin: guard.ask("open", id=ident, pin=pin),
                opened, face=face, icon=picture)


def document(window, path, app):
    """Двойной щелчок по запертому файлу."""
    vault = store.Vault()
    ident = vault.adopt(path)
    record = vault.item(ident)
    if not vault.keys.ready or vault.foreign(ident):
        raise Refused(f"«{record['name']}» заперто другим сейфом: открой LOVI Studio → Locker и введи его код")

    def opened(private):
        window.hide()
        minutes = int(app_store.load_settings().get("locker_minutes", store.OPEN_MINUTES))
        try:
            where = vault.open(ident, private, minutes, tied=False)
        except (Refused, OSError) as error:
            keeper.notify(str(error))
        else:
            keeper.ensure(vault)
            from .page import reveal
            reveal(where)
        app.quit()

    face = vault.keys.open_face if vault.keys.face else None
    return card(window, record["name"], f"Открыть на время · {read_header(path)[0]['name']}",
                vault.keys.open_pin, opened, face=face)


def main(argv):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    dress(app)
    icon = os.path.join(os.path.dirname(sys.executable), "lovi.ico")
    if os.path.isfile(icon):
        app.setWindowIcon(QIcon(icon))
    window = Window()
    try:
        if argv[0] == "--locker-open":
            sheet = document(window, argv[1], app)
        else:
            command = base64.b64decode(argv[2]).decode("utf-8")
            folder = base64.b64decode(argv[3]).decode("utf-8") if len(argv) > 3 else ""
            sheet = program(window, argv[1], command, folder, app)
    except (Refused, OSError, ValueError, IndexError) as error:
        keeper.notify(str(error))
        return 1
    screen = app.primaryScreen().availableGeometry()
    window.move(screen.center() - window.rect().center())
    window.show()
    window.raise_()
    window.activateWindow()
    sheet.open()
    return app.exec()
