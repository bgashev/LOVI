"""Плашки поверх чужих окон: ход сценария, вопрос человеку и капля смены раскладки. Фокус не забирают."""
import math
import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from .. import pace
from ..dictate import typer
from ..studio import face, text
from ..widgets import T, reduced_motion
from . import art, steps as nodes

FLAGS = Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.NoDropShadowWindowHint
PAD = 22                    # поля под мягкую тень


def tinted(colour, alpha):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def back(t):
    """С лёгким перелётом, как пружинка."""
    t = max(0.0, min(1.0, t)) - 1
    return 1 + 2.2 * t ** 3 + 1.2 * t ** 2


def pill(p, box, radius, alpha=1.0):
    """Подложка плашки: тень, матовая заливка, светлая кромка."""
    p.setPen(Qt.NoPen)
    for grow in range(16, 0, -1):              # много тонких слоёв: край тени не читается ступенькой
        p.setBrush(QColor(0, 0, 0, round((1 + (16 - grow) / 5) * alpha)))
        p.drawRoundedRect(box.adjusted(-grow, -grow + 5, grow, grow + 5), radius + grow, radius + grow)
    p.setBrush(tinted(T["card"], .97 * alpha))
    p.setPen(QPen(tinted(T["fg"], .13 * alpha), 1.3))
    p.drawRoundedRect(box, radius, radius)


def fold(words, room, size=12, most=3):
    """Слова по строкам, чтобы всё поместилось; больше трёх строк не бывает."""
    m, rows, line = QFontMetricsF(face(size, 500)), [], ""
    for word in words.split():
        if line and len(rows) < most - 1 and m.horizontalAdvance(f"{line} {word}") > room:
            rows.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return [*rows, line]


class Over(QWidget):
    """Прозрачное окошко поверх всех, без фокуса."""

    def __init__(self, touch=False):
        super().__init__(None, FLAGS | Qt.WindowDoesNotAcceptFocus | (Qt.WindowType(0) if touch else Qt.WindowTransparentForInput))
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.PreciseTimer)
        pace.tune(self.beat)
        self.beat.timeout.connect(self.step)

    def step(self):
        self.update()


