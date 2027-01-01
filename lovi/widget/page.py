"""Widget: галерея готовых виджетов и мастерская своих."""
import base64
import math
import time
import uuid

from PySide6.QtCore import QBuffer, QByteArray, QEasingCurve, QIODevice, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPixmap, QPainter, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QWidget

from .. import alone, pageturn, voiceparts
from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat, Flip, scroller
from ..pace import tune
from ..studio import TOP, FullPage, menu, text
from ..toolparts import painter
from ..voiceparts import cool, header, place_header
from ..widgets import T, animate, reduced_motion
from . import ask, shelf
from ..pet import signs  # noqa: F401  значки вкладок и стилей
from .desk import plate, shared
from . import folds
from .create import HIGH as MAKE_HIGH, WIDE as MAKE_WIDE, Sketch
from .kinds import KINDS, Look
from .shop import Shop, scene
from .styles import inks

SIDE, GAP = 22, 14


class Gallery(QWidget):
    """Карточки: живой пример в выбранном виде, название, размеры и «поставить»."""
    put = Signal(str, str)
    put_mine = Signal(str)
    forget = Signal(str)
    create = Signal()
    HIGH, STAGE = 262, 196

    def __init__(self, page):
        super().__init__(page)
        self.page, self.hot, self.pick, self.demos = page, None, {}, {k: kind(page.box.host, {}, True) for k, kind in KINDS.items()}
        self.shots, self.flash = {}, {}
        self.warm, self.phases = {}, {}      # насколько отозвались карточка (n) и кнопка (n, имя), 0…1; {n: ход рисунка, с}
        self.frozen, self.until, self.beat = None, 0.0, 0.0
        self.hole = None                     # (место удалённой карточки, 0…1): соседи съезжаются к нему
        self.over = ""                       # над какой кнопкой «Скрыть/Показать» мышь
        self.alive = QTimer(self)            # карточка под мышью живёт, остальные стоят
        tune(self.alive)
        self.alive.timeout.connect(self.live)
        self.sketch = Sketch(self, lambda: self.cell(0), lambda: bool(self.hot) and self.hot[0] == 0)      # плашка «Создать» живёт сама
        self.setMouseTracking(True)
        self.setAccessibleName("Галерея виджетов")

    def showEvent(self, _):
        self.sketch.run(True)

    def hideEvent(self, _):
        self.sketch.run(False)

    def shown(self, group):
        return folds.shown(self.page.desk.state, "wid", group)

    def items(self):
        """«Мои» (с плашкой «Создать» впереди) и «Встроенные»; скрытый раздел своих карточек не даёт."""
        mine = [("mine", m) for m in self.page.desk.state["mine"]] if self.shown("mine") else []
        return [("new", None), *mine, *([("kind", KINDS[k]) for k in KINDS] if self.shown("built") else [])]

    def first(self):
        """Сколько клеток в первом разделе."""
        return 1 + (len(self.page.desk.state["mine"]) if self.shown("mine") else 0)

    def columns(self):
        return max(2, min(4, self.width() // 300))

    def under(self, extra=0):
        """Высота первого раздела под заголовком: плашка «Создать» и ряды своих."""
        return MAKE_HIGH + GAP + -(-(self.first() - 1 + extra) // self.columns()) * (self.HIGH + GAP)

    def head(self, group):
        """Строка заголовка раздела; у второго она под всем первым."""
        y = 0.0
        if group == "built":
            y = folds.HEAD + self.under()
            if self.hole:                   # ряд первого раздела пустеет плавно
                y += (self.under(1) - self.under()) * (1 - self.hole[1])
        return QRectF(0, y, self.width(), folds.HEAD)

    def fit(self):
        c, built = self.columns(), len(KINDS) if self.shown("built") else 0
        self.setFixedHeight(2 * folds.HEAD + self.under(bool(self.hole)) + -(-built // c) * (self.HIGH + GAP) + 6)
        self.update()

    def resizeEvent(self, _):
        self.fit()

    def cell(self, n):
        if self.hole and n >= self.hole[0]:
            a, b, t = self.seat(n + 1, 1), self.seat(n), self.hole[1]
            return b.translated((a.topLeft() - b.topLeft()) * (1 - t))
        return self.seat(n)

    def melt(self, name):
        """Перед удалением своего: карточка тает дымком, потом соседи плавно занимают её место."""
        from ..haze import Haze
        n = next((n for n, (sort, one) in enumerate(self.items()) if sort == "mine" and one["id"] == name), None)
        seen = self.visibleRegion().boundingRect()
        box = self.cell(n).toAlignedRect().intersected(seen) if n is not None else seen
        if n is None or box.isEmpty() or self.hole or reduced_motion():
            return
        self.hot, self.warm = None, {}                 # крестик и подсветку в дым не берём
        shot, host = self.grab(box), self.window()
        if Haze.over(host, shot, QRect(self.mapTo(host, box.topLeft()), box.size())) is None:
            return
        self.hole = n, 0.0
        phases = {k: v for k, v in self.phases.items() if k != n}
        self.phases = {k - (k > n): v for k, v in phases.items()}
        QTimer.singleShot(680, self, lambda: animate(self, 0.0, 1.0, 460, self.close_up, QEasingCurve.InOutCubic, self.closed))

    def close_up(self, t):
        if self.hole:
            self.hole = self.hole[0], t
            self.update()

    def closed(self):
        self.hole = None
        self.fit()

    def seat(self, n, extra=0):
        """Место клетки; extra — раскладка до удаления, когда в первом разделе было на одну больше."""
        if n == 0:
            return QRectF(0, folds.HEAD, min(MAKE_WIDE, self.width()), MAKE_HIGH)
        c, first, top = self.columns(), self.first() + extra, folds.HEAD + MAKE_HIGH + GAP
        w = (self.width() - (c - 1) * GAP) / c
        if n >= first:
            top, n = 2 * folds.HEAD + self.under(extra), n - first
        else:
            n -= 1
        return QRectF(n % c * (w + GAP), top + n // c * (self.HIGH + GAP), w, self.HIGH)

    def size_of(self, item):
        sort, one = item
        if sort == "new":
            return "M"
        return one["s"] if sort == "mine" else self.pick.get(one.key, one.sizes[0] if one.key in ("clock", "mic") else one.sizes[-1] if one.key == "pcs" else "M" if one.key == "note" else one.sizes[0])

    def zones(self, n, item):
        """Размеры и кнопка «поставить» внутри карточки."""
        box, (sort, one) = self.cell(n), item
        if sort == "new":
            return {}
        out, x = {"add": QRectF(box.right() - 52, box.bottom() - 52, 38, 38)}, box.right() - 60
        if sort == "mine":
            out["gone"] = QRectF(box.right() - 40, box.top() + 14, 26, 26)
            return out
        for size in reversed(one.sizes) if len(one.sizes) > 1 else ():
            w = 62 if size == "T" else 34
            x -= w
            out["s:" + size] = QRectF(x, box.bottom() - 48, w, 30)
            x -= 4
        return out

    def hit(self, at):
        for n, item in enumerate(self.items()):
            if self.cell(n).contains(at):
                return n, next((k for k, b in self.zones(n, item).items() if b.contains(at)), "")
        return None

    def counts(self):
        return {"mine": len(self.page.desk.state["mine"]), "built": len(KINDS)}

    def fold_at(self, at):
        return next((g for g, many in self.counts().items() if many and folds.button(self.head(g), self.shown(g)).contains(at)), "")

    def fold(self, group, on):
        folds.set_shown(self.page.desk.state, "wid", group, on)
        self.hot, self.warm, self.phases = None, {}, {}
        self.fit()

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
            self.stir()
            self.setCursor(Qt.PointingHandCursor if hot or self.over else Qt.ArrowCursor)
            self.setToolTip({"add": "Поставить на стол", "gone": "Удалить из своих"}.get(hot[1], "") if hot else "")
            self.update()

    def leaveEvent(self, _):
        self.hot, self.over = None, ""
        self.stir()
        self.update()

    def aims(self):
        """Что под мышью: сама карточка и кнопка в ней."""
        return {self.hot[0], self.hot} if self.hot and self.hot[1] else {self.hot[0]} if self.hot else set()

    def stir(self):
        if reduced_motion():
            self.warm = {name: 1.0 for name in self.aims()}
            return
        for name in self.aims():
            self.warm.setdefault(name, 0.0)
        if not self.alive.isActive():
            self.beat = time.monotonic()
            self.alive.start()

    def live(self):
        """Карточка отзывается и успокаивается плавно, рисунок в ней разгоняется и замирает там, где был, без скачка в начало."""
        if not self.isVisible():
            return self.alive.stop()
        now, aims = time.monotonic(), self.aims()
        passed, self.beat = min(.05, now - self.beat), now
        for name, value in list(self.warm.items()):
            value += (float(name in aims) - value) * (1 - math.exp(-passed * (9 if name in aims else 7)))
            if name in aims or value > .004:
                self.warm[name] = value
            else:
                self.warm.pop(name)
        for n in {name if isinstance(name, int) else name[0] for name in self.warm}:
            self.phases[n] = self.phases.get(n) or float(int(now))
            self.phases[n] += passed * self.warm.get(n, 0.0)
            self.update(self.cell(n).toAlignedRect())
        if not self.warm:
            self.alive.stop()
            self.update()

    def mouseReleaseEvent(self, event):
        group = self.fold_at(event.position())
        if group and event.button() == Qt.LeftButton:
            return self.fold(group, not self.shown(group))
        found = self.hit(event.position())
        if not found or event.button() != Qt.LeftButton:
            return
        n, key = found
        sort, one = self.items()[n]
        if sort == "new":
            return self.create.emit()
        if key.startswith("s:"):
            self.pick[one.key] = key[2:]
            return self.update()
        if key == "gone":
            return self.forget.emit(one["id"])
        self.put_mine.emit(one["id"]) if sort == "mine" else self.put.emit(one.key, self.size_of((sort, one)))

    def lit(self, name):
        """Поставили: кнопка на миг становится галочкой."""
        self.flash[name] = time.monotonic() + 1.4
        self.update()
        QTimer.singleShot(1450, self, self.update)

    def freeze(self):
        """Страница въезжает: карточки рисуем один раз и двигаем готовую картинку, иначе въезд дёргается."""
        self.frozen, self.until = None, time.monotonic() + .9

    def paintEvent(self, event):
        if time.monotonic() < self.until:
            if self.frozen is None or self.frozen[0] != self.size():
                ratio = self.devicePixelRatioF()
                seen = self.visibleRegion().boundingRect().united(event.rect())
                shot = QPixmap(round(seen.width() * ratio), round(seen.height() * ratio))
                shot.setDevicePixelRatio(ratio)
                shot.fill(Qt.transparent)
                p = painter(shot)
                p.translate(-seen.topLeft())
                self.draw(p, seen)
                p.end()
                self.frozen = self.size(), seen, shot
                QTimer.singleShot(950, self, self.thaw)
            if self.frozen[1].contains(event.rect()):
                p = QPainter(self)
                p.drawPixmap(self.frozen[1].topLeft(), self.frozen[2])
                return p.end()
        p = painter(self)
        self.draw(p, event.rect())

    def thaw(self):
        if self.frozen is not None and time.monotonic() >= self.until:
            self.frozen = None
            self.update()

    def draw(self, p, area):
        look_name, paper, clear, tones = self.page.desk.state["look"], self.page.paper(), self.page.clear_paper(), self.page.desk.tones()
        for group, many in self.counts().items():
            row = self.head(group)
            if row.intersects(QRectF(area)):
                folds.paint(p, row, group, many, self.shown(group), float(self.over == group))
        for n, item in enumerate(self.items()):
            box = self.cell(n)
            if not box.intersects(QRectF(area)):
                continue
            (sort, one), size = item, self.size_of(item)
            if sort == "new":
                self.sketch.paint(p, box, "widget")
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 26, 26)
            stage = QRectF(box.left() + 8, box.top() + 8, box.width() - 16, self.STAGE)
            scene(p, stage, clear)
            w, h = shelf.SIZES[size]
            k = min(1.0, (stage.width() - 28) / w, (stage.height() - 24) / h)
            on = self.warm.get(n, 0.0)
            look = Look(look_name, sort == "kind" and one.hero, self.page.desk.state["style"], tones)
            p.save()
            p.translate(stage.center().x() - w * k / 2, stage.center().y() - h * k / 2 - 3 * on)
            p.scale(k, k)
            inner = QRectF(0, 0, w, h)
            if paper is not None:
                s = max(stage.width() / paper.width(), stage.height() / paper.height())
                spot = QRectF(paper.width() / 2 - w * k / s / 2, paper.height() / 2 - h * k / s / 2, w * k / s, h * k / s)
            plate(p, inner, look, paper, spot if paper is not None else None, hidden=sort == "mine" or look.style == "scene")
            if sort == "mine":
                shot = self.shot(one)
                if shot is not None:
                    path = QPainterPath()
                    path.addRoundedRect(inner, 28, 28)
                    p.setClipPath(path, Qt.IntersectClip)
                    p.drawImage(inner, shot)
            else:
                demo = self.demos[one.key]
                demo.spots, demo.hot, demo.phase = {}, "", self.phases.get(n, 0.0)
                demo.paint(p, inner, size, look)
                for name, place, hint, many in demo.fields(inner, size, look.style):
                    if not many:
                        text(p, place.adjusted(12, 0, -8, 0), hint, 14, (inks(look.style, one.key) or ("", look.mu))[1], 600, align=LEFT, elide=True)
            p.restore()
            zones = self.zones(n, item)
            room = min(b.left() for key, b in zones.items() if key != "gone") - box.left() - 28
            name, note = (one["name"] or "Свой виджет", f"твой, {shelf.NAMES[size]}") if sort == "mine" else (one.name, one.note)
            text(p, QRectF(box.left() + 20, box.bottom() - 51, room, 20), name, 14, T["fg"], 700, align=LEFT, elide=True)
            text(p, QRectF(box.left() + 20, box.bottom() - 32, room, 18), note, 12, T["mu"], 500, align=LEFT, elide=True)
            key_id = one["id"] if sort == "mine" else one.key
            for key, zone in zones.items():
                hot = self.warm.get((n, key), 0.0)
                p.setPen(Qt.NoPen)
                if key == "add":
                    done = self.flash.get(key_id, 0) > time.monotonic()
                    lit = 1.0 if done else on
                    p.setBrush(blend(blend(cool(), T["ac"], lit), T["fg"], .12 * hot))
                    p.drawEllipse(zone)
                    art.sign(p, "ok" if done else "plus", zone.adjusted(10, 10, -10, -10), blend(T["fg"], "#FFFFFF", lit))
                elif key == "gone":
                    if on:
                        p.setOpacity(on)
                        p.setBrush(QColor(20, 18, 17, int(170 + 60 * hot)))
                        p.drawEllipse(zone)
                        art.sign(p, "x", zone.adjusted(7, 7, -7, -7), "#FFFFFF")
                        p.setOpacity(1)
                else:
                    chosen = key[2:] == size
                    p.setBrush(blend(cool(), T["fg"], .1) if chosen else blend(T["card"], T["fg"], .06 * hot))
                    p.drawRoundedRect(zone, 15, 15)
                    text(p, zone, shelf.NAMES[key[2:]], 11.5, T["fg"] if chosen else T["mu"], 700)

    def shot(self, one):
        if one["id"] not in self.shots:
            image = QImage.fromData(base64.b64decode(one["shot"])) if one["shot"] else QImage()
            self.shots[one["id"]] = None if image.isNull() else image
        return self.shots[one["id"]]


class WidgetPage(FullPage):
    key, title, empty = "widget", "Widget", ""
    want, least = (1180, 780), (960, 660)

    def __init__(self, box):
        super().__init__(box)
        self.alone = alone.Chip(self, "widgets")
        self.consent.hide()
        self.desk = shared(box.host)
        self.note, self.where = "", "ready"
        self.tabs = voiceparts.Marked((("ready", "Виджеты", "grid"), ("pet", "Персонажи", "tab:pet")), "ready", 126)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.pick_tab)
        self.crafting = False                       # ушли из мастерской на другую вкладку: вернёмся в неё же
        self.leave_shop = Flat("К виджетам", "back", slot=lambda: self.turn("ready"), high=38)
        self.leave_shop.setParent(self)
        self.leave_shop.hide()
        # подложка — значками: так вся строка управления помещается на одном уровне даже в узком окне
        self.looks = voiceparts.Marked([(k, "", "shelf:" + k) for k, _ in shelf.LOOKS], self.desk.state["look"], 42)
        for item, (_, name) in zip(self.looks.buttons, shelf.LOOKS):
            item.setToolTip(name)
            item.setAccessibleName(name)
        self.looks.setParent(self)
        self.looks.changed.connect(self.dress)
        self.styles = voiceparts.Marked([(k, n, "shelf:" + k) for k, n in shelf.STYLES], self.desk.state["style"], 110)
        self.styles.setParent(self)
        self.styles.changed.connect(lambda style: self.dress(None, style))
        self.name_tone()
        self.shown = Flip("На столе", self.desk.state["on"], self.flip_all)
        self.shown.setParent(self)
        self.shown.setToolTip("Спрятать все виджеты разом и вернуть как стояли")
        self.back_one = Flat("Вернуть", "undo", slot=self.restore, high=38)
        self.back_one.setParent(self)
        self.back_one.hide()
        self.gallery = Gallery(self)
        self.area = scroller(self.gallery, self)
        self.shop = self.room = None
        self.gallery.put.connect(self.put)
        self.gallery.put_mine.connect(self.put_mine)
        self.gallery.forget.connect(self.ask_forget)
        self.gallery.create.connect(lambda: self.turn("own"))
        self.desk.changed.connect(self.sync)
        self.desk.changed.connect(self.summoned)
        self.sync()
        QTimer.singleShot(0, self, self.summoned)

    def paper(self):
        screen = self.screen() or QGuiApplication.primaryScreen()
        return self.desk.paper.under(screen)

    def clear_paper(self):
        return self.desk.paper.clear(self.screen() or QGuiApplication.primaryScreen())

    # --- разметка ---
    def arrange(self):
        if not hasattr(self, "shop"):
            return
        place_header(self, TOP, SIDE)
        alone.place(self)
        quiet = self.quiet()                        # создаём героя: только он и «К персонажам»
        for item in (self.tabs, self.shown, getattr(self, "alone", None)):
            if item is not None:
                item.setVisible(not quiet)
        w, h = self.width(), self.height()
        # одна строка: слева стиль, посередине вкладки, справа подложка и тема
        ready, line = self.where == "ready", TOP + 56
        self.styles.setVisible(ready)
        # узко — стили значками с подсказкой, иначе вкладки накрывают выбор подложки
        room = w - 2 * SIDE - self.tabs.width() - self.looks.width() - self.tone.width() - 28
        worded = room >= 3 * 104
        self.styles.set_cell(min(110, room // 3) if worded else 40)
        for item, (_, name) in zip(self.styles.buttons, shelf.STYLES):
            item.setText("     " + name if worded else "")
            item.setAccessibleName(name)
            item.setToolTip("" if worded else name)
        self.styles.marks = [(name if worded else "", "shelf:" + key) for key, name in shelf.STYLES]
        self.styles.move(SIDE, line)      # вкладки стоят на одном месте во всех разделах, даже если соседей сейчас нет
        self.looks.setVisible(self.where != "pet")
        self.tone.setVisible(self.where != "pet")
        self.tone.move(w - SIDE - self.tone.width(), line)
        self.leave_shop.move(SIDE, line)
        self.leave_shop.setVisible(self.where == "own")
        self.looks.move(self.tone.x() - 8 - self.looks.width(), line)
        wide = self.tabs.width()                    # узко: вкладки сдвигаются, чтобы соседи не задели
        middle = max(SIDE + self.styles.width() + 10, min((w - wide) // 2, self.looks.x() - 10 - wide))
        self.tabs.move(middle, line)
        top = TOP + 108
        self.area.setGeometry(SIDE, top, w - 2 * SIDE + 8, h - top - 62)
        self.gallery.setFixedWidth(w - 2 * SIDE - 6)
        self.shown.setGeometry(SIDE + 6, h - 50, 150, 34)
        self.back_one.move(w - SIDE - self.back_one.width(), h - 52)
        if self.room:
            self.room.setGeometry(SIDE, line, w - 2 * SIDE, h - line - (8 if quiet else 62))
            self.tabs.raise_()              # вкладки стоят в одной строке со стилем и характером
        if self.shop:
            self.shop.setGeometry(SIDE, top, w - 2 * SIDE, h - top - 62)

    def quiet(self):
        return self.where == "pet" and getattr(self, "room", None) is not None and self.room.solo()

    def paintEvent(self, _):
        p = painter(self)
        if self.where != "pet" and self.looks.x() - self.tabs.geometry().right() > 98:      # слово, если перед значками есть место
            text(p, QRectF(self.looks.x() - 98, self.looks.y(), 86, self.looks.height()), "Подложка", 13, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        header(p, self.title, self.status(), TOP, SIDE, alone.room(self, self.width() - 2 * SIDE - 70))
        if self.quiet():
            return
        text(p, QRectF(SIDE + 180, self.height() - 50, self.width() - 2 * SIDE - 330, 34), self.note or ("Бери мышью и кидай. Правый клик: меню" if self.where == "pet" else "Таскай по столу. Наведи: размер и «убрать»"), 12, T["ac"] if self.note else T["mu"], 500,
             align=LEFT, elide=True)

    def status(self):
        if self.where == "pet":
            from ..pet import body, roam
            kept = self.desk.state["pet"]
            return f"По столу гуляет {body.HEROES[roam.index(kept['who'])].name}" if kept["on"] else "Персонаж спрятан"
        n = len(self.desk.state["all"])
        return "Поставь первый виджет" if not n else f"На столе: {n}" if self.desk.state["on"] else f"Спрятано: {n}"

    def retheme(self):
        pageturn.stay(self)
        super().retheme()
        if self.shop:
            self.shop.dress()
            self.shop.sync()
        if self.room and self.room.forge:
            self.room.forge.dress()
        self.gallery.update()

    def sync(self):
        self.shown.blockSignals(True)
        pet = self.where == "pet"
        on = self.desk.state["pet"]["on"] if pet else self.desk.state["on"]
        self.shown.setText("Гуляет" if pet else "На столе")
        self.shown.setToolTip("Выпустить персонажа на стол или спрятать" if pet else "Спрятать все виджеты разом и вернуть как стояли")
        self.shown.setChecked(on)
        self.shown.t = float(on)
        if self.room:
            self.room.sync()
        self.shown.blockSignals(False)
        self.back_one.setVisible(self.where == "ready" and bool(getattr(self.desk, "gone", None)))
        self.gallery.fit()
        self.update()

    def flip_all(self, on):
        """Тумблер внизу: на вкладке персонажа прячет его, на остальных виджеты."""
        self.desk.pet_set(on=on) if self.where == "pet" else self.desk.turn(on)

    def pick_tab(self, where):
        self.turn("own" if where == "ready" and self.crafting else where)

    def turn(self, where):
        """ready — виджеты, own — мастерская внутри них, pet — персонажи."""
        self.crafting = where == "own" or where == "pet" and self.where == "own"
        self.tabs.blockSignals(True)
        self.tabs.select("pet" if where == "pet" else "ready")
        self.tabs.blockSignals(False)
        order, move = ("ready", "own", "pet"), None
        if where != self.where:
            # вкладки остаются поверх, под ними едет всё остальное вместе со строкой настроек
            move = pageturn.Glide.catch(self, QRect(0, TOP + 50, self.width(), self.height() - TOP - 50 - 4), 1 if order.index(where) > order.index(self.where) else -1, (self.tabs,))
        self.where, self.note = where, ""
        self.alone.set_part("pet" if where == "pet" else "widgets")
        self.make(where)
        self.area.setVisible(where == "ready")
        if self.room:
            self.room.setVisible(where == "pet")
        if where == "ready" and move is not None:
            self.gallery.freeze()               # снимок для движения и первый показ после него — одна и та же картинка
        self.sync()
        if self.shop:
            self.shop.setVisible(where == "own")
        self.arrange()
        self.update()
        if move is not None:
            at = self.gallery.mapTo(self, QPoint(0, 0))
            cards = [self.gallery.cell(n).toAlignedRect().translated(at) for n in range(len(self.gallery.items()))] if where == "ready" else []
            seen = self.area.geometry()
            move.go([c.intersected(seen) for c in cards if c.intersects(seen)])

    def make(self, where):
        """Собрать раздел, если его ещё нет."""
        if where == "own" and self.shop is None:
            self.shop = Shop(self)
            self.shop.hide()
            self.shop.done.connect(self.keep)
        if where == "pet" and self.room is None:
            from ..pet.room import Room
            self.room = Room(self)
            self.room.hide()

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(900, self, lambda: self.ahead("pet"))

    def ahead(self, where):
        """Пока человек смотрит галерею, соседние разделы собираются заранее: первое нажатие не ждёт."""
        if not self.isVisible() or getattr(self, "gliding", None) is not None:
            return
        if self.where != where and (self.room if where == "pet" else self.shop) is None:
            self.make(where)
            self.arrange()
        if where == "pet":
            QTimer.singleShot(500, self, lambda: self.ahead("own"))

    def resizeEvent(self, event):
        pageturn.stay(self)
        super().resizeEvent(event)

    def name_tone(self):
        """Кнопка темы показывает, что выбрано сейчас."""
        _, words, icon = next(t for t in shelf.TONES if t[0] == self.desk.state["tone"])
        fresh = Flat(words, icon, slot=self.pick_tone, high=38)
        if hasattr(self, "tone"):
            self.tone.deleteLater()
        self.tone = fresh
        fresh.setParent(self)
        fresh.setToolTip("Светлые или тёмные виджеты, отдельно от темы программы")
        fresh.show()

    def pick_tone(self):
        now = self.desk.state["tone"]
        rows = [(words, lambda key=key: self.dress(tone=key), "ok" if key == now else icon) for key, words, icon in shelf.TONES]
        box = menu(self, [(words, slot, lambda p, place, ink, icon=icon: art.sign(p, icon, place, ink)) for words, slot, icon in rows])
        box.exec(self.tone.mapToGlobal(self.tone.rect().bottomLeft()) + QPoint(self.tone.width() - box.sizeHint().width(), 6))

    def dress(self, look=None, style=None, tone=None):
        self.desk.restyle(look, style, tone)
        if tone:
            self.name_tone()
            self.arrange()
        self.gallery.update()
        if self.shop:
            self.shop.stage.update()

    # --- поставить ---
    def put(self, kind, size):
        self.note = self.desk.add(kind, size)
        if not self.note:
            self.gallery.lit(kind)
        self.sync()

    def mine(self, name):
        return next((m for m in self.desk.state["mine"] if m["id"] == name), None)

    def put_mine(self, name):
        one = self.mine(name)
        if one is None:
            return
        self.note = self.desk.add("html", one["s"], {"name": one["name"], "code": one["code"], "fit": one["fit"], "part": one["part"]})
        if not self.note:
            self.gallery.lit(name)
        self.sync()

    def keep(self, one):
        """Свой готов: ложится в «Виджеты» и сразу на стол."""
        old, self.shop.edits = self.shop.edits, None
        if old is not None and old in self.desk.state["all"]:
            was = old["data"]["code"]
            self.desk.state["mine"] = [m for m in self.desk.state["mine"] if m["code"] != was]
            self.desk.state["mine"].insert(0, one)
            self.desk.rewrite(old, one)
            self.turn("ready")
            return
        folds.set_shown(self.desk.state, "wid", "mine", True)     # новый не должен родиться в скрытом разделе
        self.desk.state["mine"].insert(0, one)
        del self.desk.state["mine"][40:]
        shelf.save(self.desk.state)
        self.turn("ready")
        self.put_mine(one["id"])
        self.area.verticalScrollBar().setValue(0)

    def summoned(self):
        """На столе нажали «Изменить» у своего виджета."""
        one, self.desk.wanted = self.desk.wanted, None
        if one is not None:
            self.turn("own")
            self.shop.take(one)

    def ask_forget(self, name):
        """Крестик стоит рядом с кнопкой «поставить»: по случайному щелчку ничего не пропадает."""
        from ..llm.sure import Ask
        one = next((m for m in self.desk.state["mine"] if m["id"] == name), None)
        if one is not None:
            Ask(self.window(), f"Удалить «{one['name'] or 'Свой виджет'}»?", ["Из списка своих, вернуть не получится. На столе он останется, пока не уберёшь"],
                on_yes=lambda: self.forget(name))

    def forget(self, name):
        self.gallery.melt(name)
        self.desk.state["mine"] = [m for m in self.desk.state["mine"] if m["id"] != name]
        shelf.save(self.desk.state)
        self.note = "Удалил из своих. На столе он останется, пока не уберёшь"
        self.sync()

    def restore(self):
        self.desk.back()
        self.sync()

    # --- общее ---
    def refresh(self):
        self.gallery.freeze()
        super().refresh()
        self.sync()

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return False

    def shutdown(self):
        if self.shop and self.shop.ruler:
            self.shop.ruler.deleteLater()
            self.shop.ruler = None
