"""Без LOVI: после полного выхода остаётся маленький процесс только с выбранным.

Главная программа на выходе запускает саму себя с --light и закрывается. Там нет окна LOVI, инструментов,
моделей и загрузчиков: только Dock, виджеты, персонаж и HotKey, что выбрал человек. Открывают LOVI —
она просит лёгкий процесс уйти (takeover), ждёт и поднимает всё у себя. Двух доков разом не бывает:
тот, кто строит док, сперва убеждается, что другой ушёл.

В настройках: alone — что оставить (список из PARTS), alone_boot — вместе с системой запускать
только это, а не всю LOVI. Пока alone пуст, всё работает как раньше."""
import getpass
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QDir, QLockFile, QObject, QTimer
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget

from . import menusigns, roles, store
from .widgets import T, round_menu

PARTS = ("dock", "widgets", "pet", "hotkey")
NAMES = ("Dock", "Виджеты", "Персонаж", "HotKey")
if sys.platform == "darwin":          # у Mac свой Dock: нашего там нет нигде
    PARTS, NAMES = PARTS[1:], NAMES[1:]
KEY, BOOT = "alone", "alone_boot"
TIMER = "alone_timer"
# что лёгкий процесс мог записать, когда главная уже прочитала настройки
SHARED = ("dock_taskbar", "layout_count", "layout_white", "layout_apps", TIMER)
ASKED = "--from-light"
WAIT = 60.0          # сколько лёгкий процесс ждёт, пока главная программа закроется


def supported():
    """На Mac пока нет: там второй процесс той же программы мешает открыть LOVI значком."""
    return sys.platform != "darwin"


# --- кто жив -----------------------------------------------------------------
def server_name():
    """То же имя, что у clip.server_name: сам clip тянет за собой загрузчик, он здесь ни к чему."""
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return f"lovi-{user}"


def light_name():
    return server_name() + "-light"


def lock_for(name):
    lock = QLockFile(str(Path(QDir.tempPath()) / f"{name}.lock"))
    lock.setStaleLockTime(0)
    return lock


def take(lock, seconds=2.0):
    """Взять замок. На Windows файл, который сторож в этот миг удаляет, даёт отказ сразу, без ожидания: пробуем снова."""
    end = time.monotonic() + seconds
    while not lock.tryLock(100):
        if time.monotonic() > end:
            return False
        time.sleep(.03)
    return True


def held(name):
    lock = lock_for(name)
    if lock.tryLock(0):
        lock.unlock()
        return False
    return True


def anyone():
    """Жива ли хоть одна копия LOVI, главная или лёгкая: сторожу панели задач."""
    return held(light_name()) or held(server_name())


# --- что оставить ------------------------------------------------------------
def picked(settings):
    kept = settings.get(KEY)
    return [part for part in PARTS if isinstance(kept, list) and part in kept]


def alive(settings):
    """Из выбранного то, чему есть что делать: выключенный док или пустой стол процесс не держат."""
    found = []
    for part in picked(settings):
        if part == "dock":
            from .dock import shelf
            on = shelf.load()["on"]
        elif part in ("widgets", "pet"):
            from .widget import shelf as desk
            state = desk.load()
            on = state["pet"]["on"] if part == "pet" else state["on"] and bool(state["all"])
        else:
            from .hotkey import service
            on = service.needed(settings)
        if on:
            found.append(part)
    return found


def allowed(settings):
    """Условия приняты и, где вход обязателен, человек вошёл: без этого ничего в фоне не остаётся."""
    from . import account, terms
    if not terms.accepted(settings):
        return False
    if account.enforced():
        from .account import session
        return session.signed_in()
    return True


def wanted(settings):
    return alive(settings) if supported() and allowed(settings) else []


def boot_args(settings):
    """С чем запускаться вместе с системой."""
    return ("--light", "--boot") if supported() and settings.get(BOOT) and picked(settings) else ("--tray",)


