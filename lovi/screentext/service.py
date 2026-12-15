"""Захват куска экрана, горячая клавиша и связь с LOVI AI."""
import threading

from PySide6.QtCore import QObject, QPoint, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..dictate import keys
from ..parts import font
from ..widgets import T
from . import engine
from .card import Card

COMBOS = {"ctrl_alt_t": ("Ctrl + Alt + T", (0x11, 0x12), ord("T")),
          "f8": ("F8", (), 0x77),
          "off": ("Выкл", (), 0)}
# своё сочетание («custom:ctrl+alt:T») разбирает общий модуль клавиш, как у «Диктовки везде»
MODS, MAC_KEYS, custom, from_qt = keys.MODS, keys.MAC_KEYS, keys.custom, keys.from_qt


def entry(combo):
    return keys.entry(combo, COMBOS)


class Hotkey(keys.Hotkey):
    table = COMBOS

    def pynput(self):
        try:
            from pynput import keyboard
        except ImportError:
            return
        sets = {"ctrl": {keyboard.Key.ctrl, keyboard.Key.ctrl_l, keyboard.Key.ctrl_r},
                "alt": {keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r,
                        getattr(keyboard.Key, "alt_gr", keyboard.Key.alt)},
                "shift": {keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r},
                "win": {keyboard.Key.cmd, keyboard.Key.cmd_l, keyboard.Key.cmd_r}}
        if self.combo == "f8":
            need, token = [], "F8"
        elif self.combo == "ctrl_alt_t":
            need, token = ["ctrl", "alt"], "T"
        else:
            _, mods, token = self.combo.split(":", 2)
            need = [m for m in mods.split("+") if m]
        held = set()

        def matches(key):
            if token == "SPACE":
                return key == keyboard.Key.space
            if token.startswith("F") and token[1:].isdigit():
                return key == getattr(keyboard.Key, token.lower(), None)
            return getattr(key, "vk", None) == MAC_KEYS.get(token)   # буква по месту, не по раскладке

        def press(key):
            held.add(key)
            if matches(key) and all(held & sets[m] for m in need):
                self.pressed.emit()

        self.listener = keyboard.Listener(on_press=press, on_release=held.discard)
        self.listener.daemon = True
        self.listener.start()
        self.working = True


class Picker(QWidget):
    """Замороженный снимок одного экрана с затемнением: обведи кусок."""
    picked = Signal(object)   # QImage или None

    def __init__(self, screen, shot):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.shot, self.origin, self.box = shot, None, QRect()
        self.setCursor(Qt.CrossCursor)
        self.setGeometry(screen.geometry())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.picked.emit(None)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            return self.picked.emit(None)
        self.origin = event.position().toPoint()
        self.box = QRect(self.origin, self.origin)
        self.update()

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            self.box = QRect(self.origin, event.position().toPoint()).normalized() \
                .intersected(self.rect())
            self.update()

    def mouseReleaseEvent(self, _):
        if self.origin is None:
            return
        self.origin = None
        if self.box.width() >= 16 and self.box.height() >= 10:
            self.picked.emit(self.crop(self.box))
        else:
            self.box = QRect()
            self.update()

    def crop(self, box):
        k = self.shot.width() / max(1, self.width())   # на экранах с масштабом точек больше
        image = self.shot.copy(QRect(round(box.x() * k), round(box.y() * k),
                                     round(box.width() * k), round(box.height() * k))).toImage()
        image.setDevicePixelRatio(1)
        return image

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.drawPixmap(self.rect(), self.shot)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        if not self.box.isNull():
            hole = QPainterPath()
            hole.addRoundedRect(QRectF(self.box), 10, 10)
            shade = shade.subtracted(hole)
        p.fillPath(shade, QColor(13, 12, 10, 125))
        if not self.box.isNull():
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawRoundedRect(QRectF(self.box), 10, 10)
            return
        pill = QRectF(self.width() / 2 - 190, 28, 380, 42)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(pill, 21, 21)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(pill, Qt.AlignCenter, "Обведи область с текстом · Esc — отмена")


