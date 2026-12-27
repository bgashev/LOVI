"""Экран Drop: ты в центре, соседние компьютеры вокруг, телефон — по QR-коду."""
import os
import secrets
import shutil
import socket
import sys
import tempfile
import threading
import time
import zipfile

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from . import pace
from . import bridge, dropclip, nearby
from .accent import shades
from .account import face, session as account
from .dropbar import Beacon, Shelf
from .dropcards import Arrived, ClipCard, PasteSheet, add_menu
from .home import Lively, _box, _dot, _line, obj_colour, renderer
from .parts import font
from .rail import SPOT, GearButton, HomeBack
from .toolparts import heading
from .widgets import button, corner, T, window_shape

# места вокруг центра в долях полуосей
SPOTS = ((-.72, -.55), (.72, -.6), (.8, .4), (0, -1.0), (-1.0, .02), (1.0, -.1), (.38, .78))
PHONE_SPOT = (-.76, .5)
FIREWALL = "Разрешить в брандмауэре"


def picture(kind):
    CORAL, PEACH = shades()[:2]
    D = obj_colour()
    if kind == "phone":
        return (_box(6, 6, 15, 15, 4, D) + _box(27, 6, 15, 15, 4, D) + _box(6, 27, 15, 15, 4, D)
                + _box(27, 27, 7, 7, 2, CORAL) + _box(35, 35, 7, 7, 2, CORAL))
    if kind == "drop":  # Drop: точка и две дуги радара
        return (_line("M6 30a18 18 0 0 1 36 0", D, 4) + _line("M14 30a10 10 0 0 1 20 0", PEACH, 4)
                + _dot(24, 30, 5, CORAL))
    if kind == "macOS":
        return _box(9, 10, 30, 22, 5, D) + _box(3, 35, 42, 5, 2.5, PEACH) + _dot(24, 21, 5, CORAL)
    return _box(5, 8, 38, 27, 6, D) + _box(17, 39, 14, 3, 1.5, PEACH) + _dot(24, 21, 6, CORAL)


