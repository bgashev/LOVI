"""Содержимое QWERTY: что это даёт, проба тут же, счёт и белый список."""
import math
import os
import time

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..llm.edges import Edges
from ..llm.smooth import SmoothLine
from ..pace import tune
from ..prefs.kit import glass_switch
from ..studio import face, text
from ..voiceparts import Marked, cool
from ..widgets import T, animate, reduced_motion
from . import art, guard, morph, system
from .board import blend
from .hud import Drop, ease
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
        """Слово стоит на клавишах: они по очереди переворачиваются с тех букв на эти, а внизу переезжает раскладка."""
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        turn, t = (0, 2.4) if reduced_motion() else divmod(time.monotonic() - self.began, self.ONE)
        was, now = WORDS[int(turn) % len(WORDS)]
        if not self.on:
            t = min(t, .9)
        n, gap = len(was), 8
        tongue = self.height() >= 118                      # в низком окне переключатель раскладки прячем
        wide = min(70.0, (self.width() - gap * (n - 1) - 8) / n)
        high = min(wide * 1.16, self.height() - (46 if tongue else 14))
        x = (self.width() - n * wide - gap * (n - 1)) / 2
        top = (self.height() - high - (40 if tongue else 0)) / 2
        out = 0.0 if reduced_motion() else ease((t - self.ONE + .34) / .3)
        font = face(max(16, min(wide * .66, high * .52)), 800, True)
        base = cool()
        for i, (a, b) in enumerate(zip(was, now)):
            come = 1.0 if reduced_motion() else ease((t - i * .045) / .32)
            seen = come * (1 - out)
            if seen <= .01:
                continue
            turned = ease((t - 1.05 - i * .1) / .46)
            squash = max(.04, abs(math.cos(math.pi * turned)))
            lift = -12 * math.sin(math.pi * turned) + 18 * (1 - come) - 10 * out
            new = turned >= .5
            top_face = blend(base, T["ac"], 1) if new else blend(base, T["fg"], .05)
            key = QRectF(x + i * (wide + gap), top + lift + high * (1 - squash) / 2, wide, high * squash)
            radius = min(16.0, wide * .24)
            p.setOpacity(seen)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(top_face, "#000000", .28))                       # бортик клавиши
            p.drawRoundedRect(key.translated(0, 5 * squash), radius, radius)
            p.setBrush(top_face)
            p.drawRoundedRect(key, radius, radius)
            p.save()
            p.translate(key.center())
            p.scale(1, squash)
            p.setFont(font)
            p.setPen(QColor(T["on"] if new else T["fg" if self.on else "mu"]))
            p.drawText(QRectF(-wide / 2, -high / 2, wide, high), Qt.AlignCenter, b if new else a)
            p.restore()
        if tongue:
            russian = any("а" <= c <= "я" for c in was)
            move = ease((t - 1.0) / .42)
            spot = (1 - move if russian else move)          # 0 — EN, 1 — РУ
            pill = QRectF(self.width() / 2 - 48, top + high + 20, 96, 26)
            p.setOpacity(1 - out)
            p.setPen(Qt.NoPen)
            p.setBrush(base)
            p.drawRoundedRect(pill, 13, 13)
            p.setBrush(blend(base, T["ac"], .3))
            p.drawRoundedRect(QRectF(pill.x() + 3 + 45 * spot, pill.y() + 3, 45, 20), 10, 10)
            for k, word in enumerate(("EN", "РУ")):
                text(p, QRectF(pill.x() + 3 + 45 * k, pill.y() + 3, 45, 20), word, 11, T["fg" if abs(spot - k) < .5 else "mu"], 800)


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
        self.odd = {}                   # слово → почему похоже на мусор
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
        if not over:
            word = next((w for w, b in zip(self.words, self.boxes) if b.contains(at)), None)
            self.setToolTip(f"Похоже на мусор: {self.odd[word]}" if word in self.odd else "")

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
                       "Пока пусто. Впиши слово выше или дважды верни исправленное клавишей Backspace: оно ляжет сюда само.")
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
            if word in self.odd:                             # предлагаем убрать: пунктир, но слово пока на месте
                p.setPen(QPen(QColor(T["ac"]), 1.4, Qt.DashLine))
                p.setBrush(blend(cool(), T["ac"], .14))
                p.drawRoundedRect(box.adjusted(.7, .7, -.7, -.7), 18.3, 18.3)
                p.setPen(Qt.NoPen)
            text(p, box.adjusted(16, 0, -36, 0), word, 13.5, T["fg"], 600, align=LEFT, elide=True)
            hot, spot = word == self.over, self.cross(box)
            if hot:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(cool(), T["fg"], .14))
                p.drawEllipse(spot)
            art.sign(p, "x", spot.adjusted(8.5, 8.5, -8.5, -8.5), T["fg" if hot else "mu"])
            p.restore()


