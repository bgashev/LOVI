"""Раздел «Клавиатура»: где какой сценарий живёт и какие клавиши ещё свободны. Ctrl, Alt, Shift и Win нажимаются
прямо на ней, и клавиатура показывает сценарии для этого набора."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..dictate import keys
from ..studio import text
from ..widgets import T, reduced_motion
from . import art
from .board import blend
from .hud import tinted

ROWS = ([("F" + str(n), 1.0) for n in range(1, 13)], [(c, 1.0) for c in "1234567890"], [(c, 1.0) for c in "QWERTYUIOP"], [(c, 1.0) for c in "ASDFGHJKL"],
        [("shift", 1.7), *((c, 1.0) for c in "ZXCVBNM"), ("shift2", 1.7)], [("ctrl", 1.5), ("win", 1.3), ("alt", 1.5), ("SPACE", 5.0), ("alt2", 1.5), ("ctrl2", 1.5)])
RUS = dict(zip("QWERTYUIOPASDFGHJKLZXCVBNM", "ЙЦУКЕНГШЩЗФЫВАПРОЛДЯЧСМИТЬ"))
NAMES = {"ctrl": "Ctrl", "alt": "Alt", "shift": "Shift", "win": "Win"}
# эти сочетания уже держит сама Windows или ими пользуются в каждой программе
SYSTEM = {"ctrl": set("CVXZASNOPFWTY"), "alt": {"F4", "SPACE"}, "win": set("LDERTISXVAGHKPQUWZN") | {"SPACE"}, "ctrl+shift": set("NTVSZ"), "ctrl+alt": set()}


class Keyboard(QWidget):
    open = Signal(str)              # сценарий на этой клавише
    free = Signal(str)              # свободная клавиша: сочетание для нового

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service, self.mods = service, ["ctrl", "alt"]
        self.over, self.state, self.goal = None, {}, {}
        self.setMouseTracking(True)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.beat)
        service.changed.connect(self.update)

    def layer(self):
        return "+".join(m for m in ("ctrl", "alt", "shift", "win") if m in self.mods)

    def taken(self):
        """{клавиша: сценарий} для зажатых сейчас модификаторов."""
        found, mine = {}, set(self.mods)
        for one in self.service.all:
            if one["when"]["kind"] == "keys" and keys.custom(one["when"]["combo"]):
                _, mods, last = one["when"]["combo"].split(":", 2)
                if set(m for m in mods.split("+") if m) == mine:
                    found[last] = one
        return found

    def boxes(self):
        """[(клавиша, место)]"""
        gap, tall = 8, max(34.0, min(64.0, (self.height() - 70 - 5 * 8) / 6))
        unit = min(76.0, (self.width() - 60 - 11 * gap) / 12)
        out, y = [], (self.height() - 6 * tall - 5 * gap) / 2 + 12
        whole = 12 * unit + 11 * gap
        for row in ROWS:
            sizes = sum(size for _, size in row)
            k = (whole - gap * (len(row) - 1)) / sizes if len(row) in (6, 9, 12) else unit * 1.06
            wide = k * sizes + gap * (len(row) - 1)
            x = (self.width() - wide) / 2
            for name, size in row:
                out.append((name, QRectF(x, y, k * size, tall)))
                x += k * size + gap
            y += tall + gap
        return out

    def hit(self, at):
        return next((name for name, box in self.boxes() if box.contains(at)), None)

    def beat(self):
        moving = False
        for key, goal in self.goal.items():
            now = self.state.get(key, goal)
            self.state[key] = goal if abs(goal - now) < .01 or reduced_motion() else now + (goal - now) * .25
            moving |= self.state[key] != goal
        if not moving:
            self.clock.stop()
        self.update()

    def to(self, key, goal):
        if self.goal.get(key) != goal:
            self.goal[key] = goal
            self.state.setdefault(key, goal)
            self.clock.start()
        return self.state.get(key, goal)

    def mouseMoveEvent(self, event):
        name = self.hit(event.position())
        if name != self.over:
            self.over = name
            one = self.taken().get(name)
            self.setToolTip(one["name"] if one else "Свободна: нажми, чтобы сделать сценарий" if name and name.rstrip("2") not in NAMES and not self.busy(name) else
                            "Это сочетание уже занято Windows или программами" if name and self.busy(name) else "")
            self.setCursor(Qt.PointingHandCursor if name else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def busy(self, name):
        return name in SYSTEM.get(self.layer(), ())

    def mousePressEvent(self, event):
        name = self.hit(event.position())
        if name is None:
            return
        mod = name.rstrip("2") if name.rstrip("2") in NAMES else None
        if mod:
            self.mods = [m for m in self.mods if m != mod] if mod in self.mods else [*self.mods, mod]
            return self.update()
        one = self.taken().get(name)
        if one:
            return self.open.emit(one["id"])
        combo = f"custom:{self.layer()}:{name}"
        if keys.custom(combo) and not self.busy(name):
            self.free.emit(combo)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 26, 26)
        taken, usable = self.taken(), bool(self.mods)
        for name, box in self.boxes():
            mod = name.rstrip("2") if name.rstrip("2") in NAMES else None
            one = taken.get(name)
            lit = self.to(("o", name), 1.0 if self.over == name else 0.0)
            on = self.to(("n", name), 1.0 if mod in self.mods and mod else 0.0)
            full = self.to(("f", name), 1.0 if one else 0.0)
            body = QRectF(box).translated(0, -2 * lit)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["card"], "#000000", .22))
            p.drawRoundedRect(box.translated(0, 3), 13, 13)
            p.setBrush(blend(blend(T["soft"], T["fg"], .08 * lit), T["ac"], max(on, .30 * full * (1 if one and one["on"] else .4))))
            p.drawRoundedRect(body, 13, 13)
            if self.over == name and one:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["ac"]), 1.6))
                p.drawRoundedRect(body, 13, 13)
            label = NAMES.get(mod) or ("Пробел" if name == "SPACE" else name)
            if one:
                size = min(24.0, body.height() * .46)
                art.sign(p, one["icon"], QRectF(body.center().x() - size / 2, body.center().y() - size / 2 + 4, size, size), T["fg"])
                text(p, QRectF(body.left() + 8, body.top() + 4, body.width() - 12, 14), label, 10, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignTop)
                continue
            dull = not mod and (self.busy(name) or not usable and not name.startswith("F"))
            text(p, body, label, 12, "#FFFFFF" if on > .5 else tinted(T["mu"], .38 if dull else 1), 700)
            if name in RUS and not mod:
                text(p, QRectF(body.right() - 20, body.bottom() - 18, 14, 14), RUS[name], 9, tinted(T["mu"], .3 if dull else .7), 600)
            if lit > .3 and not mod and not dull:
                art.dot(p, body.right() - 9, body.top() + 9, 3.2 * lit, T["ac"])
