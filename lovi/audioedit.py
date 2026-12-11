"""«Обрезать звук»: пульт с большой волной, плавными краями и простой обработкой."""
import os
import tempfile
import threading
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QLineEdit, QWidget

from . import depth, toolwork
from .analysis.icons import IconButton, draw
from .analysis.scoreview import split_name
from .compressor import Player
from .editor.controls import Ticks
from .parts import ActButton, font
from .showcase import glass_lens
from .toolbox import TOP, Page
from .toolparts import heading, painter, read_stamp, stamp
from .voiceparts import Empty, Icons, Segments, badge, capsule, flat
from .widgets import T

TOO_LOUD = "#C93A1B"
SIDE, PAD = 22, 18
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
    """Значок в общей капсуле: включённый лежит на матовой линзе."""

    def __init__(self, icon, tip, slot, parent=None):
        super().__init__(icon, "", slot, "ghost", parent)
        self.setFixedSize(32, 32)
        self.setToolTip(tip)
        self.setAccessibleName(tip)

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.on:
            glass_lens(p, rect, rect.height() / 2)
        elif self.underMouse() and self.isEnabled():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawEllipse(rect)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawEllipse(rect)
        ink = QColor(T["fg" if self.on or (self.underMouse() and self.isEnabled()) else "mu"])
        if not self.isEnabled():
            ink.setAlpha(110)
        draw(p, self.icon_name, QRectF(7, 7, 18, 18), ink.name(QColor.HexArgb))


