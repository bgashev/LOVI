"""Свои значки пульта: одинаковые на Windows и Mac, без эмодзи и шрифтовых символов."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton

from ..studio import face
from ..toolparts import painter
from ..widgets import T


def _poly(points, close=True):
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    if close:
        path.closeSubpath()
    return path


def draw(p, kind, box, color):
    """Значок kind в квадрате box (рисуется в сетке 24×24)."""
    p.save()
    p.translate(box.topLeft())
    p.scale(box.width() / 24, box.height() / 24)
    pen = QPen(QColor(color), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

    def line(*points):
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(_poly(points, False))

    def fill(*points):
        p.setPen(pen)
        p.setBrush(QColor(color))
        p.drawPath(_poly(points))

    if kind == "scan":
        for x, y in ((0, 0), (1, 0), (1, 1), (0, 1)):
            a, b = 4 + 16 * x, 4 + 16 * y
            dx, dy = (4 if not x else -4), (4 if not y else -4)
            line((a, b + dy), (a, b), (a + dx, b))
        line((7, 12), (17, 12))
    elif kind == "play":
        fill((8, 5), (19, 12), (8, 19))
    elif kind == "pause":
        fill((7, 6), (9, 6), (9, 18), (7, 18))
        fill((15, 6), (17, 6), (17, 18), (15, 18))
    elif kind in ("prev", "next"):
        if kind == "prev":
            p.translate(24, 0)
            p.scale(-1, 1)
        fill((6.2, 6.8), (14.6, 12), (6.2, 17.2))
        line((18.6, 6.4), (18.6, 17.6))
    elif kind == "tone":                       # рояльная волна с ручкой: звук, который настраивают
        line((4, 14), (4, 10))
        line((8, 17), (8, 7))
        line((12, 20), (12, 4))
        line((16, 16), (16, 8))
        line((20, 13), (20, 11))
    elif kind == "loop":                       # две дуги со стрелками, углы скруглены
        path = QPainterPath(QPointF(3.6, 11.4))
        path.cubicTo(3.6, 8.4, 5.6, 6.6, 8.4, 6.6)
        path.lineTo(19.6, 6.6)
        path.moveTo(20.4, 12.6)
        path.cubicTo(20.4, 15.6, 18.4, 17.4, 15.6, 17.4)
        path.lineTo(4.4, 17.4)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        line((16.8, 3.6), (19.8, 6.6), (16.8, 9.6))
        line((7.2, 14.4), (4.2, 17.4), (7.2, 20.4))
    elif kind in ("in", "out"):
        line((7, 12), (17, 12))
        if kind == "in":
            line((12, 7), (12, 17))
    elif kind == "fit":
        line((4, 9), (4, 5), (8, 5))
        line((16, 5), (20, 5), (20, 9))
        line((20, 15), (20, 19), (16, 19))
        line((8, 19), (4, 19), (4, 15))
    elif kind == "move":
        line((4, 17), (9, 17), (15, 7), (20, 7))
        line((17, 4), (20, 7), (17, 10))
    elif kind == "voice":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        p.drawArc(QRectF(6, 5, 12, 13), 180 * 16, 180 * 16)
        line((12, 18), (12, 21))
        line((4, 4), (20, 20))
    elif kind == "doc":
        line((7, 3), (14, 3), (18, 7), (18, 21), (7, 21), (7, 3))
        line((9, 12), (15, 12))
        line((9, 16), (15, 16))
    elif kind == "mic":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        p.drawArc(QRectF(6, 5, 12, 13), 180 * 16, 180 * 16)
        line((12, 18), (12, 21))
    elif kind == "rec":                        # точка в кольце: запись, а не просто точка
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(3.6, 3.6, 16.8, 16.8))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(8, 8, 8, 8))
    elif kind == "mix":                        # три фейдера: ручки сплошные, дорожка у ручки прервана
        for x, y in ((5.4, 14.6), (12, 8), (18.6, 12.8)):
            line((x, 3.8), (x, y - 4.2))
            line((x, y + 4.2), (x, 20.2))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(x - 2.9, y - 1.9, 5.8, 3.8), 1.9, 1.9)
    elif kind == "metro":                      # пирамидка с маятником и грузиком
        path = QPainterPath(QPointF(9.3, 4.6))
        path.cubicTo(9.6, 3.6, 10.2, 3.2, 11, 3.2)
        path.lineTo(13, 3.2)
        path.cubicTo(13.8, 3.2, 14.4, 3.6, 14.7, 4.6)
        path.lineTo(18.5, 18.3)
        path.cubicTo(18.9, 19.8, 18.1, 20.8, 16.6, 20.8)
        path.lineTo(7.4, 20.8)
        path.cubicTo(5.9, 20.8, 5.1, 19.8, 5.5, 18.3)
        path.closeSubpath()
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        line((6.8, 16), (17.2, 16))
        line((11.4, 15.6), (18.6, 5.8))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(13.6, 7.6, 4.6, 4.6))
    elif kind == "notes":
        p.setPen(pen)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(4, 15, 6, 4.5))
        p.drawEllipse(QRectF(14, 13, 6, 4.5))
        line((10, 17), (10, 6), (20, 4), (20, 15))
    elif kind == "back":
        line((19, 12), (5, 12))
        line((11, 6), (5, 12), (11, 18))
    elif kind == "file":
        line((4, 19), (4, 5), (10, 5), (12, 8), (20, 8), (20, 19), (4, 19))
    elif kind in ("undo", "redo"):
        if kind == "redo":
            p.translate(24, 0)
            p.scale(-1, 1)
        line((8, 5), (4, 9), (8, 13))
        path = QPainterPath(QPointF(4, 9))
        path.lineTo(14, 9)
        path.cubicTo(22, 9, 22, 19, 14, 19)
        path.lineTo(10, 19)
        p.drawPath(path)
    elif kind in ("up", "down"):
        if kind == "down":
            p.translate(0, 24)
            p.scale(1, -1)
        line((12, 19), (12, 5))
        line((6, 11), (12, 5), (18, 11))
    elif kind == "bin":
        line((5, 7), (19, 7))
        line((9, 7), (10, 4), (14, 4), (15, 7))
        line((7, 7), (8, 20), (16, 20), (17, 7))
    elif kind == "hands":
        line((4, 9), (18, 9), (14, 5))
        line((20, 15), (6, 15), (10, 19))
    elif kind == "tune":
        line((4, 8), (12, 8))
        line((17, 8), (20, 8))
        line((14.5, 5.5), (14.5, 10.5))
        line((4, 16), (7, 16))
        line((12, 16), (20, 16))
        line((9.5, 13.5), (9.5, 18.5))
    elif kind == "mix":                  # три ползунка
        for x, y in ((6, 14), (12, 8), (18, 15)):
            line((x, 4), (x, y - 3))
            line((x, y + 3), (x, 20))
            line((x - 2.4, y), (x + 2.4, y))
    elif kind == "hall":                 # сцена с занавесом
        line((3, 5), (21, 5))
        line((5, 5), (5.6, 10), (4, 16))
        line((19, 5), (18.4, 10), (20, 16))
        line((9, 5), (8.6, 9), (5.6, 12))
        line((15, 5), (15.4, 9), (18.4, 12))
        line((3, 19), (21, 19))
    elif kind in ("zoomin", "zoomout"):
        p.drawEllipse(QRectF(4, 4, 12.5, 12.5))
        line((15, 15), (20, 20))
        line((7.6, 10.25), (12.9, 10.25))
        if kind == "zoomin":
            line((10.25, 7.6), (10.25, 12.9))
    elif kind == "sun":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(8, 8, 8, 8))
        for a, b in (((12, 2.5), (12, 4.5)), ((12, 19.5), (12, 21.5)), ((2.5, 12), (4.5, 12)), ((19.5, 12), (21.5, 12)),
                     ((5.3, 5.3), (6.7, 6.7)), ((17.3, 17.3), (18.7, 18.7)), ((5.3, 18.7), (6.7, 17.3)), ((17.3, 6.7), (18.7, 5.3))):
            line(a, b)
    elif kind == "moon":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        path = QPainterPath(QPointF(19.5, 14.5))
        path.cubicTo(12, 17.5, 6.5, 11, 9.5, 4.5)
        path.cubicTo(1, 8, 3, 20, 12, 20)
        path.cubicTo(15.5, 20, 18.3, 18, 19.5, 14.5)
        p.drawPath(path)
    elif kind in ("mark_a", "mark_b"):              # скобка и полоска, к которой она встаёт
        way = 1 if kind == "mark_a" else -1
        at = lambda x: 12 + (x - 12) * way
        line((at(11), 4), (at(6), 4), (at(6), 20), (at(11), 20))
        line((at(19), 12), (at(11), 12))
        line((at(14), 9), (at(11), 12), (at(14), 15))
    elif kind == "stop":
        fill((7, 7), (17, 7), (17, 17), (7, 17))
    elif kind in ("keep", "cut"):
        if kind == "keep":
            line((8, 4), (4, 4), (4, 20), (8, 20))
            line((16, 4), (20, 4), (20, 20), (16, 20))
            for x, tall in ((9, 3), (12, 6), (15, 3)):
                line((x, 12 - tall), (x, 12 + tall))
        else:
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(3.5, 14, 6, 6))
            p.drawEllipse(QRectF(14.5, 14, 6, 6))
            line((8.5, 15), (17, 4))
            line((15.5, 15), (7, 4))
    elif kind == "silence":
        line((3, 12), (3.5, 12))
        for x, tall in ((9, 4), (12, 7), (15, 4)):
            line((x, 12 - tall), (x, 12 + tall))
        line((20.5, 12), (21, 12))
        line((3, 5), (6, 5))
        line((18, 19), (21, 19))
    elif kind == "level":
        for x, top in ((5, 9), (10, 9), (15, 9), (20, 9)):
            line((x, top), (x, 19))
        line((3, 5), (21, 5))
    elif kind == "mono":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(4, 4, 16, 16))
        p.drawEllipse(QRectF(10.5, 10.5, 3, 3))
    elif kind == "wave":
        for x, tall in ((4, 3), (8, 7), (12, 4), (16, 8), (20, 3)):
            line((x, 12 - tall), (x, 12 + tall))
    elif kind == "phone":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(7, 3, 10, 18), 3, 3)
        line((11, 18), (13, 18))
    elif kind == "near":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(QRectF(9, 9, 11, 11), 2, 2)
        line((15, 5), (5, 5), (4, 6), (4, 15))
    elif kind == "bolt":
        fill((13, 3.5), (6, 13.5), (11, 13.5), (10, 20.5), (18, 10), (13, 10))
    elif kind == "aim":
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QRectF(5, 5, 14, 14))
        p.drawEllipse(QRectF(11, 11, 2, 2))
        for a, b in (((12, 2), (12, 5)), ((12, 19), (12, 22)), ((2, 12), (5, 12)), ((19, 12), (22, 12))):
            line(a, b)
    elif kind == "check":
        line((5, 13), (10, 18), (19, 7))
    elif kind in ("pdf", "export"):
        line((12, 4), (12, 15))
        line((7, 11), (12, 16), (17, 11))
        line((5, 20), (19, 20))
    p.restore()


class IconButton(QAbstractButton):
    """Кнопка со своим значком и, если нужно, подписью. kind: soft, ghost или go."""

    def __init__(self, icon, text="", slot=None, look="ghost", parent=None):
        super().__init__(parent)
        self.icon_name, self.look, self.on = icon, look, False
        self.compact = False   # только значок, хотя подпись есть
        self.corner = None     # скругление: без него капсула
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        if slot:
            self.clicked.connect(lambda _=False: slot())

    def set_icon(self, name):
        if name != self.icon_name:
            self.icon_name = name
            self.update()

    def set_on(self, on):
        self.on = on
        self.update()

    def sizeHint(self):
        if not self.text():
            return QSize(52, 52) if self.look == "go" else QSize(44, 44)
        wide = QFontMetricsF(face(13, 700)).horizontalAdvance(self.text())
        return QSize(int(wide) + (28 if not self.icon_name else 54), 44)

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() and self.isEnabled()
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.look == "flat":   # кнопка внутри общей плашки: без заливки, включённая — матовая белая
            fill = QColor(T["card"]) if hot or self.on else QColor(0, 0, 0, 0)
            ink = QColor(T["fg"] if self.isEnabled() else T["mu"])
        elif self.look == "go":
            fill, ink = QColor(T["ac2" if hot else "ac"]), QColor(T["on"])
        elif self.on:
            fill, ink = QColor(T["ac"]), QColor(T["on"])
        else:
            fill, ink = QColor(T["soft"]), QColor(T["fg"] if self.isEnabled() else T["mu"])
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else
                 QPen(QColor(T["ac"]), 1.2) if hot and self.look != "go" else Qt.NoPen)
        p.setBrush(fill)
        round_ = self.corner or rect.height() / 2
        p.drawRoundedRect(rect, round_, round_)
        size = 22 if self.look == "go" else 20
        if self.text() and not self.icon_name:      # только подпись: по центру
            p.setPen(ink)
            p.setFont(face(13, 700))
            p.drawText(QRectF(self.rect()), Qt.AlignCenter, self.text())
        elif self.text() and not self.compact:
            draw(p, self.icon_name, QRectF(15, (self.height() - 18) / 2, 18, 18), ink)
            p.setPen(ink)
            p.setFont(face(13, 700))
            p.drawText(QRectF(40, 0, self.width() - 44, self.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, self.text())
        else:
            draw(p, self.icon_name, QRectF((self.width() - size) / 2, (self.height() - size) / 2,
                                           size, size), ink)


def glass(p, rect, glyph, tone=None):
    """Самостоятельная стеклянная иллюстрация: матовая панель со значком, без шара за ней."""
    from ..voiceparts import cool
    dark = QColor(T["bg"]).lightness() < 128
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    for grow, alpha in ((4, 6), (2.5, 9), (1, 12)):
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(rect.adjusted(-grow, -grow + 3, grow, grow + 3), 15 + grow, 15 + grow)
    top, low = QColor(T["card"]), QColor(cool())
    low = QColor(*(round((a + b) / 2) for a, b in zip(top.getRgb()[:3], low.getRgb()[:3])))
    from PySide6.QtGui import QLinearGradient
    fade = QLinearGradient(rect.topLeft(), rect.bottomRight())
    fade.setColorAt(0, top if not dark else QColor(T["soft"]))
    fade.setColorAt(1, low if not dark else QColor(T["card"]))
    p.setBrush(fade)
    p.drawRoundedRect(rect, 15, 15)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 40 if dark else 230), 1))
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), 15, 15)
    size = rect.width() * .5
    draw(p, glyph, QRectF(rect.center().x() - size / 2, rect.center().y() - size / 2, size, size),
         QColor(tone or T["fg"]))
    p.restore()
