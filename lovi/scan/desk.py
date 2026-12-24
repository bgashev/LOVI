"""Экран «Сканера»: код для телефона, живая камера, лист с переливом «снимок → чистая страница»,
вид страниц справа, лента слева и сохранение. Холст и движение общие со сканером нот."""
import math
import os
import threading
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFileDialog

from .. import heavy, toolwork
from ..omr import art
from ..omr import desk as base
from ..omr.desk import blend, ease, fitted, plural, tinted
from ..omr.session import PICTURES
from ..showcase import glass_lens
from ..studio import TOP, card, face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T, reduced_motion
from . import ink, sheetart
from .session import HIGH, LOW, Session

GAP, PANEL = base.GAP, 268
FORMATS = (("pdf", "PDF"), ("jpg", "JPG"), ("png", "PNG"))
LEVELS = (("light", "Лёгкий"), ("normal", "Обычный"), ("best", "Максимум"))
SIZES = (("a4", "Лист А4"), ("own", "Как снят"))
START = {"kind": "pdf", "quality": "normal", "size": "a4", "text": True, "folder": ""}
TIPS = {"tool.turn": "Повернуть", "tool.frame": "Рамка листа", "tool.curtain": "Сравнить со снимком", "tool.bin": "Убрать лист",
        "tool.out": "Отдалить", "tool.in": "Приблизить", "tool.fit": "Вписать", "back": "Назад к инструментам",
        "gear": "Формат, качество и папка", "reset": "Вернуть как было", "star": "Сделать этот вид обычным для всех сканов", "smart": "Маленькая нейросеть возвращает буквам и рисунку чёткие края", "plus": "Добавить фото и PDF"}


def weight(size):
    return f"{size / 1048576:.1f} МБ".replace(".", ",") if size >= 1048576 else f"{max(1, size // 1024)} КБ"


