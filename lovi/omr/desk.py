"""Экран «Сканер нот»: код для телефона, живая картинка с контуром листа, лист под лучом чтения и
лента страниц. Всё рисует один холст одним таймером, поэтому переходы идут слитно."""
import math
import time

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient, QTransform
from PySide6.QtWidgets import QFileDialog, QWidget

from ..phonecam import guide
from ..studio import TOP, card, face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, WINDOW, reduced_motion, window_shape
from . import art, reading
from .session import PICTURES, Session

RAIL, GAP, LEAF = 250, 22, 104          # ширина ленты, поля, высота карточки страницы
MASK = "Ноты на фото и в PDF (*.pdf " + " ".join("*" + e for e in PICTURES) + ")"
HINTS = {"page": ("page", "Наведи телефон на ноты"), "edges": ("page", "Нужен весь лист в кадре"),
         "closer": ("closer", "Чуть ближе"), "back": ("back", "Отодвинься: край обрезан"),
         "dark": ("dark", "Темно, включи свет"), "blur": ("blur", "Ловлю резкость"), "hold": ("hold", "Держи ровно"),
         "ok": ("ok", "Отлично, замри"), "next": ("next", "Снято. Клади следующую страницу"),
         "music": ("music", "Не вижу нотных линеек"), "close": ("closer", "Ближе к выделенному куску")}
STEPS = (("scan", "Наведи камеру на код", "Телефон и компьютер в одной сети"),
         ("shield", "Телефон предупредит о сайте", "Так и должно быть: сайт открывает твой компьютер"),
         ("tap", "Нажми «Начать»", "И разреши телефон здесь"))


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def blend(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in zip(a.getRgb(), b.getRgb())))


def tinted(colour, alpha):
    out = QColor(colour)
    out.setAlphaF(max(0.0, min(1.0, alpha)))
    return out


def fitted(size, box):
    k = min(box.width() / max(1, size.width()), box.height() / max(1, size.height()))
    w, h = size.width() * k, size.height() * k
    return QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h)