class Apps(White):
    """Программы со своим правилом. Щелчок по плашке меняет «молчу» на «осторожно»."""
    turned = Signal(str)
    WORDS = {"off": "молчу", "calm": "осторожно"}

    def __init__(self):
        super().__init__()
        from ..dock.faces import Album
        self.apps, self.album = {}, Album()
        self.later = QTimer(self)
        self.later.setInterval(60)
        self.later.timeout.connect(self.bring)

    def bring(self):
        if self.album.work():
            self.update()
        if not self.album.waits():
            self.later.stop()

    def show_apps(self, apps):
        self.apps = apps
        self.show_words(list(apps))
        self.update()

    def lay(self):
        size, small = QFontMetricsF(face(13.5, 600)), QFontMetricsF(face(12, 600))
        room, x, y, self.boxes = max(120, self.width()), 0.0, 0.0, []
        for name in self.words:
            app = self.apps.get(name, {})
            wide = min(room, size.horizontalAdvance(app.get("title", name)) + small.horizontalAdvance(self.WORDS[app.get("mode", "off")]) + 94)
            if x and x + wide > room:
                x, y = 0.0, y + self.HIGH + 8
            self.boxes.append(QRectF(x, y, wide, self.HIGH))
            x += wide + 8
        self.setMinimumHeight(round(y + self.HIGH + 6) if self.words else 0)
        self.update()

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if self.over:
            self.setToolTip("Убрать из списка")
        elif any(b.contains(event.position()) for b in self.boxes):
            self.setCursor(Qt.PointingHandCursor)
            self.setToolTip("Нажми, чтобы сменить: молчу или осторожно")

    def mouseReleaseEvent(self, event):
        spot = next(((w, b) for w, b in zip(self.words, self.boxes) if b.contains(event.position())), None)
        if spot and not self.cross(spot[1]).contains(event.position()):
            return self.turned.emit(spot[0])
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        if not self.words:
            p.setPen(QColor(T["mu"]))
            p.setFont(face(13, 500))
            p.drawText(QRectF(0, 4, self.width(), self.height()), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, "Пока работаю везде одинаково. Добавь программу, где мне лучше молчать или быть осторожнее.")
            return
        for name, box in zip(self.words, self.boxes):
            app = self.apps[name]
            p.save()
            if name in self.fresh:
                p.translate(box.center())
                p.scale(max(.01, self.t), max(.01, self.t))
                p.translate(-box.center())
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(box, 19, 19)
            icon = QRectF(box.left() + 9, box.top() + 8, 22, 22)
            pix = self.album.get({"id": "m:" + name, "k": "app", "path": app.get("path", ""), "target": app.get("path", ""), "name": app.get("title", name)})
            if pix is not None:
                p.drawPixmap(icon, pix, QRectF(pix.rect()))
            elif not self.later.isActive():
                self.later.start()
            words, size = self.WORDS[app["mode"]], QFontMetricsF(face(12, 600))
            side = size.horizontalAdvance(words) + 4
            text(p, QRectF(box.left() + 39, box.top(), box.width() - 39 - side - 44, self.HIGH), app.get("title", name), 13.5, T["fg"], 600, align=LEFT, elide=True)
            text(p, QRectF(box.right() - 38 - side, box.top(), side, self.HIGH), words, 12, T["ac"] if app["mode"] == "off" else T["mu"], 600, align=LEFT)
            hot, spot = name == self.over, self.cross(box)
            if hot:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(cool(), T["fg"], .14))
                p.drawEllipse(spot)
            art.sign(p, "x", spot.adjusted(8.5, 8.5, -8.5, -8.5), T["fg" if hot else "mu"])
            p.restore()


