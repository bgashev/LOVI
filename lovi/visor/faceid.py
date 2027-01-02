"""Окно «Запомнить меня»: лицо в круге, вокруг кольцо из делений, которые зажигаются зелёным, пока
поворачиваешь голову. Всё, что решает, лежит в enroll.py; здесь только показ."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..lock import glow
from ..studio import text
from ..toolparts import painter
from ..account.parts import Soft
from ..widgets import T
from . import art, enroll
from .drop import Drop

PILL_H = 40
WORDS = {"wait": ("Включаю камеру", ""),
         "front": ("Смотри прямо", "Лицо в круге, как в зеркале"),
         "turn": ("Медленно поверни голову по кругу", "Носом рисуй круг: кольцо покажет, где ещё не был"),
         "done": ("Готово, запомнил", "Теперь узнаю тебя и вполоборота"),
         "failed": ("Не получилось", "Сядь ближе и повернись к свету")}
HINTS = {"lost": "Лицо пропало: поверни чуть меньше", "far": "Сядь поближе к камере",
         "straight": "Повернись лицом к камере"}


class FaceID(QWidget):
    def __init__(self, page, engine, closed):
        super().__init__(page)
        self.engine, self.closed = engine, closed
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Запоминание лица")
        self.stage, self.hint, self.share, self.front = "wait", "", 0, 0.0
        self.lit, self.grow = [False] * enroll.TICKS, [0.0] * enroll.TICKS
        self.look, self.glow = None, [0.0, 0.0]        # куда повёрнута голова: (угол, сила)
        self.centre, self.size = None, None            # что из кадра показываем в круге
        self.goal = None
        self.skin = None
        self.shown, self.arc, self.ready = 0.0, 0.0, 0.0
        self.born = self.ticked = self.moved = time.monotonic()
        self.done_at = None
        self.cancel = Soft("x", "Отмена", self.quit)
        self.cancel.setParent(self)
        self.cancel.adjustSize()
        self.listening = True
        self.shine = glow.Shine(self)          # в темноте экран подсвечивает лицо
        engine.seen.connect(self.seen)
        engine.broke.connect(self.broke)
        engine.changed.connect(self.switched)
        self.choice = glow.Choice(self.shine.light, self)
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        engine.remember()
        self.hush()

    def hush(self):
        """Пока крутишь головой, рука ничего не нажимает."""
        if self.engine.brain is not None:
            self.engine.brain.hush = True

    # --- что пришло от камеры ---
    def seen(self, shot):
        got = shot.get("enroll")
        self.skin = shot.get("skin")
        if got is None or self.stage in ("done", "failed"):
            return
        self.hush()
        if shot.get("image") is not None:
            self.shine.see(shot["image"], got["box"])
        now = time.monotonic()
        if sum(got["lit"]) > sum(self.lit) or got["stage"] != self.stage:
            self.moved = now
        self.stage, self.hint, self.lit = got["stage"], got["hint"], list(got["lit"])
        self.share, self.front, self.look = got["share"], got["front"], got["look"]
        image = shot.get("image")
        if got["box"] is not None and image is not None:
            left, top, width, height = got["box"]
            self.goal = ((left + width / 2) / image.width(), (top + height * .47) / image.height(),
                         max(width, height) * 1.75 / image.height())
        if self.stage in ("done", "failed"):
            self.done_at = now
            self.cancel.setVisible(self.stage == "failed")
            if self.stage == "failed":
                self.cancel.say("Закрыть")
            self.choice.setVisible(self.stage != "done")
            self.resizeEvent(None)

    def broke(self, words):
        if self.stage != "done":
            self.stage, self.hint, self.done_at = "failed", "", time.monotonic()
            self.cancel.say("Закрыть")

    def switched(self, on):
        if not on and self.stage not in ("done", "failed"):
            self.quit()                 # Esc или два кулака

    # --- ход времени ---
    def tick(self):
        now = time.monotonic()
        dt, self.ticked = min(now - self.ticked, .1), now
        ease = lambda rate: 1 - math.exp(-dt * rate)
        self.shown = min(self.shown + dt * 3, 1.0)
        # проявившееся окно непрозрачно: страницу под ним не перерисовываем на каждом кадре камеры
        self.setAttribute(Qt.WA_OpaquePaintEvent, self.shown >= 1)
        self.shine.tick(dt, self.stage not in ("done", "failed"))
        for i, on in enumerate(self.lit):
            self.grow[i] += ((1.0 if on else 0.0) - self.grow[i]) * ease(14)
        if self.goal is not None:
            if self.centre is None:
                self.centre, self.size = self.goal[:2], self.goal[2]
            else:
                self.centre = tuple(a + (b - a) * ease(6) for a, b in zip(self.centre, self.goal[:2]))
                self.size += (self.goal[2] - self.size) * ease(4)
        angle, power = self.look if self.look is not None else (self.glow[0], 0.0)
        turn = (angle - self.glow[0] + math.pi) % (2 * math.pi) - math.pi
        self.glow = [self.glow[0] + turn * ease(12), self.glow[1] + (power - self.glow[1]) * ease(8)]
        self.arc += (self.front - self.arc) * ease(10)
        if self.stage == "done":
            self.ready = min(self.ready + dt * 1.8, 1.0)
            if now - self.done_at > 1.9:
                self.quit()
                return
        self.update()

    def missing(self):
        """Угол середины самого большого незажжённого куска кольца или None."""
        best, run = (0, None), []
        for i in range(2 * enroll.TICKS):
            if not self.lit[i % enroll.TICKS]:
                run.append(i)
                if best[0] < len(run) <= enroll.TICKS:
                    best = (len(run), run[len(run) // 2])
            else:
                run = []
        return None if best[1] is None else best[1] / enroll.TICKS * 2 * math.pi

    # --- рисунок ---
    def circle(self):
        side = min(max(self.height() - 200, 240), 420, self.width() - 120)
        return QRectF((self.width() - side) / 2, max((self.height() - side - 150) / 2, 40), side, side)

    def resizeEvent(self, _):
        box = self.circle()
        row = [self.choice, self.cancel] if self.cancel.isVisibleTo(self) else [self.choice]
        x = (self.width() - sum(item.width() for item in row) - 10 * (len(row) - 1)) / 2
        y = min(box.bottom() + 122, self.height() - PILL_H - 8)
        for item in row:
            item.move(int(x), int(y + (PILL_H - item.height()) / 2))
            x += item.width() + 10

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.shown)
        p.fillRect(self.rect(), QColor(T["bg"]))
        box = self.circle()
        centre, radius = box.center(), box.width() / 2
        self.face(p, box)
        self.ring(p, centre, radius)
        if self.stage == "done":
            self.tickmark(p, centre, radius)
        title, note = WORDS[self.stage]
        if self.hint and self.stage in ("front", "turn"):
            note = HINTS[self.hint]
        top = box.bottom() + 44
        text(p, QRectF(0, top, self.width(), 26), title, 19, None, 800, True)
        text(p, QRectF(0, top + 30, self.width(), 18), note, 12, T["mu"], 600)
        if self.stage in ("front", "turn"):
            text(p, QRectF(0, top + 50, self.width(), 18), f"{self.share}%", 12, T["ok"], 800)

    def form(self):
        """Окно с лицом сейчас: круг или капля по форме кадра."""
        shot = self.engine.shot
        image = self.engine.preview or (shot["image"] if shot else None)
        if image is None or self.centre is None:
            return Drop(self.circle()), None
        return Drop(self.circle(), (*self.centre, self.size), (image.width(), image.height())), image

    def face(self, p, box):
        p.save()
        drop, image = self.form()
        p.setClipPath(drop.path())
        p.fillRect(box.adjusted(-box.width(), 0, box.width(), 0), QColor(T["card"]))
        if image is not None:
            frame = drop.frame
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawImage(frame, image)
            if self.skin is not None and self.stage in ("front", "turn"):
                art.face_mesh(p, self.skin,
                              lambda x, y: (frame.left() + x * frame.width(), frame.top() + y * frame.height()),
                              .45 * self.shown)
        if self.stage == "done":
            shade = QColor(T["bg"])
            shade.setAlphaF(.55 * self.ready)
            p.fillPath(drop.path(), shade)
        p.restore()

    def ring(self, p, centre, radius):
        p.save()
        idle = QColor(T["mu"])
        idle.setAlpha(90)
        ok, accent = QColor(T["ok"]), QColor(T["ac"])
        wave = self.ready if self.stage == "done" else 0.0
        drop = self.form()[0]
        for i in range(enroll.TICKS):
            angle = i / enroll.TICKS * 2 * math.pi
            near = max(0.0, 1 - abs((angle - self.glow[0] + math.pi) % (2 * math.pi) - math.pi) / .6) * self.glow[1]
            grow = self.grow[i]
            length = 11 + 11 * grow + 7 * near + 5 * math.sin(math.pi * wave) * grow
            colour = QColor(*(int(a + (b - a) * grow) for a, b in zip(idle.getRgb(), ok.getRgb())))
            if near > .05 and grow < .5:
                colour = QColor(*(int(a + (b - a) * near) for a, b in zip(colour.getRgb(), accent.getRgb())))
            p.setPen(QPen(colour, 3.4, Qt.SolidLine, Qt.RoundCap))
            at, out = drop.edge(angle, 10)
            p.drawLine(at, at + out * length)
        if self.stage == "front" and self.arc > .01:             # пока смотришь прямо, круг обводится
            p.setPen(QPen(accent, 3, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            steps = max(int(120 * min(self.arc, 1.0)), 1)
            line = QPainterPath(drop.edge(-math.pi / 2, 3)[0])
            for n in range(1, steps + 1):
                line.lineTo(drop.edge(-math.pi / 2 + 2 * math.pi * min(self.arc, 1.0) * n / steps, 3)[0])
            p.drawPath(line)
        angle = self.missing() if self.stage == "turn" else None
        idle_for = self.ticked - self.moved
        if angle is not None and idle_for > 1.6:                 # застрял: стрелка, куда ещё повернуть
            push = 4 * math.sin(self.ticked * 5)
            alpha = min((idle_for - 1.6) * 2, 1.0)
            colour = QColor(accent)
            colour.setAlphaF(alpha)
            p.setPen(QPen(colour, 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            tip, out = drop.edge(angle, 46 + push)
            x, y = out.x(), out.y()
            for side in (-1, 1):
                p.drawLine(tip, tip + QPointF(-10 * x - y * 9 * side, -10 * y + x * 9 * side))
        p.restore()

    def tickmark(self, p, centre, radius):
        k = min(self.ready * 1.4, 1.0)
        points = [QPointF(centre.x() + radius * x, centre.y() + radius * y) for x, y in ((-.28, .02), (-.07, .22), (.3, -.19))]
        path = QPainterPath(points[0])
        first = min(k * 2, 1.0)
        path.lineTo(points[0] + (points[1] - points[0]) * first)
        if k > .5:
            path.lineTo(points[1] + (points[2] - points[1]) * (k * 2 - 1))
        p.save()
        p.setPen(QPen(QColor(T["ok"]), 10, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.restore()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.quit()
        else:
            super().keyPressEvent(event)

    def shutdown(self):
        if not self.listening:
            return
        self.listening = False
        self.clock.stop()
        self.shine.off()
        for signal, slot in ((self.engine.seen, self.seen), (self.engine.broke, self.broke),
                             (self.engine.changed, self.switched)):
            signal.disconnect(slot)
        if self.engine.brain is not None:
            self.engine.brain.hush = False
        if self.stage != "done":
            self.engine.cancel_enroll()

    def quit(self):
        if self.listening:
            self.shutdown()
            self.closed()
