"""Бесшовная рамка: окно без полосы заголовка."""
import math
import sys

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QAbstractButton, QWidget

from .widgets import T, is_full, window_shape

GRIP, CORNER = 6, 14
KANT = 1.5  # тонкая кромка отдельных окон: без неё они сливались с программой
RIM = 10     # на столько радиус внутренней дуги каймы больше: в углу выходит полоска около 4 px


def kant():
    """Перо кромки отдельного окна: еле видная линия цвета текста."""
    colour = QColor(T["fg"])
    colour.setAlphaF(.10)
    return QPen(colour, KANT)


class Corners(QWidget):
    """Стирает всё за скруглением поверх любых детей окна — со сглаживанием, в отличие от маски.
    И ведёт по краю тонкую кромку."""

    def __init__(self, parent, radius):
        super().__init__(parent)
        self.radius = radius
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")  # стиль окна не должен красить нас

    def paintEvent(self, _):
        if is_full(self.window()):          # во весь экран углы прямые, что бы окно о себе ни думало
            return
        outside = QPainterPath()
        outside.addRect(QRectF(self.rect()))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        half = KANT / 2
        p.setPen(kant())
        p.setBrush(Qt.NoBrush)
        p.drawPath(window_shape(QRectF(self.rect()).adjusted(half, half, -half, -half), self.radius - half))
        p.setPen(Qt.NoPen)
        p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        p.fillPath(outside.subtracted(window_shape(QRectF(self.rect()), self.radius)), QColor("black"))


def corner_mask(rect, radius):
    """Маска для окна с каймой: в углах остаются только пиксели, целиком лежащие внутри дуги.
    Полпикселя запаса — на округление при масштабе экрана 125 и 150%."""
    region = QRegion(rect.adjusted(0, radius, 0, -radius))
    for y in range(radius):
        reach = math.sqrt(max(0.0, (radius - .5) ** 2 - (radius - y) ** 2))
        cut = math.ceil(radius - reach)
        for row in (rect.top() + y, rect.bottom() - y):
            region = region.united(QRect(rect.left() + cut, row, rect.width() - 2 * cut, 1))
    return region


def rim_shape(rect, radius):
    """Кайма: четыре тонких серпа по углам. Снаружи — дуга окна, внутри — дуга положе,
    поэтому к прямым сторонам серпы сходят на нет."""
    return window_shape(rect, radius).subtracted(window_shape(rect, radius + RIM))


def corner_way(native, platform=sys.platform, build=None, rim=False):
    """Чем скруглять окно. Обычно — прозрачное окно, как главное: системное скругление
    Windows 11 на безрамочных просмотрщиках не срабатывало. С видео прозрачность капризничает,
    поэтому ему на Windows 11 — система, на Windows 10 — маска. Плееру (rim) система углы не
    скругляла и на Windows 11: у него маска, а её зубцы закрывает гладкая кайма в окне тени."""
    if platform != "win32" or not native:
        return "smooth"
    if rim:
        return "rim"
    if build is None:
        build = sys.getwindowsversion().build
    if build >= 22000:
        return "system"
    return "mask"


def prepare_corners(window, radius, native=False, rim=None):
    """Звать в __init__, пока у окна ещё нет системного окна. rim() — цвет, которым окно залито
    в углах: этим цветом shadow.Halo рисует кайму, и на фоне окна её не видно."""
    window.corner_way, window.corner_radius = corner_way(native, rim=rim is not None), radius
    window.corner_rim = rim if window.corner_way == "rim" else None
    window.corners = None
    if window.corner_way == "smooth":
        window.setAttribute(Qt.WA_TranslucentBackground)
        window.corners = Corners(window, radius)


def round_corners(window, full):
    """После каждой смены размера и состояния окна."""
    way = window.corner_way
    if way == "smooth":
        window.corners.setGeometry(window.rect())
        window.corners.setVisible(not full)
        window.corners.raise_()
    elif way == "system":
        try:
            import ctypes
            value = ctypes.c_int(2)  # DWMWCP_ROUND
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(int(window.winId())), 33, ctypes.byref(value), ctypes.sizeof(value))
        except (OSError, AttributeError):
            pass
    elif full:
        window.clearMask()
    elif way == "rim":
        window.setMask(corner_mask(window.rect(), window.corner_radius))
    else:
        window.setMask(QRegion(window_shape(QRectF(window.rect()), window.corner_radius)
                               .toFillPolygon().toPolygon()))


