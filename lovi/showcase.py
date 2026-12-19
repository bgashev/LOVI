"""Детали «Витрины» Конвертера: объект из матового стекла, полоса настройки и «Добавить»."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from .loader import card
from .parts import font
from .smart import halt
from .widgets import T, Segmented, animate, groove, raised

# значок формата: по умолчанию по типу файла
SIGNS = {"PNG": "layers", "TIFF": "layers", "MKV": "layers", "WEBP": "globe", "WEBM": "globe",
         "OGG": "globe", "AVIF": "star", "ICO": "star", "FLAC": "star", "PDF": "doc",
         "MP3": "wave", "OPUS": "wave", "M4A": "drop", "MOV": "film", "AVI": "film", "WAV": "film",
         "GIF": "photo", "img_quality": "star", "vid_quality": "star", "img_size": "size",
         "vid_size": "size", "gif_width": "size", "gif_fps": "film", "vid_bitrate": "drop",
         "aud_bitrate": "drop", "aud_rate": "wave", "torrent": "magnet", "torrent_file": "doc", "cam_scan": "scan", "cam_tap": "tap",
         "cam_allow": "check", "arc_box": "box", "arc_lock": "lock"}
KIND_SIGNS = {"img": "photo", "vid": "play", "aud": "wave"}


def sign(p, name, rect, colour, width=1.8):
    """Линейный значок в сетке 24×24, вписанный в rect."""
    path = QPainterPath()

    def line(*points):
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)

    if name == "keyboard":
        path.addRoundedRect(QRectF(3, 6, 18, 12), 3, 3)
        for x in (7, 11, 15):
            line((x, 10), (x + .2, 10))
        line((8, 14), (16, 14))
    elif name == "eye":
        path.moveTo(2, 12)
        path.cubicTo(7, 4, 17, 4, 22, 12)
        path.cubicTo(17, 20, 7, 20, 2, 12)
        path.addEllipse(QPointF(12, 12), 3, 3)
    elif name == "letters":
        line((5, 7), (5, 5), (19, 5), (19, 7))
        line((12, 5), (12, 19))
        line((9, 19), (15, 19))
    elif name == "bars":
        line((5, 20), (5, 4))
        line((12, 20), (12, 9))
        line((19, 20), (19, 12))
    elif name == "trend":
        line((4, 18), (9, 12), (13, 15), (20, 6))
        line((15, 6), (20, 6), (20, 11))
    elif name == "piano":
        path.addRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
        line((9, 19), (9, 13))
        line((15, 19), (15, 13))
        for x in (8, 14):
            path.addRect(QRectF(x, 5, 2, 8))
    elif name == "strings":
        for x in (5, 10, 15, 20):
            line((x, 3), (x, 21))
    elif name == "fork":
        path.moveTo(8, 3)
        path.lineTo(8, 11)
        path.cubicTo(8, 16.5, 16, 16.5, 16, 11)
        path.lineTo(16, 3)
        line((12, 15), (12, 21))
    elif name == "scissors":
        path.addEllipse(QPointF(6, 7), 2.6, 2.6)
        path.addEllipse(QPointF(6, 17), 2.6, 2.6)
        line((8.2, 8.5), (20, 17))
        line((8.2, 15.5), (20, 7))
    elif name == "fadein":
        path.moveTo(4, 19)
        path.cubicTo(8, 11, 14, 5, 20, 5)
        line((20, 5), (20, 19), (4, 19))
    elif name == "fadeout":
        path.moveTo(20, 19)
        path.cubicTo(16, 11, 10, 5, 4, 5)
        line((4, 5), (4, 19), (20, 19))
    elif name == "volume":
        line((4, 10), (8, 10), (13, 6), (13, 18), (8, 14), (4, 14), (4, 10))
        path.moveTo(16, 9)
        path.cubicTo(18.2, 10.5, 18.2, 13.5, 16, 15)
        path.moveTo(18.5, 6.5)
        path.cubicTo(22.5, 9.5, 22.5, 14.5, 18.5, 17.5)
    elif name == "speed":
        path.moveTo(4, 17)
        path.cubicTo(4, 6.5, 20, 6.5, 20, 17)
        line((12, 17), (16, 12))
    elif name == "note":
        line((9, 18), (9, 6), (20, 4), (20, 16))
        path.addEllipse(QPointF(6, 18), 3, 3)
        path.addEllipse(QPointF(17, 16), 3, 3)
    elif name == "mic":
        path.addRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        path.moveTo(5.5, 11)
        path.cubicTo(5.5, 19.5, 18.5, 19.5, 18.5, 11)
        line((12, 17.5), (12, 21))
    elif name == "split":
        line((4, 12), (10, 12))
        path.cubicTo(14.5, 12, 13.5, 6, 20, 6)
        path.moveTo(10, 12)
        path.cubicTo(14.5, 12, 13.5, 18, 20, 18)
    elif name == "photo":
        path.addRoundedRect(QRectF(3, 4, 18, 16), 4, 4)
        path.addEllipse(QPointF(9, 10), 1.5, 1.5)
        line((5, 18), (10, 13), (13, 16), (16, 13), (20, 17))
    elif name == "play":
        path.addRoundedRect(QRectF(3, 5, 18, 14), 4, 4)
        line((10, 9.5), (14.5, 12), (10, 14.5), (10, 9.5))
    elif name == "wave":
        for x, half in ((5, 2), (9, 6), (13, 3), (17, 8), (21, 2)):
            line((x - 1, 12 - half), (x - 1, 12 + half))
    elif name == "layers":
        line((12, 4), (21, 9), (12, 14), (3, 9), (12, 4))
        line((3, 14), (12, 19), (21, 14))
    elif name == "globe":
        path.addEllipse(QPointF(12, 12), 8, 8)
        path.addEllipse(QPointF(12, 12), 3.4, 8)
        line((4, 12), (20, 12))
    elif name == "star":
        line((12, 4), (14.2, 9), (19.5, 9.5), (15.5, 13.1), (16.7, 18.3), (12, 15.5), (7.3, 18.3),
             (8.5, 13.1), (4.5, 9.5), (9.8, 9), (12, 4))
    elif name == "doc":
        line((6, 3), (14, 3), (18, 7), (18, 21), (6, 21), (6, 3))
        line((14, 3), (14, 7), (18, 7))
        line((9, 13), (15, 13))
        line((9, 17), (13, 17))
    elif name == "drop":
        path.moveTo(12, 4)
        path.cubicTo(12, 4, 18, 10.5, 18, 14.5)
        path.cubicTo(18, 22.5, 6, 22.5, 6, 14.5)
        path.cubicTo(6, 10.5, 12, 4, 12, 4)
    elif name == "film":
        path.addRoundedRect(QRectF(4, 4, 16, 16), 3, 3)
        for x in (8, 16):
            line((x, 4), (x, 20))
        for y in (9, 15):
            line((4, y), (8, y))
            line((16, y), (20, y))
    elif name == "size":
        line((4, 9), (4, 4), (9, 4))
        line((20, 15), (20, 20), (15, 20))
        line((4, 4), (10, 10))
        line((20, 20), (14, 14))
    elif name == "box":
        line((3, 8), (12, 4), (21, 8), (21, 17), (12, 21), (3, 17), (3, 8), (12, 12), (21, 8))
        line((12, 12), (12, 21))
    elif name == "lock":
        path.addRoundedRect(QRectF(5, 11, 14, 10), 3, 3)
        path.moveTo(8, 11)
        path.cubicTo(8, 2, 16, 2, 16, 11)
    elif name == "scan":
        for x, y, dx, dy in ((3, 3, 1, 1), (21, 3, -1, 1), (3, 21, 1, -1), (21, 21, -1, -1)):
            line((x, y + 5 * dy), (x, y), (x + 5 * dx, y))
        path.addRoundedRect(QRectF(8, 8, 8, 8), 2, 2)
    elif name == "tap":
        path.addRoundedRect(QRectF(6, 2, 12, 20), 3, 3)
        path.addEllipse(QPointF(12, 14), 2.6, 2.6)
        line((9, 6), (15, 6))
    elif name == "check":
        path.addRoundedRect(QRectF(3, 4, 18, 13), 3, 3)
        line((8, 21), (16, 21))
        line((8.5, 10.5), (11, 13), (16, 8))
    elif name == "magnet":
        for inset, turn in ((0.0, 1), (4.0, -1)):
            path.moveTo(6 + inset, 4)
            path.lineTo(6 + inset, 12)
            path.cubicTo(6 + inset, 20 - inset * 1.3, 18 - inset, 20 - inset * 1.3, 18 - inset, 12)
            path.lineTo(18 - inset, 4)
        for a, b in ((6, 10), (14, 18)):
            line((a, 4), (b, 4))
            line((a, 8), (b, 8))
    p.save()
    p.translate(rect.topLeft())
    p.scale(rect.width() / 24, rect.height() / 24)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)
    p.restore()


_glass = {}


def glass(key, kind, on, hover, tone=None):
    """Пластинка, шар и матовое стекло со значком (200×200 в двойном размере)."""
    from .mosaic import soft_copy
    name = key if key in ("note", "mic", "split", "scissors", "fadein", "fadeout", "volume",
                          "speed") else SIGNS.get(key, KIND_SIGNS[kind])
    cache = (name, on, hover, tone, T["bg"], T["soft"], T["mu"], T["ac"])
    if cache in _glass:
        return _glass[cache]

    def canvas():
        image = QImage(200, 200, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(2, 2)
        return image, p

    dark = QColor(T["bg"]).lightness() < 128
    behind, p = canvas()
    p.setPen(Qt.NoPen)
    p.save()
    p.translate(40, 48)
    p.rotate(-9)
    p.setBrush(QColor(T["soft"]))
    p.drawRoundedRect(QRectF(-31, -33, 62, 66), 16, 16)
    p.restore()
    ball = QColor((tone or T["ac"]) if on else T["mu"])
    if not on:
        ball.setAlpha(110)
    lift = 8 if on or hover else 0
    p.setBrush(ball)
    p.drawEllipse(QRectF(52 + lift / 2, 8 + 8 - lift, 42, 42))
    p.end()

    spot = QRectF(18, 34, 70, 58)
    pane = QPainterPath()
    pane.addRoundedRect(spot, 16, 16)
    image, p = canvas()
    p.setPen(Qt.NoPen)
    for grow, alpha in ((6, 5), (4, 7), (2, 9)):
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(spot.adjusted(-grow, -grow + 4, grow, grow + 4), 16 + grow, 16 + grow)
    p.drawImage(QRectF(0, 0, 100, 100), behind)
    p.save()
    p.setClipPath(pane)
    base = QImage(behind.size(), QImage.Format_RGB32)
    base.fill(QColor(T["card"]))
    q = QPainter(base)
    q.drawImage(0, 0, behind)
    q.end()
    p.drawImage(QRectF(0, 0, 100, 100), soft_copy(base, 7))
    tint = QColor(T["soft" if dark else "card"])
    tint.setAlpha(135)
    p.fillRect(spot, tint)
    p.restore()
    rim = QLinearGradient(0, spot.top(), 0, spot.bottom())
    rim.setColorAt(0, QColor(255, 255, 255, 60 if dark else 245))
    rim.setColorAt(1, QColor(255, 255, 255, 14 if dark else 90))
    p.setPen(QPen(rim, 1.2))
    p.setBrush(Qt.NoBrush)
    p.drawPath(pane)
    sign(p, name, QRectF(spot.center().x() - 13, spot.center().y() - 13, 26, 26), T["fg"])
    p.end()
    if len(_glass) > 160:
        _glass.clear()
    _glass[cache] = image
    return image


def glass_lens(p, rect, radius):
    """Матовая линза ползунка «Стекло»: тень, полупрозрачная заливка и светлая кромка."""
    dark = QColor(T["bg"]).lightness() < 128
    p.setPen(Qt.NoPen)
    for grow, alpha in ((2.5, 10), (1.2, 16)):
        p.setBrush(QColor(29, 20, 10, alpha))
        p.drawRoundedRect(rect.adjusted(-grow, -grow + 2, grow, grow + 2), radius + grow, radius + grow)
    top, bottom = QColor(raised()), QColor(raised())
    bottom.setAlpha(165)
    fill = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    fill.setColorAt(0, top)
    fill.setColorAt(1, bottom)
    rim = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    rim.setColorAt(0, QColor(255, 255, 255, 70 if dark else 255))
    rim.setColorAt(1, QColor(255, 255, 255, 20 if dark else 130))
    p.setBrush(fill)
    p.setPen(QPen(rim, 1.2))
    p.drawRoundedRect(rect, radius, radius)


class GlassSegmented(Segmented):
    """Обычный переключатель с линзой «Стекло»."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        groove(p, QRectF(self.rect()))
        glass_lens(p, QRectF(self.pos_ * self.cell + 3, 3, self.cell - 6, self.high - 6),
                   min(11, (self.high - 6) * .4))


