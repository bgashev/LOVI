"""Рабочий стол: окна-виджеты под всеми программами, сетка, перетаскивание, размер и общий пульс."""
import sys
import time

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QImage, QImageReader, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from ..hotkey import art
from ..pace import tune
from ..smart import halt
from ..studio import menu, text
from ..toolparts import painter
from .. import accent, background
from ..widgets import T, THEMES, animate, reduced_motion
from . import shelf
from .kinds import KINDS, Look
from .pad import LIMIT, WORDS as PADS, Pad
from .stretch import Rim, Sizes, Stretch
from .styles import inks
from .. import journal

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
ROUND = 28
BEAT = 1000
STEP, PET = 350, 1200       # мс между виджетами при запуске и пауза перед персонажем


def desktop_level(widget):
    """Windows: окно принадлежит рабочему столу. Не всплывает над программами и не пропадает по Win+D."""
    if not WINDOWS:
        return
    import ctypes
    from ctypes import wintypes
    try:
        user = ctypes.WinDLL("user32")
        user.FindWindowW.restype = wintypes.HWND
        user.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
        own = wintypes.HWND(int(widget.winId()))
        user.SetWindowLongPtrW(own, -8, user.FindWindowW("Progman", None))        # GWLP_HWNDPARENT
        user.SetWindowPos(own, wintypes.HWND(1), 0, 0, 0, 0, 0x0013)               # вниз, не двигая и не забирая фокус
    except Exception:
        journal.note()


