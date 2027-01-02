"""Боковые панели Cut: слева материалы, титры, переходы, цвет, музыка и слова; справа свойства клипа."""
from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPlainTextEdit, QVBoxLayout, QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT
from ..llm.edges import Edges
from ..pace import tune
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from . import anim, captions, colour, matte, motion, extra, glyphs, titles, tunes  # noqa: F401
from .model import SPEEDS, sort
from .ribbon import tall_time
from .fader import Fader
from .stills import still
from .theme import Flat, Flip, radius, scroller, strict

TABS = (("film", "Материалы", "cut:film"), ("text", "Титры и субтитры", "cut:text"), ("trans", "Переходы", "cut:trans"), ("fx", "Цвет", "cut:fx"), ("music", "Музыка и ритм", "cut:music"), ("say", "Слова", "cut:word"))


class Tabs(QWidget):
    """Шесть значков: в ряд или столбиком."""
    picked = Signal(str)

    def __init__(self, panel):
        super().__init__(panel)
        self.key, self.hot, self.tall = "film", None, False
        self.setMouseTracking(True)
        self.setAccessibleName("Разделы")

    def cell(self, n):
        if self.tall:
            return QRectF(4, 4 + n * 46, self.width() - 8, 42)
        w = (self.width() - 8) / len(TABS)
        return QRectF(4 + n * w, 4, w, self.height() - 8)

    def hit(self, at):
        return next((n for n in range(len(TABS)) if self.cell(n).contains(at)), None)

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.setToolTip(TABS[hot][1] if hot is not None else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is not None:
            self.picked.emit(TABS[n][0])

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        if not self.tall:
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(self.rect()), radius(18), radius(18))
        for n, (key, _, icon) in enumerate(TABS):
            box, on = self.cell(n), key == self.key
            if on or self.hot == n:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["card"]) if on and not self.tall else blend(cool(), T["fg"], .06 if not on else 0))
                p.drawRoundedRect(box, radius(14), radius(14))
            c = box.center()
            art.sign(p, icon, QRectF(c.x() - 8.5, c.y() - 8.5, 17, 17), T["ac"] if on else T["mu"], 2)


def tile(p, box, row, hot, on, draw):
    """Плитка: картинка, длительность и имя. on — выбрана или стоит сейчас."""
    p.setPen(QPen(QColor(T["ac"]), 1.8) if on else Qt.NoPen)
    p.setBrush(blend(blend(cool(), T["fg"], .07 if hot else 0), T["ac"], .16 if on else 0))
    p.drawRoundedRect(box.adjusted(1, 1, -1, -1), radius(14), radius(14))
    pane = QRectF(box.left() + 5, box.top() + 5, box.width() - 10, box.height() - 27)
    p.save()
    path = QPainterPath()
    path.addRoundedRect(pane, radius(10), radius(10))
    p.setClipPath(path)
    draw(p, pane)
    p.restore()
    if row.get("time"):
        size = QFontMetricsF(face(10, 700)).horizontalAdvance(row["time"]) + 10
        tag = QRectF(pane.right() - size - 4, pane.bottom() - 19, size, 15)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 150))
        p.drawRoundedRect(tag, radius(5), radius(5))
        text(p, tag, row["time"], 10, "#FFFFFF", 700)
    text(p, QRectF(box.left() + 7, box.bottom() - 21, box.width() - 14, 16), row["name"], 11, T["fg"], 600, elide=True)


