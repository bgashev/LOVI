"""Сверка: сомнительный такт и тот же кусок с бумаги рядом. Стрелками — к следующему.

Если программа записала не то, что прочитала, в шапке сказано, что было и что стало."""
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QWidget

from .. import pace
from ..studio import card, face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from . import art
from .desk import Desk, blend, ease, fitted, tinted
from .reader import trace

SIZE = QSize(600, 212)
MOST = 10            # больше вопросов подряд не задаём
KEYS = (("rest", "Показать и мелкие сомнения"), ("prev", "Прошлый такт"), ("fine", "Всё верно"), ("next", "Следующий такт"), ("shut", "Закрыть сверку"))


class Check(QWidget):
    went = Signal(int)          # показать этот такт в нотах
    ended = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(SIZE)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAccessibleName("Сверка с оригиналом")
        self.queue, self.rest, self.at, self.total = [], [], 0, 0
        self.now, self.old, self.way, self.since = None, None, 1, 0.0
        self.over, self.glow = None, {}
        self.rise = 0.0
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.beat)
        self.hide()

    @staticmethod
    def sift(places):
        """Что показать: (важное, остальное). Одинаковые правки — одним вопросом, важного не больше десятка даже на целый сборник."""
        groups = {}
        for bar, (page, box, sure, own) in enumerate(places):
            heavy = trace.worry(sure, own)
            if not box or heavy < trace.ASK:
                continue
            words = [trace.say(one) for one in sorted(own, key=trace.weight, reverse=True) if trace.weight(one)]
            same = tuple(sorted({(one["kind"], one["was"], one["now"]) for one in own if trace.weight(one)})) if sure >= trace.SHAKY else ()
            groups.setdefault((same or bar), []).append((heavy, bar, page, box, words))
        rows = []
        for some in groups.values():
            heavy, bar, page, box, words = max(some, key=lambda one: (one[0], -one[1]))
            rows.append((heavy, bar, page, box, words, len(some) - 1))
        rows.sort(key=lambda one: -one[0])
        most = max(3, min(MOST, len(places) // 8))
        cut = lambda part: [one[1:] for one in sorted(part, key=lambda one: one[1])]
        return cut(rows[:most]), cut(rows[most:])

    def begin(self, places):
        """places — [(Page, рамка в долях листа, уверенность, правки не по листу)] по тактам партитуры."""
        self.queue, self.rest = self.sift(places)
        self.at, self.total = 0, len(self.queue)
        if not self.queue:
            return self.hide()
        self.now = self.old = None
        self.show()
        self.raise_()
        self.turn(0)

    def turn(self, way):
        self.at = (self.at + way) % len(self.queue)
        bar, page, box, *_ = self.queue[self.at]
        self.old, self.way, self.since = self.now, way or 1, time.monotonic()
        self.now = self.cut(page, box)
        self.clock.start()
        self.went.emit(bar)

    @staticmethod
    def cut(page, box):
        """Такт с соседями по бокам: по одному такту человек не поймёт, где он."""
        x0, y0, x1, y1 = box
        wide, high = page.flat.size
        side = (x1 - x0) * .4
        area = [max(0, x0 - side) * wide, max(0, y0) * high, min(1, x1 + side) * wide, min(1, y1) * high]
        from .session import picture
        piece = page.flat.crop([int(v) for v in area])
        piece.thumbnail((1100, 420))
        own = (x0 * wide - area[0]) / max(1, area[2] - area[0]), (x1 * wide - area[0]) / max(1, area[2] - area[0])
        return picture(piece), own

    def more(self):
        """Сам попросил и мелочи: добавляем их в очередь по порядку тактов."""
        now = self.queue[self.at]
        self.queue, self.rest = sorted(self.queue + self.rest, key=lambda one: one[0]), []
        self.at = self.queue.index(now)
        self.total = len(self.queue)
        self.update()

    def fine(self):
        """С этим тактом всё в порядке: убираем из очереди."""
        self.queue.pop(self.at)
        if not self.queue:
            return self.shut()
        self.at = self.at % len(self.queue)
        self.at -= 1
        self.turn(1)

    def shut(self):
        self.clock.stop()
        self.hide()
        self.ended.emit()

    def beat(self):
        going = time.monotonic() - self.since < .5
        for key, _ in KEYS:
            was, goal = self.glow.get(key, 0.0), 1.0 if self.over == key else 0.0
            self.glow[key] = was + (goal - was) * .28
            going = going or abs(goal - self.glow[key]) > .01
        self.update()
        if not going:
            self.clock.stop()

    def boxes(self):
        y = self.height() - 52
        return {"prev": QRectF(self.width() / 2 - 128, y, 40, 40), "fine": QRectF(self.width() / 2 - 80, y, 160, 40),
                "next": QRectF(self.width() / 2 + 88, y, 40, 40), **({"rest": QRectF(16, y + 3, 128, 34)} if self.rest else {}), "shut": QRectF(self.width() - 46, 10, 34, 34)}

    @property
    def said(self):
        """Что в этом такте записано не по листу."""
        return self.queue[self.at][3] if self.queue else []

    def paintEvent(self, _):
        p = painter(self)
        body = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        card(p, body, 26)
        text(p, QRectF(20, 10, 300, 34), "Сверь с бумагой", 15, T["fg"], 800, True, Qt.AlignLeft | Qt.AlignVCenter)
        bar = self.queue[self.at][0] + 1 if self.queue else 0
        said = self.said
        alike = self.queue[self.at][4] if self.queue else 0
        line = f"такт {bar}  ·  {self.at + 1} из {len(self.queue)}" + (f"  ·  ещё {alike} таких же" if alike else "") + (f"  ·  {said[0]}" if said else "")
        more = f"  и ещё {len(said) - 1}" if len(said) > 1 else ""
        p.setFont(face(12, 600))
        wide, meter = self.width() - 158 - 56, p.fontMetrics()
        line = meter.elidedText(line, Qt.ElideRight, wide - meter.horizontalAdvance(more)) + more
        text(p, QRectF(158, 11, wide, 34), line, 12, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        room = QRectF(16, 48, self.width() - 32, self.height() - 108)
        p.save()
        p.setClipPath(Desk.rounded(room, 14))
        p.fillRect(room, QColor("#F4F0E8"))
        part = ease((time.monotonic() - self.since) / .42)
        for item, shift, alpha in ((self.old, -room.width() * .5 * part * self.way, 1 - part), (self.now, room.width() * .5 * (1 - part) * self.way, part)):
            if not item or alpha < .01:
                continue
            image, own = item
            p.save()
            p.setOpacity(alpha)
            p.translate(shift, 0)
            at = fitted(image.size(), room.adjusted(4, 4, -4, -4))
            p.drawImage(at, image)
            veil = QColor(244, 240, 232, 165)           # соседние такты приглушены: видно, какой наш
            p.fillRect(QRectF(at.left(), at.top(), at.width() * own[0], at.height()), veil)
            p.fillRect(QRectF(at.left() + at.width() * own[1], at.top(), at.width() * (1 - own[1]), at.height()), veil)
            p.restore()
        p.restore()
        for key, box in self.boxes().items():
            lit = self.glow.get(key, 0.0)
            main = key == "fine"
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["ac"], T["ac2"], lit) if main else tinted(blend(cool(), T["soft"], lit), 1 if key != "shut" else lit))
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            ink = QColor(T["on"] if main else T["fg"])
            c = box.center()
            if key == "rest":
                text(p, box, f"Ещё {len(self.rest)} мелких", 12, T["mu"], 600)
            elif main:
                art.sign(p, "ok", QRectF(box.left() + 18, c.y() - 9, 18, 18), ink, 2.4)
                text(p, box.adjusted(26, 0, 0, 0), "Всё верно", 14, T["on"], 700)
            else:
                art.sign(p, {"prev": "left", "next": "next", "shut": "close"}[key], QRectF(c.x() - 9, c.y() - 9, 18, 18), ink, 2.1)

    def mouseMoveEvent(self, event):
        self.over = next((k for k, box in self.boxes().items() if box.contains(event.position())), None)
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)
        self.clock.start()

    def tip_at(self, point):
        key, box = next(((k, box) for k, box in self.boxes().items() if box.contains(point)), (None, None))
        return (dict(KEYS)[key], box) if key else ("\n".join(line[:1].upper() + line[1:] for line in self.said), None)

    def leaveEvent(self, _):
        self.over = None
        self.clock.start()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        key = next((k for k, box in self.boxes().items() if box.contains(event.position())), None)
        if key == "fine":
            self.fine()
        elif key == "shut":
            self.shut()
        elif key == "rest":
            self.more()
        elif key and self.queue:
            self.turn(1 if key == "next" else -1)
