"""Модели «По задачам»: три набора — LOVI AI, Фото, Звук. Набор раскрывается по нажатию и качается одной кнопкой.
Внутри строки: сама строка — полоса загрузки, одна круглая кнопка меняется по ходу дела,
«Точно удалить?» спрашиваем прямо в строке, а удалённая строка рассыпается в пыль."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .. import pace, tips, voiceparts
from ..dust import Dust
from ..hotkey import art
from ..studio import face, rounded, text
from ..toolparts import blend
from ..voiceparts import cool
from ..widgets import Knobs, T, reduced_motion
from .kit import glass_switch

LEFT = Qt.AlignLeft | Qt.AlignVCenter
RIGHT = Qt.AlignRight | Qt.AlignVCenter
HIGH, GAP = 58, 4                    # строка и просвет
HEAD, KEEP, APART = 86, 66, 12       # шапка набора, строка «держать готовым», просвет между наборами
SHELVES = (("ai", "LOVI AI", "Чат и ответы без интернета", "ai"),
           ("photo", "Фото", "Убрать фон, стереть лишнее, увеличить", "image"),
           ("sound", "Звук", "Убрать голос, найти аккорды и ноты", "music"))
SOUND = ("vox", "anal")
ERASE = Dust.whole                   # секунд рассыпается строка
VIOLET = "#8D6BD8"


def size_text(size):
    if size >= 1 << 30:
        return f"{size / (1 << 30):.1f} ГБ".replace(".", ",")
    return f"{max(1, round(size / (1 << 20)))} МБ"


def left_text(seconds):
    return f"ещё {round(seconds / 60)} мин" if seconds > 90 else f"ещё {max(1, round(seconds))} с"


class Row:
    """key, group ("ai" | "tool"), name, role, size, sign; state: have, no, wait, load, erase."""

    def __init__(self, key, group, name, role, size, sign, state, lose="", tip=""):
        self.key, self.group, self.name, self.role, self.size, self.sign = key, group, name, role, size, sign
        self.state, self.lose, self.tip = state, lose, tip
        self.share = 1.0 if state == "have" else 0.0
        self.stage, self.stop = "", None
        self.full = self.share            # насколько строка «живая»: шар значка и яркость слов
        self.asks, self.hot, self.pop = 0.0, 0.0, 0.0
        self.high = 1.0                   # строка ушедшей модели схлопывается
        self.erased, self.leaving = 0.0, False
        self.shelf = "ai" if group == "ai" else "sound" if key in SOUND else "photo"


class Rows(QWidget):
    fetch = Signal(list)      # ключи, что скачать
    halt = Signal(str)        # остановить: ключ или "" — всё
    erase = Signal(str)       # строка стёрлась: удалить файлы
    asked = Signal(str)       # человек подтвердил удаление
    keeping = Signal(bool)    # «Держать LOVI AI готовым»

    def __init__(self):
        super().__init__()
        self.rows, self.problem, self.free = [], "", 0
        self.shown = 0.0
        self.hover, self.ask, self.at = None, "", -1          # (вид, ключ) под мышью; о ком спрашиваем; место с клавиатуры
        self.opened = {"ai": True, "photo": False, "sound": False}
        self.unfold = {name: float(on) for name, on in self.opened.items()}
        self.keep = None                                      # (включено, подпись): строка есть, только если есть чем управлять
        self.knobs = Knobs(self)
        self.speed, self.mark, self.dust = 0.0, None, []
        self.last = time.monotonic()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Модели на диске")
        self.timer = QTimer(self)
        pace.tune(self.timer)
        self.timer.timeout.connect(self.tick)
        self.setMinimumWidth(380)
        self.fit()

    # --- состояние ---
    def put(self, rows, free, problem=""):
        """Новый список. Знакомые строки сохраняют своё движение."""
        old = {r.key: r for r in self.rows}
        fresh = []
        for row in rows:
            was = old.pop(row.key, None)
            if was is not None:
                if was.state == "erase" and was.erased < 1 and row.state == "have":
                    fresh.append(was)                          # ещё стирается
                    continue
                if was.state in ("load", "wait") and row.state == "have":
                    row.pop = 1.0
                row.full, row.hot, row.asks, row.high = was.full, was.hot, was.asks, was.high
                if row.state == "load":
                    row.share = max(row.share, was.share if was.state == "load" else 0.0)
            fresh.append(row)
        for row in old.values():                               # модели LOVI AI после удаления в списке нет
            if row.state == "erase" and not reduced_motion() and self.isVisible():
                row.leaving = True
                spot = next((n for n, r in enumerate(self.rows) if r is row), 0)
                fresh.insert(min(spot, len(fresh)), row)
        self.rows, self.free, self.problem = fresh, free, problem
        if not self.isVisible() or reduced_motion():
            for row in fresh:
                row.full, row.pop = float(row.state in ("have", "load")), 0.0
            self.shown = self.total()
        self.fit()
        self.wake()

    def find(self, key):
        return next((r for r in self.rows if r.key == key), None)

    @staticmethod
    def weight(row):
        return 0.0 if row.leaving else row.size * {"have": 1.0, "load": row.share, "erase": 1 - row.erased}.get(row.state, 0.0)

    def total(self):
        return sum(self.weight(r) for r in self.rows)

    def progress(self, key, share, stage=""):
        row = self.find(key)
        if row is None:
            return
        now = time.monotonic()
        if self.mark and self.mark[0] == key and now - self.mark[1] > .4:
            pace_ = max(0.0, (share - self.mark[2]) * row.size / (now - self.mark[1]))
            self.speed = pace_ if not self.speed else self.speed * .7 + pace_ * .3
            self.mark = key, now, share
        elif not self.mark or self.mark[0] != key:
            self.mark, self.speed = (key, now, share), 0.0
        row.share, row.stage = share, stage
        self.wake()

    # --- разметка ---
    def mine(self, shelf):
        return [r for r in self.rows if r.shelf == shelf]

    def body(self, shelf):
        """Высота раскрытого набора."""
        high = sum((HIGH + GAP) * r.high for r in self.mine(shelf))
        if shelf == "ai":
            high += (KEEP if self.keep else 0) + (0 if self.mine(shelf) else 34)
        return high + 14

    def fit(self):
        y = 0.0
        self.spots, self.cards, self.keep_box = {}, {}, None
        for shelf, *_ in SHELVES:
            mine = self.mine(shelf)
            if not mine and shelf != "ai":
                continue
            inner = y + HEAD + 7
            if shelf == "ai" and self.keep:
                self.keep_box = QRectF(8, inner, self.width() - 16, KEEP - 8)
                inner += KEEP
            for row in mine:
                self.spots[row.key] = inner
                inner += (HIGH + GAP) * row.high
            seen = self.body(shelf) * self.unfold[shelf]
            self.cards[shelf] = QRectF(0, y, self.width(), HEAD + seen)
            y += HEAD + seen + APART
        self.foot = y
        self.setFixedHeight(math.ceil(y + 26 + (46 if self.problem else 0)))

    def box(self, row):
        return QRectF(8, self.spots[row.key], self.width() - 16, HIGH)

    def inside(self, shelf):
        """Видимая часть набора под шапкой."""
        card = self.cards[shelf]
        return QRectF(card.left(), card.top() + HEAD, card.width(), card.height() - HEAD)

    def round_(self, row):
        box = self.box(row)
        return QRectF(box.right() - 46, box.center().y() - 18, 36, 36)

    def yes(self, row):
        box, wide = self.box(row), QFontMetricsF(face(13, 700)).horizontalAdvance("Удалить") + 46
        return QRectF(box.right() - 54 - wide, box.center().y() - 17, wide, 34)

    def button(self, shelf):
        """Кнопка в шапке набора: (прямоугольник, слова, значок, что делает) или None."""
        mine = self.mine(shelf)
        rest = sum(r.size for r in mine if r.group == "tool" and r.state == "no")
        if any(r.state in ("load", "wait") for r in mine):
            words, sign, act = "Остановить", "stop", "stop"
        elif rest:
            words, sign, act = size_text(rest), "down", "take"
        elif any(r.state == "have" for r in mine):
            words, sign, act = "Готово", "ok", ""
        else:
            return None
        wide = QFontMetricsF(face(13, 700)).horizontalAdvance(words) + 54
        top = self.cards[shelf].top()
        return QRectF(self.width() - wide - 52, top + (HEAD - 40) / 2, wide, 40), words, sign, act

    def resizeEvent(self, _):
        self.fit()

    # --- время ---
    def showEvent(self, _):
        self.last = time.monotonic()
        self.wake()

    def hideEvent(self, _):
        self.timer.stop()
        self.ask = ""
        self.unfold = {name: float(on) for name, on in self.opened.items()}
        for row in self.rows:
            row.asks = 0.0
        self.fit()

    def wake(self):
        self.update()
        if self.isVisible() and not self.timer.isActive():
            self.last = time.monotonic()
            self.timer.start()

    def tick(self):
        now = time.monotonic()
        d, self.last = min(.05, now - self.last), now
        still, busy = reduced_motion(), False

        def go(value, goal, fast):
            nonlocal busy
            if still or abs(goal - value) < .004:
                return goal
            busy = True
            return value + (goal - value) * min(1.0, d * fast)
        moved = False
        for name, on in self.opened.items():                  # наборы раскрываются и складываются плавно
            was = self.unfold[name]
            self.unfold[name] = go(was, float(on), 12)
            moved |= was != self.unfold[name]
        for row in list(self.rows):
            row.full = go(row.full, float(row.state in ("have", "load")) * (1 - row.erased), 9)
            row.hot = go(row.hot, float(self.hover is not None and self.hover[1] == row.key), 16)
            row.asks = go(row.asks, float(self.ask == row.key), 15)
            if row.pop > 0:
                row.pop = max(0.0, row.pop - d / .55)
                busy = True
            if row.state == "load":
                busy = True
            if row.state == "erase" and not row.leaving:
                busy = True
                self.wipe(row, d if not still else ERASE)
            if row.leaving:
                row.high = go(row.high, 0.0, 13)
                if row.high < .02:
                    self.rows.remove(row)
                moved = True
        if moved:
            self.fit()
        goal = self.total()
        self.shown = goal if still or abs(goal - self.shown) < 1 << 18 else self.shown + (goal - self.shown) * min(1.0, d * 8)
        busy = busy or self.shown != goal
        for one in self.dust:
            one.step(d)
        self.dust = [one for one in self.dust if not one.done]
        self.update()
        if not busy and not self.dust:
            self.timer.stop()

    def wipe(self, row, d):
        """Пыль летит, вес в шапке тает; долетела — просим удалить файлы."""
        row.erased = min(1.0, row.erased + d / ERASE)
        if row.erased >= 1:
            QTimer.singleShot(0, self, lambda key=row.key: self.erase.emit(key))

    def crumble(self, row):
        """Снимок строки как она есть сейчас отдаём пыли."""
        box, ratio = self.box(row), self.devicePixelRatioF()
        image = QImage(round(box.width() * ratio), round(HIGH * ratio), QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.translate(-box.topLeft())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 18, 18)
        self.words(p, row, box, row.role, 1.0)
        p.end()
        self.dust.append(Dust(image, box.topLeft()))

    # --- мышь и клавиши ---
    def hit(self, at):
        for shelf, card in self.cards.items():
            if not card.contains(at):
                continue
            if at.y() < card.top() + HEAD:
                button = self.button(shelf)
                if button and button[3] and button[0].contains(at):
                    return button[3], shelf
                return "head", shelf
            if not self.inside(shelf).contains(at):
                return None
            if shelf == "ai" and self.keep_box and self.keep_box.contains(at):
                return "keep", "keep"
            for row in self.mine(shelf):
                if row.leaving or not self.box(row).contains(at):
                    continue
                if row.state == "erase":
                    return "row", row.key
                if self.ask == row.key:
                    return ("yes" if self.yes(row).contains(at) else "no" if self.round_(row).contains(at) else "row"), row.key
                return ("key" if self.round_(row).contains(at) else "row"), row.key
        return None

    def mouseMoveEvent(self, event):
        hover = self.hit(event.position())
        if hover != self.hover:
            self.hover = hover
            self.setCursor(Qt.PointingHandCursor if hover and hover[0] != "row" else Qt.ArrowCursor)
            row = self.find(hover[1]) if hover else None
            words = ""
            if row is not None:
                words = {"key": {"have": "Удалить", "no": "Скачать", "wait": "Убрать из очереди", "load": "Остановить"}.get(row.state, ""),
                         "no": "Оставить", "row": row.tip}.get(hover[0], "")
            tips.show(self, words, event.globalPosition().toPoint()) if words else tips.hide()
            self.wake()

    def leaveEvent(self, _):
        self.hover = None
        self.wake()

    def mousePressEvent(self, event):
        found = self.hit(event.position()) if event.button() == Qt.LeftButton else None
        self.at = -1
        kind, key = found or ("", "")
        if kind == "head":
            self.toggle(key)
        elif kind in ("take", "stop"):
            self.ask = ""
            self.whole(key)
        elif kind == "keep":
            self.ask = ""
            self.flip_keep()
        elif kind == "key":
            self.press(key)
        elif kind == "yes":
            self.confirm(key)
        elif self.ask and (kind != "row" or key != self.ask):
            self.question("")

    def toggle(self, shelf):
        self.opened[shelf] = not self.opened[shelf]
        self.ask = ""
        if reduced_motion() or not self.isVisible():
            self.unfold[shelf] = float(self.opened[shelf])
            self.fit()
        self.wake()

    def whole(self, shelf):
        """Кнопка набора: докачать всё, чего в нём нет, или остановить его загрузки."""
        busy = [r.key for r in self.mine(shelf) if r.state in ("load", "wait")]
        if busy:
            for key in reversed(busy):                       # сначала очередь, потом то, что качается
                self.halt.emit(key)
            return
        if not self.opened[shelf]:
            self.toggle(shelf)                               # чтобы ход загрузки был виден
        self.fetch.emit([r.key for r in self.mine(shelf) if r.group == "tool" and r.state == "no"])

    def set_keep(self, on, note):
        had = self.keep is None
        self.keep = bool(on), note
        if had:
            self.fit()
        self.wake()

    def flip_keep(self):
        on, note = self.keep
        self.keep = not on, note
        self.keeping.emit(not on)
        self.wake()

    def press(self, key):
        row = self.find(key)
        if row.state == "have":
            self.question(key)
        elif row.state == "no":
            self.fetch.emit([key])
        elif row.state in ("load", "wait"):
            self.halt.emit(key)

    def question(self, key):
        self.ask = key
        self.wake()

    def confirm(self, key):
        self.ask = ""
        row = self.find(key)
        if row is None or row.state != "have":
            return
        row.asks = 0.0
        if not reduced_motion():
            self.crumble(row)
        row.state, row.erased = "erase", 0.0
        self.asked.emit(key)
        self.wake()

    def places(self):
        """Всё, по чему ходят стрелки: шапки наборов и то, что в раскрытых."""
        found = []
        for shelf in self.cards:
            found.append(("head", shelf))
            if self.opened[shelf]:
                if shelf == "ai" and self.keep:
                    found.append(("keep", "keep"))
                found += [("row", r.key) for r in self.mine(shelf) if not r.leaving]
        return found

    def keyPressEvent(self, event):
        key, places = event.key(), self.places()
        kind, name = places[self.at] if 0 <= self.at < len(places) else ("", "")
        row = self.find(name) if kind == "row" else None
        go = key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space)
        if key in (Qt.Key_Down, Qt.Key_Up) and places:
            self.at = max(0, min(len(places) - 1, self.at + (1 if key == Qt.Key_Down else -1)))
            self.ask = ""
        elif key == Qt.Key_Escape and self.ask:
            self.ask = ""
        elif go and kind == "head":
            self.toggle(name)
        elif go and kind == "keep":
            self.flip_keep()
        elif go and row:
            self.confirm(row.key) if self.ask == row.key else self.press(row.key)
        elif key == Qt.Key_Delete and row and row.state == "have":
            self.ask = row.key
        else:
            return super().keyPressEvent(event)
        self.wake()

    # --- рисунок ---
    def paintEvent(self, event):
        p, seen = QPainter(self), QRectF(event.rect())
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        places = self.places() if self.hasFocus() else []
        focus = places[self.at] if 0 <= self.at < len(places) else None
        for shelf, title, about, sign in SHELVES:
            card = self.cards.get(shelf)
            if card is not None and card.intersects(seen):
                self.shelf(p, shelf, title, about, sign, card, focus)
        for one in self.dust:
            if one.rect().intersects(seen):
                one.paint(p)
        free = f" · свободно {size_text(self.free)}" if self.free else ""
        have = size_text(self.shown) if self.shown > 1 else "0 МБ"
        text(p, QRectF(8, self.foot - APART + 6, self.width() - 16, 20), f"Всего на диске {have}{free}", 12.5, T["mu"], 500, align=LEFT, elide=True)
        if self.problem:
            box = QRectF(0, self.foot + 24, self.width(), 40)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["bg"], T["bad"], .14))
            p.drawRoundedRect(box, 15, 15)
            art.sign(p, "ask", QRectF(14, box.center().y() - 9, 18, 18), T["bad"], 2)
            text(p, box.adjusted(44, 0, -12, 0), self.problem, 13, T["fg"], 500, align=LEFT, elide=True)

    def shelf(self, p, shelf, title, about, sign, card, focus):
        """Набор: шапка со значком, точками и одной кнопкой; под ней — то, что раскрыто."""
        lit = self.hover is not None and self.hover[1] == shelf
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(blend(T["card"], T["fg"], .025 if lit else 0))
        p.drawRoundedRect(card.adjusted(.5, .5, -.5, -.5), 26, 26)
        head = QRectF(card.left(), card.top(), card.width(), HEAD)
        if focus == ("head", shelf):
            p.setPen(QPen(QColor(T["ac"]), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(head.adjusted(3, 3, -3, -3), 23, 23)
        spot = QRectF(0, 0, 50, 50)
        spot.moveCenter(QPointF(card.left() + 40, head.center().y() - 1))
        p.drawImage(spot, voiceparts.badge("art:" + sign, VIOLET if shelf == "ai" else None))
        mine = self.mine(shelf)
        button = self.button(shelf)
        right = button[0].left() if button else self.width() - 52
        load = next((r for r in mine if r.state == "load"), None)
        side = ""
        if load is not None and self.speed > 1 << 16:
            rest = load.size * (1 - load.share) + sum(r.size for r in mine if r.state == "wait")
            side = f"{self.speed / (1 << 20):.0f} МБ/с · {left_text(rest / self.speed)}"
        elif any(r.state == "have" for r in mine):
            side = size_text(sum(r.size for r in mine if r.state == "have"))
        elif not mine:
            side = "Пусто"
        wide = QFontMetricsF(face(12.5, 500)).horizontalAdvance(side) + 14 if self.width() > 520 else 0
        if wide:
            text(p, QRectF(right - wide - 6, head.top(), wide, HEAD), side, 12.5, T["mu"], 500, align=RIGHT)
        room = right - wide - (card.left() + 78) - 14
        text(p, QRectF(card.left() + 78, head.top() + 17, room, 22), title, 16, T["fg"], 800, align=LEFT, elide=True)
        text(p, QRectF(card.left() + 78, head.top() + 40, room, 18), about, 12.5, T["mu"], 500, align=LEFT, elide=True)
        p.setPen(Qt.NoPen)
        for n, row in enumerate(mine):                        # точка на каждую модель: залита, если скачана
            x = card.left() + 78 + n * 22
            if x + 18 > card.left() + 78 + room:
                break
            ink = VIOLET if shelf == "ai" else T["ac"]
            p.setBrush(blend(T["soft"], ink, row.share if row.state == "load" else row.full))
            p.drawRoundedRect(QRectF(x, head.top() + 64, 18, 5), 2.5, 2.5)
        if button:
            box, words, mark, act = button
            over = self.hover == (act, shelf) and bool(act)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .1 if over else 0))
            p.drawRoundedRect(box, 20, 20)
            ink = T["ok"] if not act else T["fg"]
            art.sign(p, mark, QRectF(box.left() + 17, box.center().y() - 8.5, 17, 17), ink, 2.1)
            text(p, box.adjusted(42, 0, 0, 0), words, 13, ink, 700, align=LEFT)
        p.save()
        p.translate(card.right() - 28, head.center().y())
        p.rotate(180 * self.unfold[shelf])
        art.sign(p, "down1", QRectF(-7, -7, 14, 14), T["fg"] if lit else T["mu"], 2.2)
        p.restore()
        if self.unfold[shelf] <= 0:
            return
        p.save()
        p.setClipRect(self.inside(shelf))
        p.fillRect(QRectF(card.left() + 16, card.top() + HEAD, card.width() - 32, 1), QColor(T["line"]))
        if shelf == "ai" and self.keep_box:
            self.keep_row(p, self.keep_box, focus == ("keep", "keep"))
        for row in mine:
            self.line(p, row, focus == ("row", row.key))
        if shelf == "ai" and not mine:
            y = card.top() + HEAD + 8 + (KEEP if self.keep else 0)
            text(p, QRectF(card.left() + 20, y, card.width() - 40, 26), "Пока пусто. Скачать можно в LOVI AI", 13, T["mu"], 500, align=LEFT, elide=True)
        p.restore()

    def keep_row(self, p, box, focus):
        """«Держать LOVI AI готовым»: значок, что это значит сейчас, тумблер."""
        on, note = self.keep
        p.setPen(QPen(QColor(T["ac"]), 1.6) if focus else Qt.NoPen)
        p.setBrush(blend(T["card"], T["soft"], .75 if self.hover == ("keep", "keep") else 0))
        p.drawRoundedRect(box, 18, 18)
        spot = QRectF(0, 0, 50, 50)
        spot.moveCenter(QPointF(box.left() + 33, box.center().y() - 1))
        p.drawImage(spot, voiceparts.badge("art:clock", None))
        room = box.width() - 68 - 74
        text(p, QRectF(box.left() + 68, box.top() + 10, room, 20), "Держать LOVI AI готовым", 14, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(box.left() + 68, box.top() + 30, room, 18), note, 12.5, T["mu"], 500, align=LEFT, elide=True)
        glass_switch(p, QRectF(box.right() - 60, box.center().y() - 14, 48, 28), self.knobs.at("keep", on))
        p.fillRect(QRectF(box.left() + 8, box.bottom() + 3, box.width() - 16, 1), QColor(T["line"]))

    def line(self, p, row, focus):
        box = self.box(row)
        p.save()
        if row.leaving:
            p.restore()
            return
        ground = 0.0 if row.state == "erase" else max(row.hot, row.asks, float(row.state == "load"))
        if ground > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(blend(blend(T["card"], T["soft"], ground * .75), T["bad"], .10 * row.asks))
            p.drawRoundedRect(box, 18, 18)
        if focus:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.6))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 17, 17)
        if row.state == "load":                      # сама строка наливается
            wide = max(4.0, box.width() * row.share)
            p.save()
            p.setClipPath(rounded(box, 18), Qt.IntersectClip)
            fill = QLinearGradient(box.left(), 0, box.left() + wide, 0)
            a, b = QColor(T["ac"]), QColor(T["ac"])
            a.setAlpha(8)
            b.setAlpha(74)
            fill.setColorAt(0, a)
            fill.setColorAt(1, b)
            p.fillRect(QRectF(box.left(), box.top(), wide, box.height()), fill)
            p.fillRect(QRectF(box.left() + wide - 2, box.top(), 2, box.height()), QColor(T["ac"]))
            p.restore()
        if row.state == "erase":                     # под пылью проступает пустая строка
            t = max(0.0, min(1.0, (row.erased - .45) / .5))
            if row.group == "tool" and t > 0:
                p.setOpacity(t)
                self.words(p, row, box, "Не скачана", 0.0)
            p.restore()
            return
        role = {"have": row.role, "no": "Не скачана", "wait": "В очереди",
                "load": f"{row.stage + ' · ' if row.stage else ''}{row.share:.0%} из {size_text(row.size)}"}[row.state]
        if row.asks > .5:
            role = row.lose or "Понадобится снова: скачаешь заново"
        self.words(p, row, box, role, row.full)
        self.keys(p, row, box)
        p.restore()

    def words(self, p, row, box, role, full):
        scale = 1 + .14 * math.sin(math.pi * row.pop)
        spot = QRectF(0, 0, 50 * scale, 50 * scale)
        spot.moveCenter(QPointF(box.left() + 33, box.center().y() - 1))
        base = p.opacity()
        glyph = "art:" + row.sign
        if full < 1:
            p.drawImage(spot, voiceparts.badge(glyph, QColor(blend(T["bg"], T["mu"], .45)).name()))
        if full > 0:
            p.setOpacity(base * full)
            p.drawImage(spot, voiceparts.badge(glyph, VIOLET if row.group == "ai" else None))
            p.setOpacity(base)
        room = box.width() - 70 - 130 - 150 * row.asks
        text(p, QRectF(box.left() + 68, box.top() + 10, room, 20), row.name, 14, blend(T["mu"], T["fg"], full), 700, align=LEFT, elide=True)
        text(p, QRectF(box.left() + 68, box.top() + 30, room, 18), role, 12.5, T["mu"], 500, align=LEFT, elide=True)
        if row.asks < 1:
            p.setOpacity(base * (1 - row.asks))
            text(p, QRectF(box.right() - 150, box.top(), 92, box.height()), size_text(row.size), 13, T["mu"], 500, align=RIGHT)
            p.setOpacity(base)

    def keys(self, p, row, box):
        spot, over = self.round_(row), self.hover == ("key", row.key) or self.hover == ("no", row.key)
        if over:
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawEllipse(spot)
        inner = spot.adjusted(9.5, 9.5, -9.5, -9.5)
        base = p.opacity()
        if row.asks > 0:                             # «Точно удалить?» выезжает на место веса
            yes = self.yes(row).translated(16 * (1 - row.asks), 0)
            p.setOpacity(base * row.asks)
            text(p, QRectF(yes.left() - 142, box.top(), 130, box.height()), "Точно удалить?", 13, T["fg"], 700, align=RIGHT)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["bad"], "#FFFFFF", .12 if self.hover == ("yes", row.key) else 0))
            p.drawRoundedRect(yes, 17, 17)
            art.sign(p, "bin", QRectF(yes.left() + 13, yes.center().y() - 8, 16, 16), "#FFFFFF", 2.1)
            text(p, yes.adjusted(34, 0, 0, 0), "Удалить", 13, "#FFFFFF", 700, align=LEFT)
            art.sign(p, "x", inner, T["fg"], 2.1)
            p.setOpacity(base * (1 - row.asks))
        if row.state == "load":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(blend(T["card"], T["mu"], .35), 2.4))
            ring = spot.adjusted(2.5, 2.5, -2.5, -2.5)
            p.drawEllipse(ring)
            p.setPen(QPen(QColor(T["ac"]), 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 90 * 16, round(-360 * 16 * row.share))
        sign = {"have": "bin", "no": "down", "wait": "clock", "load": "stop"}[row.state]
        if row.state == "have" and row.pop > .35:
            sign = "ok"
        ink = T["bad"] if over and row.state == "have" else T["fg"] if over or row.state == "load" else T["ac"] if sign == "ok" else T["mu"]
        art.sign(p, sign, inner.adjusted(1.5, 1.5, -1.5, -1.5) if row.state == "load" else inner, ink, 2)
        p.setOpacity(base)
