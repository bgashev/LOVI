"""Ссылка из буфера: слежение за буфером, значок в трее и окно-«капля» с предложением скачать."""
import getpass
import os
import plistlib
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import (QDir, QEasingCurve, QEvent, QLockFile, QObject, QPoint, QPointF,
                            QRectF, Qt, QTimer, Signal)
from PySide6.QtGui import (QAction, QColor, QCursor, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap)
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QAbstractButton, QApplication, QMenu, QSystemTrayIcon, QWidget,
                               QWidgetAction)

from . import caught, engine
from .brand import NAME
from .parts import font
from .widgets import T, animate, round_menu

MAC = sys.platform == "darwin"
LIFE, AFTER = 9.0, 6.0       # сколько секунд висит предложение и готовый результат
AGAIN = 600                  # ту же ссылку заново предлагаем не раньше чем через 10 минут
CARD_W, CARD_H, PAD = 340, 188, 30
BYE = .6                     # сколько секунд карточка каплей уходит в трей


def link_in(text):
    """Ссылка поддерживаемой площадки из скопированного; длинные тексты не трогаем."""
    text = (text or "").strip()
    if not text or len(text) > 300:
        return ""
    urls = engine.find_urls(text)
    if len(urls) != 1:
        return ""
    url = urlparse(urls[0])
    host = (url.hostname or "").lower()
    known = any(host == d or host.endswith("." + d) for d in engine.PLATFORMS)
    return urls[0] if known and (len(url.path) > 1 or url.query) else ""


def screenshot(board):
    """Картинка из буфера, похожая на снимок экрана: без файлов, текста и разметки."""
    data = board.mimeData()
    if not data or not data.hasImage() or data.hasUrls() or data.hasText() or data.hasHtml():
        return None
    image = board.image()
    return None if image.isNull() else image


def print_of(image):
    """Отпечаток картинки, чтобы не предлагать один снимок дважды."""
    if image is None:
        return None
    small = image.scaled(48, 48).convertToFormat(QImage.Format_RGB32)
    return image.width(), image.height(), hash(bytes(small.constBits()))


class Watcher(QObject):
    found = Signal(str)
    shot = Signal(QImage)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.on, self.last, self.seen = False, "", {}
        self.shots, self.picture = True, None
        self.links = True
        self.poll = QTimer(self)  # Mac молчит об изменениях, пока программа в фоне
        self.poll.timeout.connect(self.check)
        QApplication.clipboard().dataChanged.connect(self.check)

    def set_on(self, on):
        self.on = on
        if on:
            self.last = QApplication.clipboard().text()  # старое содержимое не предлагаем
            self.picture = print_of(screenshot(QApplication.clipboard()))
            if MAC:
                self.poll.start(1200)
        else:
            self.poll.stop()

    def check(self):
        if not self.on:
            return
        board = QApplication.clipboard()
        image = screenshot(board)
        mark, was = print_of(image), self.picture
        self.picture = mark
        if (self.shots and image is not None and mark != was and not board.ownsClipboard()
                and not QApplication.activeWindow()):
            self.shot.emit(image)
        text = board.text()
        if text == self.last:
            return
        self.last = text  # выключенные ссылки тоже запоминаем: после включения не выпрыгнут
        if not self.links or board.ownsClipboard() or QApplication.activeWindow():
            return  # скопировано в самой LOVI
        url = link_in(text)
        if url and time.monotonic() - self.seen.get(url, -AGAIN) >= AGAIN:
            self.seen[url] = time.monotonic()
            self.found.emit(url)


class App(QApplication):
    """Cmd+Q и «Завершить» в Dock должны закрывать по-настоящему, а не прятать в трей.

    Свой event() вместо фильтра на всё приложение: такой фильтр на Python получает события
    и от внутренних объектов встроенного браузера, и на Mac программа падала."""

    on_quit = None
    on_file = None  # Mac: «Открыть с помощью» и файлы, брошенные на значок в Dock

    def event(self, event):
        if event.type() == QEvent.FileOpen and self.on_file:
            self.on_file(event.file() or event.url().toString())  # magnet приходит ссылкой
        if event.type() == QEvent.Quit and self.on_quit:
            self.on_quit()
        return super().event(event)


