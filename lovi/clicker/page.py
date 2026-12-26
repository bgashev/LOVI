"""Clicker: слева шаги по порядку, справа настройки выбранного, внизу «Записать», «Действие» и «Запустить»."""
import copy
import uuid

from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from .. import haze, pace
from ..hotkey import art
from ..hotkey.board import blend
from ..hotkey.panel import LEFT, Flat, Keys, Panel, scroller
from ..omr.tempoask import Slide
from ..screenrec import system
from .. import voiceparts
from ..studio import TOP, FullPage, drop_menu, text
from ..toolparts import painter
from ..voiceparts import cool, header, place_header
from ..widgets import T, animate
from . import steps as made
from .overlay import Found, Picker, RecordPill, RunPill, holder
from .run import Runner
from .watch import Watcher

SIDE, INFO, HIGH, GAP = 22, 356, 66, 6
TILE = 84, 46                # картинка места в строке
PLACE = ("pic", "По картинке"), ("xy", "По точке")
MISS = ("wait", "Ждать"), ("skip", "Пропустить"), ("stop", "Стоп")
MARKS = {"pic": "image", "xy": "aim", "wait": "clock", "skip": "next", "stop": "stop", "down": "down", "up": "up"}
_shots = {}


def shot(step):
    """Картинка места как QImage; хранится готовой, пока инструмент открыт."""
    line = step.get("pic")
    if not line:
        return None
    if line not in _shots:
        if len(_shots) > 200:
            _shots.clear()
        import base64
        _shots[line] = QImage.fromData(base64.b64decode(line))
    return _shots[line]


_grounds = {}


def ground_of(image):
    """Цвет, который чаще всего встречается по краю картинки: им продолжается рамка вокруг."""
    key = image.cacheKey()
    if key not in _grounds:
        if len(_grounds) > 300:
            _grounds.clear()
        w, h = image.width(), image.height()
        edge = [image.pixel(x, y) for x in range(0, w, 3) for y in (0, h - 1)] + [image.pixel(x, y) for y in range(0, h, 3) for x in (0, w - 1)]
        _grounds[key] = QColor.fromRgb(max(set(edge), key=edge.count))
    return _grounds[key]


def put_shot(p, image, box, radius, grow=1.0):
    """Картинка целиком внутри рамки, края рамки подкрашены её же фоном."""
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    p.fillRect(box, ground_of(image))
    k = min(box.width() / image.width(), box.height() / image.height(), grow)
    w, h = image.width() * k, image.height() * k
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h), image)
    p.restore()
    return QRectF(box.center().x() - w / 2, box.center().y() - h / 2, w, h), k


class Row:
    """Строка списка: шаг, его номер и место внутри записи."""

    def __init__(self, step, n, inside=None):
        self.step, self.n, self.inside = step, n, inside
        self.key = step["id"]


