"""Окно субтитров: слева живой кадр с настоящей строкой, справа всё, что можно настроить."""
from PySide6.QtCore import QElapsedTimer, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QPlainTextEdit, QStackedWidget, QVBoxLayout, QWidget

from ..store import save_settings
from ..toolparts import painter
from . import captions, vocab
from .fader import Fader
from .pick import Dialog, Pick, Tabs, row, toggle
from .side import Heading, Tones, spoken
from .theme import T, Flat, Flip, dark, radius, scroller, strict, text

DEMO = ["Так", "выглядят", "субтитры"]


def percent(value):
    return f"{value}%"


def ms(value):
    return f"{value} мс"


class Chapters(Tabs):
    """Шесть вкладок: в узком окне встают плотнее."""

    def cells(self):
        cells = super().cells()
        over = cells[-1].right() - self.width()
        if over <= 0 or not self.width():
            return cells
        cut = min(14.0, over / (len(cells) - 1))
        return [box.translated(-cut * n, 0) for n, box in enumerate(cells)]


class Stage(QWidget):
    """Кадр и строка, которая проигрывается по кругу."""

    def __init__(self, dialog):
        super().__init__()
        self.dialog, self.clock = dialog, QElapsedTimer()
        self.clock.start()
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.update)
        self.beat.start(33)

    def picture(self):
        """Где на виджете лежит кадр."""
        wide, high = self.dialog.page.project.size
        k = min(self.width() / wide, self.height() / high)
        return QRectF((self.width() - wide * k) / 2, (self.height() - high * k) / 2, wide * k, high * k)

    def paintEvent(self, _):
        p = painter(self)
        box = self.picture()
        shape = QPainterPath()
        shape.addRoundedRect(box, radius(10), radius(10))
        p.fillPath(shape, QColor("#141414"))
        p.setClipPath(shape)
        shot = self.dialog.shot
        if not shot.isNull():
            p.drawPixmap(box, shot, QRectF(shot.rect()))
        kept = captions.state(self.dialog.page.project)
        if self.dialog.tabs.now == 4:                                   # поля видно на вкладке «Место»
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 150), 1, Qt.DashLine))
            p.drawRoundedRect(captions.margins(box, kept), 6, 6)
        words, begins, ends = self.dialog.line()
        long = max(ends[-1] + .6, 1.4)
        t = (self.clock.elapsed() / 1000) % (long + .35)
        if t < long:
            k, came, left, since, through = captions.frame((0.0, long, words, begins, ends), t, kept)
            captions.draw(p, box, words, k, kept, came, left, since, through)


