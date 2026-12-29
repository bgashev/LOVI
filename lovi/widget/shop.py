"""Мастерская своего виджета: задание для ИИ, ответ, замер, подгонка под размеры и «На рабочий стол»."""
import base64
import math
import random
import re
import time
import uuid
from collections import OrderedDict

from PySide6.QtCore import QBuffer, QByteArray, QEasingCurve, QIODevice, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from .. import mirror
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
from . import ask, assembly, lesson, net, shelf
from .desk import plate
from .kinds import Look
from .steps import Half, Steps

GAP = 14
IDEAS = (("Помодоро", "Таймер помодоро: 25 минут работы и 5 отдыха, старт, пауза и сброс", "clock"),
         ("До события", "Сколько дней осталось до 1 января, крупно, с названием события", "day"),
         ("Вода за день", "Сколько стаканов воды выпито сегодня из восьми, плюс и минус, вода плещется", "shop:drop"),
         ("Погода", "Погода в моём городе: живое небо, температура и ветер", "sun"),
         ("Курс", "Курс доллара и евро к моей валюте, стрелка вверх или вниз за день", "shop:coin"),
         ("Секундомер", "Секундомер с кругами: старт, круг, сброс", "again"),
         ("Мысль дня", "Короткая мысль дня, новая каждый день из встроенного списка", "quote"),
         ("Решить за меня", "Монетка, которая решает за меня: да или нет, красиво крутится", "shop:coin"))
art.PATHS.update({"shop:drop": "M12 3s6.500 7 6.500 11.500a6.500 6.500 0 0 1-13 0C5.500 10 12 3 12 3M9 15a3 3 0 0 0 3 3", "shop:go": "M9 6l6 6l-6 6", "shop:coin": "M12 4a8 8 0 1 0 0 16a8 8 0 0 0 0-16M9.500 9h5M9.500 12h5M12 9v7"})

# частые правки: нажал, и пожелание уже написано
WISHES = (("Крупнее", "Главное сделай заметно крупнее", "text"), ("Живее", "Больше движения и жизни, но без суеты", "bolt"), ("Спокойнее", "Спокойнее: меньше движения и деталей", "moon"),
          ("Богаче", "В больших размерах покажи больше полезного", "grid"), ("Проще", "Проще: одна мысль и меньше слов", "broom"), ("Другая идея", "Придумай другую метафору, необычнее", "wand"))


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


def assemble(blocks):
    """Файл из блоков ответа. Если ИИ разрезал его на HTML, CSS и JS, склеиваем обратно."""
    if not blocks:
        return ""
    pages = [b for k, b in blocks if re.search(r"<(!doctype|html|body|main|div)\b", b, re.I) and k not in ("css", "js", "javascript")]
    if not pages:
        return max((b for _, b in blocks), key=len)
    page = max(pages, key=len)
    for tag, kinds in (("style", ("css",)), ("script", ("js", "javascript"))):
        extra = "\n".join(b.strip() for k, b in blocks if k in kinds and b.strip() and b.strip() not in page)
        if not extra:
            continue
        page = re.sub(r'<link\b[^>]*href="(?!https?:)[^"]*\.css"[^>]*>' if tag == "style"
                      else r'<script\b[^>]*src="(?!https?:)[^"]*\.js"[^>]*>\s*</script>', "", page, flags=re.I)
        at = page.lower().rfind("</head>" if tag == "style" else "</body>")
        at = len(page) if at < 0 else at
        page = f"{page[:at]}<{tag}>\n{extra}\n</{tag}>\n{page[at:]}"
    return page