class Progress(QWidget):
    """Строка в меню трея: что делается и на сколько готово."""

    def __init__(self):
        super().__init__()
        self.text, self.part = "", 0.0
        self.setMinimumSize(220, 46)

    def set(self, text, part):
        self.text, self.part = text, max(0.0, min(part, 1.0))
        self.setAccessibleName(text)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(18, 6, self.width() - 36, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text)
        bar = QRectF(18, 31, self.width() - 36, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(bar, 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), max(bar.width() * self.part, 6), 6), 3, 3)


def switch_text(title, on):
    """Пункт меню называется всегда одинаково, а в конце видно, включён ли он."""
    return f"{title}: {'вкл' if on else 'выкл'}"


def green_dot() -> QIcon:
    """Зелёная точка у пункта «Обновить», того же цвета, что кружок на значке."""
    pix = QPixmap(32, 32)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#2FC57E"))
    p.drawEllipse(7, 7, 18, 18)
    p.end()
    return QIcon(pix)


class Tray(QObject):
    show_window = Signal()
    quit = Signal()
    links = Signal(bool)      # ловить ли ссылки
    stop = Signal()           # отменить всё, что идёт
    shots = Signal(bool)      # ловить ли скриншоты
    record = Signal()         # открыть запись экрана или остановить идущую
    update = Signal()         # скачать и поставить новую версию

    def __init__(self, icon, parent=None):
        super().__init__(parent)
        self.icon = QSystemTrayIcon(icon, self)
        self.icon.setToolTip(f"{NAME} ловит ссылки из буфера")
        self.menu = round_menu(QMenu())

        def add(text, run):
            action = QAction(text, self.menu)
            action.triggered.connect(lambda _=False: run())
            self.menu.addAction(action)
            return action

        # первая строка, когда вышла новая версия: работает и без входа в аккаунт
        self.update_stage, self.update_share = "offer", 0.0
        self.update_item = add("", self.update.emit)
        self.update_item.setIcon(green_dot())
        self.update_line = self.menu.addSeparator()
        if MAC:  # системное меню Mac свои виджеты не показывает
            self.row = None
            self.row_action = add("", self.show_window.emit)
        else:
            self.row = Progress()
            self.row_action = QWidgetAction(self.menu)
            self.row_action.setDefaultWidget(self.row)
            self.row_action.triggered.connect(lambda _=False: self.show_window.emit())
            self.menu.addAction(self.row_action)
        self.stop_action = add("Отменить всё", self.stop.emit)
        self.line = self.menu.addSeparator()
        add(f"Открыть {NAME}", self.show_window.emit)
        self.recording = lambda: False  # идёт ли запись; задаёт окно программы
        self.record_action = add("Запись экрана…", self.record.emit)
        self.catching = self.linking = True
        self.update_name = ""  # вышедшая версия: о ней напоминает подсказка значка
        self.link_action = add("", lambda: self.set_links(not self.linking, True))
        self.shot_action = add("", lambda: self.set_shots(not self.catching, True))
        self.set_links(True)
        self.set_shots(True)
        self.menu.addSeparator()
        add("Выйти", self.quit.emit)
        self.status = lambda: None  # (подпись, доля) идущей работы; задаёт окно программы
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.refresh)
        self.watch.start(700)
        self.menu.aboutToShow.connect(self.refresh)
        self.refresh()
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self.clicked)
        self.told = False

    def set_shots(self, on, tell=False):
        self.catching = on
        self.shot_action.setText(switch_text("Ловить скриншоты", on))
        if tell:
            self.shots.emit(on)

    def set_links(self, on, tell=False):
        self.linking = on
        self.link_action.setText(switch_text("Ловить ссылки", on))
        if tell:
            self.links.emit(on)
            self.refresh()

    def idle_tip(self):
        if self.update_name:
            return f"Вышла LOVI {self.update_name}"
        return f"{NAME} ловит ссылки из буфера" if self.linking else f"{NAME} в трее"

    def show_update_item(self):
        name = self.update_name
        self.update_item.setVisible(bool(name))
        self.update_line.setVisible(bool(name))
        if not name:
            return
        stage = self.update_stage
        self.update_item.setText({
            "offer": f"Обновить до {name}",
            "load": f"Качаю {name} · {int(self.update_share * 100)}%",
            "ready": f"Установить {name}",
            "install": "Обновляю…",
            "error": f"Повторить обновление до {name}",
        }.get(stage, f"Обновить до {name}"))
        self.update_item.setEnabled(stage not in ("load", "install"))

    def refresh(self):
        self.show_update_item()
        self.record_action.setText("■  Остановить запись" if self.recording()
                                   else "Запись экрана…")
        state = self.status()
        for item in (self.row_action, self.stop_action, self.line):
            item.setVisible(state is not None)
        if state is None:
            self.icon.setToolTip(self.idle_tip())
            return
        text = f"{state[0]} · {int(state[1] * 100)}%"
        if self.row:
            self.row.set(text, state[1])
        else:
            self.row_action.setText(text)
        self.icon.setToolTip(f"{NAME} · {text}")

    def clicked(self, reason):
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) and not MAC:
            self.show_window.emit()

    def hint(self):
        if not self.told:
            self.told = True
            self.icon.showMessage(f"{NAME} осталась в трее",
                                  "Скопируй ссылку, и я предложу скачать. Выход через значок."
                                  if self.linking else "Выход через значок.",
                                  self.icon.icon(), 5000)