class Glide(Ticks):
    """Настройка на своей плашке: стеклянный значок, число и ползунок «Стекло»."""

    def __init__(self, glyph, *args):
        super().__init__(*args)
        self.glyph = glyph
        self.setFixedHeight(62)
        self.setCursor(Qt.PointingHandCursor)

    def track(self):
        return QRectF(166, 14, max(self.width() - 182, 60), 34)

    def at(self, x):
        area = self.track()
        share = (x - area.x() - 23) / (area.width() - 46)
        return self.low + min(max(share, 0.0), 1.0) * (self.high - self.low)

    def mousePressEvent(self, event):
        x = event.position().x()
        if event.button() != Qt.LeftButton or x < self.track().x() - 6:
            return
        if not event.modifiers() & Qt.ShiftModifier:
            self.set(self.at(x))
        self.grab = (x, self.value)

    def mouseMoveEvent(self, event):
        if self.grab is None:
            return
        x = event.position().x()
        fine = .1 if event.modifiers() & Qt.ShiftModifier else 1.0
        last, value = self.grab
        value += (x - last) / (self.track().width() - 46) * (self.high - self.low) * fine
        value = min(max(value, self.low), self.high)
        self.grab = (x, value)
        self.set(value)

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        flat(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22)
        p.drawImage(QRectF(10, 9, 43, 43), badge(self.glyph))
        p.setFont(heading(14))
        p.setPen(QColor(T["ac" if self.hasFocus() else "fg"]))
        p.drawText(QRectF(64, 12, 100, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   self.show_value(self.value))
        p.setFont(plain(11))
        p.setPen(QColor(T["mu"]))
        name, _, limit = self.name.partition(" · ")
        p.drawText(QRectF(64, 33, 100, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
        area = self.track()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(area, 17, 17)
        share = (self.value - self.low) / max(self.high - self.low, 1e-6)
        x = area.x() + 23 + share * (area.width() - 46)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(area.x() + 17, area.center().y() - 2,
                                 max(x - area.x() - 17, 4), 4), 2, 2)
        glass_lens(p, QRectF(x - 23, area.y() + 3, 46, area.height() - 6), 14)


def plain(size):
    face = font(size, False)
    face.setWeight(QFont.Medium)
    return face


class SaveButton(ActButton):
    """Главная кнопка: значок сохранения и подпись по центру."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(48)

    def paintEvent(self, event):
        if self.mode != "ready":
            return super().paintEvent(event)
        p = painter(self)
        on = self.isEnabled()
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac2" if on and self.underMouse() else "ac" if on else "soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 23, 23)
        p.setFont(heading(14))
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
        x = (self.width() - wide - 27) / 2
        ink = T["on" if on else "mu"]
        draw(p, "export", QRectF(x, 15, 18, 18), ink)
        p.setPen(QColor(ink))
        p.drawText(QRectF(x + 27, 0, wide + 4, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text())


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
        p.setPen(Qt.NoPen)
        length = toolwork.edit_length(self.length, edit)
        soft_in, soft_out = toolwork.edit_fades(length, edit)
        top = max(self.peaks, default=0) or 1
        gain = edit["vol"] * (.89 / top if edit["norm"] else 1)
        middle = area.center().y()
        quiet = QColor(T["mu"])
        quiet.setAlpha(75)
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
            p.setBrush(quiet if spot is None else QColor(TOO_LOUD if loud else T["ac"]))
            p.drawRoundedRect(QRectF(x - 1.5, middle - tall / 2, 3, tall), 1.5, 1.5)
        self.paint_lens(p, area)
        if self.head is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(QRectF(self.x(self.head) - 1, 4, 2, area.height() - 8), 1, 1)
        for second in (self.a, self.b):
            self.paint_handle(p, second, area, middle)
        self.paint_ruler(p, area)

    def paint_lens(self, p, area):
        dark = QColor(T["bg"]).lightness() < 128
        spot = QRectF(self.x(self.a), 1, max(self.x(self.b) - self.x(self.a), 2), area.height() - 2)
        fill = QLinearGradient(spot.topLeft(), spot.bottomLeft())
        for at, alpha in ((0, (40, 150)), (.5, (8, 35)), (1, (24, 110))):
            fill.setColorAt(at, QColor(255, 255, 255, alpha[0 if dark else 1]))
        p.setPen(Qt.NoPen)
        p.save()
        outside, inside = QPainterPath(), QPainterPath()
        outside.addRect(spot.adjusted(-12, -12, 12, 12))
        inside.addRoundedRect(spot, 18, 18)
        p.setClipPath(outside - inside)  # тень только снаружи, внутри цвет плашки не сереет
        for grow, alpha in ((5, 4), (3, 6), (1.5, 8)):  # мягкая тень под линзой
            p.setBrush(QColor(29, 20, 10, alpha))
            p.drawRoundedRect(spot.adjusted(-grow, -grow + 4, grow, grow + 1), 18 + grow, 18 + grow)
        p.restore()
        p.setBrush(fill)
        edge = QColor(T["mu" if self.edit["cut"] else "ac"])
        edge.setAlpha(175)
        p.setPen(QPen(edge, 1.4))
        p.drawRoundedRect(spot, 18, 18)

    def paint_handle(self, p, second, area, middle):
        x = self.x(second)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        grip = QRectF(min(max(x - 6, 0), self.width() - 12), middle - 24, 12, 48)
        p.drawRoundedRect(grip, 6, 6)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(grip.center().x() - 1, grip.center().y() - 10, 2, 20), 1, 1)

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
        self.zone.hide()
        self.zone = Empty(self.key, self.empty, self)
        self.zone.glyph = "scissors"
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.another.hide()
        add = depth.IconButton("plus", "Другой файл", 32)
        add.clicked.connect(lambda _=False: self.clear())
        self.another = capsule(self, add)
        self.undo = Chip("undo", "Отменить (Ctrl+Z)", self.step_back)
        self.redo = Chip("redo", "Вернуть (Ctrl+Y)", self.step_forward)
        self.past_cap = capsule(self, self.undo, self.redo)
        self.wave = Wave(self)
        self.wave.changed.connect(self.edges_moved)
        self.wave.settled.connect(self.commit)
        self.settle = QTimer(self)  # частые щелчки «−/+» отменяются одним разом
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.commit)
        self.fields, self.steps, self.times = {}, {}, {}
        for end, hint in (("a", "Начало"), ("b", "Конец")):
            field = QLineEdit()
            field.setAlignment(Qt.AlignCenter)
            field.setFixedSize(70, 32)
            field.setStyleSheet("QLineEdit { background: transparent; border: none; padding: 0; font-size: 13px; }")
            field.setAccessibleName(hint)
            field.setToolTip(hint)
            field.editingFinished.connect(lambda end=end: self.typed(end))
            self.fields[end] = field
            pair = []
            for kind, step, word in (("out", -.1, "раньше"), ("in", .1, "позже")):
                item = Chip(kind, f"{hint} {word} на 0,1 с",
                            lambda end=end, step=step: self.nudge(end, step))
                item.setAutoRepeat(True)
                pair.append(item)
            self.steps[end] = pair
            self.times[end] = capsule(self, pair[0], field, pair[1])
        self.mode = Segments((("keep", "Оставить"), ("cut", "Вырезать")), "keep", 112, 40, True)
        self.mode.setParent(self)
        self.mode.setToolTip("Оставить выделенное или вырезать его")
        iconize(self.mode, ("keep", "cut"))
        self.mode.changed.connect(lambda key: self.set_value("cut", key == "cut"))
        self.silence = Chip("silence", "Убрать тишину по краям", self.trim_silence)
        self.norm = Chip("level", "Выровнять громкость: как для соцсетей и радио",
                         lambda: self.set_value("norm", not self.wave.edit["norm"]))
        self.mono = Chip("mono", "Моно: сохранить в один канал",
                         lambda: self.set_value("mono", not self.wave.edit["mono"]))
        self.toggles = capsule(self, self.silence, self.norm, self.mono)
        self.sliders = {
            "fi": Glide("fadein", "Плавный вход", 0, 10, 0, 0, lambda v: number(v) + " с"),
            "fo": Glide("fadeout", "Плавный выход", 0, 10, 0, 0, lambda v: number(v) + " с"),
            "vol": Glide("volume", "Громкость", 0, 200, 100, 100, lambda v: f"{v:.0f}%"),
            "speed": Glide("speed", "Скорость", 50, 150, 100, 100, lambda v: "×" + number(v / 100, 2))}
        for name, slider in self.sliders.items():
            slider.setParent(self)
            slider.setToolTip("Двойной щелчок — как было")
            slider.changed.connect(lambda v, name=name: self.slid(name, v))
            slider.released.connect(self.commit)
        self.sliders["speed"].setToolTip("Высота голоса не меняется. Двойной щелчок — как было")
        self.listen = IconButton("play", "", self.toggle_play, "go", self)
        self.listen.setFixedSize(42, 42)
        self.listen.setAccessibleName("Прослушать")
        self.listen.setToolTip("Прослушать то, что получится (пробел)")
        self.format = Segments((("mp3", "MP3"), ("wav", "WAV"), ("m4a", "M4A")), "mp3",
                                     58, 40, True)
        self.format.setParent(self)
        self.format.changed.connect(lambda _: self.fresh())
        self.dest.hide()
        self.dest = Icons((("near", "beside", "Сохранить рядом с оригиналом"),
                           ("lovi", "inbox", "Сохранить в папку LOVI"),
                           ("pick", "folder", "Выбрать папку")),
                          box.host.settings.get("tool_dest", "near"))
        self.dest.setParent(self)
        self.dest_tip()
        self.dest.changed.connect(self.dest_changed)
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
        return [self.wave, *self.times.values(), self.mode, self.toggles,
                *self.sliders.values(), self.listen, self.format, self.past_cap]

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
        return "Сохранить", True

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
        self.back_btn.setGeometry(SIDE, TOP, 40, 40)
        self.back_btn.setStyleSheet(f"QPushButton {{ background: {T['card']}; border: none; "
                                    "border-radius: 20px; }")
        self.zone.setGeometry(SIDE, TOP + 56, w - 2 * SIDE, max(h - TOP - 56 - 20, 40))
        right = w - SIDE + 8
        for item in (self.another, self.past_cap):
            right -= item.width()
            item.move(right, TOP + 20 - item.height() // 2)
            right += 4
        left, wide = SIDE, w - 2 * SIDE
        foot = h - 20 - 48
        grid = foot - 16 - 136
        row = grid - 12 - 40
        wave_card = QRectF(left, TOP + 56, wide, max(row - 12 - TOP - 56, 90))
        self.cards = [wave_card]
        self.wave.setGeometry(wave_card.adjusted(PAD, 12, -PAD, -8).toRect())
        middle = row + 20
        a, b = self.times["a"], self.times["b"]
        # четыре группы с равными промежутками, края капсул ровно по краям окна
        seen = [a.width() - 16, self.mode.width(), self.toggles.width() - 16, b.width() - 16]
        gap = (wide - sum(seen)) / 3
        x = left
        for item, width in zip((a, self.mode, self.toggles, b), seen):
            shadow = (item.width() - width) // 2
            item.move(round(x) - shadow, middle - item.height() // 2)
            x += width + gap
        half = (wide - 12) // 2
        for i, name in enumerate(("fi", "fo", "vol", "speed")):
            self.sliders[name].setGeometry(left + (i % 2) * (half + 12), grid + (i // 2) * 74,
                                           half, 62)
        center = foot + 24
        self.listen.move(left, center - 21)
        self.go_btn.setGeometry(left + wide - 174, foot, 174, 48)
        x = left + wide - 174 - 12
        for item in (self.dest, self.format):
            x -= item.width()
            item.move(x, center - item.height() // 2)
            x -= 12
        self.update()

    def show_share(self):
        super().show_share()
        if self.share.isVisible():
            self.share.move(self.past_cap.x() - self.share.width() - 4, TOP + 6)

    def paintEvent(self, _):
        p = painter(self)
        name, artist = split_name(self.path) if self.loaded() else (self.title, "")
        edge = SIDE + 52
        room = (self.past_cap.x() - 16 if self.loaded() else self.width() - SIDE) - edge
        if self.share.isVisible():
            room = self.share.x() - 12 - edge
        p.setFont(heading(20))
        p.setPen(QColor(T["fg"]))
        name = p.fontMetrics().elidedText(name, Qt.ElideRight, max(int(room) - 60, 60))
        p.drawText(QRectF(edge, TOP - 1, room, 26), Qt.AlignLeft | Qt.AlignVCenter, name)
        tag = QRectF(edge + p.fontMetrics().horizontalAdvance(name) + 8, TOP + 4, 40, 17)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(tag, 8.5, 8.5)
        p.setFont(plain(10))
        p.setPen(QColor(T["mu"]))
        p.drawText(tag, Qt.AlignCenter, "BETA")
        if self.loaded():
            words = [artist, os.path.splitext(self.path)[1][1:].upper(),
                     stamp(self.wave.length)[:-2]]
            line = " · ".join(word for word in words if word)
        else:
            line = "Рингтон, припев, кусок интервью"
        p.setFont(plain(11))
        p.drawText(QRectF(edge, TOP + 25, room, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(line, Qt.ElideRight, int(room)))
        if not self.loaded():
            return
        for item in self.cards:
            flat(p, item, 24)
        self.paint_length(p)

    def paint_length(self, p):
        length = stamp(toolwork.edit_length(self.wave.length, self.wave.edit))
        big = heading(24)
        wide = QFontMetricsF(big).horizontalAdvance(length)
        base = self.listen.y() + 30
        p.setFont(big)
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(SIDE + 54, base), length)
        p.setFont(plain(11))
        p.setPen(QColor(T["mu"]))
        p.drawText(QPointF(SIDE + 60 + wide, base), f"из {stamp(self.wave.length)[:-2]}")
