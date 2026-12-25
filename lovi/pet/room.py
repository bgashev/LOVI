"""Вкладка «Персонаж»: слева выбранный крупно и его занятия, справа все десять, сверху стиль и характер."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace, voiceparts
from ..hotkey import art
from ..hotkey.board import blend
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from . import body, looks, roam, signs  # noqa: F401  signs раздаёт значки

LEFT = Qt.AlignLeft | Qt.AlignVCenter
MOODS = (("lazy", "Ленивый"), ("usual", "Обычный"), ("quick", "Шустрый"))
GAP, TOP = 10, 52
SHOW = ("walk", "sit", "own0", "dance", "own1", "ball", "own2", "own3", "sleep", "own4")       # чем занят крупный, пока ничего не выбрали


class Room(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.desk = page, page.desk
        self.hot, self.act, self.clock, self.still, self.boxes = "", -1, 0.0, {}, {}
        # значками, со словом рядом: вкладки, стиль и характер стоят на одной строке
        self.styles = voiceparts.Marked([(k, "", "look:" + k) for k, _ in looks.LOOKS], self.kept["look"], 42)
        self.moods = voiceparts.Marked([(k, "", "mood:" + k) for k, _ in MOODS], self.kept["mood"], 42)
        for item, names in ((self.styles, looks.LOOKS), (self.moods, MOODS)):
            for part, (_, words) in zip(item.buttons, names):
                part.setToolTip(words)
                part.setAccessibleName(words)
        for item, name in ((self.styles, "look"), (self.moods, "mood")):
            item.setParent(self)
            item.changed.connect(lambda key, name=name: self.desk.pet_set(**{name: key}))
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
    def resizeEvent(self, _):
        self.styles.move(round(QFontMetricsF(face(13, 600)).horizontalAdvance("Отрисовка")) + 14, 0)
        self.moods.move(self.width() - self.moods.width(), 0)
        self.still.clear()
        self.measure()

    def measure(self):
        """Места всего, что рисуем: {ключ: прямоугольник}."""
        w, h = self.width(), self.height()
        wide = min(316.0, w * .32)
        hero = QRectF(0, TOP, wide, h - TOP)
        rows = self.chips(wide - 20)
        low = len(rows) * 36 + 74
        self.boxes = {"hero": hero, "stage": QRectF(8, TOP + 8, wide - 16, max(120, hero.height() - 16 - low))}
        y = self.boxes["stage"].bottom() + 70
        for row in rows:
            x = 10.0
            for n, wide_ in row:
                self.boxes[f"act{n}"] = QRectF(x, y, wide_, 30)
                x += wide_ + 6
            y += 36
        left = wide + 14
        cw, ch = (w - left - 4 * GAP) / 5, (h - TOP - GAP) / 2
        for n in range(len(body.HEROES)):
            self.boxes[f"who{n}"] = QRectF(left + n % 5 * (cw + GAP), TOP + n // 5 * (ch + GAP), cw, ch)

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
        for item, name in ((self.styles, "look"), (self.moods, "mood")):
            if item.key() != self.kept[name]:                        # select сам шлёт changed
                item.select(self.kept[name])
        self.measure()
        self.update()

    def live(self):
        if not self.isVisible() or self.window().isMinimized() or reduced_motion():
            return
        self.clock += self.timer.interval() / 1000
        self.update(self.boxes["stage"].toAlignedRect())
        for name in {self.hot, f"who{self.who}"}:
            if name.startswith("who"):
                self.update(self.boxes[name].toAlignedRect())

    # --- мышь ---
    def where(self, at):
        return next((k for k, b in self.boxes.items() if k[:3] in ("act", "who") and b.contains(at)), "")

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
        elif key.startswith("who"):
            self.act = -1
            self.desk.pet_set(who=body.HEROES[int(key[3:])].key, on=True)
        self.update()

    # --- рисунок ---
    def someone(self, p, box, n, st, t, k):
        """Персонаж в рамке: ноги чуть ниже середины."""
        o = body.Hero(st=st, t=1.0, sq=1.0, dir=1, ph=t * 8, blink=-1 if math.sin(t * 1.3 + n) > .985 else 1, vx=0, look=True, gz=(math.sin(t + n) * 2, -.4), flip=0.0, par=0.0, x=0, y=0)
        p.save()
        path = QPainterPath()
        path.addRoundedRect(box, 18, 18)
        p.setClipPath(path, Qt.IntersectClip)
        p.translate(box.center().x(), box.top() + box.height() * .5 + 24 * k)
        p.scale(k, k)
        looks.draw(p, n, o, t, self.kept["look"], k * self.devicePixelRatioF())
        p.restore()

    def quiet(self, n, size, k):
        """Неподвижный портрет: рисуем один раз и держим."""
        key = n, self.kept["look"], round(size.width()), round(size.height())
        if key not in self.still:
            d = self.devicePixelRatioF()
            image = QImage(round(size.width() * d), round(size.height() * d), QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(d)
            image.fill(0)
            p = painter(image)
            self.someone(p, QRectF(0, 0, size.width(), size.height()), n, "sit", 2.0, k)
            p.end()
            self.still[key] = image
        return self.still[key]

    def paintEvent(self, event):
        from ..widget.page import scene
        p, seen = painter(self), QRectF(event.rect())
        if seen.top() < TOP:
            text(p, QRectF(2, 0, 120, 38), "Отрисовка", 13, T["mu"], 600, align=LEFT)
            text(p, QRectF(self.moods.x() - 132, 0, 120, 38), "Характер", 13, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        hero, stage, now = self.boxes["hero"], self.boxes["stage"], body.HEROES[self.who]
        paper = self.page.clear_paper()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(hero, 26, 26)
        scene(p, stage, paper)
        st = f"own{self.act}" if self.act >= 0 else SHOW[int(self.clock / 3) % len(SHOW)]
        self.someone(p, stage, self.who, st, self.clock, min(2.5, stage.height() / 112, stage.width() / 118))
        if not stage.contains(seen):
            text(p, QRectF(20, stage.bottom() + 12, hero.width() - 40, 28), now.name, 21, T["fg"], 800, True, LEFT)
            text(p, QRectF(20, stage.bottom() + 39, hero.width() - 40, 20), now.note, 13, T["mu"], 500, align=LEFT)
            for n, words in enumerate(now.acts):
                self.chip(p, self.boxes[f"act{n}"], f"act:{now.key}{n}", words, n == self.act, self.hot == f"act{n}")
        for n, one in enumerate(body.HEROES):
            box = self.boxes[f"who{n}"]
            if box.intersects(seen):
                self.card(p, box, n, one, paper)

    def chip(self, p, box, sign, words, on, hot):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]) if on else blend(cool(), T["fg"], .08 if hot else 0))
        p.drawRoundedRect(box, 15, 15)
        ink = "#FFFFFF" if on else T["fg"]
        art.sign(p, sign, QRectF(box.left() + 11, box.center().y() - 8, 16, 16), ink, 2)
        text(p, box.adjusted(33, 0, -8, 0), words, 12, ink, 600, align=LEFT, elide=True)

    def card(self, p, box, n, one, paper):
        from ..widget.page import scene
        on, hot = n == self.who, self.hot == f"who{n}"
        p.setBrush(blend(T["card"], T["fg"], .03 if hot else 0))
        p.setPen(QPen(QColor(T["ac"]), 2) if on else Qt.NoPen)
        p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 24, 24)
        pane = QRectF(box.left() + 7, box.top() + 7, box.width() - 14, box.height() - 62)
        scene(p, pane, paper, 18)
        k = min(1.5, pane.height() / 96, pane.width() / 84)
        if on or hot:
            self.someone(p, pane, n, "walk" if hot and not on else "sit", self.clock, k)
        else:
            p.drawImage(pane.topLeft(), self.quiet(n, pane, k))
        text(p, QRectF(box.left(), box.bottom() - 50, box.width(), 20), one.name, 14, T["fg"], 700)
        text(p, QRectF(box.left() + 3, box.bottom() - 30, box.width() - 6, 17), one.note, 11.5 if box.width() > 130 else 10.5, T["mu"], 500, elide=True)