class Steps(QWidget):
    chosen = Signal(int, object)
    removed = Signal(int, object)
    moved = Signal(int, int)
    folded = Signal(int)
    pulled = Signal(float)           # тащат строку: где её середина, чтобы список подъехал

    def __init__(self, parent):
        super().__init__(parent)
        self.rows, self.now, self.hot, self.cross, self.at = [], (None, None), None, False, {}
        self.running, self.drag, self.press, self.waits = None, None, None, False
        self.glow, self.passed = {}, set()   # {(строка, что): 0…1} — отклик на мышь и выбор; уже сделанные шаги
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Шаги")
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.beat)
        pace.tune(self.clock)

    def fill(self, chain):
        rows = []
        for n, step in enumerate(chain):
            rows.append(Row(step, n))
            if step["kind"] == "rec" and step["open"]:
                rows += [Row(one, n, k) for k, one in enumerate(step["steps"])]
        fresh = {row.key: k * (HIGH + GAP) for k, row in enumerate(rows)}
        for row in rows:                 # новая строка выезжает из-под той, в которой раскрылась
            if row.key not in self.at:
                self.at[row.key] = fresh.get(chain[row.n]["id"], 0) if row.inside is not None else fresh[row.key] + 14
        self.at = {k: v for k, v in self.at.items() if k in fresh}
        self.rows, self.goal = rows, fresh
        self.setFixedHeight(max(1, len(rows) * (HIGH + GAP) + 8))
        self.clock.start()
        self.update()

    def beat(self):
        still = True
        for key, goal in self.goal.items():
            if self.drag and key == self.drag[0]:
                continue
            gap = goal - self.at[key]
            if abs(gap) > .4:
                self.at[key] += gap * .24
                still = False
            else:
                self.at[key] = goal
        want = {}
        for row in self.rows:
            want[row.key, "hot"] = float(self.hot == row.key and not self.drag)
            want[row.key, "x"] = float(self.hot == row.key and self.cross)
            want[row.key, "on"] = float(self.now == (row.n, row.inside))
            want[row.key, "up"] = float(bool(self.drag) and self.drag[0] == row.key)
        self.glow = {k: v for k, v in self.glow.items() if k in want}
        for key, goal in want.items():
            value = self.glow.get(key, 0.0)
            if abs(goal - value) > .01:
                self.glow[key] = value + (goal - value) * .22
                still = False
            else:
                self.glow[key] = goal
        if still and self.running is None and not self.drag:
            self.clock.stop()
        self.update()

    def box(self, row):
        left = 8 + (26 if row.inside is not None else 0)
        return QRectF(left, 6 + self.at[row.key], self.width() - left - 8, HIGH)

    def hit(self, at):
        return next((row for row in reversed(self.rows) if self.box(row).contains(at)), None)

    @staticmethod
    def x_box(box):
        return QRectF(box.right() - 38, box.center().y() - 14, 28, 28)

    def mouseMoveEvent(self, event):
        at = event.position()
        if not event.buttons() & Qt.LeftButton and (self.press or self.drag):
            self.let_go()                    # кнопку отпустили мимо окна: строка не должна остаться висеть
        if self.press and event.buttons() & Qt.LeftButton and self.press[0].inside is None:
            row, y = self.press
            if self.drag or abs(at.y() - y) > 7:
                self.drag = (row.key, self.at[row.key]) if not self.drag else self.drag
                self.at[row.key] = max(-4.0, min(max(self.goal.values()) + 4.0, self.drag[1] + at.y() - y))
                self.pulled.emit(self.box(row).center().y())
                order = [r for r in self.rows if r.inside is None]
                k = min(range(len(order)), key=lambda n: abs(self.goal[order[n].key] - self.at[row.key]))
                if order[k].key != row.key:
                    self.moved.emit(row.n, order[k].n)
                    row.n = order[k].n
                self.clock.start()
            return
        row = self.hit(at)
        hot, cross = row and row.key, bool(row and self.x_box(self.box(row)).contains(at))
        if (hot, cross) != (self.hot, self.cross):
            self.hot, self.cross = hot, cross
            self.setCursor(Qt.PointingHandCursor if row else Qt.ArrowCursor)
            self.clock.start()

    def leaveEvent(self, _):
        self.hot, self.cross = None, False
        self.clock.start()

    def let_go(self):
        self.press = self.drag = None
        self.setCursor(Qt.ArrowCursor)
        self.clock.start()

    def hideEvent(self, event):
        self.let_go()
        super().hideEvent(event)

    def mousePressEvent(self, event):
        row = self.hit(event.position())
        self.press = (row, event.position().y()) if row and event.button() == Qt.LeftButton else None

    def mouseReleaseEvent(self, event):
        press, self.press = self.press, None
        if self.drag:
            return self.let_go()
        row = self.hit(event.position())
        if not press or row is None or row.key != press[0].key:
            return
        if self.x_box(self.box(row)).contains(event.position()):
            return self.removed.emit(row.n, row.inside)
        self.chosen.emit(row.n, row.inside)
        if row.step["kind"] == "rec" and row.step["steps"]:
            self.folded.emit(row.n)

    def keyPressEvent(self, event):
        spots = [(r.n, r.inside) for r in self.rows]
        k = spots.index(self.now) if self.now in spots else -1
        if event.key() in (Qt.Key_Down, Qt.Key_Up) and spots:
            k = max(0, min(len(spots) - 1, k + (1 if event.key() == Qt.Key_Down else -1)))
            self.chosen.emit(*spots[k])
        elif event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and k >= 0:
            self.removed.emit(*spots[k])
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = painter(self)
        for row in sorted(self.rows, key=lambda r: bool(self.drag and r.key == self.drag[0])):
            self.line(p, row, self.box(row))

    def line(self, p, row, box):
        step, live = row.step, self.running == (row.n, row.inside)
        glow = lambda what: self.glow.get((row.key, what), 0.0)
        hot, on, up = glow("hot"), max(glow("on"), float(live)), glow("up")
        p.setPen(Qt.NoPen)
        if up > .01:                         # поднятая строка отбрасывает мягкую тень и закрывает то, что под ней
            for grow in range(10, 0, -2):
                p.setBrush(QColor(0, 0, 0, int(13 * up)))
                p.drawRoundedRect(box.adjusted(-grow, 4 - grow, grow, 8 + grow), 18 + grow, 18 + grow)
        p.setBrush(blend(blend(T["card"], T["fg"], .045 * max(hot, on, up * 1.4)), T["ac"], .14 if live else 0))
        ring = QColor(T["ac"])
        ring.setAlphaF(.62 * on)
        p.setPen(QPen(ring, 1.5) if on > .01 else Qt.NoPen)
        p.drawRoundedRect(box, 18, 18)
        lead = QRectF(box.left() + 6, box.top(), 30, box.height())
        number = str(row.n + 1) if row.inside is None else str(row.inside + 1)
        if (row.n, row.inside) in self.passed:
            art.sign(p, "ok", QRectF(lead.center().x() - 8, lead.center().y() - 8, 16, 16), T["ac"], 2.2)
        else:
            grip = max(hot, up) if row.inside is None and self.running is None else 0.0
            p.setOpacity(1 - grip)
            text(p, lead, number, 12, T["mu"], 700)
            p.setOpacity(grip)               # под мышью вместо номера точки: строку можно тащить
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["mu"]))
            for k in range(6):
                p.drawEllipse(QPointF(lead.center().x() - 3 + k % 2 * 6, lead.center().y() - 6 + k // 2 * 6), 1.5, 1.5)
            p.setOpacity(1)
        tile = QRectF(box.left() + 42, box.center().y() - TILE[1] / 2, *TILE)
        image = shot(step)
        if image is not None and step["how"] == "pic":
            place, k = put_shot(p, image, tile, 12)
            if step["kind"] != "see":
                at = QPointF(place.left() + step["spot"][0] * k, place.top() + step["spot"][1] * k)
                p.setPen(QPen(QColor("#FFFFFF"), 1.6))
                p.setBrush(QColor(T["ac"]))
                p.drawEllipse(at, 3.6, 3.6)
            p.setPen(QPen(blend(T["card"], T["fg"], .1), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(tile.adjusted(.5, .5, -.5, -.5), 12, 12)
        else:
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(tile, 12, 12)
            art.sign(p, made.KINDS[step["kind"]][0], QRectF(tile.center().x() - 10, tile.center().y() - 10, 20, 20), "#FF4B3A" if step["kind"] == "rec" else T["fg"])
        lacks = made.ready(step)
        room = box.right() - tile.right() - 16 - 44
        text(p, QRectF(tile.right() + 16, box.center().y() - 21, room, 20), made.title(step), 14, T["fg"], 700, align=LEFT, elide=True)
        under = "жду, пока появится" if live and self.waits else lacks or made.under(step)
        text(p, QRectF(tile.right() + 16, box.center().y() + 1, room, 18), under, 12, T["ac"] if lacks or live else T["mu"], 500, align=LEFT, elide=True)
        if hot > .01 and self.running is None:
            spot, near = self.x_box(box), glow("x")
            p.setOpacity(hot)
            p.setPen(Qt.NoPen)
            p.setBrush(blend(T["card"], T["fg"], .045 + .08 * near))
            p.drawEllipse(spot)
            art.sign(p, "x", spot.adjusted(7, 7, -7, -7), blend(T["mu"], T["fg"], near))
            p.setOpacity(1)


class Look(QWidget):
    """«Так выглядит место»: крупно, с точкой нажатия."""

    def __init__(self, step, slot):
        super().__init__()
        self.step, self.slot = step, slot
        self.setFixedHeight(116)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Нажми, чтобы выбрать место заново")
        self.setAccessibleName("Так выглядит место")

    def mouseReleaseEvent(self, event):
        if self.rect().contains(event.position().toPoint()):
            self.slot()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect())
        image = shot(self.step)
        if image is None:
            p.setPen(QPen(QColor(T["ac"]), 1.6, Qt.DashLine))
            p.setBrush(cool())
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 16, 16)
            art.sign(p, "aim", QRectF(box.center().x() - 13, 26, 26, 26), T["ac"])
            text(p, QRectF(0, 60, box.width(), 22), "Показать место на экране", 13, T["fg"], 700)
            return
        place, k = put_shot(p, image, box, 16, 1.6)
        at = QPointF(place.left() + self.step["spot"][0] * k, place.top() + self.step["spot"][1] * k)
        if self.step["kind"] != "see":
            p.setPen(QPen(QColor("#FFFFFF"), 2.2))
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(at, 6, 6)


class Combo(Keys):
    """Поле сочетания, которое берёт и одиночные клавиши: Enter, Tab, стрелки, F5."""
    MORE = {Qt.Key_Return: "enter", Qt.Key_Enter: "enter", Qt.Key_Tab: "tab", Qt.Key_Backtab: "tab", Qt.Key_Backspace: "backspace", Qt.Key_Delete: "delete", Qt.Key_Left: "left",
            Qt.Key_Right: "right", Qt.Key_Up: "up", Qt.Key_Down: "down", Qt.Key_Home: "home", Qt.Key_End: "end", Qt.Key_PageUp: "pageup", Qt.Key_PageDown: "pagedown", Qt.Key_Insert: "insert"}

    def caps(self):
        return made.caps(self.combo) or None

    def key(self, event):
        if event.key() == Qt.Key_Escape:
            return self.listen(False)
        code = event.nativeVirtualKey()                 # буква по месту на клавиатуре, а не по раскладке
        key = code if system.WINDOWS and (65 <= code <= 90 or 48 <= code <= 57) else event.key()
        control, meta = (Qt.MetaModifier, Qt.ControlModifier) if system.MAC else (Qt.ControlModifier, Qt.MetaModifier)
        if system.MAC:
            control, meta = meta, control                # Command на Mac играет роль Ctrl
        main = self.MORE.get(key) or ("space" if key == Qt.Key_Space else f"f{key - Qt.Key_F1 + 1}" if Qt.Key_F1 <= key <= Qt.Key_F24
                                      else chr(key).lower() if Qt.Key_0 <= key <= Qt.Key_9 or Qt.Key_A <= key <= Qt.Key_Z else "")
        mods = [name for flag, name in ((control, "ctrl"), (Qt.AltModifier, "alt"), (Qt.ShiftModifier, "shift"), (meta, "win")) if event.modifiers() & flag]
        if not main:
            self.held = " + ".join(made.caps("+".join(mods)))
            return self.update()
        self.combo = "+".join([*mods, main])
        self.listen(False)
        self.caught.emit(self.combo)


class Side(Panel):
    """Настройки шага или всего списка."""
    pick = Signal(str)                   # at, to: показать место
    again = Signal()                     # записать заново
    listening = Signal(bool)

    def __init__(self, parent):
        super().__init__(None, parent)

    def show_step(self, one, step, n):
        self.one, self.what = one, n
        self.clear()
        if step is None:
            self.whole(one)
        else:
            self.label(f"Шаг {n + 1}")
            self.label(made.title(step), 18, T["fg"], True)
            self.column.addSpacing(4)
            getattr(self, "of_" + step["kind"], self.of_place)(step)
        self.column.addStretch()
        self.area.verticalScrollBar().setValue(0)

    def segments(self, options, value, slot):
        item = voiceparts.Marked([(key, word, MARKS[key]) for key, word in options], value, (INFO - 42) // len(options), 40)
        item.changed.connect(slot)
        return self.put(item, 6)

    def whole(self, one):
        self.label("Название")
        name = self.line(one["name"], lambda v: self.set(one, "name", v), "Без названия")
        name.setMaxLength(60)
        self.column.addSpacing(8)
        if one["steps"]:
            self.label("Нажми на шаг, чтобы настроить его. Шаги можно перетаскивать.")
        else:
            self.label("Как начать", 15, T["fg"], True)
            self.label("«Записать»: сделай всё один раз сам, а Clicker запомнит каждое нажатие и повторит.")
            self.label("«Действие»: собери по шагам, если нужно точнее.")
        self.column.addSpacing(8)
        self.put(Flat("Сделать копию", "copy", slot=lambda: self.act.emit("copy")))
        self.put(Flat("Удалить", "bin", slot=lambda: self.act.emit("drop")))

    # --- по видам ---
    def of_place(self, step):
        see = step["kind"] == "see"
        if not see:
            self.label("Как искать")
            self.segments(PLACE, step["how"], lambda key: self.turn(step, key))
        if step["how"] == "pic" or see:
            self.label("Так выглядит место")
            self.put(Look(step, lambda: self.pick.emit("at")))
            if step["pic"]:
                self.put(Flat("Другое место", "aim", slot=lambda: self.pick.emit("at")), 6)
            self.column.addSpacing(4)
            self.like = self.label(f"Сходство: {step['like']}%")
            slide = Slide(step["like"], 60, 100, "Сходство, процентов")
            slide.moved.connect(lambda v: (self.like.setText(f"Сходство: {v}%"), self.set(step, "like", v)))
            self.put(slide)
            self.label("Меньше: найдёт, даже если кнопка чуть изменилась. Больше: не спутает с похожей.")
            self.column.addSpacing(6)
            if see:
                self.label("Жду до 30 секунд, потом останавливаюсь.")
            else:
                self.label("Если не нашёл")
                self.segments(MISS, step["miss"], lambda key: self.set(step, "miss", key))
        else:
            self.label("Точка на экране")
            self.label(f"{step['at'][0]} × {step['at'][1]}" if step["at"] != [0, 0] else "не выбрана", 22, T["fg"], True)
            self.put(Flat("Показать точку", "aim", slot=lambda: self.pick.emit("point")), 4)
            self.label("Если окно сдвинуть, нажатие уйдёт мимо. По картинке надёжнее.")
        if step["kind"] == "drag":
            self.column.addSpacing(6)
            self.label("Куда тащить")
            far = step["to"][0] - step["at"][0], step["to"][1] - step["at"][1]
            if step["to"] != [0, 0]:
                self.label(f"{abs(far[0])} точек {'вправо' if far[0] >= 0 else 'влево'}, {abs(far[1])} {'вниз' if far[1] >= 0 else 'вверх'}", 13, T["fg"], True)
            self.put(Flat("Показать, куда", "drag", slot=lambda: self.pick.emit("to")))

    def turn(self, step, key):
        step["how"] = key
        self.edited.emit()

    def of_text(self, step):
        self.label("Что ввести")
        field = self.style(QPlainTextEdit(step["value"]), 170)
        field.setPlaceholderText("Текст появится там, где стоит курсор")
        field.textChanged.connect(lambda: self.set(step, "value", field.toPlainText()))
        self.put(field, 4)
        self.label("Перед этим шагом нажми на поле, куда писать. Пароли сюда лучше не класть: сценарий хранится как обычный текст.")

    def of_keys(self, step):
        self.label("Сочетание")
        keys = Combo(step["value"].splitlines()[-1] if step["value"] else "")
        keys.listening.connect(self.listening)
        keys.caught.connect(lambda combo: (self.set(step, "value", combo), self.edited.emit()))
        self.put(keys, 4)
        if "\n" in step["value"]:
            self.label("Подряд: " + made.under(step))
        self.label("Нажми на поле, потом само сочетание. Enter, Tab и стрелки тоже можно.")
        for row in (("enter", "tab", "esc"), ("down", "up", "delete")):
            from PySide6.QtWidgets import QHBoxLayout
            holder_, line = QWidget(), QHBoxLayout()
            line.setContentsMargins(0, 0, 0, 0)
            line.setSpacing(8)
            holder_.setLayout(line)
            for combo in row:
                line.addWidget(Flat({"enter": "Enter", "tab": "Tab", "esc": "Esc", "down": "Вниз", "up": "Вверх", "delete": "Delete"}[combo],
                                    slot=lambda combo=combo: (step.update(value=combo), self.edited.emit())))
            line.addStretch()
            self.put(holder_)

    def of_wait(self, step):
        self.label("Сколько ждать")
        big = self.label(made.seconds(step["seconds"]), 30, T["fg"], True)
        slide = Slide(round(step["seconds"] * 2), 1, 60, "Сколько ждать")
        slide.moved.connect(lambda v: (big.setText(made.seconds(v / 2)), self.set(step, "seconds", v / 2)))
        self.put(slide, 4)
        self.label("Если ждёшь, пока что-то откроется, лучше «Дождаться картинки»: не нужно угадывать время.")

    def of_wheel(self, step):
        self.label("Куда")
        self.segments((("down", "Вниз"), ("up", "Вверх")), "down" if step["lines"] < 0 else "up",
                      lambda key: (step.update(lines=abs(step["lines"]) * (-1 if key == "down" else 1)), self.edited.emit()))
        self.label("Сколько")
        big = self.label(made.under(step), 22, T["fg"], True)
        slide = Slide(min(40, abs(step["lines"])), 1, 40, "Сколько строк")

        def turn(value):
            step["lines"] = value * (-1 if step["lines"] < 0 else 1)
            big.setText(made.under(step))
            self.later.start()
        slide.moved.connect(turn)
        self.put(slide, 4)
        self.label("Прокрутится то окно, над которым стоит мышь.")

    def of_rec(self, step):
        self.label("Сделай всё сам один раз: нажатия, текст, прокрутку. У каждого нажатия запомню картинку места.")
        self.put(Flat("Записать заново" if step["steps"] else "Записать", "rec", not step["steps"], self.again.emit), 4)
        if step["steps"]:
            self.label("Нажми на запись в списке, чтобы раскрыть её. Внутри каждое действие можно поправить или убрать.")
            self.put(Flat("Разложить на шаги", "grid", slot=lambda: self.act.emit("spread")))


class Foot(QWidget):
    """Нижняя строка: «Записать | Действие», повторы и «Запустить»."""
    act = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.times, self.hot, self.full, self.on = 1, "", False, False
        self.setMouseTracking(True)
        self.setFixedHeight(50)

    def cells(self):
        w = self.width()
        right = w - 158
        return {"rec": QRectF(0, 3, 128, 44), "add": QRectF(128, 3, 126, 44),
                "less": QRectF(right - 166, 3, 44, 44), "times": QRectF(right - 122, 3, 70, 44), "more": QRectF(right - 52, 3, 44, 44), "run": QRectF(right + 8, 3, 150, 44)}

    def mouseMoveEvent(self, event):
        hot = next((k for k, b in self.cells().items() if b.contains(event.position())), "")
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot and (hot != "run" or self.full) else Qt.ArrowCursor)
            self.setToolTip({"times": "Сколько раз повторить. Нажми, чтобы повторять без остановки"}.get(hot, ""))
            self.update()

    def leaveEvent(self, _):
        self.hot = ""
        self.update()

    def mousePressEvent(self, event):
        for key, box in self.cells().items():
            if box.contains(event.position()) and event.button() == Qt.LeftButton:
                return self.act.emit(key)

    def wheelEvent(self, event):
        if self.hot in ("less", "times", "more"):
            self.act.emit("more" if event.angleDelta().y() > 0 else "less")
            event.accept()

    def paintEvent(self, _):
        p, c = painter(self), self.cells()
        for a, b in (("rec", "add"), ("less", "more")):
            whole = c[a].united(c[b])
            p.setPen(QPen(QColor(T["line"]), 1.2))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(whole, 22, 22)
            for key in ("rec", "add", "less", "times", "more"):
                if key == self.hot and whole.contains(c[key].center()):
                    p.setPen(Qt.NoPen)
                    p.setBrush(blend(T["card"], T["fg"], .07))
                    p.drawRoundedRect(c[key].adjusted(4, 4, -4, -4), 18, 18)
        p.setPen(QPen(QColor(T["line"]), 1.2))
        p.drawLine(QPointF(128, 15), QPointF(128, 35))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FF4B3A"))
        p.drawEllipse(QPointF(24, 25), 5.5, 5.5)
        text(p, QRectF(38, 3, 88, 44), "Записать", 13, T["fg"], 700, align=LEFT)
        art.sign(p, "plus", QRectF(142, 16, 18, 18), T["fg"])
        text(p, QRectF(166, 3, 86, 44), "Действие", 13, T["fg"], 700, align=LEFT)
        text(p, c["less"], "−", 17, T["fg"], 700)
        text(p, c["more"], "+", 17, T["fg"], 700)
        if self.times:
            art.sign(p, "again", QRectF(c["times"].left() + (6 if self.times < 100 else 0), 17, 16, 16), T["mu"])
            text(p, c["times"].adjusted(20, 0, 0, 0), str(self.times), 14, T["fg"], 800)
        else:
            text(p, c["times"], "∞", 20, T["fg"], 700)
        box = c["run"]
        p.setOpacity(1.0 if self.full else .4)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["ac"], T["fg"], .12 if self.hot == "run" and self.full else 0))
        p.drawRoundedRect(box, 22, 22)
        art.sign(p, "stop" if self.on else "play", QRectF(box.left() + 20, 16, 18, 18), "#FFFFFF")
        text(p, QRectF(box.left() + 44, 3, 100, 44), "Остановить" if self.on else "Запустить", 13.5, "#FFFFFF", 700, align=LEFT)


