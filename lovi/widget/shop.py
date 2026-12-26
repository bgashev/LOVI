"""Мастерская своего виджета: задание для ИИ, ответ, замер, подгонка под размеры и «На рабочий стол»."""
import base64
import math
import re
import time
import uuid
from collections import OrderedDict

from PySide6.QtCore import QBuffer, QByteArray, QEasingCurve, QIODevice, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat
from ..llm.smooth import SmoothInput, SmoothLine
from ..pace import tune
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, animate, reduced_motion
from . import ask, net, shelf
from .desk import plate
from .kinds import Look

GAP = 14
IDEAS = (("Помодоро", "Таймер помодоро: 25 минут работы и 5 отдыха, старт, пауза и сброс"),
         ("До события", "Сколько дней осталось до 1 января, крупно, с названием события"),
         ("Вода за день", "Сколько стаканов воды выпито сегодня из восьми, плюс и минус"),
         ("Секундомер", "Секундомер с кругами: старт, круг, сброс"),
         ("Цитата", "Короткая мысль дня, новая каждый день из встроенного списка"))


_views = OrderedDict()


def scene(p, box, paper=None, radius=20):
    """Кусочек «рабочего стола» под примером: обои человека, а без них спокойный закат.

    Готовую картинку держим: ужимать большие обои заново на каждый кадр дорого."""
    k = p.device().devicePixelRatioF() * max(.1, math.hypot(p.transform().m11(), p.transform().m12()))
    key = paper.cacheKey() if paper is not None else T["bg"], round(box.width() * k), round(box.height() * k), round(radius * k)
    view = _views.get(key)
    if view is None:
        view = QPixmap(max(1, key[1]), max(1, key[2]))
        view.fill(Qt.transparent)
        q = QPainter(view)
        q.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        q.scale(view.width() / box.width(), view.height() / box.height())
        backdrop(q, QRectF(0, 0, box.width(), box.height()), paper, radius)
        q.end()
        _views[key] = view
        while len(_views) > 10:
            _views.popitem(last=False)
    else:
        _views.move_to_end(key)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawPixmap(box, view, QRectF(view.rect()))
    p.restore()


def backdrop(p, box, paper, radius):
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    if paper is not None:
        k = max(box.width() / paper.width(), box.height() / paper.height())
        w, h = box.width() / k, box.height() / k
        p.drawImage(box, paper, QRectF((paper.width() - w) / 2, (paper.height() - h) / 2, w, h))
    else:
        dark = QColor(T["bg"]).lightness() < 128
        fill = QLinearGradient(box.topLeft(), box.bottomRight())
        for at, colour in zip((0, .55, 1), ("#5B4152", "#84604F", "#33283A") if dark else ("#E7CDBB", "#D9B7A6", "#B9A3B8")):
            fill.setColorAt(at, QColor(colour))
        p.fillRect(box, fill)
    p.restore()


class Wide(Flat):
    """Кнопка на всю ширину: слово меняется плавно и никогда не обрезается."""

    def __init__(self, words, icon, main, slot, high=46):
        super().__init__(words, icon, main, slot, high)
        self.setMinimumWidth(60)
        self.setMaximumWidth(2000)
        self.usual, self.old, self.t, self.anim = (words, icon), None, 1.0, None
        self.live, self.waking = 1.0, None       # насколько кнопка проснулась
        self.back = QTimer(self)
        self.back.setSingleShot(True)
        self.back.setInterval(2600)
        self.back.timeout.connect(lambda: self.say(*self.usual))

    def say(self, words, icon):
        if (words, icon) == (self.text(), self.icon_name):
            return
        self.old = self.text(), self.icon_name
        self.setText(words)
        self.setAccessibleName(words)
        self.icon_name = icon
        halt(self.anim)
        self.anim = animate(self, 0.0, 1.0, 260, self.go, QEasingCurve.OutCubic)

    def tell(self, words, icon="ok"):
        self.say(words, icon)
        self.back.start()

    def go(self, value):
        self.t = value
        self.update()

    def allow(self, on):
        """Доступна или нет: краски проступают плавно."""
        if on == self.isEnabled() and self.live == float(on):
            return
        self.setEnabled(on)
        self.setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)
        halt(self.waking)
        self.waking = animate(self, self.live, float(on), 240, self.wake, QEasingCurve.OutCubic)

    def wake(self, value):
        self.live = value
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box, hot = QRectF(self.rect()), (self.underMouse() or self.hasFocus()) and self.isEnabled()
        faint = .38 + .62 * self.live
        p.setOpacity(faint)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["ac"], T["fg"], .12 if hot else 0) if self.main else blend(cool(), T["fg"], .08 if hot else 0))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        ink, metrics = QColor(T["on"] if self.main else T["fg"]), QFontMetricsF(face(13.5, 700))
        for (words, icon), force, shift in (((self.text(), self.icon_name), self.t, 12 * (1 - self.t)), (self.old or ("", ""), 1 - self.t, -12 * self.t)):
            if not words or force <= .01:
                continue
            wide = min(metrics.horizontalAdvance(words), box.width() - 60)
            x = box.center().x() - (wide + 26) / 2
            p.setOpacity(force * faint)
            art.sign(p, icon, QRectF(x, box.center().y() - 9 + shift, 18, 18), ink)
            text(p, QRectF(x + 26, shift, wide + 4, box.height()), words, 13.5, ink, 700, align=LEFT, elide=True)


