"""Список моделей «Строки»: сама строка — полоса загрузки, одна круглая кнопка меняется по ходу дела,
«Точно удалить?» спрашиваем прямо в строке, а удаление стирает её справа налево."""
import math
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from .. import pace, voiceparts
from ..hotkey import art
from ..studio import face, rounded, text
from ..toolparts import blend
from ..voiceparts import cool
from ..widgets import T, reduced_motion

LEFT = Qt.AlignLeft | Qt.AlignVCenter
RIGHT = Qt.AlignRight | Qt.AlignVCenter
HIGH, GAP, TOP = 58, 4, 118          # строка, просвет, высота шапки с полосой диска
ERASE = 1.05                         # секунд стирается строка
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


class Rows(QWidget):
    fetch = Signal(list)      # ключи, что скачать
    halt = Signal(str)        # остановить: ключ или "" — всё
    erase = Signal(str)       # строка стёрлась: удалить файлы
    asked = Signal(str)       # человек подтвердил удаление

    def __init__(self):
        super().__init__()
        self.rows, self.problem, self.free = [], "", 0
        self.shown, self.weights = 0.0, {}
        self.hover, self.ask, self.at = None, "", -1          # (вид, ключ) под мышью; о ком спрашиваем; строка с клавиатуры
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
            self.weights = {r.key: self.weight(r) for r in fresh}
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
    def fit(self):
        y = TOP
        self.spots, self.heads = {}, []
        for group, name in (("ai", "LOVI AI"), ("tool", "Инструменты")):
            self.heads.append((name, y))
            y += 30
            mine = [r for r in self.rows if r.group == group]
            for row in mine:
                self.spots[row.key] = y
                y += (HIGH + GAP) * row.high
            if not mine and group == "ai":
                self.heads.append(("", y))
                y += 34
            y += 14
        self.foot = y
        self.setFixedHeight(math.ceil(y + (46 if self.problem else 4)))

    def box(self, row):
        return QRectF(0, self.spots[row.key], self.width(), HIGH)

    def round_(self, row):
        box = self.box(row)
        return QRectF(box.right() - 46, box.center().y() - 18, 36, 36)

    def yes(self, row):
        box, wide = self.box(row), QFontMetricsF(face(13, 700)).horizontalAdvance("Удалить") + 46
        return QRectF(box.right() - 54 - wide, box.center().y() - 17, wide, 34)

    def main(self):
        """Кнопка в шапке: (прямоугольник, слова, значок, главная) или None."""
        if any(r.state == "load" for r in self.rows):
            words, sign, hot = "Остановить", "stop", False
        else:
            rest = sum(r.size for r in self.rows if r.group == "tool" and r.state == "no")
            if not rest:
                return None
            words, sign, hot = f"Скачать всё · {size_text(rest)}", "down", True
        wide = QFontMetricsF(face(13, 700)).horizontalAdvance(words) + 50
        return QRectF(self.width() - wide, 6, wide, 40), words, sign, hot

    def resizeEvent(self, _):
        self.fit()

    # --- время ---
    def showEvent(self, _):
        self.last = time.monotonic()
        self.wake()

    def hideEvent(self, _):
        self.timer.stop()
        self.ask = ""
        for row in self.rows:
            row.asks = 0.0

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
                self.fit()
        goal = self.total()
        self.shown = goal if still or abs(goal - self.shown) < 1 << 18 else self.shown + (goal - self.shown) * min(1.0, d * 8)
        busy = busy or self.shown != goal
        for row in self.rows:
            aim = self.weight(row)
            was = self.weights.get(row.key, 0.0)
            self.weights[row.key] = aim if still or abs(aim - was) < 1 << 18 else was + (aim - was) * min(1.0, d * 9)
            busy = busy or self.weights[row.key] != aim
        for one in self.dust:
            one[6] += d
            one[0] += one[2] * d
            one[1] += one[3] * d
            one[2] *= 1 - 2.2 * d
            one[3] -= 26 * d
        self.dust = [one for one in self.dust if one[6] < one[5]]
        self.update()
        if not busy and not self.dust:
            self.timer.stop()

    def wipe(self, row, d):
        """Край ластика идёт справа налево и оставляет пыль."""
        was = self.edge(row)
        row.erased = min(1.0, row.erased + d / ERASE)
        now, box = self.edge(row), self.box(row)
        if not reduced_motion():
            for _ in range(max(1, int((was - now) / 3))):
                self.dust.append([random.uniform(now, was + 4), box.top() + random.uniform(9, HIGH - 9), random.uniform(10, 90), random.uniform(-26, 14),
                                  random.uniform(1.0, 2.3), random.uniform(.35, .8), 0.0, random.random() < .6])
        if row.erased >= 1:
            QTimer.singleShot(0, self, lambda key=row.key: self.erase.emit(key))

    def edge(self, row):
        t = row.erased
        t = t * t * (3 - 2 * t)
        return 8 + (self.width() - 16) * (1 - t)

    # --- мышь и клавиши ---
    def hit(self, at):
        main = self.main()
        if main and main[0].contains(at):
            return "main", ""
        for row in self.rows:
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
            QToolTip.showText(event.globalPosition().toPoint(), words, self) if words else QToolTip.hideText()
            self.wake()

    def leaveEvent(self, _):
        self.hover = None
        self.wake()

    def mousePressEvent(self, event):
        found = self.hit(event.position()) if event.button() == Qt.LeftButton else None
        self.at = -1
        kind, key = found or ("", "")
        if kind == "main":
            self.whole()
        elif kind == "key":
            self.press(key)
        elif kind == "yes":
            self.confirm(key)
        elif self.ask and (kind != "row" or key != self.ask):
            self.question("")

    def whole(self):
        if any(r.state == "load" for r in self.rows):
            return self.halt.emit("")
        self.fetch.emit([r.key for r in self.rows if r.group == "tool" and r.state == "no"])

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
        row.state, row.erased = "erase", 0.0
        self.asked.emit(key)
        self.wake()

    def keyPressEvent(self, event):
        key, row = event.key(), self.rows[self.at] if 0 <= self.at < len(self.rows) else None
        if key in (Qt.Key_Down, Qt.Key_Up) and self.rows:
            self.at = max(0, min(len(self.rows) - 1, self.at + (1 if key == Qt.Key_Down else -1)))
            self.ask = ""
        elif key == Qt.Key_Escape and self.ask:
            self.ask = ""
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and row:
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
        self.top(p)
        for name, y in self.heads:
            if name:
                text(p, QRectF(2, y, 300, 24), name, 13, T["mu"], 700, align=LEFT)
            else:
                text(p, QRectF(2, y, self.width(), 26), "Пока пусто. Скачать можно в LOVI AI", 13, T["mu"], 500, align=LEFT)
        for n, row in enumerate(self.rows):
            if self.box(row).intersects(seen):
                self.line(p, row, n == self.at and self.hasFocus())
        p.setPen(Qt.NoPen)
        for x, y, _, _, r, life, age, warm in self.dust:
            colour = QColor(T["bad"] if warm else T["mu"])
            colour.setAlphaF(max(0.0, 1 - age / life) * .9)
            p.setBrush(colour)
            p.drawEllipse(QPointF(x, y), r, r)
        if self.problem:
            box = QRectF(0, self.foot, self.width(), 40)
            p.setBrush(blend(T["bg"], T["bad"], .14))
            p.drawRoundedRect(box, 15, 15)
            art.sign(p, "ask", QRectF(14, box.center().y() - 9, 18, 18), T["bad"], 2)
            text(p, box.adjusted(44, 0, -12, 0), self.problem, 13, T["fg"], 500, align=LEFT, elide=True)

    def top(self, p):
        have = sum(r.state == "have" for r in self.rows)
        text(p, QRectF(0, 0, 300, 40), size_text(self.shown) if self.shown > 1 else "0 МБ", 31, T["fg"], 800, True, LEFT)
        free = f" · свободно {size_text(self.free)}" if self.free else ""
        text(p, QRectF(1, 42, self.width(), 20), f"{have} из {len(self.rows)} на диске{free}", 13, T["mu"], 500, align=LEFT)
        main = self.main()
        if main:
            box, words, sign, hot = main
            over = self.hover == ("main", "")
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["ac"], T["fg"], .12 if over else 0) if hot else blend(cool(), T["fg"], .08 if over else 0))
            p.drawRoundedRect(box, 20, 20)
            ink = "#FFFFFF" if hot else T["fg"]
            art.sign(p, sign, QRectF(box.left() + 16, box.center().y() - 8.5, 17, 17), ink, 2.1)
            text(p, box.adjusted(39, 0, 0, 0), words, 13, ink, 700, align=LEFT)
            live = next((r for r in self.rows if r.state == "load"), None)
            if live and self.speed > 1 << 16:
                rest = live.size * (1 - live.share) + sum(r.size for r in self.rows if r.state == "wait")
                text(p, QRectF(box.left() - 262, box.top(), 250, box.height()), f"{self.speed / (1 << 20):.0f} МБ/с · {left_text(rest / self.speed)}", 12.5, T["mu"], 500, align=RIGHT)
        # полоса диска: по куску на модель
        track = QRectF(0, 78, self.width(), 10)
        p.save()
        p.setClipPath(rounded(track, 5))
        p.fillRect(track, QColor(T["card"]))
        whole = max(sum(r.size for r in self.rows), 1)
        x = 0.0
        p.setPen(Qt.NoPen)
        for row in self.rows:
            wide = self.weights.get(row.key, 0.0) / whole * track.width()
            if wide < .3:
                continue
            p.setBrush(QColor(VIOLET if row.group == "ai" else T["ac"]))
            p.drawRoundedRect(QRectF(x, track.top(), max(2.0, wide - 2), track.height()), 2.5, 2.5)
            x += max(4.0, wide)
        p.restore()

    def line(self, p, row, focus):
        box = self.box(row)
        p.save()
        if row.leaving:
            p.restore()
            return
        ground = max(row.hot, row.asks, float(row.state in ("load", "erase")))
        if ground > 0:
            p.setPen(Qt.NoPen)
            p.setBrush(blend(blend(T["bg"], T["card"], ground), T["bad"], .10 * row.asks))
            p.drawRoundedRect(box, 18, 18)
        if focus:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.6))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 17, 17)
        if row.state == "load":                      # сама строка наливается
            wide = max(4.0, box.width() * row.share)
            p.save()
            p.setClipPath(rounded(box, 18))
            fill = QLinearGradient(box.left(), 0, box.left() + wide, 0)
            a, b = QColor(T["ac"]), QColor(T["ac"])
            a.setAlpha(8)
            b.setAlpha(74)
            fill.setColorAt(0, a)
            fill.setColorAt(1, b)
            p.fillRect(QRectF(box.left(), box.top(), wide, box.height()), fill)
            p.fillRect(QRectF(box.left() + wide - 2, box.top(), 2, box.height()), QColor(T["ac"]))
            p.restore()
        if row.state == "erase":                     # справа от края строка уже пустая
            edge = self.edge(row)
            p.save()
            p.setClipRect(QRectF(edge, box.top(), box.right() - edge, box.height()))
            self.words(p, row, box, "Не скачана", 0.0)
            p.restore()
            glow = QLinearGradient(edge - 70, 0, edge, 0)
            a, b = QColor(T["bad"]), QColor(T["bad"])
            a.setAlpha(0)
            b.setAlpha(70)
            glow.setColorAt(0, a)
            glow.setColorAt(1, b)
            p.setClipPath(rounded(box, 18))
            p.fillRect(QRectF(edge - 70, box.top(), 70, box.height()), glow)
            p.setClipRect(QRectF(box.left(), box.top(), edge - box.left(), box.height()), Qt.IntersectClip)
            self.words(p, row, box, "Удаляю", 1.0)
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
        room = self.width() - 70 - 130 - 150 * row.asks
        text(p, QRectF(box.left() + 68, box.top() + 10, room, 20), row.name, 14, blend(T["mu"], T["fg"], full), 700, align=LEFT, elide=True)
        text(p, QRectF(box.left() + 68, box.top() + 30, room, 18), role, 12.5, T["mu"], 500, align=LEFT, elide=True)
        if row.asks < 1:
            p.setOpacity(base * (1 - row.asks))
            size = row.size * (1 - row.erased) if row.state == "erase" and full else row.size
            text(p, QRectF(box.right() - 150, box.top(), 92, box.height()), size_text(size), 13, T["mu"], 500, align=RIGHT)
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