class Desk(QWidget):
    SESSION, NAME, HINTS, STEPS, MASK = Session, "Сканер нот", HINTS, STEPS, MASK
    LEAF, RAIL, RAIL_HEAD = LEAF, RAIL, 40
    PICK = "Страницы нот"

    done = Signal(object, object)       # (партитура, места тактов на бумаге)
    left = Signal()                     # закрыли, ничего не собрав

    def __init__(self, parent, session=None):
        super().__init__(parent)
        self.session = session or self.SESSION()
        self.session.framed.connect(self.on_frame)
        self.session.changed.connect(self.on_change)
        self.session.landed.connect(self.on_landed)
        self.session.said.connect(self.say)
        self.session.finished.connect(self.gather)
        self.session.resumed.connect(self.back_to_camera)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(self.NAME)
        self.value = {}                 # плавные величины: имя → [сейчас, цель]
        self.hot, self.over, self.pressed = [], None, None
        self.code = None
        self.picked = None              # страница, открытая крупно; None — телефон
        self.quad, self.goal, self.share = None, None, 0.0
        self.line, self.line_at = ("page", "page"), 0.0
        self.fly = None                 # страница летит в ленту: (Page, откуда, когда)
        self.held_, self.scroll_ = None, 0.0
        self.wish = False               # собрать, как только всё дочитается
        self.note, self.note_at = "", 0.0
        self.born, self.last = time.monotonic(), time.monotonic()
        self.was = {}                   # когда страница дочиталась: такты загораются волной
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.beat)
        self.slow = QTimer(self)
        self.slow.setInterval(400)
        self.slow.timeout.connect(self.tick)
        self.guide = guide.Guide(self, lambda: None, "LOVI " + self.NAME)

    # --- жизнь ------------------------------------------------------------------------
    def start(self):
        self.born = time.monotonic()
        self.session.open(QColor(T["ac"]).name())
        self.show()
        self.raise_()
        self.setFocus()
        self.clock.start()
        self.slow.start()

    def shutdown(self):
        self.clock.stop()
        self.slow.stop()
        self.session.close()

    def close_desk(self):
        self.shutdown()
        self.left.emit()

    def tick(self):
        self.session.tick()
        self.on_change()

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()               # не видно — не рисуем
        super().hideEvent(event)

    def on_change(self):
        hub = self.session.hub
        address = hub.url if hub else ""
        if address != getattr(self, "address", None):
            self.address, self.code = address, None
            if address:
                import segno
                self.code = [[bool(v) for v in row] for row in segno.make(address, error="m", micro=False).matrix]
        for page in self.session.pages:
            if page.state == "done" and page.id not in self.was:
                self.was[page.id] = time.monotonic()
        if self.picked is not None and self.picked not in self.session.pages:
            self.picked = None
        if self.wish and not self.session.busy:
            self.gather()
        if self.session.phone and self.guide.isVisible():
            self.guide.dismiss()

    def on_frame(self):
        seen = self.session.seen
        self.goal = None if seen["quad"] is None else [QPointF(float(x), float(y)) for x, y in seen["quad"]]
        self.share = seen["share"]
        if seen["hint"] != self.line[0] and time.monotonic() - self.line_at > .55:
            self.line, self.line_at = (seen["hint"], self.line[0]), time.monotonic()

    def on_landed(self, page):
        box = self.live_box()
        spot = box
        if self.quad and self.session.phone:
            spot = QPolygonF([self.on_live(p) for p in self.quad]).boundingRect()
        self.fly = (page, spot, time.monotonic())
        if not self.session.phone:
            self.picked = page
        self.scroll_to(page)

    def say(self, line):
        self.note, self.note_at = line, time.monotonic()

    def gather(self):
        """Собрать партитуру; если что-то ещё читается — дождаться."""
        session = self.session
        if not session.pages and not session.busy:
            self.wish = False
            return self.sorry("Сначала сними или добавь хотя бы одну страницу")
        if session.busy:
            self.wish = True
            if session.resting and self.picked is None and session.pages:
                self.picked = session.pages[0]      # камера погашена: показываем, как читаются страницы
            return
        self.wish = False
        if not session.good:
            return self.sorry("Ни одна страница не прочиталась")
        try:
            score, places = session.gather()
        except Exception as problem:
            return self.sorry(f"Не собралось: {str(problem)[:80]}")
        session.close_link(thanks=True)
        self.shutdown()
        self.done.emit(score, places)

    def sorry(self, line):
        """Не вышло: говорим здесь и на телефоне, если его уже отпустили."""
        self.say(line)
        if self.session.resting:
            self.session.tell({"t": "sorry", "note": line + "."})

    def back_to_camera(self):
        self.wish, self.picked = False, None

    # --- плавность ----------------------------------------------------------------------
    def to(self, name, goal, first=None):
        """Величина плавно идёт к цели; возвращает, где она сейчас."""
        if name not in self.value:
            self.value[name] = [goal if first is None else first, goal]
        self.value[name][1] = goal
        return self.value[name][0]

    def beat(self):
        now = time.monotonic()
        step = min(.05, now - self.last)
        self.last = now
        k = 1.0 if reduced_motion() else 1 - math.exp(-step * 11)
        for pair in self.value.values():
            pair[0] += (pair[1] - pair[0]) * k
            if abs(pair[1] - pair[0]) < .0015:
                pair[0] = pair[1]
        if self.goal:
            pull = 1 - math.exp(-step * 20)
            self.quad = [a + (b - a) * pull for a, b in zip(self.quad, self.goal)] if self.quad else list(self.goal)
        self.update()

    # --- разметка ------------------------------------------------------------------------
    def stage(self):
        return QRectF(GAP, TOP + 64, self.width() - self.RAIL - 3 * GAP, self.height() - TOP - 64 - 78)

    def rail(self):
        return QRectF(self.width() - self.RAIL - GAP, TOP + 64, self.RAIL, self.height() - TOP - 64 - 78)

    def live_box(self):
        image = self.session.shown
        return fitted(image.size(), self.stage()) if image is not None else self.stage()

    def on_live(self, p):
        box = self.live_box()
        return QPointF(box.left() + p.x() * box.width(), box.top() + p.y() * box.height())

    @property
    def mode(self):
        if self.picked is not None:
            return "page"
        return "live" if self.session.phone and self.session.shown is not None else "ask" if self.session.asking else "code"

    # --- рисование --------------------------------------------------------------------------
    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        p.drawPixmap(0, 0, self.ground())
        self.hot = []
        mode = self.mode
        for name, draw in (("code", self.paint_code), ("ask", self.paint_ask), ("live", self.paint_live), ("page", self.paint_page)):
            seen = self.to("m." + name, 1.0 if mode == name else 0.0, 0.0)
            if seen > .01:
                p.save()
                p.setOpacity(seen)
                middle = self.stage().center()
                size = .97 + .03 * seen
                p.translate(middle)
                p.scale(size, size)
                p.translate(-middle)
                draw(p, now, mode == name)
                p.restore()
        self.paint_head(p)
        self.paint_rail(p, now)
        self.paint_foot(p, now)
        self.paint_fly(p, now)
        self.paint_note(p, now)

    def ground(self):
        """Фон с мягким светом снизу: считается один раз на размер окна и цвет."""
        ratio = self.devicePixelRatioF()
        key = (self.width(), self.height(), ratio, T["bg"], T["ac"], WINDOW["radius"])
        if getattr(self, "ground_for", None) != key:
            made = QPixmap(round(self.width() * ratio), round(self.height() * ratio))
            made.setDevicePixelRatio(ratio)
            made.fill(Qt.transparent)               # углы окна скруглены: за ними пусто
            glow = QRadialGradient(QPointF(self.stage().center().x(), self.height() + 120), self.width() * .55)
            glow.setColorAt(0, tinted(T["ac"], .13))
            glow.setColorAt(1, tinted(T["ac"], 0))
            p = QPainter(made)
            p.setRenderHint(QPainter.Antialiasing)
            shape = window_shape(QRectF(self.rect()))
            p.fillPath(shape, QColor(T["bg"]))
            p.fillPath(shape, glow)
            p.end()
            self.ground_, self.ground_for = made, key
        return self.ground_

    def big(self, page, leaf):
        """Лист в экранном размере вместе с тенью: крупную картинку каждый кадр не сжимаем."""
        ratio, pad = self.devicePixelRatioF(), 28
        key = (page.id, page.stamp, round(leaf.width()), round(leaf.height()), ratio)
        if getattr(self, "big_for", None) != key:
            size = QSize(math.ceil((leaf.width() + 2 * pad) * ratio), math.ceil((leaf.height() + 2 * pad) * ratio))
            made = QPixmap(size)
            made.setDevicePixelRatio(ratio)
            made.fill(Qt.transparent)
            p = QPainter(made)
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            box = QRectF(pad, pad, leaf.width(), leaf.height())
            p.setPen(Qt.NoPen)
            for grow, alpha in ((16, 8), (9, 14), (3, 24)):
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(box.adjusted(-grow, -grow + 8, grow, grow + 8), 12 + grow, 12 + grow)
            p.setClipPath(self.rounded(box, 12))
            small = page.wide.scaled(QSize(math.ceil(leaf.width() * ratio), math.ceil(leaf.height() * ratio)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            p.drawImage(box, small)
            p.end()
            self.big_, self.big_for = made, key
        return self.big_, pad

    def spot(self, box, key, active=True):
        """Место, которое можно нажать; возвращает, насколько оно подсвечено."""
        if active:
            self.hot.append((QRectF(box), key))
        return self.to(f"h.{key}", 1.0 if active and self.over == key else 0.0)

    def pill(self, p, box, line, key, icon="", main=False, active=True, quiet=False):
        lit = self.spot(box, key, active)
        press = self.to(f"p.{key}", 1.0 if self.pressed == key else 0.0)
        p.save()
        p.translate(box.center())
        p.scale(1 - .035 * press, 1 - .035 * press)
        p.translate(-box.center())
        p.setOpacity(p.opacity() * (1 if active else .45))
        p.setPen(Qt.NoPen)
        ground = blend(T["ac"], T["ac2"], lit) if main else blend(cool(), T["card"], lit)
        if quiet:
            ground = tinted(ground, .4 + .6 * lit)
        p.setBrush(ground)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        ink = T["on"] if main else T["fg"]
        p.setFont(face(14, 700))
        wide = p.fontMetrics().horizontalAdvance(line)
        x = box.center().x() - (wide + (28 if icon and line else 0)) / 2
        if icon:
            art.sign(p, icon, QRectF(x if line else box.center().x() - 10, box.center().y() - 10, 20, 20), QColor(ink))
        text(p, QRectF(x + (28 if icon else 0), box.top(), wide + 4, box.height()), line, 14, ink, 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        p.restore()

    def paint_head(self, p):
        box = QRectF(GAP, TOP + 4, 44, 44)
        lit = self.spot(box, "back")
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["card"], lit))
        p.drawEllipse(box)
        art.sign(p, "left", QRectF(box.center().x() - 10 - lit * 1.5, box.center().y() - 10, 20, 20), QColor(T["fg"]))
        text(p, QRectF(GAP + 56, TOP + 4, 400, 26), "Сканер нот", 19, T["fg"], 800, True, Qt.AlignLeft | Qt.AlignVCenter)
        phone = self.session.phone
        line = f"{phone.name} на связи" if phone else "Телефон вместо сканера: наведи, и ноты сами откроются в редакторе"
        x = GAP + 56
        if phone:
            beat = .5 + .5 * math.sin(time.monotonic() * 3.2)
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(T["ok"], .25 * beat))
            p.drawEllipse(QPointF(x + 5, TOP + 39), 6, 6)
            p.setBrush(QColor(T["ok"]))
            p.drawEllipse(QPointF(x + 5, TOP + 39), 3.5, 3.5)
            x += 16
        text(p, QRectF(x, TOP + 30, self.width() - x - self.RAIL - 2 * GAP, 18), line, 12, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)

    # --- код ---
    def paint_code(self, p, now, active):
        box = self.stage()
        side = min(236.0, box.height() * .42)
        art_wide = side * .86
        whole = art_wide + 54 + side
        top = box.top() + max(8, (box.height() - side - 236) / 2)
        left = box.center().x() - whole / 2
        self.picture(p, QRectF(left, top + (side - art_wide * 1.18) / 2, art_wide, art_wide * 1.18), now - self.born)
        plate = QRectF(left + art_wide + 54, top, side, side)
        self.paint_plate(p, plate, now)
        y = plate.bottom() + 26
        problem = self.session.problem
        text(p, QRectF(box.left(), y, box.width(), 34), problem or "Наведи камеру телефона на код", 25, T["fg"], 800, True)
        y += 50
        wide = min(212.0, (box.width() - 24) / 3)
        x = box.center().x() - (3 * wide + 24) / 2
        for n, (icon, title, note) in enumerate(self.STEPS):
            cell = QRectF(x + n * (wide + 12), y, wide, 104)
            born = ease((now - self.born - .12 - n * .09) / .5)
            p.save()
            p.setOpacity(p.opacity() * born)
            p.translate(0, (1 - born) * 22)
            card(p, cell, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(T["ac"], .16))
            p.drawEllipse(QRectF(cell.left() + 12, cell.top() + 12, 32, 32))
            art.sign(p, icon, QRectF(cell.left() + 19, cell.top() + 19, 18, 18), QColor(T["ac"]))
            text(p, QRectF(cell.left() + 52, cell.top() + 12, wide - 58, 32), title, 12, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)
            text(p, QRectF(cell.left() + 14, cell.top() + 54, wide - 26, 44), note, 11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
            p.restore()
        y += 118
        if y + 40 <= self.height() - 70:
            self.pill(p, QRectF(box.center().x() - 124, y, 248, 38), "Телефон ругается на сайт?", "guide", "shield", active=active, quiet=True)

    picture = staticmethod(art.page)

    def paint_plate(self, p, box, now):
        """Белая пластина с кодом; пока телефона нет, по ней проходит мягкий блик."""
        plate, pad = self.plate(box)
        p.drawPixmap(QPointF(box.left() - pad, box.top() - pad), plate)
        if not self.code:
            return
        p.save()
        p.setClipPath(self.rounded(box, 30))
        sweep = (now * .28) % 1.6 - .3
        beam = QLinearGradient(box.left() + box.width() * (sweep - .2), box.top(), box.left() + box.width() * (sweep + .2), box.bottom())
        for at, alpha in ((0, 0), (.5, .22), (1, 0)):
            beam.setColorAt(at, tinted(T["ac"], alpha))
        p.fillRect(box, beam)
        p.restore()

    def plate(self, box):
        ratio, pad = self.devicePixelRatioF(), 30
        key = (getattr(self, "address", ""), bool(self.code), round(box.width()), ratio)
        if getattr(self, "plate_for", None) != key:
            side = math.ceil((box.width() + 2 * pad) * ratio)
            made = QPixmap(side, side)
            made.setDevicePixelRatio(ratio)
            made.fill(Qt.transparent)
            p = QPainter(made)
            p.setRenderHint(QPainter.Antialiasing)
            own = QRectF(pad, pad, box.width(), box.height())
            p.setPen(Qt.NoPen)
            for grow, alpha in ((14, 8), (8, 14), (3, 22)):
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(own.adjusted(-grow, -grow + 8, grow, grow + 8), 30 + grow, 30 + grow)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(own, 30, 30)
            if self.code:
                cell = (own.width() - 26) / len(self.code)
                path = QPainterPath()
                path.setFillRule(Qt.WindingFill)
                for y, row in enumerate(self.code):
                    for x, dark in enumerate(row):
                        if dark:        # чуть внахлёст: иначе между клетками видны волоски
                            path.addRect(QRectF(own.left() + 13 + x * cell - .2, own.top() + 13 + y * cell - .2, cell + .4, cell + .4))
                p.fillPath(path, QColor("#161412"))
            else:
                art.sign(p, "wifi", QRectF(own.center().x() - 26, own.center().y() - 26, 52, 52), QColor("#C9C2B8"))
            p.end()
            self.plate_, self.plate_for = made, key
        return self.plate_, pad

    @staticmethod
    def rounded(box, radius):
        path = QPainterPath()
        path.addRoundedRect(QRectF(box), radius, radius)
        return path

    # --- телефон постучался ---
    def paint_ask(self, p, now, active):
        box = self.stage()
        middle = box.center()
        asking = self.session.asking
        for n in range(3):
            part = (now * .55 + n / 3) % 1
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tinted(T["ac"], (1 - part) * .5), 2))
            p.drawEllipse(QPointF(middle.x(), middle.y() - 70), 44 + part * 70, 44 + part * 70)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawEllipse(QPointF(middle.x(), middle.y() - 70), 46, 46)
        art.sign(p, "phone", QRectF(middle.x() - 21, middle.y() - 91, 42, 42), QColor(T["ac"]))
        name = asking.name if asking else "Телефон"
        text(p, QRectF(box.left(), middle.y() + 30, box.width(), 34), f"{name} хочет стать сканером", 25, T["fg"], 800, True)
        text(p, QRectF(box.left(), middle.y() + 66, box.width(), 22), "Разрешай, только если это твой телефон", 13, T["mu"], 500)
        self.pill(p, QRectF(middle.x() - 158, middle.y() + 108, 150, 46), "Отклонить", "no", active=active)
        self.pill(p, QRectF(middle.x() + 8, middle.y() + 108, 150, 46), "Разрешить", "yes", "ok", True, active)

    # --- живая картинка ---
    def paint_live(self, p, now, active):
        image = self.session.shown
        if image is None:
            return
        box = self.live_box()
        shape = self.rounded(box, 26)
        p.drawPixmap(box.topLeft(), self.frame_of(image, box))
        p.save()
        p.setClipRect(box, Qt.IntersectClip)
        fixing = self.session.fixing
        seen = self.to("quad", 1.0 if self.goal and not fixing else 0.0, 0.0)
        share = self.to("share", self.share)
        if self.quad and seen > .01:
            self.contour(p, [self.on_live(q) for q in self.quad], shape, seen, share)
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(tinted("#FFFFFF", .14), 1))
        p.drawPath(shape)
        self.paint_hint(p, box, now)
        show = self.to("fix", 1.0 if fixing else 0.0, 0.0)
        if fixing:
            self.fix_page = fixing
        if show > .01 and getattr(self, "fix_page", None):
            self.paint_fix(p, box, self.fix_page, show, now, active and bool(fixing))

    def frame_of(self, image, box):
        """Кадр в размере экрана со скруглёнными углами: один раз на кадр телефона, а не на каждый наш."""
        ratio = self.devicePixelRatioF()
        key = (id(image), round(box.width()), round(box.height()), ratio)
        if getattr(self, "frame_for", None) != key:
            size = QSize(math.ceil(box.width() * ratio), math.ceil(box.height() * ratio))
            made = QPixmap(size)
            made.setDevicePixelRatio(ratio)
            made.fill(Qt.transparent)
            p = QPainter(made)
            p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
            brush = QBrush(image)
            brush.setTransform(QTransform.fromScale(box.width() / image.width(), box.height() / image.height()))
            p.setPen(Qt.NoPen)
            p.setBrush(brush)
            p.drawRoundedRect(QRectF(0, 0, box.width(), box.height()), 26, 26)
            p.end()
            self.frame_, self.frame_for, self.frame_keep = made, key, image
        return self.frame_

    def contour(self, p, points, shape, seen, share):
        path = art.soft_polygon(points, 18)
        around = QPainterPath(shape)
        around.setFillRule(Qt.OddEvenFill)
        around.addPath(path)
        p.fillPath(around, QColor(10, 9, 8, int(110 * seen)))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(tinted("#FFFFFF", .55 * seen), 2))
        p.drawPath(path)
        if share > .01:
            length = path.length()
            for wide, alpha in ((14, .16), (8, .3), (4.5, 1)):
                pen = QPen(tinted(T["ac"], alpha * seen), wide, Qt.SolidLine, Qt.FlatCap)
                pen.setDashPattern([max(.01, length * share / wide), length / wide])
                p.setPen(pen)
                p.drawPath(path)
        p.setPen(QPen(tinted("#FFFFFF", seen), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for n in range(4):
            p.drawPath(art.corner(points[n - 1], points[n], points[(n + 1) % 4], 34, 18))

    def paint_hint(self, p, box, now):
        fresh, old = self.line
        icon, line = self.HINTS.get(fresh, self.HINTS["page"])
        p.setFont(face(15, 700))
        want = p.fontMetrics().horizontalAdvance(line) + 66
        wide = self.to("hint", want)
        pill = QRectF(box.center().x() - wide / 2, box.top() + 16, wide, 46)
        p.setPen(QPen(tinted("#FFFFFF", .13), 1))
        p.setBrush(QColor(16, 14, 13, 205))
        p.drawRoundedRect(pill, 23, 23)
        p.save()
        p.setClipPath(self.rounded(pill, 23), Qt.IntersectClip)
        part = ease((now - self.line_at) / .34)
        was = self.HINTS.get(old, self.HINTS["page"])
        for (sign, words), move, alpha in ((was, -26 * part, 1 - part), ((icon, line), 26 * (1 - part), part)):
            if alpha <= .01 or (words == line and old != fresh and alpha < 1 and move < 0 and part >= 1):
                continue
            p.save()
            p.setOpacity(p.opacity() * alpha)
            p.translate(0, move)
            p.setFont(face(15, 700))
            size = p.fontMetrics().horizontalAdvance(words) + 34
            x = pill.center().x() - size / 2
            art.sign(p, sign, QRectF(x, pill.center().y() - 11, 22, 22), QColor(T["ac"]))
            text(p, QRectF(x + 34, pill.top(), size, 46), words, 15, "#F6F2EC", 700, align=Qt.AlignLeft | Qt.AlignVCenter)
            p.restore()
        p.restore()

    def paint_fix(self, p, box, page, show, now, active):
        wide = min(470.0, box.width() - 32) if box.width() > 380 else min(470.0, self.stage().width() - 20)
        room = QRectF(self.stage().center().x() - wide / 2, box.bottom() - 164 + (1 - show) * 40, wide, 148)
        p.save()
        p.setOpacity(p.opacity() * show)
        p.setPen(QPen(tinted("#FFFFFF", .13), 1))
        p.setBrush(QColor(16, 14, 13, 225))
        p.drawRoundedRect(room, 26, 26)
        leaf = fitted(page.wide.size(), QRectF(room.left() + 14, room.top() + 12, 92, 124))
        p.save()
        p.setClipPath(self.rounded(leaf, 8), Qt.IntersectClip)
        p.drawImage(leaf, page.wide)
        self.zones(p, leaf, page, now)
        p.restore()
        x = room.left() + 122
        what = page.spots[0][4] if page.spots else "неразборчиво"
        text(p, QRectF(x, room.top() + 14, wide - 136, 24), f"Тут {what}", 17, "#F6F2EC", 800, True, Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(x, room.top() + 42, wide - 136, 50), "Сними этот кусок поближе. Он сам встанет на своё место.", 13,
             "#B9B2A8", 500, align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
        self.pill(p, QRectF(x, room.bottom() - 50, 176, 36), "Оставить как есть", "skip", active=active)
        p.restore()

    def zones(self, p, leaf, page, now):
        beat = .55 + .45 * math.sin(now * 4.4)
        for x0, y0, x1, y1, _ in page.spots:
            zone = QRectF(leaf.left() + x0 * leaf.width(), leaf.top() + y0 * leaf.height(), (x1 - x0) * leaf.width(), (y1 - y0) * leaf.height())
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.setBrush(tinted(T["ac"], .16 + .2 * beat))
            p.drawRoundedRect(zone, 6, 6)

    # --- лист крупно ---
    def paint_page(self, p, now, active):
        page = self.picked or getattr(self, "page_was", None)
        if page is None:
            return
        self.page_was = page
        box = self.stage()
        leaf = fitted(page.wide.size(), box.adjusted(0, 0, 0, -56))
        image, pad = self.big(page, leaf)
        p.drawPixmap(QPointF(leaf.left() - pad, leaf.top() - pad), image)
        p.save()
        p.setClipRect(leaf, Qt.IntersectClip)
        if page.state != "read" or page.share < .1:
            self.zones(p, leaf, page, now)
        if page.result:
            self.paint_bars(p, leaf, page, now)
        reads = self.to(f"r.{page.id}", 1.0 if page.state == "read" else 0.0, 0.0)
        if reads > .01:
            self.paint_beam(p, leaf, page, now, reads)
        p.restore()
        y = leaf.bottom() + 14
        line = self.about(page, True)
        icons = (("turn", "Повернуть"), ("again", "Прочитать заново"), ("bin", "Убрать страницу"))
        p.setFont(face(13, 600))
        wide = p.fontMetrics().horizontalAdvance(line) + 24
        x = box.center().x() - (wide + 3 * 44) / 2
        text(p, QRectF(x, y, wide, 40), line, 13, T["bad"] if page.state == "fail" else T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        for n, (kind, _) in enumerate(icons):
            cell = QRectF(x + wide + n * 44, y, 40, 40)
            lit = self.spot(cell, f"do.{kind}", active)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["card"], lit))
            p.drawEllipse(cell)
            art.sign(p, kind, QRectF(cell.center().x() - 10, cell.center().y() - 10, 20, 20), QColor(T["bad"] if kind == "bin" and lit > .5 else T["fg"]))

    def paint_bars(self, p, leaf, page, now):
        """Прочитанные такты загораются волной; шаткие остаются отмеченными."""
        since = now - self.was.get(page.id, now - 9)
        for n, (frame, sure) in enumerate(page.result["bars"]):
            part = since - n * .035
            if part <= 0:
                continue
            x0, y0, x1, y1 = frame
            zone = QRectF(leaf.left() + x0 * leaf.width(), leaf.top() + y0 * leaf.height(), (x1 - x0) * leaf.width(), (y1 - y0) * leaf.height())
            shaky = sure < reading.DOUBT or page.foggy(frame)
            glow = max(0.0, 1 - part / .7) if part < .7 else 0.0
            if glow:
                p.setPen(Qt.NoPen)
                p.setBrush(tinted(T["ac"] if shaky else T["ok"], .42 * glow))
                p.drawRoundedRect(zone, 7, 7)
            if shaky:
                p.setPen(QPen(tinted(T["ac"], ease(part / .4) * .9), 2))
                p.setBrush(tinted(T["ac"], .1))
                p.drawRoundedRect(zone.adjusted(1, 1, -1, -1), 7, 7)

    def paint_beam(self, p, leaf, page, now, reads):
        """Луч чтения: ходит по листу, позади остаётся тёплый след."""
        phase = (now * .42) % 2
        way = phase < 1
        place = (1 - math.cos(math.pi * phase)) / 2
        y = leaf.top() + leaf.height() * place
        tail = leaf.height() * .2 * (-1 if way else 1)
        veil = QLinearGradient(0, y + tail, 0, y)
        veil.setColorAt(0, tinted(T["ac"], 0))
        veil.setColorAt(1, tinted(T["ac"], .34 * reads))
        p.fillRect(QRectF(leaf.left(), min(y, y + tail), leaf.width(), abs(tail)), veil)
        for wide, alpha in ((12, .14), (6, .3), (2.4, 1)):
            p.setPen(QPen(tinted(T["ac"], alpha * reads), wide, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(leaf.left(), y), QPointF(leaf.right(), y))

    def about(self, page, long=False):
        if page is self.session.fixing:
            return "Жду крупный снимок куска" if long else "Переснять кусок"
        if page.state == "wait":
            return "Ждёт очереди"
        if page.state == "read":
            return f"{page.caption or 'Читаю'}" + ("" if "%" in page.caption else f" · {page.share * 100:.0f}%")
        if page.state == "fail":
            return page.error if long else "Не прочиталась"
        count, shaky = len(page.result["bars"]), len(page.doubts)
        words = f"{count} {plural(count, 'такт', 'такта', 'тактов')}"
        if page.spots and long:
            return words + f" · есть место, где {page.spots[0][4]}: лучше переснять"
        return words + (f" · проверить {shaky}" if shaky else f" · есть {page.spots[0][4]}" if page.spots else " · всё чётко")

    # --- лента страниц ---
    def leaf_box(self, n):
        rail = self.rail()
        return QRectF(rail.left(), rail.top() + self.RAIL_HEAD + n * (self.LEAF + 10) - self.to("scroll", self.scroll_), rail.width(), self.LEAF)

    def leaf_spot(self, page, box):
        """Где на карточке сама страница."""
        return fitted(page.wide.size(), QRectF(box.left() + 10, box.top() + 10, 62, self.LEAF - 20))

    def most_scroll(self):
        return max(0.0, len(self.session.pages) * (self.LEAF + 10) - (self.rail().height() - self.RAIL_HEAD))

    def scroll_to(self, page):
        if page in self.session.pages:
            self.scroll_ = max(0.0, min(self.most_scroll(), (self.session.pages.index(page) + 1) * (self.LEAF + 10) - (self.rail().height() - self.RAIL_HEAD)))

    def paint_rail(self, p, now):
        rail, pages = self.rail(), self.session.pages
        text(p, QRectF(rail.left() + 4, rail.top(), rail.width(), 26), "Страницы", 15, T["fg"], 800, True, Qt.AlignLeft | Qt.AlignVCenter)
        if pages:
            text(p, QRectF(rail.left() + 94, rail.top() + 1, 60, 26), str(len(pages)), 13, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        view = QRectF(rail.left() - 6, rail.top() + 34, rail.width() + 12, rail.height() - 34)
        self.scroll_ = max(0.0, min(self.most_scroll(), self.scroll_))
        empty = self.to("empty", 0.0 if pages else 1.0)
        if empty > .01:
            self.paint_drop(p, view.adjusted(6, 6, -6, 0), empty, now)
        p.save()
        p.setClipRect(view, Qt.IntersectClip)
        for n, page in enumerate(pages):
            if self.held_ and self.held_[0] is page:
                continue
            place = self.to(f"y.{page.id}", float(n), float(n) + .5)
            self.paint_leaf(p, page, self.leaf_box(place), n, now, view)
        if self.held_ and self.held_[0] in pages:
            page, y = self.held_[0], self.held_[1]
            self.paint_leaf(p, page, QRectF(rail.left(), y, rail.width(), self.LEAF), pages.index(page), now, view, True)
        p.restore()

    def paint_drop(self, p, box, seen, now):
        lit = self.spot(box, "files", seen > .5)
        p.save()
        p.setOpacity(p.opacity() * seen)
        pen = QPen(blend(T["line"], T["ac"], lit), 1.8, Qt.CustomDashLine, Qt.RoundCap)
        pen.setDashPattern([4, 5])
        pen.setDashOffset(-now * 5 * lit)
        p.setPen(pen)
        p.setBrush(tinted(T["card"], .35 + .4 * lit))
        p.drawRoundedRect(box, 24, 24)
        c = box.center()
        art.sign(p, "pictures", QRectF(c.x() - 24, c.y() - 74 - 4 * lit, 48, 48), blend(T["mu"], T["ac"], lit))
        text(p, QRectF(box.left() + 16, c.y() - 14, box.width() - 32, 44), "Уже есть фото или PDF?", 15, T["fg"], 800, True)
        text(p, QRectF(box.left() + 22, c.y() + 26, box.width() - 44, 60), "Перетащи сюда или нажми, чтобы выбрать", 12, T["mu"], 500, align=Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap)
        p.restore()

    def paint_leaf(self, p, page, box, n, now, view, held=False):
        if not box.intersects(view):
            return
        key = f"leaf.{page.id}"
        seen = self.to(f"b.{page.id}", 1.0, 0.0)
        lit = self.spot(box, key) if box.center().y() > view.top() else 0
        chosen = self.to(f"c.{page.id}", 1.0 if self.picked is page else 0.0)
        p.save()
        p.setOpacity(p.opacity() * seen)
        if held:
            p.setPen(Qt.NoPen)
            for grow, alpha in ((12, 14), (5, 26)):
                p.setBrush(QColor(0, 0, 0, alpha))
                p.drawRoundedRect(box.adjusted(-grow, -grow + 8, grow, grow + 8), 20 + grow, 20 + grow)
        card(p, box, 20, blend(cool(), T["card"], max(lit, chosen, float(held))), blend(T["line"], T["ac"], chosen))
        flying = self.fly and self.fly[0] is page
        leaf = self.leaf_spot(page, box)
        if not flying:
            p.save()
            p.setClipPath(self.rounded(leaf, 5), Qt.IntersectClip)
            p.setRenderHint(p.RenderHint.SmoothPixmapTransform)
            p.drawImage(leaf, self.tiny(page))
            p.restore()
        x = box.left() + 84
        text(p, QRectF(x, box.top() + 20, 130, 22), f"Страница {n + 1}", 14, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        tone = T["bad"] if page.state == "fail" else T["ac"] if page is self.session.fixing or page.doubts or page.spots else T["mu"]
        text(p, QRectF(x, box.top() + 43, box.width() - 94, 34), self.about(page), 11, tone, 600, align=Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap)
        going = self.to(f"g.{page.id}", 1.0 if page.state in ("read", "wait") else 0.0, 0.0)
        if going > .01:             # полоска хода по низу карточки
            line = QRectF(x, box.bottom() - 18, box.width() - 102, 4)
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(T["mu"], .22 * going))
            p.drawRoundedRect(line, 2, 2)
            part = self.to(f"s.{page.id}", page.share, 0.0)
            if part > .01:
                p.setBrush(tinted(T["ac"], going))
                p.drawRoundedRect(QRectF(line.left(), line.top(), max(4.0, line.width() * part), 4), 2, 2)
        done = self.to(f"d.{page.id}", 1.0 if page.state == "done" else 0.0, 0.0)
        if done > .01 and lit < .5:
            c = QPointF(box.right() - 22, box.top() + 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if page.doubts or page.spots else T["ok"]))
            p.drawEllipse(c, 9 * done, 9 * done)
            art.sign(p, "eye" if page.doubts or page.spots else "ok", QRectF(c.x() - 6 * done, c.y() - 6 * done, 12 * done, 12 * done), QColor("#FFFFFF"), 2.6)
        if lit > .01 and not held:
            cell = QRectF(box.right() - 36, box.top() + 8, 28, 28)
            hot = self.spot(cell, f"drop.{page.id}")
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(blend(cool(), T["bad"], hot), lit))
            p.drawEllipse(cell)
            art.sign(p, "close", QRectF(cell.center().x() - 7, cell.center().y() - 7, 14, 14), tinted("#FFFFFF" if hot > .5 else T["fg"], lit))
        p.restore()

    def tiny(self, page):
        """Уменьшенная заранее копия: из крупной на лету вышло бы зернисто."""
        ratio = self.devicePixelRatioF()
        stamp = (page.stamp, ratio)
        if getattr(page, "small_for", None) != stamp:
            page.small = page.wide.scaled(QSize(round(62 * ratio), round((self.LEAF - 20) * ratio)), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            page.small_for = stamp
        return page.small

    # --- низ ---
    def paint_foot(self, p, now):
        session, y = self.session, self.height() - 64
        self.pill(p, QRectF(GAP, y, 190, 46), "Добавить файлы", "files2", "plus")
        x = GAP + 202
        if self.picked is not None:
            back = "Вернуться к камере" if session.phone else "Подключить телефон"
            self.pill(p, QRectF(x, y, 226, 46), back, "camera", "phone")
        elif session.phone:
            self.pill(p, QRectF(x, y, 132, 46), "Снять", "shoot", "shot")
        ready = bool(session.pages)
        box = QRectF(self.width() - GAP - self.RAIL, y, self.RAIL, 46)
        line = "Дочитываю…" if self.wish else "Собрать партитуру"
        self.pill(p, box, line, "gather", "wait" if self.wish else "score", True, ready and not self.wish)
        if self.wish:
            part = sum(q.share if q.state == "read" else float(q.state != "wait") for q in session.pages) / max(1, len(session.pages))
            p.save()
            p.setClipPath(self.rounded(box, 23))
            p.fillRect(QRectF(box.left(), box.bottom() - 4, box.width() * self.to("all", part, 0.0), 4), tinted("#FFFFFF", .8))
            p.restore()

    def paint_fly(self, p, now):
        """Снятая страница перелетает из кадра в ленту."""
        if not self.fly:
            return
        page, start, since = self.fly
        part = (now - since) / .62
        if part >= 1 or page not in self.session.pages:
            self.fly = None
            return
        n = self.session.pages.index(page)
        goal = self.leaf_spot(page, self.leaf_box(n))
        k = part * part * (3 - 2 * part)
        a, b = QPointF(start.center()), QPointF(goal.center())
        c = a + (b - a) * k + QPointF(0, -90 * math.sin(math.pi * k))
        w, h = start.width() + (goal.width() - start.width()) * k, start.height() + (goal.height() - start.height()) * k
        box = QRectF(c.x() - w / 2, c.y() - h / 2, w, h)
        p.setPen(Qt.NoPen)
        for grow, alpha in ((14, 12), (6, 24)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 10, grow, grow + 10), 8 + grow, 8 + grow)
        p.save()
        p.translate(c)
        p.rotate(-7 * math.sin(math.pi * k))
        p.translate(-c)
        p.setClipPath(self.rounded(box, 8))
        p.drawImage(box, page.wide)
        p.fillRect(box, QColor(255, 255, 255, int(190 * max(0.0, 1 - part / .3))))     # вспышка снимка
        p.restore()

    def note_top(self):
        return self.height() - 126

    def paint_note(self, p, now):
        part = now - self.note_at
        if not self.note or part > 3.4:
            return
        seen = ease(part / .25) * (1 - ease((part - 3) / .4))
        p.setFont(face(13, 600))
        wide = p.fontMetrics().horizontalAdvance(self.note) + 40
        box = QRectF(self.stage().center().x() - wide / 2, self.note_top() + (1 - seen) * 16, wide, 40)
        p.save()
        p.setOpacity(seen)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(box, 20, 20)
        text(p, box, self.note, 13, T["bg"], 600)
        p.restore()

    # --- мышь и клавиши -------------------------------------------------------------------------
    def key_at(self, point):
        return next((key for box, key in reversed(self.hot) if box.contains(point)), None)

    def leaf_of(self, key):
        number = int(key.rpartition(".")[2])
        return next((page for page in self.session.pages if page.id == number), None)

    def mouseMoveEvent(self, event):
        if self.carried:
            return event.ignore()
        at = event.position()
        if self.pressed and self.pressed.startswith("leaf.") and (self.held_ or (at - self.from_).manhattanLength() > 8):
            page = self.leaf_of(self.pressed)
            if page:
                self.held_ = [page, at.y() - self.hold]
                place = round((self.held_[1] - self.leaf_box(0).top()) / (self.LEAF + 10))
                place = max(0, min(len(self.session.pages) - 1, place))
                if self.session.pages.index(page) != place:
                    self.session.move(page, place)
            return
        self.over = self.key_at(at)
        self.setCursor(Qt.PointingHandCursor if self.over else Qt.ArrowCursor)

    def leaveEvent(self, _):
        self.over = None

    HEAD = 56           # полоса сверху, за которую таскают окно
    carried = False     # сейчас тащат окно, а не лист

    def on_head(self, event):
        """Пустое место шапки: мышь отдаём окну. Полотно лежит во всё окно и раньше её съедало."""
        at = event.position()
        return self.mapTo(self.window(), at.toPoint()).y() < self.HEAD and not self.key_at(at)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self.on_head(event):
            return event.ignore()
        self.mousePressEvent(event)

    def mousePressEvent(self, event):
        self.carried = event.button() == Qt.LeftButton and self.on_head(event)
        if self.carried:
            self.pressed = None
            return event.ignore()
        if event.button() != Qt.LeftButton:
            return
        self.pressed, self.from_ = self.key_at(event.position()), event.position()
        if self.pressed and self.pressed.startswith("leaf."):
            page = self.leaf_of(self.pressed)
            if page:
                self.hold = event.position().y() - self.leaf_box(self.session.pages.index(page)).top()

    def mouseReleaseEvent(self, event):
        if self.carried:
            self.carried = False
            return event.ignore()
        key, self.pressed = self.pressed, None
        if self.held_:
            page, y = self.held_
            self.value[f"y.{page.id}"] = [(y - self.leaf_box(0).top()) / (self.LEAF + 10), float(self.session.pages.index(page))]
            self.held_ = None
            return
        if key and key == self.key_at(event.position()):
            self.act(key)

    def act(self, key):
        session = self.session
        if key == "back":
            self.close_desk()
        elif key in ("files", "files2"):
            self.browse()
        elif key == "guide":
            self.guide.place(QRectF(self.rect()).adjusted(16, 16, -16, -16))
            self.guide.open(session.ip)
        elif key in ("yes", "no") and session.hub:
            session.hub.answer(key == "yes")
            self.picked = None if key == "yes" else self.picked
        elif key == "skip":
            session.skip()
        elif key == "camera":
            self.picked = None
        elif key == "shoot":
            session.tell({"t": "shoot"})
        elif key == "gather":
            self.gather()
        elif key.startswith("leaf."):
            page = self.leaf_of(key)
            self.picked = None if page is self.picked and session.phone else page
        elif key.startswith("drop."):
            page = self.leaf_of(key)
            if page:
                session.drop(page)
        elif self.picked in session.pages:
            page, place = self.picked, session.pages.index(self.picked)
            if key == "do.turn":
                session.turn(page)
                self.picked = session.pages[place]
            elif key == "do.again" and page.state in ("done", "fail"):
                self.was.pop(page.id, None)
                session.redo(page)
            elif key == "do.bin":
                session.drop(page)

    def wheelEvent(self, event):
        if self.rail().contains(event.position()):
            self.scroll_ = max(0.0, min(self.most_scroll(), self.scroll_ - (event.pixelDelta().y() or event.angleDelta().y() * .8)))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            if self.picked is not None and self.session.phone:
                self.picked = None
            else:
                self.close_desk()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.act("yes") if self.mode == "ask" else self.gather()
        elif event.key() == Qt.Key_Space and self.mode == "live":
            self.act("shoot")
        elif event.key() == Qt.Key_Delete and self.picked is not None:
            self.session.drop(self.picked)

    def event(self, event):
        if event.type() == QEvent.ToolTip:
            tips = {"do.turn": "Повернуть", "do.again": "Прочитать заново", "do.bin": "Убрать страницу", "back": "Назад к нотам"}
            self.setToolTip(tips.get(self.over, ""))
        return super().event(event)

    # --- файлы -------------------------------------------------------------------------------------
    def browse(self):
        paths, _ = QFileDialog.getOpenFileNames(self.window(), self.PICK, "", self.MASK)
        if paths:
            self.session.bring(paths)

    def dragEnterEvent(self, event):
        if self.files(event):
            event.acceptProposedAction()
            self.over = "files"

    def dragLeaveEvent(self, _):
        self.over = None

    def dropEvent(self, event):
        self.over = None
        self.session.bring(self.files(event))
        event.acceptProposedAction()

    @staticmethod
    def files(event):
        return [u.toLocalFile() for u in event.mimeData().urls() if u.toLocalFile().lower().endswith((".pdf", *PICTURES))]


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many