class Desk(base.Desk):
    SESSION, NAME, PICK = Session, "Сканер", "Фото и PDF"
    MASK = "Фото и PDF (*.pdf " + " ".join("*" + e for e in PICTURES) + ")"
    RAIL, LEAF, RAIL_HEAD = 104, 150, 4
    HINTS = {**base.HINTS, "page": ("page", "Наведи телефон на лист"), "next": ("next", "Снято. Клади следующий лист"),
             "music": ("page", "Не вижу листа")}
    STEPS = (("scan", "Наведи камеру на код", "Телефон и компьютер в одной сети"),
             ("shield", "Телефон предупредит о сайте", "Так и должно быть: сайт открывает твой компьютер"),
             ("tap", "Нажми «Начать»", "И разреши телефон здесь"))
    picture = staticmethod(sheetart.page)
    saved = Signal(dict)
    remember = Signal(dict)
    send = Signal(list, str)            # (файлы, куда: phone, llm)

    def __init__(self, parent, options=None):
        super().__init__(parent)
        self.options = {**START, **{k: v for k, v in (options or {}).items() if k in START}}
        self.default = ink.look_of((options or {}).get("look"))       # вид, с которым приходят новые листы
        self.session.look = self.default
        self.zoom, self.pan, self.drag = 1.0, QPointF(0, 0), None
        self.curtain = None             # доля видимой части листа, до которой показан снимок; None — шторки нет
        self.frame, self.frame_page = None, None        # четыре угла в правке
        self.gear = False
        self.result, self.result_at = None, 0.0
        self.saving, self.stop_saving = None, threading.Event()     # (доля, подпись)
        self.failed = ""
        self.pix = {}                   # картинки листа в экранном размере
        self.saved.connect(self.on_saved)
        self.session.finished.disconnect()
        self.session.finished.connect(self.phone_done)
        self.unpack = False             # телефон закончил: открыть листы, когда последний расправится

    # --- разметка ------------------------------------------------------------------------
    def shown_rail(self):
        return self.to("rail", 1.0 if self.session.pages or self.session.coming else 0.0, 0.0)

    def stage(self):
        left = GAP + self.shown_rail() * (self.RAIL + GAP)
        return QRectF(left, TOP + 60, self.width() - left - PANEL - 2 * GAP, self.height() - TOP - 60 - 78)

    def rail(self):
        away = (1 - self.shown_rail()) * (self.RAIL + GAP + 10)
        return QRectF(GAP - away, TOP + 60, self.RAIL, self.height() - TOP - 60 - 78)

    def panel(self):
        return QRectF(self.width() - PANEL - GAP, TOP + 8, PANEL, self.height() - TOP - 8 - 78)

    def leaf_spot(self, page, box):
        return fitted(page.wide.size(), QRectF(box.left() + 9, box.top() + 4, box.width() - 18, box.height() - 32))

    @property
    def mode(self):
        if self.result:
            return "done"
        if self.frame is not None:
            return "frame"
        return super().mode

    def shown_page(self):
        """Чей вид меняем справа: открытый лист, иначе последний снятый."""
        pages = self.session.pages
        return self.picked if self.picked in pages else pages[-1] if pages else None

    # --- события -------------------------------------------------------------------------
    def on_landed(self, page):
        super().on_landed(page)
        if self.session.phone:
            return
        self.choose(page)

    def choose(self, page):
        if page is not self.picked:
            if self.picked is not None:
                self.picked.rest()
            self.zoom, self.pan, self.curtain = 1.0, QPointF(0, 0), None
            self.pix = {}
        self.picked, self.result = page, None
        if page is not None:
            self.session.ask_paint(page, HIGH)

    def gather(self):
        """Сохранить; если листы ещё расправляются — дождаться."""
        session = self.session
        if self.saving:
            return
        if not session.pages and not session.busy:
            self.wish = False
            return self.say("Сначала сними или добавь хотя бы один лист")
        if session.busy:
            self.wish = True
            return
        self.wish, self.gear, self.frame = False, False, None
        if self.picked is None and not session.phone:
            self.choose(session.pages[0])
        ask = {**self.options, "pages": [{"flat": p.flat, "look": p.look.pack()} for p in session.good], "name": "",
               "folder": self.folder(), "settings": self.settings()}
        self.stop_saving = stop = threading.Event()
        self.saving, self.failed = (0.0, "Собираю"), ""

        def work():
            try:
                made = heavy.book(ask, lambda share, line="": setattr(self, "saving", (share, line)), stop.is_set)
            except toolwork.Cancelled:
                made = {"stopped": True}
            except Exception as problem:
                made = {"error": str(problem)[:120] or "не получилось"}
            try:
                self.saved.emit(made)
            except RuntimeError:
                pass                    # окно закрыли, пока сохраняли
        threading.Thread(target=work, daemon=True).start()

    def phone_done(self):
        """На телефоне нажали «Готово»: телефон можно убрать, листы открываем для проверки."""
        self.unpack = True
        self.on_change()

    def on_change(self):
        super().on_change()
        if not self.unpack or self.session.busy:
            return
        self.unpack = False
        if not self.session.pages:
            return self.sorry("Ни одного листа ещё нет")
        self.choose(self.session.pages[0])
        self.scroll_ = 0.0
        self.say("Выбери вид и сохрани")

    def back_to_camera(self):
        self.unpack = self.wish = False
        self.choose(None)

    def folder(self):
        return self.options["folder"] or os.path.expanduser("~")

    def settings(self):
        return {}

    def on_saved(self, made):
        self.saving = None
        if made.get("stopped"):
            return
        if made.get("error"):
            return self.say(f"Не сохранилось: {made['error']}")
        self.result, self.result_at = made, time.monotonic()
        self.picked = None
        if made["notes"]:
            self.say(made["notes"][0])

    def option(self, name, value):
        self.options[name] = value
        self.remember.emit({**self.options, "look": self.default.pack()})

    # --- рисование ---------------------------------------------------------------------------
    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        p.drawPixmap(0, 0, self.ground())
        self.hot = []
        mode = self.mode
        for name, draw in (("code", self.paint_code), ("ask", self.paint_ask), ("live", self.paint_live),
                           ("page", self.paint_page), ("frame", self.paint_frame), ("done", self.paint_done)):
            seen = self.to("m." + name, 1.0 if mode == name else 0.0, 0.0)
            if seen > .01:
                p.save()
                p.setOpacity(seen)
                middle, size = self.stage().center(), .975 + .025 * seen
                p.translate(middle)
                p.scale(size, size)
                p.translate(-middle)
                draw(p, now, mode == name)
                p.restore()
        self.paint_head(p)
        self.paint_rail(p, now)
        self.paint_panel(p, now)
        self.paint_foot(p, now)
        self.paint_gear(p, now)
        self.paint_fly(p, now)
        self.paint_note(p, now)

    def paint_head(self, p):
        x, phone = GAP + 56, self.session.phone
        text(p, QRectF(x, TOP + 4, 300, 26), self.NAME, 19, T["fg"], 800, True, Qt.AlignLeft | Qt.AlignVCenter)
        line = f"{phone.name} на связи" if phone else "Бумага в чистый PDF: телефоном или из готовых фото"
        if phone:
            beat = .5 + .5 * math.sin(time.monotonic() * 3.2)
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(T["ok"], .25 * beat))
            p.drawEllipse(QPointF(x + 5, TOP + 39), 6, 6)
            p.setBrush(QColor(T["ok"]))
            p.drawEllipse(QPointF(x + 5, TOP + 39), 3.5, 3.5)
            x += 16
        text(p, QRectF(x, TOP + 30, self.panel().left() - x - GAP, 18), line, 12, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)

    # --- лист крупно ---
    def leaf(self, page):
        box = fitted(page.wide.size(), self.stage().adjusted(6, 0, -6, -60))
        k = self.to("zoom", self.zoom)
        whole = QRectF(0, 0, box.width() * k, box.height() * k)
        whole.moveCenter(box.center() + self.pan)
        return whole

    def view(self):
        return self.stage().adjusted(0, 0, 0, -56)

    def shot(self, name, image, stamp, leaf, view):
        """Видимая часть картинки в точках экрана: пока ничего не меняется, рисуем готовое."""
        ratio, part = self.devicePixelRatioF(), leaf.intersected(view)
        key = (stamp, image.width(), ratio, *(round(v, 1) for v in (*leaf.getRect(), *part.getRect())))
        if self.pix.get(name, (None,))[0] != key:
            size = QSize(max(1, math.ceil(part.width() * ratio)), max(1, math.ceil(part.height() * ratio)))
            kx, ky = image.width() / leaf.width(), image.height() / leaf.height()
            source = QRectF((part.left() - leaf.left()) * kx, (part.top() - leaf.top()) * ky, part.width() * kx, part.height() * ky)
            piece = image.copy(source.toAlignedRect().intersected(image.rect()))
            made = QPixmap.fromImage(piece.scaled(size, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
            self.pix[name] = key, made
        return self.pix[name][1], part

    def paint_page(self, p, now, active):
        page = self.picked or getattr(self, "page_was", None)
        if page is None or page.wide is None:
            return
        self.page_was = page
        view, leaf = self.view(), self.leaf(page)
        p.save()
        seat = leaf.intersected(view)         # приближенный лист лежит в своём окне, а не поверх соседей
        p.setPen(Qt.NoPen)
        for grow, alpha in ((16, 7), (9, 12), (3, 22)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(seat.adjusted(-grow, -grow + 8, grow, grow + 8), 6 + grow, 6 + grow)
        p.restore()
        p.save()
        shape = self.rounded(seat, 6 + 8 * min(1.0, max(0.0, self.to("zoom", self.zoom) - 1)))
        p.setClipPath(shape, Qt.IntersectClip)
        pix, part = self.shot("now", page.wide, (page.id, page.stamp), leaf, view)
        p.drawPixmap(part, pix, QRectF(pix.rect()))
        first = page.was is page.before
        long = 1.25 if first else .5
        t = 1.0 if reduced_motion() else (now - page.changed_at) / long
        if page.was is not None and t < 1 and self.curtain is None:
            self.paint_reveal(p, page, leaf, view, part, max(0.0, t), first)
        show = self.to("curtain", 1.0 if self.curtain is not None else 0.0, 0.0)
        if self.curtain is not None:
            self.curtain_was = self.curtain
        if show > .01:
            self.paint_curtain(p, page, leaf, view, part, show)
        if page.state == "wait":
            p.fillRect(leaf, tinted(T["bg"], .45))
        p.restore()
        if active:
            self.hot.append((leaf.intersected(view), "sheet"))
            if self.curtain is not None:
                seen = leaf.intersected(view)
                x = seen.left() + seen.width() * self.curtain
                self.curtain_box = seen
                self.hot.append((QRectF(x - 22, seen.top(), 44, seen.height()), "curtain"))
        self.paint_tools(p, page, active)

    def paint_reveal(self, p, page, leaf, view, part, t, first):
        """Луч проходит по листу: выше уже чистая страница, ниже ещё снимок."""
        k = t * t * (3 - 2 * t)
        y = leaf.top() + leaf.height() * k
        pix, _ = self.shot("was", page.was, (page.id, "b" if first else page.changed_at), leaf, view)
        p.save()
        p.setClipRect(QRectF(leaf.left(), y, leaf.width(), leaf.bottom() - y), Qt.IntersectClip)
        p.drawPixmap(part, pix, QRectF(pix.rect()))
        p.restore()
        glow = math.sin(math.pi * min(1.0, t * 1.02)) ** .5
        high = leaf.height() * (.14 if first else .07)
        veil = QLinearGradient(0, y - high, 0, y)
        veil.setColorAt(0, tinted(T["ac"], 0))
        veil.setColorAt(1, tinted(T["ac"], .30 * glow))
        p.fillRect(QRectF(leaf.left(), y - high, leaf.width(), high), veil)
        for wide, alpha in ((12, .14), (6, .3), (2.4, 1)):
            p.setPen(QPen(tinted(T["ac"], alpha * glow), wide))
            p.drawLine(QPointF(leaf.left(), y), QPointF(leaf.right(), y))

    def paint_curtain(self, p, page, leaf, view, part, show):
        seen = leaf.intersected(view)           # лист под шторкой ездит, а сама она стоит на месте
        x = seen.left() + seen.width() * self.curtain_was
        pix, _ = self.shot("before", page.before, (page.id, "c", page.before.cacheKey()), leaf, view)
        p.save()
        p.setOpacity(p.opacity() * show)
        p.save()
        p.setClipRect(QRectF(leaf.left(), leaf.top(), x - leaf.left(), leaf.height()), Qt.IntersectClip)
        p.drawPixmap(part, pix, QRectF(pix.rect()))
        p.restore()
        p.setPen(QPen(QColor(0, 0, 0, 50), 5))
        p.drawLine(QPointF(x, leaf.top()), QPointF(x, leaf.bottom()))
        p.setPen(QPen(QColor("#FFFFFF"), 2.4))
        p.drawLine(QPointF(x, leaf.top()), QPointF(x, leaf.bottom()))
        middle = QPointF(x, leaf.intersected(view).center().y())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 40))
        p.drawEllipse(middle + QPointF(0, 2), 21, 21)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(middle, 19, 19)
        p.setPen(QPen(QColor("#2A2723"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for side in (-1, 1):
            p.drawPolyline([middle + QPointF(side * 5, -5), middle + QPointF(side * 10, 0), middle + QPointF(side * 5, 5)])
        seen = leaf.intersected(view)
        for words, left, room in (("Снимок", seen.left() + 12, x - seen.left()), ("Скан", seen.right() - 12 - 62, seen.right() - x)):
            if room > 100:
                box = QRectF(left, seen.top() + 12, 78 if words == "Снимок" else 62, 28)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(16, 14, 13, 190))
                p.drawRoundedRect(box, 14, 14)
                text(p, box, words, 12, "#F6F2EC", 700)
        p.restore()

    def paint_tools(self, p, page, active):
        """Действия с листом: одна капсула под ним."""
        keys = ("turn", "frame", "curtain", "|", "out", "fit", "in", "|", "bin")
        size = {"|": 13, "fit": 58}
        wide = sum(size.get(k, 42) for k in keys) + 12
        stage = self.stage()
        body = QRectF(stage.center().x() - wide / 2, stage.bottom() - 46, wide, 46)
        soft = bool(page.spots)
        if soft or page.error:
            line = page.error or f"Снимок {page.spots[0][4]}: лучше переснять"
            p.setFont(face(12, 700))
            long = p.fontMetrics().horizontalAdvance(line) + 48
            note = QRectF(stage.center().x() - long / 2, stage.top() + 10, long, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(16, 14, 13, 205))
            p.drawRoundedRect(note, 16, 16)
            art.sign(p, "blur", QRectF(note.left() + 11, note.top() + 7, 18, 18), QColor("#FFB23E"))
            text(p, note.adjusted(36, 0, -8, 0), line, 12, "#F6F2EC", 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["card"], .35))
        p.drawRoundedRect(body, 23, 23)
        x = body.left() + 6
        for key in keys:
            cell = QRectF(x, body.top() + 4, size.get(key, 42), 38)
            x += cell.width()
            if key == "|":
                p.setPen(QPen(tinted(T["mu"], .3), 1.4))
                p.drawLine(QPointF(cell.center().x(), cell.top() + 9), QPointF(cell.center().x(), cell.bottom() - 9))
                continue
            name = f"tool.{key}"
            lit = self.spot(cell, name, active)
            on = self.to(f"on.{key}", 1.0 if key == "curtain" and self.curtain is not None else 0.0)
            p.setPen(Qt.NoPen)
            if lit > .01 or on > .01:
                p.setBrush(blend(tinted(T["fg"], .1 * lit), T["ac"], on) if on > .01 else tinted(T["fg"], .1 * lit))
                p.drawRoundedRect(cell.adjusted(2, 0, -2, 0), 19, 19)
            if key == "fit":
                text(p, cell, f"{round(self.zoom * 100)}%", 12, T["fg"], 700)
                continue
            tone = QColor(T["bad"]) if key == "bin" and lit > .4 else blend(T["fg"], T["on"], on)
            sheetart.sign(p, key, QRectF(cell.center().x() - 10, cell.center().y() - 10, 20, 20), tone)

    # --- рамка листа ---
    def paint_frame(self, p, now, active):
        page = self.frame_page
        if page is None or getattr(self, "raw", None) is None:
            return
        stage = self.stage()
        box = fitted(self.raw.size(), stage.adjusted(24, 6, -24, -66))
        self.frame_box = box
        pix, part = self.shot("raw", self.raw, page.id, box, stage)
        p.save()
        p.setClipPath(self.rounded(box, 14), Qt.IntersectClip)
        p.drawPixmap(part, pix, QRectF(pix.rect()))
        p.restore()
        corners = self.frame or getattr(self, "frame_was", None)
        if not corners:
            return
        self.frame_was = corners
        points = [QPointF(box.left() + x * box.width(), box.top() + y * box.height()) for x, y in corners]
        inside, around = QPainterPath(), self.rounded(box, 14)
        inside.addPolygon(points)
        inside.closeSubpath()
        around.setFillRule(Qt.OddEvenFill)
        around.addPath(inside)
        p.fillPath(around, QColor(10, 9, 8, 125))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(inside)
        for n, point in enumerate(points):
            held = self.pressed == f"corner.{n}"
            lit = self.spot(QRectF(point.x() - 24, point.y() - 24, 48, 48), f"corner.{n}", active)
            big = 9 + 4 * lit + 3 * self.to(f"held.{n}", float(held))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 60))
            p.drawEllipse(point + QPointF(0, 2), big + 2, big + 2)
            p.setBrush(QColor("#FFFFFF"))
            p.drawEllipse(point, big, big)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(point, big - 4, big - 4)
        held = next((n for n in range(4) if self.pressed == f"corner.{n}"), None)
        if held is not None:
            self.paint_loupe(p, box, points[held], corners[held])
        y, x = stage.bottom() - 46, stage.center().x()
        self.pill(p, QRectF(x - 220, y, 140, 46), "Найти край", "frame.auto", "scan", active=active)
        self.pill(p, QRectF(x - 72, y, 140, 46), "Весь кадр", "frame.whole", "closer", active=active)
        self.pill(p, QRectF(x + 76, y, 140, 46), "Готово", "frame.ok", "ok", True, active)

    def paint_loupe(self, p, box, point, corner):
        """Лупа у пальца: угол видно, даже когда он под курсором."""
        r, zoom = 58, 3.0
        centre = QPointF(point.x(), point.y() - r - 34)
        if centre.y() - r < box.top() - 30:
            centre = QPointF(point.x(), point.y() + r + 34)
        span = 2 * r / zoom / box.width() * self.raw.width()
        source = QRectF(corner[0] * self.raw.width() - span / 2, corner[1] * self.raw.height() - span / 2, span, span)
        shape = QPainterPath()
        shape.addEllipse(centre, r, r)
        p.save()
        p.setClipPath(shape)
        p.fillPath(shape, QColor("#161412"))
        p.drawImage(QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r), self.raw, source)
        p.setPen(QPen(QColor(T["ac"]), 1.6))
        p.drawLine(centre - QPointF(13, 0), centre + QPointF(13, 0))
        p.drawLine(centre - QPointF(0, 13), centre + QPointF(0, 13))
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#FFFFFF"), 3))
        p.drawEllipse(centre, r, r)

    def note_top(self):
        return self.stage().top() + 14         # внизу стоит капсула действий: слова её не закрывают

    # --- вид страниц ---
    def paint_panel(self, p, now):
        page, box = self.shown_page(), self.panel()
        seen = self.to("panel", 1.0 if page is not None else 0.0, 0.0)
        if seen < .99:
            self.paint_drop(p, QRectF(box.left(), self.stage().top(), box.width(), box.bottom() - self.stage().top()), 1 - seen, now)
        if seen < .01 or page is None:
            return
        p.save()
        p.setOpacity(p.opacity() * seen)
        p.translate((1 - seen) * 40, 0)
        y = box.top()
        self.segments(p, QRectF(box.left(), y, box.width() - 88, 36), (("all", "Все листы"), ("one", "Этот")),
                      "all" if self.session.together else "one", "scope")
        ours = page.look == self.default
        cell = QRectF(box.right() - 78, y, 36, 36)
        lit, on = self.spot(cell, "star", not ours), self.to("star", float(ours))
        p.setPen(Qt.NoPen)
        p.setBrush(blend(blend(cool(), T["card"], lit), tinted(T["ac"], .2), on))
        p.drawEllipse(cell)
        beat = 1 + .35 * math.sin(math.pi * min(1.0, (now - getattr(self, "starred", 0)) / .4))
        side = 18 * beat
        sheetart.star(p, QRectF(cell.center().x() - side / 2, cell.center().y() - side / 2, side, side), blend(T["fg"], T["ac"], on), ours)
        fresh = page.look.fresh()
        cell = QRectF(box.right() - 36, y, 36, 36)
        lit = self.spot(cell, "reset", not fresh)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["card"], lit))
        p.drawEllipse(cell)
        art.sign(p, "again", QRectF(cell.center().x() - 9, cell.center().y() - 9, 18, 18), tinted(T["fg"], .35 if fresh else 1))
        y += 46
        high = max(66.0, min(112.0, (box.height() - 46 - 6 * 42 - 8) / 3 - 7))
        wide = (box.width() - 16) / 3
        for n, (view, name) in enumerate(ink.VIEWS):
            self.paint_view(p, page, QRectF(box.left() + n % 3 * (wide + 8), y + n // 3 * (high + 7), wide, high), view, name)
        y += 3 * (high + 7) + 5
        cell = QRectF(box.left(), y, box.width(), 36)
        lit = self.spot(cell, "smart")
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["card"], .5 * lit))
        p.drawRoundedRect(cell, 18, 18)
        glow = self.to("smart", float(page.look.smart))
        sheetart.sign(p, "spark", QRectF(cell.left() + 12, y + 9, 18, 18), blend(T["mu"], T["ac"], glow))
        text(p, cell.adjusted(38, 0, -60, 0), "Детали нейросетью", 12, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        from ..prefs.kit import glass_switch
        glass_switch(p, QRectF(cell.right() - 50, y + 6, 42, 24), glow)
        y += 42
        for name, title, low, top in ink.KNOBS:
            on = not (name == "colour" and page.look.view in ink.PLAIN)
            self.knob(p, QRectF(box.left(), y, box.width(), 36), name, title, getattr(page.look, name), low, top, on)
            y += 42
        p.restore()

    def paint_view(self, p, page, box, view, name):
        """Плитка вида: настоящий кусочек этого листа."""
        lit = self.spot(box, f"view.{view}")
        on = self.to(f"v.{view}", 1.0 if page.look.view == view else 0.0)
        room = QRectF(box.left(), box.top() - 2 * lit, box.width(), box.height() - 22)
        shape = self.rounded(room, 13)
        tile = page.tiles.get(view)
        p.fillPath(shape, cool())
        if tile is not None and not tile.isNull():
            ratio = self.devicePixelRatioF()
            key = (page.id, tile.cacheKey(), round(room.width()), round(room.height()), ratio)
            if self.pix.get("t." + view, (None,))[0] != key:
                k = max(room.width() / tile.width(), room.height() / tile.height())
                wide, high = room.width() / k, room.height() / k
                piece = tile.copy(round((tile.width() - wide) / 2), round((tile.height() - high) * .08), round(wide), round(high))
                self.pix["t." + view] = key, QPixmap.fromImage(piece.scaled(
                    round(room.width() * ratio), round(room.height() * ratio), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
            p.save()
            p.setClipPath(shape, Qt.IntersectClip)
            pix = self.pix["t." + view][1]
            p.drawPixmap(room, pix, QRectF(pix.rect()))
            p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(blend(tinted(T["mu"], .28), T["ac"], on), 1.2 + .9 * on))
        p.drawPath(shape)
        ours = self.to(f"d.{view}", 1.0 if self.default.view == view else 0.0)
        if ours > .01:
            spot = QRectF(room.right() - 23, room.top() + 5, 18, 18)
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(T["ac"], ours))
            p.drawEllipse(spot)
            sheetart.star(p, spot.adjusted(4, 3.6, -4, -4.4), tinted(T["on"], ours), True)
        text(p, QRectF(box.left() - 6, box.bottom() - 20, box.width() + 12, 18), name, 11, blend(T["mu"], T["fg"], max(on, lit)), 700)

    def segments(self, p, box, options, value, group):
        """Переключатель с матовой линзой."""
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        wide = (box.width() - 6) / len(options)
        place = self.to(f"seg.{group}", float([k for k, _ in options].index(value)))
        glass_lens(p, QRectF(box.left() + 3 + place * wide, box.top() + 3, wide, box.height() - 6), box.height() / 2 - 3)
        for n, (key, name) in enumerate(options):
            cell = QRectF(box.left() + 3 + n * wide, box.top(), wide, box.height())
            lit = self.spot(cell, f"{group}={key}")
            text(p, cell, name, 12, blend(T["mu"], T["fg"], max(1 - min(1, abs(place - n)), lit)), 700)

    def knob(self, p, box, name, title, value, low, high, on=True):
        """Ползунок «Стекло»: капсула, заливка от нуля и линза с числом."""
        if on:
            self.hot.append((QRectF(box), f"knob.{name}"))
        lens_wide = 46
        room = box.width() - lens_wide - 6
        at = self.to(f"k.{name}", (value - low) / (high - low))
        zero = max(0, -low) / (high - low)
        lens = QRectF(box.left() + 3 + room * at, box.top() + 3, lens_wide, box.height() - 6)
        p.save()
        p.setOpacity(p.opacity() * (1 if on else .38))
        shape = self.rounded(box, box.height() / 2)
        p.fillPath(shape, cool())
        # цвет набирает силу к линзе и мягко растворяется за ней, без видимого края
        centre, start = lens.center().x(), box.left() + 3 + lens_wide / 2 + room * zero
        if zero == 0:
            start = box.left()
        far = abs(centre - start)
        if far > 1:
            way, melt = (1 if centre > start else -1), 96.0
            power = .42 * min(1.0, far / 40)
            start -= way * (0 if zero == 0 else 34)     # и начало от нуля тоже без ступеньки
            end, rise = centre + way * melt, abs(centre - start)
            whole = rise + melt
            fill = QLinearGradient(start, 0, end, 0)
            for n in range(9):
                k = n / 8
                fill.setColorAt(rise * k / whole, tinted(T["ac"], power * k * k * (3 - 2 * k)))
                fill.setColorAt(min(1.0, (rise + melt * k) / whole), tinted(T["ac"], power * (1 - k * k * (3 - 2 * k))))
            p.save()
            p.setClipPath(shape, Qt.IntersectClip)
            p.fillRect(QRectF(min(start, end), box.top(), whole, box.height()), fill)
            p.restore()
        # подпись уходит от линзы на свободную сторону
        side = self.to(f"ks.{name}", 1.0 if (getattr(self.shown_page().look, name) - low) / (high - low) <= .5 else 0.0)
        for part, align, words in ((side, Qt.AlignRight, box.adjusted(0, 0, -16, 0)), (1 - side, Qt.AlignLeft, box.adjusted(16, 0, 0, 0))):
            if part > .02:
                p.save()
                p.setOpacity(p.opacity() * part)
                text(p, words, title, 12, T["fg"], 700, align=align | Qt.AlignVCenter)
                p.restore()
        glass_lens(p, lens, lens.height() / 2)
        text(p, lens, f"{value:+d}" if low < 0 and value else str(value), 12, T["fg"], 700)
        p.restore()

    # --- лента ---
    def paint_rail(self, p, now):
        rail, pages = self.rail(), self.session.pages
        if self.shown_rail() < .01:
            return
        view = QRectF(rail.left() - 12, rail.top() - 4, rail.width() + 24, rail.height() + 8)
        self.scroll_ = max(0.0, min(self.most_scroll(), self.scroll_))
        p.save()
        p.setClipRect(view, Qt.IntersectClip)
        for n, page in enumerate(pages):
            if not (self.held_ and self.held_[0] is page):
                place = self.to(f"y.{page.id}", float(n), float(n) + .4)
                self.paint_leaf(p, page, self.leaf_box(place), n, now, view)
        for n in range(self.session.coming):
            self.paint_ghost(p, self.leaf_box(len(pages) + n), now)
        if self.held_ and self.held_[0] in pages:
            page, y = self.held_[0], self.held_[1]
            self.paint_leaf(p, page, QRectF(rail.left(), y, rail.width(), self.LEAF), pages.index(page), now, view, True)
        p.restore()

    def most_scroll(self):
        count = len(self.session.pages) + self.session.coming
        return max(0.0, count * (self.LEAF + 10) - self.rail().height())

    def paint_ghost(self, p, box, now):
        """Лист ещё расправляется: по пустой карточке идёт блик."""
        leaf = QRectF(box.left() + 9, box.top() + 4, box.width() - 18, (box.width() - 18) * 1.36)
        shape = self.rounded(leaf, 7)
        p.fillPath(shape, cool())
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        x = leaf.left() + leaf.width() * ((now * .9) % 1.8 - .4)
        veil = QLinearGradient(x - 40, 0, x + 40, 20)
        for at, alpha in ((0, 0), (.5, .28), (1, 0)):
            veil.setColorAt(at, tinted(T["ac"], alpha))
        p.fillRect(leaf, veil)
        p.restore()

    def tiny(self, page):
        ratio = self.devicePixelRatioF()
        stamp = (page.stamp, ratio)
        if getattr(page, "small_for", None) != stamp:
            page.small = page.wide.scaled(QSize(round((self.RAIL - 18) * ratio), round((self.LEAF - 32) * ratio)), Qt.KeepAspectRatio,
                                          Qt.SmoothTransformation)
            page.small_for = stamp
        return page.small

    def paint_leaf(self, p, page, box, n, now, view, held=False):
        if not box.intersects(view) or page.wide is None:
            return
        seen = self.to(f"b.{page.id}", 1.0, 0.0)
        lit = self.spot(box, f"leaf.{page.id}") if view.contains(box.center()) else 0.0
        chosen = self.to(f"c.{page.id}", 1.0 if self.picked is page else 0.0)
        leaf = self.leaf_spot(page, box).translated(0, -2 * lit)
        if self.fly and self.fly[0] is page:
            return
        p.save()
        p.setOpacity(p.opacity() * seen)
        p.setPen(Qt.NoPen)
        for grow, alpha in (((12, 14), (5, 30)) if held else ((5, 10), (2, 22))):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(leaf.adjusted(-grow, -grow + 3, grow, grow + 3), 5 + grow, 5 + grow)
        p.save()
        p.setClipPath(self.rounded(leaf, 5), Qt.IntersectClip)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(leaf, self.tiny(page))
        if page.state == "wait":
            p.fillRect(leaf, tinted(T["bg"], .5))
        p.restore()
        if chosen > .01:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tinted(T["ac"], chosen), 2.2))
            p.drawRoundedRect(leaf.adjusted(-3.5, -3.5, 3.5, 3.5), 8, 8)
        bad = bool(page.spots) or page.state == "fail"
        text(p, QRectF(box.left(), leaf.bottom() + 5 + 2 * lit, box.width(), 18), str(n + 1), 12,
             "#E8982E" if bad else blend(T["mu"], T["fg"], max(lit, chosen)), 700)
        if lit > .01 and not held:
            cell = QRectF(leaf.right() - 13, leaf.top() - 9, 24, 24)
            hot = self.spot(cell, f"drop.{page.id}")
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(blend(T["fg"], T["bad"], hot), lit))
            p.drawEllipse(cell)
            art.sign(p, "close", cell.adjusted(6, 6, -6, -6), tinted(T["bg"], lit), 2.4)
        p.restore()

    # --- низ ---
    def paint_foot(self, p, now):
        session, y = self.session, self.height() - 64
        self.pill(p, QRectF(GAP, y, 188, 46), "Добавить файлы", "files2", "plus")
        x = GAP + 198
        if self.mode in ("page", "frame", "done"):
            self.pill(p, QRectF(x, y, 216, 46), "Вернуться к камере" if session.phone else "Снять телефоном", "camera", "phone")
        elif self.mode == "live":
            self.pill(p, QRectF(x, y, 126, 46), "Снять", "shoot", "shot", True)
        elif session.pages:
            self.pill(p, QRectF(x, y, 170, 46), "К страницам", "pages", "page")
        box = self.panel()
        gear = QRectF(box.left(), y, 46, 46)
        lit, on = self.spot(gear, "gear"), self.to("gear.on", float(self.gear))
        p.setPen(Qt.NoPen)
        p.setBrush(blend(blend(cool(), T["card"], lit), T["fg"], on))
        p.drawEllipse(gear)
        sheetart.sign(p, "tune", QRectF(gear.center().x() - 11, gear.center().y() - 11, 22, 22), blend(T["fg"], T["bg"], on))
        main = QRectF(box.left() + 54, y, box.width() - 54, 46)
        if self.saving:
            self.paint_saving(p, main, now)
        else:
            ready = bool(session.pages or session.coming) and not self.result
            line = "Дорисовываю…" if self.wish else f"Сохранить {dict(FORMATS)[self.options['kind']]}"
            self.pill(p, main, line, "gather", "wait" if self.wish else "page", True, ready and not self.wish)
        if self.wish and not session.busy:
            self.gather()

    def paint_saving(self, p, box, now):
        share, line = self.saving
        lit = self.spot(box, "stop")
        shape = self.rounded(box, box.height() / 2)
        p.fillPath(shape, cool())
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        part = self.to("save", share, 0.0)
        p.fillRect(QRectF(box.left(), box.top(), box.width() * part, box.height()), QColor(T["ac"]))
        x = box.left() + box.width() * part * ((now * .7) % 1.4 - .2)
        veil = QLinearGradient(x - 40, 0, x + 40, 0)
        for at, alpha in ((0, 0), (.5, .25), (1, 0)):
            veil.setColorAt(at, tinted("#FFFFFF", alpha))
        p.fillRect(QRectF(box.left(), box.top(), box.width() * part, box.height()), veil)
        p.restore()
        words = "Остановить" if lit > .5 else line
        text(p, box, words, 13, T["fg"], 700)
        p.save()
        p.setClipRect(QRectF(box.left(), box.top(), box.width() * part, box.height()), Qt.IntersectClip)
        text(p, box, words, 13, T["on"], 700)
        p.restore()

    def paint_gear(self, p, now):
        """Плашка «что получится»: формат, качество, лист, текст внутри и папка."""
        seen = self.to("gear", 1.0 if self.gear else 0.0, 0.0)
        if seen < .01:
            return
        pdf = self.options["kind"] == "pdf"
        box = QRectF(self.width() - GAP - 344, self.height() - 80 - 262 + (1 - seen) * 18, 344, 262)
        p.save()
        p.setOpacity(seen)
        p.setPen(Qt.NoPen)
        for grow, alpha in ((18, 8), (10, 12), (4, 18)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 8, grow, grow + 8), 26 + grow, 26 + grow)
        card(p, box, 26)
        self.hot.append((box, "card"))
        rows = (("kind", "page", FORMATS, True), ("quality", "eye", LEVELS, True), ("size", "closer", SIZES, pdf))
        y = box.top() + 16
        for name, icon, options, on in rows:
            p.save()
            p.setOpacity(p.opacity() * (1 if on else .4))
            art.sign(p, icon, QRectF(box.left() + 18, y + 9, 20, 20), QColor(T["mu"]))
            self.segments(p, QRectF(box.left() + 50, y, box.width() - 66, 38), options, self.options[name], name)
            p.restore()
            y += 48
        cell = QRectF(box.left() + 10, y, box.width() - 20, 42)
        lit = self.spot(cell, "text", pdf)
        p.save()
        p.setOpacity(p.opacity() * (1 if pdf else .4))
        p.setPen(Qt.NoPen)
        p.setBrush(tinted(T["fg"], .05 * lit))
        p.drawRoundedRect(cell, 16, 16)
        sheetart.sign(p, "search", QRectF(box.left() + 18, y + 11, 20, 20), QColor(T["mu"]))
        text(p, cell.adjusted(42, 0, -60, 0), "Текст ищется и копируется", 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        from ..prefs.kit import glass_switch
        glass_switch(p, QRectF(cell.right() - 50, y + 9, 42, 24), self.to("text", float(self.options["text"])))
        p.restore()
        y += 46
        cell = QRectF(box.left() + 10, y, box.width() - 20, 42)
        lit = self.spot(cell, "folder")
        p.setPen(Qt.NoPen)
        p.setBrush(tinted(T["fg"], .05 * lit))
        p.drawRoundedRect(cell, 16, 16)
        sheetart.sign(p, "folder", QRectF(box.left() + 18, y + 11, 20, 20), QColor(T["mu"]))
        text(p, cell.adjusted(42, 0, -14, 0), os.path.basename(self.folder().rstrip("/\\")) or self.folder(), 13, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        p.restore()

    # --- готово ---
    def paint_done(self, p, now, active):
        made = self.result or getattr(self, "result_was", None)
        if not made:
            return
        self.result_was = made
        stage, t = self.stage(), now - self.result_at
        pages = self.session.pages
        middle = QPointF(stage.center().x(), stage.top() + stage.height() * .34)
        high = min(250.0, stage.height() * .46)
        sheetart.stack(p, middle, high, [self.tiny(q) for q in pages[:3] if q.wide is not None], 9.0 if reduced_motion() else t)
        y = middle.y() + high / 2 + 34
        name = os.path.basename(made["files"][0]) if len(made["files"]) == 1 else f"{made['name']} · {len(made['files'])} {plural(len(made['files']), 'файл', 'файла', 'файлов')}"
        text(p, QRectF(stage.left(), y, stage.width(), 34), name, 23, T["fg"], 800, True, elide=True)
        facts = [f"{made['pages']} {plural(made['pages'], 'лист', 'листа', 'листов')}", weight(made["bytes"])]
        if made["words"]:
            facts.append("текст внутри")
        text(p, QRectF(stage.left(), y + 36, stage.width(), 22), " · ".join(facts), 13, T["mu"], 600)
        items = (("open", "Открыть", "eye", 124, True), ("where", "Папка", "folder", 116, False), ("phone", "На телефон", "phone", 148, False),
                 ("ai", "В LOVI AI", "spark", 136, False), ("more", "Новый скан", "plus", 148, False))
        gap, rows, line, wide = 8, [], [], 0
        for item in items:
            if line and wide + item[3] + gap > stage.width():
                rows.append((line, wide))
                line, wide = [], 0
            line.append(item)
            wide += item[3] + gap
        rows.append((line, wide))
        y += 78
        n = 0
        for line, wide in rows:
            x = stage.center().x() - (wide - gap) / 2
            for key, words, icon, size, main in line:
                born = ease((t - .35 - n * .06) / .4)
                p.save()
                p.setOpacity(p.opacity() * born)
                p.translate(0, (1 - born) * 16)
                self.pill(p, QRectF(x, y, size, 44), words, f"done.{key}", icon, main, active)
                p.restore()
                x += size + gap
                n += 1
            y += 52

    # --- мышь ------------------------------------------------------------------------------------
    def mousePressEvent(self, event):
        at = event.position()
        if self.gear and self.key_at(at) not in ("card", "gear") and not self.on_card(at):
            self.gear = False
        super().mousePressEvent(event)
        key = self.pressed or ""
        if key.startswith("knob."):
            self.turn_knob(at, False)
        elif key in ("sheet", "curtain"):
            self.drag = at, QPointF(self.pan)

    def on_card(self, at):
        return any(key == "card" and box.contains(at) for box, key in self.hot)

    def mouseMoveEvent(self, event):
        if self.carried:
            return super().mouseMoveEvent(event)
        at, key = event.position(), self.pressed or ""
        if key.startswith("knob."):
            return self.turn_knob(at, False)
        if key.startswith("corner."):
            box = self.frame_box
            self.frame[int(key[-1])] = [min(1.0, max(0.0, (at.x() - box.left()) / box.width())),
                                        min(1.0, max(0.0, (at.y() - box.top()) / box.height()))]
            return
        if key == "curtain" and self.picked:
            seen = self.curtain_box
            self.curtain = min(.995, max(.005, (at.x() - seen.left()) / max(1.0, seen.width())))
            return
        if key == "sheet" and self.drag and self.zoom > 1:
            self.pan = self.drag[1] + at - self.drag[0]
            return self.hold_pan()
        super().mouseMoveEvent(event)
        shapes = {"sheet": Qt.OpenHandCursor if self.zoom > 1 else Qt.ArrowCursor, "curtain": Qt.SizeHorCursor, "card": Qt.ArrowCursor}
        if self.over in shapes:
            self.setCursor(shapes[self.over])
        elif self.over and self.over.startswith("knob."):
            self.setCursor(Qt.SizeHorCursor)

    def mouseReleaseEvent(self, event):
        if self.carried:
            return super().mouseReleaseEvent(event)
        key = self.pressed or ""
        if key.startswith("knob."):
            self.pressed = None
            return self.turn_knob(event.position(), True)
        self.drag = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        key = self.key_at(event.position()) or ""
        page = self.shown_page()
        if key.startswith("knob.") and page:
            name = key[5:]
            self.session.restyle(page, page.look.moved(name, getattr(page.look.turned(page.look.view), name)))
        elif key == "sheet":
            self.zoom_to(1.0 if self.zoom > 1 else 2.5, event.position())

    def turn_knob(self, at, final):
        page, name = self.shown_page(), (self.pressed or self.knob_was)[5:] if self.pressed else self.knob_was
        self.knob_was = name
        if page is None:
            return
        low, high = next((a, b) for key, _, a, b in ink.KNOBS if key == name)
        box = self.panel()
        share = min(1.0, max(0.0, (at.x() - box.left() - 26) / (box.width() - 52)))
        value = round(low + share * (high - low))
        home = getattr(page.look.turned(page.look.view), name)
        value = home if abs(value - home) <= 2 else value           # липнет к исходному
        self.value[f"k.{name}"] = [(value - low) / (high - low)] * 2
        if value != getattr(page.look, name) or final:
            self.session.restyle(page, page.look.moved(name, value), final)

    def zoom_to(self, zoom, at=None):
        page = self.picked
        if page is None:
            return
        zoom = min(6.0, max(1.0, zoom))
        leaf = self.leaf(page)
        centre = leaf.center() - self.pan
        at = at or self.view().center()
        self.pan = at - centre - (at - centre - self.pan) * (zoom / self.zoom)
        self.zoom = zoom
        if zoom == 1:
            self.pan = QPointF(0, 0)
        self.hold_pan()

    def hold_pan(self):
        """Лист не утащить за край."""
        page, stage = self.picked, self.stage().adjusted(6, 0, -6, -60)
        box = fitted(page.wide.size(), stage)
        far_x = max(0.0, (box.width() * self.zoom - stage.width()) / 2 + 20)
        far_y = max(0.0, (box.height() * self.zoom - stage.height()) / 2 + 20)
        self.pan = QPointF(min(far_x, max(-far_x, self.pan.x())), min(far_y, max(-far_y, self.pan.y())))

    def wheelEvent(self, event):
        if self.mode == "page" and self.view().contains(event.position()):
            return self.zoom_to(self.zoom * 1.0018 ** (event.pixelDelta().y() * 2 or event.angleDelta().y()), event.position())
        super().wheelEvent(event)

    # --- дела ------------------------------------------------------------------------------------
    def act(self, key):
        session, page = self.session, self.picked
        name, _, value = key.partition("=")
        if name == "scope":
            session.together = value == "all"
        elif name in ("kind", "quality", "size") and value:
            self.option(name, value)
        elif key == "text":
            self.option("text", not self.options["text"])
        elif key == "gear":
            self.gear = not self.gear
        elif key == "folder":
            path = QFileDialog.getExistingDirectory(self.window(), "Куда сохранять сканы", self.folder())
            if path:
                self.option("folder", path)
        elif key == "stop":
            self.stop_saving.set()
        elif key == "pages":
            self.choose(session.pages[-1])
        elif key == "camera":
            self.choose(None)
            self.frame = None
            if not session.hub:
                session.open(QColor(T["ac"]).name())
            session.watcher.taken([p.face for p in session.pages]) if session.pages else session.watcher.rearm()
        elif key == "star" and self.shown_page():
            self.default = self.shown_page().look
            self.starred = time.monotonic()
            self.option("kind", self.options["kind"])
            self.say(f"Новые сканы будут в виде «{dict(ink.VIEWS)[self.default.view]}»")
        elif key == "smart" and self.shown_page():
            one = self.shown_page()
            session.restyle(one, one.look.moved("smart", not one.look.smart))
        elif key == "reset" and self.shown_page():
            one = self.shown_page()
            session.restyle(one, one.look.turned(one.look.view))
        elif key.startswith("view.") and self.shown_page():
            session.restyle(self.shown_page(), self.shown_page().look.turned(key[5:]))
        elif key.startswith("leaf."):
            self.frame = None
            self.choose(self.leaf_of(key))
        elif key.startswith("done."):
            self.after(key[5:])
        elif key.startswith("frame.") and self.frame_page:
            quad = {"ok": self.frame, "auto": None, "whole": "whole"}[key[6:]]
            session.frame(self.frame_page, quad)
            self.frame, self.pix = None, {}
        elif key.startswith("tool.") and page is not None:
            self.tool(key[5:], page)
        elif not key.startswith(("knob.", "corner.", "sheet", "curtain", "card")):
            super().act(key)

    def tool(self, key, page):
        if key == "turn":
            self.session.turn(page)
        elif key == "frame":
            self.open_frame(page)
        elif key == "curtain":
            self.curtain = None if self.curtain is not None else .5
        elif key in ("in", "out"):
            self.zoom_to(self.zoom * (1.5 if key == "in" else 1 / 1.5))
        elif key == "fit":
            self.zoom_to(1.0)
        elif key == "bin":
            pages = self.session.pages
            place = pages.index(page) if page in pages else 0
            self.session.drop(page)
            self.choose(pages[min(place, len(pages) - 1)] if pages else None)

    def open_frame(self, page):
        from PySide6.QtGui import QImageReader
        reader = QImageReader(page.raw)
        size = reader.size()
        if max(size.width(), size.height()) > 2000:
            reader.setScaledSize(size.scaled(2000, 2000, Qt.KeepAspectRatio))
        self.raw = reader.read()
        quad = page.quad if page.quad is not None else [(.02, .02), (.98, .02), (.98, .98), (.02, .98)]
        self.frame, self.frame_page = [[min(1.0, max(0.0, float(x))), min(1.0, max(0.0, float(y)))] for x, y in quad], page

    def after(self, key):
        made = self.result
        if not made:
            return
        if key == "open":
            QDesktopServices.openUrl(QUrl.fromLocalFile(made["files"][0]))
        elif key == "where":
            self.reveal(made["files"][0])
        elif key == "phone":
            self.send.emit(made["files"], "phone")
        elif key == "ai":
            self.send.emit(made["files"], "llm")
        elif key == "more":
            self.fresh()

    def reveal(self, path):
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))

    def fresh(self):
        self.session.clear()
        self.session.look = self.default
        self.result, self.picked, self.frame = None, None, None
        self.session.watcher.rearm()

    def close_desk(self):
        self.left.emit()

    def keyPressEvent(self, event):
        key, pages = event.key(), self.session.pages
        if key == Qt.Key_Escape:
            if self.gear:
                self.gear = False
            elif self.frame is not None:
                self.frame = None
            elif self.result:
                self.result = None
                self.choose(pages[-1] if pages else None)
            elif self.picked is not None and self.session.phone:
                self.act("camera")
            else:
                self.close_desk()
        elif key == Qt.Key_S and event.modifiers() & Qt.ControlModifier:
            self.gather()
        elif key in (Qt.Key_Down, Qt.Key_PageDown, Qt.Key_Up, Qt.Key_PageUp) and self.picked in pages:
            step = 1 if key in (Qt.Key_Down, Qt.Key_PageDown) else -1
            self.choose(pages[max(0, min(len(pages) - 1, pages.index(self.picked) + step))])
            self.scroll_to(self.picked)
        elif key == Qt.Key_R and self.mode == "page":
            self.tool("turn", self.picked)
        elif key in (Qt.Key_Return, Qt.Key_Enter) and self.frame is not None:
            self.act("frame.ok")
        elif key == Qt.Key_Delete and self.picked is not None:
            self.tool("bin", self.picked)
        else:
            super().keyPressEvent(event)

    def event(self, event):
        if event.type() == event.Type.ToolTip:
            self.setToolTip(TIPS.get(self.over, ""))
            return super(base.Desk, self).event(event)
        return super().event(event)
