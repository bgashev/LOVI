"""Плашка 3D-объекта в разговоре: «Рой» искр собирается в форму, пока объект делается,
а потом превращается во вращающийся готовый объект с кнопками «Открыть» и «Сохранить»."""
import math
import random
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QTimer, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T
from . import lens, mesh3d

WIDE, HIGH = 400, 318
SPARKS = 520


def sphere_points(count, seed=3):
    rng = np.random.default_rng(seed)
    v = rng.normal(size=(count, 3))
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def surface_points(mesh, count, seed=5):
    """Случайные точки на поверхности, в единицах «радиус 1 вокруг центра»."""
    rng = np.random.default_rng(seed)
    tri = mesh.verts[mesh.faces]
    area = np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1)
    pick = rng.choice(len(tri), size=count, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(count)), rng.random(count)
    a, b, c = 1 - r1, r1 * (1 - r2), r1 * r2
    pts = tri[pick, 0] * a[:, None] + tri[pick, 1] * b[:, None] + tri[pick, 2] * c[:, None]
    centre = (mesh.verts.max(axis=0) + mesh.verts.min(axis=0)) / 2
    pts = pts - centre
    return pts / max(float(np.linalg.norm(mesh.verts - centre, axis=1).max()), 1e-9)


class ShapeCard(QWidget):
    cancel = Signal()
    opened = Signal()
    saved = Signal()

    def __init__(self, made):
        super().__init__()
        self.made = made
        self.setFixedSize(WIDE, HIGH)
        self.state = made.get("state", "run")          # run · done · stopped · fail
        self.path = made.get("file", "")
        self.share, self.caption = float(made.get("share", 0.0)), ""
        if self.state == "run":
            self.state = "stopped"                      # из прошлого запуска: уже не идёт
        self.t0 = time.monotonic()
        rng = random.Random(9)
        self.far = np.array([[rng.uniform(-1.6, 1.6), rng.uniform(-1.2, 1.2), rng.uniform(-1, 1)]
                             for _ in range(SPARKS)])
        self.lag = np.array([rng.random() for _ in range(SPARKS)])
        self.orbit = np.array([[rng.uniform(.5, 1.5), rng.uniform(.3, 1.2), rng.uniform(0, 6.3)]
                               for _ in range(SPARKS)])
        self.tone = np.array([rng.random() for _ in range(SPARKS)])
        self.target = sphere_points(SPARKS)
        self.mesh, self.mix = None, 0.0
        if self.state == "done":
            self.load()
        self.open_btn = lens.Capsule("Открыть", self.opened.emit, "ink", height=36, wide=120)
        self.save_btn = lens.Capsule("Сохранить…", self.saved.emit, "", height=36, wide=124)
        self.stop_btn = lens.Capsule("Отменить", self.cancel.emit, "bare", height=34, wide=100)
        for button in (self.open_btn, self.save_btn, self.stop_btn):
            button.setParent(self)
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.update)
        self.layout_buttons()

    def load(self):
        try:
            self.mesh = mesh3d.load(self.path)
            self.target = surface_points(self.mesh, SPARKS)
        except (OSError, ValueError, KeyError):
            self.state, self.mesh = "fail", None

    def layout_buttons(self):
        y = HIGH - 52
        self.open_btn.move(WIDE - 16 - 120, y)
        self.save_btn.move(WIDE - 16 - 120 - 8 - 124, y)
        self.stop_btn.move(WIDE - 16 - 100, y)
        done = self.state == "done"
        self.open_btn.setVisible(done)
        self.save_btn.setVisible(done)
        self.stop_btn.setVisible(self.state == "run")

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    # --- состояния ---
    def progress(self, share, caption):
        self.state, self.share, self.caption = "run", share, caption
        self.layout_buttons()

    def finish(self, path):
        self.path, self.state, self.share = path, "done", 1.0
        self.made.update(state="done", file=path)
        self.load()
        self.layout_buttons()

    def stopped(self, error=""):
        self.state = "fail" if error else "stopped"
        self.caption = error
        self.layout_buttons()

    # --- рисунок ---
    def paintEvent(self, _):
        now = time.monotonic() - self.t0
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        lens.slab(p, self.rect(), 24)
        night = QColor(T["bg"]).lightness() < 128
        centre = QPointF(WIDE / 2, 124)
        scale = 88.0
        run, done = self.state == "run", self.state == "done"
        goal = 1.0 if done else self.share
        self.mix += (goal - self.mix) * .12
        # мягкое свечение под роем
        glow = QRadialGradient(centre, 150)
        glow.setColorAt(0, QColor(255, 92, 57, 54 if not night else 70))
        glow.setColorAt(1, QColor(255, 92, 57, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(centre, 150, 130)
        spin = now * (.9 if run else .55)
        c, s = math.cos(spin), math.sin(spin)
        tgt = self.target
        tx = tgt[:, 0] * c + tgt[:, 2] * s
        tz = tgt[:, 2] * c - tgt[:, 0] * s
        ty = tgt[:, 1]
        lock = np.clip((self.mix * 1.25 - self.lag * .75) / .3, 0, 1)
        lock = lock * lock * (3 - 2 * lock)
        ang = now * self.orbit[:, 1] + self.orbit[:, 2]
        fx = self.far[:, 0] * .55 + np.cos(ang) * self.orbit[:, 0] * .5
        fy = self.far[:, 1] * .45 + np.sin(ang * 1.2) * .42
        fz = np.sin(ang) * self.orbit[:, 0]
        x = fx + (tx - fx) * lock
        y = fy + (ty - fy) * lock
        z = fz + (tz - fz) * lock
        near = (z + 1.6) / 3.2
        order = np.argsort(z)
        accent, warm = QColor(T["ac"]), QColor("#ffb08f")
        for i in order:
            k = float(near[i])
            col = QColor(warm if self.tone[i] > .55 else accent)
            col.setAlphaF(max(.12, min(1.0, .35 + .6 * k)) * (1.0 if (run or done) else .5))
            size = (1.2 + 1.9 * k) * (1.0 + .4 * (1 - lock[i]))
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(QPointF(centre.x() + x[i] * scale, centre.y() - y[i] * scale), size, size)
        # подписи
        p.setPen(QColor(T["fg"]))
        p.setFont(font(15))
        title = {"run": "Собираю 3D-объект", "done": "Объект готов",
                 "stopped": "Остановлено", "fail": "Не получилось"}[self.state]
        p.drawText(QRectF(20, 232, WIDE - 40, 24), Qt.AlignLeft | Qt.AlignVCenter, title)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        note = {"run": f"{self.caption or 'Начинаю'} · {int(self.share * 100)} %",
                "done": Path(self.path).name if self.path else "",
                "stopped": "Можно запросить заново", "fail": self.caption or "Попробуй ещё раз"}[self.state]
        p.drawText(QRectF(20, 256, WIDE - 150 if done else WIDE - 130, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(font(12, False)).elidedText(note, Qt.ElideMiddle, WIDE - 160))
        if run:   # полоса хода тоньше волоса, как в плашках моделей
            p.setPen(Qt.NoPen)
            p.setBrush(lens.tint("fg", .1))
            p.drawRoundedRect(QRectF(20, HIGH - 14, WIDE - 40, 3), 1.5, 1.5)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(20, HIGH - 14, (WIDE - 40) * self.share, 3), 1.5, 1.5)
        p.end()
