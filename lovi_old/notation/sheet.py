"""Листы на экране: рисование, мышь, нота под курсором, курсор ввода и бегунок."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..widgets import T
from . import glyphs, paper
from .model import LEFT

GAP = 18
LEFT_PAD = 40                # десятые миллиметра слева от строки: там фигурная скобка
INK, HAND = "#E2401C", "#2F6FA8"
MAGNET = 34                  # px: с какого расстояния конец лиги прилипает к ноте


OWN = ""                    # своя тема листа: "light", "dark"; пусто — как у программы


def dress(mode):
    """Тема самого листа. Всё вокруг него живёт в теме программы."""
    global OWN
    OWN = mode if mode in ("light", "dark") else ""


def dark():
    return OWN == "dark" if OWN else QColor(T["bg"]).lightness() < 128


def look():
    """(бумага, чернила) под тему."""
    return ("#23201C", "#EDE7DD") if dark() else ("#FFFFFF", "#16130f")


def tint(p, box, color):
    """Нарисованное внутри box становится цветным, бумага остаётся бумагой."""
    if dark():                                   # светлое на тёмном: умножаем, бумагу это почти не трогает
        p.setCompositionMode(QPainter.CompositionMode_Multiply)
        p.fillRect(box, QColor(color).lighter(150))
        p.setCompositionMode(QPainter.CompositionMode_Lighten)
        p.fillRect(box, QColor(look()[0]))
    else:
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        p.fillRect(box, QColor(color))
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


class Sheet(QWidget):
    pressed = Signal(object)         # Touch
    dragged = Signal(object, float, float)       # Touch, сдвиг по времени (тики), сдвиг по ступеням
    released = Signal(bool)          # двигали ли
    framed = Signal(QRectF, int, bool)           # рамка выделения на листе, номер листа, добавить ли
    titled = Signal(str)             # надпись, по которой щёлкнули: "title" или ключ paper.FIELDS
    linked = Signal(str, str)        # лига: имена двух головок

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.layout_, self.zoom = None, 1.0
        self.picked, self.sounding = {}, set()
        self.caret = self.playing = None             # тик; тик бегунка
        self.pen = False
        self.goal = self.ghost = None                # куда сядет нота и где она нарисована
        self.touch, self.start, self.moved_far, self.frame = None, QPointF(), False, None
        self.linking, self.arc = "", None            # рисуем лигу: [имя первой ноты, точка мыши, имя второй или ""]
        self.over = ""                               # надпись под мышкой
        self.fly = QTimer(self)
        self.fly.setInterval(15)
        self.fly.timeout.connect(self.glide)
        self.setMouseTracking(True)
        self.setAccessibleName("Нотный лист")
        self.setFocusPolicy(Qt.NoFocus)

    # --- размеры ---
    def paper_width(self):
        return max(420.0, min(self.width() - 24, 980) * self.zoom)

    @property
    def k(self):
        return self.paper_width() / paper.WIDTH

    def set_layout(self, layout):
        self.layout_ = layout
        self.fit()

    def fit(self):
        if self.layout_:
            high = paper.HEIGHT * self.k + GAP
            wide = int(self.paper_width()) + 24
            self.setMinimumWidth(wide if self.zoom > 1 else 0)
            self.setFixedHeight(int(high * self.layout_.pages) + 10)
        self.update()

    def resizeEvent(self, event):
        if event.oldSize().width() != event.size().width():
            self.fit()

    def corner(self, number):
        return QPointF((self.width() - self.paper_width()) / 2, 4 + number * (paper.HEIGHT * self.k + GAP))

    def on_paper(self, point):
        """Точка экрана → (лист, x, y в десятых миллиметра)."""
        high = paper.HEIGHT * self.k + GAP
        number = max(0, min(self.layout_.pages - 1, int((point.y() - 4) // high)))
        at = point - self.corner(number)
        return number, at.x() / self.k, at.y() / self.k

    def on_screen(self, number, box):
        c, k = self.corner(number), self.k
        return QRectF(c.x() + box.x() * k, c.y() + box.y() * k, box.width() * k, box.height() * k)

    def head_box(self, name):
        found = self.layout_.head(name) if self.layout_ else None
        return self.on_screen(*found) if found else None

    def row_box(self, t):
        placed = self.layout_.of_bar(self.page.score.bar_at(t))
        return self.on_screen(placed.page, placed.rect)

    # --- что под точкой ---
    def head_at(self, point):
        number, x, y = self.on_paper(point)
        best = None
        for placed in self.layout_.rows:
            if placed.page != number or not placed.rect.adjusted(-20, -60, 20, 60).contains(QPointF(x, y)):
                continue
            for name, box in placed.row.heads.items():
                own = box.translated(placed.x, placed.y)
                rest = name[0] == "r"
                grow = placed.row.space * (.25 if rest else .3)
                if not own.adjusted(-grow, -grow, grow, grow).contains(QPointF(x, y)):
                    continue
                far = math.hypot(own.center().x() - x, (own.center().y() - y) * 1.6) + (60 if rest else 0)
                if name[0] == "m":                      # знаки уступают нотам, большие — маленьким
                    far = 200 + box.width() * .1
                if best is None or far < best[0]:
                    best = (far, name)
        return best[1] if best else ""

    def note_near(self, point, but=""):
        """Ближайшая головка: к ней прилипает конец лиги, целиться точно не нужно."""
        number, x, y = self.on_paper(point)
        best = (MAGNET / self.k, "")
        for placed in self.layout_.rows:
            if placed.page != number or not placed.rect.adjusted(-20, -80, 20, 80).contains(QPointF(x, y)):
                continue
            for name, box in placed.row.heads.items():
                if name[0] == "n" and name.split("_")[0] != but.split("_")[0]:
                    c = box.translated(placed.x, placed.y).center()
                    best = min(best, (math.hypot(c.x() - x, c.y() - y), name))
        return best[1]

    def field_at(self, point):
        """Надпись на первом листе под точкой."""
        number, x, y = self.on_paper(point)
        if number:
            return ""
        spot = QPointF(x, y)
        return next((n for n, f in paper.FIELDS.items() if f[0].contains(spot)), "title" if paper.TITLE.contains(spot) else "")

    def spot_at(self, point):
        """Куда сядет нота: (Placed, стан, тик, ступень) или None."""
        number, x, y = self.on_paper(point)
        placed = self.layout_.near(number, x, y)
        if not placed:
            return None
        row, y = placed.row, y - placed.y
        box = row.bars[0][1]
        if not row.bars[0][1].left() <= x - placed.x <= row.bars[-1][1].right():
            return None
        staff = row.near_staff(y)
        reach = 6.5 * row.space
        if y < box.top() - reach or y > box.bottom() + reach:
            return None
        t = self.page.snap(staff, row.t_of(x - placed.x))
        return placed, staff, t, max(0, min(74, row.place_of(staff, y, t)))

    # --- нота под курсором плывёт к своему месту ---
    def aim(self, point):
        spot = self.spot_at(point) if self.pen and not self.linking and not self.head_busy(point) else None
        if spot is None:
            if self.goal:
                self.goal = self.ghost = None
                self.fly.stop()
                self.update()
            return
        placed, staff, t, place = spot
        row = placed.row
        c, k = self.corner(placed.page), self.k
        x = c.x() + (placed.x + row.x_of(t)) * k
        y = c.y() + (placed.y + row.y_of(staff, place, t)) * k
        # чуть тянется за мышью: видно, что нота живая, и понятно, куда она сядет
        lean = QPointF(max(-7, min(7, (point.x() - x) * .14)), max(-2.5, min(2.5, (point.y() - y) * .3)))
        self.goal = (QPointF(x, y) + lean, placed, staff, t, place)
        if self.ghost is None:
            self.ghost = QPointF(point)
        if not self.fly.isActive():
            self.fly.start()

    def glide(self):
        if not self.goal or self.ghost is None:
            return self.fly.stop()
        away = self.goal[0] - self.ghost
        if math.hypot(away.x(), away.y()) < .25:
            self.ghost = QPointF(self.goal[0])
            self.fly.stop()
        else:
            self.ghost += away * .34
        self.update()

    def head_busy(self, point):
        """Под мышкой уже стоит нота этого же голоса: её выбирают, а не ставят новую поверх."""
        return self.head_at(point).startswith("n")

    # --- мышь ---
    def mouseMoveEvent(self, event):
        if not self.layout_:
            return
        point = event.position()
        if self.linking:
            if self.arc:
                self.arc[1:] = [point, self.note_near(point, self.arc[0])]
            self.setCursor(Qt.PointingHandCursor if self.note_near(point) else Qt.CrossCursor)
            self.hint = self.note_near(point) if not self.arc else ""
            return self.update()
        if self.touch is not None:
            away = point - self.start
            if not self.moved_far and math.hypot(away.x(), away.y()) < 5:
                return
            self.moved_far = True
            row = self.touch["row"].row
            steps = -away.y() / (row.space / 2 * self.k)
            x = self.touch["x"] + away.x() / self.k
            time = row.t_of(x) - row.t_of(self.touch["x"]) if abs(away.x()) > 14 else 0
            return self.dragged.emit(self.touch, time, steps)
        if self.frame is not None:
            self.frame.setBottomRight(point)
            return self.update()
        self.aim(point)
        name = self.head_at(point)
        over = "" if self.goal or name else self.field_at(point)
        if over != self.over:
            self.over = over
            self.update()
        self.setCursor(Qt.PointingHandCursor if name and (name[0] == "n" or not self.pen) else Qt.IBeamCursor if over else
                       Qt.BlankCursor if self.goal else Qt.ArrowCursor)

    def leaveEvent(self, _):
        self.goal = self.ghost = None
        self.over = self.hint = ""
        self.update()

    hint = ""                        # нота, с которой начнётся лига

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or not self.layout_:
            return
        self.page.setFocus()
        point = event.position()
        if self.linking:
            if self.arc:                         # вторым щелчком: первая нота уже выбрана
                two = self.note_near(point, self.arc[0])
                if two:
                    one, self.arc = self.arc[0], None
                    self.linked.emit(one, two)
                    return self.update()
            one = self.note_near(point)
            self.start = point
            self.arc = [one, point, ""] if one else None
            return self.update()
        name = self.head_at(point)
        add = event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier)
        if name and (name[0] == "n" or not self.pen):
            number, x, _ = self.on_paper(point)
            placed = next(p for p in self.layout_.rows if name in p.row.heads)
            touch = {"name": name, "row": placed, "x": x - placed.x, "mods": event.modifiers()}
            if name[0] == "n":
                self.touch, self.start, self.moved_far = touch, point, False
            return self.pressed.emit(touch)
        spot = self.spot_at(point)
        if self.pen and spot:
            return self.pressed.emit({"name": "", "spot": spot, "mods": event.modifiers()})
        field = self.field_at(point)
        if field:
            return self.titled.emit(field)
        self.frame = QRectF(point, point)
        if not add:
            self.pressed.emit({"name": "", "spot": None, "mods": event.modifiers()})

    def mouseReleaseEvent(self, event):
        if self.linking:
            away = event.position() - self.start
            if self.arc and math.hypot(away.x(), away.y()) > 8:      # протянули; просто щёлкнули — ждём вторую
                (one, _, _), two = self.arc, self.note_near(event.position(), self.arc[0])
                self.arc = None
                if two:
                    self.linked.emit(one, two)
            return self.update()
        if self.touch is not None:
            self.touch = None
            self.released.emit(self.moved_far)
        elif self.frame is not None:
            frame, self.frame = self.frame.normalized(), None
            if frame.width() > 6 or frame.height() > 6:
                number, x, y = self.on_paper(frame.topLeft())
                box = QRectF(x, y, frame.width() / self.k, frame.height() / self.k)
                self.framed.emit(box, number, bool(event.modifiers() & (Qt.ShiftModifier | Qt.ControlModifier)))
            self.update()

    # --- рисование ---
    def row_picture(self, row):
        key = (round(self.k, 4), self.devicePixelRatioF(), look()[1])
        if getattr(row, "pic_key", None) != key:
            row.pic, row.pic_key = paper.picture(row, self.k, key[1], LEFT_PAD, key[2]), key
        return row.pic

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if not self.layout_:
            return
        seen, k = QRectF(event.rect()), self.k
        wide, high = self.paper_width(), paper.HEIGHT * k
        for number in range(self.layout_.pages):
            c = self.corner(number)
            box = QRectF(c.x(), c.y(), wide, high)
            if not box.adjusted(-4, -4, 4, 6).intersects(seen):
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 20))
            p.drawRoundedRect(box.translated(0, 3), 14, 14)
            p.setBrush(QColor(look()[0]))
            p.drawRoundedRect(box, 14, 14)
            if number == 0:
                p.save()
                p.translate(c)
                p.scale(k, k)
                paper.paint_title(p, self.page.score, look()[1])
                if not self.page.piano.on:
                    paper.paint_hints(p, self.page.score, look()[1], self.over)
                p.restore()
            if self.layout_.pages > 1:
                p.setPen(QColor("#8d867d"))
                font = p.font()
                font.setPixelSize(max(9, int(30 * k)))
                p.setFont(font)
                p.drawText(QRectF(c.x(), c.y() + high - 90 * k, wide, 40 * k), Qt.AlignCenter,
                           f"{number + 1} / {self.layout_.pages}")
        if self.caret is not None:
            self.column(p, self.caret, QColor(T["ac"]))
        for placed in self.layout_.rows:
            box = self.on_screen(placed.page, placed.rect)
            if box.adjusted(-40, -40, 40, 40).intersects(seen):
                p.drawPixmap(QPointF(box.x() - LEFT_PAD * k, box.y()), self.row_picture(placed.row))
        for name in self.sounding:
            box = self.head_box(name)
            if box and box.intersects(seen):
                tint(p, box, INK)
        for name in self.picked:
            box = self.head_box(name)
            if box and box.intersects(seen):
                if name[0] == "m":
                    tint(p, box.adjusted(-3, -3, 6, 4), HAND)
                    continue
                glow = QColor(HAND)
                glow.setAlpha(34)
                p.setPen(Qt.NoPen)
                p.setBrush(glow)
                p.setCompositionMode(QPainter.CompositionMode_Screen if dark() else QPainter.CompositionMode_Multiply)
                p.drawEllipse(box.center(), box.width() * .85, box.width() * .85)
                p.setCompositionMode(QPainter.CompositionMode_SourceOver)
                tint(p, box, HAND)
        if self.playing is not None:
            placed, x = self.layout_.spot(self.playing)
            bars = placed.row.bars
            line = self.on_screen(placed.page, QRectF(x, placed.y + bars[0][1].top(), 0, bars[0][1].height()))
            shade = QColor(T["ac"])
            shade.setAlpha(36)
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawRoundedRect(QRectF(line.x() - 11, line.y() - 16, 22, line.height() + 32), 11, 11)
            shade.setAlpha(210)
            p.setBrush(shade)
            p.drawRoundedRect(QRectF(line.x() - 1, line.y() - 8, 2, line.height() + 16), 1, 1)
        if self.goal and self.ghost is not None:
            self.draw_ghost(p)
        if self.linking:
            self.draw_arc(p)
        if self.frame is not None:
            shade = QColor(HAND)
            p.setPen(QPen(shade, 1.5))
            shade.setAlpha(28)
            p.setBrush(shade)
            p.drawRoundedRect(self.frame.normalized(), 6, 6)
        p.end()

    def draw_arc(self, p):
        """Лига, пока её тянут: от первой ноты к мыши, у второй ноты конец прилипает."""
        tone = QColor(T["ac"])
        names = [self.arc[0], self.arc[2]] if self.arc else [self.hint]
        for name in names:
            box = self.head_box(name) if name else None
            if box:
                tone.setAlpha(60)
                p.setPen(Qt.NoPen)
                p.setBrush(tone)
                p.drawEllipse(box.center(), box.width() * .95, box.width() * .95)
        one = self.head_box(self.arc[0]) if self.arc else None
        if not one:
            return
        two = self.head_box(self.arc[2]) if self.arc[2] else None
        a, b = one.center(), two.center() if two else self.arc[1]
        event = self.page.by_id.get(int(self.arc[0][1:].split("_")[0]))
        up = 1 if event and event.staff == LEFT else -1
        a, b = a + QPointF(0, up * one.height() * 1.2), b + QPointF(0, up * one.height() * (1.2 if two else 0))
        far = math.hypot(b.x() - a.x(), b.y() - a.y())
        lift = up * min(46.0, 8 + far * .22)
        arc = QPainterPath(a)
        arc.cubicTo(a + (b - a) * .28 + QPointF(0, lift), a + (b - a) * .72 + QPointF(0, lift), b)
        back = lift - up * max(2.0, one.height() * .42)            # середина толще концов, как в печати
        arc.cubicTo(a + (b - a) * .72 + QPointF(0, back), a + (b - a) * .28 + QPointF(0, back), a)
        tone.setAlpha(255 if two else 170)
        p.setBrush(tone)
        p.setPen(QPen(tone, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(arc)

    def column(self, p, t, color):
        """Место ввода: мягкая полоса на обоих станах."""
        t = min(t, self.page.score.end - 1)
        placed, x = self.layout_.spot(t)
        box = placed.row.bars[0][1]
        space = placed.row.space
        area = self.on_screen(placed.page, QRectF(x - 1.1 * space, placed.y + box.top() - 1.6 * space,
                                                  2.2 * space, box.height() + 3.2 * space))
        color.setAlpha(30)
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(area, 6, 6)
        staff = self.page.staff
        y = placed.row.staff(staff)
        own = self.on_screen(placed.page, QRectF(x - 1.1 * space, placed.y + y - 4.6 * space, 2.2 * space, 5.2 * space))
        color.setAlpha(52)
        p.setBrush(color)
        p.drawRoundedRect(own, 6, 6)

    def draw_ghost(self, p):
        _, placed, staff, t, place = self.goal
        row, k = placed.row, self.k
        size = row.space * k / 250
        color = QColor(T["ac"])
        p.save()
        p.setPen(QPen(QColor(120, 112, 104, 170), max(1.0, row.space * .13 * k)))
        low = row.base(staff, t)                       # нижняя линейка стана
        top = self.corner(placed.page).y() + placed.y * k
        marks = [*range(low - 2, place - 1, -2), *range(low + 10, place + 1, 2)]
        for line in marks:                            # добавочные линейки едут вместе с нотой
            y = top + row.y_of(staff, line, t) * k
            p.drawLine(QPointF(self.ghost.x() - row.space * k, y), QPointF(self.ghost.x() + row.space * k, y))
        level, dots, rest, alter = self.page.brush()
        p.translate(self.ghost)
        p.scale(size, size)
        color.setAlpha(225)
        if rest:
            p.translate(-120, 0)
            p.fillPath(glyphs.shape("rest4"), color)
        else:
            if alter is not None:
                p.save()
                p.translate(-430, 0)
                p.fillPath(glyphs.shape({-1: "flat", 0: "natural", 1: "sharp"}[alter]), color)
                p.restore()
            p.translate(-150, 0)
            p.fillPath(glyphs.note(level), color)
            if dots:
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                p.drawEllipse(QPointF(470, -60), 48, 48)
        p.restore()
