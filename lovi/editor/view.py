"""Кадр: просмотр ролика, рука на наложениях и титрах, зоны, которые закроет приложение."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..studio import text
from ..toolparts import painter
from ..widgets import T
from . import anim, captions, colour, matte
from .playback import cropped
from .model import BACKS, LAYERS, place
from .theme import radius, strict

SAFE = {"top": .11, "bottom": .20, "right": .145, "left": .05}       # что закрывают Reels, TikTok и Shorts, в долях кадра
HEART, SAY, SEND = "M12 20C5 15.500 3 12 3 8.800A4.600 4.600 0 0 1 12 7a4.600 4.600 0 0 1 9 1.800C21 12 19 15.500 12 20z", "M20 11.500a8 7.500 0 0 1-11.500 6.700L4 20l1.300-4.300A8 7.500 0 1 1 20 11.500z", "M20 4L10 14M20 4l-6 16-4-6-6-4z"
art.PATHS.update({"cut:heart": HEART, "cut:say": SAY, "cut:send": SEND})


MODES = {"screen": QPainter.CompositionMode_Screen, "add": QPainter.CompositionMode_Plus, "lighten": QPainter.CompositionMode_Lighten,
         "multiply": QPainter.CompositionMode_Multiply, "darken": QPainter.CompositionMode_Darken,
         "overlay": QPainter.CompositionMode_Overlay, "softlight": QPainter.CompositionMode_SoftLight}

class View(QWidget):
    clicked = Signal()
    picked = Signal(int)
    moved = Signal()
    placed = Signal()

    def __init__(self, page):
        super().__init__(page)
        self.page, self.guides, self.hold, self.radius, self.lines = page, False, None, 22.0, ()
        self.clean = False                  # чистый кадр: без ручек выделения и контуров (во весь экран)
        self.setMouseTracking(True)
        self.setAcceptDrops(False)
        self.setAccessibleName("Просмотр. Щелчок: играть или пауза")

    def canvas(self):
        wide, high = self.page.project.size
        k = min(self.width() / wide, self.height() / high)
        return QRectF((self.width() - wide * k) / 2, (self.height() - high * k) / 2, wide * k, high * k), k

    def box(self, clip, t=None):
        canvas, k = self.canvas()
        w, h, left, top = place(clip.posed(self.page.engine.t if t is None else t), *self.page.project.size)
        return QRectF(canvas.x() + left * k, canvas.y() + top * k, w * k, h * k)

    def free(self, clip):
        """Можно ли брать клип рукой: дорожка не заперта и видна."""
        return not (self.page.project.locked(clip) or self.page.project.flag(clip.track, "hide"))

    # --- рука ---
    def layer_at(self, at):
        """Верхний слой под мышью."""
        t = self.page.engine.t
        for track in reversed(LAYERS):
            clip = self.page.project.at(track, t)
            if clip and clip.kind != "adjust" and self.free(clip) and self.box(clip).adjusted(-3, -3, 3, 3).contains(at):
                return clip
        return None

    def masked(self, clip):
        return (clip is not None and bool(clip.mask) and self.page.props.open_ == "mask" and self.page.props.clip == clip.id
                and clip.covers(self.page.engine.t) and self.free(clip))

    def outline(self, p, clip):
        """Контур маски поверх кадра, пока открыт её раздел."""
        box, m = self.box(clip), clip.mask
        shape = QRectF(box.x() + (m["x"] - m["w"] / 2) * box.width(), box.y() + (m["y"] - m["h"] / 2) * box.height(), m["w"] * box.width(), m["h"] * box.height())
        p.setBrush(Qt.NoBrush)
        for pen in (QPen(QColor(0, 0, 0, 140), 3.4), QPen(QColor("#FFC531"), 1.6, Qt.DashLine)):
            p.setPen(pen)
            p.drawEllipse(shape) if m["shape"] == "ellipse" else p.drawRect(shape)
        p.setPen(QPen(QColor(0, 0, 0, 160), 1))
        p.setBrush(QColor("#FFC531"))
        p.drawEllipse(shape.center(), 5, 5)

    def corner(self, clip):
        box = self.box(clip)
        return QRectF(box.right() - 9, box.bottom() - 9, 18, 18)

    def mousePressEvent(self, event):
        at, own = event.position(), self.page.project.get(self.page.ribbon.selected)
        if event.button() != Qt.LeftButton:
            return
        if self.page.picking:
            return self.page.picked_colour(at)
        if self.masked(own) and self.box(own).contains(at):          # открыт раздел «Маска»: тянем саму маску
            self.page.engine.pause()
            self.hold = {"mode": "mask", "clip": own.id, "at": at, "x": own.mask["x"], "y": own.mask["y"], "moved": False}
            return
        if own and own.covers(self.page.engine.t) and own.track in LAYERS and own.kind != "adjust" and self.free(own) and self.corner(own).contains(at):
            self.page.engine.pause()
            c = self.box(own).center()
            self.hold = {"mode": "size", "clip": own.id, "far": max(8.0, math.hypot(at.x() - c.x(), at.y() - c.y())), "scale": own.pose(self.page.engine.t)["scale"], "moved": False}
            return
        clip = self.layer_at(at)
        if clip is None:
            return self.clicked.emit()
        self.page.engine.pause()
        self.picked.emit(clip.id)
        now = clip.pose(self.page.engine.t)
        self.hold = {"mode": "move", "clip": clip.id, "at": at, "x": now["x"], "y": now["y"], "moved": False}

    def mouseMoveEvent(self, event):
        at, hold = event.position(), self.hold
        if hold is None:
            own = self.page.project.get(self.page.ribbon.selected)
            on = own and own.track in LAYERS and own.kind != "adjust" and own.covers(self.page.engine.t) and self.corner(own).contains(at)
            return self.setCursor(Qt.SizeFDiagCursor if on else Qt.OpenHandCursor if self.layer_at(at) else Qt.ArrowCursor)
        clip = self.page.project.get(hold["clip"])
        if clip is None:
            return
        canvas, _ = self.canvas()
        hold["moved"] = True
        t, fps = self.page.engine.t, self.page.project.fps
        if hold["mode"] == "size":
            c = self.box(clip).center()
            clip.set_pose(t, "scale", round(max(.05, min(6.0, hold["scale"] * math.hypot(at.x() - c.x(), at.y() - c.y()) / hold["far"])), 3), fps)
        else:
            shift, lines = at - hold["at"], []
            x, y = hold["x"] + shift.x() / canvas.width(), hold["y"] + shift.y() / canvas.height()
            if abs(x) < .012:
                x, lines = 0.0, [*lines, "v"]
            if abs(y) < .012:
                y, lines = 0.0, [*lines, "h"]
            clip.set_pose(t, "x", max(-1.0, min(1.0, x)), fps)
            clip.set_pose(t, "y", max(-1.0, min(1.0, y)), fps)
            self.lines = tuple(lines)
        self.moved.emit()
        self.update()

    def mouseReleaseEvent(self, _):
        hold, self.hold, self.lines = self.hold, None, ()
        if hold and hold["moved"]:
            self.placed.emit()
        self.update()

    def wheelEvent(self, event):
        own = self.page.project.get(self.page.ribbon.selected)
        if own and own.kind != "audio" and own.covers(self.page.engine.t) and self.free(own) and event.modifiers() & Qt.ControlModifier:
            t = self.page.engine.t
            own.set_pose(t, "scale", round(max(.05, min(6.0, own.pose(t)["scale"] * 1.0012 ** event.angleDelta().y())), 3), self.page.project.fps)
            self.moved.emit()
            self.placed.emit()

    # --- вид ---
    def paintEvent(self, _):
        p, project, engine = painter(self), self.page.project, self.page.engine
        canvas, _k = self.canvas()
        whole = QPainterPath()
        whole.addRoundedRect(QRectF(self.rect()), radius(self.radius), radius(self.radius))
        p.fillPath(whole, QColor("#0B0A0A"))
        shape = QPainterPath()
        r = self.radius if canvas.width() > self.width() - 4 or canvas.height() > self.height() - 4 else 14
        shape.addRoundedRect(canvas, radius(r), radius(r))
        p.setClipPath(shape)
        p.fillRect(canvas, QColor(BACKS[self.page.project.back]))
        t, total = engine.t, project.duration()
        if total and t >= total - 1e-6:
            t = total - 1 / 60
        side = round(max(canvas.width(), canvas.height()) * self.devicePixelRatioF())
        screen, sheet = p, None
        if any(c.kind == "adjust" and c.tinted and c.covers(t) and not project.flag(c.track, "hide") for c in project.clips):
            sheet = self.sheet(canvas, project)             # есть корректирующий слой: кадр собираем отдельно и красим
            p = self.onto(sheet, canvas)
        for track in ("main", *LAYERS):
            clip = project.at(track, t)
            if not clip or project.flag(track, "hide"):
                continue
            if clip.kind == "adjust":
                if sheet is not None and clip.tinted:
                    p.end()
                    sheet = self.tone(sheet, clip)
                    p = self.onto(sheet, canvas)
                continue
            image = engine.ready(clip, side)
            if image.isNull():
                continue
            came, stays = anim.progress(clip, t)
            passed = anim.joined(clip, t)
            if passed < 1:
                passed = self.under(p, project, engine, clip, canvas, side, passed)
            p.setOpacity(clip.pose(t)["opacity"])
            if clip.blend and track in LAYERS:
                p.setCompositionMode(MODES[clip.blend])
            anim.enter(p, canvas, self.box(clip, t), image, clip, came, stays, passed, t)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setOpacity(1)
        if sheet is not None:
            p.end()
            p = screen
            p.drawImage(canvas, sheet)
        captions.paint(p, canvas, project, t)
        if not project.clips:
            text(p, canvas, "Здесь будет твой ролик", 14, "#8D857B", 600)
        if self.guides:
            self.paint_guides(p, canvas)
        own = project.get(self.page.ribbon.selected)
        p.setClipping(False)
        if own and own.track in LAYERS and own.kind != "adjust" and own.covers(t) and self.free(own) and not engine.playing and not self.clean:
            box = self.box(own)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawRoundedRect(box, radius(6), radius(6))
            p.setPen(QPen(QColor("#FFFFFF"), 2))
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(self.corner(own).center(), 7, 7)
        if self.masked(own) and not engine.playing and not self.clean:
            self.outline(p, own)
        p.setPen(QPen(QColor("#FFC531"), 1.4))
        if "v" in self.lines:
            p.drawLine(QPointF(canvas.center().x(), canvas.top()), QPointF(canvas.center().x(), canvas.bottom()))
        if "h" in self.lines:
            p.drawLine(QPointF(canvas.left(), canvas.center().y()), QPointF(canvas.right(), canvas.center().y()))

    # --- корректирующий слой ---
    def sheet(self, canvas, project):
        k = min(self.devicePixelRatioF(), 960 / max(1.0, canvas.width(), canvas.height()))    # больше 960 точек не красим: лагало бы
        image = QImage(max(1, round(canvas.width() * k)), max(1, round(canvas.height() * k)), QImage.Format_ARGB32_Premultiplied)
        image.fill(QColor(BACKS[project.back]))
        return image

    def onto(self, sheet, canvas):
        p = QPainter(sheet)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(sheet.width() / canvas.width(), sheet.height() / canvas.height())
        p.translate(-canvas.x(), -canvas.y())
        return p

    def tone(self, sheet, clip):
        done = colour.apply(sheet.convertToFormat(QImage.Format_ARGB32), clip).convertToFormat(QImage.Format_ARGB32_Premultiplied)
        p = QPainter(sheet)
        p.setOpacity(clip.opacity)
        p.drawImage(0, 0, done)
        p.end()
        return sheet

    def under(self, p, project, engine, clip, canvas, side, passed):
        """Последний кадр прошлого клипа под переходом. Нет кадра — показываем без перехода."""
        before = next((c for c in project.on("main") if abs(c.end - clip.start) < .02), None)
        if before is None:
            return 1.0
        if before.still:
            image = engine.ready(before, side)
        else:
            image = engine.passed[1] if engine.passed and engine.passed[0] == clip.id else None
            if image is None or image.isNull():
                thumbs, _ = self.page.art_of(before)
                if not thumbs:
                    return 1.0
                image = thumbs[max(0, min(len(thumbs) - 1, int((before.src + before.dur * before.speed) / max(.1, before.length) * len(thumbs) - .5)))]
            if before.rotate:
                image = image.transformed(QTransform().rotate(before.rotate))
            image = matte.apply(colour.apply(cropped(image.mirrored(True, False) if before.mirror else image, before), before), before)
        p.setOpacity(before.pose(before.end)["opacity"])
        p.drawImage(self.box(before, before.end), image)
        p.setOpacity(1)
        return passed

    def paint_guides(self, p, c):
        w, h = c.width(), c.height()
        if self.page.project.size[0] * 16 != self.page.project.size[1] * 9:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 170), 1, Qt.DashLine))
            return p.drawRect(c.adjusted(w * .05, h * .05, -w * .05, -h * .05))
        u = w / 390
        shade = QColor(0, 0, 0, 70)
        p.fillRect(QRectF(c.x(), c.bottom() - h * SAFE["bottom"], w, h * SAFE["bottom"]), shade)
        p.fillRect(QRectF(c.x(), c.y(), w, h * SAFE["top"] * .7), shade)
        for n, name in enumerate(("cut:heart", "cut:say", "cut:send", "more")):
            art.sign(p, name, QRectF(c.right() - 46 * u, c.y() + h * .56 + n * 52 * u, 28 * u, 28 * u), "#FFFFFF", 1.8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 220))
        p.drawEllipse(QPointF(c.x() + 30 * u, c.bottom() - 82 * u), 15 * u, 15 * u)
        for x, y, long in ((54, 87, 110), (16, 54, 250), (16, 36, 180)):
            p.setBrush(QColor(255, 255, 255, 190 if y == 87 else 120))
            p.drawRoundedRect(QRectF(c.x() + x * u, c.bottom() - y * u, long * u, 9 * u), radius(4 * u), radius(4 * u))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 150), 1.2, Qt.DashLine))
        p.drawRoundedRect(c.adjusted(w * SAFE["left"], h * SAFE["top"], -w * SAFE["right"], -h * SAFE["bottom"]), radius(10), radius(10))


strict(View)
