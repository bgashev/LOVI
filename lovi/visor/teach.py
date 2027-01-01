"""«Свой жест»: поверх страницы. Показал позу (одной рукой или двумя), замер на пару секунд, выбрал, что она делает."""
import time
import uuid

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..hotkey.art import trace
from ..studio import drop_menu, text
from ..toolparts import painter
from ..widgets import T, button, reduced_motion
from . import art, custom

VIEW_W, VIEW_H = 560, 315
PILL_W, PILL_H = 148, 36
TILE_W, TILE_H, GAP, SIDE_GAP = 170, 46, 8, 8
# значки действий: простые линии в клетке 24×24
ICONS = {
    "play": "M5 5l9 7l-9 7zM17 5v14M21 5v14", "next": "M5 5l10 7l-10 7zM19 5v14", "prev": "M19 5l-10 7l10 7zM5 5v14",
    "mute": "M4 9h4l5-4v14l-5-4H4zM16 9.5l5 5M21 9.5l-5 5",
    "desktop": "M3 4h18v12H3zM8 20h8M12 16v4", "app_next": "M3 9h12v11H3zM8 9V4h13v11h-6",
    "overview": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
    "enter": "M19 5v8H6M10 9l-4 4l4 4", "space": "M3 10v5h18v-5", "esc": "M7 7l10 10M17 7L7 17",
    "shot": "M4 8h4l2-3h4l2 3h4v11H4zM12 10a3.3 3.3 0 1 0 0 6.6a3.3 3.3 0 1 0 0-6.6z",
    "snip": "M7 3v14h14M3 7h14v14", "lock": "M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3",
    "hot": "M13 3L5 14h6l-1 7l8-11h-6z"}
# колонки выбора: название, цвет, действия
GROUPS = (("Музыка и видео", "#9B8CFF", ("play", "next", "prev", "mute")),
          ("Окна", "#3FAEE0", ("desktop", "app_next", "overview")),
          ("Клавиши", "#E3A53C", ("enter", "space", "esc")),
          ("Ещё", "#3DBE84", ("shot", "snip", "lock")))


