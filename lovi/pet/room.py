"""Вкладка «Персонаж»: слева выбранный крупно и его занятия, справа все остальные и «Свой», сверху стиль и характер."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import haze, pace, voiceparts
from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import scroller
from ..llm.edges import Edges
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from ..widget import folds
from ..widget.create import HIGH as MAKE_HIGH, WIDE as MAKE_WIDE, Sketch
from . import faces, body, looks, own, roam, signs  # noqa: F401  signs раздаёт значки
from .facepick import FacePick, eyes_at

LEFT = Qt.AlignLeft | Qt.AlignVCenter
SIZES = (("usual", "Обычный"), ("big", "Побольше"), ("huge", "Крупный"))
MOODS = (("lazy", "Ленивый"), ("usual", "Обычный"), ("quick", "Шустрый"))
GAP, TOP = 10, 52
SHOW = ("walk", "sit", "own0", "dance", "own1", "ball", "own2", "own3", "sleep", "own4")       # чем занят крупный, пока ничего не выбрали


def someone(p, box, n, st, t, k, look, ratio, feet=None):
    """Персонаж в рамке: ноги чуть ниже середины."""
    o = body.Hero(st=st, t=1.0, sq=1.0, dir=1, ph=t * 8, blink=-1 if math.sin(t * 1.3 + n) > .985 else 1, vx=0, look=True, gz=(math.sin(t + n) * 2, -.4), flip=0.0, par=0.0, x=0, y=0)
    p.save()
    path = QPainterPath()
    path.addRoundedRect(box, 18, 18)
    p.setClipPath(path, Qt.IntersectClip)
    p.translate(box.center().x(), box.top() + box.height() * .5 + 24 * k if feet is None else feet)
    p.scale(k, k)
    looks.draw(p, n, o, t, look, k * ratio)
    p.restore()


class Cast(QWidget):
    """Все персонажи карточками. Первая карточка — «Создать»."""
    HIGH = 178

    def __init__(self, room):
        super().__init__(room)
        self.room, self.hot, self.still = room, None, {}
        self.over = ""                       # над какой кнопкой «Скрыть/Показать» мышь
        self.sketch = Sketch(self, lambda: self.cell(0), lambda: bool(self.hot) and self.hot[0] < 0)       # плашка «Создать» живёт сама
        self.setMouseTracking(True)
        self.setAccessibleName("Персонажи")

    def showEvent(self, _):
        self.sketch.run(True)

    def hideEvent(self, _):
        self.sketch.run(False)

    def shown(self, group):
        return folds.shown(self.room.desk.state, "pet", group)

    def order(self):
        """Что в клетках: -1 — «Создать», дальше номера: сначала свои, потом встроенные; скрытый раздел не даётся."""
        own_ = range(body.READY, len(body.HEROES)) if self.shown("mine") else ()
        return [-1, *own_, *(range(body.READY) if self.shown("built") else ())]

    def first(self):
        """Сколько клеток в первом разделе."""
        return 1 + (len(body.HEROES) - body.READY if self.shown("mine") else 0)

    def counts(self):
        return {"mine": len(body.HEROES) - body.READY, "built": body.READY}

    def under(self):
        """Высота первого раздела под заголовком: плашка «Создать» и ряды своих."""
        return MAKE_HIGH + GAP + -(-(self.first() - 1) // self.columns()) * (self.HIGH + GAP)

    def head(self, group):
        y = 0.0 if group == "mine" else folds.HEAD + self.under()
        return QRectF(0, y, self.width(), folds.HEAD)

    def fold_at(self, at):
        return next((g for g, many in self.counts().items() if many and folds.button(self.head(g), self.shown(g)).contains(at)), "")

    def fold(self, group, on):
        folds.set_shown(self.room.desk.state, "pet", group, on)
        self.hot = None
        self.fit()

    def columns(self):
        return max(3, min(6, self.width() // 150))

    def cell(self, n):
        if n == 0:
            return QRectF(0, folds.HEAD, min(MAKE_WIDE, self.width()), MAKE_HIGH)
        c, first, top = self.columns(), self.first(), folds.HEAD + MAKE_HIGH + GAP
        w = (self.width() - (c - 1) * GAP) / c
        if n >= first:
            top, n = 2 * folds.HEAD + self.under(), n - first
        else:
            n -= 1
        return QRectF(n % c * (w + GAP), top + n // c * (self.HIGH + GAP), w, self.HIGH)

    def fit(self):
        c, built = self.columns(), body.READY if self.shown("built") else 0
        self.setFixedHeight(2 * folds.HEAD + self.under() + -(-built // c) * (self.HIGH + GAP) + 4)
        self.update()

    def resizeEvent(self, _):
        self.still.clear()
        self.fit()

    def tools(self, box):
        """Правка и корзинка у своего."""
        return {"edit": QRectF(box.right() - 72, box.top() + 13, 26, 26), "gone": QRectF(box.right() - 41, box.top() + 13, 26, 26)}

    def hit(self, at):
        for place, n in enumerate(self.order()):
            box = self.cell(place)
            if box.contains(at):
                return n, next((k for k, b in self.tools(box).items() if n >= body.READY and b.contains(at)), "")
        return None

    def mouseMoveEvent(self, event):
        over = self.fold_at(event.position())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over else Qt.ArrowCursor)
            self.update()
        hot = self.hit(event.position())
        if hot != self.hot:
            self.hot = hot
            self.sketch.wake()
            self.setCursor(Qt.PointingHandCursor if hot or self.over else Qt.ArrowCursor)
            self.setToolTip("Опиши словами, ИИ нарисует" if hot and hot[0] < 0 else {"edit": "Изменить", "gone": "Удалить"}.get(hot[1], "") if hot else "")
            self.update()

    def leaveEvent(self, _):
        self.hot, self.over = None, ""
        self.update()

    def mousePressEvent(self, event):
        group = self.fold_at(event.position())
        if group and event.button() == Qt.LeftButton:
            return self.fold(group, not self.shown(group))
        found = self.hit(event.position())
        if not found or event.button() != Qt.LeftButton:
            return
        n, key = found
        if n < 0:
            return self.room.create()
        if key:
            return (self.room.change if key == "edit" else self.room.forget)(body.HEROES[n].key)
        self.room.act = -1
        self.room.desk.pet_set(who=body.HEROES[n].key, on=True)

    def live(self):
        names = {self.room.who, self.hot[0] if self.hot and self.hot[0] >= 0 else None}
        for place, n in enumerate(self.order()):
            if n in names:
                self.update(self.cell(place).toAlignedRect())

    def quiet(self, n, size, k):
        """Неподвижный портрет: рисуем один раз и держим."""
        key = body.HEROES[n].key, self.room.kept["look"], self.room.kept["face"], round(size.width()), round(size.height())
        if key not in self.still:
            d = self.devicePixelRatioF()
            image = QImage(round(size.width() * d), round(size.height() * d), QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(d)
            image.fill(0)
            p = painter(image)
            someone(p, QRectF(0, 0, size.width(), size.height()), n, "sit", 2.0, k, self.room.kept["look"], d)
            p.end()
            self.still[key] = image
        return self.still[key]

    def paintEvent(self, event):
        p, seen, paper = painter(self), QRectF(event.rect()), self.room.page.clear_paper()
        for group, many in self.counts().items():
            row = self.head(group)
            if row.intersects(seen):
                folds.paint(p, row, group, many, self.shown(group), float(self.over == group))
        for place, n in enumerate(self.order()):
            box = self.cell(place)
            if box.intersects(seen):
                self.sketch.paint(p, box, "pet") if n < 0 else self.card(p, box, n, body.HEROES[n], paper)

    def card(self, p, box, n, one, paper):
        from ..widget.page import scene
        look, ratio = self.room.kept["look"], self.devicePixelRatioF()
        on, hot = n == self.room.who, bool(self.hot and self.hot[0] == n)
        p.setBrush(blend(T["card"], T["fg"], .03 if hot else 0))
        p.setPen(QPen(QColor(T["ac"]), 2) if on else Qt.NoPen)
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 24, 24)
        pane = QRectF(box.left() + 7, box.top() + 7, box.width() - 14, box.height() - 62)
        scene(p, pane, paper, 18)
        k = min(1.5, pane.height() / 96, pane.width() / 84)
        if on or hot:
            someone(p, pane, n, "walk" if hot and not on else "sit", self.room.clock, k, look, ratio)
        else:
            p.drawImage(pane.topLeft(), self.quiet(n, pane, k))
        if hot and n >= body.READY:
            for key, spot in self.tools(box).items():
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(20, 18, 17, 235 if self.hot[1] == key else 170))
                p.drawEllipse(spot)
                art.sign(p, "edit" if key == "edit" else "bin", spot.adjusted(6.5, 6.5, -6.5, -6.5), "#FFFFFF")
        text(p, QRectF(box.left() + 4, box.bottom() - 50, box.width() - 8, 20), one.name, 14, T["fg"], 700, elide=True)
        text(p, QRectF(box.left() + 3, box.bottom() - 30, box.width() - 6, 17), one.note, 11.5 if box.width() > 130 else 10.5, T["mu"], 500, elide=True)


class Room(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.desk = page, page.desk
        self.hot, self.act, self.clock, self.boxes, self.forge, self.named = "", -1, 0.0, {}, None, True
        self.free = False
        # значками, со словом рядом: вкладки, стиль и активность стоят на одной строке
        self.styles = voiceparts.Marked([(k, "", "look:" + k) for k, _ in looks.LOOKS], self.kept["look"], 36)
        self.moods = voiceparts.Marked([(k, "", "mood:" + k) for k, _ in MOODS], self.kept["mood"], 42)
        self.sizes = voiceparts.Marked([(k, "", "size:" + k) for k, _ in SIZES], self.kept["size"], 34)
        self.faces = FacePick(self, self.kept["face"], self.try_face, self.face_spot)
        self.faces.slid.connect(lambda: self.update(self.boxes["stage"].toAlignedRect()))
        self.bars = (self.styles, "look"), (self.sizes, "size"), (self.moods, "mood"), (self.faces, "face")
        for item, names in ((self.styles, looks.LOOKS), (self.sizes, SIZES), (self.moods, MOODS)):
            for part, (_, words) in zip(item.buttons, names):
                part.setToolTip(words)
                part.setAccessibleName(words)
        for item, name in self.bars:
            item.setParent(self)
            item.changed.connect(lambda key, name=name: self.desk.pet_set(**{name: key}))
        self.cast = Cast(self)
        self.area = scroller(self.cast, self)
        self.area.viewport().setGraphicsEffect(Edges(self.area, 34))
        self.setMouseTracking(True)
        self.setAccessibleName("Персонаж для рабочего стола")
        self.timer = QTimer(self)
        pace.tune(self.timer)
        self.timer.timeout.connect(self.live)

    @property
    def kept(self):
        return self.desk.state["pet"]

    @property
    def who(self):
        return roam.index(self.kept["who"])

    # --- разметка ---
    def try_face(self, p, ratio):
        """Тот, кто выбран, стоя и без взгляда по сторонам: по нему видно, какое лицо ему идёт."""
        o = body.Hero(st="sit", t=1.0, sq=1.0, dir=1, ph=0.0, blink=1, vx=0, look=False, gz=(0, 0), flip=0.0, par=0.0, x=0, y=0)
        looks.draw(p, self.who, o, .5, "flat", ratio)

    def face_spot(self):
        return eyes_at(body.HEROES[self.who])

    def resizeEvent(self, _):
        word = round(QFontMetricsF(face(13, 600)).horizontalAdvance("Отрисовка")) + 14
        self.named = self.width() / 2 - 135 > word + self.styles.width()       # посередине вкладки: в узком окне остаются одни значки
        self.styles.move(word if self.named else 0, 0)
        self.moods.move(self.width() - self.moods.width(), 0)
        self.measure()

    def measure(self):
        """Места всего, что рисуем: {ключ: прямоугольник}."""
        w, h = self.width(), self.height()
        wide = min(316.0, w * .32)
        hero = QRectF(0, TOP, wide, h - TOP)
        rows = self.chips(wide - 20)
        low = len(rows) * 36 + 74
        self.boxes = {"hero": hero, "stage": QRectF(8, TOP + 8, wide - 16, max(120, hero.height() - 16 - low))}
        stage = self.boxes["stage"]
        self.sizes.move(round(stage.center().x() - self.sizes.width() / 2), round(stage.bottom()) - 48)        # прямо под тем, кто растёт
        data, away = body.HEROES[self.who].data, self.forge is not None and self.forge.isVisible()
        self.free = bool((data or {}).get("free"))                  # нарисован ИИ как есть: менять стиль и лицо нечего
        top = round(stage.top()) + 12                               # над головой — лицо
        self.styles.setVisible(not (self.free or away))
        self.faces.setVisible(not (self.free or away))
        self.faces.place(stage.center().x(), top)
        y = stage.bottom() + 70
        for row in rows:
            x = 10.0
            for n, wide_ in row:
                self.boxes[f"act{n}"] = QRectF(x, y, wide_, 30)
                x += wide_ + 6
            y += 36
        left = round(wide + 14)
        self.area.setGeometry(left, TOP, w - left, h - TOP)
        self.cast.setFixedWidth(w - left - 12)                       # место под ползунок, чтобы карточки к нему не липли
        self.cast.fit()
        if self.forge is not None:
            self.forge.setGeometry(self.rect())

    # --- свой персонаж ---
    def workshop(self):
        if self.forge is None:
            from .forge import Forge
            self.forge = Forge(self)
            self.forge.done.connect(self.arrived)
            self.forge.left_.connect(self.leave)
        self.forge.look = self.kept["look"]
        self.forge.setGeometry(self.rect())
        return self.forge

    def swap(self, on):
        """Мастерская вместо списка и обратно: снимок старого тает поверх нового."""
        voiceparts.melt(self, 0)
        for item in (self.styles, self.sizes, self.moods, self.faces, self.area):
            item.setVisible(not on)
        self.forge.setVisible(on)
        arrange = getattr(self.page, "arrange", None)
        if arrange:
            arrange()                                   # на чистом экране создания вкладки и нижняя строка спрятаны
        self.page.tabs.raise_()
        self.update()

    def solo(self):
        """Идёт создание героя с чистого листа: лишнее на странице прячется."""
        return self.forge is not None and not self.forge.isHidden() and self.forge.solo()

    def create(self):
        self.workshop().clean()
        self.swap(True)
        self.forge.idea.setFocus()

    def change(self, key):
        self.workshop().clean()
        self.swap(True)
        self.forge.change(key)

    def leave(self):
        self.swap(False)

    def arrived(self, key):
        """Готов: выходит на стол, карточка уже выбрана."""
        self.swap(False)
        folds.set_shown(self.desk.state, "pet", "mine", True)
        self.cast.still.clear()
        self.cast.fit()
        self.act = -1
        self.desk.pet_set(who=key, on=True)
        self.area.verticalScrollBar().setValue(0)

    def forget(self, key):
        from ..llm.sure import Ask
        one = next(h for h in own.mine() if h.key == key)
        Ask(self.window(), f"Удалить «{one.name}»?", ["Вместе с его рисунком и занятиями, вернуть не получится"], on_yes=lambda: self.gone(key))

    def gone(self, key):
        place = next((k for k, n in enumerate(self.cast.order()) if n >= 0 and body.HEROES[n].key == key), None)
        if place is None:
            return self.drop(key)
        haze.remove(self.cast, self.cast.cell(place), lambda: self.drop(key), rows=False, gap=GAP)

    def drop(self, key):
        was = self.kept["who"]
        own.drop(key)
        self.cast.still.clear()
        self.cast.fit()
        self.act = -1
        self.desk.pet_set(who=body.HEROES[0].key if was == key else was)

    def chips(self, room):
        """Занятия по строкам: [[(номер, ширина)]]."""
        metrics, rows, x = QFontMetricsF(face(12, 600)), [[]], 0.0
        for n, words in enumerate(body.HEROES[self.who].acts):
            wide = min(room, metrics.horizontalAdvance(words) + 44)
            if x and x + wide > room:
                rows.append([])
                x = 0.0
            rows[-1].append((n, wide))
            x += wide + 6
        return rows

    # --- жизнь ---
    def showEvent(self, _):
        self.sync()
        self.timer.start()

    def hideEvent(self, _):
        self.timer.stop()

    def sync(self):
        for item, name in self.bars:
            if item.key() != self.kept[name]:                        # select сам шлёт changed
                item.select(self.kept[name])
        self.measure()
        self.cast.update()
        self.update()

    def live(self):
        if not self.isVisible() or self.window().isMinimized() or reduced_motion() or self.forge is not None and self.forge.isVisible():
            return
        self.clock += self.timer.interval() / 1000
        self.update(self.boxes["stage"].toAlignedRect())
        self.cast.live()

    # --- мышь ---
    def where(self, at):
        return next((k for k, b in self.boxes.items() if k[:3] == "act" and b.contains(at)), "")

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
        key = self.where(event.position()) if event.button() == Qt.LeftButton else ""
        if key.startswith("act"):
            n = int(key[3:])
            self.act, self.clock = -1 if self.act == n else n, 0.0
        self.update()

    # --- рисунок ---
    def paintEvent(self, event):
        from ..widget.page import scene
        if self.forge is not None and self.forge.isVisible():
            return
        p, seen = painter(self), QRectF(event.rect())
        if seen.top() < TOP and self.named and not self.free:
            text(p, QRectF(2, 0, 120, 38), "Отрисовка", 13, T["mu"], 600, align=LEFT)
            text(p, QRectF(self.moods.x() - 132, 0, 120, 38), "Активность", 13, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        hero, stage, now = self.boxes["hero"], self.boxes["stage"], body.HEROES[self.who]
        paper = self.page.clear_paper()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(hero, 26, 26)
        scene(p, stage, paper)
        st = f"own{self.act}" if self.act >= 0 else SHOW[int(self.clock / 3) % len(SHOW)]
        k = min(2.5, stage.height() / 124, stage.width() / 118) * (.68 + .32 * (looks.SIZES[self.kept["size"]] - 1) / .3)
        feet = stage.top() + stage.height() * .5 + 24 * k
        if self.faces.slide:                                         # выбирают лицо: сидит смирно под плитками, над размерами
            st = "sit"
            feet, k = self.faces.stand(feet, k, self.sizes.y() - 6)
        someone(p, stage, self.who, st, self.clock, k, self.kept["look"], self.devicePixelRatioF(), feet)
        if not stage.contains(seen):
            text(p, QRectF(20, stage.bottom() + 12, hero.width() - 40, 28), now.name, 21, T["fg"], 800, True, LEFT)
            text(p, QRectF(20, stage.bottom() + 39, hero.width() - 40, 20), now.note, 13, T["mu"], 500, align=LEFT)
            for n, words in enumerate(now.acts):
                self.chip(p, self.boxes[f"act{n}"], f"act:{now.key}{n}", words, n == self.act, self.hot == f"act{n}")

    def chip(self, p, box, sign, words, on, hot):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .08 if hot else 0))
        p.drawRoundedRect(box, 15, 15)
        ink = T["on"] if on else T["fg"]
        art.sign(p, sign, QRectF(box.left() + 11, box.center().y() - 8, 16, 16), ink, 2)
        text(p, box.adjusted(33, 0, -8, 0), words, 12, ink, 600, align=LEFT, elide=True)