class Bubble(Lively):
    """Устройство на радаре: кружок с кольцом хода и подписью."""

    def __init__(self, key, name, note, kind, parent):
        super().__init__(key, name, parent)
        self.note, self.kind, self.status, self.share, self.lit = note, kind, "", 0.0, False
        self.setFixedSize(132, 142)

    def paintEvent(self, _):
        p = self.canvas()
        k = max(self.glow, 1.0 if self.lit else 0.0)
        centre = QPointF(66, 52)
        p.save()
        p.translate(centre)
        p.scale(1 + .07 * k, 1 + .07 * k)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawEllipse(QPointF(), 42, 42)
        renderer(picture(self.kind), "48 48").render(p, QRectF(-23, -23, 46, 46))
        p.setBrush(Qt.NoBrush)
        if self.lit:
            p.setPen(QPen(QColor(T["ac"]), 2, Qt.DashLine))
            p.drawEllipse(QPointF(), 49, 49)
        if self.share:
            p.setPen(QPen(QColor(T["ac"]), 4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(-47, -47, 94, 94), 90 * 16, -int(360 * 16 * self.share))
        p.restore()
        for text, size, colour, top, bold in ((self.name, 13, "fg", 102, True),
                                              (self.status or self.note, 11,
                                               "ac" if self.status else "mu", 121, False)):
            p.setFont(font(size, bold))
            p.setPen(QColor(T[colour]))
            short = p.fontMetrics().elidedText(text, Qt.ElideRight, 128)
            p.drawText(QRectF(2, top, 128, 18), Qt.AlignCenter, short)


def weight(size):
    for unit in ("Б", "КБ", "МБ"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f}".replace(".", ",") + " ГБ"


class Incoming(QWidget):
    """«Такой-то хочет передать»: поверх всего окна, пока не ответят.

    Кольцо вокруг значка убывает — сколько осталось на ответ."""
    WIDE, EDGE = 304, 22  # сама карточка и поле под тень

    def __init__(self, host, offer, done):
        super().__init__(host)
        self.done = done
        files = offer["files"]
        self.who, self.ip = offer["name"], offer["ip"]
        first = files[0]["name"]
        ext = os.path.splitext(first)[1][1:5].upper()
        self.badge = ext or "ФАЙЛ"
        kind = dropclip.kind_of(first)
        self.title = first if kind == "file" else f"{'Ссылка' if kind == 'link' else 'Текст'}: {dropclip.title(first)}"
        if kind != "file":
            self.badge = "URL" if kind == "link" else "ТЕКСТ"
        self.note = weight(sum(f["size"] for f in files))
        if len(files) > 1:
            self.note += f" · и ещё {len(files) - 1}"
        self.setAccessibleName(f"{self.who} хочет передать {first}")
        self.setToolTip(f"{first}\nс адреса {self.ip}")
        away = not host.isVisible() or host.isMinimized()  # LOVI в трее: плашка сама на экране
        if away:
            self.setParent(None)
            self.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(self.WIDE + 2 * self.EDGE, 178 + 2 * self.EDGE)
        for number, (text, answer, back, ink) in enumerate((("Нет", False, T["soft"], T["fg"]),
                                                           ("Принять", True, T["ac"], T["on"]))):
            button = QPushButton(text, self)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet(f"background: {back}; color: {ink}; border: none; "
                                 "border-radius: 18px; font-weight: 800; font-size: 13px;")
            wide = 96 if number == 0 else self.WIDE - 32 - 96 - 8
            button.setGeometry(self.EDGE + 16 + number * 104, self.EDGE + 126, wide, 36)
            button.clicked.connect(lambda _=False, answer=answer: self.finish(answer))
        self.began = time.monotonic()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(50)
        screen = QApplication.primaryScreen() if away else None
        if screen:
            area = screen.availableGeometry()
            self.move(area.right() - self.width(), area.top())
        else:
            self.move(host.width() - self.width() + 6, 40)
        self.show()
        self.raise_()

    def left(self):
        return max(0.0, 1 - (time.monotonic() - self.began) / nearby.ANSWER)

    def tick(self):
        if not self.left():
            return self.finish(False)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        card = QRectF(self.EDGE, self.EDGE, self.WIDE, 178)
        p.setPen(Qt.NoPen)
        for step in range(1, 17):  # мягкая тень слоями
            p.setBrush(QColor(0, 0, 0, 2))
            p.drawRoundedRect(card.adjusted(-step, -step + 6, step, step + 6), 24 + step, 24 + step)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(card, 24, 24)
        p.translate(card.topLeft())
        # отправитель
        centre = QPointF(38, 38)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawEllipse(centre, 18, 18)
        renderer(picture("Windows"), "48 48").render(p, QRectF(27, 27, 22, 22))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 2.5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(QRectF(16, 16, 44, 44), 90 * 16, int(360 * 16 * self.left()))
        self.line(p, self.who, QRectF(72, 20, 214, 19), 14, "fg", True)
        self.line(p, "хочет передать", QRectF(72, 39, 214, 17), 12, "mu")
        # что передают
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(16, 70, self.WIDE - 32, 46), 14, 14)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(24, 78, 40, 30), 9, 9)
        p.setPen(QColor(T["on"]))
        p.setFont(font(9, True))
        p.drawText(QRectF(24, 78, 40, 30), Qt.AlignCenter, self.badge)
        self.line(p, self.title, QRectF(74, 76, 204, 18), 12, "fg", True, Qt.ElideMiddle)
        self.line(p, self.note, QRectF(74, 94, 204, 16), 11, "mu")

    def line(self, p, text, box, size, colour, bold=False, elide=Qt.ElideRight):
        """Строка обычным текстом: имена пришли по сети, никакой разметки."""
        p.setFont(font(size, bold))
        p.setPen(QColor(T[colour]))
        short = p.fontMetrics().elidedText(" ".join(text.split()), elide, int(box.width()))
        p.drawText(box, Qt.AlignLeft | Qt.AlignVCenter, short)

    def finish(self, answer):
        if self.done:
            done, self.done = self.done, None
            done(answer)
        self.timer.stop()
        self.hide()
        self.deleteLater()