# --- один экземпляр: повторный запуск открывает окно того, что сидит в трее ---
def server_name():
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    return f"lovi-{user}"


def wake_running(message=b"show", wait=300):
    socket = QLocalSocket()
    socket.connectToServer(server_name())
    if not socket.waitForConnected(wait):
        return False
    if os.name == "nt":  # иначе Windows не даст той копии выйти вперёд: окно откроется позади
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except (OSError, AttributeError):
            pass
    socket.write(message)
    socket.waitForBytesWritten(1000)
    socket.disconnectFromServer()
    if socket.state() != QLocalSocket.UnconnectedState:
        socket.waitForDisconnected(1000)
    return True


def claim():
    """Замок единственной копии: при пачке из Проводника хозяйка должна быть одна."""
    lock = QLockFile(str(Path(QDir.tempPath()) / f"{server_name()}.lock"))
    lock.setStaleLockTime(0)  # брошенный замок отличаем по живости процесса, не по возрасту
    return lock if lock.tryLock(0) else None


def listen(parent, wake):
    """wake(bytes): что прислала повторно запущенная копия."""
    QLocalServer.removeServer(server_name())
    server = QLocalServer(parent)

    def greet():
        while socket := server.nextPendingConnection():
            received = bytearray()

            def read(socket=socket, received=received):
                received.extend(bytes(socket.readAll()))

            def done(socket=socket, received=received, read=read):
                read()
                socket.deleteLater()
                wake(bytes(received))

            socket.readyRead.connect(read)
            socket.disconnected.connect(done)
            if socket.state() == QLocalSocket.UnconnectedState:  # уже успела уйти
                done()

    server.newConnection.connect(greet)
    server.listen(server_name())
    return server


# --- запуск вместе с системой (только у собранной программы) ---
def can_autostart():
    return bool(getattr(sys, "frozen", False)) and (os.name == "nt" or MAC)


def mac_agent():
    return Path.home() / "Library" / "LaunchAgents" / "kz.voob.lovi.plist"


def set_autostart(on):
    if not can_autostart():
        return
    if MAC:
        path = mac_agent()
        if on:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(plistlib.dumps({
                "Label": "kz.voob.lovi", "ProgramArguments": [sys.executable, "--tray"],
                "RunAtLoad": True}))
        else:
            path.unlink(missing_ok=True)
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                          r"Software\Microsoft\Windows\CurrentVersion\Run") as key:
        if on:
            winreg.SetValueEx(key, "LOVI", 0, winreg.REG_SZ, f'"{sys.executable}" --tray')
        else:
            try:
                winreg.DeleteValue(key, "LOVI")
            except FileNotFoundError:
                pass