class ScreenText(QObject):
    done = Signal(int, str, object, str)    # заказ, текст, QR, ошибка
    step = Signal(int, float, str)

    def __init__(self, host):
        super().__init__(host)
        self.host = host
        self.pickers, self.card, self.order = [], None, 0
        self.then, self.hid, self.image = None, False, None
        self.hotkey = Hotkey(self)
        self.hotkey.pressed.connect(lambda: self.capture())
        self.done.connect(self.finished)
        self.step.connect(self.progress)

    def apply_hotkey(self):
        """Клавиша из настроек; пока человек не открывал инструмент — не слушаем."""
        combo = self.host.settings.get("screentext_key", "")
        self.hotkey.stop()
        if combo != "off" and entry(combo):
            self.hotkey.choose(combo)
            return self.hotkey.start()
        return False

    # --- захват ---
    def capture(self, then=None, hide_app=False):
        """then(текст, qr, картинка) — ответ нужен разговору; иначе покажем карточку."""
        if self.pickers:
            return
        self.then = then
        if self.card:
            self.card.dismiss()
        self.hid = hide_app and self.host.isVisible() and not self.host.isMinimized()
        if self.hid:
            self.host.showMinimized()
        QTimer.singleShot(320 if self.hid else 60, self.freeze)

    def freeze(self):
        for screen in QGuiApplication.screens():
            shot = screen.grabWindow(0)
            if shot.isNull():
                continue
            picker = Picker(screen, shot)
            picker.picked.connect(self.picked)
            self.pickers.append(picker)
            picker.show()
            picker.raise_()
        if not self.pickers:
            self.restore()
            return self.fail("система не дала снять экран")
        self.pickers[0].activateWindow()
        self.pickers[0].setFocus()

    def close_pickers(self):
        spot = self.pickers[0].geometry().center() if self.pickers else None
        sender = self.sender()
        if isinstance(sender, Picker):
            spot = sender.geometry().center()
        for picker in self.pickers:
            picker.hide()
            picker.deleteLater()
        self.pickers = []
        return spot

    def restore(self):
        if self.hid:
            self.host.showNormal()
            self.host.activateWindow()
        self.hid = False

    def picked(self, image):
        spot = self.close_pickers()
        then = self.then
        if image is None:
            self.restore()
            if then:
                then(None, [], None)
            return
        if then:
            self.restore()
        self.hid = False
        self.recognize(image, spot)

    def ensure_card(self):
        if self.card is None:
            self.card = Card()
            self.card.again.connect(lambda: self.capture())
            self.card.to_chat.connect(self.send_chat)
        return self.card

    def recognize(self, image, spot=None):
        self.order += 1
        order, settings = self.order, dict(self.host.settings)
        self.image = image if isinstance(image, QImage) else None
        if not self.then:
            card = self.ensure_card()
            card.spot, card.busy = spot or QPoint(0, 0), False
            card.working("Читаю")

        def job():
            try:
                text, codes = engine.recognize(
                    image, settings, lambda share, caption="": self.step.emit(order, share, caption))
                self.done.emit(order, text, codes, "")
            except engine.Failed as problem:
                self.done.emit(order, "", [], str(problem))
            except Exception as problem:   # непредвиденное тоже должно дойти до человека
                self.done.emit(order, "", [], f"распознавание сорвалось: {problem}")

        threading.Thread(target=job, daemon=True).start()

    def progress(self, order, share, caption):
        if order != self.order:
            return
        chat = getattr(self.then, "__self__", None)
        if chat is not None:    # ждёт разговор: ход дела виден в нём
            chat.status_line.setText(f"{caption} · {share * 100:.0f}%" if share < 1 else caption)
        elif self.card and self.card.busy:
            self.card.working(caption, share)

    def finished(self, order, text, codes, error):
        if order != self.order:
            return
        then, self.then = self.then, None
        if then:
            return then(text, codes, self.image, error) if error else then(text, codes, self.image)
        if error:
            return self.ensure_card().fail(error)
        self.ensure_card().result(text, codes, bool(self.host.settings.get("screentext_copy", True)))

    def fail(self, reason):
        then, self.then = self.then, None
        if then:
            return then("", [], None, reason)
        card = self.ensure_card()
        card.spot = None
        card.fail(reason)

    # --- LOVI AI ---
    def send_chat(self, text):
        """Кнопка «В AI»: окно вперёд, текст с картинкой уже в разговоре."""
        host = self.host
        host.wake()
        host.switch_tab(0)
        page = host.tools.page
        if page is not None and hasattr(page, "screen_reply"):
            page.screen_ask()
            page.screen_reply(text, [], self.image)


def shared(host):
    if getattr(host, "screentext", None) is None:
        host.screentext = ScreenText(host)
    return host.screentext