class Tile(QAbstractButton):
    """Действие: значок в цветной плашке и подпись. Мышь приподнимает, выбранное заливается цветом."""

    def __init__(self, parent, key, name, colour, order, action):
        super().__init__(parent)
        self.key, self.colour, self.order = key, QColor(colour), order
        self.lift, self.picked, self.chosen = 0.0, 0.0, False
        self.setText(name)
        self.setFixedSize(TILE_W, TILE_H + 6)           # запас под приподнимание
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.clicked.connect(lambda _=False: action())

    def step(self, dt):
        """Плавно к цели; True, пока есть что перерисовать."""
        goal = 1.0 if self.underMouse() or self.hasFocus() else 0.0
        moved = abs(goal - self.lift) > .01
        self.lift += (goal - self.lift) * min(dt * 14, 1.0)
        return moved

    def paintEvent(self, _):
        since = self.parent().since() - .05 - self.order * .028
        share = 1.0 if reduced_motion() else min(max(since / .28, 0.0), 1.0)
        share = 1 - (1 - share) ** 3
        p = painter(self)
        p.setOpacity(share)
        box = QRectF(1, 4 - 3 * self.lift + 10 * (1 - share), self.width() - 2, TILE_H)
        lit = max(self.lift, self.picked)
        back, soft = QColor(T["card"]), QColor(T["soft"])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor.fromRgbF(*(back.getRgbF()[i] + (soft.getRgbF()[i] - back.getRgbF()[i]) * self.lift for i in range(3))))
        p.drawRoundedRect(box, 16, 16)
        if self.picked or self.chosen:
            ring = QColor(self.colour)
            p.setPen(QPen(ring, 2))
            ring.setAlphaF(.14 + .3 * self.picked)
            p.setBrush(ring)
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 15, 15)
        chip = QRectF(box.left() + 8, box.center().y() - 15, 30, 30)
        fill = QColor(self.colour)
        fill.setAlphaF(.17 + .83 * lit)
        p.setPen(Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(chip, 10, 10)
        k = 18 / 24
        p.save()
        p.translate(chip.center().x() - 12 * k, chip.center().y() - 12 * k)
        p.scale(k, k)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#FFFFFF") if lit > .5 else self.colour, 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(trace(ICONS[self.key]))
        p.restore()
        text(p, QRectF(chip.right() + 9, box.top(), box.right() - chip.right() - 15, box.height()), self.text(), 12,
             None, 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)


class Teach(QWidget):
    """one — уже записанный жест: тогда только меняем действие."""

    def __init__(self, page, engine, closed, one=None, app=""):
        super().__init__(page)
        self.app = (one or {}).get("app", "") or app
        self.engine, self.closed = engine, closed
        self.one = dict(one) if one else None
        self.scenarios = engine.scenarios()
        self.setFocusPolicy(Qt.StrongFocus)
        self.points = None
        self.record = custom.Record([g for g in engine.settings()["custom"] if g.get("app", "") == self.app], lambda g: custom.title(g["action"], self.scenarios))
        self.cancel = self.pill("Отмена", self.quit)
        self.pills, self.columns, names = [], [], dict(custom.ACTIONS)
        self.born, self.chosen = 0.0, False
        for column, (_title, colour, keys) in enumerate(GROUPS):
            tiles = [Tile(self, key, names[key], colour, column * 2 + row, lambda key=key: self.choose_action(key))
                     for row, key in enumerate(keys)]
            if column == len(GROUPS) - 1 and self.scenarios:
                self.more = Tile(self, "hot", "Сценарий HotKey", colour, column * 2 + len(keys), self.choose)
                tiles.append(self.more)
            for tile in tiles:
                tile.chosen = bool(self.one) and (self.one.get("action") == tile.key
                                                  or tile.key == "hot" and str(self.one.get("action")).startswith("hot:"))
            self.columns.append(tiles)
            self.pills += tiles
        self.other = None
        self.engine.seen.connect(self.seen)
        self.listening = True
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.started = self.engine.on
        if self.one is None and not self.engine.on:
            self.engine.start()
        self.hush(True)
        self.show_step()

    def pill(self, words, action):
        item = button(words, "soft", action)
        item.setParent(self)
        item.setFixedSize(PILL_W, PILL_H)
        item.setStyleSheet(f"QPushButton {{ background: {T['card']}; color: {T['fg']}; border-radius: {PILL_H // 2}px; "
                           f"min-height: {PILL_H}px; max-height: {PILL_H}px; padding: 0; font-size: 12px; font-weight: 700; }}"
                           f"QPushButton:hover {{ background: {T['soft']}; }}")
        return item

    def hush(self, on):
        """Пока учим, рука видна, но мышь не трогаем."""
        if self.engine.brain is not None:
            self.engine.brain.hush = on

    def seen(self, shot):
        self.hush(True)
        if self.one is not None:
            return
        self.points = shot.get("points")
        more, world = shot.get("other"), shot.get("other_world")
        # вторая рука в жесте только поднятая: та, что лежит внизу кадра с телефоном, не в счёт
        self.other = more if more is not None and world is not None and float(more[:, 1].mean()) < .9 else None
        picture = self.engine.preview
        aspect = picture.width() / picture.height() if picture is not None and picture.height() else 16 / 9
        done = self.record.add(shot.get("world"), self.points, time.monotonic(),
                               None if self.other is None else (self.other, world), aspect)
        if done is not None:
            self.one = done
            self.show_step()

    def since(self):
        return time.monotonic() - self.born

    def show_step(self):
        self.born = time.monotonic()
        for item in self.pills:
            item.setVisible(self.one is not None)
        self.arrange()
        self.update()

    def tick(self):
        if self.one is None:
            self.update()
            return
        entering = self.since() < 1.0
        for tile in self.pills:
            if tile.step(.016) or entering or tile.picked:
                tile.update()

    # --- раскладка ---
    def view_box(self):
        return QRectF((self.width() - VIEW_W) / 2, 70, VIEW_W, VIEW_H)

    def lift(self):
        """Высокое окно: выбор действия чуть ниже, чтобы не жался к верху."""
        return max(0, (self.height() - 540) // 4)

    def arrange(self):
        left = (self.width() - len(GROUPS) * TILE_W - (len(GROUPS) - 1) * SIDE_GAP) // 2
        low = 250 + self.lift()
        for column, tiles in enumerate(self.columns):
            for row, tile in enumerate(tiles):
                tile.move(left + column * (TILE_W + SIDE_GAP), low + row * (TILE_H + GAP) - 4)
        rows = max(len(tiles) for tiles in self.columns)
        below = low + rows * (TILE_H + GAP) + 14 if self.one is not None else int(self.view_box().bottom()) + 70
        self.cancel.move((self.width() - self.cancel.width()) // 2, min(below, self.height() - self.cancel.height() - 8))

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        whole = QRectF(0, 0, self.width(), 40)
        if self.one is not None:
            drop = self.lift()
            words = f"Что делать этим жестом в {self.app.capitalize()}?" if self.app else "Что делать этим жестом?"
            text(p, whole.translated(0, 8 + drop // 2), words, 22, None, 800, True)
            pair = custom.two(self.one)
            wide = 300 if pair else 200
            stage = QRectF((self.width() - wide) / 2, 54 + drop, wide, 156)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(stage, 24, 24)
            art.dots(p, stage.adjusted(18, 14, -18, -14), art.both(self.one) if pair else self.one["dots"])
            left = (self.width() - len(GROUPS) * TILE_W - (len(GROUPS) - 1) * SIDE_GAP) / 2
            for column, (title, colour, _keys) in enumerate(GROUPS):
                head = QRectF(left + column * (TILE_W + SIDE_GAP) + 4, 224 + drop, TILE_W - 4, 18)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(colour))
                p.drawEllipse(QPointF(head.left() + 4, head.center().y()), 3.5, 3.5)
                text(p, head.adjusted(14, 0, 0, 0), title, 11, T["mu"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
            return
        text(p, whole.translated(0, 8), "Покажи свой жест и замри", 22, None, 800, True)
        box = self.view_box()
        clip = QPainterPath()
        clip.addRoundedRect(box, 24, 24)
        p.save()
        p.setClipPath(clip)
        p.fillRect(box, QColor("#141210"))
        picture = self.engine.preview
        if picture is not None and not picture.isNull():
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(box, picture)
        for found in (self.points, self.other):
            if found is None:
                continue
            spots = [QPointF(box.left() + x * box.width(), box.top() + y * box.height()) for x, y in found]
            p.setPen(QPen(QColor(255, 255, 255, 110), 2.2, Qt.SolidLine, Qt.RoundCap))
            for chain in art.BONES:
                for a, b in zip(chain, chain[1:]):
                    p.drawLine(spots[a], spots[b])
            p.setPen(Qt.NoPen)
            for i, spot in enumerate(spots):
                p.setBrush(QColor(T["ac"] if i in (4, 8, 12, 16, 20) else "#F6F4F1"))
                p.drawEllipse(spot, 4, 4)
        p.restore()
        if self.record.progress > 0:
            art.ring(p, QPointF(box.right() - 34, box.top() + 34), 17, self.record.progress, 5)
        words = self.record.problem or ("Руку не видно" if self.points is None else
                                        "Вижу две руки: держи, пока кольцо не замкнётся" if self.record.hands == 2 else
                                        "Держи позу, пока кольцо не замкнётся")
        text(p, QRectF(0, box.bottom() + 16, self.width(), 24), words, 14, T["ac"] if self.record.problem else None, 700)
        text(p, QRectF(0, box.bottom() + 40, self.width(), 18),
             "Одной рукой («коза», три пальца, «позвони») или двумя: например, рамка из пальцев", 11, T["mu"], 500)

    # --- выбор ---
    def choose_action(self, action):
        """Плитка на миг заливается цветом, и только потом окно закрывается."""
        if self.chosen:
            return
        self.chosen = True
        for tile in self.pills:
            tile.picked = 1.0 if tile.key == action else 0.0
            tile.update()
        QTimer.singleShot(0 if reduced_motion() else 180, self, lambda: self.pick(action))

    def choose(self):
        drop_menu(self.more, [(name, lambda ident=ident: self.pick("hot:" + ident)) for ident, name in self.scenarios[:14]])

    def pick(self, action):
        kept = [dict(one) for one in self.engine.settings()["custom"]]
        one = {**self.one, "action": action, "id": self.one.get("id") or uuid.uuid4().hex[:8]}
        if self.app:
            one["app"] = self.app
        place = next((i for i, other in enumerate(kept) if other["id"] == one["id"]), None)
        if place is None:
            kept.append(one)
        else:
            kept[place] = one
        self.engine.set("custom", custom.trim(kept))
        self.quit()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.quit()

    def shutdown(self):
        self.clock.stop()
        if self.listening:
            self.listening = False
            self.engine.seen.disconnect(self.seen)
        self.hush(False)
        if not self.started and self.engine.on:       # камеру включали только ради записи
            self.engine.stop()

    def quit(self):
        self.shutdown()
        self.closed()
