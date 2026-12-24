"""«Быстрая обрезка» в стиле эталона: два кадра, дорожка из кадров с линзами-ручками, подложки."""
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainterPath, QPen

from . import cutoutparts, depth, toolbox
from .analysis.icons import IconButton
from .audioedit import PAD, RULER, SIDE, Chip, SaveButton, iconize
from .glide import plain
from .parts import font
from .toolbox import TOP
from .toolparts import field_rect, Timeline, heading, painter, pixmap_in, stamp
from .voiceparts import Empty, Icons, Segments, capsule, flat
from .widgets import T


class Strip(Timeline):
    """Дорожка из кадров: выбранный кусок лежит на матовой линзе, ручки как у «Обрезать звук»."""

    def paint_handle(self, p, second, area, middle):
        x = self.x(second)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        grip = QRectF(min(max(x - 6, 0), self.width() - 12), middle - 24, 12, 48)
        p.drawRoundedRect(grip, 6, 6)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(grip.center().x() - 1, grip.center().y() - 10, 2, 20), 1, 1)

    def paint_ruler(self, p, area):
        room = max(area.width() / 70, 1)
        step = next((s for s in RULER if self.length / s <= room), RULER[-1])
        p.setFont(font(10, False))
        p.setPen(QColor(T["mu"]))
        at = 0
        while at <= self.length:
            x = min(max(self.x(at) - 24, 0), self.width() - 48)
            p.drawText(QRectF(x, area.height() + 3, 48, 14), Qt.AlignCenter, stamp(at)[:-2])
            at += step

    def track(self):
        return QRectF(2, 0, max(self.width() - 4, 1), max(self.height() - 18, 1))

    def paintEvent(self, _):
        p = painter(self)
        area = self.track()
        shape = QPainterPath()
        shape.addRoundedRect(area, 16, 16)
        p.fillPath(shape, QColor(T["soft"]))
        p.save()
        p.setClipPath(shape)
        if self.frames:
            wide = area.width() / len(self.frames)
            for i, frame in enumerate(self.frames):
                if frame is None or frame.isNull():
                    continue
                box = QRectF(area.left() + i * wide, area.top(), wide + 1, area.height())
                k = max(box.width() / frame.width(), box.height() / frame.height())
                source = QRectF(0, 0, box.width() / k, box.height() / k)
                source.moveCenter(QRectF(frame.rect()).center())
                p.drawPixmap(box, frame, source)
        left, right = self.x(self.a), self.x(self.b)
        shade = QColor(T["bg"])
        shade.setAlphaF(.74)
        p.fillRect(QRectF(area.left(), area.top(), left - area.left(), area.height()), shade)
        p.fillRect(QRectF(right, area.top(), area.right() - right, area.height()), shade)
        p.restore()
        spot = QRectF(left, 1, max(right - left, 2), area.height() - 2)
        glow = QLinearGradient(spot.topLeft(), spot.bottomLeft())
        for at, alpha in ((0, 60), (.5, 0), (1, 45)):
            glow.setColorAt(at, QColor(255, 255, 255, alpha))
        p.setBrush(glow)
        edge = QColor(T["ac"])
        edge.setAlpha(200)
        p.setPen(QPen(edge, 2))
        p.drawRoundedRect(spot, 16, 16)
        if self.head is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(self.x(self.head) - 1, 4, 2, area.height() - 8), 1, 1)
        middle = area.center().y()
        for second in (self.a, self.b):
            self.paint_handle(p, second, area, middle)
        self.paint_ruler(p, area)