class Paper:
    """Обои экрана: чёткие для предпросмотра и размытые под стекло. Считаем один раз на экран, дальше только вырезаем."""

    def __init__(self):
        self.kept, self.name, self.asked, self.sharp = {}, None, 0.0, {}

    def source(self):
        if time.monotonic() - self.asked > 20 or self.name is None:
            self.asked = time.monotonic()
            try:
                from ..hotkey import system
                name = str(system.wallpaper_now() or "")
            except Exception:
                name = ""
            if name != self.name:
                self.name, self.kept, self.sharp = name, {}, {}
        return self.name

    def under(self, screen):
        """Обои экрана, размытые и уменьшенные вчетверо, или None."""
        name, size = self.source(), screen.geometry().size()
        key = screen.name(), size.width(), size.height()
        if key not in self.kept:
            self.kept[key] = self.blur(name, size) if name else None
        return self.kept[key]

    def clear(self, screen):
        """Те же обои без размытия, шириной до 1600 точек, или None."""
        name, size = self.source(), screen.geometry().size()
        key = screen.name(), size.width(), size.height()
        if key not in self.sharp:
            self.sharp[key] = self.fetch(name, size, min(1.0, 1600 / max(1, size.width()))) if name else None
        return self.sharp[key]

    @staticmethod
    def fetch(name, size, share):
        reader = QImageReader(name)
        reader.setAutoTransform(True)
        full = reader.size()
        w, h = max(1, round(size.width() * share)), max(1, round(size.height() * share))
        if full.isValid() and full.width() and full.height():
            k = max(w / full.width(), h / full.height())
            reader.setScaledSize(full * k)
        image = reader.read()
        if image.isNull():
            return None
        return image.convertToFormat(QImage.Format_RGB32).copy((image.width() - w) // 2, (image.height() - h) // 2, w, h)

    @classmethod
    def blur(cls, name, size):
        """Три прохода усреднения по строкам и столбцам: почти гауссово размытие, без квадратов."""
        import numpy as np
        image = cls.fetch(name, size, .25)
        if image is None:
            return None
        w, h = image.width(), image.height()
        field = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine())[:, :w * 4].reshape(h, w, 4).astype(np.float32)
        reach = max(2, w // 46)
        for _ in range(3):
            for axis in (0, 1):
                pads = [(0, 0)] * 3
                pads[axis] = reach + 1, reach
                total = np.cumsum(np.pad(field, pads, mode="edge"), axis=axis, dtype=np.float64)
                far, near = [slice(None)] * 3, [slice(None)] * 3
                far[axis], near[axis] = slice(2 * reach + 1, None), slice(None, -2 * reach - 1)
                field = ((total[tuple(far)] - total[tuple(near)]) / (2 * reach + 1)).astype(np.float32)
        out = np.ascontiguousarray(np.clip(field + .5, 0, 255).astype(np.uint8))
        return QImage(out.data, w, h, w * 4, QImage.Format_RGB32).copy()


PAPER = Paper()          # одни на всю программу: размыть обои — самое долгое в открытии виджетов


def plate(p, box, look, paper=None, spot=None, radius=ROUND, hidden=False):
    """Подложка виджета. paper и spot — размытые обои и место на них.

    hidden — сверху ляжет рисунок со своим фоном: подложку прячем под него, иначе её край просвечивает
    вокруг тонким чужим контуром."""
    if hidden:
        inner = box.adjusted(1, 1, -1, -1)
        if spot is not None:
            x, y = spot.width() / max(1.0, box.width()), spot.height() / max(1.0, box.height())
            spot = spot.adjusted(x, y, -x, -y)
        box, radius = inner, max(0.0, radius - 1)
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    if look.name == "glass" and paper is not None:
        p.save()
        p.setClipPath(path, Qt.IntersectClip)
        p.drawImage(box, paper, spot)
        p.restore()
    p.setPen(Qt.NoPen)
    fill = QColor(look.fill)
    if look.name == "glass" and paper is None:
        fill.setAlphaF(.86)                # обоев не узнали: делаем плотнее, чтобы текст читался
    p.fillPath(path, fill)
    if look.edge is not None:
        p.setPen(QPen(look.edge, 1.4))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(box.adjusted(.7, .7, -.7, -.7), radius - .7, radius - .7)


class Handles(QWidget):
    """Капсула с кнопками. Стоит снаружи, над виджетом: содержимое под ней не прячется."""
    HIGH, AWAY = 34, 6
    WORDS = {"x": "Убрать", "grip": "Передвинуть", "edit": "Изменить", **PADS}

    def __init__(self, tile):
        super().__init__(tile, Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.tile, self.hot, self.t, self.anim, self.on = tile, "", 0.0, None, False
        self.setMouseTracking(True)
        self.list = Sizes(self)
        self.later = QTimer(self)                      # мышь идёт от виджета к кнопкам: не прячемся сразу
        self.later.setSingleShot(True)
        self.later.setInterval(260)
        self.later.timeout.connect(self.check)

    def cells(self):
        x, out = 3.0, {}
        wide = {"grip": 38, "size": {"": 48, "T": 62}.get(self.tile.preset(), 34)}
        tools = list(PADS) if self.tile.pad() is not None else []
        for key in ["grip"] + tools + (["size"] if len(self.tile.sizes()) > 1 or not self.tile.preset() else []) + (["edit"] if self.tile.own else []) + ["x"]:
            x += 8 if tools and key in (tools[0], "size") else 0                # иконки заметки стоят своей группой
            out[key] = QRectF(x, 3, wide.get(key, 32), self.HIGH - 6)
            x = out[key].right() + 2
        return out

    def appear(self, on):
        if on and not self.tile.isEnabled():
            return                                      # виджет ждёт своей очереди на уход
        self.later.stop()
        if on == self.on and (on or not self.isVisible()):
            return
        self.on = on
        halt(self.anim)
        if on:
            self.place()
            self.show()
            self.raise_()
        else:
            self.list.ask(False)
        self.anim = animate(self, self.t, float(on), 170, self.go, QEasingCurve.OutCubic, None if on else self.hide)

    def check(self):
        at = self.cursor().pos()
        pad = self.tile.pad()
        if self.list.near(at) or pad is not None and pad.days is not None:
            return self.later.start()                  # выбирает размер или день
        if not self.geometry().contains(at):
            self.list.ask(False)
        if not self.tile.held and not self.tile.geometry().contains(at) and not self.geometry().contains(at):
            self.appear(False)
            self.tile.rest()

    def place(self):
        """Над виджетом по центру; если сверху край экрана — под ним."""
        w, box = round(self.cells()["x"].right()) + 3, self.tile.geometry()
        area = self.tile.screen().availableGeometry()
        y = box.top() - self.AWAY - self.HIGH
        if y < area.top():
            y = box.bottom() + 1 + self.AWAY
            if y + self.HIGH > area.bottom():
                y = box.top() + self.AWAY
        x = max(area.left() + 4, min(area.right() - 4 - w, box.center().x() - w // 2))
        self.setGeometry(x, y, w, self.HIGH)

    def go(self, value):
        self.t = value
        self.update()

    def point(self):
        """Заметка подсвечивает строку, которой коснётся иконка под мышью."""
        if self.tile.pad() is not None:
            self.tile.pad().point(self.hot in PADS)

    def under(self, event):
        return next((k for k, b in self.cells().items() if b.contains(event.position())), "")

    def mouseMoveEvent(self, event):
        if self.tile.held:
            return self.tile.mouseMoveEvent(event)
        self.hot = self.under(event)
        self.setCursor({"grip": Qt.OpenHandCursor, "": Qt.ArrowCursor}.get(self.hot, Qt.PointingHandCursor))
        self.setToolTip(self.WORDS.get(self.hot, ""))
        if self.hot == "size":
            self.list.ask(True)
        elif self.hot:
            self.list.ask(False)
        self.point()
        self.update()

    def enterEvent(self, _):
        self.later.stop()

    def leaveEvent(self, _):
        self.hot = ""
        self.point()
        self.update()
        self.later.start()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.under(event) in ("grip", ""):
            self.tile.grab_it(event.globalPosition().toPoint())

    def mouseReleaseEvent(self, event):
        if self.tile.held:
            return self.tile.mouseReleaseEvent(event)
        key, desk = self.under(event), self.tile.desk
        if key == "x":
            desk.remove(self.tile)
        elif key == "size":
            self.list.drop()
        elif key == "edit":
            desk.edit(self.tile)
        elif key in PADS:
            self.tile.pad().act(key)
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.t)
        p.translate(0, (1 - self.t) * 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0B0B0C"))
        p.drawRoundedRect(QRectF(self.rect()), self.HIGH / 2, self.HIGH / 2)
        cells, now = self.cells(), self.tile.pad().here() if self.tile.pad() is not None else ()
        if PADS.keys() & cells.keys():
            p.setPen(QPen(QColor(255, 255, 255, 52), 1.5))
            for x in (cells["todo"].left() - 5, cells["date"].right() + 5):
                p.drawLine(QPointF(x, self.HIGH / 2 - 7), QPointF(x, self.HIGH / 2 + 7))
        for key, box in cells.items():
            if self.hot == key or key in now:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(255, 255, 255, 36))
                p.drawRoundedRect(box, 14, 14)
            if key == "size":
                text(p, box, shelf.NAMES.get(self.tile.preset(), "Свой"), 11.5, "#FFFFFF", 700)
            elif key == "grip":
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#FFFFFF"))
                for n in range(6):
                    p.drawEllipse(QRectF(box.center().x() - 7.6 + n % 3 * 6, box.center().y() - 4.6 + n // 3 * 6, 3.2, 3.2))
            else:
                side = 17 if key in PADS else 14 if key == "edit" else 12
                at = box.center()
                art.sign(p, key, QRectF(at.x() - side / 2, at.y() - side / 2, side, side), "#FFFFFF")


class Shade(QWidget):
    """Мягкая тень под виджетом: отдельное окно вокруг него, мышь проходит насквозь."""
    PAD, DROP = 22, 5

    def __init__(self, tile):
        super().__init__(tile, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint | Qt.NoDropShadowWindowHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.tile = tile

    def follow(self):
        pad = self.PAD
        self.setGeometry(self.tile.geometry().adjusted(-pad, -pad, pad, pad))
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        pad = self.PAD
        box = QRectF(pad, pad, self.width() - 2 * pad, self.height() - 2 * pad)
        radius = self.tile.corner_of(box)
        # под самим виджетом тени нет: стекло и прозрачные углы не темнеют
        hole, around = QPainterPath(), QPainterPath()
        hole.addRoundedRect(box, radius, radius)
        around.addRect(QRectF(self.rect()))
        p.setClipPath(around.subtracted(hole))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 2))
        cast = box.translated(0, self.DROP)
        for grow in range(pad - self.DROP, -4, -1):     # слой на слое: к краю сходит на нет
            p.drawRoundedRect(cast.adjusted(-grow, -grow, grow, grow), radius + grow, radius + grow)


class Tile(QWidget):
    """Один виджет на столе."""
    ROUND = ROUND

    def __init__(self, desk, one):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.desk, self.one, self.own = desk, one, one["k"] == "html"
        self.held, self.moved, self.anim, self.inputs, self.last, self.asked = None, False, None, {}, None, 0.0
        self.kind = None if self.own else KINDS[one["k"]](desk.host, one["data"])
        self.setWindowTitle(self.title())
        self.setAccessibleName(self.title())
        self.view = None
        if self.own:
            from .web import View
            self.view = View(self, ROUND)
            self.view.memory = one["data"].get("kept")
            self.view.keep = self.keep
            self.view.installEventFilter(self)
        self.k = 1.0                                   # во сколько раз увеличена раскладка готового виджета
        self.handles = Handles(self)
        self.shade = Shade(self)
        self.rims = [Rim(self, e) for e in ("l", "t", "r", "b", "lt", "rt", "rb", "lb")]
        self.alive = QTimer(self)
        tune(self.alive)
        self.alive.timeout.connect(self.live)
        self.fit()

    def pad(self):
        """Поле «Заметки» или None."""
        return self.inputs.get("note")

    def title(self):
        return self.one["data"].get("name") or "Свой виджет" if self.own else self.kind.name

    def sizes(self):
        return tuple(shelf.SIZES) if self.own else self.kind.sizes

    def preset(self):
        """Имя готового размера, если виджет не растянут по-своему."""
        return shelf.preset(shelf.shape(self.one))

    def shapes(self):
        """До каких клеток его можно растянуть, чтобы содержимое не страдало."""
        if not self.own:
            return shelf.shapes(self.kind.sizes)
        ready, data = {shelf.cells(n) for n in shelf.SIZES}, self.one["data"]
        if data.get("part"):
            return ready
        if data["fit"].get("ad"):                      # страница сама раскладывается под любое окно
            return {(w, h) for w in range(shelf.LEAST[0], shelf.MOST[0] + 1) for h in range(shelf.LEAST[1], shelf.MOST[1] + 1)}
        wide, high = data["fit"]["w"], data["fit"]["h"]
        near = lambda w, h: .75 < w / h * high / max(1, wide) < 1.34
        return ready | {(w, h) for w in range(shelf.LEAST[0], shelf.MOST[0] + 1) for h in range(shelf.LEAST[1], shelf.MOST[1] + 1) if near(*shelf.points((w, h)))}

    def look(self):
        return Look(self.desk.state["look"], bool(self.kind and self.kind.hero), self.desk.state["style"], self.desk.tones())

    # --- размер и место ---
    def fit(self):
        """Поставить на своё место и разложить поля под размер."""
        self.setFixedSize(*shelf.points(shelf.shape(self.one)))
        self.move(self.desk.corner(self.one))
        self.dress()
        for rim in self.rims:
            rim.lay()
            rim.raise_()

    def inside(self):
        """Место раскладки: готовый виджет рисуется в своём обычном размере и увеличивается целиком."""
        if self.own:
            return self.one["s"], QRectF(self.rect())
        name, self.k = shelf.plan(self.kind.sizes, self.width(), self.height())
        return name, QRectF(0, 0, self.width() / self.k, self.height() / self.k)

    def dress(self):
        size, box = self.inside()
        if self.own:
            data = self.one["data"]
            from .web import place
            fit = place(data["fit"], self.preset() or (self.width(), self.height()), tuple(data["part"]) if data.get("part") else None)
            self.view.setGeometry(self.rect())
            if self.view.code == data["code"]:         # тот же виджет в другом размере: страница живёт дальше, счёт не сбивается
                self.view.move_to(fit)
            else:
                self.view.put(data["code"], fit)
        else:
            style = self.desk.state["style"]
            wanted = self.kind.fields(box, size, style)
            for name in [n for n in self.inputs if n not in [w[0] for w in wanted]]:
                self.inputs.pop(name).deleteLater()
            look = self.look()
            for name, place_, hint, many in wanted:
                item = self.inputs.get(name)
                if item is None:
                    data = self.one["data"]
                    item = self.inputs[name] = Pad(self, str(data.get("text", "")), data.get("rows")) if many else QLineEdit(self)
                    item.setAccessibleName(hint)
                    if many:
                        item.textChanged.connect(lambda item=item: item.busy or self.note(item))
                        item.cursorPositionChanged.connect(self.handles.update)
                    else:
                        item.returnPressed.connect(lambda name=name: self.enter(name))
                item.setPlaceholderText(hint)
                item.setGeometry(QRectF(place_.topLeft() * self.k, place_.size() * self.k).toRect())
                own = inks(style, self.kind.key)
                ink, mute = (own[0], QColor(own[1])) if own else (look.fg.name(), QColor(look.mu))
                palette = item.palette()
                palette.setColor(palette.ColorRole.PlaceholderText, mute)
                item.setPalette(palette)
                item.setStyleSheet(f"background: transparent; border: 0; color: {ink}; font-size: {round(14 * self.k)}px; font-weight: 600; padding: 0 {0 if many else round(12 * self.k)}px; selection-background-color: {T["ac"]};")
                if many:
                    vivid = look.vivid()
                    item.tint(self.k, ink, mute, *(("#B9501A", "#FFFFFF") if style == "scene" else (vivid.accent, vivid.on_accent)))
                item.show()
        if self.handles.isVisible():
            self.handles.place()
        self.update()

    def moveEvent(self, _):
        if getattr(self, "handles", None) and self.handles.isVisible():
            self.handles.place()
        if getattr(self, "shade", None):
            self.shade.follow()

    def resizeEvent(self, _):
        if getattr(self, "shade", None):
            self.shade.follow()

    def showEvent(self, _):
        self.shade.setWindowOpacity(self.windowOpacity())
        self.shade.follow()
        self.shade.show()

    def setWindowOpacity(self, value):      # тень появляется и тает вместе с виджетом
        super().setWindowOpacity(value)
        if getattr(self, "shade", None):
            self.shade.setWindowOpacity(value)

    def hideEvent(self, _):
        if getattr(self, "shade", None):
            self.shade.hide()
        if getattr(self, "handles", None):
            self.handles.on = False
            self.handles.hide()

    def keep(self, kept):
        """Виджет просит запомнить: переживёт перезапуск."""
        self.one["data"]["kept"] = kept
        self.desk.later.start()

    def note(self, pad):
        """Текст отдельно, приметы строк отдельно: прежние версии откроют заметку как простой текст."""
        data, words = self.one["data"], pad.toPlainText()[:LIMIT]
        data["text"], rows = words, pad.rows()[:words.count("\n") + 1]
        data.pop("rows", None)
        if any(rows):
            data["rows"] = rows
        self.desk.later.start()

    def enter(self, name):
        item = self.inputs[name]
        if self.kind.entered(name, item.text()):
            item.clear()
        self.desk.beat()
        self.update()

    # --- мышь ---
    def grab_it(self, at):
        self.held, self.moved = (at, self.pos()), False
        halt(self.anim)

    def spot_at(self, at):
        if self.kind is None:
            return ""
        return next((k for k, b in reversed(list(self.kind.spots.items())) if b.contains(at / self.k)), "")

    def enterEvent(self, _):
        self.handles.appear(True)
        if self.kind and not reduced_motion():
            self.alive.start()

    def live(self):
        """Под мышью рисунок оживает; без неё виджет стоит и ничего не тратит."""
        if not self.isVisible():
            return self.alive.stop()
        self.kind.phase += self.alive.interval() / 1000
        self.update()

    def rest(self):
        self.alive.stop()
        if self.kind and self.kind.phase:
            self.kind.phase = 0.0
            self.update()

    def leaveEvent(self, _):
        self.handles.later.start()
        if self.kind and self.kind.hot:
            self.kind.hot = ""
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.spot_at(event.position()):
            self.grab_it(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if self.held:
            shift = event.globalPosition().toPoint() - self.held[0]
            if self.moved or shift.manhattanLength() > 6:
                self.moved = True
                self.move(self.held[1] + shift)
                self.update()
                self.desk.carry(self)
            return
        hot = self.spot_at(event.position())
        if self.kind and hot != self.kind.hot:
            self.kind.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def mouseReleaseEvent(self, event):
        held, self.held = self.held, None
        if held:
            if self.moved:
                self.desk.settle(self)
            return
        key = self.spot_at(self.mapFromGlobal(event.globalPosition().toPoint()).toPointF()) if event.button() == Qt.LeftButton else ""
        if key == "send":
            self.enter(next(iter(self.inputs)))
        elif key:
            self.kind.act(key)
            self.desk.later.start()
            self.desk.beat()
            self.update()

    def glide(self, to):
        start = self.pos()
        halt(self.anim)
        self.anim = animate(self, 0.0, 1.0, 260, lambda v: (self.move(start + (to - start) * v), self.update()), QEasingCurve.OutCubic)

    def contextMenuEvent(self, event):
        rows = [(("✓ " if s == self.preset() else "") + "Размер " + shelf.NAMES[s], lambda s=s: self.desk.resize(self, s)) for s in self.sizes()] if len(self.sizes()) > 1 else []
        rows += [("Все виджеты", self.desk.open_tool), ("Убрать со стола", lambda: self.desk.remove(self))]
        menu(self, rows).popup(event.globalPos())

    # --- файлы ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and self.kind and self.kind.key == "drop":
            self.kind.over = True
            event.acceptProposedAction()
            self.update()

    def dragLeaveEvent(self, _):
        if self.kind:
            self.kind.over = False
        self.update()

    def dropEvent(self, event):
        self.kind.over = False
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths and self.kind.drop(paths):
            event.acceptProposedAction()
        self.update()

    def eventFilter(self, _, event):
        if event.type() == QEvent.Enter:
            self.handles.appear(True)
        return False

    # --- вид ---
    def beat(self, now):
        """Раз в секунду: перерисовываемся, только если что-то поменялось."""
        if self.pad() is not None:
            self.pad().turn_day()
        if self.kind is None or now - self.asked < self.kind.every - .1:
            return
        self.asked = now
        try:
            state = repr((self.kind.look_up(), self.kind.line("")))
        except Exception:
            return
        if state != self.last:
            self.last = state
            self.update()

    def paintEvent(self, _):
        p, look = painter(self), self.look()
        self.plate(p, QRectF(self.rect()), look, QPointF(self.pos()))
        if self.kind:
            size, box = self.inside()
            self.kind.spots = {}
            p.scale(self.k, self.k)
            self.kind.paint(p, box, size, look)

    def corner_of(self, box):
        """Скругление угла на экране. Готовый виджет увеличивается целиком, вместе с углами: подложка обязана
        круглиться так же, иначе из-под рисунка торчат тёмные уголки."""
        return ROUND if self.own else ROUND * shelf.plan(self.kind.sizes, box.width(), box.height())[1]

    def plate(self, p, box, look, at):
        """Подложка в box; at — где это место на экране: стекло показывает обои именно оттуда."""
        paper = spot = None
        if look.name == "glass":
            screen = self.screen()
            paper = self.desk.paper.under(screen)
            if paper is not None:
                at, k = at - QPointF(screen.geometry().topLeft()), paper.width() / max(1, screen.geometry().width())
                spot = QRectF(at.x() * k, at.y() * k, box.width() * k, box.height() * k)
        plate(p, box, look, paper, spot, self.corner_of(box), self.own or look.style == "scene")


class Desk(QObject):
    """Все виджеты сразу. Живёт, даже когда окно LOVI закрыто."""
    changed = Signal()

    def __init__(self, host, gently=False):
        super().__init__(host)
        self.host, self.state, self.tiles, self.paper, self.pet = host, shelf.load(), {}, PAPER, None
        self.coming = QTimer(self)          # при запуске программы: что ещё появится, по одному
        self.coming.timeout.connect(self.come)
        self.parts = getattr(host, "parts", None)       # без LOVI: что из стола человек оставил
        self.wanted = None                 # какой свой виджет просят изменить
        self.dust, self.leaving = None, []  # дымок убранного и кто ждёт, пока он растает
        self.field = None                  # сетка появляется с первым переносом
        self.pulling = self.effect = None  # что тянут за край: (виджет, края, где взялись, каким был); окно, которое это рисует
        self.finer()
        self.pulse = QTimer(self)
        self.pulse.setInterval(BEAT)
        self.pulse.timeout.connect(self.beat)
        self.asleep = set()                 # виджеты, убранные на время игры или фильма на весь экран
        self.gaming = QTimer(self)
        self.gaming.setInterval(2000)
        self.gaming.timeout.connect(self.give_way)
        self.gaming.start()
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(500)
        self.later.timeout.connect(lambda: shelf.save(self.state))
        app = QGuiApplication.instance()
        app.screenRemoved.connect(lambda _: QTimer.singleShot(600, self, self.gather))
        app.screenAdded.connect(lambda _: QTimer.singleShot(600, self, self.gather))
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.system_changed)
        if gently:
            self.come()
        else:
            self.show_all()
            if self.wants("pet"):
                self.pet_sync()
        self.ruler, self.queue = None, []
        QTimer.singleShot(6000, self, self.refit)

    def refit(self):
        """Свои виджеты прежних версий: примеряем заново, чтобы большие размеры не пустовали."""
        self.queue = [one for one in (*self.state["all"], *self.state["mine"]) if one.get("k", "html") == "html"
                      and isinstance((one.get("data") or one).get("fit"), dict) and (one.get("data") or one)["fit"].get("ad") and "zoom" not in (one.get("data") or one)["fit"]][:12]
        self.refit_next()

    def refit_next(self):
        if not self.queue:
            if self.ruler is not None:
                self.ruler.deleteLater()
                self.ruler = None
            return
        if self.ruler is None:
            from .web import Measure
            self.ruler = Measure(self)
            self.ruler.done.connect(self.refitted)
        one = self.queue[0]
        self.ruler.take((one.get("data") or one)["code"])

    def refitted(self, found):
        one = self.queue.pop(0)
        body = one.get("data") or one
        body["fit"] = found if found and found["ad"] else {**body["fit"], "zoom": {}}
        self.later.start()
        if one.get("id") in self.tiles:
            self.tiles[one["id"]].dress()
        self.refit_next()

    def system_changed(self, *_):
        if self.state["tone"] == "system":
            self.restyle()

    def give_way(self, busy=None):
        """На экране игра или фильм на весь экран: виджеты там не рисуются и свои страницы не крутят. Кончилось — возвращаются.
        busy — проверка экрана; по умолчанию спрашиваем систему."""
        if busy is None:
            from ..dock import win

            def busy(screen):
                area, k = screen.geometry(), screen.devicePixelRatio()
                return win.covered((round(area.left()), round(area.top()), round(area.width() * k), round(area.height() * k)))
        if not self.state["on"]:
            return self.asleep.clear()
        taken = {}
        for ident, tile in self.tiles.items():
            screen = tile.screen()
            if screen.name() not in taken:
                taken[screen.name()] = busy(screen)
            if taken[screen.name()] and tile.isVisible():
                self.asleep.add(ident)
                tile.alive.stop()
                tile.hide()
            elif not taken[screen.name()] and ident in self.asleep:
                self.asleep.discard(ident)
                tile.show()
                desktop_level(tile)
        self.asleep &= set(self.tiles)

    def wants(self, part):
        return self.parts is None or part in self.parts

    # --- персонаж ---
    def pet_sync(self):
        """Выпустить на стол или убрать."""
        from ..pet import faces
        faces.use(self.state["pet"]["face"])                  # лицо одно и на столе, и в карточках
        on = self.state["pet"]["on"] and self.wants("pet")
        if on and self.pet is None:
            from ..pet.roam import Roam
            self.pet = Roam(self)
            self.pet.show()
            desktop_level(self.pet)
        elif self.pet is not None:
            if self.state["pet"]["on"]:
                return self.pet.refresh()
            self.pet.farewell()
            self.pet = None

    def pet_set(self, **what):
        self.state["pet"].update(what)
        shelf.save(self.state)
        self.pet_sync()
        self.changed.emit()

    def pet_open(self, edit=""):
        hand = getattr(self.host, "hand_pet", None)
        if hand is not None:
            return hand(edit)
        self.open_tool()
        page = self.host.tools.page
        if page is not None and page.key == "widget":
            page.tabs.select("pet")
            page.turn("pet")
            if edit:
                page.room.change(edit)

    # --- экран и сетка ---
    def finer(self):
        """Сетка прежних версий была вдвое крупнее: переводим места, виджеты остаются там же, где стояли."""
        if self.state["cell"] == shelf.CELL:
            return
        self.state["cell"] = shelf.CELL
        for one in self.state["all"]:
            area = self.screen(one).availableGeometry()
            was, now = shelf.room(area.width(), area.height(), 170)[0], shelf.room(area.width(), area.height())[0]
            one["x"], one["y"] = one["x"] * 2 + now - was * 2, one["y"] * 2
        if self.state["all"]:
            shelf.save(self.state)

    def screen(self, one):
        return next((s for s in QGuiApplication.screens() if s.name() == one["screen"]), QGuiApplication.primaryScreen())

    def grid(self, screen):
        area = screen.availableGeometry()
        return shelf.room(area.width(), area.height())

    def origin(self, screen):
        """Сетка прижата к правому краю: слева обычно значки."""
        area, (nx, _) = screen.availableGeometry(), self.grid(screen)
        return QPoint(area.right() + 1 - shelf.EDGE - (nx * shelf.CELL - shelf.GAP), area.top() + shelf.EDGE)

    def corner(self, one):
        return self.origin(self.screen(one)) + QPoint(one["x"] * shelf.CELL, one["y"] * shelf.CELL)

    # --- показать и спрятать ---
    def missing(self):
        """Виджеты, которым пора быть на столе, но их там ещё нет."""
        if not self.state["on"] or not self.wants("widgets"):
            return []
        return [one for one in self.state["all"]
                if one["id"] not in self.tiles and (one["k"] in KINDS or one["k"] == "html" and one["data"].get("code") and one["data"].get("fit"))]

    def show_all(self):
        if not self.state["on"] or not self.wants("widgets"):
            return
        for one in self.missing():
            self.raise_tile(one)
        self.pulse.start() if self.tiles else self.pulse.stop()
        self.beat()

    def come(self):
        """Запуск без рывка: по одному виджету, персонаж — последним и чуть погодя."""
        left = self.missing()
        if left:
            self.raise_tile(left[0])
            self.pulse.start()
            self.beat()
        pet = self.state["pet"]["on"] and self.wants("pet") and self.pet is None
        if len(left) > 1:
            self.coming.start(STEP)
        elif left and pet:
            self.coming.start(PET)
        else:
            self.coming.stop()
            if pet:
                self.pet_sync()

    def raise_tile(self, one):
        tile = self.tiles[one["id"]] = Tile(self, one)
        tile.setWindowOpacity(0.0)
        tile.show()
        desktop_level(tile)
        animate(tile, 0.0, 1.0, 260, tile.setWindowOpacity, QEasingCurve.OutCubic)
        return tile

    def turn(self, on):
        self.state["on"] = on
        shelf.save(self.state)
        if on:
            self.show_all()
        else:
            for tile in self.tiles.values():
                tile.hide()
                tile.deleteLater()
            self.tiles = {}
            self.pulse.stop()
        self.changed.emit()

    def gather(self):
        """Мониторы поменялись: у каждого виджета снова есть своё место."""
        for one in self.state["all"]:
            screen = self.screen(one)
            grid = self.grid(screen)
            here = dict(one, screen=screen.name())
            if not shelf.free([o for o in self.state["all"] if o is not one], here, one["x"], one["y"], shelf.shape(one), grid):
                place = shelf.spot([o for o in self.state["all"] if o is not one], here, shelf.shape(one), grid, (one["x"], one["y"]))
                if place:
                    one.update(screen=screen.name(), x=place[0], y=place[1])
            if one["id"] in self.tiles:
                self.tiles[one["id"]].move(self.corner(one))

    def tones(self):
        """Краски виджетов: у них может быть своя тема, не та, что в программе."""
        mode = self.state["tone"]
        if mode == "lovi":
            return dict(T)
        dark = QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark if mode == "system" else mode == "dark"
        return {**THEMES["dark" if dark else "light"], **accent.palette((getattr(self.host, "settings", None) or {}).get("hue"), not dark)}

    def restyle(self, look=None, style=None, tone=None):
        if look or style or tone:
            self.state.update(look=look or self.state["look"], style=style or self.state["style"], tone=tone or self.state["tone"])
            shelf.save(self.state)
        for tile in self.tiles.values():
            tile.dress()
        self.changed.emit()

    # --- действия ---
    def add(self, kind, size, data=None):
        """Поставить виджет. Строка — почему не вышло."""
        one = shelf.new(kind, size, data)
        for screen in [QGuiApplication.primaryScreen(), *QGuiApplication.screens()]:
            one["screen"] = screen.name()
            place = shelf.spot(self.state["all"], one, size, self.grid(screen))
            if place:
                one.update(x=place[0], y=place[1])
                self.state["all"].append(one)
                shelf.save(self.state)
                if not self.state["on"]:
                    self.turn(True)
                else:
                    self.show_all()
                self.changed.emit()
                return ""
        return "На столе нет места. Убери что-нибудь или выбери размер поменьше"

    def remove(self, tile):
        """Убрать со стола. Уходят по одному: следующий ждёт, пока растает дымок прежнего."""
        one = tile.one
        if one not in self.state["all"]:            # уже убирают
            return
        self.gone = one
        if self.effect is not None:
            self.effect.finish()
        tile.handles.hide()
        self.state["all"].remove(one)               # записываем сразу: закрой LOVI посреди очереди — не вернётся
        shelf.save(self.state)
        self.leaving.append(tile)
        if self.dust is None:
            self.depart()
        else:
            tile.setEnabled(False)                  # бледнеет: щелчок принят, ждёт очереди
            tile.setWindowOpacity(.55)
        self.changed.emit()

    def depart(self):
        while self.leaving and self.dust is None:
            tile = self.leaving.pop(0)
            if self.tiles.get(tile.one["id"]) is not tile:
                continue                            # пока ждал, стол выключили
            del self.tiles[tile.one["id"]]
            tile.setEnabled(True)
            tile.setWindowOpacity(1.0)
            if self.melt(tile):
                tile.hide()
                tile.deleteLater()
            else:
                animate(tile, 1.0, 0.0, 180, tile.setWindowOpacity, QEasingCurve.InCubic, lambda t=tile: (t.hide(), t.deleteLater()))
        if not self.tiles:
            self.pulse.stop()

    def settled(self):
        self.dust = None
        self.depart()

    def melt(self, tile):
        """Виджет уходит дымком. False — не вышло снять или движения не просили: пусть просто погаснет."""
        from ..haze import Haze
        if not tile.isVisible():
            return False
        shot = tile.grab()
        if tile.view is not None:                      # страница рисует себя сама, в общий снимок попадает не всегда
            p = QPainter(shot)
            path = QPainterPath()
            path.addRoundedRect(QRectF(tile.view.geometry()), ROUND, ROUND)
            p.setRenderHint(QPainter.Antialiasing)
            p.setClipPath(path)
            p.drawPixmap(tile.view.geometry(), tile.view.grab())
            p.end()
        # через паузу: прежний дымок нельзя отпускать, пока он внутри своего же кадра
        self.dust = Haze.over(None, shot, tile.geometry(), lambda: QTimer.singleShot(0, self, self.settled))
        return self.dust is not None

    def back(self):
        """Вернуть последний убранный."""
        one, self.gone = getattr(self, "gone", None), None
        if one is None:
            return
        rest, grid = self.state["all"], self.grid(self.screen(one))
        if not shelf.free(rest, one, one["x"], one["y"], shelf.shape(one), grid):
            place = shelf.spot(rest, one, shelf.shape(one), grid, (one["x"], one["y"]))
            if not place:
                return
            one["x"], one["y"] = place
        rest.append(one)
        shelf.save(self.state)
        for tile in [t for t in self.leaving if t.one is one]:     # вернули раньше, чем он ушёл
            self.leaving.remove(tile)
            tile.setEnabled(True)
            tile.setWindowOpacity(1.0)
            tile.move(self.corner(one))
        self.show_all()
        self.changed.emit()

    # --- размер ---
    def place(self, tile, size):
        """Где встанет виджет такого размера: на своём месте, а если тесно — рядом. None — негде."""
        one, grid = tile.one, self.grid(self.screen(tile.one))
        if shelf.free(self.state["all"], one, one["x"], one["y"], size, grid):
            return one["x"], one["y"]
        x, y = one["x"], one["y"]
        (w, h), (a, b) = shelf.shape(one), shelf.cells(size)
        for near in ((x + w - a, y), (x, y + h - b), (x + w - a, y + h - b)):              # сначала растём в другую сторону от того же угла
            if shelf.free(self.state["all"], one, *near, size, grid):
                return near
        return shelf.spot(self.state["all"], one, size, grid, (x, y))

    def set_shape(self, tile, x, y, size):
        """Записать новое место и размер и поставить настоящее окно."""
        one, name = tile.one, shelf.preset(size)
        one["x"], one["y"] = x, y
        for key in ("w", "h"):
            one.pop(key, None)
        if name:
            one["s"] = name
        else:
            one["w"], one["h"] = shelf.cells(size)
            wide, high = shelf.points(size)
            if tile.own:
                from .web import klass
                one["s"] = klass(wide, high)
            else:
                one["s"] = shelf.plan(tile.kind.sizes, wide, high)[0]
        tile.fit()

    def resize(self, tile, size):
        """Готовый размер: виджет перетекает в него."""
        place = self.place(tile, size)
        if not place:
            return False
        show = self.film(tile)
        self.set_shape(tile, *place, size)
        if show is not None:
            show.aim(tile.geometry())
        shelf.save(self.state)
        self.changed.emit()
        return True

    def film(self, tile):
        """Окно, которое покажет изменение размера. None — движения не просили или виджета не видно."""
        if self.effect is not None:
            self.effect.finish()
        if reduced_motion() or not tile.isVisible():
            return None
        halt(tile.anim)
        tile.handles.appear(False)
        show = self.effect = Stretch(tile, lambda: setattr(self, "effect", None))
        show.start()
        desktop_level(show)
        return show

    def stretching(self, tile):
        return self.pulling is not None and self.pulling[0] is tile

    def pull(self, tile, edges, at):
        """Взялись за край."""
        halt(tile.anim)
        one = tile.one
        self.pulling = tile, edges, at, QRectF(tile.geometry()), (one["x"], one["y"], *shelf.shape(one)), tile.shapes()
        self.filmed = False

    def pulled(self, tile, at):
        """Край идёт за мышью, а сетка показывает, каким виджет останется."""
        if not self.stretching(tile):
            return
        _, edges, start, box, (x, y, w, h), able = self.pulling
        shift = at - start
        if not self.filmed:
            if shift.manhattanLength() < 5:
                return
            self.filmed, show = True, self.film(tile)
            if show is not None:
                show.held = edges
        area, least, most = QRectF(self.screen(tile.one).availableGeometry()), shelf.points(shelf.LEAST), shelf.points(shelf.MOST)

        def soft(v, low, high):
            """За пределом край идёт всё неохотнее."""
            over = v - high if v > high else v - low if v < low else 0.0
            return max(low, min(high, v)) + 26 * over / (abs(over) + 70)
        wide = soft(box.width() + (shift.x() if "r" in edges else -shift.x() if "l" in edges else 0), least[0], most[0])
        high = soft(box.height() + (shift.y() if "b" in edges else -shift.y() if "t" in edges else 0), least[1], most[1])
        a, b = (wide + shelf.GAP) / shelf.CELL, (high + shelf.GAP) / shelf.CELL
        grid = self.grid(self.screen(tile.one))
        side, tall = "l" in edges or "r" in edges, "t" in edges or "b" in edges

        def spot(size):
            return x + w - size[0] if "l" in edges else x, y + h - size[1] if "t" in edges else y
        fits = [s for s in able | {(w, h)} if shelf.free(self.state["all"], tile.one, *spot(s), s, grid)]
        size = min(fits, key=lambda s: ((s[0] - a) ** 2 * (1 if side else .12) + (s[1] - b) ** 2 * (1 if tall else .12), s != (w, h))) if fits else (w, h)
        left, top = spot(size)
        if (left, top, *size) != (tile.one["x"], tile.one["y"], *shelf.shape(tile.one)):
            self.set_shape(tile, left, top, size)
        goal = QRect(self.origin(self.screen(tile.one)) + QPoint(left, top) * shelf.CELL, tile.size())
        edge = [box.right() - wide if "l" in edges else box.left(), box.bottom() - high if "t" in edges else box.top(),
                box.left() + wide if "r" in edges else box.right(), box.top() + high if "b" in edges else box.bottom()]
        edge = [max(area.left(), edge[0]), max(area.top(), edge[1]), min(area.right(), edge[2]), min(area.bottom(), edge[3])]
        if self.effect is not None:
            self.effect.aim(goal, edge)
            self.lines(self.effect.screen_box(), goal)

    def let_go(self, tile):
        """Отпустили край: виджет мягко садится на сетку."""
        if not self.stretching(tile):
            return
        self.pulling = None
        if not self.filmed:
            return
        if self.effect is not None:
            self.effect.held = ""
        if self.field is not None:
            self.field.land()
        shelf.save(self.state)
        self.changed.emit()

    def lines(self, box, goal):
        """Сетка вокруг box и место goal, куда он встанет."""
        if self.field is None:
            from .field import Field
            self.field = Field()
        screen = QGuiApplication.screenAt(goal.center() if goal is not None else box.center()) or QGuiApplication.primaryScreen()
        if self.field.follow(screen.availableGeometry(), self.origin(screen), self.grid(screen), box, goal, self.roundness(goal if goal is not None else box), self.ink(screen, box)):
            desktop_level(self.field)              # сетка под всеми виджетами, даже под тем, что несут
            return True
        return False

    def roundness(self, box):
        """Скругление рамки на сетке: такое же, как у виджета, который сейчас тянут."""
        return self.pulling[0].corner_of(box) if self.pulling is not None else ROUND

    def aim(self, tile):
        """Куда виджет встанет, если отпустить его сейчас: (экран, клетка или None)."""
        one, centre = tile.one, tile.geometry().center()
        screen = QGuiApplication.screenAt(centre) or self.screen(one)
        origin = self.origin(screen)
        near = (tile.x() - origin.x()) / shelf.CELL, (tile.y() - origin.y()) / shelf.CELL
        rest = [o for o in self.state["all"] if o is not one]
        return screen, shelf.spot(rest, dict(one, screen=screen.name()), shelf.shape(one), self.grid(screen), near)

    def carry(self, tile):
        """Виджет несут: рядом с ним проступает сетка и видно, куда он встанет."""
        screen, place = self.aim(tile)
        goal = QRect(self.origin(screen) + QPoint(place[0], place[1]) * shelf.CELL, tile.size()) if place else None
        if self.lines(tile.geometry(), goal) and not WINDOWS:
            tile.raise_()

    def ink(self, screen, box):
        """Краска сетки: тёмная, если обои под виджетом светлые."""
        paper = self.paper.under(screen)
        if paper is None:
            return "#ffffff"
        k, at = paper.width() / max(1, screen.geometry().width()), box.center() - screen.geometry().topLeft()
        spot = QPoint(max(0, min(paper.width() - 1, int(at.x() * k))), max(0, min(paper.height() - 1, int(at.y() * k))))
        return "#1d1b18" if QColor(paper.pixel(spot)).lightness() > 158 else "#ffffff"

    def settle(self, tile):
        """Отпустили: виджет доезжает до ближайшей свободной клетки того экрана, над которым его отпустили."""
        one, (screen, place) = tile.one, self.aim(tile)
        if place:
            one.update(screen=screen.name(), x=place[0], y=place[1])
        if self.field is not None:
            self.field.land()
        tile.glide(self.corner(one))
        shelf.save(self.state)

    def beat(self):
        now = time.monotonic()
        for tile in list(self.tiles.values()):
            tile.beat(now)

    def edit(self, tile):
        """Открыть свой виджет в мастерской: поправленный встанет на то же место."""
        hand = getattr(self.host, "hand_widget", None)
        if hand is not None:
            return hand(tile.one["id"])
        self.wanted = tile.one
        self.open_tool()
        self.changed.emit()

    def rewrite(self, one, fresh):
        """Новый код на место старого."""
        one["data"].update({k: fresh[k] for k in ("name", "code", "fit", "part")})
        tile = self.tiles.get(one["id"])
        if tile is not None and (one["s"] == fresh["s"] or tile.preset() == "" or not self.resize(tile, fresh["s"])):
            tile.fit()
        shelf.save(self.state)
        self.changed.emit()

    def open_tool(self):
        self.host.wake()
        self.host.tools.open("widget")

    def shutdown(self):
        if self.later.isActive():
            shelf.save(self.state)
        self.pulse.stop()
        self.coming.stop()
        self.gaming.stop()
        if self.effect is not None:
            self.effect.finish()
        if self.pet is not None:
            self.pet.timer.stop()
            self.pet.close()
            self.pet = None
        if self.field is not None:
            self.field.leave()
            self.field.close()
            self.field = None
        for tile in self.tiles.values():
            tile.close()
        self.tiles = {}


def shared(host, gently=False):
    if getattr(host, "desk", None) is None:
        background.takeover(host)
        host.desk = Desk(host, gently)
    return host.desk


def wake(host, gently=False):
    """При запуске программы: поднимаем стол, только если на нём что-то стоит."""
    state = shelf.load()
    if state["on"] and state["all"] or state["pet"]["on"]:
        shared(host, gently)
