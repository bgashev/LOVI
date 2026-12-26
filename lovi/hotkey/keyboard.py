"""Раздел «Мои клавиши»: что уже делает каждая клавиша и какие ещё свободны. Сверху сказано, зачем он, справа список
своих сочетаний: наведи, и клавиатура покажет, где они. Ctrl, Alt, Shift и Win нажимаются прямо на ней."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..dictate import keys
from ..studio import face, text
from ..widgets import T, reduced_motion
from . import art
from .board import blend
from .hud import tinted

ROWS = ([("F" + str(n), 1.0) for n in range(1, 13)], [(c, 1.0) for c in "1234567890"], [(c, 1.0) for c in "QWERTYUIOP"], [(c, 1.0) for c in "ASDFGHJKL"],
        [("shift", 1.7), *((c, 1.0) for c in "ZXCVBNM"), ("shift2", 1.7)], [("ctrl", 1.5), ("win", 1.3), ("alt", 1.5), ("SPACE", 5.0), ("alt2", 1.5), ("ctrl2", 1.5)])
RUS = dict(zip("QWERTYUIOPASDFGHJKLZXCVBNM", "ЙЦУКЕНГШЩЗФЫВАПРОЛДЯЧСМИТЬ"))
NAMES = {name: label for name, (label, _) in keys.MODS.items()}
# эти сочетания уже держит сама Windows или ими пользуются в каждой программе
SYSTEM = {"ctrl": set("CVXZASNOPFWTY"), "alt": {"F4", "SPACE"}, "win": set("LDERTISXVAGHKPQUWZN") | {"SPACE"}, "ctrl+shift": set("NTVSZ"), "ctrl+alt": set()}


class Keyboard(QWidget):
    open = Signal(str)              # сценарий на этой клавише
    free = Signal(str)              # свободная клавиша: сочетание для нового

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service, self.mods = service, ["ctrl", "alt"]
        self.over, self.state, self.goal = None, {}, {}
        self.row, self.slid = None, 0.0        # строка списка под мышью и прокрутка списка
        self.setMouseTracking(True)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.beat)
        service.changed.connect(self.update)

    def held(self):
        """Что зажато на картинке: своё или то, что нужно сценарию под мышью."""
        one = self.row and self.service.find(self.row)
        return [m for m in one["when"]["combo"].split(":", 2)[1].split("+") if m] if one else self.mods

    def layer(self):
        return "+".join(m for m in ("ctrl", "alt", "shift", "win") if m in self.held())

    # --- список своих сочетаний ---
    def mine(self):
        return [one for one in self.service.all if one["when"]["kind"] == "keys" and keys.custom(one["when"]["combo"])]

    def side(self):
        wide = max(220.0, min(300.0, self.width() * .24))
        return QRectF(self.width() - wide - 18, 18, wide, self.height() - 36)

    def rows(self):
        box = self.side()
        return [(one, QRectF(box.left() + 10, box.top() + 54 + n * 62 - self.slid, box.width() - 20, 56)) for n, one in enumerate(self.mine())]

    def window(self):
        box = self.side()
        return QRectF(box.left(), box.top() + 50, box.width(), box.height() - 60)

    def wheelEvent(self, event):
        if not self.side().contains(event.position()):
            return event.ignore()
        if self.coast is None:
            from ..coast import Coast
            self.coast = Coast(self, lambda: self.slid, self.slide_to, lambda: (0, max(0.0, len(self.mine()) * 62 - self.window().height())))
        self.coast.wheel(event, 96)

    coast = None

    def slide_to(self, value):
        self.slid = value
        self.update()

    def combo(self, name):
        return "+".join([*(NAMES[m] for m in ("ctrl", "alt", "shift", "win") if m in self.held()), "Пробел" if name == "SPACE" else name])

    def talk(self):
        """Строка под клавиатурой: что будет, если нажать."""
        name = self.over
        if self.row:
            one = self.service.find(self.row)
            return keys.label(one["when"]["combo"]), one["name"] + (". Нажми, чтобы открыть" if one["on"] else ". Сейчас выключен")
        if name is None:
            return "", f"Зажми {self.whose()} прямо здесь, потом нажми свободную клавишу и выбери, что она сделает"
        if name.rstrip("2") in NAMES:
            mod = name.rstrip("2")
            return NAMES[mod], "отпустить" if mod in self.held() else "зажать и посмотреть сочетания с ней"
        one = self.taken().get(name)
        if one:
            return self.combo(name), one["name"] + ". Нажми, чтобы открыть"
        if self.busy(name):
            return self.combo(name), "занято самой системой или программами, лучше не трогать"
        if not self.usable(name):
            return self.combo(name), f"просто буква. Сначала зажми {self.whose()}"
        return self.combo(name), "свободно. Нажми и выбери, что она сделает"

    @staticmethod
    def whose():
        """Имена клавиш на этом компьютере: у Mac они свои."""
        return "{}, {}, {} или {}".format(*(NAMES[m] for m in ("ctrl", "alt", "shift", "win")))

    def usable(self, name):
        return bool(keys.custom(f"custom:{self.layer()}:{name}"))

    def taken(self):
        """{клавиша: сценарий} для зажатых сейчас модификаторов."""
        found, mine = {}, set(self.held())
        for one in self.service.all:
            if one["when"]["kind"] == "keys" and keys.custom(one["when"]["combo"]):
                _, mods, last = one["when"]["combo"].split(":", 2)
                if set(m for m in mods.split("+") if m) == mine:
                    found[last] = one
        return found

    def boxes(self):
        """[(клавиша, место)]"""
        gap, room = 6, self.side().left() - 24 - 22             # слева клавиатура, справа список
        top, low = 96, self.height() - 92
        tall = max(30.0, min(44.0, (low - top - 5 * gap) / 6))          # клавиатура небольшая: это карта клавиш, а не тренажёр
        unit = min(50.0, (room - 11 * gap) / 12)
        out, y = [], top + max(0.0, min(48.0, (low - top - 6 * tall - 5 * gap) / 2))
        whole = 12 * unit + 11 * gap
        for row in ROWS:
            sizes = sum(size for _, size in row)
            k = (whole - gap * (len(row) - 1)) / sizes if len(row) in (6, 9, 12) else unit * 1.06
            wide = k * sizes + gap * (len(row) - 1)
            x = 24 + (room - wide) / 2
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
        at = event.position()
        row = next((one["id"] for one, box in self.rows() if box.contains(at)), None) if self.window().contains(at) else None
        name = None if row else self.hit(at)
        if (name, row) != (self.over, self.row):
            self.over, self.row = name, row
            self.setCursor(Qt.PointingHandCursor if name or row else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.over = self.row = None
        self.update()

    def busy(self, name):
        return name in SYSTEM.get(self.layer(), ())

    def mousePressEvent(self, event):
        if self.row:
            return self.open.emit(self.row)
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
        taken, usable, held = self.taken(), bool(self.held()), self.held()
        left = Qt.AlignLeft | Qt.AlignVCenter
        end = self.side().left() - 24
        text(p, QRectF(28, 20, end - 28, 32), "Что делает каждая клавиша", 21, T["fg"], 800, True, left)
        text(p, QRectF(28, 53, end - 28, 22), "Цветные уже работают на тебя в любой программе, серые свободны и ждут дела", 13.5, T["mu"], 500, align=left, elide=True)
        for name, box in self.boxes():
            mod = name.rstrip("2") if name.rstrip("2") in NAMES else None
            one = taken.get(name)
            lit = self.to(("o", name), 1.0 if self.over == name else 0.0)
            on = self.to(("n", name), 1.0 if mod in held and mod else 0.0)
            full = self.to(("f", name), 1.0 if one else 0.0)
            body = QRectF(box).translated(0, -2 * lit)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["card"], "#000000", .22))
            p.drawRoundedRect(box.translated(0, 3), 10, 10)
            p.setBrush(blend(blend(T["soft"], T["fg"], .08 * lit), T["ac"], max(on, .30 * full * (1 if one and one["on"] else .4))))
            p.drawRoundedRect(body, 10, 10)
            if self.over == name and one:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["ac"]), 1.6))
                p.drawRoundedRect(body, 10, 10)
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
        self.paint_talk(p, end)
        self.paint_side(p)

    def paint_talk(self, p, end):
        """Под клавиатурой: что будет от нажатия и что значат цвета."""
        left = Qt.AlignLeft | Qt.AlignVCenter
        under = self.boxes()[-1][1].bottom()                      # подсказка держится клавиатуры, а не дна экрана
        y, x = min(self.height() - 76.0, under + 26), 28.0
        combo, words = self.talk()
        if combo:
            wide = QFontMetricsF(face(13, 700)).horizontalAdvance(combo) + 24
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["card"], T["ac"], .22))
            p.drawRoundedRect(QRectF(x, y, wide, 28), 14, 14)
            text(p, QRectF(x, y, wide, 28), combo, 13, T["fg"], 700)
            x += wide + 10
        text(p, QRectF(x, y, end - x, 28), words, 13.5, T["fg"] if combo else T["mu"], 600, align=left, elide=True)
        x, y = 28.0, min(self.height() - 38.0, under + 64)
        for ink, words in ((blend(T["soft"], T["ac"], .30), "твой сценарий"), (blend(T["soft"], T["fg"], .10), "свободна"), (None, "занята системой")):
            p.setPen(Qt.NoPen if ink is not None else QPen(tinted(T["mu"], .6), 1.4))
            p.setBrush(ink if ink is not None else Qt.NoBrush)
            p.drawRoundedRect(QRectF(x, y + 2, 14, 14), 5, 5)
            text(p, QRectF(x + 21, y, 140, 18), words, 12, T["mu"], 600, align=left)
            x += 21 + QFontMetricsF(face(12, 600)).horizontalAdvance(words) + 22

    def paint_side(self, p):
        left, box, mine = Qt.AlignLeft | Qt.AlignVCenter, self.side(), self.mine()
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["card"], T["soft"], .55))
        p.drawRoundedRect(box, 20, 20)
        art.sign(p, "key", QRectF(box.left() + 18, box.top() + 19, 17, 17), T["ac"], 2)
        text(p, QRectF(box.left() + 44, box.top() + 14, box.width() - 90, 27), "Твои сочетания", 15, T["fg"], 700, align=left)
        if not mine:
            p.setFont(face(13, 500))
            p.setPen(QColor(T["mu"]))
            return p.drawText(QRectF(box.left() + 18, box.top() + 54, box.width() - 36, box.height() - 70), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap,
                              "Пока ни одного. Нажми свободную клавишу слева, выбери действие, и оно появится здесь: скачать ролик, открыть папку, вставить готовый текст.")
        text(p, QRectF(box.right() - 52, box.top() + 14, 34, 27), str(len(mine)), 14, T["mu"], 700, align=Qt.AlignRight | Qt.AlignVCenter)
        p.save()
        p.setClipRect(self.window())
        for one, row in self.rows():
            if not row.intersects(self.window()):
                continue
            lit = self.to(("r", one["id"]), 1.0 if self.row == one["id"] else 0.0)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(blend(T["card"], T["soft"], .55), T["ac"], .16 * lit))
            p.drawRoundedRect(row, 15, 15)
            plate = QRectF(row.left() + 9, row.top() + 11, 34, 34)
            p.setBrush(blend(T["soft"], T["ac"], .3 if one["on"] else 0))
            p.drawRoundedRect(plate, 11, 11)
            art.sign(p, one["icon"], plate.adjusted(8.5, 8.5, -8.5, -8.5), T["fg" if one["on"] else "mu"], 2)
            room = row.width() - 62
            text(p, QRectF(row.left() + 53, row.top() + 9, room, 20), one["name"], 13.5, T["fg" if one["on"] else "mu"], 600, align=left, elide=True)
            text(p, QRectF(row.left() + 53, row.top() + 29, room, 18), keys.label(one["when"]["combo"]) + ("" if one["on"] else ", выключен"), 12, T["mu"], 500, align=left, elide=True)
        p.restore()