class Offer(QWidget):
    """Один раз, при первом включении: предложить запоминать свои слова. Само не включается."""
    answered = Signal(bool)

    def __init__(self, parent):
        super().__init__(parent)
        self.t = 0.0
        self.yes = Flat("Да, учись", "ok", True, lambda: self.leave(True), 44)
        self.no = Flat("Не надо", "x", False, lambda: self.leave(False), 44)
        for item in (self.yes, self.no):
            item.setParent(self)
        self.hide()

    def come(self):
        self.show()
        self.raise_()
        self.grow(1.0) if reduced_motion() else animate(self, 0.0, 1.0, 380, self.grow, QEasingCurve.OutCubic)

    def leave(self, answer):
        self.answered.emit(answer)
        self.hide() if reduced_motion() else animate(self, 1.0, 0.0, 220, self.grow, QEasingCurve.InCubic, self.hide)

    def grow(self, value):
        self.t = value
        self.resizeEvent(None)
        self.update()

    def resizeEvent(self, _):
        y = self.height() - 68 + round((1 - self.t) * 26)
        self.yes.move(24, y)
        self.no.move(24 + self.yes.width() + 10, y)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(self.t)
        p.translate(0, (1 - self.t) * 26)
        box = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["card"], T["ac"], .13))
        p.drawRoundedRect(box, 24, 24)
        art.sign(p, "fix:learn", QRectF(24, 22, 26, 26), T["ac"], 2)
        text(p, QRectF(62, 20, box.width() - 80, 30), "Учиться на твоих словах?", 19, T["fg"], 800, True, LEFT)
        p.setFont(face(13.5, 500))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(24, 58, box.width() - 48, box.height() - 130), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                   "Имена, бренды и термины, которые ты часто пишешь, сами попадут в белый список, и я перестану их трогать. Записываю только такие незнакомые слова, и только после третьего раза. Опечатки не запоминаю. Пароли не вижу, в сеть ничего не уходит.")


