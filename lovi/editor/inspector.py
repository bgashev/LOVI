"""Правая панель видеоредактора: вкладки свойств клипа и маркеры."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QColorDialog, QComboBox, QGridLayout, QHBoxLayout, QListWidget,
                               QPlainTextEdit, QWidget)

from ..parts import font
from ..toolparts import painter
from ..widgets import T, Segmented, button, label
from . import anim, titles
from .controls import Ticks
from .model import SPEEDS

TABS = {"text": (("words", "Текст"), ("look", "Вид"), ("anim", "Анимация"), ("frame", "Кадр")),
        "video": (("frame", "Кадр"), ("anim", "Анимация"), ("sound", "Звук")),
        "image": (("frame", "Кадр"), ("anim", "Анимация")),
        "audio": (("sound", "Звук"),)}
percent = lambda v: f"{round(v * 100)}%"
seconds = lambda v: f"{v:.1f} с"


def small(widget, high=34, extra=""):
    """Кнопка поменьше обычной, чтобы в узкой панели всё помещалось ровно."""
    widget.setFocusPolicy(Qt.NoFocus)
    widget.setStyleSheet(f"padding: 0 8px; min-height: {high}px; max-height: {high}px; "
                         f"border-radius: {high // 2}px; {extra}")
    return widget


def demo():
    """Картинка для плиток анимаций: маленький «пейзаж»."""
    image = QImage(96, 64, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    sky = QLinearGradient(0, 0, 96, 64)
    sky.setColorAt(0, QColor("#FF8A5C"))
    sky.setColorAt(1, QColor("#7A63C7"))
    p.setPen(Qt.NoPen)
    p.setBrush(sky)
    p.drawRoundedRect(image.rect(), 9, 9)
    p.setBrush(QColor("#FFE08A"))
    p.drawEllipse(QRectF(58, 10, 20, 20))
    p.setBrush(QColor("#2E2A55"))
    p.drawPolygon([p0 for p0 in _points(((0, 64), (30, 28), (52, 50), (66, 38), (96, 64)))])
    p.end()
    return image


def _points(pairs):
    from PySide6.QtCore import QPointF
    return [QPointF(x, y) for x, y in pairs]


class AnimTile(QWidget):
    """Плитка анимации: под курсором крутит сама себя, чтобы выбирать глазами."""
    chosen = Signal(str)

    def __init__(self, key, title, leaving, current, picture):
        super().__init__()
        self.key, self.title, self.leaving, self.picture = key, title, leaving, picture
        self.current, self.step = current, None
        self.setFixedHeight(62)
        self.setMinimumWidth(66)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)

    def tick(self):
        self.step = (self.step + 16 / 30) % 40
        self.update()

    def enterEvent(self, _):
        if self.key:
            self.step = 0
            self.timer.start()

    def leaveEvent(self, _):
        self.timer.stop()
        self.step = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.chosen.emit(self.key)

    def paintEvent(self, _):
        p = painter(self)
        on = self.key == self.current
        face = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        p.setPen(QPen(QColor(T["ac"]), 2) if on else Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(face, 12, 12)
        screen = QRectF(face.center().x() - 27, face.top() + 6, 54, 34)
        if not self.key:
            p.setPen(QPen(QColor(T["mu"]), 2))
            p.drawLine(screen.center().x() - 8, screen.center().y() + 8,
                       screen.center().x() + 8, screen.center().y() - 8)
            p.drawEllipse(screen.center(), 12, 12)
        else:
            share = 1.0
            if self.step is not None:  # 0…24 движение, дальше пауза
                share = min(1.0, self.step / 24)
                if self.leaving:
                    share = 1 - share
            p.save()
            anim.draw(p, screen, screen.adjusted(6, 4, -6, -4), self.picture, self.key, share)
            p.restore()
        p.setPen(QColor(T["ac" if on else "fg"]))
        p.setFont(font(9, on))
        p.drawText(QRectF(face.left(), face.bottom() - 18, face.width(), 15), Qt.AlignCenter,
                   p.fontMetrics().elidedText(self.title, Qt.ElideRight, int(face.width()) - 4))


def slider(window, box, clip, title, low, high, value, default, show, apply):
    item = Ticks(title, low, high, value, default, show)

    def change(new):
        target = window.project.get(clip.id)
        if target:
            apply(target, new)
            window.stage.update()
            window.timeline.update()

    item.changed.connect(change)
    item.released.connect(lambda: window.commit(rebuild=False))
    box.addWidget(item)


def segmented(box, items, value, wide, slot, high=30):
    widget = Segmented(items, value, wide, high, True)
    widget.changed.connect(slot)
    box.addWidget(widget, 0, Qt.AlignHCenter)
    return widget


def row_of(box, *items):
    row = QHBoxLayout()
    row.setSpacing(6)
    for item in items:
        row.addWidget(item)
    box.addLayout(row)


def colour_row(window, box, name, current, apply):
    """Кружки частых цветов и «свой цвет»."""
    box.addWidget(label(name, "muted"))
    grid = QGridLayout()
    grid.setSpacing(4)
    for i, colour in enumerate((*titles.COLOURS, None)):
        dot = button("＋" if colour is None else "", "soft")
        dot.setFocusPolicy(Qt.NoFocus)
        dot.setAccessibleName(f"{name}: {colour or 'свой цвет'}")
        chosen = colour == current or (colour is None and current not in titles.COLOURS)
        edge = T["ac"] if chosen else T["line"]
        fill = colour or (current if chosen else T["soft"])
        dot.setStyleSheet(f"min-height: 22px; max-height: 22px; min-width: 22px; max-width: 22px; "
                          f"padding: 0; border-radius: 14px; background: {fill}; "
                          f"border: 3px solid {edge};")
        if colour is None:
            dot.setToolTip("Свой цвет")

            def pick():
                found = QColorDialog.getColor(QColor(current), window, name)
                if found.isValid():
                    apply(found.name().upper())

            dot.clicked.connect(lambda _=False, f=pick: f())
        else:
            dot.clicked.connect(lambda _=False, c=colour: apply(c))
        grid.addWidget(dot, i // 4, i % 4, Qt.AlignHCenter)
    box.addLayout(grid)


def words(window, box, clip):
    style = titles.clean(clip.look)
    edit = QPlainTextEdit(clip.text)
    edit.setFixedHeight(84)
    edit.setAccessibleName("Текст надписи")
    edit.setTabChangesFocus(True)
    edit.setStyleSheet(f"QPlainTextEdit {{ background: {T['soft']}; color: {T['fg']}; "
                       f"border: none; border-radius: 12px; padding: 6px; font-size: 12px; }}")

    def changed():
        window.typed_text = (clip.id, edit.toPlainText())
        window.typing.start()

    edit.textChanged.connect(changed)
    box.addWidget(edit)
    box.addWidget(label("Готовые стили", "muted"))
    grid = QGridLayout()
    grid.setSpacing(6)
    for i, (key, name, _, _) in enumerate(titles.PRESETS):
        item = small(button(name, "chipon" if style.get("preset") == key else "chip",
                            lambda k=key: window.apply_preset(clip.id, k)))
        grid.addWidget(item, i // 2, i % 2)
    box.addLayout(grid)
    box.addWidget(label("Шрифт", "muted"))
    fonts = QComboBox()
    first, others = titles.families()
    fonts.addItems(first)
    fonts.insertSeparator(len(first))
    fonts.addItems(others)
    fonts.setCurrentText(style["font"])
    fonts.setMaxVisibleItems(14)
    fonts.setFocusPolicy(Qt.ClickFocus)
    fonts.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    fonts.setStyleSheet(f"QComboBox {{ background: {T['soft']}; color: {T['fg']}; border: none; "
                        f"border-radius: 12px; padding: 7px 10px; font-size: 12px; }}"
                        f"QComboBox::drop-down {{ border: none; width: 22px; }}"
                        f"QComboBox QAbstractItemView {{ background: {T['card']}; color: {T['fg']}; "
                        f"selection-background-color: {T['soft']}; selection-color: {T['fg']}; }}")
    fonts.textActivated.connect(lambda name: window.set_title(clip.id, font=name))
    box.addWidget(fonts)
    toggles = []
    for key, name in (("bold", "Жирный"), ("italic", "Курсив"), ("upper", "ПРОПИСНЫЕ")):
        toggles.append(small(button(name, "chipon" if style[key] else "chip",
                                    lambda k=key: window.set_title(clip.id, **{k: not style[k]}))))
    row_of(box, *toggles[:2])
    box.addWidget(toggles[2])
    segmented(box, [("left", "Слева"), ("center", "Центр"), ("right", "Справа")], style["align"],
              74, lambda key: window.set_title(clip.id, align=key))
    live = lambda key: lambda c, v: window.restyle_title(c, key, v)
    slider(window, box, clip, "Размер букв", .02, .25, style["px"], .08,
           lambda v: f"{round(v * 1000)}", live("px"))
    slider(window, box, clip, "Между буквами", -5.0, 60.0, style["spacing"], 0.0,
           lambda v: f"{round(v)}%", live("spacing"))
    slider(window, box, clip, "Между строками", .8, 2.0, style["leading"], 1.06, percent,
           live("leading"))


def look(window, box, clip):
    style = titles.clean(clip.look)
    colour_row(window, box, "Цвет букв", style["color"],
               lambda c: window.set_title(clip.id, color=c))
    live = lambda key: lambda c, v: window.restyle_title(c, key, v)
    slider(window, box, clip, "Обводка", 0.0, 1.0, style["outline"], 0.0, percent, live("outline"))
    slider(window, box, clip, "Тень", 0.0, 1.0, style["shadow"], .5, percent, live("shadow"))
    box.addWidget(small(button("Свечение ✓" if style["glow"] else "Свечение",
                               "chipon" if style["glow"] else "chip",
                               lambda: window.set_title(clip.id, glow=not style["glow"]))))
    if style["outline"] > 0 or style["glow"]:
        colour_row(window, box, "Цвет обводки и свечения", style["outline_color"],
                   lambda c: window.set_title(clip.id, outline_color=c))
    box.addWidget(small(button("Плашка под текстом ✓" if style["plate"] else "Плашка под текстом",
                               "chipon" if style["plate"] else "chip",
                               lambda: window.set_title(clip.id, plate=not style["plate"]))))
    if style["plate"]:
        colour_row(window, box, "Цвет плашки", style["plate_color"],
                   lambda c: window.set_title(clip.id, plate_color=c))
        slider(window, box, clip, "Плотность плашки", .1, 1.0, style["plate_alpha"], 1.0, percent,
               live("plate_alpha"))
        slider(window, box, clip, "Скругление", 0.0, 1.0, style["round"], .5, percent,
               live("round"))


def animation(window, box, clip):
    if not hasattr(window, "demo"):
        window.demo = demo()
    side = window.anim_side
    segmented(box, [("in", "Появление"), ("out", "Исчезание")], side, 112, window.set_anim_side)
    leaving = side == "out"
    current = clip.anim_out if leaving else clip.anim_in
    grid = QGridLayout()
    grid.setSpacing(4)
    entries = [("", "Нет")] + [(k, o if leaving else i) for k, i, o in anim.KINDS]
    for number, (key, name) in enumerate(entries):
        tile = AnimTile(key, name, leaving, current, window.demo)
        tile.chosen.connect(lambda k, c=clip.id: window.set_anim(c, k))
        grid.addWidget(tile, number // 3, number % 3)
    box.addLayout(grid)
    if current:
        field = "anim_out_dur" if leaving else "anim_in_dur"
        slider(window, box, clip, "Длительность", .1, max(.2, min(3.0, clip.dur)),
               getattr(clip, field), .6, seconds, lambda c, v: setattr(c, field, round(v, 2)))
        box.addWidget(small(button("▶ Посмотреть", "soft", lambda: window.show_anim(clip.id))))
        box.addWidget(small(button("Всем клипам этой дорожки", "soft",
                                   lambda: window.anim_for_all(clip.id))))


def frame(window, box, clip):
    if clip.kind in ("video", "audio"):
        speed_row(window, box, clip)
    if clip.kind != "text":
        row_of(box, small(button("Повернуть 90°", "soft", lambda: window.rotate(clip.id)), 36),
               small(button("Зеркало ✓" if clip.mirror else "Зеркало", "soft",
                            lambda: window.mirror(clip.id)), 36))
        segmented(box, [("fit", "Вписать"), ("fill", "Заполнить")], "fill" if clip.fill else "fit",
                  104, lambda key: window.set_fill(clip.id, key == "fill"))
    else:
        box.addWidget(label("Положение (можно тащить по кадру)", "muted"))
        grid = QGridLayout()
        grid.setSpacing(4)
        for number, (h, v) in enumerate((a, b) for b in (-1, 0, 1) for a in (-1, 0, 1)):
            mark = ("↖", "↑", "↗", "←", "•", "→", "↙", "↓", "↘")[number]
            grid.addWidget(small(button(mark, "chip",
                                        lambda h=h, v=v: window.place_title(clip.id, h, v))),
                           number // 3, number % 3)
        box.addLayout(grid)
    base = .5 if clip.track == "over" else 1.0
    slider(window, box, clip, "Масштаб", .1, 3.0, clip.scale, base, percent,
           lambda c, v: setattr(c, "scale", round(v, 3)))
    slider(window, box, clip, "Сдвиг по ширине", -1.0, 1.0, clip.x, 0.0, percent,
           lambda c, v: setattr(c, "x", round(v, 3)))
    slider(window, box, clip, "Сдвиг по высоте", -1.0, 1.0, clip.y, 0.0, percent,
           lambda c, v: setattr(c, "y", round(v, 3)))


def speed_row(window, box, clip):
    box.addWidget(label("Скорость", "muted"))
    segmented(box, [(f"{v:g}", f"{v:g}×") for v in SPEEDS], f"{clip.speed:g}", 36,
              lambda key: window.set_speed(clip.id, float(key)), 28)


def sound(window, box, clip):
    if clip.kind == "audio":
        speed_row(window, box, clip)
    if not (clip.sound or clip.kind == "audio"):
        hint = label("У этого клипа нет звука." if clip.volume else
                     "Звук отделён и лежит на дорожке «Звук».", "muted")
        hint.setWordWrap(True)
        box.addWidget(hint)
        return
    slider(window, box, clip, "Громкость", 0.0, 2.0, clip.volume, 1.0, percent,
           lambda c, v: setattr(c, "volume", round(v, 3)))
    top = min(5.0, clip.dur)
    slider(window, box, clip, "Нарастание", 0.0, top, clip.fade_in, 0.0, seconds,
           lambda c, v: setattr(c, "fade_in", round(v, 2)))
    slider(window, box, clip, "Затухание", 0.0, top, clip.fade_out, 0.0, seconds,
           lambda c, v: setattr(c, "fade_out", round(v, 2)))
    if clip.kind == "video":
        box.addWidget(small(button("Отделить звук от видео", "soft", window.detach_sound), 36))


def markers(window, box):
    box.addWidget(label("Свойства", "head"))
    box.addWidget(label("Выбери клип на ленте.", "muted"))
    box.addSpacing(6)
    box.addWidget(small(button("＋ Добавить надпись", "acc", window.add_title), 40))
    box.addSpacing(10)
    box.addWidget(label("Маркеры", "head"))
    if not window.project.markers:
        empty = label("M ставит метку там, где стоит головка.", "muted")
        empty.setWordWrap(True)
        box.addWidget(empty)
    marks = QListWidget()
    marks.setFocusPolicy(Qt.NoFocus)
    marks.setStyleSheet("QListWidget { background: transparent; border: none; }"
                        "QListWidget::item { padding: 5px 2px; }")
    for second, note in window.project.markers:
        marks.addItem(f"{window.stamp(second)}   {note or 'без подписи'}")
    marks.itemClicked.connect(
        lambda item: window.scrub(window.project.markers[marks.row(item)][0]))
    marks.itemDoubleClicked.connect(lambda item: window.rename_marker(marks.row(item)))
    box.addWidget(marks, 1)


PAGES = {"words": words, "look": look, "anim": animation, "frame": frame, "sound": sound}


def build(window, box, clip):
    name = label({"image": "Картинка", "text": "Надпись"}.get(clip.kind, clip.name), "head")
    name.setText(name.fontMetrics().elidedText(name.text(), Qt.ElideMiddle, 220))
    box.addWidget(name)
    box.addWidget(label(f"с {window.stamp(clip.start)}, длина {clip.dur:.1f} с", "muted"))
    tabs = TABS[clip.kind]
    keys = [k for k, _ in tabs]
    current = window.tab.get(clip.kind, keys[0])
    if len(tabs) > 1:
        wide = {2: 112, 3: 78, 4: 62}[len(tabs)]
        segmented(box, list(tabs), current, wide,
                  lambda key: window.set_tab(clip.kind, key))
    PAGES[current](window, box, clip)
    box.addStretch()
