"""Лента: сверху весь ролик целиком, ниже рабочий участок. Главная дорожка магнитная: клипы держатся вместе."""
import math

from PySide6.QtCore import QMimeData, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..hotkey import art
from ..hotkey.board import blend
from ..studio import face, text
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from . import glyphs  # noqa: F401 — значки Cut
from .model import TRACKS, Project, sort
from .theme import radius, strict

LEFT = Qt.AlignLeft | Qt.AlignVCenter
SIGNS = {"text": "cut:text", "over": "cut:image", "main": "cut:film", "sound": "cut:music"}
SHARE = {"text": 26, "over": 34, "main": 54, "sound": 30}
TONES = {"text": "#C2553C", "sound": "#2F8F78", "sound2": "#4C7FB5"}
MIME = "application/x-lovi-cut"
SLOW, FAST = 3.0, 420.0                       # точек на секунду


def tall_time(t, frames=False):
    whole = int(t)
    return f"{whole // 60}:{whole % 60:02d}" + (f",{int((t - whole) * 10)}" if frames else "")


class Ribbon(QWidget):
    seeked = Signal(float)
    picked = Signal(object)            # номер клипа или None
    changed = Signal()                 # правка закончена
    asked = Signal(int, object)        # правый клик по клипу
    joined = Signal(int)               # нажали стык: номер клипа, в который переход
    dropped = Signal(object, str, float)   # материал (путь или файлы), дорожка, секунда
    lane = Signal(str, object)             # нажали значок дорожки или пустое место на ней

    # Выбранный клип один (его свойства справа), а в group — все выделенные вместе с ним.
    @property
    def selected(self):
        return self._selected

    @selected.setter
    def selected(self, ident):
        self._selected = ident
        self.group = set() if ident is None else {ident}

    def chosen_ids(self):
        return [c.id for c in self.project.clips if c.id in self.group]

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.scale, self.offset, self.selected = 60.0, 0.0, None
        self.hold, self.stuck, self.coming, self.hot, self.fitted = None, None, None, None, True
        self.side, self.over_bar = 44, True
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAccessibleName("Лента")

    @property
    def project(self):
        return self.page.project

    # --- места ---
    def x(self, t):
        return self.side + (t - self.offset) * self.scale

    def time(self, x):
        return (x - self.side) / self.scale + self.offset

    def lanes(self):
        """{дорожка: (верх, высота)}. Вторые дорожки видны, только когда нужны."""
        used = {c.track for c in self.project.clips}
        held = self.project.get(self.hold["id"]) if self.hold and "id" in self.hold else None
        kinds = {sort(held.track)} if held and held.track != "main" else {self.coming["kind"]} if self.coming and self.coming["kind"] != "main" else set()
        shown = [t for t in TRACKS if t in ("text", "over", "main", "sound") or t in used or t in self.project.tracks or sort(t) in kinds]
        top = (18 if self.over_bar else 4) + 22
        room = self.height() - top - 8 - 4 * (len(shown) - 1)
        whole, out, y = sum(SHARE[sort(t)] for t in shown), {}, float(top)
        for track in shown:
            high = room * SHARE[sort(track)] / whole
            out[track] = y, high
            y += high + 4
        return out

    def box(self, clip):
        top, high = self.lanes()[clip.track]
        return QRectF(self.x(clip.start), top, max(3.0, clip.dur * self.scale), high)

    def bar(self):
        return QRectF(self.side, 7, self.width() - self.side - 14, 12)

    # --- окошко на полосе: какой участок ленты перед глазами ---
    def pane(self):
        """Окошко на полосе обзора."""
        bar, total = self.bar(), max(self.project.duration(), .1)
        k = bar.width() / total
        a, b = max(0.0, min(total, self.offset)), max(0.0, min(total, self.time(self.width() - 10)))
        wide = max(16.0, (b - a) * k)
        left = min(bar.left() + a * k, bar.right() - wide)
        return QRectF(left, bar.top() - 1, wide, bar.height() + 2)

    def grip(self, at):
        """За что взялись: "a" и "b" — края, "pan" — само окошко, "jump" — мимо него; None — не полоса."""
        if not self.over_bar or at.y() >= 22 or not self.project.clips:
            return None
        pane = self.pane()
        near = 5 if pane.width() > 30 else 2                 # у узкого окошка края цепляются снаружи, иначе не за что тащить
        if pane.left() - 8 <= at.x() <= pane.left() + near:
            return "a"
        if pane.right() - near <= at.x() <= pane.right() + 8:
            return "b"
        return "pan" if pane.contains(QPointF(at.x(), pane.center().y())) else "jump"

    def show_span(self, a, b, keep="a"):
        """Показать участок от a до b во всю ленту. keep — какой край стоит на месте, если мельче или крупнее уже нельзя."""
        room = self.width() - self.side - 10
        self.scale = max(SLOW, min(FAST, room / max(.01, b - a)))
        self.offset = max(0.0, a if keep == "a" else b - room / self.scale)
        self.fitted = False
        self.update()

    def pull_pane(self, at):
        hold, total = self.hold, max(self.project.duration(), .1)
        go = (at.x() - hold["x"]) * total / self.bar().width()
        a, b = hold["span"]
        least = (self.width() - self.side - 10) / FAST
        if hold["grip"] == "a":
            self.show_span(max(0.0, min(b - least, a + go)), b, "b")
        elif hold["grip"] == "b":
            self.show_span(a, min(total, max(a + least, b + go)))
        else:
            self.offset = max(0.0, min(max(0.0, total - (b - a)), a + go))
            self.fitted = False
            self.update()

    def clip_at(self, at):
        for clip in sorted(self.project.clips, key=lambda c: c.id == self.selected, reverse=True):
            if clip.track in self.lanes() and self.box(clip).adjusted(-2, 0, 2, 0).contains(at):
                return clip
        return None

    def track_at(self, y):
        return next((t for t, (top, high) in self.lanes().items() if top - 2 <= y < top + high + 2), None)

    def joint_at(self, at):
        """Клип, в чей стык с прошлым попали."""
        top, high = self.lanes()["main"]
        if not top <= at.y() <= top + high:
            return None
        return next((c for c in self.project.on("main") if c.start > 0 and abs(self.x(c.start) - at.x()) < 10 and abs(at.y() - top - high / 2) < 11), None)

    def fit(self):
        total = max(self.project.duration(), 4.0)
        self.scale, self.offset, self.fitted = max(SLOW, min(FAST, (self.width() - self.side - 30) / total)), 0.0, True
        self.update()

    def zoom(self, factor, x=None):
        x = self.x(self.page.engine.t) if x is None else x
        t = self.time(x)
        self.scale = max(SLOW, min(FAST, self.scale * factor))
        self.offset = max(0.0, t - (x - self.side) / self.scale)
        self.fitted = False
        self.update()

    def follow(self, t):
        """Головка не уходит за край."""
        x = self.x(t)
        if x > self.width() - 40 or x < self.side:
            self.offset = max(0.0, t - (self.width() - self.side) / self.scale * (.12 if x > self.side else .5))
        self.update()

    def resizeEvent(self, _):
        if self.fitted:
            self.fit()

    # --- мышь ---
    def mousePressEvent(self, event):
        at = event.position()
        if event.button() != Qt.LeftButton:
            return
        if self.over_bar and at.y() < 22:
            grip, total = self.grip(at), max(self.project.duration(), .1)
            if grip is None:
                return
            a, b = self.offset, min(total, self.time(self.width() - 10))
            if grip == "jump":                               # щёлкнули мимо: окошко встаёт серединой под мышь и дальше едет за ней
                middle, half = (at.x() - self.bar().left()) / self.bar().width() * total, (b - a) / 2
                a = max(0.0, min(max(0.0, total - 2 * half), middle - half))
                b, self.offset, self.fitted = a + 2 * half, a, False
            self.hold = {"mode": "bar", "grip": grip, "x": at.x(), "span": (a, b)}
            self.setCursor(Qt.SizeHorCursor if grip in ("a", "b") else Qt.ClosedHandCursor)
            return self.update()
        if self.icon_lane(at):
            return self.lane.emit(self.icon_lane(at), event.globalPosition().toPoint())
        joint = self.joint_at(at)
        if joint is not None:
            return self.joined.emit(joint.id)
        clip, mods = self.clip_at(at), event.modifiers()
        ctrl, shift = bool(mods & Qt.ControlModifier), bool(mods & Qt.ShiftModifier)
        if clip is None:
            if ctrl or shift:                               # рамка: обвести несколько клипов
                self.hold = {"mode": "band", "at": at, "to": at, "base": set(self.group)}
                return
            self.pick(None)
            self.hold = {"mode": "seek"}
            return self.mouseMoveEvent(event)
        if ctrl:
            return self.choose(self.group ^ {clip.id}, clip.id)
        if shift:
            return self.choose(self.group | self.between(clip), clip.id)
        self.pick(clip.id)
        if self.project.locked(clip):
            self.hold = {"mode": "locked", "id": clip.id, "at": at}
            return
        box, edge = self.box(clip), min(10.0, self.box(clip).width() / 4)
        mode = "a" if at.x() < box.left() + edge else "b" if at.x() > box.right() - edge else "move"
        self.hold = {"mode": mode, "id": clip.id, "at": at, "from": self.project.to_json(), "start": clip.start, "end": clip.end, "moved": False, "track": clip.track}

    def pick(self, ident):
        if ident != self.selected or len(self.group) > 1:
            self.selected = ident
            self.picked.emit(ident)
        self.update()

    def choose(self, idents, lead=None):
        """Выделить несколько. lead — кто главный, если он среди выделенных."""
        idents = set(idents)
        if lead not in idents:
            lead = self._selected if self._selected in idents else next((c.id for c in self.project.clips if c.id in idents), None)
        if idents == self.group and lead == self._selected:
            return
        self._selected, self.group = lead, idents
        self.picked.emit(lead)
        self.update()

    def between(self, clip):
        """Клипы той же дорожки от главного выбранного до clip."""
        lead = self.project.get(self._selected)
        if lead is None or lead.track != clip.track:
            return {clip.id}
        a, b = sorted((lead.start, clip.start))
        return {c.id for c in self.project.on(clip.track) if a - 1e-6 <= c.start <= b + 1e-6}

    def icon_lane(self, at):
        """Дорожка, по чьему значку слева щёлкнули."""
        if self.side <= 30 or not 0 <= at.x() < self.side - 4 or self.over_bar and at.y() < 22:
            return None
        return self.track_at(at.y())

    def snap(self, t, skip=None, tail=0.0):
        if not self.page.magnet:
            self.stuck = None
            return max(0.0, t)
        found, self.stuck = self.project.snap(t, 8 / self.scale, skip, self.page.engine.t, tail)
        return found

    def restore(self):
        """Правка мышью всегда считается от того, что было при нажатии: ошибки не копятся."""
        self.project.__dict__.update(Project.from_json(self.hold["from"]).__dict__)

    def mouseMoveEvent(self, event):
        at, hold = event.position(), self.hold
        if hold is None:
            return self.hover(at)
        if hold["mode"] == "bar":
            return self.pull_pane(at)
        if hold["mode"] == "seek":
            return self.seeked.emit(self.snap(self.time(at.x())))
        if hold["mode"] == "locked":
            return
        if hold["mode"] == "band":
            hold["to"] = at
            area = QRectF(hold["at"], at).normalized()
            lanes = self.lanes()
            inside = {c.id for c in self.project.clips if c.track in lanes and self.box(c).intersects(area)}
            self.choose(hold["base"] | inside)
            return self.update()
        if not hold["moved"] and (at - hold["at"]).manhattanLength() < 5:
            return
        hold["moved"] = True
        shift = (at.x() - hold["at"].x()) / self.scale
        self.restore()
        project, clip = self.project, self.project.get(hold["id"])
        main = clip.track == "main"
        if hold["mode"] in "ab":
            edge = hold["mode"]
            goal = self.snap((hold["start"] if edge == "a" else hold["end"]) + shift, clip.id)
            if main:
                if edge == "a":                              # левый край стоит на месте: щупаем, сколько отрезали
                    goal = hold["start"] + shift
                    self.stuck = None
                project.trim_main(clip.id, edge, goal)
            else:
                project.trim(clip.id, edge, goal)
        elif main:
            hold["lift"] = shift * self.scale, max(-14.0, min(14.0, at.y() - hold["at"].y()))
            hold["goal"] = hold["start"] + shift + (clip.dur if shift > 0 else 0)
        else:
            track = self.track_at(at.y())
            project.move(clip.id, self.snap(hold["start"] + shift, clip.id, clip.dur), track if track and sort(track) == sort(clip.track) else None)
        self.page.touched()
        self.update()

    def hover(self, at):
        track = self.icon_lane(at)
        if track or self.hot and self.hot[0] == "lane":
            if (self.hot != ("lane", track)) if track else True:
                self.hot = ("lane", track) if track else None
                self.setCursor(Qt.PointingHandCursor if track else Qt.ArrowCursor)
                self.setToolTip("Дорожка: без звука, скрыть, запереть" if track else "")
                self.update()
            if track:
                return
        grip = self.grip(at)
        if grip is not None or self.hot and self.hot[0] == "bar":
            hot = ("bar", grip) if grip else None
            if hot != self.hot:
                self.hot = hot
                self.setCursor({"a": Qt.SizeHorCursor, "b": Qt.SizeHorCursor, "pan": Qt.OpenHandCursor, "jump": Qt.PointingHandCursor}.get(grip, Qt.ArrowCursor))
                self.setToolTip({"a": "Тяни край: крупнее или мельче", "b": "Тяни край: крупнее или мельче", "pan": "Тащи: лента поедет. Двойной щелчок покажет весь ролик"}.get(grip, ""))
                self.update()
            if grip is not None:
                return
        clip, joint = self.clip_at(at), self.joint_at(at)
        hot = ("joint", joint.id) if joint is not None else ("clip", clip.id) if clip is not None else None
        shape = Qt.PointingHandCursor if joint is not None else Qt.ArrowCursor
        if clip is not None and joint is None:
            box = self.box(clip)
            edge = min(10.0, box.width() / 4)
            shape = Qt.SizeHorCursor if at.x() < box.left() + edge or at.x() > box.right() - edge else Qt.OpenHandCursor
        self.setCursor(shape)
        if hot != self.hot:
            self.hot = hot
            self.setToolTip("Переход между клипами" if joint is not None else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mouseReleaseEvent(self, event):
        hold, self.hold, self.stuck = self.hold, None, None
        if hold and hold.get("moved"):
            if "goal" in hold:
                self.project.reorder(hold["id"], hold["goal"])
            self.changed.emit()
        elif hold and hold.get("id") and event.button() == Qt.LeftButton:
            self.seeked.emit(self.time(event.position().x()))
        self.update()

    def mouseDoubleClickEvent(self, event):
        if self.clip_at(event.position()) is None:
            self.fit()

    def contextMenuEvent(self, event):
        clip = self.clip_at(QPointF(event.pos()))
        if clip is not None:
            if clip.id in self.group:
                self._selected = clip.id
                self.picked.emit(clip.id)
                self.update()
            else:
                self.pick(clip.id)
            return self.asked.emit(clip.id, event.globalPos())
        track = self.track_at(event.pos().y())
        if track:
            self.lane.emit(track, event.globalPos())

    def wheelEvent(self, event):
        delta = event.angleDelta()
        if event.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return self.zoom(1.0016 ** (delta.y() or delta.x()), event.position().x())
        step = delta.x() or delta.y()
        most = max(0.0, self.project.duration() - (self.width() - self.side) / self.scale * .6)
        self.offset = max(0.0, min(most, self.offset - step / self.scale * .6))
        self.fitted = False
        self.update()

    # --- материал несут на ленту ---
    def dragEnterEvent(self, event):
        data = event.mimeData()
        if data.hasFormat(MIME):
            paths = bytes(data.data(MIME)).decode("utf-8").split("\n")
            kinds = {self.page.library.get(path, {}).get("kind", "video") for path in paths}
            kind = kinds.pop() if len(kinds) == 1 else "video"       # вперемешку: ведут видео, звук ляжет на свою дорожку
            self.coming = {"what": tuple(paths), "kind": {"audio": "sound", "text": "text"}.get(kind, "main"), "free": kind in ("video", "image")}
        elif any(u.isLocalFile() for u in data.urls()):
            self.coming = {"what": [u.toLocalFile() for u in data.urls() if u.isLocalFile()], "kind": "main", "free": True}
        else:
            return event.ignore()
        event.acceptProposedAction()
        self.dragMoveEvent(event)

    def dragMoveEvent(self, event):
        if self.coming is None:
            return
        at, track = event.position(), self.track_at(event.position().y())
        kind = self.coming["kind"]
        if self.coming["free"]:                               # видео и картинку можно и на главную, и поверх
            kind = track if track and sort(track) == "over" else "main"
        elif not track or sort(track) != kind:
            track = kind
        self.coming["track"] = track if kind != "main" and track and sort(track) == sort(kind) else kind
        t = max(0.0, self.time(at.x()))
        self.coming["t"] = min(self.project.joints(), key=lambda j: abs(j - t)) if self.coming["track"] == "main" else self.snap(t)
        event.acceptProposedAction()
        self.update()

    def dragLeaveEvent(self, _):
        self.coming = self.stuck = None
        self.update()

    def dropEvent(self, event):
        coming, self.coming, self.stuck = self.coming, None, None
        if coming:
            event.acceptProposedAction()
            self.dropped.emit(coming["what"], coming.get("track", "main"), coming.get("t", 0.0))
        self.update()

    # --- вид ---
    def paintEvent(self, _):
        p, project, wide = painter(self), self.project, self.width()
        zoomer = getattr(self.page, "zoomer", None)
        if zoomer is not None and zoomer.shown != self.scale:       # колесом или жестом — бегунок масштаба следом
            zoomer.update()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), radius(22), radius(22))
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), radius(22), radius(22))
        p.setClipPath(shape)
        lanes, total = self.lanes(), project.duration()
        if self.over_bar:
            self.paint_bar(p, total)
        self.paint_ruler(p, total, lanes)
        for track, (top, high) in lanes.items():
            p.setPen(Qt.NoPen)
            p.setBrush(blend(cool(), T["card"], .55))
            p.drawRoundedRect(QRectF(self.side, top, wide - self.side - 10, high), radius(7), radius(7))
        p.save()
        p.setClipRect(QRectF(self.side - 3, 0, wide - self.side - 5, self.height()), Qt.IntersectClip)
        if project.captions.get("beat", True):
            tone = QColor(T["ac"])
            tone.setAlpha(70)
            p.setPen(QPen(tone, 1))
            beats = [self.x(b) for b in project.beat_times()]
            if len(beats) > 1 and (beats[-1] - beats[0]) / len(beats) > 4:
                for x in beats:
                    if self.side <= x <= wide:
                        p.drawLine(QPointF(x, lanes["main"][0] - 3), QPointF(x, self.height() - 8))
        held = self.hold if self.hold and self.hold.get("lift") else None
        for clip in project.clips:
            if clip.track in lanes and not (held and clip.id == held["id"]):
                box = self.box(clip)
                if box.right() > self.side - 4 and box.left() < wide:
                    p.setOpacity(.35 if project.flag(clip.track, "hide") else 1.0)
                    self.paint_clip(p, clip, box)
                    p.setOpacity(1)
        self.paint_joins(p, lanes)
        self.paint_span(p, lanes)
        if self.hold and self.hold["mode"] == "band":
            tone = QColor(T["ac"])
            p.setPen(QPen(tone, 1.2, Qt.DashLine))
            tone.setAlpha(40)
            p.setBrush(tone)
            p.drawRoundedRect(QRectF(self.hold["at"], self.hold["to"]).normalized(), radius(4), radius(4))
        if held:
            clip = project.get(held["id"])
            at = min((j for j in project.joints() if not clip.start + 1e-6 < j < clip.end - 1e-6), key=lambda j: abs(j - held["goal"]))
            self.paint_slot(p, at, lanes["main"])
            p.setOpacity(.86)
            self.paint_clip(p, clip, self.box(clip).translated(*held["lift"]))
            p.setOpacity(1)
        if self.coming and "t" in self.coming:
            self.paint_slot(p, self.coming["t"], lanes[self.coming["track"]] if self.coming["track"] in lanes else lanes["main"])
        for t, _ in project.markers:
            x = self.x(t)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFC531"))
            p.drawPolygon([QPointF(x - 5, lanes[next(iter(lanes))][0] - 12), QPointF(x + 5, lanes[next(iter(lanes))][0] - 12), QPointF(x, lanes[next(iter(lanes))][0] - 5)])
        if self.stuck is not None:
            p.setPen(QPen(QColor("#FFC531"), 1.4, Qt.DashLine))
            x = self.x(self.stuck)
            p.drawLine(QPointF(x, 22), QPointF(x, self.height() - 6))
        x, top = self.x(self.page.engine.t), 22 if self.over_bar else 4
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.drawLine(QPointF(x, top + 8), QPointF(x, self.height() - 6))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(x - 5.5, top, 11, 14), radius(4.5), radius(4.5))
        p.restore()
        if self.side > 30:
            for track, (top, high) in lanes.items():
                flags = [sign for name, sign in (("lock", "cut:lock"), ("hide", "cut:hidden"), ("mute", "cut:mute")) if project.flag(track, name)]
                if not flags:
                    art.sign(p, "mic" if track == "sound2" else SIGNS[sort(track)], QRectF(self.side / 2 - 8, top + high / 2 - 7.5, 15, 15), T["mu"])
                    continue
                each = 13
                left = self.side / 2 - len(flags) * each / 2 - .5
                for n, sign in enumerate(flags):              # включённое на дорожке видно вместо её значка
                    art.sign(p, sign, QRectF(left + n * each, top + high / 2 - 6.5, 12.5, 12.5), T["ac"], 2.2)
        if not project.clips:
            text(p, QRectF(self.side, lanes["main"][0], wide - self.side - 10, lanes["main"][1]), "Перетащи сюда видео, фото или музыку", 13, T["mu"], 600)

    def paint_span(self, p, lanes):
        """Отметки отрезка для экспорта: всё за ними приглушено."""
        project = self.project
        if project.in_point is None and project.out_point is None:
            return
        top = min(y for y, _ in lanes.values()) - 4
        low = self.height() - 6
        tone = QColor(T["card"])
        tone.setAlpha(165)
        for t, side in ((project.in_point, "a"), (project.out_point, "b")):
            if t is None:
                continue
            x = self.x(t)
            p.setPen(Qt.NoPen)
            p.setBrush(tone)
            if side == "a" and x > self.side:
                p.drawRect(QRectF(self.side, top, x - self.side, low - top))
            if side == "b" and x < self.width() - 10:
                p.drawRect(QRectF(x, top, self.width() - 10 - x, low - top))
            p.setPen(QPen(QColor("#FFC531"), 2))
            p.drawLine(QPointF(x, top), QPointF(x, low))
            foot = 6 if side == "a" else -6
            p.drawLine(QPointF(x, top), QPointF(x + foot, top))
            p.drawLine(QPointF(x, low), QPointF(x + foot, low))

    def paint_slot(self, p, t, lane):
        x = self.x(t)
        p.setPen(Qt.NoPen)
        tone = QColor(T["ac"])
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(x - 2, lane[0] - 3, 4, lane[1] + 6), radius(2), radius(2))
        tone.setAlpha(60)
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(x - 8, lane[0] - 3, 16, lane[1] + 6), radius(7), radius(7))

    def paint_bar(self, p, total):
        """Весь ролик одной полосой: видно, какой участок перед глазами."""
        bar = self.bar()
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(bar, radius(6), radius(6))
        if not total:
            return
        k = bar.width() / total
        for clip in self.project.on("main"):
            p.setBrush(QColor(T["ac"]) if clip.id == self.selected else blend(cool(), T["fg"], .16))
            p.drawRoundedRect(QRectF(bar.left() + clip.start * k + .7, bar.top() + 2.5, max(1.5, clip.dur * k - 1.4), 7), radius(2.5), radius(2.5))
        pane, held = self.pane(), self.hold["grip"] if self.hold and self.hold["mode"] == "bar" else ""
        lit = held or (self.hot[1] if self.hot and self.hot[0] == "bar" else "")
        tone = QColor(T["fg"])
        tone.setAlpha(46 if lit in ("pan", "jump") else 26)
        p.setBrush(tone)
        p.setPen(QPen(QColor(T["fg"]), 1.5))
        p.drawRoundedRect(pane, radius(7), radius(7))
        p.setPen(Qt.NoPen)
        for side, x in (("a", pane.left()), ("b", pane.right())):      # ручки на краях: видно, что за них тянут
            p.setBrush(QColor(T["ac"] if lit == side else T["fg"]))
            p.drawRoundedRect(QRectF(x - 2.5, pane.top() - 1, 5, pane.height() + 2), radius(2.5), radius(2.5))
        x = bar.left() + min(total, self.page.engine.t) * k
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(x - 1.2, bar.top() - 2, 2.4, bar.height() + 4), radius(1.2), radius(1.2))

    def paint_ruler(self, p, total, lanes):
        step = next((s for s in (5 / self.page.project.fps, .5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600) if s * self.scale >= 62), 1200)
        n, top = max(0, math.floor(self.offset / step)), (18 if self.over_bar else 4) + 2
        while True:
            t = n * step
            x = self.x(t)
            if x > self.width() - 20:
                break
            if x >= self.side - 2:
                text(p, QRectF(x - 1, top, 60, 16), tall_time(t, step < 1), 10.5, T["mu"], 500, align=LEFT)
            n += 1

    def paint_joins(self, p, lanes):
        """Кружок на каждом стыке: пустой — просто стык, залитый — переход стоит."""
        top, high = lanes["main"]
        for clip in self.project.on("main"):
            if clip.start <= 0 or not clip.join and self.hot != ("joint", clip.id) and self.scale * clip.dur < 34:
                continue
            c, hot = QPointF(self.x(clip.start), top + high / 2), self.hot == ("joint", clip.id)
            if clip.join:
                p.setPen(Qt.NoPen)
                tone = QColor(255, 255, 255, 70)
                p.setBrush(tone)
                p.drawRoundedRect(QRectF(c.x(), top, clip.join_dur * self.scale, high), radius(5), radius(5))
            r = 9 if clip.join or hot else 5.5
            p.setPen(QPen(QColor(T["card"]), 2))
            p.setBrush(QColor(T["ac"]) if clip.join else QColor("#FFFFFF"))
            p.drawEllipse(c, r, r)
            if r > 6:
                art.sign(p, "swap" if clip.join else "cut:plus", QRectF(c.x() - 5, c.y() - 5, 10, 10), "#FFFFFF" if clip.join else "#1B1917", 2.4)

    def paint_clip(self, p, clip, box):
        on, kind = clip.id in self.group, sort(clip.track)
        body = box.adjusted(.6, 0, -.6, 0)
        r = min(8.0, body.width() / 3)
        path = QPainterPath()
        path.addRoundedRect(body, radius(r), radius(r))
        p.save()
        p.setClipPath(path, Qt.IntersectClip)
        thumbs, wave = self.page.art_of(clip)
        if clip.kind in ("video", "image") and thumbs:
            shot = thumbs[0]
            each = max(8.0, body.height() * shot.width() / max(1, shot.height()))
            first = max(0, math.floor((self.side - body.left()) / each))
            for n in range(first, math.ceil(min(body.width(), self.width() - body.left()) / each) + 1):
                t = clip.src + (n + .5) * each / self.scale * clip.speed
                shot = thumbs[0] if clip.still or not clip.length else thumbs[max(0, min(len(thumbs) - 1, int(t / clip.length * len(thumbs))))]
                p.drawImage(QRectF(body.left() + n * each, body.top(), each + .5, body.height()), shot)
        else:
            tone = QColor(TONES.get(clip.track) or TONES.get(kind) or "#3F6F8F")
            p.fillRect(body, tone if kind != "text" else blend(T["card"], tone.name(), .62))
        if wave and (kind == "sound" or clip.track == "main" and clip.sound and clip.volume > 0 and body.height() > 34):
            self.paint_wave(p, clip, body if kind == "sound" else QRectF(body.left(), body.bottom() - 13, body.width(), 13), wave)
        if clip.fade_in or clip.fade_out:
            p.setPen(QPen(QColor(255, 255, 255, 170), 1.3))
            p.drawLine(QPointF(body.left(), body.bottom()), QPointF(body.left() + clip.fade_in * self.scale, body.top()))
            p.drawLine(QPointF(body.right(), body.bottom()), QPointF(body.right() - clip.fade_out * self.scale, body.top()))
        words = clip.text.split("\n")[0] if clip.kind == "text" else self.page.title_of(clip)
        if clip.speed != 1:
            words = f"×{clip.speed:g} " + words
        if body.width() > 34 and words:
            size = QFontMetricsF(face(11, 700))
            words = size.elidedText(words, Qt.ElideRight, body.width() - 18)
            tag = QRectF(max(body.left(), self.side) + 4, body.top() + 3.5, size.horizontalAdvance(words) + 12, 17) if kind != "text" else QRectF(max(body.left(), self.side) + 3, body.top(), body.width() - 8, body.height())
            if kind != "text":
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(0, 0, 0, 130))
                p.drawRoundedRect(tag, radius(6), radius(6))
            text(p, tag.adjusted(6, 0, 0, 0), words, 11, "#FFFFFF" if kind != "text" or QColor(T["bg"]).lightness() < 128 else "#5A1E10", 700, align=LEFT)
        if clip.path in self.page.gone and clip.kind != "text":
            p.fillRect(body, QColor(190, 40, 30, 150))
            if body.width() > 60:
                text(p, body.adjusted(4, 0, -4, 0), "нет файла", 11, "#FFFFFF", 800)
        p.restore()
        if clip.vkeys and (clip.sound or clip.kind == "audio"):
            self.paint_volume(p, clip, body)
        for t in clip.key_times():                            # ключевые кадры: ромбы у нижнего края
            x, y = self.x(t), body.bottom() - 6
            x = max(body.left() + 4, min(body.right() - 4, x))
            p.setPen(QPen(QColor(0, 0, 0, 150), 1))
            p.setBrush(QColor("#FFC531"))
            p.drawPolygon([QPointF(x, y - 4.5), QPointF(x + 4.5, y), QPointF(x, y + 4.5), QPointF(x - 4.5, y)])
        if on:
            p.setPen(QPen(QColor(T["ac"]), 2.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(body, radius(r), radius(r))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            if body.width() > 26:
                for x in (body.left() + 3.5, body.right() - 6.5):
                    p.drawRoundedRect(QRectF(x, body.center().y() - 8, 3, min(16, body.height() - 6)), radius(1.5), radius(1.5))

    def paint_volume(self, p, clip, body):
        """Линия громкости по ключам: низ — тишина, верх — 200 %."""
        high = lambda v: body.bottom() - 3 - (body.height() - 6) * min(2.0, v) / 2
        dots = [QPointF(self.x(t), high(value)) for t, value in ((clip.time_of(m), v) for m, v in clip.vkeys) if clip.start - 1e-6 <= t <= clip.end + 1e-6]
        line = [QPointF(body.left(), high(clip.level(clip.start))), *dots, QPointF(body.right(), high(clip.level(clip.end)))]
        p.save()
        p.setClipRect(body, Qt.IntersectClip)
        p.setBrush(Qt.NoBrush)
        for pen in (QPen(QColor(0, 0, 0, 120), 3.4), QPen(QColor("#FFC531"), 1.6)):
            p.setPen(pen)
            p.drawPolyline(line)
        p.setPen(QPen(QColor(0, 0, 0, 150), 1))
        p.setBrush(QColor("#FFC531"))
        for dot in dots:
            p.drawEllipse(dot, 3.2, 3.2)
        p.restore()

    def paint_wave(self, p, clip, box, wave):
        rate, tone = 20, QColor(255, 255, 255, 190)
        p.setPen(Qt.NoPen)
        p.setBrush(tone)
        left, right = max(box.left(), self.side), min(box.right(), self.width())
        x, middle = left, box.center().y()
        while x < right:
            a = clip.src + (x - box.left()) / self.scale * clip.speed
            b = a + 3 / self.scale * clip.speed
            piece = wave[int(a * rate):max(int(a * rate) + 1, int(b * rate))]
            high = max(1.2, min(1.0, max(piece, default=0) * clip.volume) * box.height() * .86)
            p.drawRect(QRectF(x, middle - high / 2, 2, high))
            x += 3

    # --- картинка для перетаскивания ---
    @staticmethod
    def parcel(*paths):
        data = QMimeData()
        data.setData(MIME, "\n".join(paths).encode("utf-8"))
        return data


def ghost(kind):
    """Заглушка вместо миниатюры, пока кадр не прочитан."""
    image = QImage(128, 72, QImage.Format_RGB32)
    p = painter(image)
    fill = QLinearGradient(0, 0, 128, 72)
    a, b = {"video": ("#41658A", "#2B3F5C"), "image": ("#7A63C7", "#4A3A82"), "audio": ("#2F8F78", "#1F5B4B")}.get(kind, ("#555555", "#333333"))
    fill.setColorAt(0, QColor(a))
    fill.setColorAt(1, QColor(b))
    p.fillRect(image.rect(), fill)
    art.sign(p, {"audio": "cut:music", "image": "cut:image"}.get(kind, "cut:play"), QRectF(50, 22, 28, 28), "#FFFFFF", 1.8)
    p.end()
    return image


strict(Ribbon)