class VideoTrim(toolbox.VideoTrim):
    full = True
    viewer = None
    want, least = (1100, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.go_btn.hide()
        self.go_btn.deleteLater()
        self.go_btn = SaveButton()
        self.go_btn.kind = "cut"
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        self.zone.hide()
        self.zone = Empty(self.key, self.empty, self)
        self.zone.glyph = "video" if "video" in cutoutparts.ICONS else "scissors"
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.another.hide()
        add = depth.IconButton("plus", "Другой файл", 32)
        add.clicked.connect(lambda _=False: self.clear())
        self.another = capsule(self, add)
        self.line.hide()
        self.line.deleteLater()
        self.line = Strip(self)
        self.line.changed.connect(self.moved)
        self.span.hide()
        self.times = {}
        for end, hint in (("a", "Начало"), ("b", "Конец")):
            field = self.fields[end]
            field.setFixedSize(70, 32)
            field.setObjectName("")
            field.setStyleSheet("QLineEdit { background: transparent; border: none; padding: 0; font-size: 13px; }")
            field.setToolTip(hint)
            pair = []
            for kind, step, word in (("out", -.1, "раньше"), ("in", .1, "позже")):
                item = Chip(kind, f"{hint} {word} на 0,1 с",
                            lambda end=end, step=step: self.nudge(end, step))
                item.setAutoRepeat(True)
                pair.append(item)
            self.times[end] = capsule(self, pair[0], field, pair[1])
            field.show()
            self.times[end].fit()
        self.mode.hide()
        self.mode.deleteLater()
        self.mode = Segments((("fast", "Без потерь"), ("exact", "Точно по кадру")), "exact",
                             150, 40, True)
        self.mode.setParent(self)
        self.mode.setToolTip("Без потерь быстрее, но начало может сдвинуться к опорному кадру")
        iconize(self.mode, ("bolt", "aim"))
        self.mode.changed.connect(lambda _: (self.fresh(), self.update()))
        self.watch_btn.hide()
        self.watch_btn.deleteLater()
        self.watch_btn = IconButton("play", "", self.toggle_watch, "go", self)
        self.watch_btn.setFixedSize(42, 42)
        self.watch_btn.setAccessibleName("Смотреть")
        self.watch_btn.setToolTip("Проиграть выбранный кусок (пробел)")
        self.close_btn.setFixedSize(100, 34)
        self.dest.hide()
        self.dest.deleteLater()
        self.dest = Icons((("near", "beside", "Сохранить рядом с оригиналом"),
                           ("lovi", "inbox", "Сохранить в папку LOVI"),
                           ("pick", "folder", "Выбрать папку")),
                          box.host.settings.get("tool_dest", "near"))
        self.dest.setParent(self)
        self.dest_tip()
        self.dest.changed.connect(self.dest_changed)
        self.cards = []
        self.refresh()

    # --- что видно ---
    def parts(self):
        if not hasattr(self, "cards"):  # базовый __init__ уже просит обновить вид
            return super().parts()
        return [self.line, self.times["a"], self.times["b"], self.mode, self.watch_btn]

    def controls(self):
        if not hasattr(self, "cards"):
            return super().controls()
        watching = self.viewer is not None and not self.viewer.isHidden()
        return [self.close_btn] if watching else []

    def lock(self, on):
        if on:
            self.close_watch()
        self.line.locked = on
        for item in (self.times["a"], self.times["b"], self.mode, self.watch_btn):
            item.setEnabled(not on)

    def watch_state(self, playing):
        self.watch_btn.set_icon("pause" if playing else "play")

    def close_watch(self):
        super().close_watch()
        if hasattr(self, "cards"):
            self.watch_btn.set_icon("play")

    def nudge(self, end, step):
        if self.loaded() and not self.work.running:
            self.line.set_end(end, getattr(self.line, end) + step)

    def action(self):
        whole = self.length() > self.line.length - .05
        return ("Сдвинь ручки" if whole else f"Вырезать {stamp(self.length())}"), not whole

    # --- раскладка ---
    def arrange(self):
        if not hasattr(self, "cards"):
            return
        w, h = self.width(), self.height()
        self.back_btn.setGeometry(SIDE, TOP, 40, 40)
        self.back_btn.setStyleSheet(f"QPushButton {{ background: {T['card']}; border: none; "
                                    "border-radius: 20px; }")
        self.zone.setGeometry(field_rect(w, h))
        self.another.move(w - SIDE + 8 - self.another.width(), TOP + 20 - self.another.height() // 2)
        left, wide = SIDE, w - 2 * SIDE
        foot = h - 20 - 48
        row = foot - 16 - 40
        card = QRectF(left, row - 12 - 134, wide, 134)
        self.cards = [card]
        self.line.setGeometry(card.adjusted(PAD, 10, -PAD, -6).toRect())
        self.screen = QRectF(left, TOP + 56, wide, max(card.top() - 12 - TOP - 56, 80))
        if self.viewer:
            self.viewer.setGeometry(self.screen.toRect())
        middle = row + 20
        a, b = self.times["a"], self.times["b"]
        seen = [a.width() - 16, self.mode.width(), b.width() - 16]
        gap = (wide - sum(seen)) / 2
        x = left
        for item, width in zip((a, self.mode, b), seen):
            shadow = (item.width() - width) // 2
            item.move(round(x) - shadow, middle - item.height() // 2)
            x += width + gap
        center = foot + 24
        self.watch_btn.move(left, center - 21)
        self.close_btn.move(left + 330, center - 17)
        self.go_btn.setGeometry(left + wide - 262, foot, 262, 48)
        self.dest.move(left + wide - 262 - 12 - self.dest.width(), center - self.dest.height() // 2)
        self.update()

    def show_share(self):
        super().show_share()
        if self.share.isVisible():
            self.share.move(self.another.x() - self.share.width() - 4, TOP + 6)

    # --- рисование ---
    def paintEvent(self, _):
        p = painter(self)
        name = os.path.basename(self.path) if self.loaded() else self.title
        edge = SIDE + 52
        room = (self.another.x() - 16 if self.loaded() else self.width() - SIDE) - edge
        if self.share.isVisible():
            room = self.share.x() - 12 - edge
        p.setFont(heading(20))
        p.setPen(QColor(T["fg"]))
        name = p.fontMetrics().elidedText(name, Qt.ElideRight, max(int(room) - 60, 60))
        p.drawText(QRectF(edge, TOP - 1, room, 26), Qt.AlignLeft | Qt.AlignVCenter, name)
        if self.loaded():
            line = " · ".join((os.path.splitext(self.path)[1][1:].upper(),
                               stamp(self.line.length)[:-2]))
        else:
            line = "Без монтажа: две ручки на дорожке"
        p.setFont(plain(11))
        p.drawText(QRectF(edge, TOP + 25, room, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(line, Qt.ElideRight, int(room)))
        if not self.loaded():
            return
        for item in self.cards:
            flat(p, item, 24)
        self.paint_frames(p)
        self.paint_length(p)

    def paint_frames(self, p):
        half = (self.screen.width() - 16) / 2
        for i, (end, word) in enumerate((("a", "Начало"), ("b", "Конец"))):
            box = QRectF(self.screen.left() + i * (half + 16), self.screen.top(), half,
                         self.screen.height())
            pix = self.edges.get(end)
            if pix and not pix.isNull():
                place = pixmap_in(p, box, pix, 22)
            else:
                place = box
                flat(p, place, 22)
            tag = QRectF(place.left() + 12, place.bottom() - 36, 74, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(tag, 12, 12)
            p.setFont(heading(11))
            p.setPen(QColor(T["on"]))
            p.drawText(tag, Qt.AlignCenter, word)
            stampt = stamp(getattr(self.line, end))
            p.setFont(heading(11))
            wide = QFontMetricsF(p.font()).horizontalAdvance(stampt) + 20
            tm = QRectF(place.right() - 12 - wide, place.bottom() - 36, wide, 24)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(29, 27, 24, 205))
            p.drawRoundedRect(tm, 12, 12)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(tm, Qt.AlignCenter, stampt)

    def paint_length(self, p):
        length = stamp(self.length())
        big = heading(24)
        wide = QFontMetricsF(big).horizontalAdvance(length)
        base = self.watch_btn.y() + 30
        p.setFont(big)
        p.setPen(QColor(T["fg"]))
        p.drawText(SIDE + 54, base, length)
        p.setFont(plain(11))
        p.setPen(QColor(T["mu"]))
        p.drawText(SIDE + 60 + int(wide), base, f"из {stamp(self.line.length)[:-2]}")
