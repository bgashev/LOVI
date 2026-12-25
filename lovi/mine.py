"""«Моё»: маленькая папка под основными. В неё закрепляют инструменты булавкой, рукой или правой кнопкой."""
from PySide6.QtCore import QObject, QPointF, QRectF, QSizeF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QWidget

from .home import FOLDER_ROOM, Folder, draw_thing, glass_folder
from .hotkey import art
from .parts import font
from .widgets import T, animate, reduced_motion

KEY, NAME, MOST = "mine", "Моё", 9
WIDE, HIGH = 92, 114        # место папки; сама папка на треть меньше основных
HINT = "Наведи на любой инструмент и нажми булавку"


class MineFolder(Folder):
    """Та же стеклянная папка, но меньше: выглядывают первые три закреплённых."""

    def __init__(self, parent):
        super().__init__(KEY, NAME, 0, parent)
        self.inside, self.ring = (), 0.0

    def fill(self, keys):
        self.inside, self.count = tuple(keys[:3]), len(keys)
        self.setToolTip(f"{NAME}: {self.count}" if keys else HINT)
        self.update()

    def glowing(self, on):
        """Над папкой держат инструмент: край загорается."""
        if on != bool(self.ring):
            self.ring = float(on)
            self.lean(1.0 if on else 0.0)

    def gulp(self):
        animate(self, 1.35, 0.0, 420, self.step)

    def paintEvent(self, _):
        p = self.canvas()
        k = 84 / 126
        p.save()
        p.translate((self.width() - 84) / 2, 18)
        p.scale(k, k)
        p.setRenderHint(p.RenderHint.SmoothPixmapTransform)
        left, top, wide, high = FOLDER_ROOM
        p.drawImage(QRectF(-left, -top, wide, high), glass_folder(KEY, self.glow, self.inside))
        if self.ring:
            p.setPen(QPen(QColor(T["ac"]), 3))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(0, 56, 126, 52), 14, 14)
        p.restore()
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(0, self.height() - 22, self.width(), 20), Qt.AlignCenter, self.name)


class Flight(QWidget):
    """Предмет инструмента: едет за рукой или сам улетает в папку."""

    def __init__(self, parent, key):
        super().__init__(parent)
        self.key, self.held = key, True
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.resize(64, 64)

    def put(self, at):
        self.move(round(at.x() - 32), round(at.y() - 32))

    def paintEvent(self, _):
        from .toolparts import painter
        p = painter(self)
        if self.held:
            p.setPen(Qt.NoPen)
            for grow, alpha in ((5, 12), (3, 18)):
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(QRectF(6 - grow, 8 - grow, 52 + 2 * grow, 52 + 2 * grow), 18 + grow, 18 + grow)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(QRectF(6, 6, 52, 52), 18, 18)
        draw_thing(p, self.key, QRectF(14, 14, 36, 36))