class Kinds(QWidget):
    """Как показать починку: живые образцы. Рисует их тот же код, что накрывает слово в чужом окне."""
    picked = Signal(str)
    HIGH, WORDS = 78, (("ghbdtn", "привет"), ("rfr", "как"), ("ltkf", "дела"))

    def __init__(self, value):
        super().__init__()
        self.value, self.hot, self.t, self.beat, self.shows = value, None, 0.0, 0.0, {}
        self.setMouseTracking(True)
        self.setAccessibleName("Анимация починки")
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.live)

    def showEvent(self, _):
        self.beat = time.monotonic()
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def live(self):
        now = time.monotonic()
        self.t, self.beat = self.t + min(.05, now - self.beat), now
        if not self.window().isMinimized() and not self.visibleRegion().isEmpty():
            self.update(self.visibleRegion())

    def columns(self):
        return max(2, self.width() // 148)

    def resizeEvent(self, _):
        self.setMinimumHeight(-(-len(morph.KINDS) // self.columns()) * (self.HIGH + 8) - 2)

    def cell(self, n):
        c = self.columns()
        w = (self.width() - (c - 1) * 8 - 6) / c
        return QRectF(n % c * (w + 8), n // c * (self.HIGH + 8), w, self.HIGH)

    def mouseMoveEvent(self, event):
        hot = next((n for n in range(len(morph.KINDS)) if self.cell(n).contains(event.position())), None)
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)

    def leaveEvent(self, _):
        self.hot = None

    def mousePressEvent(self, event):
        if self.hot is not None:
            self.value = morph.KINDS[self.hot][0]
            self.picked.emit(self.value)
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        for n, (key, name) in enumerate(morph.KINDS):
            box = self.cell(n)
            if not box.intersects(QRectF(event.rect())):
                continue
            on = key == self.value
            p.setPen(QPen(QColor(T["ac"]), 1.8) if on else Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .07 if self.hot == n else 0))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 18, 18)
            text(p, QRectF(box.left(), box.bottom() - 26, box.width(), 18), name, 12, T["fg" if on else "mu"], 700)
            turn = self.t / 3 + n * .29
            which, t = int(turn) % len(self.WORDS), (turn % 1) * 3 - .7
            was, now = self.WORDS[which]
            middle, y = box.center().x(), box.top() + 12
            if key not in morph.LONG:                        # капля и «без» просто меняют слово
                word = was if t < 0 else now
                text(p, QRectF(box.left(), y, box.width(), 26), word, 17, T["mu" if t < 0 else "fg"], 600)
                if key == "drop" and 0 <= t < 1.4:
                    out = min(1.0, t / .15) * min(1.0, (1.4 - t) / .2)
                    p.setOpacity(out)
                    chip = QRectF(box.right() - 40, box.top() + 6, 32, 19)
                    p.setPen(Qt.NoPen)
                    p.setBrush(blend(T["card"], T["ac"], .25))
                    p.drawRoundedRect(chip, 9.5, 9.5)
                    text(p, chip, "EN" if t < .4 else "РУ", 10.5, T["mu" if t < .4 else "ac"], 800)
                    p.setOpacity(1)
                continue
            name_ = key, which, T["fg"], T["ac"]
            if name_ not in self.shows:
                k = max(1.0, self.devicePixelRatioF())
                if len(self.shows) > 60:
                    self.shows.clear()
                a, b = (morph.typed(w, face(17, 600), T[c], k) for w, c in ((was, "mu"), (now, "fg")))
                self.shows[name_] = morph.Show(key, a, b), k
            show, k = self.shows[name_]
            p.save()
            p.setClipRect(box.adjusted(4, 3, -4, -26), Qt.IntersectClip)
            p.translate(middle - show.wide / k / 2, y)
            p.scale(1 / k, 1 / k)
            show.draw(p, t)
            p.restore()


art.PATHS.update({"fix:show": "M12 3l2.500 6.500L21 12l-6.500 2.500L12 21l-2.500-6.500L3 12l6.500-2.500z", "fix:learn": "M12 4L2.500 9l9.500 5l9.500-5zM6 11v5c3.500 3 8.500 3 12 0v-5M21.500 9v6", "fix:typo": "M4 17l5-12l5 12M6 13h6M15 19l2 2l4-5", "fix:flip": "M4 9h13l-3-3M20 15H7l3 3"})
FLIPS = (("shift", "Два Shift", "fix:flip"), ("pause", "Pause", "pause"), ("", "Нет", "x"))


class FixPage(QWidget):
    LOW = 214                       # высота нижней плашки с умениями

    def __init__(self, service, parent):
        super().__init__(parent)
        self.service = service
        self.roll = Roll(self)
        self.switch = Big(service.guarding, self.flip)
        self.switch.setParent(self)
        self.try_ = SmoothLine(self, 200)
        self.try_.setPlaceholderText("Набери ghbdtn и пробел")
        self.try_.typed.connect(self.tried)
        self.try_.installEventFilter(self)
        self.word = SmoothLine(self, 40)
        self.word.setPlaceholderText("Своё слово")
        self.word.returnPressed.connect(self.add)
        self.plus = Flat("Добавить", "plus", True, self.add, 46)
        self.plus.setParent(self)
        self.white = White()
        self.white.dropped.connect(lambda word: self.service.keep_white([w for w in self.service.white if w != word]))
        self.area = scroller(self.white, self)
        self.area.viewport().setGraphicsEffect(Edges(self.area, 40))
        self.sweep = Flat("Убрать", "x", True, self.clean, 34)
        self.stay = Flat("Оставить", "", False, self.forgive, 34)
        for item in (self.sweep, self.stay):
            item.setParent(self)
            item.hide()
        self.apps = Apps()
        self.apps.dropped.connect(lambda name: self.service.keep_apps({k: v for k, v in self.service.apps.items() if k != name}))
        self.apps.turned.connect(self.turn_app)
        self.app_area = scroller(self.apps, self)
        self.app_area.viewport().setGraphicsEffect(Edges(self.app_area, 40))
        self.more = Flat("Добавить программу", "plus", True, self.pick_app, 46)
        self.more.setParent(self)
        self.lists = Marked((("words", "Слова", "text"), ("apps", "Программы", "app"), ("show", "Анимация", "fix:show")), "words", 116)
        self.kinds = Kinds(self.service.smart("show"))
        self.kinds.picked.connect(self.choose_show)
        self.kind_area = scroller(self.kinds, self)
        self.kind_area.viewport().setGraphicsEffect(Edges(self.kind_area, 40))
        self.lists.setParent(self)
        self.lists.changed.connect(self.swap)
        from ..dock.page import Line
        self.typos = Line("fix:typo", "Чинить опечатки", "«првиет» и «прверка» исправятся сами", self.service.smart("typos"), lambda on: self.service.set_smart("typos", on))
        self.learn = Line("fix:learn", "Учиться на тебе", "Запомню твои имена и бренды", bool(self.service.smart("learn")), lambda on: self.service.set_smart("learn", on))
        self.keys = Marked(FLIPS, self.service.smart("flip"), 114)
        self.keys.changed.connect(lambda key: self.service.set_smart("flip", key))
        for item in (self.typos, self.learn, self.keys):
            item.setParent(self)
        self.offer = Offer(self)
        self.offer.answered.connect(self.answered)
        self.drop = None
        service.changed.connect(self.sync)
        self.dress()
        self.sync()
        self.swap("words")

    def dress(self):
        base = cool().name()
        for field in (self.try_, self.word):
            field.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: {28 if field is self.try_ else 23}px; padding: 0; font-size: {16 if field is self.try_ else 14}px; }}"
                                f"QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.update()

    # --- места ---
    def cards(self):
        w, h = self.width(), self.height()
        left = round((w - GAP) * .56)
        side = QRectF(left + GAP, 0, w - left - GAP, h)
        low = 98
        return {"main": QRectF(0, 0, left, h - self.LOW - GAP), "smart": QRectF(0, h - self.LOW, left, self.LOW), "count": QRectF(side.left(), 0, side.width(), 92),
                "white": QRectF(side.left(), 92 + GAP, side.width(), h - 92 - low - 2 * GAP), "quiet": QRectF(side.left(), h - low, side.width(), low)}

    def resizeEvent(self, _):
        cards = self.cards()
        box, white, smart = cards["main"], cards["white"], cards["smart"]
        self.switch.move(round(box.right()) - PAD - 76, 26)
        self.try_.setGeometry(PAD, round(box.bottom()) - 112, round(box.width()) - 2 * PAD, 56)
        self.roll.setGeometry(PAD, 86, round(box.width()) - 2 * PAD, max(40, self.try_.y() - 86 - 14))
        self.offer.setGeometry(14, round(box.bottom()) - 214, round(box.width()) - 28, 200)
        wide = round(smart.width()) - 2 * PAD
        for n, item in enumerate((self.typos, self.learn)):
            item.setGeometry(PAD, round(smart.top()) + 12 + n * 62, wide, 58)
        # слова на клавишах — только если рядом остаётся место для подписи, иначе значки с подсказкой
        worded = smart.width() >= 2 * PAD + 46 + 160 + 3 * 104
        self.keys.set_cell(104 if worded else 42)
        for item, (_, name, _) in zip(self.keys.buttons, FLIPS):
            item.setText("     " + name if worded else "")
            item.setAccessibleName(name)
            item.setToolTip("" if worded else name)
        self.keys.marks = [(name if worded else "", mark) for _, name, mark in FLIPS]
        self.keys.move(round(smart.right()) - PAD - self.keys.width(), round(smart.top()) + 154)
        x, wide = round(white.left()) + 22, round(white.width()) - 44
        low = self.tidy_room()
        self.lists.set_cell(min(116, (round(white.width()) - 28) // 3))      # узкая колонка — вкладки не режутся
        self.lists.move(round(white.left()) + 14, round(white.top()) + 18)
        y = round(white.top()) + 104
        self.plus.move(x + wide - self.plus.width(), y)
        self.word.setGeometry(x, y, wide - self.plus.width() - 8, 46)
        self.more.move(x, y)
        self.kind_area.setGeometry(x, y, wide + 12, max(30, round(white.bottom()) - 14 - y))
        self.stay.move(x + wide - self.stay.width(), y + 58)
        self.sweep.move(self.stay.x() - 8 - self.sweep.width(), y + 58)
        for area, more in ((self.area, low), (self.app_area, 0)):
            area.setGeometry(x, y + 60 + more, wide + 12, max(30, round(white.bottom()) - 14 - y - 60 - more))

    def tidy_room(self):
        """Сколько места занимает строка «похоже на мусор»."""
        return 46 if self.white.odd else 0

    def clean(self):
        """Человек нажал «Убрать»: только отмеченные."""
        self.service.keep_white([w for w in self.service.white if w not in self.white.odd])

    def forgive(self):
        self.service.keep_mine(list(self.white.odd))

    # --- дела ---
    def swap(self, where):
        self.where = where
        words = where == "words"
        for item in (self.word, self.plus, self.area):
            item.setVisible(words)
        for item in (self.sweep, self.stay):
            item.setVisible(words and bool(self.white.odd))
        for item in (self.more, self.app_area):
            item.setVisible(where == "apps")
        self.kind_area.setVisible(where == "show")
        self.update()

    def flip(self, on):
        if on != self.service.guarding:
            self.service.watch_layout(on)
        self.roll.set_on(on)
        if on and self.service.smart("learn") is None and self.isVisible():     # спрашиваем один раз, само не включается
            self.offer.come()
        self.update()

    def choose_show(self, key):
        self.service.set_smart("show", key)

    def answered(self, yes):
        self.service.set_smart("learn", yes)

    def sync(self):
        on = self.service.guarding
        if self.switch.isChecked() != on:
            self.switch.setChecked(on)
        self.roll.set_on(on)
        words, odd = self.service.white, self.service.suspects()
        if odd != self.white.odd:
            self.white.odd = odd
            self.sweep.setText(f"Убрать {len(odd)}")
            self.sweep.setFixedWidth(self.sweep.needs(self.sweep.text()))
            for item in (self.sweep, self.stay):
                item.setVisible(bool(odd) and getattr(self, "where", "words") == "words")
            if self.width() > 0:
                self.resizeEvent(None)
            self.white.update()
        if words != self.white.words:
            self.white.show_words(words)
        apps = self.service.apps
        if apps != self.apps.apps:
            self.apps.show_apps(apps)
        for line, key in ((self.typos, "typos"), (self.learn, "learn")):
            value = bool(self.service.smart(key))
            if line.isChecked() != value:
                line.blockSignals(True)
                line.setChecked(value)
                line.blockSignals(False)
                line.t = float(value)
                line.update()
        self.update()

    def add(self):
        words = [w for w in self.word.text().replace(",", " ").split() if guard.plain(w)]
        if not words:
            return self.word.setFocus()
        self.word.setText("")
        self.service.keep_mine(words)
        self.service.keep_white([*words, *self.service.white])

    # --- программы ---
    def pick_app(self):
        """Тот же выбор с поиском и значками, что и в сценариях."""
        from . import programs
        programs.Picker(self.parentWidget(), lambda one: self.put_app(one["target"]), links=False)

    def put_app(self, road):
        from ..dock.bar import Bar
        name = os.path.splitext(os.path.basename(road))[0].lower()
        self.service.keep_apps({name: {"title": Bar.nice(road), "path": road, "mode": "off"}, **self.service.apps})

    def turn_app(self, name):
        apps = self.service.apps
        if name in apps:
            apps[name] = {**apps[name], "mode": "calm" if apps[name]["mode"] == "off" else "off"}
            self.service.keep_apps(apps)
            self.apps.lay()

    def tried(self, line):
        """Проба: то же, что в любой программе, только прямо здесь."""
        if not line.endswith(" ") or not self.service.guarding or self.try_.textCursor().position() != len(line):
            return
        words = line.split()
        white = {guard.plain(w) for w in self.service.white}
        if not words or guard.plain(words[-1]) in white:
            return
        found = guard.correct(words[-1], self.kazakh(), words[-2] if len(words) > 1 else "")
        start = len(words) == 1 or words[-2].endswith((".", "!", "?", "…"))
        made = found[0] if found else guard.typo(words[-1], self.kazakh(), start=start, before=words[:-1]) if self.service.smart("typos") else None
        if not made:
            return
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
        if system.MAC:
            from .. import mackeys
            return bool(mackeys.Board().of("kk"))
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
        text(p, QRectF(PAD, 58, room - 90, 20), "Чинит на пробеле или перед Enter", 13, T["mu"], 500, align=LEFT, elide=True)
        y = main.bottom() - 42
        art.sign(p, "undo", QRectF(PAD + 6, y + 2, 16, 16), T["mu"])
        text(p, QRectF(PAD + 30, y, room - 30, 20), "Зря исправил? Backspace вернёт", 12.5, T["mu"], 500, align=LEFT, elide=True)
        box = cards["smart"]
        plate = QRectF(PAD, box.top() + 156, 34, 34)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["ac"], .18 if self.service.smart("flip") else 0))
        p.drawRoundedRect(plate, 11, 11)
        art.sign(p, "fix:flip", plate.adjusted(8.5, 8.5, -8.5, -8.5), T["ac"] if self.service.smart("flip") else T["mu"], 2)
        free = self.keys.x() - PAD - 46 - 12
        text(p, QRectF(PAD + 46, plate.top() - 3, free, 21), "Перевернуть слово", 14, T["fg"], 600, align=LEFT, elide=True)
        text(p, QRectF(PAD + 46, plate.top() + 18, free, 18), ({"shift": "Два Shift", "pause": "Pause"}.get(self.service.smart("flip"), "Выключено")), 12, T["mu"], 500, align=LEFT, elide=True)
        box = cards["count"]
        day, whole = self.service.counted()
        size = QFontMetricsF(face(34, 800, True))
        text(p, QRectF(box.left() + 22, box.top(), 140, box.height()), str(day), 34, T["fg"], 800, True, LEFT)
        x = box.left() + 22 + size.horizontalAdvance(str(day)) + 16
        text(p, QRectF(x, box.center().y() - 21, box.right() - x - 16, 21), "исправил сегодня", 14, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(x, box.center().y() + 1, box.right() - x - 16, 19), f"За всё время: {whole}", 12.5, T["mu"], 500, align=LEFT, elide=True)
        box = cards["white"]
        if self.where == "words" and self.white.odd:
            room = self.sweep.x() - box.left() - 22 - 10
            text(p, QRectF(box.left() + 22, self.sweep.y(), room, self.sweep.height()), "Похоже на мусор", 13.5, T["fg"], 700, align=LEFT, elide=True)
        mine = {"words": self.white.words, "apps": self.apps.words, "show": []}[self.where]
        if mine and self.lists.geometry().right() < box.right() - 70:
            text(p, QRectF(box.right() - 82, box.top() + 23, 60, 28), str(len(mine)), 15, T["mu"], 700, align=Qt.AlignRight | Qt.AlignVCenter)
        text(p, QRectF(box.left() + 22, box.top() + 70, box.width() - 44, 19), {"words": "Эти слова не трогаю никогда", "apps": "Где молчать или чинить только явное",
                                                                                 "show": "Как меняется слово в строке"}[self.where], 12.5, T["mu"], 500, align=LEFT, elide=True)
        box = cards["quiet"]
        text(p, QRectF(box.left() + 22, box.top() + 13, box.width() - 44, 18), "Здесь всегда молчу", 12.5, T["mu"], 600, align=LEFT)
        x, size = box.left() + 22, QFontMetricsF(face(12.5, 600))
        spare = box.width() - 44 - sum(size.horizontalAdvance(w) + 44 for _, w in QUIET) - 14
        tight = 44 if spare >= 0 else 34
        if spare < 0:                   # тесно — шрифт чуть меньше, зато значок не липнет к слову
            size, tight = QFontMetricsF(face(11.5, 600)), 38
        for icon, words in QUIET:
            wide = size.horizontalAdvance(words) + tight
            pill = QRectF(x, box.top() + 42, wide, 36)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(pill, 18, 18)
            left = x + (tight - 38) / 2 + 9 if tight >= 38 else x + 8
            art.sign(p, icon, QRectF(left, pill.center().y() - 7, 14, 14), T["mu"])
            text(p, QRectF(left + 19, pill.top(), wide - (left - x) - 16, 36), words, 12.5 if spare >= 0 else 11.5, T["fg"], 600, align=LEFT)
            x += wide + 7
