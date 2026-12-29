"""Полка: капсула закреплённых инструментов над полем поиска. Закрепить можно булавкой, рукой или правой кнопкой."""
from PySide6.QtCore import QEasingCurve, QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QWidget

from . import tips
from .haze import puff
from .home import Lively, draw_thing
from .hotkey import art
from .parts import font
from .smart import halt
from .widgets import T, animate, reduced_motion

KEY, MOST = "pinned", 8
HIGH, CELL, STEP, PAD = 54, 44, 46, 5
GAP = 12                    # до поля поиска
DROP = "Отпусти здесь, чтобы закрепить"
SEEN, TOLD = "pin_seen", "pin_told"      # сколько раз открывали инструменты; подсказку уже показали
OFTEN = 2                                # со второго раза предлагаем закрепить: однажды за всё время, на весь LOVI


class Spot(Lively):
    """Закреплённый инструмент: значок, под мышкой крестик."""
    carried = Signal(QPointF)
    let_go = Signal(QPointF)
    menu_asked = Signal(object)
    dropped = Signal()               # нажали крестик

    def __init__(self, key, name, parent):
        super().__init__(key, name, parent)
        self.faint, self.pressed_at, self.pulling, self.over = 0.0, None, False, False
        self.setFixedSize(CELL, CELL)
        self.setToolTip(name)
        self.setMouseTracking(True)
        tips.own(self)

    def cross(self):
        return QRectF(CELL - 17, 0, 17, 17)

    def fade(self, value):
        self.faint = value
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pressed_at, self.pulling = event.position(), False
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.pressed_at is None or not event.buttons() & Qt.LeftButton:
            if self.cross().contains(at) != self.over:
                self.over = not self.over
                self.setToolTip("Открепить" if self.over else self.name)
                self.update()
            return
        if not self.pulling and (at - self.pressed_at).manhattanLength() > 8:
            self.pulling = True
            self.setDown(False)
        if self.pulling:
            self.carried.emit(QPointF(self.mapTo(self.parent().parent(), at)))

    def mouseReleaseEvent(self, event):
        start, pulling, self.pressed_at, self.pulling = self.pressed_at, self.pulling, None, False
        if event.button() == Qt.LeftButton and pulling:
            self.setDown(False)
            self.lean(0)
            return self.let_go.emit(QPointF(self.mapTo(self.parent().parent(), event.position())))
        if start is not None and self.cross().contains(start) and self.cross().contains(event.position()):
            self.setDown(False)
            return self.dropped.emit()
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event):
        self.menu_asked.emit(event.globalPos())

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            return self.dropped.emit()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = self.canvas()
        k = max(0.0, min(1.3, self.glow))
        p.setOpacity(1 - self.faint)
        p.setPen(Qt.NoPen)
        if k:
            back = QColor(T["soft"])
            back.setAlphaF(min(1.0, k))
            p.setBrush(back)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 21, 21)
        size = 28 + 2.5 * k
        c = QRectF(self.rect()).center()
        draw_thing(p, self.key, QRectF(c.x() - size / 2, c.y() - size / 2 - k, size, size))
        if k > .5 and self.underMouse() and not self.pulling:
            box = self.cross().adjusted(.5, .5, -.5, -.5)
            p.setBrush(QColor(T["ac"] if self.over else T["fg"]))
            p.drawEllipse(box)
            p.setPen(QPen(QColor(T["on"] if self.over else T["bg"]), 1.6, Qt.SolidLine, Qt.RoundCap))
            m = box.center()
            p.drawLine(m + QPointF(-2.7, -2.7), m + QPointF(2.7, 2.7))
            p.drawLine(m + QPointF(2.7, -2.7), m + QPointF(-2.7, 2.7))