class Edge(QWidget):
    """Тонкий контур окна и жидкая полоска загрузки снизу. Клики пропускает.
    Лежит поверх всех экранов, поэтому заодно держит скруглённые углы."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.value, self.done = None, False

    def set_progress(self, value, done=False):
        if (value, done) != (self.value, self.done):
            self.value, self.done = value, done
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = window_shape(self.rect())
        if not is_full(self.window()):      # всё, что залило окно прямоугольником, стираем за скруглением
            outside = QPainterPath()
            outside.addRect(QRectF(self.rect()))
            p.save()
            p.setCompositionMode(QPainter.CompositionMode_DestinationOut)
            p.fillPath(outside.subtracted(shape), QColor("black"))
            p.restore()
        if self.value is not None:
            p.save()
            p.setClipPath(shape)
            width = self.width() * max(.03, min(1.0, self.value))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok" if self.done else "ac"]))
            p.drawRoundedRect(QRectF(-6, self.height() - 5, width + 6, 10), 5, 5)
            p.restore()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(window_shape(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)))


class Drop(QAbstractButton):
    SIZE = 18  # размер капли один во всей программе, под курсором проявляется только значок

    def __init__(self, kind, tip, parent):
        super().__init__(parent)
        self.kind, self.grow = kind, 0.0
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)  # кнопки окна не перехватывают фокус

    def full(self):
        window = self.window()
        return is_full(window)

    def sync_tip(self):
        """Средняя капля во весь экран превращается в «Свернуть в окно»."""
        if self.kind == "max":
            tip = "Свернуть в окно" if self.full() else "Во весь экран"
            if self.toolTip() != tip:
                self.setToolTip(tip)
                self.setAccessibleName(tip)

    def enterEvent(self, event):
        self.sync_tip()
        super().enterEvent(event)

    def paintEvent(self, _):
        self.sync_tip()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        close = self.kind == "close"
        fade = getattr(self.parentWidget(), "alpha", 1.0)      # в просмотре фото капли уходят с капсулой
        p.setOpacity(fade)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if close else "soft"]))
        c = QPointF(self.width() / 2, self.height() / 2)
        p.drawEllipse(c, self.SIZE / 2, self.SIZE / 2)
        alpha = max(0.0, min(1.0, self.grow))
        if alpha < .05:
            return
        p.setOpacity(alpha * fade)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["on" if close else "fg"]), 2, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        p.translate(c)
        p.scale(.8, .8)
        p.translate(-c)
        if self.kind == "min":
            p.drawLine(c + QPointF(-5, 0), c + QPointF(5, 0))
        elif self.kind == "max" and self.full():   # два окошка друг за другом: вернуть в окно
            p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 2.5, 7.5, 7.5), 2, 2)
            back = QPainterPath(QPointF(c.x() - 2.5, c.y() - 4))
            back.arcTo(QRectF(c.x() - 2.5, c.y() - 5, 2, 2), 180, -90)
            back.lineTo(c.x() + 3.5, c.y() - 5)
            back.arcTo(QRectF(c.x() + 2.5, c.y() - 5, 2, 2), 90, -90)
            back.lineTo(c.x() + 4.5, c.y() + 1.5)
            p.drawPath(back)
        elif self.kind == "max":
            p.drawRoundedRect(QRectF(c.x() - 4.5, c.y() - 4.5, 9, 9), 2.5, 2.5)
        else:
            p.drawLine(c + QPointF(-4, -4), c + QPointF(4, 4))
            p.drawLine(c + QPointF(4, -4), c + QPointF(-4, 4))


class Drops(QWidget):
    """Три капли управления окном: под курсором проявляются значки."""
    WIDTH, HEIGHT = 112, 42

    def __init__(self, parent, minimize, maximize, close):
        super().__init__(parent)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setAttribute(Qt.WA_Hover)
        self.grow, self.anim = 0.0, None
        self.alpha, self.glassy = 1.0, False     # glassy: своя подложка, когда под каплями картинка
        self.items = []
        for kind, tip, slot in (("min", "Свернуть", minimize), ("max", "Во весь экран", maximize),
                                ("close", "Закрыть", close)):
            item = Drop(kind, tip, self)
            item.clicked.connect(lambda _=False, slot=slot: slot())
            i, step = len(self.items), Drop.SIZE + 10
            # область нажатия чуть шире самой капли
            item.setGeometry(self.WIDTH - (3 - i) * step + 5, 0, step, self.HEIGHT)
            self.items.append(item)

    def paintEvent(self, _):
        if self.glassy and self.alpha > .01:
            from .viewers.capsule import plate
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            plate(p, QRectF(20, 4, self.width() - 26, self.height() - 10), self.alpha)

    def glass(self):
        """Своя подложка под каплями: просмотр фото и плеер."""
        self.glassy = True
        self.setFixedSize(self.WIDTH + 20, self.HEIGHT)

    def _to(self, target):
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.grow))
        self.anim.setEndValue(target)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.start()

    def _step(self, value):
        self.grow = value
        for item in self.items:
            item.grow = value
            item.update()

    def enterEvent(self, _):
        self._to(1.0)

    def leaveEvent(self, _):
        self._to(0.0)


def button_down():
    """Держит ли человек левую кнопку: пока Windows тянет окно, Qt про мышь не знает."""
    if sys.platform != "win32":
        return False
    import ctypes
    user = ctypes.windll.user32
    key = 0x02 if user.GetSystemMetrics(23) else 0x01      # кнопки мыши могут быть поменяны местами
    return bool(user.GetAsyncKeyState(key) & 0x8000)


class Steady(QObject):
    """Пока окно тянут за край, каждый кадр рисует его целиком.

    Windows меняет размер прозрачного окна раньше, чем о нём узнаёт Qt. Если в этот миг анимация
    обновит только свой кусок, всё остальное на кадр становится прозрачным: окно мелькает."""

    def __init__(self, window, held=button_down):
        super().__init__(window)
        self.window, self.held = window, held
        self.watch = QTimer(self)
        self.watch.setInterval(80)
        self.watch.timeout.connect(self.check)

    def begin(self):
        if not self.watch.isActive():
            self.window.installEventFilter(self)
            self.watch.start()

    def check(self):
        if not self.held():
            self.watch.stop()
            self.window.removeEventFilter(self)
            self.window.update()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.UpdateRequest:
            self.window.update()
        return False


class Grip(QWidget):
    """Невидимая кромка, за которую меняют размер окна."""

    def __init__(self, parent, edges, cursor):
        super().__init__(parent)
        self.edges = edges
        self.setCursor(cursor)
        self.held = None  # (мышь, окно) в начале ручного изменения размера
        self.goal = None  # куда тянут сейчас: мышь шлёт сотни точек в секунду, окну хватит кадра
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.PreciseTimer)
        self.beat.setSingleShot(True)
        self.beat.setInterval(7)
        self.beat.timeout.connect(self.follow)

    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == Qt.LeftButton and handle:
            window = self.window()
            # Прозрачное окно на Windows тянем сами: система меняет рамку раньше, чем программа успевает
            # нарисовать кадр, и край с кнопками окна обрезается.
            ours = sys.platform == "win32" and getattr(window, "corner_way", "smooth") == "smooth"
            if ours and not is_full(window):
                if getattr(window, "steady", None) is None:
                    window.steady = Steady(window)
                window.steady.begin()
            if ours and not is_full(window) or not handle.startSystemResize(self.edges):  # macOS так не умеет
                self.held = (event.globalPosition().toPoint(), window.geometry())
                self.sizing(True)

    def sizing(self, on):
        """Пока тянут, тень убрана: это отдельное окно, и она отставала бы на кадр."""
        window = self.window()
        window.sizing = on
        halo = getattr(window, "halo", None)
        if halo is not None:
            halo.follow()

    def mouseMoveEvent(self, event):
        if not self.held:
            return
        start, box = self.held
        moved = event.globalPosition().toPoint() - start
        self.goal = resized(box, moved.x(), moved.y(), self.edges, self.window().minimumSize())
        if not self.beat.isActive():
            self.beat.start()

    def follow(self):
        goal, self.goal = self.goal, None
        if goal is not None and goal != self.window().geometry():
            self.window().setGeometry(goal)
            self.window().repaint()     # кадр сразу, а не когда-нибудь: следующий шаг только после него

    def mouseReleaseEvent(self, _):
        self.beat.stop()
        self.follow()
        if self.held:
            self.held = None
            self.sizing(False)


def resized(box, dx, dy, edges, smallest):
    """Новые границы окна, если тянуть за указанные кромки; не меньше наименьшего размера."""
    result = QRect(box)
    if edges & Qt.LeftEdge:
        result.setLeft(min(box.left() + dx, box.right() - smallest.width() + 1))
    if edges & Qt.RightEdge:
        result.setRight(max(box.right() + dx, box.left() + smallest.width() - 1))
    if edges & Qt.TopEdge:
        result.setTop(min(box.top() + dy, box.bottom() - smallest.height() + 1))
    if edges & Qt.BottomEdge:
        result.setBottom(max(box.bottom() + dy, box.top() + smallest.height() - 1))
    return result


def make_grips(parent):
    left, right, top, bottom = Qt.LeftEdge, Qt.RightEdge, Qt.TopEdge, Qt.BottomEdge
    kinds = [(left, Qt.SizeHorCursor), (right, Qt.SizeHorCursor), (top, Qt.SizeVerCursor),
             (bottom, Qt.SizeVerCursor), (left | top, Qt.SizeFDiagCursor),
             (right | bottom, Qt.SizeFDiagCursor), (right | top, Qt.SizeBDiagCursor),
             (left | bottom, Qt.SizeBDiagCursor)]
    return [Grip(parent, edges, cursor) for edges, cursor in kinds]


def place_grips(grips, w, h):
    g, c = GRIP, CORNER
    boxes = [(0, c, g, h - 2 * c), (w - g, c, g, h - 2 * c), (c, 0, w - 2 * c, g),
             (c, h - g, w - 2 * c, g), (0, 0, c, c), (w - c, h - c, c, c),
             (w - c, 0, c, c), (0, h - c, c, c)]
    for grip, box in zip(grips, boxes):
        grip.setGeometry(*box)