def shape(p, box, size, ink, fill=None):
    """Силуэт плитки в её пропорциях: понятно без букв."""
    w, h = shelf.SIZES[size]
    k = min(box.width() / 670, box.height() / 330)
    spot = QRectF(0, 0, w * k, h * k)
    spot.moveCenter(box.center())
    p.setPen(QPen(QColor(ink), 1.5))
    p.setBrush(QColor(fill) if fill else Qt.NoBrush)
    p.drawRoundedRect(spot, 2.8, 2.8)


class Row:
    """Ряд размеров: рамка выбора не прыгает, а переезжает."""

    def __init__(self, shop, size):
        self.shop, self.size, self.now, self.anim = shop, size, None, None

    def pick(self, size):
        start, self.size = self.now if self.now is not None else float(list(shelf.SIZES).index(self.size)), size
        goal = float(list(shelf.SIZES).index(size))
        halt(self.anim)
        if reduced_motion() or not self.shop.isVisible():
            return self.go(goal)
        self.anim = animate(self.shop, start, goal, 260, self.go, QEasingCurve.OutCubic)

    def go(self, value):
        self.now = value
        self.shop.update()

    def lens(self, boxes):
        """Где сейчас рамка."""
        line = list(boxes.values())
        at = self.now if self.now is not None else list(shelf.SIZES).index(self.size)
        step = line[1].left() - line[0].left()
        return line[0].translated(step * at, 0)


