"""«Живая рамка»: этим компьютером управляют с другого. Край окна загорается, сверху язычок с устройством,
а место, где что-то поменялось, подсвечено. Окно спрятано, значит об этом скажет плашка в углу экрана."""
from PySide6.QtCore import QEasingCurve, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QGuiApplication, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..hotkey.hud import Over
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..widgets import T, WINDOW, animate
from . import catalog

STAY = 2400          # мс: столько рамка горит после последнего действия
HIGH = 34
LEFT = Qt.AlignLeft | Qt.AlignVCenter


def device(service, ident):
    """Каким словом назвать того, кто управляет: просто устройство, без имени хозяина."""
    one = service.devices.get(ident or "")
    if one is None:
        return "Другое устройство"
    if one.os == "macOS":
        return "MacBook" if one.kind == "lap" else "Mac"
    return "Ноутбук" if one.kind == "lap" else "Компьютер"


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


class Edge(QWidget):
    """Рамка поверх окна программы. Мышь её не видит, работать не мешает."""

    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.host, self.t, self.drop, self.ring = host, 0.0, 0.0, 0.0
        self.line, self.icon, self.target, self.anims = "", "bolt", None, {}
        self.rest = QTimer(self)
        self.rest.setSingleShot(True)
        self.rest.setInterval(STAY)
        self.rest.timeout.connect(self.leave)
        self.corner = None
        self.hide()

    # --- показать ---
    def tell(self, who, line, icon, target=None):
        self.line, self.icon = f"{who}: {line}", icon
        host = self.host
        if not host.isVisible() or host.isMinimized():
            self.corner = self.corner or Corner()
            return self.corner.tell(who, line, icon)
        self.target = target if target is not None and target.isVisible() else None
        self.setGeometry(host.rect())
        self.show()
        self.raise_()
        self.setAccessibleName(self.line)
        self.go("t", 1.0, 260)
        self.go("drop", 1.0, 360)
        self.ring = 0.0
        self.go("ring", 1.0, 1100, QEasingCurve.OutCubic)
        self.rest.start()

    def leave(self):
        self.go("drop", 0.0, 260, QEasingCurve.InCubic)
        self.go("t", 0.0, 420, QEasingCurve.InOutCubic, self.hide)

    def go(self, name, to, ms, curve=QEasingCurve.OutCubic, done=None):
        halt(self.anims.get(name))
        self.anims[name] = animate(self, getattr(self, name), to, ms, lambda v: (setattr(self, name, v), self.update()), curve, done)

    # --- вид ---
    def paintEvent(self, _):
        if self.size() != self.host.size():          # окно растянули, пока рамка горит
            self.setGeometry(self.host.rect())
        p = painter(self)
        box, radius, ink = QRectF(self.rect()), WINDOW["radius"], QColor(T["ac"])
        for n in range(14):                          # свечение внутрь: чем дальше от края, тем слабее
            glow = QColor(ink)
            glow.setAlphaF(.17 * (1 - n / 14) ** 2 * self.t)
            p.setPen(QPen(glow, 3))
            by = 2.5 + n * 2.6
            p.drawRoundedRect(box.adjusted(by, by, -by, -by), max(0, radius - by), max(0, radius - by))
        ink.setAlphaF(self.t)
        p.setPen(QPen(ink, 3))
        p.drawRoundedRect(box.adjusted(1.5, 1.5, -1.5, -1.5), max(0, radius - 1.5), max(0, radius - 1.5))
        if self.target is not None and self.ring < 1:
            place = QRectF(self.target.rect()).translated(self.target.mapTo(self.host, QPoint(0, 0)))
            by = 3 + 9 * self.ring
            ring = QColor(T["ac"])
            ring.setAlphaF((1 - self.ring) * self.t)
            p.setPen(QPen(ring, 2.5))
            place = place.adjusted(-by, -by, by, by)
            p.drawRoundedRect(place, min(place.height() / 2, 24), min(place.height() / 2, 24))
        self.tongue(p, box)

    def tongue(self, p, box):
        item = face(13, 700)
        wide = min(box.width() - 80, QFontMetricsF(item).horizontalAdvance(self.line) + 62)
        top = -HIGH * (1 - self.drop)
        plate = QRectF(box.center().x() - wide / 2, top, wide, HIGH)
        path = QPainterPath()
        path.addRoundedRect(plate.adjusted(0, -20, 0, 0), 17, 17)
        p.save()
        p.setClipRect(box)
        p.fillPath(path, QColor(T["ac"]))
        art.sign(p, self.icon, QRectF(plate.left() + 18, plate.center().y() - 9, 18, 18), "#FFFFFF")
        text(p, plate.adjusted(44, 0, -14, 0), self.line, 13, "#FFFFFF", 700, align=LEFT, elide=True)
        p.restore()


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