def zipped(paths, scratch, cancelled=lambda: False):
    """Папки перед отправкой складываются в ZIP (без сжатия: так быстрее), файлы идут как есть."""
    ready = []
    for number, path in enumerate(paths):
        if not os.path.isdir(path):
            ready.append(path)
            continue
        root = os.path.normpath(path)
        target = os.path.join(scratch, str(number), (os.path.basename(root) or "Папка") + ".zip")
        os.makedirs(os.path.dirname(target))
        with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED, allowZip64=True) as pack:
            for here, folders, names in os.walk(root):  # по ссылкам на папки не ходим
                for name in names:
                    full = os.path.join(here, name)
                    if os.path.isfile(full) and not os.path.islink(full) and not cancelled():
                        pack.write(full, os.path.relpath(full, os.path.dirname(root)))
        ready.append(target)
    return ready


class Setup(QWidget):
    """Где ждёт точка Drop и чем вызывается."""

    def __init__(self, radar):
        super().__init__(radar)
        self.radar = radar
        self.setFocusPolicy(Qt.StrongFocus)
        self.card = QFrame(self)
        self.card.setObjectName("prefsCard")
        self.card.setStyleSheet(f"QFrame#prefsCard {{ background: {T['bg']}; border: 1px solid {T['soft']};"
                                " border-radius: 22px; }")
        box = QVBoxLayout(self.card)
        box.setContentsMargins(14, 14, 14, 14)
        box.setSpacing(10)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        inside = QWidget()
        cards = QVBoxLayout(inside)
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(10)
        radar.host.build_drop_settings(cards)
        cards.addStretch()
        area.setWidget(inside)
        box.addWidget(area, 1)
        done = button("Готово", "go", self.dismiss)
        box.addWidget(done, 0, Qt.AlignHCenter)
        self.setGeometry(radar.rect())
        self.show()
        self.raise_()
        self.setFocus()

    def resizeEvent(self, _):
        wide, high = min(520, self.width() - 40), min(600, self.height() - 90)
        self.card.setGeometry((self.width() - wide) // 2, (self.height() - high) // 2 + 15, wide, high)

    def dismiss(self):
        self.radar.setup = None
        self.hide()
        self.deleteLater()
        self.radar.setFocus()

    def keyPressEvent(self, event):
        event.accept()
        if event.key() == Qt.Key_Escape:
            self.dismiss()

    def mousePressEvent(self, event):
        event.accept()
        if not self.card.geometry().contains(event.position().toPoint()):
            self.dismiss()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect()), QColor(20, 16, 12, 140))