class Stage(QWidget):
    """Предпросмотр на кусочке стола. Смена размера — плавное превращение. Если показываем часть, её можно таскать."""
    dragged = Signal(float, float)
    TURN = 1.9                       # секунд между превращениями пустой плитки

    def __init__(self, shop):
        super().__init__(shop)
        self.shop, self.view, self.held, self.anim = shop, None, None, None
        self.size_, self.fit_, self.now = "M", None, None
        self.birth, self.birth_anim, self.bloomed = None, None, False        # 0…1, пока виджет появляется
        self.began = time.monotonic()
        self.alive = QTimer(self)
        tune(self.alive)
        self.alive.timeout.connect(self.breathe)

    # --- плитка ---
    def zoom(self, size=None):
        w, h = shelf.SIZES[size or self.size_]
        return min(1.0, (self.width() - 36) / w, (self.height() - 36) / h)

    def goal(self):
        """Девять чисел: место плитки и как в неё вписана страница."""
        w, h = shelf.SIZES[self.size_]
        k, fit = self.zoom(), self.fit_
        return [self.width() / 2 - w * k / 2, self.height() / 2 - h * k / 2, w * k, h * k, fit[0], fit[1], fit[2] * k, fit[3] * k, fit[4] * k]

    def show_code(self, code, fit, size):
        fresh = self.view is None
        if fresh:
            from .web import View
            self.view = View(self, 28)
            ghost = self.ghost()
            self.now = [ghost.x(), ghost.y(), ghost.width(), ghost.height(), *fit]
            self.view.show()
        same = not fresh and self.view.code == code
        self.size_, self.fit_ = size, fit
        self.alive.stop()
        if fresh and self.isVisible() and not reduced_motion():
            self.view.run("veil()")
            self.birth, self.bloomed = 0.0, False
            halt(self.birth_anim)
            self.birth_anim = animate(self, 0.0, 1.0, self.BIRTH, self.bear, QEasingCurve.Linear, self.grown)
        if not same:
            self.view.put(code, self.goal()[4:])
        self.morph()

    # --- появление: набросок стягивается в точку, из неё волной раскрывается виджет, по краю пробегает свет ---
    BIRTH, SEED = 1650, .26

    def bear(self, value):
        self.birth = value
        if value >= self.SEED and not self.bloomed and self.view is not None:
            self.bloomed = True
            self.view.run("born(%r)" % QColor(T["ac"]).name())
        self.update()

    def grown(self):
        self.birth = None
        self.update()

    def hurry(self):
        """Не ждать конца: виджет нужен целиком прямо сейчас."""
        halt(self.birth_anim)
        self.birth_anim = None
        if self.birth is not None:
            self.birth = None
            if self.view is not None:
                self.view.run("bare()")
            self.update()

    def light(self, p, place):
        """Свет по краю: из середины верха в обе стороны, встречается внизу."""
        t = (self.birth - .42) / .58
        if t <= 0:
            return
        path = QPainterPath()
        box = place.adjusted(-2.5, -2.5, 2.5, 2.5)
        r = 30.0
        path.moveTo(box.center().x(), box.top())
        path.lineTo(box.right() - r, box.top())
        path.arcTo(QRectF(box.right() - 2 * r, box.top(), 2 * r, 2 * r), 90, -90)
        path.lineTo(box.right(), box.bottom() - r)
        path.arcTo(QRectF(box.right() - 2 * r, box.bottom() - 2 * r, 2 * r, 2 * r), 0, -90)
        path.lineTo(box.center().x(), box.bottom())
        head = 1 - (1 - min(1.0, t / .72)) ** 2.4
        gone = max(0.0, (t - .62) / .38)
        tail, steps, tone = .55, 34, QColor(T["ac"])
        points = [path.pointAtPercent(max(0.0, head - tail * (1 - n / steps))) for n in range(steps + 1)]
        for wide, power in ((7.0, .16), (2.2, 1.0)):                          # мягкое сияние и сама нить
            for n in range(steps):
                if points[n] == points[n + 1]:
                    continue
                tone.setAlphaF(max(0.0, min(1.0, ((n + 1) / steps) ** 1.8 * power * (1 - gone))))
                p.setPen(QPen(tone, wide, Qt.SolidLine, Qt.FlatCap))
                a, b = points[n], points[n + 1]
                p.drawLine(a, b)
                mid = 2 * box.center().x()
                p.drawLine(QPointF(mid - a.x(), a.y()), QPointF(mid - b.x(), b.y()))

    def seed(self, p, place):
        """Точка, в которую собрался набросок: вспыхивает и отдаёт свет волне."""
        t = self.birth / self.SEED
        near = max(0.0, 1 - abs(t - 1) / .55)
        if near <= 0:
            return
        tone, c = QColor(T["ac"]), place.center()
        p.setPen(Qt.NoPen)
        for r, power in ((26, .10), (15, .20), (6.5, 1.0)):
            tone.setAlphaF(near * power)
            p.setBrush(tone)
            p.drawEllipse(c, r * (.5 + .5 * near), r * (.5 + .5 * near))

    def morph(self):
        start, goal = list(self.now or self.goal()), self.goal()
        halt(self.anim)
        self.view.setAttribute(Qt.WA_TransparentForMouseEvents, self.shop.part is not None)
        self.setCursor(Qt.OpenHandCursor if self.shop.part is not None else Qt.ArrowCursor)
        if reduced_motion() or not self.isVisible() or start == goal:
            return self.stand(goal)
        self.anim = animate(self, 0.0, 1.0, 340, lambda v: self.stand([a + (b - a) * v for a, b in zip(start, goal)]), QEasingCurve.OutQuint)

    def stand(self, now):
        self.now = now
        if self.view is not None:
            self.view.setGeometry(*(round(v) for v in now[:4]))
            self.view.move_to(tuple(now[4:]))
        self.update()

    def move_part(self, fit):
        self.fit_ = fit
        halt(self.anim)
        self.stand(self.goal())

    def clear(self):
        halt(self.anim)
        halt(self.birth_anim)
        self.birth = None
        if self.view is not None:
            self.view.hide()
            self.view.deleteLater()
            self.view, self.now = None, None
        self.wake()
        self.update()

    def resizeEvent(self, _):
        if self.view is not None:
            halt(self.anim)
            self.stand(self.goal())

    # --- пустая: плитка сама показывает, какой бывает ---
    def wake(self):
        if self.view is None and self.isVisible() and not reduced_motion():
            self.alive.start()

    def showEvent(self, _):
        self.wake()

    def hideEvent(self, _):
        self.alive.stop()

    def breathe(self):
        self.update()

    def ghost(self):
        names = ["M", "L", "S", "T", "X"]
        if reduced_motion():
            turn, t = 0, 0.0
        else:
            turn, t = divmod((time.monotonic() - self.began) / self.TURN, 1)
        t = max(0.0, min(1.0, (t - .55) / .45))
        t = t * t * (3 - 2 * t)
        a, b = (shelf.SIZES[names[int(turn + n) % 5]] for n in (0, 1))
        k = min(1.0, (self.width() - 80) / 670, (self.height() - 110) / 330)
        w, h = (a[0] + (b[0] - a[0]) * t) * k, (a[1] + (b[1] - a[1]) * t) * k
        return QRectF(self.width() / 2 - w / 2, (self.height() - 48) / 2 - h / 2, w, h)

    # --- мышь ---
    def mousePressEvent(self, event):
        if self.shop.part is not None:
            self.held = event.position(), tuple(self.shop.part)
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.held:
            shift, k = event.position() - self.held[0], self.zoom()
            self.dragged.emit(self.held[1][0] + shift.x() / k, self.held[1][1] + shift.y() / k)

    def mouseReleaseEvent(self, _):
        self.held = None
        self.setCursor(Qt.OpenHandCursor if self.shop.part is not None else Qt.ArrowCursor)

    # --- вид ---
    def paintEvent(self, _):
        p = painter(self)
        box, page = QRectF(self.rect()), self.shop.page
        paper = page.paper()
        scene(p, box, page.clear_paper(), 22)
        place = QRectF(self.view.geometry()) if self.view is not None else self.ghost()
        spot = None
        if paper is not None:
            s = max(box.width() / paper.width(), box.height() / paper.height())
            spot = QRectF(paper.width() / 2 + (place.x() - box.center().x()) / s, paper.height() / 2 + (place.y() - box.center().y()) / s, place.width() / s, place.height() / s)
        look = Look(page.desk.state["look"], tones=page.desk.tones())
        plate(p, place, look, paper, spot, 28)
        if self.view is not None:
            if self.birth is not None:
                if self.birth < self.SEED:
                    self.bones(p, place, look, (self.birth / self.SEED) ** 2.2)
                self.seed(p, place)
                self.light(p, place)
            return
        self.bones(p, place, look)
        words = self.shop.empty()
        wide = min(box.width() - 40, QFontMetricsF(face(12.5, 600)).horizontalAdvance(words) + 58)
        note = QRectF(box.center().x() - wide / 2, box.bottom() - 52, wide, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(20, 18, 17, 205))
        p.drawRoundedRect(note, 18, 18)
        art.sign(p, "x" if self.shop.bad else "code", QRectF(note.left() + 14, note.center().y() - 8, 16, 16), "#FFFFFF")
        text(p, QRectF(note.left() + 38, note.top(), wide - 50, 36), words, 12.5, "#FFFFFF", 600, align=LEFT, elide=True)

    def bones(self, p, place, look, near=0.0):
        """Набросок содержимого; во время замера по нему бежит свет. near — насколько стянулся в середину."""
        if near > 0:
            p.save()
            c = place.center()
            p.translate(c)
            p.scale(1 - near, 1 - near)
            p.rotate(near * 14)
            p.translate(-c)
        ink = QColor(look.fg)
        ink.setAlphaF(.16)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        pad, w, h = 20.0, place.width(), place.height()
        p.drawRoundedRect(QRectF(place.left() + pad, place.top() + pad, w * .32, 9), 4.5, 4.5)
        big = min(h * .3, w * .22, 74)
        p.drawRoundedRect(QRectF(place.left() + pad, place.center().y() - big / 2, min(w - 2 * pad - 50, big * 2.4), big), 10, 10)
        p.drawRoundedRect(QRectF(place.left() + pad, place.bottom() - pad - 7, w - 2 * pad, 7), 3.5, 3.5)
        dot = min(40.0, h * .22)
        p.drawEllipse(QRectF(place.right() - pad - dot, place.center().y() - dot / 2, dot, dot))
        if self.shop.waits and not reduced_motion():
            at = (time.monotonic() * .9) % 1 * 1.6 - .3
            shine = QLinearGradient(place.topLeft(), place.topRight())
            glow, none = QColor(T["ac"]), QColor(T["ac"])
            glow.setAlphaF(.42)
            none.setAlphaF(0)
            for stop, tone in ((at - .22, none), (at, glow), (at + .22, none)):
                shine.setColorAt(max(0.0, min(1.0, stop)), tone)
            path = QPainterPath()
            path.addRoundedRect(place, 28, 28)
            p.fillPath(path, shine)
        if near > 0:
            p.restore()