class Dock(QWidget):
    """Сама капсула. Пустая видна, только пока к ней тянут карточку."""

    def __init__(self, parent):
        super().__init__(parent)
        self.spots, self.words, self.hot = [], "", False
        self.move_, self.t, self.anim = None, 1.0, None

    def appear(self, on):
        """Пустая не выскакивает, а проступает и чуть поднимается; уходит так же мягко."""
        if on == (self.isVisible() and self.t_goal > 0):
            return
        self.t_goal = float(on)
        halt(self.anim)
        full, self.full = getattr(self, "full", False), bool(self.spots)
        if self.spots or full or reduced_motion():          # со значками капсула уже на экране, а последний уходит дымкой сам
            self.t = 1.0
            return self.setVisible(on)
        if on and not self.isVisible():
            self.t = 0.0
            self.show()
        self.anim = animate(self, self.t, float(on), 340 if on else 200, self.go, QEasingCurve.OutCubic if on else QEasingCurve.InOutSine, None if on else self.gone)

    t_goal = 0.0

    def go(self, value):
        self.t = value
        self.update()

    def gone(self):
        if self.t_goal == 0:
            self.hide()
            self.t = 1.0

    def wide(self, count):
        if count:
            return count * STEP - (STEP - CELL) + 2 * PAD
        from PySide6.QtGui import QFontMetrics
        return QFontMetrics(font(12)).horizontalAdvance(self.words) + 48

    def paintEvent(self, _):
        p = tidy(self)
        if self.t < 1 and not self.spots:
            p.setOpacity(self.t)
            c = QRectF(self.rect()).center()
            k = .9 + .1 * self.t
            p.translate(c.x(), c.y() + (1 - self.t) * 10)
            p.scale(k, k)
            p.translate(-c)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.spots or self.hot:
            p.setPen(QPen(QColor(T["ac" if self.hot else "line"]), 2 if self.hot else 1))
            p.setBrush(QColor(T["card"]))
        else:
            p.setPen(QPen(QColor(T["line"]), 1.6, Qt.DashLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        if not self.spots:
            p.setPen(QColor(T["fg" if self.hot else "mu"]))
            p.setFont(font(12))
            p.drawText(box, Qt.AlignCenter, self.words)


def tidy(widget):
    from .toolparts import painter
    return painter(widget)


class Offer(QWidget):
    """Подсказка на месте дока: «Снова QR-код? Можно держать здесь». Одна за всё время."""
    LIFE = 14_000

    def __init__(self, pins, key, name):
        from .hotkey.panel import Flat
        super().__init__(pins.box)
        self.pins, self.key, self.t, self.anim, self.gone = pins, key, 0.0, None, False
        self.words = f"Снова {name}? Можно держать здесь"
        self.yes, self.no = Flat("Закрепить", "pin", True, self.agree, 40), Flat("", "x", slot=self.leave, high=40)
        self.no.setToolTip("Не надо")
        self.no.setAccessibleName("Не надо")
        for item in (self.yes, self.no):
            item.setParent(self)
        self.setAccessibleName(self.words)
        self.life = QTimer(self)
        self.life.setSingleShot(True)
        self.life.setInterval(self.LIFE)
        self.life.timeout.connect(self.fade)
        self.place()
        self.show()
        self.raise_()
        self.life.start()
        self.rise(1.0)

    def place(self):
        from PySide6.QtGui import QFontMetrics
        say = QFontMetrics(font(13)).horizontalAdvance(self.words) + 6
        wide = 56 + say + 12 + self.yes.width() + 4 + 40 + 7
        self.home = QRect((self.pins.box.width() - wide) // 2, self.pins.box.ask.y() - GAP - HIGH, wide, HIGH)
        self.setGeometry(self.home.translated(0, round((1 - self.t) * 18)))
        self.no.move(wide - 47, 7)
        self.yes.move(self.no.x() - 4 - self.yes.width(), 7)

    def rise(self, to, done=None):
        from .smart import halt
        halt(self.anim)
        if reduced_motion():
            self.step(to)
            return done and done()
        self.anim = animate(self, self.t, to, 420 if to else 220, self.step, QEasingCurve.OutBack if to else QEasingCurve.InCubic, done)

    def step(self, value):
        self.t = value
        self.move(self.home.x(), self.home.y() + round((1 - value) * 18))
        self.yes.setVisible(value > .55)
        self.no.setVisible(value > .55)
        self.update()

    def fade(self):
        if self.underMouse():                      # человек читает или уже тянется к кнопке
            return self.life.start()
        self.leave()

    def leave(self):
        if not self.gone:
            self.gone = True
            self.life.stop()
            self.pins.offer = None
            self.rise(0.0, lambda: (self.hide(), self.deleteLater()))

    def agree(self):
        if not self.gone:
            start = QPointF(self.geometry().topLeft()) + QPointF(30, HIGH / 2)
            self.gone, self.pins.offer = True, None
            self.life.stop()
            self.hide()
            self.deleteLater()
            self.pins.add(self.key, start)

    def paintEvent(self, _):
        p = tidy(self)
        p.setOpacity(max(0.0, min(1.0, self.t)))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        draw_thing(p, self.key, QRectF(16, HIGH / 2 - 14, 28, 28))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(56, 0, self.yes.x() - 60, HIGH), Qt.AlignLeft | Qt.AlignVCenter, self.words)


class Flight(QWidget):
    """Предмет инструмента: едет за рукой или сам улетает в док."""

    def __init__(self, parent, key):
        super().__init__(parent)
        self.key, self.held = key, True
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.resize(64, 64)

    def put(self, at):
        self.move(round(at.x() - 32), round(at.y() - 32))

    def paintEvent(self, _):
        p = tidy(self)
        if self.held:
            p.setPen(Qt.NoPen)
            for grow, alpha in ((5, 12), (3, 18)):
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(QRectF(6 - grow, 8 - grow, 52 + 2 * grow, 52 + 2 * grow), 18 + grow, 18 + grow)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(QRectF(6, 6, 52, 52), 18, 18)
        draw_thing(p, self.key, QRectF(15, 15, 34, 34))


class Pins(QObject):
    """Что закреплено и как туда попадает. box — витрина (Toolbox)."""

    def __init__(self, box):
        super().__init__(box)
        self.box = box
        self.dock = Dock(box)
        self.dock.hide()
        self.flight = self.carried = self.offer = None
        self.ripe = ""                       # какой инструмент предложить закрепить, когда вернутся на витрину
        self.pause = QTimer(self)
        self.pause.setSingleShot(True)
        self.pause.setInterval(650)
        self.pause.timeout.connect(self.tell)
        self.fill()

    def names(self):
        known = {card.key for card in self.box.cards if not card.soon}
        return [k for k in self.box.host.settings.get(KEY, []) if k in known]

    def save(self, keys):
        self.box.host.set_option(KEY, list(keys))
        self.fill()
        self.place(True)

    def fill(self):
        """Кнопки дока и булавки на карточках — по списку."""
        keys = self.names()
        cards = {card.key: card for card in self.box.cards}
        for key, card in cards.items():
            card.set_pinned(key in keys)
        old = {spot.key: spot for spot in self.dock.spots}
        if self.dock.isVisible():
            if old and not keys:                 # ушёл последний: тает вся капсула
                puff(self.dock, quick=True, clear=True)
            elif keys:
                for key in old.keys() - set(keys):
                    puff(old[key], quick=True, clear=True)
        self.dock.spots = []
        for key in keys:
            spot = old.pop(key, None)
            if spot is None:
                spot = Spot(key, cards[key].name, self.dock)
                spot.clicked.connect(lambda _=False, key=key: self.box.press_card(key))
                spot.dropped.connect(lambda key=key: self.remove(key))
                spot.carried.connect(lambda at, spot=spot: self.carry(spot, at))
                spot.let_go.connect(lambda at, spot=spot: self.drop(spot, at))
                spot.menu_asked.connect(lambda at, spot=spot: self.menu(spot, at))
                spot.fresh = True
                spot.show()
            self.dock.spots.append(spot)
        for spot in old.values():
            spot.hide()
            spot.deleteLater()

    # --- подсказка, одна за всё время ---
    def visited(self, key):
        """Открыли инструмент. Второй раз тот же, а в доке пусто — на витрине предложим закрепить."""
        kept = self.box.host.settings
        if kept.get(TOLD) or kept.get(KEY):
            return
        key = {"lphoto": "viewphoto"}.get(key, key)
        if not any(card.key == key and not card.soon for card in self.box.cards):
            return
        seen = dict(kept.get(SEEN) or {})
        seen[key] = int(seen.get(key, 0)) + 1
        self.box.host.set_option(SEEN, seen)
        if seen[key] >= OFTEN:
            self.ripe = key

    def calm(self):
        """Человек стоит на витрине и ничего не тянет и не ищет."""
        return self.box.showing() and self.box.isVisible() and self.carried is None and not (self.box.waiting or self.box.query())

    def tell(self):
        key, self.ripe = self.ripe if self.calm() else "", "" if self.calm() else self.ripe
        kept = self.box.host.settings
        if not key or kept.get(TOLD) or kept.get(KEY):
            return
        self.box.host.set_option(TOLD, True)         # показали: больше никогда, что бы ни ответили
        self.offer = Offer(self, key, next(card.name for card in self.box.cards if card.key == key))

    # --- место ---
    def area(self, count=None):
        count = len(self.dock.spots) if count is None else count
        wide = self.dock.wide(count)
        return QRect((self.box.width() - wide) // 2, self.box.ask.y() - GAP - HIGH, wide, HIGH)

    def place(self, smooth=False):
        """Капсула по центру над поиском; при правке плавно растёт, соседи расступаются."""
        self.box.make_room(smooth)
        dock = self.dock
        dock.words = DROP
        dock.appear(self.box.showing() and bool(dock.spots or self.carried is not None))
        if self.offer is not None:
            self.offer.place() if self.calm() and not dock.spots else self.offer.leave()
        elif self.ripe and self.calm() and not self.pause.isActive():
            self.pause.start()
        if dock.move_ is not None:
            dock.move_.stop()
            dock.move_ = None
        a, b = QRectF(dock.geometry()), QRectF(self.area())
        moves = []
        for n, spot in enumerate(dock.spots):
            goal = PAD + n * STEP
            moves.append((spot, goal if spot.fresh else spot.x() + a.x() - b.x(), goal))
            spot.fresh = False

        def step(t):
            box = QRectF(a.x() + (b.x() - a.x()) * t, b.y(), a.width() + (b.width() - a.width()) * t, b.height())
            dock.setGeometry(box.toRect())
            for spot, start, goal in moves:      # место на экране едет ровно, а не вместе с краем капсулы
                spot.move(round(start + (goal - start) * t + b.x() - box.x()), PAD)
            dock.update()
        if smooth and dock.isVisible() and not reduced_motion():
            step(0.0)
            dock.move_ = animate(dock, 0.0, 1.0, 260, step, done=lambda: setattr(dock, "move_", None))
        else:
            step(1.0)

    # --- закрепить и открепить ---
    def toggle(self, card):
        self.remove(card.key) if card.key in self.names() else self.add(card.key, QPointF(card.geometry().topLeft()) + QPointF(32, card.height() / 2))

    def add(self, key, start, at=None):
        keys = self.names()
        if key in keys or len(keys) >= MOST:
            self.lose()
            self.place(True)
            return self.box.say("Уже закреплён" if key in keys else f"На полке уже {MOST} инструментов: сначала убери один")
        self.box.frost.thaw(key)             # закрепил убранное — значит нужно: возвращаем на витрину
        keys.insert(len(keys) if at is None else at, key)
        self.save(keys)
        spot = next(s for s in self.dock.spots if s.key == key)
        spot.fade(1.0)
        self.fly(spot, start, keys.index(key))

    def remove(self, key):
        self.save([k for k in self.names() if k != key])

    def fly(self, spot, start, n):
        def landed():
            try:
                spot.fade(0.0)
                animate(spot, 1.3, 0.0, 420, spot.step)
            except RuntimeError:             # пока летел, его уже открепили
                pass
        if reduced_motion() or not self.box.isVisible():
            self.lose()
            return landed()
        item = self.flight or Flight(self.box, spot.key)
        self.flight = None
        item.held = False
        area = self.area()
        goal = QPointF(area.x() + PAD + n * STEP + CELL / 2, area.y() + HIGH / 2)
        bend = QPointF((start.x() + goal.x()) / 2, min(start.y(), goal.y()) - 50)

        def end():
            item.hide()
            item.deleteLater()
            landed()
        fly = lambda t: item.put(start * (1 - t) ** 2 + bend * (2 * t * (1 - t)) + goal * t * t)
        fly(0.0)
        item.show()
        item.raise_()
        animate(item, 0.0, 1.0, 460, fly, done=end)

    # --- рукой ---
    def carry(self, item, at):
        """Тянут карточку или значок дока; at — место мыши на витрине."""
        if self.carried is None:
            self.carried = item
            self.flight = Flight(self.box, item.key)
            self.flight.show()
            if isinstance(item, Spot):
                item.fade(.75)
            self.place(True)
            self.flight.raise_()
        self.flight.put(at)
        over = self.over(at)
        if isinstance(item, Spot):
            if over:
                keys = self.names()
                to = self.slot(at, len(keys) - 1)
                if keys.index(item.key) != to:
                    keys.insert(to, keys.pop(keys.index(item.key)))
                    self.save(keys)
        elif over != self.dock.hot:
            self.dock.hot = over
            self.dock.update()

    def over(self, at):
        return QRectF(self.area()).adjusted(-60, -40, 60, 30).contains(at)

    def slot(self, at, last):
        return max(0, min(last, int((at.x() - self.area().x() - PAD) // STEP)))

    def drop(self, item, at):
        self.carried, self.dock.hot = None, False
        over = self.over(at)
        if not isinstance(item, Spot):
            if over:
                count = len(self.names())
                return self.add(item.key, at, self.slot(at, count) if count else None)
            self.lose()
            return self.place(True)
        if over:
            n = self.names().index(item.key)
            item.fade(1.0)
            return self.fly(item, at, n)
        self.lose()
        self.remove(item.key)                # вытащили из дока
        self.box.say(f"{item.name}: открепил")

    def lose(self):
        if self.flight:
            self.flight.hide()
            self.flight.deleteLater()
            self.flight = None

    def halt(self):
        """Витрину закрыли на полпути."""
        if isinstance(self.carried, Spot):
            self.carried.fade(0.0)
        self.carried, self.dock.hot = None, False
        self.lose()

    # --- правая кнопка ---
    def menu(self, item, at):
        from .studio import menu
        inside = item.key in self.names()
        sign = lambda name: (lambda p, rect, colour: art.sign(p, name, rect, colour))
        flip = (lambda: self.remove(item.key)) if inside else (lambda: self.toggle(item))
        entries = [("Открыть", lambda: self.box.press_card(item.key), sign("app")),
                   ("Открепить" if inside else "Закрепить", flip, sign("x" if inside else "pin"))]
        frost = self.box.frost
        if item.key in frost.known:
            if frost.hidden(item.key):
                entries.append(("Вернуть на витрину", lambda: frost.thaw(item.key), sign("eyeon")))
            else:
                entries.append(("Скрыть", lambda: frost.hide(item.key), sign("eye")))
        box = menu(self.box.window(), entries)
        box.popup(at)
        return box