class Wish(SmoothLine):
    """Описание целиком на виду: длинная мысль переносится по строкам, а Enter по-прежнему нажимает кнопку."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.document().setDocumentMargin(13)

    def wheelEvent(self, event):
        SmoothInput.wheelEvent(self, event)

    def resizeEvent(self, event):
        SmoothInput.resizeEvent(self, event)
        if self.viewportMargins().left():
            self.setViewportMargins(0, 0, 0, 0)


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


class Muse(Wide):
    """«Придумать»: игральная кость катится и встаёт новой гранью."""
    PIPS = {1: ((0, 0),), 2: ((-1, -1), (1, 1)), 3: ((-1, -1), (0, 0), (1, 1)), 4: ((-1, -1), (1, -1), (-1, 1), (1, 1)), 5: ((-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)), 6: ((-1, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (1, 1))}

    def __init__(self, slot):
        super().__init__("Придумать за меня", "blank", False, slot)
        self.side, self.was, self.turn, self.rolling = 5, 5, 1.0, None
        self.setToolTip("Каждый раз совсем другой персонаж")

    def roll(self):
        self.was, self.side = self.side, random.choice([n for n in self.PIPS if n != self.side])
        halt(self.rolling)
        if reduced_motion() or not self.isVisible():
            return self.spin(1.0)
        self.rolling = animate(self, 0.0, 1.0, 520, self.spin, QEasingCurve.OutBack)

    def spin(self, value):
        self.turn = value
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        p, ink = painter(self), QColor(T["fg"])
        p.translate(self.width() / 2 - ((QFontMetricsF(face(13.5, 700)).horizontalAdvance(self.text()) + 26) / 2 - 9 if self.text() else 0), self.height() / 2 - 3.5 * math.sin(max(0.0, min(1.0, self.turn)) * math.pi))
        p.rotate(180 * self.turn)
        p.setPen(QPen(ink, 1.7))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(-7.5, -7.5, 15, 15), 4, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        for x, y in self.PIPS[self.side if self.turn > .5 else self.was]:
            p.drawEllipse(QPointF(x * 3.6, y * 3.6), 1.35, 1.35)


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

    @property
    def teaches(self):
        """Виджета ещё нет, и ничего не сломалось: показываем, как это делается."""
        return self.view is None and not self.shop.waits and not self.shop.bad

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
        if getattr(self.shop.page, "gliding", None) is not None:       # раздел ещё въезжает: под ним не рисуем
            return
        self.update()
        if self.teaches:
            self.shop.follow()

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
    def under(self, p, whole=True):
        """Стол и подложка плитки: на них ляжет сама страница."""
        box, page = QRectF(self.rect()), self.shop.page
        paper, spot = page.paper(), None
        if whole:
            scene(p, box, page.clear_paper(), 22)
        place = QRectF(self.view.geometry()) if self.view is not None else self.ghost()
        if paper is not None:
            s = max(box.width() / paper.width(), box.height() / paper.height())
            spot = QRectF(paper.width() / 2 + (place.x() - box.center().x()) / s, paper.height() / 2 + (place.y() - box.center().y()) / s, place.width() / s, place.height() / s)
        look = Look(page.desk.state["look"], tones=page.desk.tones())
        plate(p, place, look, paper, spot, 28, hidden=self.view is not None)
        return place, look, paper, spot

    def paintEvent(self, _):
        p = painter(self)
        box, page = QRectF(self.rect()), self.shop.page
        if self.teaches and self.shop.step == 0:
            return assembly.draw(p, box, 1.0 if reduced_motion() else time.monotonic() - self.began, self.shop.idea.text())
        scene(p, box, page.clear_paper(), 22)
        if self.teaches:
            which, t = self.shop.scene_now()
            veil = QPainterPath()
            veil.addRoundedRect(box, 22, 22)
            p.fillPath(veil, QColor(14, 12, 18, 120))
            return lesson.draw(p, box, which, t)
        place, look, *_ = self.under(p, False)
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


class Shop(Steps, QWidget):
    """Три шага, раскрыт всегда один: описать, отнести задание ИИ, поправить и поставить на стол. Справа живая подсказка,
    что делать сейчас, а потом сам виджет."""
    done = Signal(dict)
    TITLE, KIND = ("Что", "создаём?"), "widget"

    def __init__(self, page):
        super().__init__(page)
        self.page, self.found, self.part, self.waits, self.bad, self.ready_code = page, None, None, False, False, ""
        self.edits = None                              # виджет со стола, который сейчас меняют
        self.hot, self.raw, self.fresh, self.sent, self.glow, self.glow_anim = "", False, False, "", 0.0, None
        self.size_row = Row(self, "M")
        self.start_steps()
        self.setMouseTracking(True)
        self.idea = Wish(self)
        self.idea.setPlaceholderText("Опишите виджет, желательно детально")
        self.idea.limit, self.rolled = 1500, 0
        self.idea.returnPressed.connect(self.copy_task)
        self.muse = Muse(self.invent)
        self.muse.setParent(self)
        self.muse.setToolTip("Придумать за меня")
        self.make = Wide("Создать виджет", "ai", True, self.copy_task)
        self.make.setParent(self)
        self.idea.typed.connect(self.weigh)
        self.idea.typed.connect(self.stretch)
        self.weigh()
        self.code = SmoothInput(self)
        self.code.setPlaceholderText("Вставь сюда код, который прислал ИИ")
        self.code.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.paste = Wide("Вставить ответ", "paste", False, self.paste_code)
        self.again = Half("Задание ещё раз", "copy", -1, self.copy_again)
        self.hand = Half("Вставить вручную", "code", 1, self.flip_raw)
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
        self.show_ai = Flat("Показать ИИ", "image", slot=self.copy_shot, high=44)
        self.show_ai.setToolTip("Снимок виджета во всех размерах. Вставь его в тот же чат: ИИ увидит, что вышло, и сам исправит")
        self.shooting = None
        for item in (self.paste, self.again, self.hand, self.mend, self.look, self.anew, self.go, self.piece, self.fix, self.show_ai):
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

    want = "M"                                       # с чего ИИ начинает раскладку; остальные размеры виджет обязан уметь сам

    def scene_now(self):
        """(сценка, её доля): на первом шаге показываем весь путь, на втором только то, что делать в чате."""
        row = (0, 1, 2, 3) if self.step == 0 else (1, 2)
        if reduced_motion():
            return row[0], .66
        n, t = divmod((time.monotonic() - self.born) / lesson.LONG, 1)
        return row[int(n) % len(row)], t

    def follow(self):
        now = self.scene_now()[0]
        if now != self.shown:
            self.shown = now
        self.update(QRectF(self.right.left(), self.height() - 200, self.right.width(), 200).toAlignedRect())

    # --- разметка ---
    def dress(self):
        base = cool().name()
        for field in (self.idea, self.wish):
            field.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 0; font-size: 13.5px; }} QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.code.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 16px; padding: 10px 8px; font-family: Consolas, Menlo, monospace; font-size: 12px; }}"
                                f"QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")

    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        self.left = min(430, round(w * .38))
        halt(self.flow_anim)
        self.flow = None
        self.right = QRectF(self.left + GAP, 0, w - self.left - GAP, h)
        self.sync()

    def invent(self):
        self.muse.roll()
        self.idea.setText(IDEAS[self.rolled % len(IDEAS)][1])
        self.rolled += 1

    def raw_field(self):
        return self.raw

    def wish_chips(self):
        """Готовые пожелания между карточкой и полем: сколько поместилось."""
        if self.step != 2 or not self.found or self.raw:
            return {}
        out, top, low = {}, self.cards()[2].top() + 110 + 76 + 44, self.wish.y() - 12
        w = (self.left - 36 - 8) / 2
        for n, (name, *_) in enumerate(WISHES):
            box = QRectF(18 + n % 2 * (w + 8), top + n // 2 * 44, w, 36)
            if box.bottom() <= low:
                out[name] = box
        return out

    def chips(self, box, y, high):
        w = (box.width() - 4 * 6) / 5
        return {size: QRectF(box.left() + n * (w + 6), y, w, high) for n, size in enumerate(shelf.SIZES)}

    def size_chips(self):
        return self.chips(self.right.adjusted(18, 0, -18, 0), self.height() - 190, 66)

    def where(self, at):
        if self.step and self.back_spot().contains(at):
            return self.back_to()
        for name, box in self.wish_chips().items():
            if box.contains(at):
                return "e" + name
        for name, box in self.chat_chips().items():
            if box.contains(at):
                return "c" + name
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
        if key[:1] == "c":
            self.open_chat(key[1:])
        elif key[:1] == "e":
            self.wish.setText(next(words for name, words, _ in WISHES if name == key[1:]))
            self.wish.setFocus()
        elif key[:1] == "g":
            self.raw = False
            self.open_step(int(key[1:]))
        elif key[:1] == "s":
            self.part = None
            self.size_row.pick(key[1:])
            self.show_it()
        self.sync()

    def copy_again(self):
        self.send(ask.words(self.idea.text(), self.want, *self.colours()))
        self.again.setText("Скопировано")
        QTimer.singleShot(1800, self.again, lambda: (self.again.setText("Задание ещё раз"), self.sync()))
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

    def have_code(self):
        """Код сделан заранее: берём из буфера, а если там другое — открываем пустое поле."""
        self.edits, self.asked, words = None, "", QGuiApplication.clipboard().text()
        self.open_step(1)
        if words.strip() and not ask.ours(words) and "</" in words:
            self.raw = False
            return self.code.setPlainText(words)
        if not self.raw:
            self.flip_raw()
        self.code.clear()
        self.code.setFocus()

    def copy_task(self):
        if not self.make.isEnabled():
            return self.idea.setFocus()
        self.edits = None
        self.send(ask.words(self.idea.text(), self.want, *self.colours()))
        self.raw, self.asked = False, ""
        self.open_step(1)
        self.show_chat(self.ai)

    def copy_wish(self):
        if not self.wish.text().strip():
            self.wish.setFocus()
            return self.mend.tell("Сначала напиши, что поправить", "text")
        self.carry(ask.tweak(self.ready_code, self.wish.text(), self.size, *self.colours()))
        self.mend.tell("Скопировано: вставь в чат, ответ подхвачу")

    def copy_fix(self):
        now = self.found["w"], self.found["h"]
        if self.fake:
            self.carry(ask.real(self.ready_code, self.idea.text(), self.size, *self.colours()))
        elif self.found.get("cut"):
            self.carry(ask.tweak(self.ready_code, ask.troubles(self.found["cut"]), self.size, *self.colours()))
        else:
            self.carry(ask.remake(self.ready_code, self.size, now, *self.colours()))
        self.fix.setText("Скопировано")
        self.fix.icon_name = "ok"
        self.fix.update()
        QTimer.singleShot(2600, self.fix, lambda: (self.fix.setText("Переделать через ИИ"), setattr(self.fix, "icon_name", "copy"), self.fix.update()))

    # --- снимок для ИИ: плитка сама проходит все размеры ---
    def copy_shot(self):
        if self.shooting is not None or not self.found:
            return
        self.stage.hurry()
        self.shooting = {"code": self.ready_code, "home": self.size, "left": list(shelf.SIZES), "got": {}}
        self.show_ai.setText("Снимаю…")
        self.sync()
        self.next_shot()

    def next_shot(self):
        now = self.shooting
        if now is None:
            return
        if not now["left"] or now["code"] != self.ready_code or not self.isVisible():
            return self.shots_done()
        size = now["left"].pop(0)
        self.stage.show_code(self.ready_code, self.fit_now(size), size)
        QTimer.singleShot(1100, self, lambda: self.take_shot(size))           # превращение, раскладка и спокойный кадр

    def take_shot(self, size):
        now = self.shooting
        if now is None or self.stage.view is None or now["code"] != self.ready_code:
            return self.shots_done()
        view, d = self.stage.view, self.stage.devicePixelRatioF()
        place = QRectF(view.geometry())
        image = QImage((place.size() * d).toSize(), QImage.Format_RGB32)
        image.setDevicePixelRatio(d)
        p = painter(image)
        p.translate(-place.topLeft())
        self.stage.under(p)
        seen = view.grab()
        p.drawPixmap(place, seen, QRectF(seen.rect()))
        p.end()
        w, h = shelf.SIZES[size]
        image.setDevicePixelRatio(1)
        now["got"][size] = image.scaled(w * 2, h * 2, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.next_shot()

    def shots_done(self):
        now, self.shooting = self.shooting, None
        whole = now is not None and len(now["got"]) == len(shelf.SIZES) and now["code"] == self.ready_code
        if whole:
            cell = lambda s: (f"{s}  {shelf.SIZES[s][0]}×{shelf.SIZES[s][1]}", now["got"][s])
            self.sent, self.waiting = "", True
            QGuiApplication.clipboard().setImage(mirror.sheet(ask.LOOKS, [[cell("S"), cell("M")], [cell("L"), cell("T")], [cell("X")]]))
            if self.asked:
                self.open_step(1)
                self.show_chat(self.asked)
        if self.found:
            self.show_it()
        self.show_ai.setText("Снимок скопирован" if whole else "Показать ИИ")
        self.show_ai.icon_name = "ok" if whole else "image"
        QTimer.singleShot(2600, self.show_ai, lambda: (self.show_ai.setText("Показать ИИ"), setattr(self.show_ai, "icon_name", "image"), self.sync()))
        self.sync()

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
            if good and self.isVisible() and (self.step == 1 and not self.ready_code or self.waiting):      # ждали именно его: подхватываем сами
                self.paste.say("Поймал ответ", "ok")
                QTimer.singleShot(650, self, self.catch)
        self.sync()

    def shine(self, value):
        self.glow = value
        self.update()

    def catch(self):
        if self.fresh and (self.step == 1 and not self.ready_code or self.waiting):
            self.waiting = False
            self.paste_code()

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
        self.raw = True
        self.code.clear()
        self.measure()
        self.open_step(1)
        self.show_chat(self.asked or self.ai)
        self.code.setFocus()

    def flip_raw(self):
        self.raw = not self.raw
        self.hand.setText("Как было" if self.raw else "Вставить вручную")
        self.hand.icon_name = "undo" if self.raw else "code"
        self.sync()

    # --- код ---
    @staticmethod
    def tidy(code):
        """ИИ любит обернуть код в ``` и дописать пояснение: берём только сам файл."""
        code = code.strip()
        if "```" in code:
            blocks = []                             # (язык, содержимое)
            for part in code.split("```")[1::2]:
                head, _, rest = part.partition("\n")
                head = head.strip().lower()
                blocks.append((head, rest) if re.fullmatch(r"[a-z]*", head) else ("", part))
            code = assemble(blocks) or code
        low = code.lower()
        start, end = low.find("<!doctype"), low.rfind("</html>")
        if start < 0:                               # без <!DOCTYPE>: слова перед кодом всё равно не код
            found = re.search(r"^[ \t]*<(html|head|body|style|script|meta|div|main|svg|canvas)\b", code, re.I | re.M)
            start = found.start() if found else -1
        if start > 0:
            code, end = code[start:], end - start if end >= 0 else end
        code = code[:end + 7] if end > 0 else code
        if not re.search(r'=\s*"', code):           # все кавычки атрибутов «умные»: чат заменил их при копировании
            code = re.sub(r'=\s*[“”„]([^“”„"<>\n]*)[“”]', r'="\1"', code)
        return code.strip()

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
            self.bad = ("ИИ прислал только кусок (стили или скрипт). Напиши ему: «пришли весь файл одним блоком»" if "{" in code
                        else "Это не похоже на HTML")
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
        if self.step != 2:
            self.raw = False
            self.open_step(2)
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
        cut = f.get("cut", {}).get(self.size)
        if cut and self.part is None:
            return f"Обрезано: «{cut[0]}»", "Задание для ИИ уже знает, где и что не поместилось", True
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
        good, l, boxes = self.found is not None, self.left, self.cards()
        card = bool(self.ready_code) and not self.raw          # код принят: вместо простыни текста — карточка
        first, chat, last = boxes
        self.lay_start()
        fits = lambda item, box: item.geometry().top() >= box.top() + 50 and item.geometry().bottom() <= box.bottom() - 6
        bottom = round(chat.bottom()) - 18
        self.lay_answer(bottom)
        self.code.setGeometry(18, round(chat.top()) + 68, l - 36, max(40, bottom - round(chat.top()) - 68 - 104))
        for item, on in ((self.paste, True), (self.hand, True), (self.again, True), (self.code, self.raw)):
            item.setVisible(self.step == 1 and on and fits(item, chat))
        top, bottom = round(last.top()), round(last.bottom()) - 18
        if self.step == 2 and self.raw:
            self.code.setGeometry(18, top + 108, l - 36, max(40, bottom - top - 108))
            self.code.setVisible(fits(self.code, last))
        self.look.setText("Скрыть код" if self.raw else "Код")
        self.look.move(18, top + 64)
        self.anew.move(self.look.x() + self.look.width() + 6, top + 64)
        self.name_mend()
        self.mend.setGeometry(18, bottom - 46, l - 36, 46)
        self.wish.setGeometry(18, bottom - 102, l - 36, 46)
        for item, on in ((self.wish, card), (self.mend, card), (self.look, True), (self.anew, True)):
            item.setVisible(self.step == 2 and on and bool(self.ready_code) and fits(item, last))
        self.go.setVisible(good)
        squeezed = good and not self.found["ad"] and (self.fit_now()[4] < .995 or self.part is not None)
        self.piece.setVisible(bool(squeezed))
        self.piece.setText("Уместить" if self.part is not None else "Показать часть")
        self.go.setText("Обновить на столе" if self.edits else "На рабочий стол")
        self.fix.setVisible(bool(good and self.part is None and self.verdict()[2]))
        self.show_ai.setVisible(good and self.part is None)
        x, y = round(self.right.right()) - 18, self.height() - 60
        for item in (self.go, self.piece, self.fix, self.show_ai):
            if not item.isHidden():
                x -= item.width()
                item.move(x, y)
                x -= 8
        self.room = x
        bare = self.step == 0 and not self.found and not self.waits and not self.bad      # показывать нечего: сцена во всю половину
        self.stage.setGeometry(round(self.right.left()) + 10, 10, round(self.right.width()) - 20, self.height() - (20 if bare else 212))
        self.stage.setVisible(True)
        self.keep_time()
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
        p.drawRoundedRect(self.right, 26, 26)
        for n, box in enumerate(self.cards()):
            self.step_card(p, n, box)
        if not self.found:
            return self.guide(p)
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

    def has_answer(self):
        return bool(self.ready_code)

    def step_card(self, p, n, box):
        """Плашка шага: номер, значок и слова; пройденный отмечен галочкой, открытый показывает своё содержимое."""
        self.frame_card(p, n, box)
        if n != self.step or box.height() < 120:
            return
        p.save()
        p.setClipRect(box.adjusted(0, 56, 0, -8), Qt.IntersectClip)
        if n == 2 and self.ready_code and not self.raw:
            self.receipt(p, box.top() + 50)
            chips = self.wish_chips()
            if chips:
                text(p, QRectF(20, min(b.top() for b in chips.values()) - 29, 240, 22), "Что поправить", 12, T["mu"], 600, align=LEFT)
            for name, spot in chips.items():
                sign = next(i for t, _, i in WISHES if t == name)
                p.setPen(Qt.NoPen)
                p.setBrush(blend(cool(), T["fg"], .08 if self.hot == "e" + name else 0))
                p.drawRoundedRect(spot, 12, 12)
                art.sign(p, sign, QRectF(spot.left() + 11, spot.center().y() - 8, 16, 16), T["ac"], 2)
                text(p, spot.adjusted(36, 0, -8, 0), name, 12.5, T["fg"], 600, align=LEFT, elide=True)
        p.restore()

    def guide(self, p):
        """Справа внизу словами то, что сейчас показывает сценка."""
        if self.step == 0 and not self.waits and not self.bad:
            return
        left, y, room = self.right.left() + 24, self.height() - 176, self.right.width() - 48
        if self.waits or self.bad:
            rows = ("eye" if self.bad else "grid", "Не получилось" if self.bad else "Примеряю", self.bad or "Смотрю, как виджет ложится в каждый размер", ())
        else:
            which, t = self.scene_now()
            rows = (*lesson.SCENES[which], ((0, 1, 2, 3) if self.step == 0 else (1, 2), which, t))
        icon, title, note, way = rows
        p.setPen(Qt.NoPen)
        soft = QColor(T["ac"])
        soft.setAlphaF(.16)
        p.setBrush(soft)
        p.drawRoundedRect(QRectF(left, y, 46, 46), 15, 15)
        art.sign(p, icon, QRectF(left + 12, y + 12, 22, 22), T["ac"], 2)
        text(p, QRectF(left + 60, y - 1, room - 60, 25), title, 17, T["fg"], 800, True, LEFT, elide=True)
        text(p, QRectF(left + 60, y + 25, room - 60, 20), note, 13, T["mu"], 500, align=LEFT, elide=True)
        if way:                                                # полоски, как у историй: сколько сценок и где мы
            names, which, t = way
            wide = (min(room, 520) - 8 * (len(names) - 1)) / len(names)
            for n, name in enumerate(names):
                bar = QRectF(left + n * (wide + 8), y + 66, wide, 4)
                p.setPen(Qt.NoPen)
                p.setBrush(cool())
                p.drawRoundedRect(bar, 2, 2)
                full = 1.0 if names.index(which) > n else t if name == which else 0.0
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * full, 4), 2, 2)
        for n, (sign, words) in enumerate((("grid", "Сам подстроится под любой размер"), ("lock", "Без доступа к файлам"), ("globe", "Погоду и курсы берёт настоящие"))):
            wide = room / 3
            if wide < 190 and n:
                break
            x = left + n * wide
            art.sign(p, sign, QRectF(x + 1, y + 102, 16, 16), T["mu"])
            text(p, QRectF(x + 26, y + 100, wide - 30, 20), words, 12.5, T["mu"], 500, align=LEFT, elide=True)

    def receipt(self, p, top):
        """Карточка принятого кода: имя, вес и что с ним сейчас."""
        top += 2                                            # под кнопками «Код» и «Заменить»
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
            name = QFontMetricsF(face(13, 700)).horizontalAdvance(shelf.NAMES[size])
            x = box.center().x() - (name + 40) / 2
            shape(p, QRectF(x, box.top() + 12, 32, 18), size, ink)
            text(p, QRectF(x + 40, box.top() + 11, name + 4, 20), shelf.NAMES[size], 13, T["fg"], 700, align=LEFT)
            text(p, QRectF(box.left() + 4, box.top() + 37, box.width() - 8, 18), self.mark(size, top), 11.5, T["ac"] if size == top else T["mu"], 600, elide=True)