class Shop(QWidget):
    """Три шага: описать, вставить ответ, посмотреть во всех размерах и поставить на стол."""
    done = Signal(dict)

    def __init__(self, page):
        super().__init__(page)
        self.page, self.found, self.part, self.waits, self.bad, self.ready_code = page, None, None, False, False, ""
        self.edits = None                              # виджет со стола, который сейчас меняют
        self.hot, self.raw, self.fresh, self.sent, self.glow, self.glow_anim = "", False, False, "", 0.0, None
        self.wish_row, self.size_row = Row(self, "M"), Row(self, "M")
        self.setMouseTracking(True)
        self.idea = SmoothLine(self)
        self.idea.setPlaceholderText("Например: сколько дней до отпуска")
        self.idea.returnPressed.connect(self.copy_task)
        self.make = Wide("Создать через ИИ", "ai", True, self.copy_task)
        self.make.setParent(self)
        self.idea.typed.connect(self.weigh)
        self.weigh()
        self.code = SmoothInput(self)
        self.code.setPlaceholderText("Вставь сюда код, который прислал ИИ")
        self.code.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.paste = Wide("Вставить ответ", "paste", False, self.paste_code)
        self.wish = SmoothLine(self)
        self.wish.setPlaceholderText("Что поправить? Например: цифры крупнее")
        self.wish.returnPressed.connect(self.copy_wish)
        self.mend = Wide("Скопировать правку для ИИ", "copy", False, self.copy_wish)
        self.look = Flat("Код", "code", slot=self.flip_raw, high=34)
        self.anew = Flat("Заменить", "paste", slot=self.start_over, high=34)
        self.stage = Stage(self)
        self.stage.dragged.connect(self.drag_part)
        self.go = Flat("На рабочий стол", "ok", True, self.finish, 44)
        self.piece = Flat("Показать часть", "crop", slot=self.turn_part, high=44)
        self.fix = Flat("Переделать через ИИ", "copy", slot=self.copy_fix, high=44)
        for item in (self.paste, self.mend, self.look, self.anew, self.go, self.piece, self.fix):
            item.setParent(self)
        self.clock = QTimer(self)
        self.clock.setSingleShot(True)
        self.clock.setInterval(450)
        self.clock.timeout.connect(self.measure)
        self.code.textChanged.connect(self.clock.start)
        self.ruler = None
        QGuiApplication.clipboard().dataChanged.connect(self.sniff)
        QGuiApplication.instance().applicationStateChanged.connect(lambda _: self.sniff())
        self.dress()
        self.sniff()
        self.sync()

    @property
    def size(self):
        return self.size_row.size

    @property
    def want(self):
        return self.wish_row.size

    # --- разметка ---
    def dress(self):
        base = cool().name()
        for field in (self.idea, self.wish):
            field.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 0; font-size: 13.5px; }} QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.code.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 10px 8px; font-family: Consolas, Menlo, monospace; font-size: 12px; }}"
                                f"QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")

    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        self.left = l = min(430, round(w * .38))
        self.roomy = h >= 540                          # в низком окне без строки идей
        y = 68
        self.idea.setGeometry(18, y, l - 36, 46)
        y += 56
        self.idea_y = y
        y += 40 if self.roomy else 0
        self.want_y = y
        y += 62
        self.make.setGeometry(18, y, l - 36, 46)
        self.ask_box = QRectF(0, 0, l, y + 62)
        self.code_box = QRectF(0, self.ask_box.bottom() + GAP, l, h - self.ask_box.bottom() - GAP)
        self.right = QRectF(l + GAP, 0, w - l - GAP, h)
        self.stage.setGeometry(round(self.right.left()) + 10, 10, round(self.right.width()) - 20, h - 212)
        self.sync()

    def idea_chips(self):
        """Готовые идеи: сколько поместилось в строку."""
        out, x, metrics = {}, 18.0, QFontMetricsF(face(12, 600))
        for name, _ in IDEAS if self.roomy else ():
            wide = metrics.horizontalAdvance(name) + 24
            if x + wide > self.left - 18:
                break
            out[name] = QRectF(x, self.idea_y, wide, 30)
            x += wide + 6
        return out

    def chips(self, box, y, high):
        w = (box.width() - 4 * 6) / 5
        return {size: QRectF(box.left() + n * (w + 6), y, w, high) for n, size in enumerate(shelf.SIZES)}

    def want_chips(self):
        return self.chips(QRectF(18, 0, self.left - 36, 10), self.want_y, 50)

    def size_chips(self):
        return self.chips(self.right.adjusted(18, 0, -18, 0), self.height() - 190, 66)

    def where(self, at):
        for name, box in self.idea_chips().items():
            if box.contains(at):
                return "i" + name
        for size, box in self.want_chips().items():
            if box.contains(at):
                return "w" + size
        if self.found:
            for size, box in self.size_chips().items():
                if box.contains(at):
                    return "s" + size
        return ""

    def mouseMoveEvent(self, event):
        hot = self.where(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = ""
        self.update()

    def mousePressEvent(self, event):
        key = self.where(event.position())
        if key[:1] == "i":
            self.idea.setText(dict(IDEAS)[key[1:]])
            self.idea.setFocus()
        elif key[:1] == "w":
            self.wish_row.pick(key[1:])
        elif key[:1] == "s":
            self.part = None
            self.size_row.pick(key[1:])
            self.show_it()
        self.sync()

    # --- задание ---
    def colours(self):
        tones = self.page.desk.tones()
        return self.page.desk.state["look"], QColor(tones["bg"]).lightness() < 128, QColor(tones["ac"]).name().upper(), QColor(tones["card"]).name().upper()

    def send(self, words):
        self.sent = words
        QGuiApplication.clipboard().setText(words)

    def weigh(self, *_):
        """Кнопка доступна, когда виджет описан хотя бы двумя словами."""
        good = len(re.findall(r"\w{2,}", self.idea.text())) >= 2
        self.make.allow(good)
        self.make.setToolTip("" if good else "Сначала опиши виджет, хватит двух-трёх слов")

    def copy_task(self):
        if not self.make.isEnabled():
            return self.idea.setFocus()
        self.edits = None
        self.send(ask.words(self.idea.text(), self.want, *self.colours()))
        self.make.tell("Скопировано, вставь в любой ИИ")

    def copy_wish(self):
        if not self.wish.text().strip():
            self.wish.setFocus()
            return self.mend.tell("Сначала напиши, что поправить", "text")
        self.send(ask.tweak(self.ready_code, self.wish.text(), self.size, *self.colours()))
        self.mend.tell("Скопировано, вставь в тот же чат")

    def copy_fix(self):
        now = self.found["w"], self.found["h"]
        if self.fake:
            self.send(ask.real(self.ready_code, self.idea.text(), self.size, *self.colours()))
        else:
            self.send(ask.remake(self.ready_code, self.size, now, *self.colours()))
        self.fix.setText("Скопировано")
        self.fix.icon_name = "ok"
        self.fix.update()
        QTimer.singleShot(2600, self.fix, lambda: (self.fix.setText("Переделать через ИИ"), setattr(self.fix, "icon_name", "copy"), self.fix.update()))

    # --- буфер: ответ уже скопирован, осталось нажать ---
    def sniff(self):
        try:
            words = QGuiApplication.clipboard().text()
        except RuntimeError:
            return
        low = words[:400_000].lower()
        good = (len(words) > 150 and words != self.sent and not ask.ours(words) and "<" in low and ("</html>" in low or "</style>" in low or "</div>" in low)
                and self.tidy(words) != self.ready_code)
        if good != self.fresh:
            self.fresh = good
            self.paste.main = good
            self.paste.usual = ("Ответ уже в буфере, вставить", "paste") if good else ("Вставить ответ", "paste")
            self.paste.back.stop()
            self.paste.say(*self.paste.usual)
            halt(self.glow_anim)
            self.glow_anim = animate(self, self.glow, float(good), 420, self.shine, QEasingCurve.OutCubic)
        self.sync()

    def shine(self, value):
        self.glow = value
        self.update()

    def paste_code(self):
        words = QGuiApplication.clipboard().text()
        if not words.strip() or ask.ours(words):
            return self.paste.tell("Скопируй сначала ответ ИИ", "text")
        self.raw = False
        self.code.setPlainText(words)

    def start_over(self):
        """Заменить: если новый ответ уже в буфере, берём его, иначе открываем пустое поле."""
        if self.fresh:
            return self.paste_code()
        self.raw = False
        self.code.clear()
        self.code.setFocus()

    def flip_raw(self):
        self.raw = not self.raw
        self.sync()

    # --- код ---
    @staticmethod
    def tidy(code):
        """ИИ любит обернуть код в ``` и дописать пояснение: берём только сам файл."""
        code = code.strip()
        if "```" in code:
            parts = code.split("```")
            code = max(parts[1::2] or [code], key=len)
            head, _, rest = code.partition("\n")
            if head.strip().lower() in ("html", "htm", "xml", ""):
                code = rest
        low = code.lower()
        start, end = low.find("<!doctype"), low.rfind("</html>")
        if start > 0:
            code, end = code[start:], end - start if end >= 0 else end
        return (code[:end + 7] if end > 0 else code).strip()

    def measure(self):
        code = self.tidy(self.code.toPlainText())
        if code and code == self.ready_code and self.found:
            return
        self.found, self.part, self.bad, self.ready_code = None, None, False, ""
        if not code:
            self.stage.clear()
            return self.sync()
        if len(code) > shelf.CODE:
            self.bad = "Код слишком большой: картинки внутри весят больше мегабайта"
        elif "<" not in code:
            self.bad = "Это не похоже на HTML"
        if self.bad:
            self.stage.clear()
            return self.sync()
        self.waits = True
        self.stage.clear()
        if self.ruler is None:
            from .web import Measure
            self.ruler = Measure(self)
            self.ruler.done.connect(self.measured)
        self.ready_code = code
        self.ruler.take(code)
        self.sniff()

    def measured(self, found):
        self.waits = False
        self.found, self.bad = found, "" if found else "Код не ответил. Проверь, что это целый HTML"
        if found:
            from .web import best
            self.size_row.pick(best(found))
            self.show_it()
        else:
            self.ready_code = ""
            self.stage.clear()
        self.sync()

    def fit_now(self, size=None):
        from .web import place
        size = size or self.size
        return place(self.found, size, tuple(self.part) if self.part is not None and size == self.size else None)

    def show_it(self):
        self.stage.show_code(self.ready_code, self.fit_now(), self.size)

    def take(self, one):
        """Свой виджет со стола: открываем его код, чтобы поправить."""
        self.edits, self.raw = one, False
        self.idea.setText("")
        self.code.setPlainText(one["data"]["code"])

    @property
    def fake(self):
        """Числа в виджете выдуманы: он про живые данные, но никуда за ними не ходит."""
        return bool(self.ready_code) and net.invents(self.ready_code, self.idea.text())

    def small(self, size=None):
        """Сколько точек будет самый мелкий текст в этом размере."""
        return round(self.found["m"] * self.fit_now(size)[4])

    def turn_part(self):
        self.part = [0.0, 0.0] if self.part is None else None
        self.show_it()
        self.sync()

    def drag_part(self, x, y):
        w, h = shelf.SIZES[self.size]
        a, b, _, _, k = self.fit_now()
        self.part = [min(0.0, max(min(0.0, w - a * k), x)), min(0.0, max(min(0.0, h - b * k), y))]
        self.stage.move_part(self.fit_now())

    def title(self):
        """Имя виджета: из описания или из самого кода."""
        name = self.idea.text().strip()
        found = re.search(r"<title[^>]*>([^<]{1,60})</title>", self.ready_code, re.I)
        name = found.group(1).strip() if found and found.group(1).strip() else name
        return (name[:1].upper() + name[1:])[:60]

    def verdict(self):
        """(главное, пояснение, плохо ли)."""
        f, k, px = self.found, self.fit_now()[4], self.small()
        w, h = shelf.SIZES[self.size]
        if self.fake:
            return "Данные выдуманы", "Виджет никуда за ними не ходит. Попроси ИИ взять настоящие", True
        if self.part is not None:
            return "Показана часть", "Потяни картинку, чтобы выбрать, какой кусок будет на столе", False
        if self.size in f["ad"]:
            if k > 1.01:
                return "Подогнал под размер", f"Увеличил всё содержимое в {k:.2g} раза, чтобы не было пустоты".replace(".", ","), px < 9
            return "Ложится сам", f"Самый мелкий текст {px} px", px < 9
        if px < 9:
            return f"Текст станет {px} px, прочитать не выйдет", f"Покажи часть или попроси ИИ переделать под {w}×{h}", True
        if k < .995:
            return f"Уменьшу до {round(k * 100)}%", f"Виджет {f['w']}×{f['h']}, самый мелкий текст будет {px} px, читается", False
        return "Встанет как есть", f"Виджет {f['w']}×{f['h']}, самый мелкий текст {px} px", False

    def mark(self, size, top):
        """Слово под размером."""
        if size == top:
            return "лучше всего"
        if self.small(size) < 9:
            return "мелко"
        k = self.fit_now(size)[4]
        return "подогнан" if size in self.found["ad"] else f"{round(k * 100)}%"

    def empty(self):
        return "Примеряю ко всем размерам" if self.waits else self.bad or "Здесь появится твой виджет"

    def sync(self):
        if not hasattr(self, "right"):
            return
        good, l, top = self.found is not None, self.left, round(self.code_box.top())
        bottom = self.height() - 18
        card = bool(self.ready_code) and not self.raw          # код принят: вместо простыни текста — карточка
        for item in (self.wish, self.mend, self.look, self.anew):
            item.setVisible(bool(self.ready_code) and (card or item in (self.look, self.anew)))
        self.look.move(l - 18 - self.look.width(), top + 14)
        self.anew.move(self.look.x() - 6 - self.anew.width(), top + 14)
        self.code.setVisible(not card)
        self.paste.setVisible(not self.ready_code)
        self.code.setGeometry(18, top + 58, l - 36, max(40, bottom - top - 58 - (0 if self.ready_code else 56)))
        self.paste.setGeometry(18, bottom - 46, l - 36, 46)
        self.mend.setGeometry(18, bottom - 46, l - 36, 46)
        self.wish.setGeometry(18, bottom - 102, l - 36, 46)
        self.go.setVisible(good)
        squeezed = good and not self.found["ad"] and (self.fit_now()[4] < .995 or self.part is not None)
        self.piece.setVisible(bool(squeezed))
        self.piece.setText("Уместить" if self.part is not None else "Показать часть")
        self.go.setText("Обновить на столе" if self.edits else "На рабочий стол")
        self.fix.setVisible(bool(good and self.part is None and self.verdict()[2]))
        x, y = round(self.right.right()) - 18, self.height() - 60
        for item in (self.go, self.piece, self.fix):
            if not item.isHidden():
                x -= item.width()
                item.move(x, y)
                x -= 8
        self.room = x
        self.update()
        self.stage.update()

    def finish(self):
        if not self.found:
            return
        if self.stage.birth is not None:             # ещё появляется: показать целиком и снять портрет уже с готового
            self.stage.hurry()
            return QTimer.singleShot(160, self, self.finish)
        w, h = shelf.SIZES[self.size]
        shot = self.stage.view.grab().toImage().scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        raw = QByteArray()
        out = QBuffer(raw)
        out.open(QIODevice.WriteOnly)
        shot.save(out, "PNG")
        self.done.emit({"id": uuid.uuid4().hex[:10], "name": self.title(), "code": self.ready_code, "fit": self.found, "part": self.part, "s": self.size,
                        "shot": base64.b64encode(bytes(raw)).decode()})

    # --- вид ---
    def paintEvent(self, _):
        if not hasattr(self, "right"):
            return
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        for box in (self.ask_box, self.code_box, self.right):
            p.drawRoundedRect(box, 26, 26)
        if self.glow > .01 and not self.ready_code:            # ответ в буфере: второй шаг мягко подсвечен
            tone = QColor(T["ac"])
            tone.setAlphaF(.09 * self.glow)
            p.setBrush(tone)
            p.drawRoundedRect(self.code_box, 26, 26)
        text(p, QRectF(20, 16, self.left - 40, 22), "1. Опиши виджет", 15, T["fg"], 700, align=LEFT)
        text(p, QRectF(20, 39, self.left - 40, 18), "Соберу задание для ChatGPT, Claude или другого ИИ", 12, T["mu"], 500, align=LEFT, elide=True)
        for name, box in self.idea_chips().items():
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .08 if self.hot == "i" + name else 0))
            p.drawRoundedRect(box, 15, 15)
            text(p, box, name, 12, T["fg" if self.hot == "i" + name else "mu"], 600)
        self.sizes(p, self.want_chips(), self.wish_row, "w")
        top = self.code_box.top()
        text(p, QRectF(20, top + 19, self.left - 240 if self.ready_code else self.left - 40, 24), "2. Ответ" if self.ready_code else "2. Вставь ответ", 15, T["fg"], 700, align=LEFT)
        if self.ready_code and not self.raw:
            self.receipt(p, top)
        if not self.found:
            text(p, QRectF(self.right.left() + 24, self.height() - 184, self.right.width() - 48, 22), "3. Посмотри и поставь на стол", 15, T["fg"], 700, align=LEFT)
            for n, words in enumerate(("Примерю ко всем пяти размерам и сам подгоню содержимое", "Без доступа к файлам, погоду и курсы берёт настоящие")):
                y = self.height() - 150 + n * 30
                art.sign(p, ("grid", "lock")[n], QRectF(self.right.left() + 25, y + 1, 17, 17), T["mu"])
                text(p, QRectF(self.right.left() + 52, y, self.right.width() - 76, 20), words, 12.5, T["mu"], 500, align=LEFT, elide=True)
            return
        from .web import best
        self.sizes(p, self.size_chips(), self.size_row, "s", best(self.found))
        title, note, bad = self.verdict()
        spot = QRectF(self.right.left() + 24, self.height() - 100, 34, 34)
        p.setPen(Qt.NoPen)
        soft = QColor(T["ac"])
        soft.setAlphaF(.16)
        p.setBrush(soft)
        p.drawEllipse(spot)
        art.sign(p, "eye" if bad else "ok", spot.adjusted(8.5, 8.5, -8.5, -8.5), T["ac"], 2.1)
        text(p, QRectF(spot.right() + 12, spot.top() - 3, self.right.right() - spot.right() - 36, 21), title, 15, T["ac"] if bad else T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(spot.right() + 12, spot.top() + 18, self.right.right() - spot.right() - 36, 18), note, 12.5, T["mu"], 500, align=LEFT, elide=True)

    def receipt(self, p, top):
        """Карточка принятого кода: имя, вес и что с ним сейчас."""
        room = self.wish.y() - 14 - (top + 58)
        if room < 44:
            return
        box = QRectF(18, top + 58, self.left - 36, min(76, room))
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(box, 18, 18)
        disc = QRectF(box.left() + 14, box.center().y() - 19, 38, 38)
        soft = QColor(T["ac"])
        soft.setAlphaF(.18)
        p.setBrush(soft)
        p.drawEllipse(disc)
        art.sign(p, "ok" if self.found else "code", disc.adjusted(10, 10, -10, -10), T["ac"], 2.1)
        kb = max(1, round(len(self.ready_code.encode()) / 1024))
        text(p, QRectF(disc.right() + 12, box.center().y() - 21, box.right() - disc.right() - 26, 21), self.title() or "Свой виджет", 14, T["fg"], 700, align=LEFT, elide=True)
        text(p, QRectF(disc.right() + 12, box.center().y() + 1, box.right() - disc.right() - 26, 18), f"{kb} КБ, " + ("примеряю к размерам" if self.waits else "данные: " + ", ".join(net.hosts(self.ready_code)) if net.hosts(self.ready_code) else "код принят"), 12, T["mu"], 500, align=LEFT, elide=True)

    def sizes(self, p, boxes, row, tag, top=""):
        """Ряд размеров с силуэтами; рамка выбора плавно ездит."""
        for size, box in boxes.items():
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["fg"], .06 if self.hot == tag + size else 0))
            p.drawRoundedRect(box, 16, 16)
        lens = row.lens(boxes)
        soft = QColor(T["ac"])
        soft.setAlphaF(.13)
        p.setPen(QPen(QColor(T["ac"]), 1.6))
        p.setBrush(soft)
        p.drawRoundedRect(lens.adjusted(.8, .8, -.8, -.8), 15.5, 15.5)
        for size, box in boxes.items():
            on = size == row.size
            ink = QColor(T["fg"] if on else T["mu"])
            if tag == "w":
                shape(p, QRectF(box.left(), box.top() + 8, box.width(), 17), size, ink)
                text(p, QRectF(box.left(), box.top() + 28, box.width(), 16), shelf.NAMES[size], 11.5, ink, 700)
                continue
            name = QFontMetricsF(face(13, 700)).horizontalAdvance(shelf.NAMES[size])
            x = box.center().x() - (name + 40) / 2
            shape(p, QRectF(x, box.top() + 12, 32, 18), size, ink)
            text(p, QRectF(x + 40, box.top() + 11, name + 4, 20), shelf.NAMES[size], 13, T["fg"], 700, align=LEFT)
            text(p, QRectF(box.left() + 4, box.top() + 37, box.width() - 8, 18), self.mark(size, top), 11.5, T["ac"] if size == top else T["mu"], 600, elide=True)
