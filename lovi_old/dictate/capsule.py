"""Капсула «что не так» у «Диктовки везде»: раскрывается из круга, всегда полностью скруглённая.

Отдельное окно поверх всего, кнопки нажимаются, но фокус не забирает: курсор остаётся в чужом
поле, и текст потом печатается туда же. Ширина растёт под текст, строки переносятся."""
import math
import time

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFontMetricsF, QGuiApplication, QLinearGradient,
                           QPainter, QPainterPath, QPen, QRadialGradient, QRegion)
from PySide6.QtWidgets import QWidget

from .. import pace
from ..parts import font

BOX = (680, 200)        # окно; капсула рисуется внутри и прижата к низу
BOTTOM = 28             # запас под капсулой: она въезжает снизу
LIFT = 42               # от низа экрана до низа капсулы, как у плашки «Слушаю»
CIRCLE = 54             # с этого круга капсула раскрывается
PAD, ICON, GAP = 8, 38, 12
TEXT_MIN, TEXT_MAX, WIDE = 230, 380, 620
BTN_H, BTN_PAD, BTN_GAP, CLOSE = 34, 15, 6, 28
CAP_BG, FG, MUTED = "#1D1B18", "#F4F0E9", "#BFB7AB"
INDIGO = ("#9DB8FF", "#5B7CFF", "#A98BFF")

ICONS = {
    "download": '<path d="M12 4v11m0 0l-4.5-4.5M12 15l4.5-4.5M5 19h14"/>',
    "mic": '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0013 0M12 17.5V21"/>',
    "micoff": '<path d="M9 9V6a3 3 0 015.8-1M15 10.5V11a3 3 0 01-4.6 2.5M5.5 11a6.5 6.5 0 0010.6 5'
              'M18.5 11c0 .8-.1 1.5-.4 2.2M12 17.5V21M4 4l16 16"/>',
    "plug": '<path d="M9 3v5M15 3v5M6.5 8h11v3a5.5 5.5 0 01-11 0V8zM12 16.5V21"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8.5 10.5V7.5a3.5 3.5 0 017 0v3"/>',
    "broken": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path d="M12 8v5M12 16.2v.3"/>',
    "mute": '<path d="M4 9.5h3.5L12 5.5v13l-4.5-4H4z"/><path d="M16 9.5l4.5 5M20.5 9.5l-4.5 5"/>',
    "clock": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    "key": '<rect x="3" y="7" width="18" height="11" rx="2.5"/><path d="M7 11h.01M11 11h.01M15 11h.01M8 14.5h8"/>',
    "puzzle": '<path d="M9 4.5a2 2 0 014 0V6h4v4h1.5a2 2 0 010 4H17v4h-4v-1.5a2 2 0 00-4 0V18H5v-4h1.5'
              'a2 2 0 000-4H5V6h4z"/>',
    "wifi": '<path d="M3 9.5a13 13 0 0118 0M6.5 13a8 8 0 0111 0M10 16.5a3 3 0 014 0M12 19.5h.01M4 4l16 16"/>',
    "disk": '<rect x="3.5" y="5" width="17" height="14" rx="3"/><path d="M3.5 14h17M7 16.5h.01"/>',
    "chat": '<path d="M5 6h14v9H9l-4 3.5z"/>',
    "pen": '<path d="M5 19l1-4L16 5l3 3L9 18z"/>',
    "ok": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="M12 3v2.5M12 18.5V21M4.2 7.5l2.2 1.3M17.6 15.2l2.2 1.3'
            'M4.2 16.5l2.2-1.3M17.6 8.8l2.2-1.3"/>',
    "alert": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5.5M12 16.3v.2"/>',
    "x": '<path d="M7 7l10 10M17 7L7 17"/>',
}
_ICON_CACHE = {}


def icon(name, colour):
    """Линейный значок 24×24 нужного цвета."""
    key = (name, colour)
    if key not in _ICON_CACHE:
        from PySide6.QtSvg import QSvgRenderer
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{colour}" '
               f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')
        _ICON_CACHE[key] = QSvgRenderer(QByteArray(svg.encode()))
    return _ICON_CACHE[key]


def tint(colour, alpha):
    colour = QColor(colour)
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


def ease(x):
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


def back(x):
    """С лёгким перелётом: капсула раскрывается упруго."""
    x = max(0.0, min(1.0, x)) - 1
    return 1 + 2.2 * x ** 3 + 1.2 * x ** 2


