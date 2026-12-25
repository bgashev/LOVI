"""«Свет»: этим компьютером управляют с другого. Сверху зажигается тонкая полоска света, на месте переключателя
проступают слова, по краю окна мягкое свечение. Окно спрятано, значит об этом скажет плашка в углу экрана."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QLinearGradient, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..hotkey.hud import Over
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, WINDOW, animate
from . import catalog
from .service import word

STAY = 2400          # мс: столько рамка горит после последнего действия
LONGEST, SHORTEST = 270, 150        # длиннее строка режется многоточием, а короче этого не сжимается
LEFT = Qt.AlignLeft | Qt.AlignVCenter


def device(service, ident):
    """Каким словом назвать того, кто управляет: просто устройство, без имени хозяина."""
    one = service.devices.get(ident or "")
    if one is None:
        return "Другое устройство"
    return word(one.kind, one.os)


def told(service, key, value):
    """(что случилось, значок, где это видно в окне). None — показывать нечего: экран гаснет или заблокирован."""
    if key in ("sleep", "lock"):
        return None
    if key == "hk":
        one = service.hotkeys().find(str(value))
        return f"запустил «{one['name']}»" if one else "запустил сценарий", "bolt", "jobs"
    minutes = max(1, min(720, int(value))) if key == "set" else 1
    return {"vid": ("качаю видео", "down", "jobs"), "snd": ("качаю звук", "down", "jobs"), "min": ("делаю минус", "mic", "jobs"), "txt": ("расшифровываю речь", "text", "jobs"),
            "tor": ("добавил торрент", "down", "jobs"), "web": ("открыл сайт", "globe", ""), "buf": ("положил текст в буфер", "clip", ""), "msg": ("прислал записку", "ask", ""),
            "set": (f"выключусь через {catalog.span(minutes)}", "moon", "off"), "off": ("выключусь через минуту", "moon", "off"),
            "after": ("доделаю и выключусь" if service.after else "не буду выключаться", "moon", "off"), "stop": ("отменил выключение", "moon", "off"),
            "mute": ("выключил звук" if service.muted else "вернул звук", "vol", ""), "drop": ("отменил дело", "x", "jobs"), "update": ("обновляюсь", "again", "update")}.get(key)


class Words:
    """«☾ MacBook выключусь через 1 ч». Тесно — вместо слова «MacBook» его значок в конце."""

    def __init__(self, who, line, icon):
        self.who, self.line, self.icon = who, line, icon
        size = QFontMetricsF(face(13, 700))
        self.line_wide = min(float(LONGEST), size.horizontalAdvance(line) + 2)
        self.who_wide = size.horizontalAdvance(who) + 2

    def wide(self, short):
        return 8 + 16 + 8 + (min(self.line_wide, SHORTEST) if short else self.line_wide) + 8 + (16 if short else self.who_wide) + 8

    def paint(self, p, box):
        short = box.width() < self.wide(False) - 2
        rest = self.wide(short) - (min(self.line_wide, SHORTEST) if short else self.line_wide)
        line = min(self.line_wide, max(SHORTEST, box.width() - rest))
        x = box.center().x() - (rest + line) / 2 + 8
        y, middle = box.center().y(), box.center().y() - 8
        art.sign(p, self.icon, QRectF(x, middle, 16, 16), T["ac"], 2.2)
        x += 24
        if not short:
            text(p, QRectF(x, y - 11, self.who_wide, 22), self.who, 13, T["mu"], 700, align=LEFT)
            x += self.who_wide + 8
        text(p, QRectF(x, y - 11, line, 22), self.line, 13, T["fg"], 700, align=LEFT, elide=True)
        if short:
            art.sign(p, "laptop" if self.who in ("MacBook", "Ноутбук") else "pc", QRectF(x + line + 8, middle, 16, 16), T["mu"])


class Edge(QWidget):
    """Свет поверх окна программы. Мышь его не видит, работать не мешает. Слова говорит переключатель в шапке:
    место им отводит она сама, поэтому соседи расступаются, а не накрываются."""

    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.host, self.t, self.beam = host, 0.0, 0.0
        self.line, self.words, self.anims, self.mouth = "", None, {}, None
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(STAY)
        self.rest.timeout.connect(self.leave)
        self.corner = None
        self.hide()

    # --- показать ---
    def tell(self, who, line, icon):
        self.line = f"{who}: {line}"
        host = self.host
        if not host.isVisible() or host.isMinimized():
            self.corner = self.corner or Corner()
            return self.corner.tell(who, line, icon)
        self.words = Words(who, line, icon)
        switch = getattr(host, "switch", None)
        self.mouth = switch if switch is not None and switch.isVisible() else None
        self.setGeometry(host.rect())
        self.show()
        self.raise_()
        if hasattr(host, "raise_chrome"):            # свет ложится под кнопки шапки, а не на них
            host.raise_chrome()
        self.setAccessibleName(self.line)
        if self.mouth is not None:
            self.mouth.say(self.words)
        self.beam = self.beam if self.t > .5 else 0.0
        self.go("t", 1.0, 420)
        self.go("beam", 1.0, 760)
        self.rest.start()

    def leave(self):
        if self.mouth is not None:
            self.mouth.say(None)
        self.go("t", 0.0, 520, QEasingCurve.InOutCubic, self.hide)

    def go(self, name, to, ms, curve=QEasingCurve.OutCubic, done=None):
        halt(self.anims.get(name))
        self.anims[name] = animate(self, getattr(self, name), to, ms, lambda v: (setattr(self, name, v), self.update()), curve, done)

    # --- вид ---
    def paintEvent(self, _):
        if self.size() != self.host.size():          # окно растянули, пока свет горит
            self.setGeometry(self.host.rect())
        p = painter(self)
        box, radius = QRectF(self.rect()), WINDOW["radius"]
        p.setBrush(Qt.NoBrush)
        for n in range(16):                          # свечение внутрь: чем дальше от края, тем слабее
            glow = QColor(T["ac"])
            glow.setAlphaF(.075 * (1 - n / 16) ** 2 * self.t)
            p.setPen(QPen(glow, 3.4))
            by = 1.7 + n * 2.9
            p.drawRoundedRect(box.adjusted(by, by, -by, -by), max(0, radius - by), max(0, radius - by))
        rim = QColor(T["ac"])
        rim.setAlphaF(.42 * self.t)
        p.setPen(QPen(rim, 1.5))
        p.drawRoundedRect(box.adjusted(.75, .75, -.75, -.75), radius, radius)
        middle = self.mouth.geometry().center().x() if self.mouth is not None and self.mouth.isVisible() else box.center().x()
        self.light(p, float(middle), min(560.0, box.width() * .8))
        if self.mouth is None and self.words is not None:
            p.setOpacity(self.t)
            self.words.paint(p, QRectF(box.center().x() - 260, 12, 520, 30))

    def light(self, p, middle, wide):
        """Полоска у верхнего края разгорается от середины, под ней мягкий конус."""
        p.setPen(Qt.NoPen)
        p.save()
        p.translate(middle, 0)
        p.scale(wide / 2, 76)
        cone = QRadialGradient(QPointF(0, 0), 1.0)
        for at, alpha in ((0, .30), (.45, .10), (1, 0)):
            colour = QColor(T["ac"])
            colour.setAlphaF(alpha * self.t)
            cone.setColorAt(at, colour)
        p.setBrush(cone)
        p.drawEllipse(QPointF(0, 0), 1.0, 1.0)
        p.restore()
        half = wide * .43 * self.beam
        line = QLinearGradient(middle - half, 0, middle + half, 0)
        for at, alpha in ((0, 0), (.28, 1), (.72, 1), (1, 0)):
            colour = QColor(T["ac"])
            colour.setAlphaF(alpha * self.t)
            line.setColorAt(at, colour)
        p.setBrush(line)
        p.drawRect(QRectF(middle - half, 0, half * 2, 2.2))


class Corner(Over):
    """Окно LOVI спрятано: маленькая плашка в углу экрана."""
    WIDE, HIGH = 320, 74

    def __init__(self):
        super().__init__()
        self.setFixedSize(self.WIDE + 24, self.HIGH + 24)
        self.t, self.who, self.line, self.icon, self.anim = 0.0, "", "", "bolt", None
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(STAY + 600)
        self.rest.timeout.connect(lambda: self.go(0.0))

    def tell(self, who, line, icon):
        self.who, self.line, self.icon = who, line[:1].upper() + line[1:], icon
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - 6, area.bottom() - self.height() - 6)
        self.show()
        self.go(1.0)
        self.rest.start()

    def go(self, to):
        halt(self.anim)
        self.anim = animate(self, self.t, to, 300, self.put, QEasingCurve.OutCubic, None if to else self.hide)

    def put(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.t)
        box = QRectF(12, 12 + 14 * (1 - self.t), self.WIDE, self.HIGH)
        p.setPen(QPen(QColor(255, 255, 255, 34), 1))
        p.setBrush(QColor(24, 22, 20, 246))
        p.drawRoundedRect(box, 24, 24)
        tile = QRectF(box.left() + 16, box.center().y() - 21, 42, 42)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(tile, 14, 14)
        art.sign(p, self.icon, tile.adjusted(11, 11, -11, -11), "#FFFFFF")
        text(p, QRectF(tile.right() + 13, box.top() + 17, box.right() - tile.right() - 28, 20), self.line, 14, "#FFFFFF", 700, align=LEFT, elide=True)
        text(p, QRectF(tile.right() + 13, box.top() + 38, box.right() - tile.right() - 28, 18), self.who, 12, "#B4ADA4", 500, align=LEFT, elide=True)
