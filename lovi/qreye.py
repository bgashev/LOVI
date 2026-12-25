"""Глаз QR: читает коды с картинки, проверяет, прочтёт ли их телефон, и сам находит коды на экране."""
import base64
import io

from PySide6.QtCore import QObject, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from .parts import font
from .widgets import T

# (что проверяем, ширина кода в точках, размытие, как испортить)
TESTS = (("Обычный скан", 420, .8, ""), ("Обычный скан", 300, 1.4, ""), ("Мелко", 130, .4, ""), ("Мелко", 96, .5, ""),
         ("В расфокусе", 360, 3.4, ""), ("В расфокусе", 360, 4.6, ""), ("Под углом", 420, .8, "turn"), ("Под углом", 220, 1.2, "turn"),
         ("Тусклый свет", 260, 1.2, "dark"), ("Тусклый свет", 200, 1.8, "dark"))


def picture(source):
    """data:-строка, QImage или путь → картинка PIL на белом."""
    from PIL import Image, ImageOps
    if isinstance(source, QImage):
        image = source.convertToFormat(QImage.Format_RGBA8888)
        found = Image.frombuffer("RGBA", (image.width(), image.height()), bytes(image.constBits()), "raw", "RGBA", image.bytesPerLine(), 1)
    elif str(source).startswith("data:"):
        found = Image.open(io.BytesIO(base64.b64decode(source.split(",", 1)[1])))
    else:
        found = Image.open(source)
    found = ImageOps.exif_transpose(found)
    if found.mode != "RGB":
        found = found.convert("RGBA")
        white = Image.new("RGB", found.size, "white")
        white.paste(found, mask=found.getchannel("A"))
        found = white
    return found


def marks(image):
    """[(содержимое, [четыре угла])] всех кодов на картинке."""
    import zxingcpp
    return [(c.text, [(p.x, p.y) for p in (c.position.top_left, c.position.top_right, c.position.bottom_right, c.position.bottom_left)])
            for c in zxingcpp.read_barcodes(image) if c.text]