class Capsule(QWidget):
    acted = Signal(str)     # действие кнопки: "download", "open:mic", "chose:2", "close"…

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        self.resize(*BOX)
        self.problem = None
        self.devices, self.chosen = [], -1     # выбор микрофона: имена и выбранный
        self.size_from = self.size_to = (CIRCLE, CIRCLE)
        self.size_at = 0.0                      # когда начали менять размер
        self.content_at = 0.0                   # когда сменилось содержимое
        self.shown, self.goal, self.leaving = 0.0, 0.0, False
        self.share = 0.0
        self.hits, self.hover = [], None
        self.until = 0.0
        self.last = time.monotonic()
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)

    # --- снаружи ------------------------------------------------------------------------
    @property
    def kind(self):
        return self.problem.kind if self.problem and not self.leaving else ""

    def present(self, problem):
        """Показать случай. Тот же случай (ход скачивания) обновляется без новой анимации."""
        now = time.monotonic()
        same = self.problem is not None and self.problem.kind == problem.kind and not self.leaving
        first = not self.isVisible() or self.leaving
        self.problem, self.leaving, self.goal = problem, False, 1.0
        if problem.kind != "pick":
            self.devices, self.chosen = [], -1
        self.until = now + problem.stay if problem.soft else 0.0
        target = self.measure()
        if first:
            self.place()
            self.size_from, self.size_at, self.content_at = (CIRCLE, CIRCLE), now, now + .22
            self.shown = 0.0
        elif not same:
            self.size_from, self.size_at, self.content_at = self.current(), now, now + .12
        elif target != self.size_to:
            self.size_from, self.size_at = self.current(), now
        self.size_to = target
        if first:
            # кликается только капсула: остальное окно сразу пропускает мышь насквозь
            self.setMask(QRegion(self.capsule_rect(CIRCLE, CIRCLE).adjusted(-6, -6, 6, BOTTOM - 2).toAlignedRect()))
            self.show()
            self.raise_()
        self.clock.start()
        self.update()

    def pick(self, problem, names, chosen):
        """Выбор микрофона: «таблетки» в одну строку вместо подсказки."""
        self.devices, self.chosen = list(names), chosen
        self.problem = None   # пусть present() перерисует как новый случай
        self.present(problem)
        self.devices, self.chosen = list(names), chosen
        self.size_to = self.measure()
        self.update()

    def leave(self):
        if self.isVisible() and not self.leaving:
            self.leaving, self.goal, self.hover = True, 0.0, None
            self.clock.start()

    # --- размеры ------------------------------------------------------------------------
    def place(self):
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.geometry()
        self.move(area.center().x() - BOX[0] // 2, area.bottom() - LIFT + BOTTOM - BOX[1])

    def layout(self, text_w):
        """Высота текста и ширина кнопок при заданной ширине колонки текста."""
        problem = self.problem
        title_fm, hint_fm = QFontMetricsF(font(14, True)), QFontMetricsF(font(12, False))
        title_h = title_fm.boundingRect(QRectF(0, 0, text_w, 400), Qt.TextWordWrap, problem.title).height()
        if self.devices:
            hint_h = 30 + 6
        elif problem.hint:
            hint_h = hint_fm.boundingRect(QRectF(0, 0, text_w, 400), Qt.TextWordWrap, problem.hint).height() + 2
        else:
            hint_h = 0
        if problem.share >= 0:
            hint_h += 12
        btn_fm = QFontMetricsF(font(13, True))
        buttons = [btn_fm.horizontalAdvance(label) + 2 * BTN_PAD for label, _ in problem.actions]
        return title_h + hint_h, buttons

    def lines(self, text_w):
        fm = QFontMetricsF(font(12, False))
        height = fm.boundingRect(QRectF(0, 0, text_w, 400), Qt.TextWordWrap, self.problem.hint).height()
        return round(height / max(1.0, fm.lineSpacing()))

    def measure(self):
        """Размер капсулы: текст не больше двух строк, если влезает в WIDE; иначе переносим дальше."""
        problem = self.problem
        _, buttons = self.layout(TEXT_MIN)
        side = sum(buttons) + BTN_GAP * len(buttons) + (0 if problem.soft else CLOSE + 4)
        room = WIDE - (PAD + ICON + GAP) - side - PAD - 10
        text_w = max(TEXT_MIN, min(TEXT_MAX, room))
        if self.devices:
            chips = self.chip_widths()
            text_w = max(text_w, min(room, sum(chips) + 6 * (len(chips) - 1)))
        elif problem.hint:
            fm = QFontMetricsF(font(12, False))
            whole = fm.horizontalAdvance(problem.hint) + 8
            text_w = min(text_w, max(TEXT_MIN, whole))   # короткая подсказка — капсула уже
            while self.lines(text_w) > 2 and text_w < room:
                text_w += 20
        title_w = QFontMetricsF(font(14, True)).horizontalAdvance(problem.title) + 4
        text_w = max(text_w, min(title_w, room))
        text_h, _ = self.layout(text_w)
        height = max(CIRCLE, text_h + 22)
        width = PAD + ICON + GAP + text_w + 10 + side + PAD
        self.text_w = text_w
        return (min(WIDE, width), min(BOX[1] - BOTTOM - 8, height))

    def chip_widths(self):
        fm = QFontMetricsF(font(12, True))
        return [min(170.0, fm.horizontalAdvance(name)) + 30 for name in self.devices]

    def current(self):
        k = back((time.monotonic() - self.size_at) / .55)
        return tuple(a + (b - a) * k for a, b in zip(self.size_from, self.size_to))

    def capsule_rect(self, w, h):
        return QRectF((self.width() - w) / 2, self.height() - BOTTOM - h, w, h)

    # --- кадр ---------------------------------------------------------------------------
    def tick(self):
        now = time.monotonic()
        dt, self.last = min(.05, now - self.last), now
        self.shown += (self.goal - self.shown) * min(1.0, dt * (10 if self.goal else 12))
        if self.problem and self.problem.share >= 0:
            self.share += (self.problem.share - self.share) * min(1.0, dt * 6)
        if self.until and now > self.until and not self.leaving and self.hover is None:
            self.leave()
        if self.leaving and self.shown < .02:
            self.clock.stop()
            self.hide()
            self.problem, self.leaving, self.until = None, False, 0.0
            return
        w, h = self.current()
        rect = self.capsule_rect(w, h).adjusted(-6, -6, 6, BOTTOM - 2).toAlignedRect()
        self.setMask(QRegion(rect))
        moving = now - self.size_at < .6 or now - self.content_at < .4
        if not moving and abs(self.shown - self.goal) < .01 and not self.until and \
                not (self.problem and self.problem.share >= 0):
            self.clock.stop()
        self.update()

    def paintEvent(self, _):
        if not self.problem:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        now = time.monotonic()
        w, h = self.current()
        rect = self.capsule_rect(w, h)
        drop = (1 - ease(self.shown)) * (16 if self.leaving else 20)
        rect.translate(0, drop)
        tone = QColor(self.problem.colour)
        p.setOpacity(ease(self.shown))
        # капсула: всегда радиус в половину высоты
        shape = QPainterPath()
        shape.addRoundedRect(rect, h / 2, h / 2)
        p.fillPath(shape, QColor(CAP_BG))
        if self.problem.share >= 0:
            p.save()
            p.setClipPath(shape)
            fill = QLinearGradient(rect.left(), 0, rect.right(), 0)
            fill.setColorAt(0, tint(INDIGO[1], .26))
            fill.setColorAt(1, tint(INDIGO[2], .34))
            p.fillRect(QRectF(rect.left(), rect.top(), rect.width() * self.share, rect.height()), fill)
            p.restore()
        ring = tint(INDIGO[1] if self.problem.tone == "info" else tone, .5)
        p.setPen(QPen(ring, 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(rect.adjusted(.6, .6, -.6, -.6), h / 2 - .6, h / 2 - .6)
        # значок со свечением
        centre = QPointF(rect.left() + PAD + ICON / 2, rect.center().y())
        pulse = .5 + .5 * math.sin(now * 2.6)
        glow = QRadialGradient(centre, ICON * .85)
        glow.setColorAt(0, tint(tone, .22 + .1 * pulse))
        glow.setColorAt(1, tint(tone, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(centre, ICON * .85, ICON * .85)
        p.setBrush(tint(tone, .15))
        p.drawEllipse(centre, ICON / 2, ICON / 2)
        icon(self.problem.icon, tone.name()).render(p, QRectF(centre.x() - 10, centre.y() - 10, 20, 20))
        # содержимое проявляется, когда капсула почти раскрылась
        reveal = ease((now - self.content_at) / .3)
        self.hits = []
        if reveal > 0:
            p.save()
            p.setClipPath(shape)
            p.setOpacity(ease(self.shown) * reveal)
            self.paint_content(p, rect, h, reveal)
            p.restore()
        p.end()

    def paint_content(self, p, rect, h, reveal):
        problem = self.problem
        text_w = getattr(self, "text_w", TEXT_MIN)
        text_h, buttons = self.layout(text_w)
        left = rect.left() + PAD + ICON + GAP
        top = rect.center().y() - text_h / 2 + (1 - reveal) * 4
        p.setPen(QColor(FG))
        p.setFont(font(14, True))
        title_h = QFontMetricsF(font(14, True)).boundingRect(
            QRectF(0, 0, text_w, 400), Qt.TextWordWrap, problem.title).height()
        p.drawText(QRectF(left, top, text_w, title_h), Qt.TextWordWrap, problem.title)
        y = top + title_h + 2
        if self.devices:
            self.paint_chips(p, left, y + 4, text_w)
        elif problem.hint:
            p.setPen(QColor(MUTED))
            p.setFont(font(12, False))
            p.drawText(QRectF(left, y, text_w, 400), Qt.TextWordWrap, problem.hint)
            y += QFontMetricsF(font(12, False)).boundingRect(
                QRectF(0, 0, text_w, 400), Qt.TextWordWrap, problem.hint).height() + 2
        if problem.share >= 0:
            bar = QRectF(left, y + 4, text_w, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(tint("#FFFFFF", .08))
            p.drawRoundedRect(bar, 2, 2)
            fill = QLinearGradient(bar.left(), 0, bar.right(), 0)
            for at, colour in zip((0, .5, 1), INDIGO):
                fill.setColorAt(at, QColor(colour))
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(4.0, bar.width() * self.share), 4), 2, 2)
        # кнопки справа, по центру высоты
        x = rect.right() - PAD - (0 if problem.soft else CLOSE + 4)
        cy = rect.center().y()
        for (label, act), width in reversed(list(zip(problem.actions, buttons))):
            x -= width
            box = QRectF(x, cy - BTN_H / 2, width, BTN_H)
            main = act == problem.actions[0][1] and act != "stop"
            hovered = self.hover == act
            p.setPen(Qt.NoPen)
            if main:
                colour = QColor(problem.colour if problem.tone != "info" else INDIGO[0])
                p.setBrush(colour.lighter(108) if hovered else colour)
            else:
                p.setBrush(tint("#FFFFFF", .13 if hovered else .07))
            p.drawRoundedRect(box, BTN_H / 2, BTN_H / 2)
            p.setPen(QColor("#1C0E0A" if main else FG))
            p.setFont(font(13, True))
            p.drawText(box, Qt.AlignCenter, label)
            self.hits.append((box, act))
            x -= BTN_GAP
        if not problem.soft:
            box = QRectF(rect.right() - PAD - CLOSE, cy - CLOSE / 2, CLOSE, CLOSE)
            if self.hover == "close":
                p.setPen(Qt.NoPen)
                p.setBrush(tint("#FFFFFF", .08))
                p.drawEllipse(box)
            icon("x", FG if self.hover == "close" else "#9B9388").render(p, box.adjusted(6, 6, -6, -6))
            self.hits.append((box, "close"))

    def paint_chips(self, p, left, top, text_w):
        x = left
        fm = QFontMetricsF(font(12, True))
        for i, (name, width) in enumerate(zip(self.devices, self.chip_widths())):
            if x + width > left + text_w + 1:
                break
            box = QRectF(x, top, width, 28)
            act = f"chose:{i}"
            p.setPen(QPen(tint(INDIGO[0], .9), 1.4) if i == self.chosen else Qt.NoPen)
            p.setBrush(tint("#FFFFFF", .14 if self.hover == act else .07))
            p.drawRoundedRect(box, 14, 14)
            p.setPen(QColor(FG))
            p.setFont(font(12, True))
            p.drawText(box.adjusted(15, 0, -15, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(name, Qt.ElideRight, width - 30))
            self.hits.append((box, act))
            x += width + 6

    # --- мышь ---------------------------------------------------------------------------
    def hit(self, pos):
        for box, act in self.hits:
            if box.contains(QPointF(pos)):
                return act
        return None

    def mouseMoveEvent(self, event):
        found = self.hit(event.position())
        if found != self.hover:
            self.hover = found
            self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        if self.hover is not None:
            self.hover = None
            self.update()

    def mousePressEvent(self, event):
        found = self.hit(event.position())
        if found:
            self.acted.emit(found)