class Hud(Over):
    """Ход сценария внизу экрана: значок, имя, точки шагов. Щелчок останавливает."""
    HIGH = 58

    def __init__(self, service):
        super().__init__(touch=True)
        self.service = service
        self.name, self.one, self.at, self.share = None, None, 0, 0.0
        self.line, self.state, self.began, self.gone = "", "off", 0.0, None
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Нажми, чтобы остановить")
        self.late = QTimer(self)                    # мгновенные сценарии плашкой не мелькают
        self.late.setSingleShot(True)
        self.late.setInterval(450)
        self.late.timeout.connect(self.appear)
        service.began.connect(self.start)
        service.stepped.connect(self.move_on)
        service.share.connect(self.portion)
        service.waits.connect(self.wait)
        service.rests.connect(self.rest)
        service.said.connect(self.tell)
        service.ended.connect(self.finish)

    def start(self, name):
        self.name, self.one = name, self.service.find(name)
        self.at, self.share, self.line, self.state, self.gone = 0, 0.0, "", "run", None
        self.late.start()

    def move_on(self, name, number):
        if name == self.name:
            self.at, self.share, self.line = number, 0.0, ""
            if self.state == "wait":
                self.state = "run"

    def portion(self, name, share, line):
        if name == self.name:
            self.share, self.line = share, line

    def wait(self, name):
        if name == self.name:
            self.state, self.line = "wait", "Нажми клавиши ещё раз, и верну как было"
            self.appear()
            self.gone = time.monotonic() + 2.6       # дальше ждём молча

    def rest(self, name, line):
        if name == self.name:
            self.state, self.line = "wait", line
            self.appear()
            self.gone = time.monotonic() + 3.0       # игра во весь экран: не маячим

    def tell(self, name, line):
        if name == self.name:
            self.line = line
            self.kept = line
            self.appear()

    def finish(self, name, line, good):
        if name != self.name:
            return
        self.late.stop()
        line = line or getattr(self, "kept", "")
        self.kept = ""
        if good and not line and not self.isVisible():
            return
        self.state, self.line = ("ok" if good else "bad"), line or "Готово"
        self.appear()
        self.gone = time.monotonic() + (1.5 if good else 4.2) + min(2.5, len(self.line) / 40)

    def appear(self):
        if self.one is None:
            return
        self.fit()
        if not self.isVisible():
            self.began = time.monotonic()
            self.show()
            self.beat.start()

    def words(self):
        if self.line:
            return self.line
        steps = self.one["steps"]
        return nodes.STEPS[steps[min(self.at, len(steps) - 1)]["do"]].title if steps else ""

    def fit(self):
        head = QFontMetricsF(face(13, 700)).horizontalAdvance(self.one["name"])
        wide = max(head, QFontMetricsF(face(12, 500)).horizontalAdvance(self.words()))
        wide = round(min(560, max(250, wide + 78 + 14 * len(self.one["steps"]) + 26))) + 2 * PAD
        screen = QGuiApplication.primaryScreen().availableGeometry()
        room = wide - 2 * PAD - 61 - 20 - 14 * len(self.one["steps"])
        self.rows = fold(self.words(), room)                    # длинное объяснение не режем, а переносим
        high = self.HIGH + 17 * (len(self.rows) - 1)
        self.setGeometry(screen.center().x() - wide // 2, screen.bottom() - high - 2 * PAD - 14, wide, high + 2 * PAD)

    def step(self):
        now = time.monotonic()
        if self.gone is not None and now > self.gone + .3:
            self.beat.stop()
            self.hide()
            self.gone = None
            return
        self.update()

    def mousePressEvent(self, _):
        if self.state in ("run", "wait"):
            self.service.halt(self.name)
        else:
            self.gone = time.monotonic()

    def paintEvent(self, _):
        if self.one is None:
            return
        now, p = time.monotonic(), QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        seen = 1.0 if reduced_motion() else back((now - self.began) / .34)
        out = ease((now - self.gone) / .3) if self.gone is not None and now > self.gone else 0.0
        p.setOpacity(max(0.0, min(1.0, seen)) * (1 - out))
        p.translate(0, (1 - seen) * 26 + out * 14)
        box = QRectF(self.rect()).adjusted(PAD, PAD, -PAD, -PAD)
        pill(p, box, self.HIGH / 2)
        tone = QColor(T["ok" if self.state == "ok" else "bad" if self.state == "bad" else "ac"])
        badge = QRectF(box.left() + 9, box.center().y() - 20, 40, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(tinted(tone, .18))
        p.drawEllipse(badge)
        if self.state == "run":
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tone, 2.4, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(badge.adjusted(1.2, 1.2, -1.2, -1.2), round(-now * 260 % 360 * 16), 90 * 16)
        art.sign(p, {"ok": "ok", "bad": "x"}.get(self.state, self.one["icon"]), art.around(badge, -10), tone)
        steps, left = len(self.one["steps"]), badge.right() + 12
        right = box.right() - 20 - 14 * steps
        text(p, QRectF(left, box.top() + 10, right - left, 19), self.one["name"], 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        rows = self.rows if "".join(self.rows).replace(" ", "") == self.words().replace(" ", "") else [self.words()]
        for n, line in enumerate(rows):
            text(p, QRectF(left, box.top() + 29 + 17 * n, right - left, 18), line, 12, T["bad"] if self.state == "bad" else T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        for n in range(steps):
            done = self.state == "ok" or n < self.at
            live = n == self.at and self.state == "run"
            beat = .5 + .5 * math.sin(now * 6) if live else 0
            art.dot(p, right + 14 * n + 14, box.center().y(), 3.2 + 1.3 * beat, tone if done or live else tinted(T["mu"], .4))


class Question(QWidget):
    """Окошко с одним вопросом: ответить словом или «Да» и «Нет»."""
    answered = Signal(object)

    def __init__(self, question, choice=False, seconds=0):
        super().__init__(None, FLAGS)
        from .panel import Flat
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.question, self.choice, self.left, self.told = question, choice, seconds, False
        column = QVBoxLayout(self)
        column.setContentsMargins(PAD + 22, PAD + 58, PAD + 22, PAD + 20)
        column.setSpacing(14)
        self.line = QLineEdit(self)
        self.line.setStyleSheet(f"background: {T['soft']}; color: {T['fg']}; border: 0; border-radius: 16px; padding: 0 16px; font-size: 15px; min-height: 44px;")
        self.line.returnPressed.connect(lambda: self.tell(self.line.text().strip() or None))
        self.line.setVisible(not choice)
        column.addWidget(self.line)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(Flat("Отмена" if not choice else "Нет", "x", slot=lambda: self.tell(None)))
        self.yes = Flat("Дальше" if not choice else "Да", "ok", True, lambda: self.tell(True if choice else self.line.text().strip() or None))
        row.addWidget(self.yes)
        column.addLayout(row)
        self.resize(400 + 2 * PAD, (128 if choice else 186) + 2 * PAD)
        if seconds:                                  # обратный отсчёт: не ответили — выполняем
            self.clock = QTimer(self)
            self.clock.setInterval(1000)
            self.clock.timeout.connect(self.tick)
            self.clock.start()

    def appear(self):
        room = QGuiApplication.primaryScreen().availableGeometry()
        self.move(room.center().x() - self.width() // 2, room.top() + round(room.height() * .3))
        self.show()
        self.raise_()
        self.activateWindow()
        (self.yes if self.choice else self.line).setFocus()

    def tick(self):
        self.left -= 1
        self.update()
        if self.left <= 0:
            self.tell(True)

    def tell(self, answer):
        if not self.told:
            self.told = True
            self.answered.emit(answer)
            self.close()

    def closeEvent(self, event):
        if not self.told:
            self.told = True
            self.answered.emit(None)
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.tell(None)
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter) and self.choice:
            self.tell(True)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(PAD, PAD, -PAD, -PAD)
        pill(p, box, 26)
        art.sign(p, "ask", QRectF(box.left() + 22, box.top() + 21, 24, 24), T["ac"])
        text(p, QRectF(box.left() + 56, box.top() + 18, box.width() - 76, 30), self.question + (f" · {self.left}" if self.left else ""), 16, T["fg"], 800, True,
             Qt.AlignLeft | Qt.AlignVCenter, elide=True)


class Drop(Over):
    """«Капля» смены раскладки: EN уходит, РУ остаётся, а рядом буквы слова перекатываются с тех на эти."""
    LONG, MOST = 1.75, 14           # секунд; букв, которые влезают

    def __init__(self):
        super().__init__()
        self.was = self.now = ""
        self.began = 0.0

    def play(self, was, now, spot=None):
        """spot — (x, y, ширина, высота) слова в точках экрана, если программа его назвала."""
        self.was, self.now = was.strip()[:self.MOST], now.strip()[:self.MOST]
        self.font_ = face(13, 700)
        size = QFontMetricsF(self.font_)
        self.cells = [max(size.horizontalAdvance(a), size.horizontalAdvance(b)) + .6 for a, b in zip(self.was, self.now)]
        wide = round(44 + sum(self.cells) + 18)
        if spot:
            k = QGuiApplication.primaryScreen().devicePixelRatio() or 1.0
            at = QPoint(round((spot[0] + spot[2]) / k), round((spot[1] + spot[3]) / k))
        else:
            at = typer.caret(guess=False)
        if at is None:      # Chrome и подобные курсор не отдают: у мыши капля терялась, ставим внизу посередине экрана с мышью
            room = (QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()).availableGeometry()
            at = QPoint(room.center().x() + wide // 2 + PAD, room.bottom() - 24)
        screen = (QGuiApplication.screenAt(at) or QGuiApplication.primaryScreen()).availableGeometry()
        x = max(screen.left(), min(at.x() - wide - PAD - 4, screen.right() - wide - 2 * PAD))
        y = at.y() - 32 - 30 - 2 * PAD
        if y < screen.top():
            y = at.y() + 2
        self.setGeometry(x, y, wide + 2 * PAD, 32 + 2 * PAD)
        self.began = time.monotonic()
        self.show()
        self.beat.start()

    def step(self):
        if time.monotonic() - self.began > self.LONG:
            self.beat.stop()
            self.hide()
            return
        self.update()

    def paintEvent(self, _):
        t = time.monotonic() - self.began
        still = reduced_motion()
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        seen, out = (1.0, 0.0) if still else (back(t / .32), ease((t - self.LONG + .28) / .28))
        p.setOpacity(max(0.0, min(1.0, seen)) * (1 - out))
        whole = QRectF(self.rect()).adjusted(PAD, PAD, -PAD, -PAD)
        p.translate(0, (1 - seen) * 9 - out * 6)
        grow = 1.0 if still else ease((t - .10) / .34)              # сначала капля, потом она вытягивается под слово
        box = QRectF(whole.right() - 32 - (whole.width() - 32) * grow, whole.top(), 32 + (whole.width() - 32) * grow, 32)
        pill(p, box, 16)
        clip = QPainterPath()
        clip.addRoundedRect(box, 16, 16)
        p.setClipPath(clip, Qt.IntersectClip)
        russian = any("а" <= c.lower() <= "я" for c in self.now)
        old, new = ("EN", "РУ") if russian else ("РУ", "EN")
        turn = 1.0 if still else ease((t - .30) / .32)
        chip = QRectF(box.left(), box.top(), 42, 32)
        p.setPen(tinted(T["mu"], 1 - turn))
        p.setFont(self.font_)
        p.drawText(chip.translated(-16 * turn, 0), Qt.AlignCenter, old)
        p.setPen(tinted(T["ac"], turn))
        p.drawText(chip.translated(14 * (1 - turn), 0), Qt.AlignCenter, new)
        x = box.left() + 44
        for n, (a, b, wide) in enumerate(zip(self.was, self.now, self.cells)):
            roll = 1.0 if still else ease((t - .42 - n * .045) / .36)
            cell = QRectF(x, box.top(), wide, 32)
            p.setPen(tinted(T["mu"], 1 - roll))
            p.drawText(cell.translated(0, -17 * roll), Qt.AlignCenter, a)
            p.setPen(tinted(T["fg"], roll))
            p.drawText(cell.translated(0, 17 * (1 - roll)), Qt.AlignCenter, b)
            x += wide