def read(source):
    """Что зашито. Не нашлось сразу — пробуем крупнее, мельче и негатив."""
    from PIL import Image, ImageOps
    image = picture(source)
    if max(image.size) > 4000:
        image.thumbnail((4000, 4000))
    ways = [lambda: image, lambda: ImageOps.autocontrast(image.convert("L"), 2)]
    if max(image.size) < 1400:
        ways.append(lambda: image.resize((image.width * 2, image.height * 2), Image.LANCZOS))
    if max(image.size) > 900:
        ways.append(lambda: image.resize((image.width // 2, image.height // 2), Image.LANCZOS))
    ways.append(lambda: ImageOps.invert(image))
    for way in ways:
        found = [text for text, _ in marks(way())]
        if found:
            return list(dict.fromkeys(found))[:12]
    return []


def exam(source, text, stopped=lambda: False):
    """Прочтёт ли код телефон: [[имя, да ли]]; None — картинку уже поменяли."""
    from PIL import Image, ImageEnhance, ImageFilter
    try:
        image = picture(source)
    except Exception:
        return None
    res = []
    for name, wide, blur, harm in TESTS:
        if stopped():
            return None
        high = max(1, round(image.height * wide / image.width))
        small = image.resize((wide, high), Image.LANCZOS)
        sheet = Image.new("RGB", (wide + 80, high + 80), "#555555" if harm == "dark" else "white")
        sheet.paste(small, (40, 40))
        if harm == "turn":
            sheet = sheet.transform((sheet.width + 90, sheet.height + 60), Image.AFFINE, (1.02, .16, -60, -.09, 1.1, 0), Image.BICUBIC, fillcolor="white")
        if harm == "dark":
            sheet = ImageEnhance.Contrast(ImageEnhance.Brightness(sheet).enhance(.45)).enhance(.55)
        sheet = sheet.filter(ImageFilter.GaussianBlur(blur))
        try:
            good = any(found == text for found, _ in marks(sheet))
        except Exception:
            good = False
        res.append([name, good])
    return res


class Shade(QWidget):
    """Замороженный снимок экрана: найденные коды подсвечены, остальное можно обвести."""
    taken = Signal(object)          # [содержимое], кусок QImage или None — отменили

    def __init__(self, screen, shot, found):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setGeometry(screen.geometry())
        self.shot, self.origin, self.box, self.over = shot, None, QRect(), -1
        self.codes = [(text, QPolygonF([QPointF(x, y) for x, y in spots]).boundingRect()) for text, spots in found]
        self.setMouseTracking(True)
        self.setCursor(Qt.CrossCursor)

    def area(self, n):
        k, spot = self.width() / max(1, self.shot.width()), self.codes[n][1]    # точки снимка → точки окна
        box = QRectF(spot.x() * k, spot.y() * k, spot.width() * k, spot.height() * k)
        grow = max(10.0, box.width() * .1)
        return box.adjusted(-grow, -grow, grow, grow)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.taken.emit(None)

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            return self.taken.emit(None)
        # по месту нажатия, а не по последнему движению: палец и перо мышь не водят
        self.over = next((n for n in range(len(self.codes)) if self.area(n).contains(event.position())), -1)
        if self.over >= 0:
            return self.taken.emit([self.codes[self.over][0]])
        self.origin = event.position().toPoint()

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.origin is not None:
            self.box = QRect(self.origin, at.toPoint()).normalized().intersected(self.rect())
            return self.update()
        over = next((n for n in range(len(self.codes)) if self.area(n).contains(at)), -1)
        if over != self.over:
            self.over = over
            self.setCursor(Qt.PointingHandCursor if over >= 0 else Qt.CrossCursor)
            self.update()

    def mouseReleaseEvent(self, _):
        if self.origin is None:
            return
        self.origin = None
        if min(self.box.width(), self.box.height()) < 16:
            self.box = QRect()
            return self.update()
        k = self.shot.width() / max(1, self.width())        # на экранах с масштабом точек больше
        cut = self.shot.copy(QRect(round(self.box.x() * k), round(self.box.y() * k), round(self.box.width() * k), round(self.box.height() * k)))
        self.taken.emit(cut)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.drawImage(QRectF(self.rect()), self.shot)
        shade, holes = QPainterPath(), QPainterPath()
        shade.addRect(QRectF(self.rect()))
        for n in range(len(self.codes)):
            holes.addRoundedRect(self.area(n), 18, 18)
        if not self.box.isNull():
            holes.addRoundedRect(QRectF(self.box), 12, 12)
        p.fillPath(shade.subtracted(holes), QColor(13, 12, 10, 150))
        p.setBrush(Qt.NoBrush)
        for n in range(len(self.codes)):
            p.setPen(QPen(QColor(T["ac"]), 5 if n == self.over else 3))
            p.drawRoundedRect(self.area(n), 18, 18)
        if not self.box.isNull():
            p.setPen(QPen(QColor(T["ac"]), 2.5))
            return p.drawRoundedRect(QRectF(self.box), 12, 12)
        words = "Нажми на нужный код" if self.codes else "Сам код не нашёл. Обведи его мышкой"
        pill = QRectF(self.width() / 2 - 210, 28, 420, 44)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(pill, 22, 22)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(pill, Qt.AlignCenter, words + "  ·  Esc, чтобы выйти")


class Eye(QObject):
    """Снять экраны и прочитать код. Один код на экране берём сразу, без обводки."""
    found = Signal(object, str)

    def __init__(self, host):
        super().__init__(host)
        self.host, self.shades, self.hid = host, [], False

    def look(self):
        if self.shades:
            return
        self.hid = self.host.isVisible() and not self.host.isMinimized()
        if self.hid:
            self.host.showMinimized()
        QTimer.singleShot(330 if self.hid else 60, self, self.freeze)

    def freeze(self):
        shots = []
        for screen in QGuiApplication.screens():
            shot = screen.grabWindow(0).toImage()
            if not shot.isNull():
                shot.setDevicePixelRatio(1)
                try:
                    shots.append((screen, shot, marks(picture(shot))))
                except Exception:
                    shots.append((screen, shot, []))
        if not shots:
            return self.end([], "Система не дала снять экран")
        every = [text for _, _, codes in shots for text, _ in codes]
        if len(set(every)) == 1:
            return self.end(every[:1])
        for screen, shot, codes in shots:
            shade = Shade(screen, shot, codes)
            shade.taken.connect(self.taken)
            self.shades.append(shade)
            shade.show()
            shade.raise_()
        self.shades[0].activateWindow()
        self.shades[0].setFocus()

    def taken(self, what):
        for shade in self.shades:
            shade.hide()
            shade.deleteLater()
        self.shades = []
        if isinstance(what, QImage):
            try:
                return self.end(read(what))
            except Exception:
                return self.end([], "Не получилось прочитать")
        self.end(what) if what else self.back()

    def back(self):
        if self.hid:
            self.host.showNormal()
            self.host.activateWindow()
        self.hid = False

    def end(self, codes, note=""):
        self.back()
        self.found.emit(codes, note)
