"""Раздел «Раскладка»: что это даёт, проба тут же, счёт и белый список."""
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..llm.edges import Edges
from ..llm.smooth import SmoothLine
from ..pace import tune
from ..prefs.kit import glass_switch
from ..studio import face, text
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion
from . import art, guard, system
from .board import blend
from .hud import Drop, ease, tinted
from .panel import LEFT, Flat, scroller

GAP, PAD = 14, 28
WORDS = (("ghbdtn", "привет"), ("руддщ", "hello"), ("cgfcb,j", "спасибо"), ("вшпшефд", "digital"), ("pfdnhf", "завтра"))
QUIET = (("lock", "Пароли"), ("code", "Терминалы и код"), ("play", "Игры"))


class Roll(QWidget):
    """Буквы слова перекатываются с тех на эти. Крупно, по кругу."""
    ONE = 3.6

    def __init__(self, parent):
        super().__init__(parent)
        self.on, self.began = True, time.monotonic()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.beat = QTimer(self)
        tune(self.beat)
        self.beat.timeout.connect(self.update)

    def showEvent(self, _):
        self.began = time.monotonic()
        if not reduced_motion():
            self.beat.start()

    def hideEvent(self, _):
        self.beat.stop()

    def set_on(self, on):
        self.on = on
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        turn, t = (0, 2.0) if reduced_motion() else divmod(time.monotonic() - self.began, self.ONE)
        was, now = WORDS[int(turn) % len(WORDS)]
        if not self.on:
            t = min(t, .9)
        font = face(max(30, min(78, self.width() / 8.2, self.height() * .62)), 700)
        size = QFontMetricsF(font)
        high = size.height()
        rolls = [ease((t - 1.05 - n * .05) / .42) for n in range(len(was))]
        cells = [size.horizontalAdvance(a) * (1 - r) + size.horizontalAdvance(b) * r for a, b, r in zip(was, now, rolls)]
        x, y = (self.width() - sum(cells)) / 2, (self.height() - high) / 2
        seen = 1.0 if reduced_motion() else ease(t / .3) * (1 - ease((t - self.ONE + .3) / .3))
        p.setFont(font)
        p.setOpacity(max(0.0, min(1.0, seen)))
        p.setClipRect(QRectF(0, y - 4, self.width(), high + 8))
        fg = T["fg"] if self.on else T["mu"]
        for a, b, wide, r in zip(was, now, cells, rolls):
            cell = QRectF(x - 20, y, wide + 40, high)
            if r < 1:
                p.setPen(tinted(fg, 1 - r))
                p.drawText(cell.translated(0, -high * r), Qt.AlignCenter, a)
            if r > 0:
                p.setPen(tinted(T["ac"], r))
                p.drawText(cell.translated(0, high * (1 - r)), Qt.AlignCenter, b)
            x += wide


class Big(QAbstractButton):
    """Крупный тумблер."""

    def __init__(self, on, slot):
        super().__init__()
        self.t = float(on)
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(76, 44)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Чинить раскладку")
        self.toggled.connect(lambda value: (animate(self, self.t, float(value), 220, self.turn), slot(value)))

    def turn(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        glass_switch(p, QRectF(self.rect()).adjusted(2, 2, -2, -2), self.t, focus=self.hasFocus())


class White(QWidget):
    """Слова белого списка плашками. Крестик убирает, новое слово мягко вырастает."""
    dropped = Signal(str)
    HIGH = 38

    def __init__(self):
        super().__init__()
        self.words, self.boxes, self.over, self.fresh, self.t = [], [], None, set(), 1.0
        self.setMouseTracking(True)

    def show_words(self, words):
        new = set(words) - set(self.words)
        first, self.words = not self.words and not self.boxes, list(words)
        self.fresh = set() if first else new
        self.lay()
        if self.fresh and not reduced_motion():
            animate(self, 0.0, 1.0, 320, self.grow, QEasingCurve.OutBack)

    def grow(self, value):
        self.t = value
        self.update()

    def lay(self):
        size = QFontMetricsF(face(13.5, 600))
        room, x, y, self.boxes = max(120, self.width()), 0.0, 0.0, []
        for word in self.words:
            wide = min(room, size.horizontalAdvance(word) + 54)
            if x and x + wide > room:
                x, y = 0.0, y + self.HIGH + 8
            self.boxes.append(QRectF(x, y, wide, self.HIGH))
            x += wide + 8
        self.setMinimumHeight(round(y + self.HIGH + 6) if self.words else 0)
        self.update()

    def resizeEvent(self, _):
        self.lay()

    def cross(self, box):
        return QRectF(box.right() - 34, box.top() + 5, 28, 28)

    def mouseMoveEvent(self, event):
        at = event.position()
        over = next((w for w, b in zip(self.words, self.boxes) if self.cross(b).contains(at)), None)
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)
            self.setToolTip(f"Снова исправлять «{over}»" if over else "")
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, event):
        word = next((w for w, b in zip(self.words, self.boxes) if self.cross(b).contains(event.position())), None)
        if word:
            self.over = None
            self.dropped.emit(word)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if not self.words:
            p.setPen(QColor(T["mu"]))
            p.setFont(face(13, 500))
            p.drawText(QRectF(0, 4, self.width(), self.height()), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                       "Пока пусто. Впиши слово выше или верни исправленное клавишей Backspace: оно ляжет сюда само.")
            return
        for word, box in zip(self.words, self.boxes):
            p.save()
            if word in self.fresh:
                p.translate(box.center())
                p.scale(max(.01, self.t), max(.01, self.t))
                p.translate(-box.center())
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(box, 19, 19)
            text(p, box.adjusted(16, 0, -36, 0), word, 13.5, T["fg"], 600, align=LEFT, elide=True)
            hot, spot = word == self.over, self.cross(box)
            if hot:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(cool(), T["fg"], .14))
                p.drawEllipse(spot)
            art.sign(p, "x", spot.adjusted(8.5, 8.5, -8.5, -8.5), T["fg" if hot else "mu"])
            p.restore()