class Toggle(QAbstractButton):
    """Тумблер-строка: нажимается целиком, шарик по пути тянется как капля."""

    def __init__(self, title, note, on=False, width=430):
        super().__init__()
        self.setText(title)
        self.note, self.anim = note, None
        self.setCheckable(True)
        self.setChecked(on)
        self.t = 1.0 if on else 0.0
        self.setFixedSize(width, 78)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleDescription(note)
        self.toggled.connect(self.slide)

    def set_note(self, text):
        self.note = text
        self.setAccessibleDescription(text)
        self.update()

    def slide(self, on):
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
        self.anim = animate(self, self.t, 1.0 if on else 0.0, 360, self.step,
                            QEasingCurve.InOutCubic)

    def step(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if not self.isEnabled():
            p.setOpacity(.5)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["soft" if self.underMouse() and self.isEnabled() else "card"]))
        p.drawRoundedRect(rect, 26, 26)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        p.drawText(QPointF(22, 34), self.text())
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(22, 56), QFontMetricsF(p.font()).elidedText(
            self.note, Qt.ElideRight, self.width() - 110))
        track = QRectF(self.width() - 78, 23, 58, 32)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["line"], T["ac"], self.t))
        p.drawRoundedRect(track, 11, 11)
        stretch = 14 * (1 - abs(2 * self.t - 1))  # в пути шарик вытянут
        wide = 24 + stretch
        x = track.left() + 4 + (track.width() - 8 - wide) * self.t
        p.setBrush(QColor(T["on"] if self.t > .5 else T["card"]))
        p.drawRoundedRect(QRectF(x, track.top() + 4 + stretch / 7, wide, 24 - stretch / 3.5),
                          8, 8)


# --- окно-капля ---
def mix(a, b, t):
    return a + (b - a) * t


def blend(a, b, t):
    one, two = QColor(a), QColor(b)
    return QColor.fromRgbF(mix(one.redF(), two.redF(), t), mix(one.greenF(), two.greenF(), t),
                           mix(one.blueF(), two.blueF(), t))


def height_of(item):
    """Высота качества (key, подпись, вес); непонятное считаем самым крупным."""
    for text in (item[1].rstrip("p"), item[0]):
        if text.isdigit():
            return int(text)
    return 10000


def preferred(known, wanted):
    """Номер качества из настроек; если такого нет, ближайшее поменьше."""
    for i, item in enumerate(known):
        if item[0] == wanted:
            return i
    if str(wanted).isdigit():
        return next((i for i, item in enumerate(known) if height_of(item) <= int(wanted)),
                    len(known) - 1)
    return 0


def spread(known, wanted, count):
    """Не больше count качеств по всему диапазону: своё, 720p, самое лёгкое и соседи по спросу."""
    if not known:
        return []
    heights = [height_of(item) for item in known]
    order = [preferred(known, wanted)]
    order += [heights.index(720)] if 720 in heights else []
    order.append(len(known) - 1)
    order += [heights.index(h) for h in (1080, 360, 480) if h in heights]
    order += range(len(known))
    return [known[i] for i in sorted(list(dict.fromkeys(order))[:count])]


def offers(info, settings, count=3):
    """Капсулы выбора: (подпись, качество, номера файлов, название задачи, вес)."""
    if info.get("kind") == "video":
        known = [q for q in info.get("qualities") or []]
        found = [(name, key, [], f"Видео {name}", size)
                 for key, name, size in spread(known, settings.get("quality"), count)]
        if info.get("audio"):
            rate = settings.get("smart_audio") or "mp3"
            found.append(("Звук", rate, [], "Звук " + rate.split("-")[0].upper(), 0))
        return found
    if info.get("kind") == "photo" and not info.get("profile"):
        count = len(info.get("items") or [])
        if count == 1:
            return [("Файл", "photos", [1], "Файлы: 1", 0)]
        if count:
            return [(f"Все {count}", "photos", list(range(1, count + 1)), f"Файлы: {count}", 0),
                    ("Только первый", "photos", [1], "Файлы: 1", 0)]
    return []