class Radar(QWidget):
    offered = Signal(object)
    arrived = Signal(object, str)
    moved = Signal(str, float, str)   # кому, доля, подпись
    phone = Signal(object)

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.service = None
        self.files, self.bubbles, self.sending, self.card = [], {}, set(), None
        self.began = time.monotonic()
        self.errand = self.hide_after = False  # открыли из меню: отдал и убрался
        self.setAccessibleName("Drop")
        self.setFocusPolicy(Qt.ClickFocus)
        self.offered.connect(self.show_offer)
        self.arrived.connect(self.report)
        self.moved.connect(self.progress)
        self.phone_bubble = Bubble("phone", "Телефон", "по QR-коду", "phone", self)
        self.phone_bubble.clicked.connect(lambda _=False: self.to_phone())
        # та же «←», что на всех страницах: крестик в углу спорил с кнопками окна
        self.back_btn = HomeBack("Назад · Esc")
        self.back_btn.setParent(self)
        self.back_btn.setAccessibleName("Закрыть Drop")
        self.back_btn.clicked.connect(lambda _=False: self.tuck())
        self.photo = None  # аватарка LOVI STUDIO ID, если вошли и она есть
        self.always_btn = Beacon(self)  # «Меня видно»: маячок, раскрывается при наведении
        self.always_btn.clicked.connect(lambda _=False: self.flip_always())
        self.tune_btn = GearButton("Настройки Drop", 38)
        self.tune_btn.setParent(self)  # настройки точки Drop: живут здесь, а не в настройках программы
        self.tune_btn.clicked.connect(lambda _=False: self.tune())
        self.setup = None
        self.shelf = Shelf(self)  # файлы и «+» на одной стеклянной полке внизу
        self.shelf.adding.connect(self.plus_menu)
        self.shelf.removed.connect(self.drop)
        # A · ссылка или текст в буфере — карточка над полкой; B · вставка и свой текст
        self.clip_card = ClipCard(self)
        self.clip_card.acted.connect(self.clip_acted)
        self.clip_seen = None   # что уже предлагали: второй раз то же самое не навязываем
        self.paste_sheet = PasteSheet(self)
        self.paste_sheet.added.connect(self.add)
        self.arrived_card = None
        QGuiApplication.clipboard().dataChanged.connect(self.check_clip)
        self.allow_btn = self.pill(FIREWALL, self.allow)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)  # обычный таймер Windows даёт ~20 кадров
        self.timer.timeout.connect(self.tick)
        self.now = self.began  # время кадра: кольца не меняются между тиками
        self.hide()

    def pill(self, text, slot):
        button = QPushButton(text, self)
        button.setCursor(Qt.PointingHandCursor)
        button.clicked.connect(lambda _=False: slot())
        return button

    # --- служба ---
    def name(self):
        return str(self.host.settings.get("user_name") or "").strip() or socket.gethostname()

    def folder(self):
        return os.path.join(self.host.settings["folder"], "Drop")

    def wake(self):
        """Стать видимым для соседей."""
        if self.service is None:
            ident = self.host.settings.get("nearby_id")
            if not ident:
                ident = secrets.token_hex(8)
                self.host.set_option("nearby_id", ident)
            self.service = nearby.Service(self.name(), ident, self.folder(), self.ask,
                                          lambda paths, name: self.arrived.emit(paths, name))
            self.service.own = lambda token: bool(getattr(self.host, "devices", None)) and self.host.devices.hear_near(token)
        self.service.folder, self.service.name = self.folder(), self.name()[:60]
        try:
            self.service.start()
        except OSError:
            self.host.notice("Drop не смог открыть сеть")

    def rest(self):
        """Спрятаться, если не просили быть видимым всегда."""
        if self.service and not self.host.settings.get("nearby_always", True):
            self.service.stop()

    def shutdown(self):
        if self.service:
            self.service.stop()

    def ask(self, offer):
        """Из сетевого потока: показать вопрос и дождаться ответа."""
        offer = dict(offer, event=threading.Event(), answer=False)
        self.offered.emit(offer)
        offer["event"].wait(nearby.ANSWER)
        return offer["answer"]

    def show_offer(self, offer):
        def done(answer):
            offer["answer"] = answer
            offer["event"].set()

        self.card = Incoming(self.host, offer, done)

    def report(self, paths, name):
        """Пришло: «Карточка в углу» — открыть, показать в папке, открыть ссылку, скопировать текст."""
        paths = [p for p in paths if os.path.exists(p)]
        if not paths:
            return
        if self.arrived_card is not None:
            self.arrived_card.dismiss()

        def closed(card):
            if self.arrived_card is card:
                self.arrived_card = None

        self.arrived_card = Arrived(self.host, paths, name, closed)

    # --- экран ---
    def open(self, paths=(), errand=False, hide_after=False):
        self.wake()
        self.errand, self.hide_after = errand, hide_after
        if errand:
            self.files = []  # из меню отправляют именно выделенное
        self.add(paths)
        self.photo = self.avatar()
        self.setGeometry(self.host.rect())
        self.show()
        self.raise_()
        self.setFocus()
        pace.tune(self.timer).start()
        self.arrange()
        self.make_room(at_once=True)
        QTimer.singleShot(260, self, self.check_clip)  # после того как экран раскрылся

    def tune(self):
        """Окошко настроек точки Drop поверх радара."""
        if self.setup is None:
            self.setup = Setup(self)

    def tuck(self):
        if self.isHidden():
            return
        if self.setup:
            self.setup.dismiss()
        self.clip_card.hide()
        self.paste_sheet.hide()
        self.hide()
        if not self.sending:
            self.timer.stop()
            self.rest()
        self.host.setFocus()

    @staticmethod
    def avatar():
        """Своя аватарка из профиля или None: тогда в центре остаётся «ТЫ»."""
        try:
            return face.picture() if account.signed_in() else None
        except Exception:  # профиль не прочитался: просто «ТЫ»
            return None

    def corner(self):
        """Правый край строки заголовка и её середина: к ним садится «что дальше».
        Строка ниже кнопок окна, поэтому ничего не наезжает на «свернуть» и «закрыть»."""
        return QPoint(self.width() - SPOT[0], SPOT[1] + SPOT[3] // 2)

    def to_phone(self):
        files = [p for p in self.files if os.path.isfile(p)]
        self.tuck()
        self.phone.emit(files)

    def flip_always(self):
        self.host.set_option("nearby_always", not self.host.settings.get("nearby_always", True))
        self.arrange()

    def needs_access(self):
        return (os.name == "nt" and getattr(sys, "frozen", False)
                and self.host.settings.get("firewall_udp") != sys.executable)

    def allow(self):
        if bridge.allow_in_firewall():
            self.host.set_option("firewall_udp", sys.executable)
            self.host.set_option("firewall", sys.executable)
        self.arrange()

    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Что передать")
        self.add(paths)

    def add(self, paths):
        for path in paths:
            if os.path.exists(path) and path not in self.files:
                self.files.append(str(path))
        self.arrange()

    # --- ссылки и текст ---
    def check_clip(self):
        """A: в буфере ссылка или текст, которых ещё не предлагали, — карточка над полкой."""
        if self.isHidden() or not self.paste_sheet.isHidden():
            return
        offer = dropclip.offer_of(QGuiApplication.clipboard().mimeData())
        if not offer or offer[1] == self.clip_seen:
            return
        self.clip_seen = offer[1]
        if set(dropclip.from_text(offer[1])) & set(self.files):  # уже на полке
            return
        self.clip_card.offer(*offer)

    def clip_acted(self, key):
        if key == "add":
            self.add(dropclip.from_text(self.clip_card.body))
        self.clip_card.dismiss()

    def plus_menu(self):
        """B: «+» — файлы, ссылка или текст из буфера, свой текст."""
        offer = dropclip.offer_of(QGuiApplication.clipboard().mimeData())
        box = next((b for kind, b, _ in self.shelf.boxes() if kind == "add"), None)
        at = self.shelf.mapToGlobal(box.topLeft().toPoint()) if box else self.cursor().pos()
        picked = add_menu(self, at, offer[0] if offer else None)
        if picked == "files":
            self.browse()
        elif picked == "clip":
            self.paste_clip()
        elif picked == "write":
            self.paste_sheet.open("", "Написать текст")

    def paste_clip(self, data=None):
        """Ctrl+V: файлы — на полку; ссылка — сразу карточкой; текст — в лист для правки."""
        data = data or QGuiApplication.clipboard().mimeData()
        files = [u.toLocalFile() for u in data.urls() if u.isLocalFile()] if data.hasUrls() else []
        if files:
            return self.add(files)
        offer = dropclip.offer_of(data)
        if not offer:
            return
        self.clip_seen = offer[1]
        self.clip_card.dismiss()
        if offer[0] == "link":
            return self.add(dropclip.from_text(offer[1]))
        self.paste_sheet.open(offer[1])

    def drop(self, path):
        if path in self.files:
            self.files.remove(path)
        self.arrange()

    def bubble_at(self, point):
        return next((b for b in (self.phone_bubble, *self.bubbles.values())
                     if b.geometry().contains(point.toPoint())), None)

    def drag_at(self, point):
        under = self.bubble_at(point) if point is not None else None
        for bubble in (self.phone_bubble, *self.bubbles.values()):
            if bubble.lit != (bubble is under):
                bubble.lit = bubble is under
                bubble.update()

    def dropped(self, point, paths):
        target = self.bubble_at(point)
        self.drag_at(None)
        files = [p for p in paths if os.path.exists(p)]
        if target is None:
            return self.add(files)
        if target is self.phone_bubble:
            self.add(files)
            return self.to_phone()
        self.send(target.key, files)

    # --- отправка ---
    def send(self, key, files=None):
        files = list(files or self.files)
        peer = next((p for p in self.service.peers() if p["id"] == key), None)
        if not files:
            return self.browse()
        if not peer or key in self.sending:
            return
        self.sending.add(key)
        self.moved.emit(key, 0.0, "Жду согласия…")

        def job():
            last = [0.0]
            scratch = tempfile.mkdtemp(prefix="lovi-drop-")

            def step(share):
                if time.monotonic() - last[0] > .1 or share >= 1:
                    last[0] = time.monotonic()
                    self.moved.emit(key, share, f"Отправляю · {share:.0%}")

            try:
                if any(map(os.path.isdir, files)):
                    self.moved.emit(key, 0.0, "Жду: собираю папку…")
                nearby.send(peer, zipped(files, scratch), self.name(), step)
                self.moved.emit(key, 1.0, "Доставлено ✓")
            except nearby.Refused as problem:
                self.moved.emit(key, 0.0, str(problem).capitalize())
            except OSError:
                self.moved.emit(key, 0.0, "Файл не читается")
            finally:
                shutil.rmtree(scratch, ignore_errors=True)  # только свои временные архивы

        threading.Thread(target=job, daemon=True).start()

    def progress(self, key, share, text):
        bubble = self.bubbles.get(key)
        if bubble:
            bubble.share, bubble.status = share, text
            bubble.update()
        if not text.startswith(("Отправляю", "Жду")):
            self.sending.discard(key)
            if text.startswith("Доставлено"):
                self.host.set_option("nearby_last", key)
                if self.errand and not self.sending:
                    QTimer.singleShot(1200, self, self.finish_errand)
            if self.isHidden() and not self.sending:
                self.timer.stop()
                self.rest()

            def calm():
                found = self.bubbles.get(key)
                if found and key not in self.sending:
                    found.share, found.status = 0.0, ""
                    found.update()

            QTimer.singleShot(3500, self, calm)

    def finish_errand(self):
        if not self.errand or self.sending or self.isHidden():
            return
        hide, self.errand, self.files = self.hide_after, False, []
        self.tuck()
        if hide:
            self.host.hide()

    def favourite(self):
        """Кому уйдёт по Enter: прошлому получателю или единственному соседу."""
        last = self.host.settings.get("nearby_last")
        if last in self.bubbles:
            return last
        return next(iter(self.bubbles)) if len(self.bubbles) == 1 else None

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.files and self.favourite():
            return self.send(self.favourite())
        super().keyPressEvent(event)

    # --- расстановка ---
    def tick(self):
        if self.service and self.service.running:
            peers = {p["id"]: p for p in self.service.peers()[:len(SPOTS)]}
            gone = [k for k in self.bubbles if k not in peers and k not in self.sending]
            new = [k for k in peers if k not in self.bubbles]
            for key in gone:
                self.bubbles.pop(key).deleteLater()
            for key in new:
                peer = peers[key]
                bubble = Bubble(key, peer["name"], f"LOVI · {peer['os']}", peer["os"], self)
                bubble.clicked.connect(lambda _=False, key=key: self.send(key))
                self.bubbles[key] = bubble
                bubble.show()
            if gone or new:
                self.arrange()
        if self.isVisible():
            self.now = time.monotonic()
            self.always_btn.step(self.now)
            self.shelf.step(self.now)
            self.make_room()
            self.update()

    def make_room(self, at_once=False):
        """Кружок «что дальше» садится в правый край, а «Меня видно» отъезжает влево."""
        edge = self.corner().x() + 8
        for owner, name in (("after", "moon"),):
            badge = getattr(getattr(self.host, owner, None), name, None)
            if badge is not None and not badge.isHidden():
                edge = min(edge, badge.x())
        # шестерёнка в самом краю, маячок прижат к ней слева и раскрывается влево.
        # Плавно едет только сам край: тогда при раскрытии маячок не наезжает на шестерёнку
        now = getattr(self, "edge_now", edge)
        step = edge - now
        if not at_once and abs(step) > 1:
            step = max(1, abs(step) // 4) * (1 if step > 0 else -1)
        self.edge_now = now + step
        gear, beacon = self.tune_btn, self.always_btn
        top = beacon.y()
        gear.move(self.edge_now - 8 - gear.width(), top + (beacon.height() - gear.height()) // 2)
        beacon.move(gear.x() - 8 - beacon.width() + beacon.pad, top)

    def centre(self):
        return QPointF(self.width() / 2, self.height() / 2 - 14)

    def arrange(self):
        wide, high = self.width(), self.height()
        c = self.centre()
        rx, ry = min(310, wide / 2 - 80), min(190, high / 2 - 118)
        for bubble, (x, y) in zip((*self.bubbles.values(), self.phone_bubble),
                                  (*SPOTS[:len(self.bubbles)], PHONE_SPOT)):
            bubble.move(int(c.x() + x * rx - 66), int(c.y() + y * ry - 52))
        style = (f"QPushButton {{ background: {T['soft']}; color: {T['fg']}; border: none; "
                 "border-radius: 16px; min-height: 32px; padding: 0 16px; font-weight: 700; }")
        self.always_btn.sync(bool(self.host.settings.get("nearby_always", True)))
        self.always_btn.show()
        self.shelf.sync(self.files)
        self.shelf.show()
        corner = self.corner()
        self.always_btn.move(corner.x() - self.always_btn.width() + self.always_btn.pad,
                             corner.y() - self.always_btn.height() // 2)
        self.tune_btn.show()
        self.make_room(at_once=True)
        if self.setup:
            self.setup.setGeometry(self.rect())
            self.setup.raise_()
        if self.clip_card.isVisible():
            self.clip_card.place()
        if self.paste_sheet.isVisible():
            self.paste_sheet.place()
        self.allow_btn.setStyleSheet(style)
        self.allow_btn.adjustSize()
        self.allow_btn.setVisible(self.needs_access())
        self.allow_btn.move((wide - self.allow_btn.width()) // 2, high - 124)

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        radius = corner(self)
        shape = window_shape(self.rect(), radius)
        p.fillPath(shape, QColor(T["bg"]))
        p.setClipPath(shape)
        c = self.centre()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["line"]), 1))
        for r in (100, 180, 260):
            p.drawEllipse(c, r, r)
        for i in range(3):
            k = ((self.now - self.began) / 3 + i / 3) % 1
            ring = QColor(T["ac"])
            ring.setAlphaF(.55 * (1 - k))
            p.setPen(QPen(ring, 1.5))
            p.drawEllipse(c, 52 + 220 * k, 52 + 220 * k)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(c, 50, 50)
        if self.photo is not None:
            self.paint_photo(p, c)
        else:
            p.setPen(QColor(T["on"]))
            p.setFont(heading(17))
            p.drawText(QRectF(c.x() - 50, c.y() - 50, 100, 100), Qt.AlignCenter, "ТЫ")
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(24))
        left = SPOT[0] + SPOT[2] + 14  # заголовок рядом с «←», ниже кнопок окна
        p.drawText(QRectF(left, SPOT[1] - 4, 300, 30), Qt.AlignLeft | Qt.AlignVCenter, "Drop")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QRectF(left, SPOT[1] + 26, 360, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   f"Ты виден как «{self.name()}»")
        hint = ("Ищу компьютеры с LOVI в твоей сети…" if not self.bubbles
                else "Перетащи файл на кружок или нажми на него")
        favourite = self.favourite()
        if self.files and favourite:
            hint = f"Enter — отправить на «{self.bubbles[favourite].name}»"
        p.drawText(QRectF(0, c.y() + 62, self.width(), 20), Qt.AlignCenter, hint)

    def paint_photo(self, p, c):
        """Аватарка кружком на месте «ТЫ»: квадрат из середины снимка, тонкое кольцо акцента."""
        pix, r = self.photo, 46
        side = min(pix.width(), pix.height())
        source = QRectF((pix.width() - side) / 2, (pix.height() - side) / 2, side, side)
        target = QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r)
        circle = QPainterPath()
        circle.addEllipse(target)
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setClipPath(circle, Qt.IntersectClip)
        p.drawPixmap(target, pix, source)
        p.restore()
