"""«Свой жест»: поверх страницы. Показал позу, замер на пару секунд, выбрал, что она делает."""
import math
import time
import uuid

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..studio import drop_menu, text
from ..toolparts import painter
from ..widgets import T, button
from . import art, custom

VIEW_W, VIEW_H = 560, 315
PILL_W, PILL_H = 148, 36


class Teach(QWidget):
    """one — уже записанный жест: тогда только меняем действие."""

    def __init__(self, page, engine, closed, one=None):
        super().__init__(page)
        self.engine, self.closed = engine, closed
        self.one = dict(one) if one else None
        self.scenarios = engine.scenarios()
        self.setFocusPolicy(Qt.StrongFocus)
        self.points = None
        self.record = custom.Record(engine.settings()["custom"], lambda g: custom.title(g["action"], self.scenarios))
        self.cancel = self.pill("Отмена", self.quit)
        self.pills = []
        for key, name in custom.ACTIONS:
            self.pills.append(self.pill(name, lambda key=key: self.pick(key)))
        if self.scenarios:
            self.more = self.pill("Сценарий HotKey  ▾", self.choose)
            self.pills.append(self.more)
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
        done = self.record.add(shot.get("world"), self.points, time.monotonic())
        if done is not None:
            self.one = done
            self.show_step()

    def show_step(self):
        for item in self.pills:
            item.setVisible(self.one is not None)
        self.arrange()
        self.update()

    def tick(self):
        if self.one is None:
            self.update()

    # --- раскладка ---
    def view_box(self):
        return QRectF((self.width() - VIEW_W) / 2, 70, VIEW_W, VIEW_H)

    def arrange(self):
        columns = 4
        left = (self.width() - columns * PILL_W - (columns - 1) * 10) / 2
        for i, item in enumerate(self.pills):
            item.move(int(left + (i % columns) * (PILL_W + 10)), 268 + (i // columns) * (PILL_H + 10))
        rows = math.ceil(len(self.pills) / columns)
        below = 268 + rows * (PILL_H + 10) + 14 if self.one is not None else int(self.view_box().bottom()) + 70
        self.cancel.move((self.width() - self.cancel.width()) // 2, min(below, self.height() - self.cancel.height() - 8))

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        whole = QRectF(0, 0, self.width(), 40)
        if self.one is not None:
            text(p, whole.translated(0, 8), "Что делать этим жестом?", 22, None, 800, True)
            stage = QRectF(self.width() / 2 - 100, 56, 200, 196)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(stage, 24, 24)
            art.dots(p, QRectF(stage.center().x() - 74, stage.center().y() - 74, 148, 148), self.one["dots"])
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
        if self.points is not None:
            spots = [QPointF(box.left() + x * box.width(), box.top() + y * box.height()) for x, y in self.points]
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
        words = self.record.problem or ("Руку не видно" if self.points is None else "Держи позу, пока кольцо не замкнётся")
        text(p, QRectF(0, box.bottom() + 16, self.width(), 24), words, 14, T["ac"] if self.record.problem else None, 700)
        text(p, QRectF(0, box.bottom() + 40, self.width(), 18),
             "Подойдут «коза», три пальца, «позвони»: всё, чего Visor ещё не умеет", 11, T["mu"], 500)

    # --- выбор ---
    def choose(self):
        drop_menu(self.more, [(name, lambda ident=ident: self.pick("hot:" + ident)) for ident, name in self.scenarios[:14]])

    def pick(self, action):
        kept = [dict(one) for one in self.engine.settings()["custom"]]
        one = {**self.one, "action": action, "id": self.one.get("id") or uuid.uuid4().hex[:8]}
        place = next((i for i, other in enumerate(kept) if other["id"] == one["id"]), None)
        if place is None:
            kept.append(one)
        else:
            kept[place] = one
        self.engine.set("custom", kept[:custom.LIMIT])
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