# --- запуск ------------------------------------------------------------------
def command(light, *args):
    """Лёгкий процесс — со своим именем в диспетчере задач, главная — всегда LOVI.exe."""
    if light:
        return roles.command("light", "--light", *args)
    frozen = getattr(sys, "frozen", False)
    program = sys.executable
    if frozen and sys.platform == "win32":
        main = os.path.join(os.path.dirname(sys.executable), "LOVI.exe")
        program = main if os.path.isfile(main) else program
    if frozen:
        return [program, *args]
    return [program, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py"), *args]


def spawn(light, *args):
    env = {k: v for k, v in os.environ.items() if k != "QT_SCALE_FACTOR"}
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    try:
        subprocess.Popen(command(light, *args), env=env, close_fds=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x00000008 if os.name == "nt" else 0, start_new_session=os.name != "nt")
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def leave(window):
    """Главная программа выходит по-настоящему: что остаётся жить без неё. Заодно запускает лёгкий процесс."""
    if getattr(window, "no_light", False):          # обновление или перезапуск: ничего не оставляем
        return []
    try:
        parts = wanted(window.settings)
    except Exception:
        return []
    return parts if parts and spawn(True) else []


# --- забрать всё назад -------------------------------------------------------
def tell(word):
    socket = QLocalSocket()
    socket.connectToServer(light_name())
    if not socket.waitForConnected(300):
        return False
    socket.write(word)
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    if socket.state() != QLocalSocket.UnconnectedState:
        socket.waitForDisconnected(1000)
    return True


def retire(word=b"bye", timeout=8.0):
    """Попросить лёгкий процесс уйти и дождаться. b"bye" — всё переезжает, b"stop" — вернуть всё как было.

    True, если он был. Завис — снимаем: это наш же процесс."""
    name = light_name()
    if not held(name):
        return False
    sent, until = False, time.monotonic() + timeout
    while held(name) and time.monotonic() < until:
        sent = sent or tell(word)          # только что запущенный ещё может не слушать
        time.sleep(.05)
    if held(name):
        info = lock_for(name).getLockInfo()     # (pid, компьютер, программа); в старых Qt впереди ещё «получилось»
        pid = next((v for v in info if type(v) is int and v > 0), 0)
        if pid and pid != os.getpid():
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
    return True


def takeover(host):
    """Зовёт главное окно перед тем, как строить Dock, виджеты или HotKey."""
    if not getattr(host, "takes_over", False) or not retire():
        return False
    disk = store.load_settings()
    for name in SHARED:
        if name in disk:
            host.settings[name] = disk[name]
        else:
            host.settings.pop(name, None)
    resume_timer(host)
    return True


def keep_timer(settings):
    """Идущий отбой или «Не спать» из лёгкого процесса: записать, чтобы главная продолжила."""
    from .timer import engine
    clock = engine._shared
    kept = {}
    if clock is not None and clock.running and not clock.waiting:
        kept.update(act=clock.act, left=clock.left())
    if clock is not None and clock.awake:
        kept.update(awake=clock.awake_left() if clock.awake_minutes else 0)
    if kept:
        settings[TIMER] = {**kept, "at": time.time()}


def resume_timer(host):
    kept = host.settings.pop(TIMER, None)
    if not isinstance(kept, dict):
        return
    store.save_settings(host.settings)
    from .timer import engine
    clock, gone = engine.shared(host), max(0.0, time.time() - kept.get("at", 0))
    if kept.get("left", 0) - gone > 0:
        was = clock.minutes
        clock.set_minutes((kept["left"] - gone) / 60)
        clock.start(kept.get("act"), "in")
        clock.minutes = was
    if "awake" in kept and (not kept["awake"] or kept["awake"] - gone > 0):
        was = clock.awake_minutes
        clock.set_awake(True, (kept["awake"] - gone) / 60 if kept["awake"] else 0)
        clock.awake_minutes = was


# --- просьбы из лёгкого процесса ---------------------------------------------
def asked(argv):
    """Что попросил лёгкий процесс, открывая LOVI: словарь или None, если запуск обычный."""
    if ASKED not in argv:
        return None
    try:
        found = json.loads(argv[argv.index(ASKED) + 1])
    except (ValueError, IndexError):
        return {}
    return found if isinstance(found, dict) else {}


def apply(window, ask):
    """Выполнить просьбу в только что открытой программе."""
    if window.gate:                       # сначала условия или вход
        return
    window.skip_intro()
    window.wake()
    if ask.get("target"):
        window.open_target(ask["target"])
    if ask.get("tool"):
        window.tools.open(ask["tool"])
        page = window.tools.page
        if ask.get("section") and hasattr(page, "go"):
            page.go(ask["section"])
    if ask.get("paths"):
        window.tools.send(ask["paths"], ask.get("where", ""))
    if ask.get("phone"):
        window.to_phone(ask["phone"])
    if ask.get("chat"):
        page = window.tools.open_chat()
        if ask.get("wish"):
            page.wish(ask["wish"])
    if "pet" in ask or ask.get("widget"):
        from .widget import desk
        table = desk.shared(window)
        if "pet" in ask:
            table.pet_open(ask["pet"])
        else:
            one = next((o for o in table.state["all"] if o["id"] == ask["widget"]), None)
            if one is not None:
                table.wanted = one
                table.open_tool()


class Page:
    """Открытая страница, которой здесь нет: запоминаем, на какой раздел просили перейти."""
    key = None

    def __init__(self, host):
        self.host = host

    def go(self, section):
        self.host.ask(section=section)

    def wish(self, words):
        self.host.ask(wish=words)


class Gate:
    """Вместо инструментов: любая просьба открывает всю LOVI."""

    def __init__(self, host):
        self.host, self.page, self.pages = host, None, {}

    def open(self, key, *_):
        self.page = Page(self.host)
        self.host.ask(tool=key)

    def send(self, paths, where):
        self.host.ask(paths=[str(path) for path in paths], where=where)

    def open_chat(self, *_):
        self.host.ask(chat=True)
        return Page(self.host)


class Host(QWidget):
    """То, что Dock, виджеты и HotKey знают о главном окне. Само не показывается."""
    light = True
    section = state = None

    def __init__(self, settings, parts, start=None):
        super().__init__()
        self.settings, self.parts = settings, set(parts)
        self.dock = self.desk = self.hotkey = self.devices = self.after = self.wish = self.tray = None
        self.tools, self.request = Gate(self), {}
        self.start = start or (lambda ask: spawn(False, ASKED, json.dumps(ask, ensure_ascii=False)))
        self.send_later = QTimer(self)           # wake() и open() приходят по очереди — отправляем вместе
        self.send_later.setSingleShot(True)
        self.send_later.timeout.connect(self.open_full)

    def ask(self, **what):
        self.request.update(what)
        self.send_later.start(0)

    def open_full(self):
        ask, self.request = self.request, {}
        if not self.start(ask):
            self.notice("LOVI не открылась. Запусти её из меню «Пуск»")

    def wake(self):
        self.ask()

    def open_target(self, key):
        self.ask(target=key)

    def to_phone(self, files=()):
        self.ask(phone=[str(path) for path in files])

    def hand_pet(self, edit=""):
        self.ask(pet=edit)

    def hand_widget(self, ident):
        self.ask(widget=ident)

    def set_option(self, name, value):
        self.settings[name] = value
        store.save_settings(self.settings)

    def notice(self, words):
        if self.tray is not None:
            self.tray.showMessage("LOVI", words, self.tray.icon(), 4000)

    def light_confirm(self, title, words, yes, act):
        box = QMessageBox(QMessageBox.Question, title, words)
        do = box.addButton(yes, QMessageBox.AcceptRole)
        box.addButton("Отмена", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is do:
            act()


# --- сам лёгкий процесс ------------------------------------------------------
class Life(QObject):
    """Ждёт, пока главная программа закроется, поднимает выбранное и уходит, когда просят или нечего делать."""

    def __init__(self, lock, boot=False, done=None):
        super().__init__()
        self.lock, self.boot, self.host, self.leaving = lock, boot, None, False
        self.done = done or QApplication.instance().quit
        self.after = None          # (установщик, как вернуться): запустить после выхода
        QLocalServer.removeServer(light_name())
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self.greet)
        self.server.listen(light_name())
        self.until = time.monotonic() + WAIT
        self.wait = QTimer(self)
        self.wait.setInterval(40)
        self.wait.timeout.connect(self.look)
        self.wait.start()
        self.watch = QTimer(self)
        self.watch.setInterval(3000)
        self.watch.timeout.connect(self.check)

    def greet(self):
        while socket := self.server.nextPendingConnection():
            heard = bytearray()

            def read(socket=socket, heard=heard):
                heard.extend(bytes(socket.readAll()))

            def done(socket=socket, heard=heard, read=read):
                read()
                socket.deleteLater()
                self.hear(bytes(heard))

            socket.readyRead.connect(read)
            socket.disconnected.connect(done)
            if socket.state() == QLocalSocket.UnconnectedState:
                done()

    def hear(self, word):
        if word == b"bye":
            self.leave(handover=True)
        elif word == b"stop":
            self.leave(handover=False)

    def look(self):
        if held(server_name()):
            if time.monotonic() > self.until:
                self.leave(handover=False)
            return
        self.wait.stop()
        try:
            self.begin()
        except Exception:
            sys.excepthook(*sys.exc_info())
            self.leave(handover=False)

    def begin(self):
        settings = store.load_settings()          # главная дописала их на выходе
        store.share_settings(settings)
        parts = wanted(settings)
        if "dock" not in parts:
            unhide(settings)
        if not parts:
            if self.boot:
                spawn(False, "--tray")
            return self.leave(handover=False)
        self.host = Host(settings, parts)
        dress(settings)
        if "dock" in parts:
            from .dock import service as dock
            dock.wake(self.host)
        if "widgets" in parts or "pet" in parts:
            from .widget import desk
            table = lambda: desk.wake(self.host, gently=True)
            QTimer.singleShot(800, self.host, table) if "dock" in parts else table()       # после Dock, не вместе
        if "hotkey" in parts:
            from .hotkey import service as hotkey
            hotkey.wake(self.host)
        self.icon()
        self.watch.start()
        from . import appupdate
        if appupdate.enabled():
            from . import quiet
            self.quiet = quiet.Light(self)

    def icon(self):
        from . import trayicon
        tray = self.host.tray = QSystemTrayIcon(trayicon.make(self.host.settings.get("tray_icon")), self.host)
        tray.setToolTip("LOVI работает в фоне")
        menu = self.host.menu = self.tray_menu()
        tray.setContextMenu(menu)
        tray.activated.connect(lambda why: why == QSystemTrayIcon.Trigger and self.host.wake())
        tray.show()

    def tray_menu(self):
        """Меню у часов: скруглённое, со значками. Оставленное горит цветом программы и подписано «вкл»."""
        menu = round_menu(QMenu())
        menu.addAction("Открыть LOVI", self.host.wake).setData("lens:window")
        menu.addSeparator()
        for part, name in zip(PARTS, NAMES):
            one = menu.addAction(name)
            one.setData("part:" + part)
            one.triggered.connect(lambda _=False, part=part: self.keep_part(part, part not in picked(self.host.settings)))
        menu.addSeparator()
        menu.addAction("Закрыть всё", lambda: self.leave(handover=False)).setData("exit")
        menu.aboutToShow.connect(lambda: self.paint_menu(menu))     # тема и цвет могли смениться
        self.paint_menu(menu)
        return menu

    def paint_menu(self, menu):
        ratio = menu.devicePixelRatioF()
        menu.setStyleSheet("QMenu::item { padding: 8px 26px 8px 12px; } QMenu::icon { padding-left: 12px; }")
        kept = picked(self.host.settings)
        for action in menu.actions():
            sign = action.data()
            if not sign:
                continue
            on = sign.startswith("part:") and sign[5:] in kept
            if sign.startswith("part:"):
                action.setText(NAMES[PARTS.index(sign[5:])] + ("  ·  вкл" if on else ""))
            action.setIcon(menusigns.sign(sign, ratio, T["ac"] if on else None))

    def keep_part(self, part, on):
        """Из меню у часов: оставить или убрать одно из четырёх прямо сейчас."""
        host = self.host
        now = [p for p in picked(host.settings) if p != part] + ([part] if on else [])
        host.set_option(KEY, [p for p in PARTS if p in now])
        host.parts = set(now)
        if part == "dock":
            if on:
                from .dock import service as dock
                dock.wake(host)
            elif host.dock is not None:
                host.dock.shutdown()
                host.dock = None
        elif part == "hotkey":
            if on:
                from .hotkey import service as hotkey
                hotkey.wake(host)
            elif host.hotkey is not None:
                host.hotkey.shutdown()
                host.hotkey = None
        else:                               # виджеты и персонаж живут на одном столе
            if host.desk is not None:
                host.desk.shutdown()
                host.desk = None
            if host.parts & {"widgets", "pet"}:
                from .widget import desk
                desk.wake(host)
        self.check()

    def check(self):
        """Человек убрал док, спрятал персонажа — держать процесс больше незачем."""
        hotkey = self.host.hotkey
        if not alive(self.host.settings) and not (hotkey is not None and hotkey.running):
            self.leave(handover=False)

    def leave(self, handover):
        if self.leaving:
            return
        self.leaving = True
        self.wait.stop()
        self.watch.stop()
        host = self.host
        if host is not None:
            keep_timer(host.settings) if handover else None
            if host.dock is not None:
                host.dock.handover() if handover else host.dock.shutdown()
            if host.desk is not None:
                host.desk.shutdown()
            if host.hotkey is not None:
                host.hotkey.hand_over() if handover else host.hotkey.shutdown()
            from .timer import engine
            if engine._shared is not None:
                engine._shared.shutdown()
            if host.tray is not None:
                host.tray.hide()
            store.save_settings(host.settings)
        self.server.close()
        self.lock.unlock()                        # с этого момента главная может всё поднимать
        self.finish()

    def finish(self):
        """Начатый сценарий доделываем и только потом выходим."""
        hotkey = self.host.hotkey if self.host is not None else None
        if hotkey is not None and hotkey.running:
            return QTimer.singleShot(500, self.finish)
        self.done()


def unhide(settings):
    """Панель задач осталась спрятанной, а дока тут не будет: вернуть."""
    if settings.get("dock_taskbar") is None:
        return
    from .dock import keeper
    if keeper.WINDOWS:
        keeper.show(True, int(settings.get("dock_taskbar") or 0))
    settings.pop("dock_taskbar")
    store.save_settings(settings)


def dress(settings):
    """Тема и цвет программы: без них док и виджеты нарисуются светлыми и синими."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication

    from . import accent
    from .widgets import T, THEMES, style

    def paint():
        mode = settings.get("theme", "light")
        dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark if mode == "system" else mode == "dark"
        T.update(THEMES["dark" if dark else "light"])
        T.update(accent.palette(settings.get("hue"), not dark))
        QApplication.instance().setStyleSheet(style())

    paint()
    QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _: paint())


def main(argv=None):
    """LOVI --light [--boot]."""
    argv = sys.argv if argv is None else argv
    boot = "--boot" in argv
    if not wanted(store.load_settings()):
        if boot:                        # оставлять нечего: запускаемся как обычно
            spawn(False, "--tray")
        return 0
    lock = lock_for(light_name())
    if not take(lock):                # не с одной попытки: сторож и главная на миг берут замок, проверяя, жив ли кто
        return 0
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtGui import QFont

    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("bgashev.lovi")
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)   # свои виджеты рисует встроенный браузер
    app = QApplication(argv[:1])
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    from . import tips, typeface
    from .widgets import FAMILIES
    tips.install(app)
    typeface.load()
    face = QFont(app.font())
    face.setFamilies(FAMILIES)
    if sys.platform == "win32":
        face.setPointSize(10)
    app.setFont(face)
    life = Life(lock, boot)
    app.commitDataRequest.connect(lambda _: life.leave(handover=False))   # компьютер выключают: вернуть панель задач
    code = app.exec()
    if life.after:
        from . import appupdate
        lock.unlock()
        appupdate.install(*life.after)
    return code