class Drop(QWidget):
    """Капля из трея разворачивается в карточку: обложка, качество, «Скачать»."""

    download = Signal(str, list, str)  # качество, номера файлов, название задачи
    open_app = Signal(str)
    open_file = Signal()
    closed = Signal()
    COUNT = 3  # сколько качеств видео помещается в окошко
    SIZE = (CARD_W, CARD_H)

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.setAccessibleName("LOVI предлагает скачать ссылку")
        self.setFixedSize(self.SIZE[0] + 2 * PAD, self.SIZE[1] + 2 * PAD)
        self.url, self.info, self.state = "", None, "gone"
        self.choices, self.pick, self.cover = [], 0, QPixmap()
        self.progress, self.error = 0.0, ""
        self.t, self.leave, self.left, self.anim = 1.0, 0.0, LIFE, None
        self.hits, self.over, self.last = {}, None, 0.0
        self.origin, self.flight = QPoint(), QPoint()  # откуда и на сколько летит уходящая капля
        self.nest = lambda: None  # где значок в трее (QRect), задаёт окно программы
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)

    # --- жизнь ---
    def offer(self, url):
        self.url, self.info, self.state = url, None, "look"
        self.choices, self.pick, self.cover = [], 0, QPixmap()
        self.progress, self.error, self.leave, self.left = 0.0, "", 0.0, LIFE
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = area.right() - self.width() + PAD - 14
        y = area.top() - PAD + 12 if MAC else area.bottom() - self.height() + PAD - 12
        self.move(x, y)
        self.halt()
        self.t = 0.0
        self.show()
        self.raise_()
        self.anim = animate(self, 0.0, 1.0, 750, self.step, QEasingCurve.Linear)
        self.last = time.monotonic()
        self.timer.start(16)

    def fill(self, info, settings):
        if self.state != "look":
            return
        self.info, self.choices = info, offers(info, settings, self.COUNT)
        info["caught"] = bool(caught.find(info.get("url") or self.url))  # разово: рисуем часто
        self.pick = self.start(info, settings)
        self.state, self.left = "ask", LIFE
        self.update()

    def start(self, info, settings):
        """Какая капсула выбрана сразу: качество из настроек."""
        known = info.get("qualities") or []
        if info.get("kind") != "video" or not known or not self.choices:
            return 0
        key = known[preferred(known, settings.get("quality"))][0]
        return next((i for i, c in enumerate(self.choices) if c[1] == key), 0)

    def set_cover(self, data):
        pix = QPixmap()
        if data and pix.loadFromData(data):
            self.cover = pix
            self.update()

    def fail(self, text):
        self.state, self.error, self.left = "fail", text, LIFE
        self.update()

    def run(self, progress):
        self.state, self.progress = "load", progress
        self.update()

    def done(self):
        if self.state != "done":
            self.state, self.left = "done", AFTER
            self.update()

    def halt(self):
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
            self.anim = None

    def step(self, value):
        self.t = value
        self.update()

    def dismiss(self):
        if self.state != "gone" and not self.leave:
            self.halt()
            self.t = 1.0
            self.leave = .001
            self.hits, self.over = {}, None
            self.origin = self.pos()
            self.flight = self.way_home()

    def way_home(self):
        """Смещение окна, при котором капля окажется на значке в трее."""
        start = self.origin + self.drop_spot().toPoint()
        icon = self.nest()
        if icon is not None and not icon.isEmpty():
            return icon.center() - start
        # значок спрятан или система не говорит, где он: ныряем к краю экрана у часов
        screen = QApplication.screenAt(start) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        end = area.top() - 24 if MAC else area.bottom() + 24
        return QPoint(start.x() - 40, end) - start

    def drop_spot(self):
        """Центр капли, в которую сжимается карточка."""
        return self.card().center() + QPointF(0, 14 if MAC else -14)

    def vanish(self):
        self.state, self.leave = "gone", 0.0
        self.timer.stop()
        self.halt()
        self.hide()
        self.closed.emit()

    def tick(self):
        now = time.monotonic()
        passed, self.last = min(now - self.last, .1), now
        if self.leave:
            self.leave += passed / BYE
            if self.leave >= 1:
                return self.vanish()
            fly = max(self.leave - .55, 0.0) / .45
            self.move(self.origin + self.flight * fly ** 2)
        elif self.state in ("ask", "done", "fail") and not self.under():
            self.left -= passed
            if self.left <= 0:
                self.dismiss()
        self.update()

    def under(self):
        return self.card().adjusted(-4, -4, 4, 4).contains(
            QPointF(self.mapFromGlobal(QCursor.pos())))

    # --- мышь ---
    def card(self):
        return QRectF(PAD, PAD, *self.SIZE)

    def target(self, pos):
        return next((name for name, rect in self.hits.items() if rect.contains(pos)), None)

    def mouseMoveEvent(self, event):
        self.over = self.target(event.position())
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press(self.target(event.position()))

    def press(self, name):
        if name == "close":
            self.dismiss()
        elif name == "head":
            self.open_app.emit(self.url)
        elif name and name.startswith("chip") and self.state == "ask":
            self.pick = int(name[4:])
            self.left = LIFE
        elif name == "go":
            if self.state == "done":
                self.open_file.emit()
                self.dismiss()
            elif self.state == "ask" and self.choices:
                _, quality, items, title, _ = self.choices[self.pick]
                self.state = "load"
                self.download.emit(quality, items, title)
            elif self.state in ("ask", "fail"):
                self.open_app.emit(self.url)
        self.update()

    # --- рисунок ---
    def words(self):
        platform = engine.platform_of(self.url) if self.url else ""
        short = self.url.split("//")[-1].removeprefix("www.")
        if not self.info:
            return f"Ссылка · {platform}", short
        info = self.info
        meta = [platform]
        if info.get("duration"):
            seconds = int(info["duration"])
            meta.append(f"{seconds // 60}:{seconds % 60:02d}")
        elif info.get("items"):
            meta.append(f"файлов: {len(info['items'])}")
        if info.get("caught"):
            meta.insert(0, "Уже ловили")
        return info.get("title") or platform, " · ".join(meta)

    def button_face(self):
        """(подпись, заливка, цвет текста) большой кнопки."""
        ink_ok = "#FFFFFF" if QColor(T["bg"]).lightness() > 128 else "#07251A"
        if self.state == "look":
            return "Смотрю, что там…", T["soft"], T["mu"]
        if self.state == "load":
            percent = f" · {self.progress * 100:.0f}%" if self.progress else "…"
            return "Качаю" + percent, T["soft"], T["fg"]
        if self.state == "done":
            return "✓ Скачано · Открыть", T["ok"], ink_ok
        if self.state == "fail":
            return "Открыть в LOVI", T["soft"], T["fg"]
        if not self.choices:
            return "Выбрать в LOVI", T["ac"], T["on"]
        size = self.choices[self.pick][4]
        weight = ""
        if size >= 1048576:
            weight = f" · {size / 1048576:.0f} МБ"
        return "Скачать" + weight, T["ac"], T["on"]

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                         | QPainter.SmoothPixmapTransform)
        card = self.card()
        if self.leave:
            self.paint_leave(p, card)
        elif self.t < 1:
            self.paint_drop(p, card)
        else:
            self.paint_card(p, card, 1.0)

    def paint_drop(self, p, card):
        from .ui import drop_path
        anchor = QPointF(card.right() - 40, card.top() + 20 if MAC else card.bottom() - 4)
        up = 1 if MAC else -1
        if self.t < .35:
            k = self.t / .35
            k = 1 - (1 - k) ** 3
            wide, high = mix(26, 92, k), mix(32, 116, k)
            centre = anchor + QPointF(-wide / 5, up * (high / 2 + 14 * k))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawPath(drop_path(centre.x(), centre.y(), wide, high, 1))
            return
        k = (self.t - .35) / .65
        s = k - 1
        grow = 1 + 2.2 * s * s * s + 1.2 * s * s  # с лёгким перелётом
        start = QRectF(anchor.x() - 64, anchor.y() + up * 130 if up < 0 else anchor.y() + 14,
                       92, 116)
        rect = QRectF(mix(start.left(), card.left(), grow), mix(start.top(), card.top(), grow),
                      mix(start.width(), card.width(), grow),
                      mix(start.height(), card.height(), grow))
        radius = mix(46, 30, min(k * 1.4, 1.0))
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["ac"], T["card"], min(k * 2.2, 1.0)))
        p.drawRoundedRect(rect, radius, radius)
        inside = (self.t - .66) / .34
        if inside > 0:
            p.save()
            p.translate(0, 8 * (1 - inside))
            p.setOpacity(p.opacity() * inside)
            self.paint_card(p, card, inside, bare=True)
            p.restore()

    def paint_leave(self, p, card):
        """«Капля»: появление наоборот. Содержимое гаснет, карточка стягивается и ныряет."""
        from .ui import drop_path
        k = min(self.leave, 1.0)
        q = min(max((k - .1) / .45, 0.0), 1.0)
        q = q * q * (3 - 2 * q)
        fly = max(k - .55, 0.0) / .45
        spot = self.drop_spot()
        if fly:
            p.setOpacity(1 - .8 * fly ** 2)
            p.translate(spot)
            p.scale(1 - .75 * fly, 1 - .75 * fly)
            p.translate(-spot)
        rect = QRectF(mix(card.left(), spot.x() - 23, q), mix(card.top(), spot.y() - 29, q),
                      mix(card.width(), 46, q), mix(card.height(), 58, q))
        radius = mix(30, min(rect.width(), rect.height()) / 2, q)
        colour = blend(T["card"], T["ac"], min(q * 1.3, 1.0))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 7))
        if q < 1:
            for spread in range(14, 0, -2):  # тень тает вместе с карточкой
                p.setBrush(QColor(0, 0, 0, round(7 * (1 - q))))
                p.drawRoundedRect(rect.adjusted(-spread, -spread + 7, spread, spread + 7),
                                  radius + spread, radius + spread)
        shape = min(max((q - .7) / .3, 0.0), 1.0)  # круглая карточка переходит в каплю
        base = p.opacity()
        p.setBrush(colour)
        if shape < 1:
            p.setOpacity(base * (1 - shape))
            p.drawRoundedRect(rect, radius, radius)
        if shape:
            p.setOpacity(base * shape)
            p.drawPath(drop_path(rect.center().x(), rect.center().y(), rect.width(),
                                 rect.height(), 1))
        p.setOpacity(base)
        inside = 1 - min(k / .23, 1.0)
        if inside:
            clip = QPainterPath()
            clip.addRoundedRect(rect, radius, radius)
            p.save()
            p.setClipPath(clip)
            p.setOpacity(base * inside)
            p.translate(0, 8 * (1 - inside))
            self.paint_card(p, card, inside, bare=True)
            p.restore()
            self.hits = {}

    def paint_card(self, p, card, shown, bare=False):
        self.hits = {}
        p.setPen(Qt.NoPen)
        if not bare:
            for spread in range(14, 0, -2):  # мягкая тень
                p.setBrush(QColor(0, 0, 0, 7))
                p.drawRoundedRect(card.adjusted(-spread, -spread + 7, spread, spread + 7),
                                  30 + spread, 30 + spread)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(card, 30, 30)
            p.setPen(QPen(QColor(T["soft"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 30, 30)
        inner = card.adjusted(16, 16, -16, -16)
        thumb = QRectF(inner.left(), inner.top(), 84, 54)
        shape = QPainterPath()
        shape.addRoundedRect(thumb, 14, 14)
        p.fillPath(shape, QColor(T["soft"]))
        if not self.cover.isNull():
            scale = max(thumb.width() / self.cover.width(), thumb.height() / self.cover.height())
            wide, high = thumb.width() / scale, thumb.height() / scale
            p.save()
            p.setClipPath(shape, Qt.IntersectClip)
            p.drawPixmap(thumb, self.cover, QRectF((self.cover.width() - wide) / 2,
                                                   (self.cover.height() - high) / 2, wide, high))
            p.restore()
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            from .ui import drop_path
            p.drawPath(drop_path(thumb.center().x(), thumb.center().y(), 18, 24, 1))
        title, meta = self.words()
        x, room = thumb.right() + 12, inner.right() - thumb.right() - 50
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(QPointF(x, thumb.top() + 23),
                   QFontMetricsF(p.font()).elidedText(title, Qt.ElideRight, room))
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(x, thumb.top() + 42),
                   QFontMetricsF(p.font()).elidedText(meta, Qt.ElideRight, room))
        self.hits["head"] = QRectF(thumb.left(), thumb.top(), x - thumb.left() + room, 54)
        self.paint_ring(p, QRectF(inner.right() - 30, inner.top() + 12, 30, 30))
        self.paint_chips(p, inner.left(), inner.top() + 66, inner.width())
        go = QRectF(inner.left(), inner.bottom() - 44, inner.width(), 44)
        text, fill, ink = self.button_face()
        if self.over == "go" and self.state in ("ask", "done", "fail"):
            go = go.adjusted(-3, -1, 3, 1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(fill))
        p.drawRoundedRect(go, go.height() / 2, go.height() / 2)
        if self.state == "load" and self.progress:
            clip = QPainterPath()
            clip.addRoundedRect(go, go.height() / 2, go.height() / 2)
            p.save()
            p.setClipPath(clip, Qt.IntersectClip)
            p.fillRect(QRectF(go.left(), go.top(), go.width() * self.progress, go.height()),
                       QColor(T["ok"]))
            p.restore()
        p.setPen(QColor(ink))
        p.setFont(font(14))
        p.drawText(go, Qt.AlignCenter, text)
        if self.state not in ("look", "load"):
            self.hits["go"] = go

    def paint_ring(self, p, rect):
        p.setBrush(QColor(T["soft"]) if self.over == "close" else Qt.NoBrush)
        p.setPen(Qt.NoPen)
        p.drawEllipse(rect)
        ring = rect.adjusted(1.5, 1.5, -1.5, -1.5)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["soft"]), 3))
        p.drawEllipse(ring)
        p.setPen(QPen(QColor(T["ac"]), 3, Qt.SolidLine, Qt.RoundCap))
        if self.state == "look":
            p.drawArc(ring, int(-time.monotonic() * 320 % 360) * 16, 100 * 16)
        elif self.state in ("ask", "done", "fail"):
            total = AFTER if self.state == "done" else LIFE
            p.drawArc(ring, 90 * 16, int(360 * 16 * max(self.left, 0) / total))
        p.setPen(QPen(QColor(T["fg"]), 1.8, Qt.SolidLine, Qt.RoundCap))
        c = rect.center()
        for side in (-1, 1):
            p.drawLine(c + QPointF(-4, -4 * side), c + QPointF(4, 4 * side))
        self.hits["close"] = rect.adjusted(-4, -4, 4, 4)

    def paint_chips(self, p, x, y, width):
        p.setFont(font(12))
        if self.state == "look":
            glow = .55 + .45 * abs((time.monotonic() * .9) % 2 - 1)
            colour = QColor(T["soft"])
            colour.setAlphaF(glow)
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            for wide in (52, 66, 58):
                p.drawRoundedRect(QRectF(x, y, wide, 28), 14, 14)
                x += wide + 6
            return
        if self.state == "fail" or not self.choices:
            note = (self.error if self.state == "fail" else
                    "Здесь много файлов: выбери нужные в программе.")
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            p.drawText(QRectF(x, y - 3, width, 36), Qt.AlignVCenter | Qt.TextWordWrap, note)
            return
        for i, (name, *_) in enumerate(self.choices):
            wide = QFontMetricsF(p.font()).horizontalAdvance(name) + 24
            rect = QRectF(x, y, wide, 28)
            on = i == self.pick
            p.setPen(QPen(QColor(T["fg"]), 1.2) if self.over == f"chip{i}" and not on else Qt.NoPen)
            p.setBrush(QColor(T["fg" if on else "soft"]))
            p.drawRoundedRect(rect, 14, 14)
            p.setPen(QColor(T["bg" if on else "fg"]))
            p.drawText(rect, Qt.AlignCenter, name)
            if self.state == "ask":
                self.hits[f"chip{i}"] = rect
            x += wide + 6


def make_drop():
    """На Mac окошко из стеклянных капель, на Windows прежняя карточка."""
    if MAC:
        from .glassdrop import GlassDrop
        return GlassDrop()
    return Drop()
