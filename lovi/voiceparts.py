"""Дорожки «Удалить голос»: волна с перемоткой, прослушивание с паузой и переход в обрезку."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QAbstractButton, QWidget

from .blade import VOICE
from .depth import IconButton, icon_path
from .mosaic import blurred, soft_copy
from .parts import font
from .showcase import GlassSegmented, glass_lens, sign
from .toolparts import DropZone, blend, heading, painter
from .viewers.pdfview import Cap
from .widgets import T, animate, reduced_motion


def violet():
    return VOICE[QColor(T["bg"]).lightness() < 128]


def pick(width=1.5, k=1.0):
    """Контур выбранного: тонкий, вполсилы акцента — без тяжёлых рамок и розовой заливки."""
    ring = QColor(T["ac"])
    ring.setAlphaF(.58 * k)
    return QPen(ring, width)


def cool():
    """Подложка групп на голом фоне страницы: в светлой теме молочный."""
    return QColor("#2D2C2B" if QColor(T["bg"]).lightness() < 128 else "#ECE6DC")


def fill():
    """Заливка внутри плашек: в светлой теме заметно легче подложки на фоне."""
    base, card = cool(), QColor(T["card"])
    if QColor(T["bg"]).lightness() < 128:
        return base
    return QColor(*(round(a + (b - a) * .55) for a, b in
                    zip(base.getRgb()[:3], card.getRgb()[:3])))


def place_header(page, top, side):
    """Кнопки общей шапки инструмента: круглая «назад» слева, «Разделы» справа."""
    page.back_btn.setGeometry(side, top, 40, 40)
    page.back_btn.setStyleSheet(f"QPushButton {{ background: {T['card']}; border: none; "
                                "border-radius: 20px; }")
    page.nav_btn.adjustSize()
    page.nav_btn.setGeometry(page.width() - side - page.nav_btn.width(), top,
                             page.nav_btn.width(), 40)


def header(p, title, hint, top, side, room=None):
    """Название инструмента и строка-подсказка под ним. room — сколько места у подсказки (рядом переключатель)."""
    p.setFont(heading(20))
    p.setPen(QColor(T["fg"]))
    p.drawText(QRectF(side + 52, top - 1, 500, 26), Qt.AlignLeft | Qt.AlignVCenter, title)
    p.setFont(font(11, False))
    p.setPen(QColor(T["mu"]))
    wide = 500 if room is None else room
    if room is not None:
        hint = p.fontMetrics().elidedText(hint, Qt.ElideRight, int(room))
    p.drawText(QRectF(side + 52, top + 25, wide, 16), Qt.AlignLeft | Qt.AlignVCenter, hint)


class Melt(QWidget):
    """Смена вкладки: прежний вид тает поверх нового и чуть уходит вверх. Звать до перемены."""

    def __init__(self, page, top):
        super().__init__(page)
        self.t = 0.0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        old = getattr(page, "melting", None)
        if old is not None:
            old.hide()
            old.deleteLater()
        page.melting = self
        area = page.rect().adjusted(0, top, 0, 0)
        self.was = page.grab(area)
        self.setGeometry(area)
        self.show()
        self.raise_()
        QTimer.singleShot(0, self, lambda: animate(self, 0.0, 1.0, 190, self.turn, done=self.over))

    def turn(self, value):
        self.t = value
        self.raise_()
        self.update()

    def over(self):
        page = self.parentWidget()
        if page is not None and getattr(page, "melting", None) is self:
            page.melting = None
        self.hide()
        self.deleteLater()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(1 - self.t)
        p.drawPixmap(0, round(-6 * self.t), self.was)


def melt(page, top):
    if page.isVisible() and not reduced_motion():
        Melt(page, top)


def nothing(p, box, glyph, title, *lines):
    """Пустая карточка: стеклянный значок, заголовок и что сделать дальше, всё по середине box."""
    at = box.center()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(at.x() - 48, at.y() - 112, 96, 96), badge(glyph))
    p.setFont(heading(19))
    p.setPen(QColor(T["fg"]))
    p.drawText(QRectF(box.left() + 16, at.y(), box.width() - 32, 28), Qt.AlignCenter, title)
    p.setFont(font(13, False))
    p.setPen(QColor(T["mu"]))
    p.drawText(QRectF(box.left() + 24, at.y() + 32, box.width() - 48, 66), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, "\n".join(lines))


def flat(p, rect, radius):
    """Плоская плашка с тонкой кромкой, без тени."""
    p.setPen(QPen(QColor(T["line"]), 1))
    p.setBrush(QColor(T["card"]))
    p.drawRoundedRect(rect, radius, radius)


_badges = {}


EXTRA = {}  # значки, которые рисует другой модуль: имя → функция(p, имя, rect, цвет)


def badge(glyph, tone=None):
    """Маленькая иллюстрация 52×52: шар и матовое стекло со значком (рисуется вдвое крупнее)."""
    tone = tone or T["ac"]
    key = (glyph, tone, T["bg"], T["soft"], T["card"], T["fg"])
    if key in _badges:
        return _badges[key]
    dark = QColor(T["bg"]).lightness() < 128

    def canvas():
        image = QImage(208, 208, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(4, 4)
        p.setPen(Qt.NoPen)
        return image, p

    behind, p = canvas()
    p.setBrush(QColor(tone))
    p.drawEllipse(QRectF(20, 2, 30, 30))
    p.end()
    spot = QRectF(3, 11, 40, 36)  # под стеклом оставлено место: тень целиком внутри картинки
    pane = QPainterPath()
    pane.addRoundedRect(spot, 13, 13)
    image, p = canvas()
    for grow, alpha in ((3, 5), (2, 7), (1, 9)):
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(spot.adjusted(-grow, -grow + 2, grow, grow + 2), 13 + grow, 13 + grow)
    p.drawImage(QRectF(0, 0, 52, 52), behind)
    p.save()
    p.setClipPath(pane)
    base = QImage(behind.size(), QImage.Format_RGB32)
    base.fill(QColor(T["card"]))
    q = QPainter(base)
    q.drawImage(0, 0, behind)
    q.end()
    p.drawImage(QRectF(0, 0, 52, 52), soft_copy(base, 14))
    tint = QColor(T["soft" if dark else "card"])
    tint.setAlpha(125)
    p.fillRect(spot, tint)
    p.restore()
    p.setPen(QPen(QColor(255, 255, 255, 45 if dark else 230), 1))
    p.setBrush(Qt.NoBrush)
    p.drawPath(pane)
    draw = EXTRA.get(glyph) or sign
    if glyph.startswith("art:"):                # значки из набора HotKey, Clicker и Widget
        from .hotkey import art
        draw = lambda p, name, rect, colour: art.sign(p, name[4:], rect, colour, 1.9)
    draw(p, glyph, QRectF(spot.center().x() - 10, spot.center().y() - 10, 20, 20),
                               T["fg"])
    p.end()
    _badges[key] = image
    return image


class Pill(Cap):
    """Тихая общая подложка: мягкая капсула без тени."""
    tone = staticmethod(lambda: cool())  # подложка группы на фоне страницы

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone())
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        if self.cuts:
            line = QColor(T["fg"])
            line.setAlpha(34)
            p.setPen(QPen(line, 1.2))
            for cut in self.cuts:
                c = QPointF(cut.geometry().center())
                p.drawLine(c + QPointF(.5, -10), c + QPointF(.5, 10))


class Segments(GlassSegmented):
    """Переключатель-капсула: полностью круглые края и линза «Стекло»."""
    tone = staticmethod(lambda: cool())

    def __init__(self, *args):
        super().__init__(*args)
        for item in self.buttons:
            item.setStyleSheet(item.styleSheet() + " QPushButton { font-size: 13px; font-weight: 500; }")

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(self.tone())
        p.drawRoundedRect(QRectF(self.rect()), self.high / 2, self.high / 2)
        lens = self.lens()
        glass_lens(p, lens, lens.height() / 2)

    def lens(self):
        return QRectF(self.pos_ * self.cell + 4, 4, self.cell - 8, self.high - 8)

    def round_lens(self):
        """Под одиноким значком линза — ровный круг, какой бы ширины ни была ячейка."""
        side = min(self.cell, self.high) - 8
        return QRectF(self.pos_ * self.cell + (self.cell - side) / 2, (self.high - side) / 2, side, side)


class Wide(Segments):
    """Переключатель во всю ширину строки: пункты делят её поровну."""

    def __init__(self, options, current, high=34, least=60):
        super().__init__(options, current, least, high)
        self.setMinimumSize(least * len(options), high)
        self.setMaximumWidth(16777215)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        for item in self.buttons:
            item.setMinimumWidth(1)
            item.setMaximumWidth(16777215)

    def resizeEvent(self, event):
        self.cell = self.width() / len(self.keys)
        super().resizeEvent(event)


class Icons(Segments):
    """Переключатель «Стекло» из значков вместо слов."""

    def __init__(self, options, current):
        super().__init__([(key, "") for key, _, _ in options], current, 40, 34, True)
        self.glyphs = [glyph for _, glyph, _ in options]
        for item, (_, _, tip) in zip(self.buttons, options):
            item.setToolTip(tip)
            item.setAccessibleName(tip)

    lens = Segments.round_lens

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        for i, glyph in enumerate(self.glyphs):
            p.save()
            p.translate(i * self.cell + (self.cell - 18) / 2, (self.height() - 18) / 2)
            p.scale(.75, .75)
            p.setPen(QPen(QColor(T["fg" if i == self.index else "mu"]), 2.1, Qt.SolidLine,
                          Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(icon_path(glyph))
            p.restore()


class Marked(Segments):
    """Переключатель «Стекло», где у каждого слова свой значок. options: (ключ, слово, значок)."""

    def __init__(self, options, current, wide, high=38):
        super().__init__([(key, "     " + word) for key, word, _ in options], current, wide, high, True)
        self.marks = [(word, mark) for _, word, mark in options]
        for item, (word, _) in zip(self.buttons, self.marks):
            item.setAccessibleName(word)
            item.setFocusPolicy(Qt.NoFocus)        # иначе после нажатия вокруг слова остаётся квадратная рамка

    def lens(self):
        return super().lens() if any(word for word, _ in self.marks) else self.round_lens()

    def paintEvent(self, event):
        from .hotkey import art
        super().paintEvent(event)
        p = painter(self)
        for n, (item, (_, mark)) in enumerate(zip(self.buttons, self.marks)):
            wide = item.fontMetrics().horizontalAdvance(item.text())
            x = n * self.cell + ((self.cell - wide) / 2 - 2 if item.text().strip() else (self.cell - 16) / 2)      # без слова — ровно по центру
            art.sign(p, mark, QRectF(x, (self.height() - 16) / 2, 16, 16), T["fg" if n == self.index else "mu"], 2)


def capsule(parent, *items):
    """Капсула с кнопками-значками."""
    cap = Pill(parent)
    cap.add(*items)
    cap.fit()
    return cap


class Empty(DropZone):
    """Поле «Брось сюда» со значком своего инструмента."""
    glyph = "split"


def minutes(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


class PlayDot(QAbstractButton):
    def __init__(self, parent, voice=False):
        super().__init__(parent)
        self.playing, self.voice = False, voice
        self.setFixedSize(40, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)

    def show_playing(self, on):
        self.playing = on
        self.setAccessibleName("Пауза" if on else "Прослушать")
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor((violet() if self.voice else T["ac"]) if self.isEnabled() else T["soft"]))
        grow = 0 if self.underMouse() else 1.5
        p.drawEllipse(QRectF(self.rect()).adjusted(grow, grow, -grow, -grow))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF" if self.voice else T["on" if self.isEnabled() else "mu"]))
        if self.playing:
            p.drawRoundedRect(QRectF(14, 13, 4, 14), 1.5, 1.5)
            p.drawRoundedRect(QRectF(22, 13, 4, 14), 1.5, 1.5)
        else:
            shape = QPainterPath(QPointF(16, 12))
            shape.lineTo(29, 20)
            shape.lineTo(16, 28)
            shape.closeSubpath()
            p.drawPath(shape)


class Track(QWidget):
    """Одна дорожка. fill — насколько волна уже «проявилась» во время работы."""
    play = Signal(float)  # с какой доли начать
    pause = Signal()
    trim = Signal()
    reveal = Signal()
    send = Signal()

    def __init__(self, title, note, parent, voice=False):
        super().__init__(parent)
        self.title, self.note, self.voice = title, note, voice
        self.peaks, self.fill, self.head, self.ready = [], 0.0, None, False
        self.length, self.drag = 0.0, False
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(title)
        self.dot = PlayDot(self, voice)
        self.dot.clicked.connect(lambda _=False: self.toggle())
        acts = []
        for glyph, tip, signal in (("scissors", "Обрезать", self.trim),
                                   ("folder", "Показать в папке", self.reveal),
                                   ("phone", "Передать на телефон", self.send)):
            item = IconButton(glyph, tip, 32)
            item.clicked.connect(lambda _=False, signal=signal: signal.emit())
            acts.append(item)
        self.acts = capsule(self, *acts)
        self.show_ready(False)

    def toggle(self):
        if self.dot.playing:
            self.pause.emit()
        elif self.ready:
            self.play.emit(self.head or 0.0)  # после паузы продолжаем с того же места

    def show_ready(self, on):
        self.ready = on
        self.setCursor(Qt.ArrowCursor)
        if not on:
            self.head, self.drag = None, False
        self.dot.setVisible(on)
        self.acts.setVisible(on)
        self.update()

    def wave_rect(self):
        left = 72 if self.ready else 20
        return QRectF(left, 74, self.width() - left - 20, max(self.height() - 88, 14))

    def resizeEvent(self, _):
        area = self.wave_rect()
        self.dot.move(18, int(area.center().y() - 20))
        self.acts.move(self.width() - self.acts.width() - 8, 36 - self.acts.height() // 2)

    def show_playing(self, on):
        self.dot.show_playing(on)
        self.update()

    def share_at(self, x):
        area = self.wave_rect()
        return min(max((x - area.x()) / area.width(), 0.0), .995)

    def on_wave(self, point):
        return self.ready and self.wave_rect().adjusted(-4, -8, 4, 8).contains(point)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.on_wave(event.position()):
            self.drag = True
            self.pause.emit()  # пока тянут, звук молчит
            self.head = self.share_at(event.position().x())
            self.update()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.head = self.share_at(event.position().x())
            self.update()
        else:
            self.setCursor(Qt.PointingHandCursor if self.on_wave(event.position())
                           else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        if self.drag:
            self.drag = False
            self.play.emit(self.head)

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -5, Qt.Key_Right: 5}.get(event.key())
        if self.ready and step and self.length:
            share = min(max((self.head or 0.0) + step / self.length, 0.0), .995)
            if self.dot.playing:
                self.play.emit(share)
            else:
                self.head = share
                self.update()
        elif self.ready and event.key() == Qt.Key_Space:
            self.toggle()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        flat(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 24)
        tone = violet() if self.voice else T["ac"]
        p.drawImage(QRectF(16, 10, 52, 52),
                    badge("mic" if self.voice else "note", violet() if self.voice else None))
        p.setFont(heading(14))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(80, 17, 220, 22), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(80, 38, max(self.width() - 340, 0), 18),
                   Qt.AlignLeft | Qt.AlignVCenter, self.note)
        area = self.wave_rect()
        if self.ready:
            clock = f"{minutes((self.head or 0) * self.length)} / {minutes(self.length)}"
            p.setFont(font(11))
            p.setPen(QColor(T["fg" if self.head is not None else "mu"]))
            p.drawText(QRectF(self.width() - self.acts.width() - 134, 25, 116, 22), Qt.AlignRight | Qt.AlignVCenter,
                       clock)
            if self.head is not None:  # бегунок: за него и перематывают
                x = area.x() + self.head * area.width()
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["fg"]))
                p.drawRoundedRect(QRectF(x - 1.5, area.y() - 3, 3, area.height() + 6), 1.5, 1.5)
        count = max(int(area.width() // 5), 1)
        p.setPen(Qt.NoPen)
        for i in range(count):
            share = (i + .5) / count
            if self.peaks:
                a = i * len(self.peaks) // count
                level = max(self.peaks[a:max((i + 1) * len(self.peaks) // count, a + 1)])
            else:
                level = 0.0
            high = max(level * area.height(), 3)
            lit = share <= (self.head if self.head is not None else self.fill)
            done = self.ready and self.head is None
            p.setBrush(QColor(tone if lit or done else T["soft" if not self.peaks else "mu"]))
            p.drawRoundedRect(QRectF(area.x() + i * 5, area.center().y() - high / 2, 3, high),
                              1.5, 1.5)