class Mine(QObject):
    """Что закреплено и как туда попадает. box — витрина (Toolbox)."""

    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.folder = MineFolder(box)
        self.folder.clicked.connect(lambda _=False: box.enter(KEY))
        self.peek = MineFolder(box)          # выглядывает снизу внутри разделов, пока закрепляют
        self.peek.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.peek.hide()
        self.flight = self.carried = None
        self.show_state()

    def names(self):
        known = {card.key for card in self.box.cards if not card.soon}
        return [k for k in self.box.host.settings.get(KEY, []) if k in known]

    def save(self, keys):
        self.box.host.set_option(KEY, list(keys))
        self.show_state()

    def show_state(self):
        keys = self.names()
        for card in self.box.cards:
            card.set_pinned(card.key in keys)
        self.folder.fill(keys)
        self.peek.fill(keys)

    # --- закрепить и убрать ---
    def toggle(self, card):
        self.remove(card.key) if card.key in self.names() else self.add(card.key, QPointF(card.geometry().topLeft()) + QPointF(32, card.height() / 2))

    def add(self, key, start):
        keys = self.names()
        if key in keys or len(keys) >= MOST:
            self.lose()
            self.hide_peek()
        if key in keys:
            return self.box.say(f"Уже лежит в «{NAME}»")
        if len(keys) >= MOST:
            return self.box.say(f"В «{NAME}» уже {MOST} инструментов: сначала убери один")
        self.show_peek()
        self.fly(key, start, lambda: self.landed([*keys, key]))

    def landed(self, keys):
        self.save(keys)
        self.peek.gulp()
        animate(self, 0.0, 1.0, 900, lambda _: None, done=self.hide_peek)

    def remove(self, key):
        self.save([k for k in self.names() if k != key])
        if self.box.group == KEY:
            self.box.arrange()
            self.box.update()

    def fly(self, key, start, done):
        if reduced_motion() or not self.box.isVisible():
            return done()
        item = self.flight or Flight(self.box, key)
        self.flight = None
        item.held = False
        goal = QPointF(self.spot().center()) + QPointF(0, -8)
        bend = QPointF((start.x() + goal.x()) / 2, min(start.y(), goal.y()) - 60)

        def step(t):
            item.put(start * (1 - t) ** 2 + bend * (2 * t * (1 - t)) + goal * t * t)

        def end():
            item.hide()
            item.deleteLater()
            done()
        step(0.0)
        item.show()
        item.raise_()
        animate(item, 0.0, 1.0, 480, step, done=end)

    # --- папка снизу ---
    def spot(self):
        box = self.box
        return QRectF((box.width() - WIDE) / 2, box.ask.y() - HIGH - 6, WIDE, HIGH)

    def show_peek(self):
        if self.peek.isVisible():
            return
        spot = self.spot().toRect()
        self.peek.setGeometry(spot.translated(0, 40))
        self.peek.show()
        self.peek.raise_()
        self.box.ask.raise_()
        animate(self.peek, 40.0, 0.0, 260, lambda v: self.peek.move(spot.x(), spot.y() + round(v)))

    def hide_peek(self):
        if self.peek.isVisible() and self.carried is None:
            y = self.peek.y()
            animate(self.peek, 0.0, 130.0, 260, lambda v: self.peek.move(self.peek.x(), y + round(v)), done=self.peek.hide)

    # --- рукой ---
    def carry(self, card, at):
        """Карточку тянут; at — место мыши на витрине."""
        if self.carried is None:
            self.carried = card
            self.flight = Flight(self.box, card.key)
            self.flight.show()
            self.flight.raise_()
            if self.box.group != KEY:
                self.show_peek()
        self.flight.put(at)
        if self.box.group == KEY:
            return self.sort(card, at)
        self.peek.glowing(self.over(at))

    def over(self, at):
        return self.spot().adjusted(-50, -40, 50, 40).contains(at)

    def sort(self, card, at):
        """Внутри «Моё» карточки меняются местами."""
        keys = self.names()
        to = next((k.key for k in self.box.shown() if QRectF(QPointF(k.home), QSizeF(k.size())).contains(at)), None)   # по местам, а не по едущим карточкам
        if to and to != card.key:
            keys.insert(keys.index(to), keys.pop(keys.index(card.key)))
            self.save(keys)
            before = {c: c.pos() for c in self.box.shown()}
            self.box.arrange()
            for one, was in before.items():
                if one.home != was:
                    animate(one, was, one.home, 200, one.move)

    def drop(self, card, at):
        self.carried = None
        self.peek.glowing(False)
        flight = self.flight
        if self.box.group != KEY and self.over(at):
            return self.add(card.key, at)
        self.lose()
        self.hide_peek()
        if self.box.group == KEY and flight:
            area = None
            for one in self.box.shown():
                area = one.geometry() if area is None else area.united(one.geometry())
            if area and not area.adjusted(-60, -50, 60, 50).contains(at.toPoint()):
                self.remove(card.key)
                self.box.say(f"{card.name}: убрал из «{NAME}»")

    def lose(self):
        if self.flight:
            self.flight.hide()
            self.flight.deleteLater()
            self.flight = None

    def halt(self):
        """Витрину закрыли на полпути."""
        self.carried = None
        self.lose()
        self.peek.hide()

    # --- правая кнопка ---
    def menu(self, card, at):
        from .studio import menu
        inside = card.key in self.names()
        sign = lambda name: (lambda p, rect, colour: art.sign(p, name, rect, colour))
        box = menu(self.box.window(), [("Открыть", lambda: self.box.press_card(card.key), sign("app")),
                                       (f"Убрать из «{NAME}»" if inside else f"Закрепить в «{NAME}»", lambda: self.toggle(card), sign("x" if inside else "pin"))])
        box.popup(at)
        return box