class Menu(QWidget):
    """«Действие»: карточка с видами шагов, вырастает из кнопки."""
    chosen = Signal(str)
    ORDER = ("click", "double", "right", "drag", "wheel", "text", "keys", "see", "wait", "rec")
    WIDE, CELL = 500, 62

    def __init__(self, page):
        super().__init__(page)
        self.t, self.hot = 0.0, None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    def open(self, low):
        self.setGeometry(self.parentWidget().rect())
        self.high = 5 * self.CELL + 24
        self.card = QRectF(SIDE, low - self.high - 8, self.WIDE, self.high)
        self.show()
        self.raise_()
        self.setFocus()
        animate(self, 0.0, 1.0, 260, self.rise, QEasingCurve.OutCubic)

    def rise(self, value):
        self.t = value
        self.update()

    def cell(self, n):
        w = (self.WIDE - 24) / 2
        return QRectF(self.card.left() + 12 + n % 2 * w, self.card.top() + 12 + n // 2 * self.CELL, w, self.CELL)

    def mouseMoveEvent(self, event):
        self.hot = next((n for n in range(len(self.ORDER)) if self.cell(n).contains(event.position())), None)
        self.setCursor(Qt.PointingHandCursor if self.hot is not None else Qt.ArrowCursor)
        self.update()

    def mousePressEvent(self, event):
        n = next((n for n in range(len(self.ORDER)) if self.cell(n).contains(event.position())), None)
        if n is None and self.card.contains(event.position()):
            return
        self.hide()
        if n is not None:
            self.chosen.emit(self.ORDER[n])

    def keyPressEvent(self, event):
        k = event.key()
        if k == Qt.Key_Escape:
            return self.hide()
        if k in (Qt.Key_Return, Qt.Key_Enter) and self.hot is not None:
            self.hide()
            return self.chosen.emit(self.ORDER[self.hot])
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -2, Qt.Key_Down: 2}.get(k)
        if step:
            self.hot = 0 if self.hot is None else (self.hot + step) % len(self.ORDER)
            self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.t)
        p.translate(0, 14 * (1 - self.t))
        p.setPen(Qt.NoPen)
        for grow, alpha in ((n, 1 + (16 - n) // 5) for n in range(16, 0, -1)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(self.card.adjusted(-grow, -grow + 6, grow, grow + 6), 26 + grow, 26 + grow)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(self.card, 26, 26)
        for n, kind in enumerate(self.ORDER):
            box, (icon, name, note) = self.cell(n), made.KINDS[kind]
            if n == self.hot:
                p.setPen(Qt.NoPen)
                p.setBrush(blend(T["card"], T["fg"], .06))
                p.drawRoundedRect(box.adjusted(2, 2, -2, -2), 16, 16)
            tile = QRectF(box.left() + 12, box.center().y() - 19, 38, 38)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(tile, 12, 12)
            art.sign(p, icon, tile.adjusted(9, 9, -9, -9), "#FF4B3A" if kind == "rec" else T["fg"])
            text(p, QRectF(tile.right() + 12, box.top() + 11, box.right() - tile.right() - 18, 20), name, 13.5, T["fg"], 700, align=LEFT, elide=True)
            text(p, QRectF(tile.right() + 12, box.top() + 31, box.right() - tile.right() - 18, 18), note, 11.5, T["mu"], 500, align=LEFT, elide=True)


class ClickerPage(FullPage):
    key, title, empty = "clicker", "Clicker", ""
    want, least = (1120, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.all = made.load() or [self.blank()]
        self.one = self.all[0]
        self.now, self.note, self.picker, self.pill, self.into, self.gone = (None, None), "", None, None, None, []
        self.list = Steps(self)
        self.area = scroller(self.list, self)
        self.side = Side(self)
        self.foot = Foot(self)
        self.names = Flat(" ", "more", high=40)
        self.names.setParent(self)
        self.names.clicked.connect(lambda _=False: self.open_names())
        self.back = Flat("Вернуть", "undo", slot=self.restore, high=40)
        self.back.setParent(self)
        self.back.hide()
        self.kinds = Menu(self)
        self.runner = Runner(self)
        self.watcher = Watcher(self, lambda x, y: bool(self.pill and self.pill.holds(x, y)))
        self.halo = None
        self.list.chosen.connect(self.choose)
        self.list.removed.connect(self.remove)
        self.list.moved.connect(self.shift)
        self.list.folded.connect(self.fold)
        self.list.pulled.connect(lambda y: self.area.ensureVisible(10, int(y), 0, HIGH))
        self.side.edited.connect(self.keep)
        self.side.pick.connect(self.place)
        self.side.again.connect(self.record_again)
        self.side.act.connect(self.whole)
        self.foot.act.connect(self.press)
        self.kinds.chosen.connect(self.append)
        self.runner.stepped.connect(self.stepped)
        self.runner.waiting.connect(self.waiting)
        self.runner.found.connect(self.found)
        self.runner.ended.connect(self.ended)
        self.watcher.counted.connect(lambda n, line: self.pill and self.pill.say(self.pill.line, f"Шагов: {n}. {line}"))
        self.watcher.ended.connect(self.recorded)
        self.sync()

    @staticmethod
    def blank():
        return {"id": uuid.uuid4().hex[:10], "name": "Мой сценарий", "times": 1, "steps": []}

    # --- разметка ---
    def arrange(self):
        if not hasattr(self, "watcher"):
            return
        place_header(self, TOP, SIDE)
        w, h = self.width(), self.height()
        top, low = TOP + 58, h - 78
        self.frame = QRectF(SIDE, top, w - 2 * SIDE - INFO - 14, low - top)
        self.area.setGeometry(self.frame.toRect().adjusted(6, 8, -6, -8))
        self.side.setGeometry(w - SIDE - INFO, top, INFO, low - top)
        self.foot.setGeometry(SIDE, low + 14, w - 2 * SIDE, 50)
        self.names.move(w - SIDE - self.names.width(), TOP)
        self.back.move(self.names.x() - self.back.width() - 8, TOP)
        if self.kinds.isVisible():
            self.kinds.setGeometry(self.rect())
            self.kinds.card.moveBottom(low + 6)

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, max(160, self.names.x() - SIDE - 70 - (self.back.width() if not self.back.isHidden() else 0)))
        if not hasattr(self, "frame"):
            return
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(self.frame, 26, 26)
        if not self.one["steps"]:
            voiceparts.nothing(p, self.frame, "art:aim", "Покажи один раз, дальше он сам", "Нажми «Записать» и сделай всё как обычно")

    def status(self):
        if self.note:
            return self.note
        n = len(self.one["steps"])
        return f"Шагов: {n}. Остановить можно Esc или рывком мыши в угол" if n else "Нажимает, печатает и ждёт вместо тебя"

    def retheme(self):
        super().retheme()
        self.show_side()
        self.list.update()

    # --- данные ---
    def step(self, at=None):
        n, inside = self.now if at is None else at
        if n is None or n >= len(self.one["steps"]):
            return None
        step = self.one["steps"][n]
        return step if inside is None else step["steps"][inside] if inside < len(step["steps"]) else None

    def sync(self):
        self.list.now = self.now
        self.list.fill(self.one["steps"])
        self.foot.times, self.foot.full, self.foot.on = self.one["times"], bool(self.one["steps"]), self.runner.on
        self.foot.update()
        name = self.one["name"] or "Без названия"
        wide = self.names.fontMetrics()
        fresh = Flat(wide.elidedText(name, Qt.ElideRight, 200), "more", high=40)
        self.names.setText(fresh.text())
        self.names.setFixedWidth(fresh.width())
        fresh.deleteLater()
        self.show_side()
        self.arrange()
        self.update()

    def show_side(self):
        step = self.step()
        self.side.show_step(self.one, step, self.now[0] if self.now[1] is None or step is None else self.now[1])

    def keep(self):
        """Что-то поменяли: сохранить. Поле, в котором печатают, не пересобираем."""
        made.save(self.all)
        typing = self.focusWidget()
        if typing is not None and self.side.isAncestorOf(typing) and (type(typing) is QPlainTextEdit or typing.metaObject().className() == "QLineEdit" or isinstance(typing, Slide)):
            self.list.fill(self.one["steps"])
            self.names.setText(self.names.fontMetrics().elidedText(self.one["name"] or "Без названия", Qt.ElideRight, 200))
            return self.update()
        self.sync()

    def choose(self, n, inside=None):
        self.now, self.note = (n, inside), ""
        self.sync()
        row = next((r for r in self.list.rows if (r.n, r.inside) == self.now), None)
        if row:
            y = self.list.goal[row.key]
            self.area.ensureVisible(10, int(y + HIGH / 2), 0, HIGH)

    def remove(self, n, inside=None):
        row = next((r for r in self.list.rows if (r.n, r.inside) == (n, inside)), None)
        if row is not None:                          # строки смыкаются сами, поэтому только дымок
            haze.puff(self.list, self.list.box(row), quick=True)
        held = self.one["steps"] if inside is None else self.one["steps"][n]["steps"]
        k = n if inside is None else inside
        self.gone.append((self.one["id"], n, inside, held.pop(k)))
        self.now = (None, None)
        self.back.show()
        self.keep()

    def restore(self):
        if self.gone:
            name, n, inside, step = self.gone.pop()
            one = next((o for o in self.all if o["id"] == name), None)
            if one is not None:
                self.one = one
                if inside is None:
                    one["steps"].insert(n, step)
                    self.now = (n, None)
                elif n < len(one["steps"]) and one["steps"][n]["kind"] == "rec":
                    one["steps"][n]["steps"].insert(inside, step)
        self.back.setVisible(bool(self.gone))
        self.keep()

    def shift(self, was, to):
        chain = self.one["steps"]
        chain.insert(to, chain.pop(was))
        self.now = (to, None)
        self.list.now = self.now
        self.list.fill(chain)
        self.side.later.start()

    def fold(self, n):
        self.one["steps"][n]["open"] = not self.one["steps"][n]["open"]
        self.keep()

    def append(self, kind):
        n = self.now[0]
        at = len(self.one["steps"]) if n is None else n + 1
        self.one["steps"].insert(at, made.new(kind))
        self.now = (at, None)
        self.gone, self.note = [g for g in self.gone if g[0] != self.one["id"]], ""
        self.back.setVisible(bool(self.gone))
        self.keep()
        if kind in made.PLACED:
            self.place("at")
        elif kind == "rec":
            self.record_again()

    # --- сценарии ---
    def open_names(self):
        rows = [(one["name"] or "Без названия", lambda one=one: self.open_one(one)) for one in self.all]
        self.drop = drop_menu(self.names, [*rows, ("+ Новый сценарий", self.fresh), ("Название, копия, удалить", lambda: self.choose(None))])

    def open_one(self, one):
        self.one, self.now, self.note = one, (None, None), ""
        self.all.remove(one)
        self.all.insert(0, one)
        self.list.at = {}
        self.keep()

    def fresh(self):
        one = self.blank()
        self.all.insert(0, one)
        self.open_one(one)

    def whole(self, what):
        if what == "spread":
            n = self.now[0]
            step = self.one["steps"][n]
            self.one["steps"][n:n + 1] = step["steps"]
            self.now = (n, None)
        elif what == "copy":
            twin = copy.deepcopy(self.one)
            twin.update(id=uuid.uuid4().hex[:10], name=self.one["name"][:52] + " копия")
            for step in twin["steps"]:
                step["id"] = uuid.uuid4().hex[:10]
                for one in step.get("steps", []):
                    one["id"] = uuid.uuid4().hex[:10]
            self.all.insert(0, twin)
            return self.open_one(twin)
        elif what == "drop":
            haze.puff(self.area, quick=True)
            self.all.remove(self.one)
            self.all = self.all or [self.blank()]
            self.gone = [g for g in self.gone if g[0] != self.one["id"]]
            self.back.setVisible(bool(self.gone))
            return self.open_one(self.all[0])
        self.keep()

    # --- низ ---
    def press(self, what):
        one = self.one
        if what == "add":
            self.kinds.open(self.foot.y() + 0)
        elif what == "rec":
            self.into = None
            self.record()
        elif what == "run":
            self.runner.stop() if self.runner.on else self.go()
        else:
            one["times"] = (0 if one["times"] else 1) if what == "times" else max(1, min(9999, one["times"] + (1 if what == "more" else -1)))
            self.foot.times = one["times"]
            self.foot.update()
            self.side.later.start()

    # --- место на экране ---
    def allowed(self, screen=True):
        """Mac: без разрешений система не даст ни смотреть, ни нажимать. Говорим прямо, какого не хватает."""
        if screen and system.MAC and not system.screen_allowed(ask=True):
            self.note = "Разреши LOVI «Запись экрана» в настройках Mac и открой программу заново"
        elif not self.runner.hands.allowed():
            self.runner.hands.ask()
            self.note = "Разреши LOVI «Универсальный доступ» в настройках Mac"
        else:
            return True
        self.update()
        return False

    def aside(self, then):
        """Убрать своё окно с дороги и дать экрану перерисоваться."""
        self.box.host.showMinimized()
        QTimer.singleShot(450, self, then)

    def home(self):
        host = self.box.host
        if host.isMinimized():          # развёрнутое окно возвращается развёрнутым
            host.setWindowState(host.windowState() & ~Qt.WindowMinimized)
            host.show()
        host.raise_()
        host.activateWindow()

    def place(self, what):
        step = self.step()
        if step is None or self.picker or not self.allowed():
            return
        point = what in ("to", "point")

        def show():
            self.picker = Picker(point, {"to": "Куда тащить? Щёлкни", "point": "Щёлкни по точке"}.get(what, "Что ждать? Обведи" if step["kind"] == "see" else ""), self)
            self.picker.picked.connect(lambda found: self.placed(step, what, found))
            self.picker.open()
        self.aside(show)

    def placed(self, step, what, found):
        self.picker = None
        self.home()
        if found is None:
            return
        if what == "to":
            step["to"] = found["at"]
        else:
            if step["kind"] == "drag" and step["to"] != [0, 0]:       # начало переехало, а длина пути прежняя
                step["to"] = [step["to"][k] + found["at"][k] - step["at"][k] for k in (0, 1)]
            step["at"] = found["at"]
        if "image" in found:
            from .watch import words_on
            step.update(pic=made.pack(found["image"]), spot=found["spot"], name=words_on(found["image"]))
        self.keep()
        if step["kind"] == "drag" and step["to"] == [0, 0]:
            self.place("to")

    # --- запись ---
    def record_again(self):
        self.into = self.step()
        self.record()

    def record(self):
        if self.watcher.on or self.runner.on or not self.allowed():
            return
        self.aside(self.record_now)

    def record_now(self):
        self.pill = RecordPill()
        self.pill.act.connect(self.record_act)
        self.pill.open()
        self.cancelled = False
        if not self.watcher.start():
            self.cancelled = True
            self.watcher.stop()
            self.note = "Система не дала слушать мышь и клавиши"

    def record_act(self, what):
        if what == "pause":
            self.watcher.paused = not self.watcher.paused
            return self.pill.pause(self.watcher.paused)
        self.cancelled = what == "no"
        self.watcher.stop()

    def recorded(self, chain):
        if self.pill:
            self.pill.close()
            self.pill.deleteLater()
            self.pill = None
        self.home()
        if not self.cancelled and chain:
            if self.into is not None:
                self.into["steps"] = chain
                self.into["open"] = False
            else:
                fresh = not self.one["steps"]
                at = len(self.one["steps"]) if self.now[0] is None else self.now[0] + 1
                self.one["steps"][at:at] = chain if fresh else [made.new("rec", steps=chain)]
                self.now = (at, None)
            self.note = f"Записал: {made.many(len(chain), 'действие', 'действия', 'действий')}. Проверь и нажми «Запустить»"
        elif not self.cancelled:
            self.note = "Ничего не записалось"
        self.into = None
        self.keep()

    # --- исполнение ---
    def go(self):
        for n, inside, step in made.flat(self.one["steps"]):
            lacks = made.ready(step)
            if lacks:
                self.choose(n, inside)
                self.note = f"Шаг {n + 1}: {lacks}"
                return self.update()
        for n, step in enumerate(self.one["steps"]):
            if step["kind"] == "rec" and not step["steps"]:
                self.choose(n)
                self.note = f"Шаг {n + 1}: запись пустая"
                return self.update()
        if not self.allowed():
            return
        made.save(self.all)
        chain, times = copy.deepcopy(self.one["steps"]), self.one["times"]

        def begin():
            self.pill, self.halo = RunPill(), self.halo or Found()
            self.pill.act.connect(lambda _: self.runner.stop())
            self.pill.say("Начинаю", "Остановить: Esc или мышь в угол")
            self.pill.open()
            self.runner.start(chain, times)
        self.aside(begin)

    def stepped(self, n, inside, round_):
        step, was = self.step((n, inside)), self.list.running
        if was is None or was[0] > n or was == (n, inside):       # новый круг: отметки сначала
            self.list.passed = set()
        elif was is not None:
            self.list.passed.add(was)
        self.list.running, self.list.waits = (n, inside), False
        self.list.clock.start()
        if self.pill and step:
            times = self.one["times"]
            self.pill.waits = False
            self.pill.say(f"{n + 1}. {made.title(step)}", (f"Круг {round_} из {times}. " if times > 1 else f"Круг {round_}. " if times == 0 else "") + "Остановить: Esc или мышь в угол")

    def waiting(self, on):
        self.list.waits = on
        if self.pill:
            self.pill.waits = on
            if on:
                self.pill.say(self.pill.line, "Пока не вижу, жду, когда появится")

    def found(self, box):
        if self.pill:
            place = self.halo.flash(box)
            self.pill.covers(place)

    def ended(self, line, good):
        stuck, self.list.running, self.list.passed = self.list.running, None, set()
        if not good and stuck and not line.startswith("Остановлено"):
            self.now = stuck                 # споткнулся: сразу показываем, на каком шаге
        if self.pill:
            self.pill.close()
            self.pill.deleteLater()
            self.pill = None
        if self.halo:
            self.halo.hide()
        self.home()
        self.note = line
        self.sync()

    # --- общее у инструментов ---
    def refresh(self):
        super().refresh()
        self.sync()

    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return self.runner.on or self.watcher.on

    def shutdown(self):
        self.runner.stop()
        self.cancelled = True
        self.watcher.stop()
        if self.picker:
            self.picker.finish(None)
        for item in (self.pill, self.halo):
            if item:
                item.close()