class Grid(QWidget):
    """Плитки: титр, переход или настроение цвета. Нажал — сработало. Материалы живут в bin.py."""
    picked = Signal(object)
    asked = Signal(object, QPoint)

    def __init__(self, panel, rows, high=76, least=92, live=False):
        super().__init__()
        self.panel, self.rows, self.high, self.least, self.hot, self.pressed, self.clock = panel, rows, high, least, None, None, 0.0
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.tick)
        self.live = live and not reduced_motion()

    def showEvent(self, _):
        self.fit()

    def hideEvent(self, _):
        self.timer.stop()

    def tick(self):
        self.clock += self.timer.interval() / 1000
        if self.hot is not None and self.hot < len(self.rows):
            self.update(self.cell(self.hot).toAlignedRect())

    def columns(self):
        return max(1, (self.width() + 8) // (self.least + 8))

    def cell(self, n):
        c = self.columns()
        w = (self.width() - (c - 1) * 8) / c
        return QRectF(n % c * (w + 8), n // c * (self.high + 8), w, self.high)

    def fit(self):
        high = max(1, -(-len(self.rows) // self.columns()) * (self.high + 8))
        if self.height() != high:
            self.setFixedHeight(high)

    def resizeEvent(self, _):
        self.fit()

    def hit(self, at):
        return next((n for n in range(len(self.rows)) if self.cell(n).contains(at)), None)

    def mouseMoveEvent(self, event):
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot, self.clock = hot, 0.0
            self.setCursor(Qt.PointingHandCursor if hot is not None else Qt.ArrowCursor)
            self.setToolTip(self.rows[hot].get("tip", "") if hot is not None else "")
            self.timer.start() if self.live and hot is not None else self.timer.stop()
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.timer.stop()
        self.update()

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is not None and event.button() == Qt.LeftButton:
            self.pressed = n, event.position()

    def mouseReleaseEvent(self, event):
        pressed, self.pressed = self.pressed, None
        if pressed and self.hit(event.position()) == pressed[0]:
            self.picked.emit(self.rows[pressed[0]])

    def contextMenuEvent(self, event):
        n = self.hit(QPointF(event.pos()))
        if n is not None:
            self.asked.emit(self.rows[n], event.globalPos())

    def paintEvent(self, event):
        p, seen = painter(self), QRectF(event.rect())
        for n, row in enumerate(self.rows):
            box = self.cell(n)
            if not box.intersects(seen):
                continue
            tile(p, box, row, self.hot == n, row.get("on"), lambda p, pane: row["draw"](p, pane, self.clock if self.hot == n else None) if "draw" in row else self.cover(p, pane, row["shot"]))

    @staticmethod
    def cover(p, pane, shot):
        k = max(pane.width() / max(1, shot.width()), pane.height() / max(1, shot.height()))
        w, h = pane.width() / k, pane.height() / k
        p.drawImage(pane, shot, QRectF((shot.width() - w) / 2, (shot.height() - h) / 2, w, h))


class Script(QWidget):
    """Речь текстом. Протянул по словам, нажал Delete — их нет в ролике, лента сомкнулась."""
    seeked = Signal(float)
    cut = Signal(float, float)
    marked = Signal(bool)

    def __init__(self, page):
        super().__init__()
        self.page, self.words, self.boxes, self.range, self.start, self.now = page, [], [], None, None, -1
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setCursor(Qt.IBeamCursor)
        self.setAccessibleName("Речь текстом")

    def fill(self):
        words = self.page.project.words()
        if words != self.words:
            self.words, self.range = words, None
            self.marked.emit(False)
        self.lay()

    def lay(self):
        """Слова строками. Пауза длиннее полусекунды видна точками, её тоже можно стереть."""
        size, x, y, self.boxes, last = QFontMetricsF(face(14.5, 500)), 2.0, 4.0, [], None
        room = max(60, self.width() - 6)
        for n, (word, a, b) in enumerate(self.words):
            if last is not None and a - last > .45:
                wide = min(44.0, 12 + (a - last) * 12)
                if x + wide > room:
                    x, y = 2.0, y + 28
                self.boxes.append((QRectF(x, y, wide, 25), "…", last, a, -1))
                x += wide + 3
                if a - last > 1.6:
                    x, y = 2.0, y + 38
            wide = size.horizontalAdvance(word) + 8
            if x + wide > room and x > 4:
                x, y = 2.0, y + 28
            self.boxes.append((QRectF(x, y, wide, 25), word, a, b, n))
            x += wide + 2
            last = b
        self.setFixedHeight(round(y + 40))
        self.update()

    def resizeEvent(self, _):
        self.lay()

    def follow(self, t):
        now = next((i for i, (_, _, a, b, n) in enumerate(self.boxes) if n >= 0 and a <= t < b + .05), -1)
        if now != self.now:
            self.now = now
            self.update()
            return self.boxes[now][0] if now >= 0 else None
        return None

    def hit(self, at):
        if not self.boxes:
            return None
        return min(range(len(self.boxes)), key=lambda i: abs(self.boxes[i][0].center().y() - at.y()) * 6 + max(0.0, abs(self.boxes[i][0].center().x() - at.x()) - self.boxes[i][0].width() / 2))

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if n is not None and event.button() == Qt.LeftButton:
            if event.modifiers() & Qt.ShiftModifier and self.range:
                self.range = min(self.range[0], n), max(self.range[1], n)
            else:
                self.start, self.range = n, (n, n)
                self.seeked.emit(self.boxes[n][2] + .001)
            self.marked.emit(True)
            self.update()

    def mouseMoveEvent(self, event):
        if self.start is not None:
            n = self.hit(event.position())
            self.range = min(self.start, n), max(self.start, n)
            self.update()

    def mouseReleaseEvent(self, _):
        self.start = None

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.range:
            return self.remove()
        if event.key() == Qt.Key_Escape:
            self.range = None
            self.marked.emit(False)
            return self.update()
        event.ignore()

    def remove(self):
        if self.range:
            a, b = self.boxes[self.range[0]][2], self.boxes[self.range[1]][3]
            self.range = None
            self.marked.emit(False)
            self.cut.emit(a, b)

    def paintEvent(self, event):
        p, seen = painter(self), QRectF(event.rect())
        for i, (box, word, _, _, n) in enumerate(self.boxes):
            if not box.intersects(seen):
                continue
            chosen, now = self.range and self.range[0] <= i <= self.range[1], i == self.now
            if chosen or now:
                p.setPen(Qt.NoPen)
                tone = QColor(T["ac"])
                tone.setAlphaF(1.0 if now and not chosen else .34)
                p.setBrush(tone)
                p.drawRoundedRect(box, radius(7), radius(7))
            text(p, box, word, 14.5, T["on"] if now and not chosen else T["mu"] if n < 0 else T["fg"], 500)


def stay(area, at):
    """Перерисованная панель остаётся там, где её оставили. Плитки узнают свою высоту не сразу, поэтому досматриваем."""
    bar, over = area.verticalScrollBar(), []

    def settle(*_):
        if not over:
            bar.setValue(at)
    bar.rangeChanged.connect(settle)
    QTimer.singleShot(0, area, settle)
    QTimer.singleShot(250, area, lambda: over.append(1))


class Heading(QWidget):
    """Заголовок с пояснением. В узкой панели слова переносятся, а не обрезаются."""

    def __init__(self, words, under=""):
        super().__init__()
        self.words, self.under = words, under
        self.setFixedHeight(42 if under else 26)

    def tall(self, words, px, weight):
        room = QRectF(0, 0, max(40, self.width() - 4), 400)
        return QFontMetricsF(face(px, weight)).boundingRect(room, Qt.TextWordWrap, words).height() if words else 0

    def resizeEvent(self, _):
        need = round(max(20, self.tall(self.words, 13.5, 700)) + (max(17, self.tall(self.under, 11.5, 500)) + 5 if self.under else 6))
        if need != self.height():
            self.setFixedHeight(need)

    def paintEvent(self, _):
        p = painter(self)
        how = Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap
        head = max(20, self.tall(self.words, 13.5, 700))
        text(p, QRectF(2, 2, self.width() - 4, head), self.words, 13.5, T["fg"], 700, align=how)
        if self.under:
            text(p, QRectF(2, head + 2, self.width() - 4, self.height() - head - 2), self.under, 11.5, T["mu"], 500, align=how)


class Flow(QWidget):
    """Кнопки по размеру своих слов: встают в ряд, сколько влезет, остальные ниже."""

    def __init__(self, buttons):
        super().__init__()
        self.buttons = buttons
        for one in buttons:
            one.setParent(self)
        self.setFixedHeight(max(one.height() for one in buttons))

    def lay(self):
        x = y = row = 0
        for one in self.buttons:
            wide = min(one.needs(one.text()), max(40, self.width()))     # в совсем узкой панели слово укоротится многоточием
            if one.width() != wide:
                one.setFixedWidth(wide)
            if x and x + wide > self.width():
                x, y, row = 0, y + row + 8, 0
            one.move(x, y)
            x, row = x + wide + 8, max(row, one.height())
        if self.height() != y + row:
            self.setFixedHeight(y + row)

    def resizeEvent(self, _):
        self.lay()

    def event(self, event):
        if event.type() == QEvent.LayoutRequest:      # надпись на кнопке сменилась
            self.lay()
        return super().event(event)


def flowed(items):
    """Соседние кнопки собираются в общие ряды, остальное идёт как есть."""
    out, run = [], []
    for item in [*items, None]:
        if isinstance(item, Flat):
            run.append(item)
            continue
        if run:
            out.append(Flow(run))
            run = []
        if item is not None:
            out.append(item)
    return out


def stack(*items, gap=8):
    body = QWidget()
    rows = QVBoxLayout(body)
    rows.setContentsMargins(0, 0, 10, 12)
    rows.setSpacing(gap)
    for item in flowed(items):
        rows.addWidget(item)
    rows.addStretch()
    return body


class Shelf(QWidget):
    """Левая панель."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.key, self.area, self.script, self.folded = page, "film", None, None, False
        self.tabs = Tabs(self)
        self.tabs.picked.connect(self.turn)

    # --- раскладка ---
    def resizeEvent(self, _):
        self.place()

    def place(self):
        self.tabs.tall = self.folded
        if self.folded:
            self.tabs.setGeometry(self.rect())
            if self.area:
                self.area.hide()
            return
        self.tabs.setGeometry(10, 10, self.width() - 20, 40)
        if self.area:
            self.area.setGeometry(12, 60, self.width() - 16, self.height() - 66)
            self.area.show()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), radius(24), radius(24))

    def turn(self, key):
        self.page.shelf_asked(key)

    def show_tab(self, key):
        self.key = self.tabs.key = key
        self.tabs.update()
        self.build()

    def build(self):
        at = self.area.verticalScrollBar().value() if self.area else 0
        same = self.area and self.area.property("tab") == self.key
        finder = getattr(self.page, "finder", None)
        if finder is not None:                                  # поиск музыки переживает смену разделов: найденное остаётся
            finder.setParent(self.page)
            finder.hide()
        if self.area:
            self.area.hide()
            self.area.deleteLater()
        self.script = None
        self.area = scroller(getattr(self, "tab_" + self.key)(), self)
        self.area.setProperty("tab", self.key)
        self.area.viewport().setGraphicsEffect(Edges(self.area, 26))
        self.place()
        if same:
            stay(self.area, at)

    # --- разделы ---
    def tab_film(self):
        page, rows = self.page, []
        for path, info in reversed(page.library.items()):
            thumbs, _ = page.arts.get(path, (None, None))
            rows.append({"key": path, "name": info.get("title", ""), "tip": info.get("title", ""), "shot": thumbs[0] if thumbs else page.ghost(info["kind"]), "time": tall_time(info["length"]) if info["length"] else ""})
        add = Flat("Добавить файлы", "cut:plus", True, page.choose_files, 42)
        if not rows:
            return stack(add, Heading("Здесь появятся материалы", "Или перетащи файлы прямо в окно"))
        from .bin import Bar, Bin
        grid, bar = Bin(page, rows), Bar()
        grid.insert.connect(page.insert_many)
        grid.throw.connect(page.throw)
        grid.asked.connect(page.material_menu)
        grid.changed.connect(bar.tell)
        bar.put.connect(lambda: page.insert_many(grid.picked()))
        bar.drop.connect(lambda: page.throw(grid.picked()))
        bar.tell(len(page.held), False)
        body = stack(add, bar, grid)
        body.layout().setStretchFactor(grid, 1)
        return body

    def tab_text(self):
        page = self.page
        styles = Grid(self, [{"key": key, "name": name, "draw": lambda p, box, t, key=key, name=name: sample(p, box, name, key, t)} for key, name, _, _ in titles.PRESETS], 70, 104, True)
        styles.picked.connect(lambda row: page.add_title(row["key"]))
        kept, words = captions.state(page.project), page.project.words()
        parts = [Heading("Титр", "Нажми: появится у головки"), styles, Heading("Субтитры", "Слова загораются вслед за голосом")]
        if words:
            switch = Flip("Показывать субтитры", kept["on"], lambda on: page.set_captions(on=on))
            looks = Grid(self, [{"key": s[0], "name": s[1], "on": s[0] == kept["style"], "draw": lambda p, box, t, s=s: spoken(p, box, s[0], t)} for s in captions.STYLES], 70, 104, True)
            looks.picked.connect(lambda row: page.set_captions(style=row["key"], on=True))
            parts += [switch, looks, Fader("Высота", -45, 45, round(-kept["y"] * 100), lambda v: "по центру" if not v else f"{'выше' if v > 0 else 'ниже'} на {abs(v)}%", lambda v: page.set_captions(live=True, y=-v / 100))]
        else:
            parts.append(Flat("Расслышать речь", "mic", True, page.listen, 42))
        return stack(*parts)

    def tab_trans(self):
        page, target = self.page, self.page.join_target()
        rows = [{"key": key, "name": name, "on": bool(target and target.join == key), "draw": lambda p, box, t, key=key: passing(p, box, key, t)} for key, name in anim.JOINS]
        grid = Grid(self, rows, 76, 96, True)
        grid.picked.connect(lambda row: page.set_join(row["key"]))
        parts = [Heading("Переход", f"На стык у {tall_time(target.start, True)}" if target else "Нужны хотя бы два клипа на ленте"), grid]
        if target:
            parts += [Fader("Длина", 1, 20, round(target.join_dur * 10), lambda v: f"{v / 10:.1f} с".replace(".", ","), lambda v: page.set_join_dur(v / 10)), Flat("На все стыки", "cut:copy", False, page.join_all, 40)]
        return stack(*parts)

    def tab_fx(self):
        page, clip = self.page, self.page.tint_target()
        shot = page.sample_of(clip)
        rows = [{"key": key, "name": name, "on": bool(clip) and (clip.bright, clip.contrast, clip.sat, clip.warm) == look, "shot": tinted(shot, look)} for key, name, look in colour.MOODS]
        grid = Grid(self, rows, 82, 96)
        grid.picked.connect(lambda row: page.set_mood(row["key"]))
        return stack(Heading("Цвет", "Точная настройка справа" if clip else "Сначала положи клип на ленту"), Flat("Корректирующий слой", "cut:adjust", False, page.add_adjust, 40), grid, Flat("На все клипы", "cut:copy", False, page.mood_all, 40))

    def tab_music(self):
        page = self.page
        from .tunesview import Finder
        parts = [Flat("Свой файл", "cut:music", True, page.choose_music, 42),
                 Flat("Закончить запись" if page.voicing else "Озвучить с микрофона", "cut:stop" if page.voicing else "mic", page.voicing, page.voice_toggle, 40)]
        songs = [c for c in page.project.clips if page.project.music(c) and c.kind == "audio"]
        beats = page.project.beat_times()
        if songs:
            if beats:
                parts += [Heading("Ритм", f"Долей на ленте: {len(beats)}"), Flip("Доли видны и притягивают", captions.state(page.project)["beat"], lambda on: page.set_captions(beat=on)), Flat("Стыки на доли", "cut:tight", False, page.to_beat, 40)]
            else:
                parts += [Heading("Ритм", "Клипы встанут под музыку"), Flat("Найти доли", "cut:tight", False, page.find_beats, 40)]
            parts += [Heading("Тише под голос", "Музыка опустится там, где говорят"), Flat("Приглушить под речью", "vol", False, page.duck, 40)]
            if tunes.credits([c.path for c in songs]):
                parts += [Heading("Подписи авторов", "Вставь их в описание ролика"), Flat("Скопировать подписи", "cut:copy", False, page.copy_credits, 40)]
        if getattr(page, "finder", None) is None:
            page.finder = Finder(page)
        page.finder.show()
        parts += [Heading("Найти музыку", "Можно в свои ролики и рекламу"), page.finder]
        return stack(*parts)

    def tab_say(self):
        page = self.page
        if not page.project.words():
            return stack(Heading("Монтаж текстом", "Программа расслышит речь, стёр слово, и его нет в видео"), Flat("Расслышать речь", "mic", True, page.listen, 42),
                         Heading("Всё считается на этом компьютере", "Интернет не нужен"))
        self.script = Script(page)
        self.script.seeked.connect(page.seek)
        self.script.cut.connect(page.cut_words)
        quick = Flat("Убрать паузы и «эм»", "cut:split", False, page.tighten, 40)
        gone = Flat("Вырезать выбранное", "cut:bin", False, self.script.remove, 40)
        gone.setEnabled(False)
        self.script.marked.connect(gone.setEnabled)
        body = stack(quick, gone, self.script)
        QTimer.singleShot(0, self.script, self.script.fill)
        return body

    def follow(self, t):
        if self.script is not None and self.script.isVisible():
            box = self.script.follow(t)
            if box is not None and self.page.engine.playing:
                self.area.ensureVisible(0, self.script.y() + round(box.center().y()), 0, 80)


# --- маленькие рисунки на плитках ---
def scenery(p, box, second=False):
    """Фон примера: настоящий кадр, обрезанный по плитке. second — кадр, на который переходят."""
    shot = still(second)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    Grid.cover(p, box, shot)


_scenes = {}


def scene_image(box, late):
    key = round(box.width()), round(box.height()), late
    if key not in _scenes:
        image = QImage(max(2, key[0] * 2), max(2, key[1] * 2), QImage.Format_ARGB32_Premultiplied)
        p = painter(image)
        scenery(p, QRectF(0, 0, image.width(), image.height()), late)
        p.end()
        _scenes[key] = image
    return _scenes[key]


def passing(p, box, key, t):
    """Переход показывает сам себя: под мышью проигрывается, без неё стоит на середине."""
    p.drawImage(box, scene_image(box, False))
    v = .5 if t is None else min(1.0, (t % 1.5) / .9)
    if not key:
        v = 1.0 if v >= .5 else 0.0
        if t is None:
            half = QRectF(box.center().x(), box.top(), box.width() / 2, box.height())
            return p.drawImage(half, scene_image(half, True))
    if v > 0:
        anim.draw(p, box, box, scene_image(box, True), key, v)


def sample(p, box, name, preset, t):
    scenery(p, box)
    p.fillRect(box, QColor(0, 0, 0, 80))                       # кадр чуть в тень, чтобы надпись читалась
    if not t:
        t = 1.0
    image = titles.picture(name, titles.look(preset), (1000, 560))
    k = min(box.width() * .86 / image.width(), box.height() * .72 / image.height())
    w, h = image.width() * k, image.height() * k
    came = titles.starts(preset)[1]
    anim.draw(p, box, QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h), image, came, min(1.0, (t % 1.8) / (1.1 if came == "typing" else .6)))


def spoken(p, box, style, t):
    scenery(p, box)
    big = QRectF(box.left() - box.width() * .75, box.top() - box.height() * 1.3, box.width() * 2.5, box.height() * 3.6)
    captions.draw(p, big, ["Кофе", "с", "собой"], int((t or 0) / .45) % 3, {**captions.USUAL, "style": style, "y": 0.0})


def tinted(shot, look):
    class Look:
        bright, contrast, sat, warm = look
        tinted = look != (1.0, 1.0, 1.0, 0.0)
    return colour.apply(shot, Look)


class Fold(QWidget):
    """Раздел свойств: заголовок со значением, внутри то, чем управляют."""
    toggled = Signal(str)

    def __init__(self, key, icon, name, value, open_, *items):
        super().__init__()
        self.key, self.icon, self.name, self.value, self.open_ = key, icon, name, value, open_
        rows = QVBoxLayout(self)
        rows.setContentsMargins(0, 42, 0, 8 if open_ else 0)
        rows.setSpacing(8)
        for item in flowed(items) if open_ else ():
            rows.addWidget(item)
        self.setCursor(Qt.PointingHandCursor)
        if not open_:
            self.setFixedHeight(42)                # открытому высоту задаёт содержимое: иначе в низком окне ползунки наезжали на кнопки
        self.setAccessibleName(name)

    def mousePressEvent(self, event):
        if event.position().y() < 42:
            self.toggled.emit(self.key)

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(QRectF(0, 0, self.width(), 1), QColor(T["line"]))
        art.sign(p, self.icon, QRectF(2, 13, 16, 16), T["ac"] if self.open_ else T["fg"], 2)
        text(p, QRectF(28, 0, self.width() - 100, 42), self.name, 13, T["fg"], 700, align=LEFT)
        text(p, QRectF(self.width() - 104, 0, 100, 42), self.value, 12, T["mu"], 500, align=Qt.AlignRight | Qt.AlignVCenter, elide=True)


class Words(QPlainTextEdit):
    """Текст титра: лента обновляется прямо под рукой."""

    def __init__(self, words, slot):
        super().__init__()
        self.setPlainText(words)
        self.setFixedHeight(78)
        self.setPlaceholderText("Что написать")
        base = cool().name()
        self.setStyleSheet(f"QPlainTextEdit {{ background: {base}; color: {T['fg']}; border: 1.5px solid {base}; border-radius: 8px; padding: 6px; font-size: 14px; }} QPlainTextEdit:focus {{ border-color: {T['ac']}; }}")
        self.textChanged.connect(lambda: slot(self.toPlainText()))


class Tones(QWidget):
    """Кружки цвета."""
    picked = Signal(str)

    def __init__(self, now, colours=None):
        super().__init__()
        self.now, self.colours = now.upper(), tuple(colours or titles.COLOURS)
        self.setFixedHeight(34)
        self.setCursor(Qt.PointingHandCursor)

    def cell(self, n):
        return QRectF(2 + n * 32, 3, 27, 27)

    def mousePressEvent(self, event):
        for n, tone in enumerate(self.colours):
            if self.cell(n).contains(event.position()):
                return self.picked.emit(tone)
        if self.cell(len(self.colours)).contains(event.position()):
            from PySide6.QtWidgets import QColorDialog
            found = QColorDialog.getColor(QColor(self.now), self.window(), "Цвет")
            if found.isValid():
                self.picked.emit(found.name().upper())

    def paintEvent(self, _):
        p = painter(self)
        for n, tone in enumerate((*self.colours, "+")):
            box = self.cell(n)
            on = tone.upper() == self.now
            p.setPen(QPen(QColor(T["ac"]), 2.4) if on else QPen(QColor(T["line"]), 1))
            p.setBrush(cool() if tone == "+" else QColor(tone))
            p.drawEllipse(box.adjusted(1, 1, -1, -1))
            if tone == "+":
                art.sign(p, "cut:plus", box.adjusted(7, 7, -7, -7), T["fg"], 2.2)


class Props(QWidget):
    """Правая панель: свойства выбранного клипа."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.open_, self.area, self.clip, self.floating = page, "frame", None, None, False

    def resizeEvent(self, _):
        self.place()

    def place(self):
        if self.area:
            self.area.setGeometry(16, 50, self.width() - 20, self.height() - 58)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1) if self.floating else Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), radius(24), radius(24))
        clip = self.page.project.get(self.clip)
        many = len(self.page.ribbon.group) if clip else 0
        text(p, QRectF(18, 14, self.width() - 60, 26), f"Выбрано клипов: {many}" if many > 1 else self.page.title_of(clip) or "Клип" if clip else "Ролик", 15, T["fg"], 800, True, LEFT, True)
        if clip and self.floating:
            art.sign(p, "x", QRectF(self.width() - 34, 19, 15, 15), T["mu"], 2.2)
        if clip is None:
            text(p, QRectF(18, 44, self.width() - 36, 60), "Выбери клип на ленте или титр на кадре: здесь появятся его настройки.", 12.5, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)

    def mousePressEvent(self, event):
        if self.floating and event.position().x() > self.width() - 46 and event.position().y() < 46:
            self.page.pick(None)

    def turn(self, key):
        self.open_ = "" if self.open_ == key else key
        self.build(self.clip)
        self.page.view.update()                              # контур маски появляется вместе с разделом

    def build(self, ident):
        same = ident == self.clip and self.area is not None
        at = self.area.verticalScrollBar().value() if same else 0
        self.clip = ident
        if self.area:
            self.area.hide()
            self.area.deleteLater()
            self.area = None
        clip = self.page.project.get(ident)
        self.update()
        if clip is None:
            return
        self.area = scroller(stack(*self.parts(clip), gap=0), self)
        self.area.viewport().setGraphicsEffect(Edges(self.area, 22))
        self.place()
        self.area.show()
        if same:
            stay(self.area, at)

    def fold(self, key, icon, name, value, *items):
        one = Fold(key, icon, name, value, self.open_ == key, *items)
        one.toggled.connect(self.turn)
        return one

    def slide(self, name, low, high, value, show, key, turn):
        """Ползунок правит клип сразу, в историю ложится одним шагом, когда рука остановилась."""
        return Fader(name, low, high, round(value), show, lambda v: self.page.tweak(self.clip, key, turn(v)))

    def matte_folds(self, clip, pc):
        """«Убрать фон» по цвету и маска: у видео и фото."""
        page, ident = self.page, clip.id
        part = lambda name, key: lambda v: page.set_part(ident, name, True, **{key: v / 100})
        key = [Flip("Убрать фон по цвету", bool(clip.key), lambda on: page.toggle_key(ident, on))]
        if clip.key:
            tones = Tones(clip.key["color"], matte.KEY_COLOURS)
            tones.picked.connect(lambda c: page.set_part(ident, "key", color=c))
            key += [tones, Flat("Взять цвет с кадра", "cut:pipette", page.picking == ident, lambda: page.pipette(ident), 36),
                    Fader("Сколько убирать", 0, 100, round(clip.key["amount"] * 100), pc, part("key", "amount")), Fader("Мягкость края", 0, 100, round(clip.key["soft"] * 100), pc, part("key", "soft")),
                    Flip("Гасить цветной отсвет", clip.key["spill"], lambda on: page.set_part(ident, "key", spill=on))]
        mask = [Flat(name, "cut:" + shape, clip.mask.get("shape") == shape, lambda s=shape: page.toggle_mask(ident, s), 36) for shape, name in matte.SHAPES]
        if clip.mask:
            mask += [Fader("Ширина", 2, 150, round(clip.mask["w"] * 100), pc, part("mask", "w")), Fader("Высота", 2, 150, round(clip.mask["h"] * 100), pc, part("mask", "h")),
                     Fader("Влево и вправо", 0, 100, round(clip.mask["x"] * 100), pc, part("mask", "x")), Fader("Вверх и вниз", 0, 100, round(clip.mask["y"] * 100), pc, part("mask", "y")),
                     Fader("Мягкость края", 0, 100, round(clip.mask["soft"] * 100), pc, part("mask", "soft")),
                     Flip("Вырезать внутри", clip.mask["invert"], lambda on: page.set_part(ident, "mask", invert=on))]
        return [self.fold("chroma", "cut:chroma", "Хромакей", "вкл" if clip.key else "нет", *key),
                self.fold("mask", "cut:mask", "Маска", dict(matte.SHAPES).get(clip.mask.get("shape"), "нет"), *mask)]

    def parts(self, clip):
        page, pc, out = self.page, lambda v: f"{v}%", []
        kind = sort(clip.track)
        ident = clip.id
        if len(page.ribbon.group) > 1:
            return [Heading("Настройки у каждого свои", "Щёлкни один клип, чтобы менять его"),
                    Flat("Копировать, Ctrl+C", "cut:copy", False, page.do_clip_copy, 36), Flat("Копии рядом, Ctrl+D", "cut:copy", False, page.do_copy, 36),
                    Flat("Удалить", "cut:bin", False, page.do_delete, 36)]
        if page.project.locked(clip):
            return [Heading("Дорожка заперта", "Клип не двигается и не меняется"),
                    Flat("Отпереть дорожку", "cut:lock", False, lambda: page.turn_flag(clip.track, "lock"), 36)]
        now = clip.pose(page.engine.t)                      # с ключами цифры берутся под головкой
        if clip.kind == "adjust":
            return [Heading("Корректирующий слой", "Цвет всего, что ниже"),
                    self.slide("Сила", 0, 100, now["opacity"] * 100, pc, "opacity", lambda v: v / 100),
                    self.slide("Яркость", 40, 160, clip.bright * 100, pc, "bright", lambda v: v / 100), self.slide("Контраст", 40, 160, clip.contrast * 100, pc, "contrast", lambda v: v / 100),
                    self.slide("Насыщенность", 0, 200, clip.sat * 100, pc, "sat", lambda v: v / 100), self.slide("Тепло", -100, 100, clip.warm * 100, pc, "warm", lambda v: v / 100),
                    Flat("Как снято", "cut:undo", False, lambda: page.set_mood("", ident), 36), Flat("Удалить слой", "cut:bin", False, page.do_delete, 36)]
        see = self.slide("Прозрачность", 0, 100, (1 - now["opacity"]) * 100, pc, "opacity", lambda v: 1 - v / 100) if clip.kind != "audio" else None
        if clip.kind == "text":
            look = titles.clean(clip.look)
            out.append(self.fold("words", "cut:text", "Текст", "", Words(clip.text, lambda words: page.typed(ident, words)), self.presets(clip),
                                 self.slide("Размер", 20, 300, now["scale"] * 100, pc, "scale", lambda v: v / 100), see))
            tones, plate = Tones(look["color"]), Tones(look["plate_color"])
            tones.picked.connect(lambda c: page.set_look(ident, color=c))
            plate.picked.connect(lambda c: page.set_look(ident, plate_color=c, plate=True))
            out.append(self.fold("look", "cut:fx", "Оформление", "", Heading("Цвет букв"), tones, Flip("Плашка под текстом", look["plate"], lambda on: page.set_look(ident, plate=on)), *([plate] if look["plate"] else []),
                                 Flip("Прописными", look["upper"], lambda on: page.set_look(ident, upper=on)), Fader("Обводка", 0, 100, round(look["outline"] * 100), pc, lambda v: page.set_look(ident, live=True, outline=v / 100)),
                                 Fader("Тень", 0, 100, round(look["shadow"] * 100), pc, lambda v: page.set_look(ident, live=True, shadow=v / 100))))
        elif clip.kind != "audio":
            fill = Flat("Вписать целиком" if clip.fill else "Заполнить кадр", "cut:crop", False, lambda: page.toggle(ident, "fill"), 36)
            turn = Flat("Повернуть", "cut:turn", False, lambda: page.rotate(ident), 36)
            flip = Flat("Отразить", "cut:flip", False, lambda: page.toggle(ident, "mirror"), 36)
            out.append(self.fold("frame", "cut:crop", "Кадр", pc(round(now["scale"] * 100)), self.slide("Масштаб", 10, 300, now["scale"] * 100, pc, "scale", lambda v: v / 100),
                                 self.slide("Влево и вправо", -100, 100, now["x"] * 100, pc, "x", lambda v: v / 100), self.slide("Вверх и вниз", -100, 100, now["y"] * 100, pc, "y", lambda v: v / 100), see, fill, turn, flip, *([Flip("Лёгкий предпросмотр", page.engine.proxies.enabled, page.set_proxy)] if extra.heavy(clip) else [])))
            out += self.matte_folds(clip, pc)
            if clip.kind == "video":
                steady = Flat("Дрожание убрано" if clip.steady else "Убрать дрожание", "cut:steady", clip.steady, lambda: page.steady(ident), 36)
                out.append(self.fold("steady", "cut:steady", "Стабилизация", "есть" if clip.steady else "нет", Heading("Рука дрогнула", "Выровняю в готовом ролике"), steady))
            sides = [self.slide(name, 0, 90, getattr(clip, key) * 100, pc, key, lambda v: v / 100) for name, key in (("Слева", "crop_l"), ("Сверху", "crop_t"), ("Справа", "crop_r"), ("Снизу", "crop_b"))]
            out.append(self.fold("crop", "cut:split", "Обрезка краёв", "есть" if clip.cropped else "нет", *sides, Flat("Вернуть целиком", "cut:undo", False, lambda: page.uncrop(ident), 36)))
            out.append(self.fold("tone", "sun", "Цвет", "свой" if clip.tinted else "как снято", self.slide("Яркость", 40, 160, clip.bright * 100, pc, "bright", lambda v: v / 100), self.slide("Контраст", 40, 160, clip.contrast * 100, pc, "contrast", lambda v: v / 100),
                                 self.slide("Насыщенность", 0, 200, clip.sat * 100, pc, "sat", lambda v: v / 100), self.slide("Теплота", -100, 100, clip.warm * 100, lambda v: f"{v:+d}" if v else "0", "warm", lambda v: v / 100),
                                 Flat("Студия", "sun", False, lambda: page.open_studio(ident), 36),
                                 Flat("Как снято", "cut:undo", False, lambda: page.set_mood("", ident), 36)))
        if clip.kind in ("video", "image"):
            out += self.style_folds(clip)
        if clip.kind != "audio":
            here = clip.key_near(page.engine.t, page.project.fps) is not None
            moves = [Flat("Убрать ключ здесь, D" if here else "Поставить ключ здесь, D", "cut:key", False, page.do_key, 36)]
            if clip.keys:
                moves += [Flat("Предыдущий ключ", "cut:prev", False, lambda: page.key_jump(-1), 36), Flat("Следующий ключ", "cut:nxt", False, lambda: page.key_jump(1), 36),
                          Flat("Убрать все ключи", "cut:bin", False, page.key_clear, 36)]
            out.append(self.fold("keys", "cut:key", "Ключевые кадры", str(len(clip.keys)) if clip.keys else "нет",
                                 Heading("Движение и проявление", "Ключ, потом сдвинь головку и измени"), *moves))
        if not clip.still:
            speeds = Speeds(clip.speed)
            speeds.picked.connect(lambda s: page.set_speed(ident, s))
            back = Flat("Обычный ход" if clip.rev else "Задом наперёд", "cut:rewind", bool(clip.rev), lambda: page.reverse(ident), 36)
            out.append(self.fold("speed", "clock", "Скорость", f"×{clip.speed:g}" + (" · реверс" if clip.rev else ""), speeds, back))
        if clip.sound or clip.kind == "audio":
            keyed = clip.vkey_near(page.engine.t, page.project.fps) is not None
            items = [self.slide("Громкость", 0, 200, clip.level(page.engine.t) * 100, pc, "volume", lambda v: v / 100),
                     Flat("Убрать ключ громкости" if keyed else "Ключ громкости здесь", "cut:key", keyed, page.volume_key, 36),
                     *([Flat("Ровная громкость", "cut:bin", False, page.volume_clear, 36)] if clip.vkeys else []),
                     self.slide("Нарастает", 0, 50, clip.fade_in * 10, lambda v: f"{v / 10:.1f} с".replace(".", ","), "fade_in", lambda v: v / 10),
                     self.slide("Затихает", 0, 50, clip.fade_out * 10, lambda v: f"{v / 10:.1f} с".replace(".", ","), "fade_out", lambda v: v / 10)]
            items.append(self.slide("Убрать шум в готовом ролике", 0, 100, clip.denoise * 100, lambda v: f"{v}%" if v else "выкл", "denoise", lambda v: v / 100))
            if clip.kind == "video":
                items.append(Flat("Отделить звук", "cut:split", False, lambda: page.detach(ident), 36))
            out.append(self.fold("sound", "vol", "Звук", f"ключей: {len(clip.vkeys)}" if clip.vkeys else pc(round(clip.volume * 100)), *items))
        if clip.kind != "audio" and kind != "main" or clip.kind != "audio" and not clip.join:
            names = dict((k, (a, b)) for k, a, b in anim.KINDS)
            for side, icon, title, now in (("in", "cut:up", "Появление", clip.anim_in), ("out", "cut:down", "Исчезание", clip.anim_out)):
                rows = [{"key": "", "name": "Нет", "on": not now, "draw": lambda p, box, t: scenery(p, box)}] + [
                    {"key": k, "name": (a, b)[side == "out"], "on": k == now, "draw": lambda p, box, t, k=k, side=side: moving(p, box, k, t, side)} for k, a, b in anim.KINDS]
                grid = Grid(self, rows, 66, 78, True)
                grid.picked.connect(lambda row, side=side: page.set_anim(ident, side, row["key"]))
                long = clip.anim_in_dur if side == "in" else clip.anim_out_dur
                out.append(self.fold("anim_" + side, icon, title, names[now][side == "out"] if now else "нет", grid, *([self.slide("Длина", 1, 30, long * 10, lambda v: f"{v / 10:.1f} с".replace(".", ","), f"anim_{side}_dur", lambda v: v / 10)] if now else [])))
        return out

    def style_folds(self, clip):
        """Движение в кадре, эффект картинки и раскладка для разделённого экрана."""
        page, ident, out = self.page, clip.id, []
        for part, icon, title, table, draw in (("motion", "cut:nxt", "Движение", motion.MOVES, drifting), ("fx", "cut:fx", "Эффект", motion.EFFECTS, dressed)):
            now = getattr(clip, part)
            rows = [{"key": k, "name": name, "on": k == now, "draw": lambda p, box, t, k=k, draw=draw: draw(p, box, k, t)} for k, name in table]
            grid = Grid(self, rows, 66, 78, True)
            grid.picked.connect(lambda row, part=part: page.set_look_of(ident, part, row["key"]))
            out.append(self.fold(part, icon, title, dict(table)[now] if now else "нет", grid))
        now = next((row for row in motion.LAYOUTS if (clip.scale, clip.x, clip.y, (clip.crop_l, clip.crop_t, clip.crop_r, clip.crop_b)) == (row[2], row[3], row[4], row[5])), None)
        rows = [{"key": row[0], "name": row[1].replace(" половина", ""), "on": now is row, "draw": lambda p, box, t, row=row: placed(p, box, row)} for row in motion.LAYOUTS]
        grid = Grid(self, rows, 66, 78, True)
        grid.picked.connect(lambda row: page.set_layout(ident, row["key"]))
        out.append(self.fold("layout", "cut:split", "Раскладка", now[1] if now else "своя", Heading("Разделённый экран", "Второе видео положи дорожкой выше"), grid))
        return out

    def presets(self, clip):
        grid = Grid(self, [{"key": key, "name": name, "on": clip.look.get("preset") == key, "draw": lambda p, box, t, key=key, name=name: sample(p, box, name, key, t)} for key, name, _, _ in titles.PRESETS], 62, 84, True)
        grid.picked.connect(lambda row: self.page.set_preset(clip.id, row["key"]))
        return grid


def moving(p, box, key, t, side):
    p.fillRect(box, QColor("#1B1917"))
    v = .62 if t is None else min(1.0, (t % 1.4) / .8)
    v = v if side == "in" else 1 - v if t is not None else .62
    anim.draw(p, box, box, scene_image(box, side == "out"), key, v)


def drifting(p, box, key, t):
    p.save()
    u = .5 if t is None else (t % 2.4) / 2.4
    where = motion.move(p, box, key, u, .3 if t is None else t)
    p.drawImage(where, scene_image(box, True))
    p.restore()


def dressed(p, box, key, t):
    p.drawImage(box, motion.dress(scene_image(box, True), key, .4 if t is None else t))


def placed(p, box, row):
    p.fillRect(box, QColor("#0E0E0F"))
    _, _, scale, x, y, (left, top, right, bottom) = row
    w, h = box.width() * scale * (1 - left - right), box.height() * scale * (1 - top - bottom)
    spot = QRectF(box.center().x() + x * box.width() - w / 2, box.center().y() + y * box.height() - h / 2, w, h)
    p.drawImage(spot, scene_image(box, True))


class Speeds(QWidget):
    """Скорость кнопками."""
    picked = Signal(float)

    def __init__(self, now):
        super().__init__()
        self.now, self.hot = now, None
        self.setMouseTracking(True)
        self.setFixedHeight(76)

    def cell(self, n):
        w = (self.width() - 18) / 4
        return QRectF(n % 4 * (w + 6), n // 4 * 38, w, 32)

    def mouseMoveEvent(self, event):
        self.hot = next((n for n in range(len(SPEEDS)) if self.cell(n).contains(event.position())), None)
        self.setCursor(Qt.PointingHandCursor if self.hot is not None else Qt.ArrowCursor)
        self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        n = next((n for n in range(len(SPEEDS)) if self.cell(n).contains(event.position())), None)
        if n is not None:
            self.picked.emit(SPEEDS[n])

    def paintEvent(self, _):
        p = painter(self)
        for n, speed in enumerate(SPEEDS):
            on, box = speed == self.now, self.cell(n)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .07 if self.hot == n else 0))
            p.drawRoundedRect(box, radius(14), radius(14))
            text(p, box, f"×{speed:g}".replace(".", ","), 12, T["on"] if on else T["fg"], 700)


strict(Tabs, Grid, Script, Heading, Shelf, Fold, Tones, Props, Speeds)
strict(Words)