class FixPage(QWidget):
    def __init__(self, service, parent):
        super().__init__(parent)
        self.service = service
        self.roll = Roll(self)
        self.switch = Big(service.guarding, self.flip)
        self.switch.setParent(self)
        self.try_ = SmoothLine(self, 200)
        self.try_.setPlaceholderText("Попробуй: набери ghbdtn и нажми пробел")
        self.try_.typed.connect(self.tried)
        self.try_.installEventFilter(self)
        self.word = SmoothLine(self, 40)
        self.word.setPlaceholderText("Слово, которое не трогать")
        self.word.returnPressed.connect(self.add)
        self.plus = Flat("Добавить", "plus", True, self.add, 46)
        self.plus.setParent(self)
        self.white = White()
        self.white.dropped.connect(lambda word: self.service.keep_white([w for w in self.service.white if w != word]))
        self.area = scroller(self.white, self)
        self.area.viewport().setGraphicsEffect(Edges(self.area, 40))
        self.drop = None
        service.changed.connect(self.sync)
        self.dress()
        self.sync()

    def dress(self):
        base = cool().name()
        for field in (self.try_, self.word):
            field.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: {28 if field is self.try_ else 23}px; padding: 0; font-size: {16 if field is self.try_ else 14}px; }}"
                                f"QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.update()

    # --- места ---
    def cards(self):
        w, h = self.width(), self.height()
        left = round((w - GAP) * .58)
        side = QRectF(left + GAP, 0, w - left - GAP, h)
        low = 98
        return {"main": QRectF(0, 0, left, h), "count": QRectF(side.left(), 0, side.width(), 92),
                "white": QRectF(side.left(), 92 + GAP, side.width(), h - 92 - low - 2 * GAP), "quiet": QRectF(side.left(), h - low, side.width(), low)}

    def resizeEvent(self, _):
        box, white = self.cards()["main"], self.cards()["white"]
        self.switch.move(round(box.right()) - PAD - 76, 26)
        self.try_.setGeometry(PAD, round(box.bottom()) - 118, round(box.width()) - 2 * PAD, 56)
        self.roll.setGeometry(PAD, 104, round(box.width()) - 2 * PAD, self.try_.y() - 104 - 46)
        x, wide = round(white.left()) + 22, round(white.width()) - 44
        y = round(white.top()) + 78
        self.plus.move(x + wide - self.plus.width(), y)
        self.word.setGeometry(x, y, wide - self.plus.width() - 8, 46)
        self.area.setGeometry(x, y + 60, wide + 12, max(30, round(white.bottom()) - 14 - y - 60))

    # --- дела ---
    def flip(self, on):
        if on != self.service.guarding:
            self.service.watch_layout(on)
        self.roll.set_on(on)
        self.update()

    def sync(self):
        on = self.service.guarding
        if self.switch.isChecked() != on:
            self.switch.setChecked(on)
        self.roll.set_on(on)
        words = self.service.white
        if words != self.white.words:
            self.white.show_words(words)
        self.update()

    def add(self):
        words = [w for w in self.word.text().replace(",", " ").split() if guard.plain(w)]
        if not words:
            return self.word.setFocus()
        self.word.setText("")
        self.service.keep_white([*words, *self.service.white])

    def tried(self, line):
        """Проба: то же, что в любой программе, только прямо здесь."""
        if not line.endswith(" ") or not self.service.guarding or self.try_.textCursor().position() != len(line):
            return
        words = line.split()
        white = {guard.plain(w) for w in self.service.white}
        found = guard.correct(words[-1], self.kazakh(), words[-2] if len(words) > 1 else "") if words and guard.plain(words[-1]) not in white else None
        if not found:
            return
        made = found[0]
        before = [] if guard.tongue(made) == guard.tongue(words[-1]) else guard.look_back(words[-7:-1], words[-1], white, self.kazakh())
        was = " ".join([a for a, _ in before] + [words[-1]])
        now = " ".join([b for _, b in before] + [made])
        cursor = self.try_.textCursor()
        cursor.setPosition(len(line) - len(was) - 1)
        cursor.setPosition(len(line), cursor.MoveMode.KeepAnchor)
        cursor.insertText(now + " ")
        if self.isVisible():
            if self.drop is None:
                self.drop = Drop()
            self.drop.play(was, now)
            at = self.try_.mapToGlobal(self.try_.rect().topLeft())
            self.drop.move(at.x() + 8, at.y() - self.drop.height() + 6)

    @staticmethod
    def kazakh():
        """Есть ли в системе казахская раскладка: без неё казахские слова не предлагаем."""
        return bool(system.WINDOWS and guard.Board().of("kk"))

    def eventFilter(self, item, event):
        if event.type() in (event.Type.FocusIn, event.Type.FocusOut):
            self.service.trying = event.type() == event.Type.FocusIn
        return False

    def hideEvent(self, _):
        self.service.trying = False
        if self.drop is not None:
            self.drop.hide()

    # --- вид ---
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        cards = self.cards()
        for box in cards.values():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 26, 26)
        main = cards["main"]
        room = main.width() - 2 * PAD
        text(p, QRectF(PAD, 24, room - 90, 32), "Чинить раскладку", 23, T["fg"], 800, True, LEFT)
        text(p, QRectF(PAD, 58, room - 90, 20), "Забыл переключить язык? Слово исправится само: на пробеле или перед Enter" if system.WINDOWS or not system.MAC else "Пока работает только на Windows", 13, T["mu"], 500, align=LEFT, elide=True)
        y = main.bottom() - 48
        art.sign(p, "undo", QRectF(PAD + 6, y + 2, 16, 16), T["mu"])
        text(p, QRectF(PAD + 30, y, room - 30, 20), "Исправил зря? Backspace сразу после вернёт слово и запомнит его", 12.5, T["mu"], 500, align=LEFT, elide=True)
        box = cards["count"]
        day, whole = self.service.counted()
        size = QFontMetricsF(face(34, 800, True))
        text(p, QRectF(box.left() + 22, box.top(), 140, box.height()), str(day), 34, T["fg"], 800, True, LEFT)
        x = box.left() + 22 + size.horizontalAdvance(str(day)) + 16
        text(p, QRectF(x, box.center().y() - 21, box.right() - x - 16, 21), "исправил сегодня", 14, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(x, box.center().y() + 1, box.right() - x - 16, 19), f"За всё время: {whole}", 12.5, T["mu"], 500, align=LEFT, elide=True)
        box = cards["white"]
        text(p, QRectF(box.left() + 22, box.top() + 18, box.width() - 100, 28), "Белый список", 19, T["fg"], 800, True, LEFT)
        if self.white.words:
            text(p, QRectF(box.right() - 82, box.top() + 18, 60, 28), str(len(self.white.words)), 15, T["mu"], 700, align=Qt.AlignRight | Qt.AlignVCenter)
        text(p, QRectF(box.left() + 22, box.top() + 46, box.width() - 44, 19), "Эти слова не трогаю, как бы они ни выглядели", 12.5, T["mu"], 500, align=LEFT, elide=True)
        box = cards["quiet"]
        text(p, QRectF(box.left() + 22, box.top() + 13, box.width() - 44, 18), "Здесь всегда молчу", 12.5, T["mu"], 600, align=LEFT)
        x, size = box.left() + 22, QFontMetricsF(face(12.5, 600))
        spare = box.width() - 44 - sum(size.horizontalAdvance(w) + 44 for _, w in QUIET) - 14
        tight = 44 if spare >= 0 else 34
        for icon, words in QUIET:
            wide = size.horizontalAdvance(words) + tight
            pill = QRectF(x, box.top() + 42, wide, 36)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(pill, 18, 18)
            art.sign(p, icon, QRectF(x + (tight - 34) / 2 + 9, pill.center().y() - 7.5, 15, 15), T["mu"])
            text(p, QRectF(x + tight - 13, pill.top(), wide - tight + 6, 36), words, 12.5, T["fg"], 600, align=LEFT)
            x += wide + 7
