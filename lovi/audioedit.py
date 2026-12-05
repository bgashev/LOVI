"""«Обрезать звук»: пульт с большой волной, плавными краями и простой обработкой."""
import os
import tempfile
import threading
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QLineEdit, QWidget

from . import toolwork
from .analysis.icons import IconButton, draw
from .analysis.scoreview import split_name
from .compressor import Player
from .editor.controls import Ticks
from .parts import ActButton, font
from .studio import face
from .toolbox import SIDE, TOP, Page
from .toolparts import beta, heading, painter, read_stamp, stamp
from .widgets import T, Segmented

TINT, GREY, TOO_LOUD = "#FFE6DF", "#CFC8BC", "#C93A1B"
GAP, PAD = 8, 14
RULER = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800)


def icon_of(kind, color="fg"):
    pix = QPixmap(36, 36)
    pix.fill(Qt.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    draw(p, kind, QRectF(0, 0, 18, 18), T[color])
    p.end()
    return QIcon(pix)


def iconize(segmented, kinds):
    for item, kind in zip(segmented.buttons, kinds):
        item.setIcon(icon_of(kind))
        item.setIconSize(QSize(16, 16))
        item.setText(" " + item.text().strip())


def number(value, digits=1):
    return f"{value:.{digits}f}".replace(".", ",")


class Chip(IconButton):
    """Кнопка-переключатель пульта: включённая — тёмная."""

    def paintEvent(self, event):
        if not self.on:
            return super().paintEvent(event)
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        left = 15 if self.text() and not self.compact else (self.width() - 18) / 2
        draw(p, self.icon_name, QRectF(left, (self.height() - 18) / 2, 18, 18), T["bg"])
        if self.text() and not self.compact:
            p.setPen(QColor(T["bg"]))
            p.setFont(face(13, 700))
            p.drawText(QRectF(40, 0, self.width() - 44, self.height()),
                       Qt.AlignLeft | Qt.AlignVCenter, self.text())


class SaveButton(ActButton):
    """Главная кнопка со значком сохранения перед подписью."""

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.mode != "ready":
            return
        p = painter(self)
        p.setFont(font(16))
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
        x = max((self.width() - wide) / 2 - 32, 12)
        draw(p, "export", QRectF(x, (self.height() - 20) / 2, 20, 20),
             T["on" if self.isEnabled() else "mu"])


class Wave(QWidget):
    """Большая волна: выделение, ручки с временем, плавные края и то, что получится."""
    changed = Signal()
    settled = Signal()  # отпустили: можно запоминать для отмены

    def __init__(self, parent):
        super().__init__(parent)
        self.length, self.a, self.b = 1.0, 0.0, 1.0
        self.peaks, self.edit, self.head = [], dict(toolwork.EDIT, a=0.0, b=1.0), None
        self.held, self.offset, self.locked = None, 0.0, False
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Волна: стрелки двигают конец, с Shift начало")

    def track(self):
        return QRectF(2, 0, max(self.width() - 4, 1), max(self.height() - 18, 1))

    def x(self, value):
        area = self.track()
        return area.left() + area.width() * value / self.length

    def value(self, x):
        area = self.track()
        return min(max((x - area.left()) / area.width() * self.length, 0.0), self.length)

    def set_end(self, end, value):
        least = min(.2, self.length)
        if end == "a":
            self.a = min(max(value, 0.0), self.b - least)
        else:
            self.b = max(min(value, self.length), self.a + least)
        self.changed.emit()
        self.update()

    def slide(self, start):
        span = self.b - self.a
        self.a = min(max(start, 0.0), self.length - span)
        self.b = self.a + span
        self.changed.emit()
        self.update()

    def mousePressEvent(self, event):
        if self.locked or event.button() != Qt.LeftButton:
            return
        x = event.position().x()
        left, right = self.x(self.a), self.x(self.b)
        if left + 12 < x < right - 12 and self.b - self.a < self.length - .05:
            self.held, self.offset = "both", self.value(x) - self.a
            return
        self.held = "a" if abs(x - left) < abs(x - right) else "b"
        self.set_end(self.held, self.value(x))

    def mouseMoveEvent(self, event):
        if self.held == "both":
            self.slide(self.value(event.position().x()) - self.offset)
        elif self.held:
            self.set_end(self.held, self.value(event.position().x()))

    def mouseReleaseEvent(self, _):
        if self.held:
            self.held = None
            self.settled.emit()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -.1, Qt.Key_Right: .1}.get(event.key())
        if not step or self.locked:
            return event.ignore()  # пробел и отмена — дело страницы
        end = "a" if event.modifiers() & Qt.ShiftModifier else "b"
        if event.modifiers() & Qt.ControlModifier:
            step *= 10
        self.set_end(end, getattr(self, end) + step)
        self.settled.emit()

    def place_in_result(self, second):
        """Где этот момент окажется в итоге, с; None — в итог не войдёт."""
        done = 0.0
        for p, q in toolwork.edit_pieces(self.length, self.edit):
            if p <= second <= q:
                return (done + second - p) / self.edit["speed"]
            done += q - p
        return None

    def paintEvent(self, _):
        p = painter(self)
        area = self.track()
        edit = self.edit
        pieces = toolwork.edit_pieces(self.length, edit)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(TINT))
        for start, end in pieces:
            p.drawRect(QRectF(self.x(start), 0, self.x(end) - self.x(start), area.height()))
        length = toolwork.edit_length(self.length, edit)
        soft_in, soft_out = toolwork.edit_fades(length, edit)
        top = max(self.peaks, default=0) or 1
        gain = edit["vol"] * (.89 / top if edit["norm"] else 1)
        middle = area.center().y() + 8
        count = max(int(area.width() // 5), 1)
        for i in range(count):
            x = area.left() + (i + .5) * area.width() / count
            level = 0.0
            if self.peaks:
                low = i * len(self.peaks) // count
                high = max((i + 1) * len(self.peaks) // count, low + 1)
                level = max(self.peaks[low:high], default=0)
            spot = self.place_in_result((i + .5) * self.length / count)
            scale = 1.0
            if spot is not None:
                scale = gain
                if soft_in:
                    scale *= min(spot / soft_in, 1.0)
                if soft_out:
                    scale *= min(max(length - spot, 0) / soft_out, 1.0)
            tall = min(max(level / top * scale * (area.height() - 46), 2), area.height() - 36)
            loud = spot is not None and level * gain > 1.0
            p.setBrush(QColor(GREY if spot is None else TOO_LOUD if loud else T["ac"]))
            p.drawRoundedRect(QRectF(x - 1.5, middle - tall / 2, 3, tall), 1.5, 1.5)
        self.paint_ramps(p, pieces, soft_in * edit["speed"], soft_out * edit["speed"])
        if self.head is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawRect(QRectF(self.x(self.head) - 1, 24, 2, area.height() - 24))
        for second in (self.a, self.b):
            self.paint_handle(p, second, area, middle)
        self.paint_ruler(p, area)

    def paint_ramps(self, p, pieces, soft_in, soft_out):
        if not pieces:
            return
        p.setPen(QPen(QColor(T["fg"]), 1.6, Qt.SolidLine, Qt.RoundCap))
        low, high = self.track().height() - 4, 28
        if soft_in:
            start = pieces[0][0]
            p.drawLine(QPointF(self.x(start), low), QPointF(self.x(start + soft_in), high))
        if soft_out:
            end = pieces[-1][1]
            p.drawLine(QPointF(self.x(end - soft_out), high), QPointF(self.x(end), low))

    def paint_handle(self, p, second, area, middle):
        x = self.x(second)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(x - 1.5, 0, 3, area.height()))
        grip = QRectF(min(max(x - 7, 0), self.width() - 14), middle - 22, 14, 44)
        p.drawRoundedRect(grip, 7, 7)
        p.setBrush(QColor(T["on"]))
        p.drawRoundedRect(QRectF(grip.center().x() - 1, grip.center().y() - 9, 2, 18), 1, 1)
        bubble = QRectF(min(max(x - 29, 0), self.width() - 58), 2, 58, 20)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(bubble, 10, 10)
        p.setPen(QColor(T["bg"]))
        p.setFont(font(11))
        p.drawText(bubble, Qt.AlignCenter, stamp(second))

    def paint_ruler(self, p, area):
        room = max(area.width() / 70, 1)
        step = next((s for s in RULER if self.length / s <= room), RULER[-1])
        p.setFont(font(10, False))
        p.setPen(QColor(T["mu"]))
        at = 0
        while at <= self.length:
            x = min(max(self.x(at) - 24, 0), self.width() - 48)
            p.drawText(QRectF(x, area.height() + 3, 48, 14), Qt.AlignCenter, stamp(at)[:-2])
            at += step


class AudioEdit(Page):
    key, title, empty = "audio", "Обрезать звук", "Брось сюда песню или запись"
    full = True
    want, least = (1100, 760), (900, 640)  # меньше пульт не помещается
    sound = Signal(int, str, str)  # номер прослушивания, файл, ошибка
    loaded_info = Signal(int, object, str)
    peaks_ready = Signal(int, object)
    on_air = False  # идёт прослушивание

    def __init__(self, box):
        super().__init__(box)
        self.path, self.info, self.visit = "", None, 0
        self.past, self.future, self.committed = [], [], None
        self.go_btn.hide()
        self.go_btn.deleteLater()
        self.go_btn = SaveButton()
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        self.another.setIcon(icon_of("file"))
        self.undo = Chip("undo", "Отменить", self.step_back, "soft", self)
        self.redo = Chip("redo", "Вернуть", self.step_forward, "soft", self)
        self.undo.setToolTip("Ctrl+Z")
        self.redo.setToolTip("Ctrl+Y")
        self.wave = Wave(self)
        self.wave.changed.connect(self.edges_moved)
        self.wave.settled.connect(self.commit)
        self.settle = QTimer(self)  # частые щелчки «−/+» отменяются одним разом
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.commit)
        self.fields, self.steps = {}, {}
        for end, hint in (("a", "Начало"), ("b", "Конец")):
            field = QLineEdit(self)
            field.setObjectName("time")
            field.setAlignment(Qt.AlignCenter)
            field.setFixedSize(92, 32)
            field.setAccessibleName(hint)
            field.editingFinished.connect(lambda end=end: self.typed(end))
            self.fields[end] = field
            pair = []
            for kind, step, word in (("out", -.1, "раньше"), ("in", .1, "позже")):
                item = Chip(kind, "", lambda end=end, step=step: self.nudge(end, step),
                            "soft", self)
                item.setAutoRepeat(True)
                item.setFixedSize(36, 36)
                item.setAccessibleName(f"{hint} {word} на 0,1 с")
                pair.append(item)
            self.steps[end] = pair
        self.mode = Segmented((("keep", "Оставить выделенное"), ("cut", "Вырезать выделенное")),
                              "keep", 188, 38, True)
        self.mode.setParent(self)
        iconize(self.mode, ("keep", "cut"))
        self.mode.changed.connect(lambda key: self.set_value("cut", key == "cut"))
        self.silence = Chip("silence", "Убрать тишину по краям", self.trim_silence, "soft", self)
        self.norm = Chip("level", "Выровнять громкость",
                         lambda: self.set_value("norm", not self.wave.edit["norm"]), "soft", self)
        self.mono = Chip("mono", "Моно",
                         lambda: self.set_value("mono", not self.wave.edit["mono"]), "soft", self)
        for item, hint in ((self.silence, "Сдвинуть границы мимо тихих мест"),
                           (self.norm, "Привести к обычной громкости для соцсетей и радио"),
                           (self.mono, "Сохранить в один канал")):
            item.setToolTip(hint)
        self.sliders = {
            "fi": Ticks("Плавный вход", 0, 10, 0, 0, lambda v: number(v) + " с"),
            "fo": Ticks("Плавный выход", 0, 10, 0, 0, lambda v: number(v) + " с"),
            "vol": Ticks("Громкость", 0, 200, 100, 100, lambda v: f"{v:.0f}%"),
            "speed": Ticks("Скорость", 50, 150, 100, 100, lambda v: "×" + number(v / 100, 2))}
        for name, slider in self.sliders.items():
            slider.setParent(self)
            slider.setToolTip("Двойной щелчок — как было")
            slider.changed.connect(lambda v, name=name: self.slid(name, v))
            slider.released.connect(self.commit)
        self.sliders["speed"].setToolTip("Высота голоса не меняется. Двойной щелчок — как было")
        self.listen = Chip("play", "", self.toggle_play, "go", self)
        self.listen.setFixedSize(52, 52)
        self.listen.setAccessibleName("Прослушать")
        self.listen.setToolTip("Прослушать то, что получится (пробел)")
        self.format = Segmented((("mp3", "MP3"), ("wav", "WAV"), ("m4a", "M4A")), "mp3",
                                78, 36, True)
        self.format.setParent(self)
        iconize(self.format, ("notes", "wave", "phone"))
        self.format.changed.connect(lambda _: self.fresh())
        self.dest.set_cell(108)
        iconize(self.dest, ("near", "export", "file"))
        self.player = Player()
        self.token, self.started, self.playing_edit, self.on_air = 0, 0.0, None, False
        self.temp = None
        self.ticker = QTimer(self)
        self.ticker.timeout.connect(self.tick_play)
        self.sound.connect(self.on_sound)
        self.loaded_info.connect(self.on_info)
        self.peaks_ready.connect(self.on_peaks)
        self.cards = []
        self.refresh()

    # --- файл ---
    def loaded(self):
        return self.info is not None

    def parts(self):
        return [self.wave, *self.fields.values(), *self.steps["a"], *self.steps["b"], self.mode,
                self.silence, self.norm, self.mono, *self.sliders.values(), self.listen,
                self.format, self.undo, self.redo]

    def add(self, paths):
        path = paths[0]
        self.forget()
        self.path, self.outputs, self.error = path, [], ""
        visit = self.visit

        def load():
            try:
                info = toolwork.media_info(path)
                if not info["audio"]:
                    raise toolwork.Failed("в файле нет звука")
            except Exception as problem:
                self.loaded_info.emit(visit, None, str(problem))
                return
            self.loaded_info.emit(visit, info, "")
            try:
                count = min(max(int(info["duration"] * 20), 600), 20000)
                self.peaks_ready.emit(visit, toolwork.waveform(
                    path, info["duration"], count, lambda: visit != self.visit, True))
            except Exception:
                pass  # без волны границы тоже двигаются

        self.refresh()
        threading.Thread(target=load, daemon=True).start()

    def on_info(self, visit, info, error):
        if visit != self.visit:
            return
        if info is None:
            self.path = ""
            self.box.say(error[:1].upper() + error[1:])
            return
        self.info = info
        wave = self.wave
        wave.length = max(info["duration"], .2)
        wave.a, wave.b, wave.head, wave.peaks = 0.0, wave.length, None, []
        wave.edit = dict(toolwork.EDIT, a=0.0, b=wave.length)
        ext = os.path.splitext(self.path)[1].lower().lstrip(".")
        self.format.select(ext if ext in toolwork.SOUND_OUT else "mp3")
        self.past, self.future, self.committed = [], [], dict(wave.edit)
        self.sync()

    def on_peaks(self, visit, peaks):
        if visit == self.visit:
            self.wave.peaks = peaks
            self.wave.update()

    def forget(self):
        self.hush()
        self.visit += 1
        self.settle.stop()
        self.path, self.info = "", None

    # --- правка ---
    def edit(self):
        return dict(self.wave.edit)

    def edges_moved(self):
        self.wave.edit.update(a=self.wave.a, b=self.wave.b)
        self.sync()

    def set_value(self, name, value):
        if self.wave.edit[name] == value or self.work.running:
            return
        self.commit()
        self.wave.edit[name] = value
        self.sync()
        self.commit()

    def slid(self, name, value):
        step = {"fi": .1, "fo": .1, "vol": 5, "speed": 5}[name]
        value = round(round(value / step) * step, 2)
        if name in ("vol", "speed"):
            value /= 100
        if abs(self.wave.edit[name] - value) > 1e-6:
            self.wave.edit[name] = value
            self.sync()

    def sync(self):
        """Привести всё на экране к текущей правке."""
        if not self.loaded():
            return
        self.hush()
        wave, edit = self.wave, self.wave.edit
        wave.a, wave.b = edit["a"], edit["b"]
        length = toolwork.edit_length(wave.length, edit)
        edit["fi"], edit["fo"] = (round(v, 2) for v in toolwork.edit_fades(length, edit))
        most_in = min(10.0, length)
        for name, label, most in (("fi", "Плавный вход", most_in),
                                  ("fo", "Плавный выход", min(10.0, length - edit["fi"]))):
            slider = self.sliders[name]
            slider.high = max(round(most, 1), .1)
            slider.name = label + (f" · до {number(slider.high)} с" if most < 9.95 else "")
            slider.value = min(edit[name], slider.high)
            slider.update()
        for name in ("vol", "speed"):
            self.sliders[name].value = edit[name] * 100
            self.sliders[name].update()
        for end, field in self.fields.items():
            field.setText(stamp(edit[end]))
        self.mode.blockSignals(True)
        self.mode.select("cut" if edit["cut"] else "keep")
        self.mode.blockSignals(False)
        self.norm.set_on(edit["norm"])
        self.mono.set_on(edit["mono"])
        wave.update()
        self.fresh()
        self.update()

    def commit(self):
        self.settle.stop()
        if self.committed is None or self.committed == self.wave.edit:
            return
        self.past.append(self.committed)
        del self.past[:-200]
        self.future = []
        self.committed = dict(self.wave.edit)
        self.history()

    def history(self):
        free = not self.work.running
        self.undo.setEnabled(free and bool(self.past))
        self.redo.setEnabled(free and bool(self.future))
        self.undo.update()
        self.redo.update()

    def step_back(self):
        self.commit()
        if self.past and not self.work.running:
            self.future.append(self.committed)
            self.restore(self.past.pop())

    def step_forward(self):
        if self.future and not self.work.running:
            self.past.append(self.committed)
            self.restore(self.future.pop())

    def restore(self, edit):
        self.committed = dict(edit)
        self.wave.edit = dict(edit)
        self.sync()
        self.history()

    def nudge(self, end, step):
        if self.loaded() and not self.work.running:
            self.wave.set_end(end, getattr(self.wave, end) + step)
            self.settle.start(500)

    def typed(self, end):
        if not self.loaded() or self.work.running:
            return
        value = read_stamp(self.fields[end].text())
        if value is not None and abs(value - self.wave.edit[end]) > .05:
            self.wave.set_end(end, value)
            self.commit()
        self.fields[end].setText(stamp(self.wave.edit[end]))

    def trim_silence(self):
        if not self.loaded() or self.work.running:
            return
        if not self.wave.peaks:
            self.box.say("Волна ещё читается, секунду")
            return
        edit = self.wave.edit
        a, b = toolwork.quiet_edges(self.wave.peaks, self.wave.length, edit["a"], edit["b"])
        if abs(a - edit["a"]) < .05 and abs(b - edit["b"]) < .05:
            self.box.say("Тишины по краям нет")
            return
        self.commit()
        edit.update(a=a, b=b)
        self.sync()
        self.commit()

    # --- сохранение ---
    def action(self):
        if not self.loaded():
            return "Сохранить", False
        edit = self.wave.edit
        length = toolwork.edit_length(self.wave.length, edit)
        if length < .2:
            return "Вырезано всё", False
        whole = edit["a"] < .05 and edit["b"] > self.wave.length - .05
        same = os.path.splitext(self.path)[1].lower() == "." + self.format.key()
        if whole and same and not toolwork.edit_changes(edit):
            return "Пока без изменений", False
        return f"Сохранить {stamp(length)}", True

    def job(self):
        path, edit, out = self.path, self.edit(), self.format.key()
        folder = self.folder(path)
        return lambda progress, cancelled: [toolwork.export_edit(
            path, edit, out, folder, lambda v: progress(v, "Сохраняю"), cancelled)]

    def lock(self, on):
        if on:
            self.hush()
        self.wave.locked = on
        for item in self.parts():
            if item is not self.wave:
                item.setEnabled(not on)
        if not on:
            self.history()

    def refresh(self):
        super().refresh()
        if hasattr(self, "undo"):
            self.history()

    # --- прослушивание ---
    def toggle_play(self):
        if self.on_air:
            self.hush()
            return
        if not self.loaded() or self.work.running:
            return
        if not self.player.available():
            self.box.say("На этом компьютере нечем проиграть звук")
            return
        self.token += 1
        token, path, info, edit = self.token, self.path, self.info, self.edit()
        if not self.temp:
            self.temp = tempfile.TemporaryDirectory(prefix="lovi-listen-")
        target = os.path.join(self.temp.name, f"{token}.wav")
        self.on_air, self.playing_edit = True, edit
        self.listen.set_icon("stop")

        def load():
            try:
                toolwork.preview_edit(path, info, edit, target)
                self.sound.emit(token, target, "")
            except Exception as problem:
                self.sound.emit(token, "", str(problem))

        threading.Thread(target=load, daemon=True).start()

    def on_sound(self, token, path, error):
        if token != self.token or not self.on_air:
            return
        if error:
            self.hush()
            self.box.say(error[:1].upper() + error[1:])
            return
        self.player.play(path)
        self.started = time.monotonic()
        self.ticker.start(30)

    def tick_play(self):
        edit = self.playing_edit
        passed = (time.monotonic() - self.started) * edit["speed"]
        for p, q in toolwork.edit_pieces(self.wave.length, edit):
            if passed < q - p:
                self.wave.head = p + passed
                self.wave.update()
                return
            passed -= q - p
        self.hush()

    def hush(self):
        if not self.on_air:
            return
        self.on_air = False
        self.token += 1
        self.ticker.stop()
        self.player.stop()
        self.listen.set_icon("play")
        self.wave.head = None
        self.wave.update()

    def hideEvent(self, event):
        self.hush()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        if self.loaded() and key == Qt.Key_Space:
            self.toggle_play()
        elif self.loaded() and mods & Qt.ControlModifier and key == Qt.Key_Z:
            self.step_forward() if mods & Qt.ShiftModifier else self.step_back()
        elif self.loaded() and mods & Qt.ControlModifier and key == Qt.Key_Y:
            self.step_forward()
        else:
            super().keyPressEvent(event)

    # --- вид ---
    def arrange(self):
        if not hasattr(self, "cards"):
            return
        w, h = self.width(), self.height()
        self.back_btn.setGeometry(SIDE, TOP + 8, 30, 30)
        self.zone.setGeometry(SIDE, TOP + 60, w - 2 * SIDE, max(h - TOP - 60 - 28, 40))
        self.another.adjustSize()
        self.another.resize(self.another.width() + 12, 40)
        self.another.move(w - SIDE - self.another.width(), TOP + 6)
        x = self.another.x()
        narrow = w < 1000
        for item in (self.redo, self.undo):
            item.compact = narrow
            size = QSize(44, 40) if narrow else QSize(item.sizeHint().width(), 40)
            x -= size.width() + 6
            item.setGeometry(x, TOP + 4, size.width(), size.height())
        left, wide = SIDE, w - 2 * SIDE
        bottom = h - 16
        play_card = QRectF(left, bottom - 76, wide, 76)
        fx_card = QRectF(left, play_card.top() - GAP - 180, wide, 180)
        time_card = QRectF(left, fx_card.top() - GAP - 76, wide, 76)
        wave_card = QRectF(left, TOP + 58, wide, max(time_card.top() - GAP - TOP - 58, 90))
        self.cards = [wave_card, time_card, fx_card, play_card]
        self.wave.setGeometry(wave_card.adjusted(PAD, 10, -PAD, -6).toRect())
        self.place_times(time_card)
        self.place_tools(fx_card)
        self.place_bottom(play_card)
        self.update()

    def place_times(self, card):
        y = int(card.top()) + 28
        for end, x in (("a", int(card.left()) + PAD),
                       ("b", int(card.right()) - PAD - (36 + 4 + 92 + 4 + 36))):
            minus, plus = self.steps[end]
            minus.move(x, y + 2)
            self.fields[end].move(x + 40, y + 4)
            plus.move(x + 136, y + 2)

    def place_tools(self, card):
        left, top = int(card.left()) + PAD, int(card.top()) + 12
        room = int(card.width()) - 2 * PAD
        chips = (self.silence, self.norm, self.mono)
        words = (("Убрать тишину по краям", "Выровнять громкость", "Моно"),
                 ("Тишина", "Выровнять", "Моно"))
        for long in (True, False):  # в узком окне подписи короче
            for item, text in zip(chips, words[0 if long else 1]):
                item.setText(text)
            full = sum(c.sizeHint().width() for c in chips) + 12
            if 2 * 188 + full + 12 <= room:
                break
        cell = 188 if 2 * 188 + full + 12 <= room else 172
        self.mode.set_cell(cell)
        self.mode.move(left, top)
        x = left + room
        for item in reversed(chips):
            wide = item.sizeHint().width()
            x -= wide
            item.setGeometry(x, top, wide, 38)
            x -= 6
        half = (room - 32) // 2
        for i, name in enumerate(("fi", "fo", "vol", "speed")):
            self.sliders[name].setGeometry(left + (i % 2) * (half + 32),
                                           top + 50 + (i // 2) * 56, half, 48)

    def place_bottom(self, card):
        middle = int(card.center().y())
        x = int(card.left()) + 12
        self.listen.move(x, middle - 26)
        x += 62
        self.format.move(x, middle - self.format.height() // 2)
        narrow = card.width() < 900
        save = 224 if narrow else 256
        self.format.set_cell(66 if narrow else 78)
        self.dest.set_cell(98 if narrow else 108)
        right = int(card.right()) - 10
        self.go_btn.setGeometry(right - save, middle - 28, save, 56)
        self.dest.move(right - save - 10 - self.dest.width(), middle - self.dest.height() // 2)

    def show_share(self):
        super().show_share()
        if self.share.isVisible():
            self.share.move(self.undo.x() - self.share.width() - 8, TOP + 6)

    def paintEvent(self, _):
        p = painter(self)
        name, artist = split_name(self.path) if self.loaded() else (self.title, "")
        room = (self.undo.x() - 16 if self.loaded() else self.width() - SIDE) - SIDE - 42
        if self.share.isVisible():
            room = self.share.x() - 12 - SIDE - 42
        p.setFont(heading(20))
        p.setPen(QColor(T["fg"]))
        name = p.fontMetrics().elidedText(name, Qt.ElideRight, max(int(room) - 60, 60))
        p.drawText(QRectF(SIDE + 42, TOP + 4, room, 28), Qt.AlignLeft | Qt.AlignVCenter, name)
        beta(p, SIDE + 42 + p.fontMetrics().horizontalAdvance(name) + 10, TOP + 19)
        if self.loaded():
            words = [artist, os.path.splitext(self.path)[1][1:].upper(),
                     stamp(self.wave.length)[:-2], "стрелки двигают границу по 0,1 с"]
            line = " · ".join(word for word in words if word)
        else:
            line = "Рингтон, припев, кусок интервью"
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(SIDE + 42, TOP + 32, room, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(line, Qt.ElideRight, int(room)))
        if not self.loaded():
            return
        for card in self.cards:
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(card, 22, 22)
        self.paint_times(p, self.cards[1])

    def paint_times(self, p, card):
        top = card.top() + 8
        p.setFont(font(11))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(card.left() + PAD, top, 200, 16), Qt.AlignLeft, "НАЧАЛО")
        p.drawText(QRectF(card.right() - PAD - 200, top, 200, 16), Qt.AlignRight, "КОНЕЦ")
        p.drawText(QRectF(card.center().x() - 100, top, 200, 16), Qt.AlignCenter, "ПОЛУЧИТСЯ")
        length = stamp(toolwork.edit_length(self.wave.length, self.wave.edit))
        tail = f"из {stamp(self.wave.length)[:-2]}"
        big, small = heading(24), font(11, False)
        a = QFontMetricsF(big).horizontalAdvance(length)
        b = QFontMetricsF(small).horizontalAdvance(tail)
        x = card.center().x() - (a + 8 + b) / 2
        p.setFont(big)
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(x, card.top() + 56), length)
        p.setFont(small)
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(x + a + 8, card.top() + 56), tail)