class Cards(QWidget):
    """Готовые стили плитками."""

    def __init__(self, dialog):
        super().__init__()
        self.dialog, self.hot, self.t = dialog, None, 0.0
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.step)
        self.beat.start(90)
        self.grow()

    def columns(self):
        return max(2, self.width() // 150)

    def grow(self):
        rows = -(-len(captions.STYLES) // self.columns())
        self.setFixedHeight(rows * 96)

    def resizeEvent(self, _):
        self.grow()

    def step(self):
        if self.isVisible():
            self.t += .09
            self.update()

    def cell(self, n):
        count = self.columns()
        wide = (self.width() - (count - 1) * 8) / count
        return QRectF(n % count * (wide + 8), n // count * 96, wide, 88)

    def hit(self, at):
        return next((n for n in range(len(captions.STYLES)) if self.cell(n).contains(at)), None)

    def mouseMoveEvent(self, event):
        self.hot = self.hit(event.position())
        self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is not None:
            self.dialog.put(style=captions.STYLES[n][0])
            self.dialog.rebuild()

    def paintEvent(self, _):
        p = painter(self)
        now = captions.state(self.dialog.page.project)["style"]
        for n, (key, name, _) in enumerate(captions.STYLES):
            box = self.cell(n)
            art_box = QRectF(box.left() + 1, box.top() + 1, box.width() - 2, 64)
            p.save()
            shape = QPainterPath()
            shape.addRoundedRect(art_box, radius(8), radius(8))
            p.setClipPath(shape)
            spoken(p, art_box, key, self.t)
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac" if key == now else "mu" if n == self.hot else "line"]), 2 if key == now else 1))
            p.drawRoundedRect(art_box, radius(8), radius(8))
            text(p, QRectF(box.left(), box.top() + 68, box.width(), 18), name, 11.5, T["fg" if key == now else "mu"], 700)


class Captions(Dialog):
    TITLE, ICON, SIZE = "Субтитры", "cut:caps", (1060, 620)

    def __init__(self, page):
        super().__init__(page)
        project = page.project
        self.before, self.undone = dict(project.captions), False
        self.shot = self.grab_frame()
        if not captions.state(project)["on"]:
            project.captions = {**captions.state(project), "on": True}
        self.stage = Stage(self)
        self.left.addWidget(self.stage, 1)
        self.tabs = Chapters([("Стиль", "cut:grid"), ("Текст", "cut:text"), ("Эффекты", "cut:fx"), ("Движение", "cut:trans"), ("Место", "cut:zones"), ("Слова", "cut:word")])
        self.pages = QStackedWidget()
        self.tabs.picked.connect(self.pages.setCurrentIndex)
        self.right.addWidget(self.tabs)
        self.right.addSpacing(4)
        self.right.addWidget(self.pages, 1)
        self.rebuild()
        reset = Flat("Сбросить стиль", "cut:undo", False, self.reset, 32)
        cancel = Flat("Отмена", "x", False, self.cancel, 32)
        done = Flat("Готово", "cut:ok", True, self.accept, 32)
        self.foot.addWidget(reset)
        self.foot.addStretch()
        self.foot.addWidget(cancel)
        self.foot.addWidget(done)

    def grab_frame(self):
        """Кадр у головки без субтитров и без ручек."""
        view, project = self.page.view, self.page.project
        kept, view.clean = dict(project.captions), True
        project.captions = {**kept, "on": False}
        shot = view.grab(view.canvas()[0].toAlignedRect())
        project.captions, view.clean = kept, False
        return shot

    def line(self):
        """Строка для предпросмотра и времена её слов: та, что у головки, иначе первая."""
        rows = captions.rows(self.page.project)
        if not rows:
            return [captions.shown(w, captions.state(self.page.project)) for w in DEMO], [.05, .45, 1.0], [.4, .95, 1.6]
        t = self.page.engine.t
        start, end, words, begins, ends = next((r for r in rows if r[1] > t), rows[0])
        return words, [a - start for a in begins], [b - start for b in ends]

    # --- изменения ---
    def put(self, **changes):
        look = captions.preset(changes["style"]) if "style" in changes else {}
        self.page.project.captions = {**captions.state(self.page.project), **look, **changes}
        self.page.view.update()
        self.stage.clock.restart()
        self.update_cards()

    def update_cards(self):
        for one in self.findChildren(Cards):
            one.update()

    def reset(self):
        self.put(style=captions.state(self.page.project)["style"], sync=0)
        self.rebuild()

    def cancel(self):
        self.undone = True
        self.leave()

    def accept(self):
        self.leave()

    def leave(self):
        if self.leaving:
            return
        if self.undone:
            self.page.project.captions = self.before
        super().leave()
        self.stage.beat.stop()
        if self.undone:
            self.page.view.update()
        elif self.page.project.captions != self.before:
            QTimer.singleShot(0, self.page, lambda: self.page.commit(False))

    # --- вкладки ---
    def rebuild(self):
        at = self.pages.currentIndex()
        while self.pages.count():
            old = self.pages.widget(0)
            self.pages.removeWidget(old)
            old.hide()
            old.deleteLater()
        self.faders, self.flips, self.picks = {}, {}, {}
        for build in (self.style_tab, self.text_tab, self.effect_tab, self.motion_tab, self.place_tab, self.words_tab):
            body = QWidget()
            lines = QVBoxLayout(body)
            lines.setContentsMargins(0, 0, 10, 8)
            lines.setSpacing(6)
            build(lines, captions.state(self.page.project))
            lines.addStretch()
            with dark():
                self.pages.addWidget(scroller(body, self))
        self.pages.setCurrentIndex(max(0, at))

    def slide(self, lines, key, title, shows=percent, scale=1):
        low, high = captions.RANGES[key]
        now = captions.state(self.page.project)[key]
        one = Fader(title, round(low * scale), round(high * scale), round(now * scale), shows,
                    lambda v: self.put(**{key: v / scale if scale != 1 else v, **({"zone": "own"} if key in ("mx", "mtop", "mbottom") else {})}))
        self.faders[key] = one
        lines.addWidget(one)

    def choose(self, lines, key, title, icon, options, after=None):
        one = Pick(options, captions.state(self.page.project)[key])

        def picked(value):
            self.put(**{key: value})
            if after:
                after(value)
        one.picked.connect(picked)
        self.picks[key] = one
        lines.addWidget(row(title, icon, one))

    def tones(self, lines, key, title, colours):
        one = Tones(captions.state(self.page.project)[key], colours)

        def picked(value):
            one.now = value.upper()
            one.update()
            self.put(**{key: value})
        one.picked.connect(picked)
        lines.addWidget(row(title, "cut:pipette", one))

    def switch(self, lines, key, title, icon):
        one = Flip("", bool(captions.state(self.page.project)[key]), lambda on: self.put(**{key: on}))
        one.setAccessibleName(title)
        one.setFixedWidth(48)
        self.flips[key] = one
        lines.addWidget(toggle(title, icon, one))

    def style_tab(self, lines, kept):
        lines.addWidget(Cards(self))

    def text_tab(self, lines, kept):
        self.choose(lines, "font", "Шрифт", "cut:text", [(k, n) for k, n, _ in captions.FONTS])
        self.slide(lines, "size", "Размер")
        self.slide(lines, "weight", "Жирность", str)
        self.slide(lines, "spacing", "Между буквами")
        self.slide(lines, "leading", "Между строками")
        self.choose(lines, "align", "Выравнивание", "cut:fit", [("left", "По левому краю"), ("center", "По центру"), ("right", "По правому краю")])
        self.slide(lines, "words", "Слов в строке", str)
        self.slide(lines, "lines", "Строк не больше", str)
        self.switch(lines, "caps", "Все заглавные", "cut:caps")
        self.switch(lines, "punct", "Точки и запятые", "cut:pen")

    def effect_tab(self, lines, kept):
        self.choose(lines, "effect", "Слово звучит", "cut:word", list(captions.EFFECTS))
        self.tones(lines, "color", "Цвет текста", ("#FFFFFF", "#111111", "#FFD43B", "#F4EDE4"))
        self.tones(lines, "hot", "Цвет слова", ("#FF6B4A", "#FFD43B", "#54E38E", "#4DA3FF", "#B9BCFF", "#FF6FB5"))
        self.slide(lines, "dim", "Приглушить")
        lines.addWidget(Heading("Обводка"))
        self.slide(lines, "outline", "Толщина")
        self.tones(lines, "outline_color", "Цвет", ("#000000", "#FFFFFF", "#2A1A5E", "#5A1E10"))
        lines.addWidget(Heading("Тень и свечение"))
        self.slide(lines, "shadow", "Сила")
        self.slide(lines, "shadow_blur", "Размытие")
        self.slide(lines, "shadow_dist", "Отступ")
        self.tones(lines, "shadow_color", "Цвет", ("#000000", "#7A6CFF", "#FF6B4A", "#27C4A0", "#FFFFFF"))
        lines.addWidget(Heading("Подложка"))
        self.choose(lines, "plate", "Вид", "cut:rect", list(captions.PLATES))
        self.tones(lines, "plate_color", "Цвет", ("#000000", "#FFFFFF", "#1D1A33", "#FF5C39"))
        self.slide(lines, "plate_alpha", "Плотность")
        self.slide(lines, "round", "Скругление")

    def motion_tab(self, lines, kept):
        self.choose(lines, "in", "Появление", "cut:up", list(captions.INS))
        self.choose(lines, "out", "Исчезание", "cut:down", list(captions.OUTS))
        self.slide(lines, "time", "Длительность", ms)
        self.slide(lines, "sync", "Раньше / позже", ms)
        lines.addWidget(Heading("", "Сдвиг «раньше / позже» двигает все субтитры разом, если слова спешат или отстают."))

    def place_tab(self, lines, kept):
        def zone(key):
            found = next(z for z in captions.ZONES if z[0] == key)[2]
            if found:
                self.put(mx=found[0], mtop=found[1], mbottom=found[2])
                for name, value in zip(("mx", "mtop", "mbottom"), found):
                    self.faders[name].now = value
                    self.faders[name].update()
        self.choose(lines, "zone", "Поля для", "cut:phone", [(k, n) for k, n, _ in captions.ZONES], zone)
        self.slide(lines, "mx", "Поля по бокам")
        self.slide(lines, "mtop", "Поле сверху")
        self.slide(lines, "mbottom", "Поле снизу")
        self.slide(lines, "y", "Высота", lambda v: "центр" if not v else f"{'↓' if v > 0 else '↑'} {abs(v)}%", 100)
        self.slide(lines, "x", "Вбок", lambda v: "центр" if not v else f"{'→' if v > 0 else '←'} {abs(v)}%", 100)
        self.choose(lines, "titles", "Когда есть титр", "cut:text", list(captions.TITLES))
        lines.addWidget(Heading("", "Пунктир на кадре — граница. За неё буквы не выходят ни при каких настройках."))

    def words_tab(self, lines, kept):
        lines.addWidget(Heading("Словарь названий", "По слову в строке. После «=» — как программа его слышит: Playwright = плейрат"))
        host = self.page.box.host
        with dark():
            box = QPlainTextEdit(host.settings.get("cut_vocab") or "")
            box.setPlaceholderText("VOOB\nSupabase\nClaude Code = клод код")
            box.setFixedHeight(150)
            box.setStyleSheet(f"QPlainTextEdit {{ background: {T['bg']}; color: {T['fg']}; border: 1px solid {T['line']}; border-radius: 7px; padding: 6px; font-size: 13px; }} QPlainTextEdit:focus {{ border-color: {T['mu']}; }}")

        def keep():
            host.settings["cut_vocab"] = box.toPlainText()
            save_settings(host.settings)
        box.textChanged.connect(keep)
        self.vocab = box
        lines.addWidget(box)
        lines.addWidget(Flat("Исправить расшифровку", "cut:ok", True, self.correct, 32), 0, Qt.AlignLeft)
        self.told = Heading("", "Новые расшифровки исправляются по словарю сами.")
        lines.addWidget(self.told)

    def correct(self):
        project, total = self.page.project, 0
        for path, rows in list(project.speech.items()):
            project.speech[path], count = vocab.apply(rows, self.vocab.toPlainText())
            total += count
        self.told.words, self.told.under = "", f"Исправил слов: {total}" if total else "Исправлять нечего."
        self.told.update()
        self.page.view.update()
        self.stage.clock.restart()
        if total:
            self.page.commit(False)

    def lay(self):
        if not hasattr(self, "stage"):
            return
        super().lay()
        wide = self.card.width()
        self.side.setFixedWidth(max(220, min(round(wide * .48), wide - 530)))


strict(Cards, Chapters, Stage, Tones)