class Strip(QWidget):
    """Полоса настройки: значок, подпись и ползунок «Стекло» с переезжающей линзой."""
    changed = Signal(str)

    def __init__(self, key, title, options, value, parent):
        super().__init__(parent)
        self.name, self.title = key, title
        self.keys = [k for k, _ in options]
        self.texts = [text for _, text in options]
        self.index = self.keys.index(value)
        self.place, self.anim = float(self.index), None
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)

    def key(self):
        return self.keys[self.index]

    def select(self, value):
        index = self.keys.index(value)
        if index == self.index:
            return
        self.index = index
        halt(self.anim)
        if self.isVisible():
            self.anim = animate(self, self.place, float(index), 380, self.put, QEasingCurve.OutBack)
        else:
            self.place = float(index)
        self.update()

    def put(self, value):
        self.place = max(0.0, min(len(self.keys) - 1.0, value))     # перелёт OutBack не выходит за дорожку
        self.update()

    def track(self):
        label = QFontMetricsF(font(13)).horizontalAdvance(self.title) + 52
        wide = min(self.width() - label - 8, 82 * len(self.keys))
        return QRectF(self.width() - 10 - wide, 6, wide, self.height() - 16)

    def pick(self, index):
        index = max(0, min(len(self.keys) - 1, index))
        if index != self.index:
            self.select(self.keys[index])
            self.changed.emit(self.key())

    def mousePressEvent(self, event):
        track = self.track()
        if event.button() == Qt.LeftButton and event.position().x() >= track.left():
            self.pick(int((event.position().x() - track.left()) / (track.width() / len(self.keys))))

    def mouseMoveEvent(self, event):  # линзу можно тянуть
        if event.buttons() & Qt.LeftButton:
            track = self.track()
            self.pick(int((event.position().x() - track.left()) // (track.width() / len(self.keys))))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.pick(self.index + (-1 if event.key() == Qt.Key_Left else 1))
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        card(p, QRectF(self.rect()).adjusted(3, 1, -3, -5), 18)
        sign(p, SIGNS[self.name], QRectF(18, self.height() / 2 - 11, 18, 18), T["mu"])
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(44, -2, self.width(), self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        track = self.track()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(track, 14, 14)
        wide = track.width() / len(self.keys)
        glass_lens(p, QRectF(track.left() + self.place * wide + 3, track.top() + 3, wide - 6,
                             track.height() - 6), 11)
        for i, text in enumerate(self.texts):
            p.setFont(font(12, i == self.index))
            p.setPen(QColor(T["fg" if i == self.index else "mu"]))
            p.drawText(QRectF(track.left() + i * wide, track.top(), wide, track.height()),
                       Qt.AlignCenter, text)


class AddKey(QAbstractButton):
    """«+ Добавить» внутри капсулы действий."""

    def __init__(self, text):
        super().__init__()
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        if self.underMouse() or self.hasFocus():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(self.rect()), 22, 22)
        p.setPen(QPen(QColor(T["fg"]), 1.9, Qt.SolidLine, Qt.RoundCap))
        middle = QPointF(22, self.height() / 2)
        p.drawLine(middle + QPointF(-6, 0), middle + QPointF(6, 0))
        p.drawLine(middle + QPointF(0, -6), middle + QPointF(0, 6))
        p.setFont(font(13))
        p.drawText(QRectF(38, 0, self.width() - 38, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text())
