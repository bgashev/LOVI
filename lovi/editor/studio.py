"""Цветовая студия Cut: один клип крупно, вход Log, LUT, колёса, кривые и волна. Строгая и серая нарочно:
вокруг кадра не должно быть цвета, который сбивает глаз."""
import os
import shutil

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QFileDialog, QWidget

from ..hotkey import art
from ..hotkey.panel import LEFT
from ..store import data_dir
from ..studio import TOP, face, text
from ..toolparts import painter
from .. import voiceparts
from . import colour, grade
from .ribbon import ghost
from .view import cropped

BACK, PANEL, WELL, LINE, FG, MUTE = "#101011", "#18181A", "#0C0C0D", "#2A2A2E", "#E8E8EA", "#85858C"
WHEELS = (("Lift", "тени"), ("Gamma", "середина"), ("Gain", "света"), ("Offset", "всё"))
SLIDERS = (("exposure", "Экспозиция", -100, 100), ("temp", "Температура", -100, 100), ("tint", "Оттенок", -100, 100),
           ("con", "Контраст", -100, 100), ("pivot", "Опора", 0, 100), ("sat", "Насыщенность", 0, 100))
TABS = (("wheels", "Колёса"), ("curves", "Кривые"), ("pick", "Выборочно"))
PICK_COLOUR = (("range", "Ширина", 0, 100), ("soft", "Мягкость", 0, 100))
PICK_DO = (("hue", "Оттенок", -100, 100), ("sat", "Насыщенность", 0, 100), ("exposure", "Экспозиция", -100, 100), ("temp", "Температура", -100, 100))
CHANNELS = (("Y", "#E8E8EA"), ("R", "#E06A6A"), ("G", "#6AC48A"), ("B", "#6A94E0"))


def luts_dir():
    folder = data_dir() / "luts"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def keep_lut(path):
    """Чужой .cube проверяем и кладём к себе: проект не сломается, если файл из «Загрузок» удалят."""
    grade.read_cube(path)
    target = luts_dir() / os.path.basename(path)
    n = 1
    while target.exists() and target.read_bytes() != open(path, "rb").read():
        n += 1
        target = luts_dir() / f"{os.path.splitext(os.path.basename(path))[0]} {n}.cube"
    if not target.exists():
        shutil.copyfile(path, target)
    return str(target)


class Studio(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.ident, self.tab, self.channel = page, None, "wheels", 0
        self.zones, self.hot, self.held, self.bypass = [], None, None, False
        self.shown, self.frame, self.wave = None, QImage(), QImage()
        self.source_frame, self.picking, self.show_pick = QImage(), False, False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.clock = QTimer(self)
        self.clock.setInterval(45)
        self.clock.timeout.connect(self.refresh)
        self.hide()

    # --- клип и его настройки ---------------------------------------------------
    def clip(self):
        clip = self.page.project.get(self.ident)
        return clip if clip and clip.kind in ("video", "image") else None

    def open(self, ident):
        self.ident, self.picking, self.show_pick = ident, False, False
        clip = self.clip()
        if not clip.start <= self.page.engine.t < clip.end:
            self.page.engine.seek(clip.start + min(.5, clip.dur / 2))
        self.shown = None
        self.show()
        self.raise_()
        self.setFocus()
        self.clock.start()
        self.refresh()

    def close_studio(self):
        self.clock.stop()
        if self.page.engine.playing:
            self.page.engine.toggle()
        voiceparts.melt(self.page, TOP + 48)
        self.hide()
        self.page.commit(False)

    def settings(self):
        clip = self.clip()
        return grade.full(clip.grade if clip else {})

    def save(self, data):
        clip = self.clip()
        if clip is None or self.page.project.locked(clip):
            return self.page.say("Дорожка заперта")
        clip.grade = grade.clean(data)
        self.page.touched()
        self.page.settle.start()
        self.update()

    def change(self, name, value):
        data = self.settings()
        data[name] = value
        self.save(data)

    # --- кадр и волна -----------------------------------------------------------
    def source(self, clip):
        image = self.page.engine.picture(clip)
        if image is None or image.isNull():
            thumbs = self.page.art_of(clip)[0]
            image = thumbs[0] if thumbs else ghost("image")
        return image

    def refresh(self):
        clip = self.clip()
        if clip is None:
            return self.close_studio()
        image = self.source(clip)
        live = self.held is not None
        stamp = self.page.engine.playing, round(self.page.engine.t, 2), image.cacheKey(), grade.key(clip.grade), clip.bright, clip.contrast, clip.sat, clip.warm, clip.rotate, clip.mirror, self.bypass, live, self.tab, self.show_pick, self.picking
        if stamp == self.shown:
            return
        self.shown = stamp
        if max(image.width(), image.height()) > 640:
            image = image.scaled(640, 640, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if clip.rotate:
            image = image.transformed(QTransform().rotate(clip.rotate))
        if clip.mirror:
            image = image.mirrored(True, False)
        image = cropped(image, clip)
        self.source_frame = image                                  # из него пипетка берёт цвет
        side = 33 if live or self.page.engine.playing else grade.SIDE
        marking = self.tab == "pick" and (self.show_pick or self.picking)
        if not self.bypass:
            if marking and not self.picking:
                image = grade.selection(image, clip.grade)
            elif self.picking:                                      # красим только основной коррекцией: цвет берут с неё
                image = grade.apply(image, {**grade.full(clip.grade), "pick": {}}, side)
                self.source_frame = image
            else:
                image = grade.apply(image, clip.grade, side)
            if not colour.plain(clip) and not marking:
                image = colour.apply(image, type("Tint", (), {"bright": clip.bright, "contrast": clip.contrast, "sat": clip.sat, "warm": clip.warm, "grade": {}, "tinted": True})())
        self.frame = image
        self.wave = self.waveform(image)
        self.update()

    def waveform(self, image):
        small = image.scaled(256, 144, Qt.IgnoreAspectRatio).convertToFormat(QImage.Format_ARGB32)
        data = np.frombuffer(small.constBits(), np.uint8).reshape(144, small.bytesPerLine() // 4, 4)[:, :256]
        light = (data[..., 2] * .2126 + data[..., 1] * .7152 + data[..., 0] * .0722).astype(np.int32)
        count = np.zeros((256, 256), np.float32)
        np.add.at(count, (255 - light, np.broadcast_to(np.arange(256), light.shape)), 1)
        glow = (np.clip(np.sqrt(count / 6), 0, 1) * 235).astype(np.uint8)
        out = np.dstack((glow, glow, glow, np.full_like(glow, 255)))
        return QImage(out.tobytes(), 256, 256, 1024, QImage.Format_ARGB32).copy()

    # --- рисование --------------------------------------------------------------
    def zone(self, box, kind, arg=None):
        self.zones.append((QRectF(box), kind, arg))
        return self.hot == (kind, arg)

    def word(self, p, x, y, words, kind, arg=None, on=False, icon=None, high=24):
        """Строгая кнопка: слова, под выбранной черта. Возвращает правый край."""
        wide = QFontMetricsF(face(11.5, 600)).horizontalAdvance(words) + (36 if icon else 18)
        box = QRectF(x, y, wide, high)
        hot = self.zone(box, kind, arg)
        ink = FG if on or hot else MUTE
        if hot:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(LINE))
            p.drawRoundedRect(box, 4, 4)
        if icon:
            art.sign(p, icon, QRectF(x + 9, y + (high - 13) / 2, 13, 13), ink, 1.7)
        text(p, box.adjusted(27 if icon else 0, 0, 0, 0), words, 11.5, ink, 600, align=LEFT if icon else Qt.AlignCenter)
        if on:
            p.fillRect(QRectF(x + 9, y + high - 2, wide - 18, 1.5), QColor(FG))
        return x + wide + 2

    def track(self, p, box, name, words, low, high, value, zero):
        self.zone(box.adjusted(0, -4, 0, 4), "slider", (name, low, high, box.left() + 88, box.width() - 128))
        text(p, QRectF(box.left(), box.top(), 86, box.height()), words, 11, MUTE, 500, align=LEFT)
        x, wide, mid = box.left() + 88, box.width() - 128, box.center().y()
        at = lambda v: x + (v - low) / (high - low) * wide
        p.fillRect(QRectF(x, mid - .5, wide, 1), QColor(LINE))
        p.fillRect(QRectF(min(at(zero), at(value)), mid - 1, abs(at(value) - at(zero)), 2), QColor(MUTE))
        p.fillRect(QRectF(at(value) - 1.5, mid - 6, 3, 12), QColor(FG))
        text(p, QRectF(box.right() - 34, box.top(), 34, box.height()), f"{round(value)}", 11, FG, 600, align=LEFT)

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(BACK))
        self.zones = []
        clip = self.clip()
        if clip is None:
            return
        s = self.settings()
        w, h = self.width(), self.height()
        # строка входа
        p.fillRect(QRectF(0, 0, w, 36), QColor(PANEL))
        text(p, QRectF(14, 0, 40, 36), "Вход", 11, MUTE, 600, align=LEFT)
        x = 52
        for key, name in grade.CAMS:
            x = self.word(p, x, 6, "Rec.709" if not key else name, "cam", key, s["cam"] == key)
        right = w - 10
        for words, kind, icon in (("Готово", "done", "ok"), ("Сброс", "reset", "cut:undo"), ("До", "before", "eyeon")):
            wide = 74 if words == "Готово" else 68 if words == "Сброс" else 52
            if right - wide < x + 6:
                icon, words, wide = icon, "", 32
            right -= wide + 2
            hot = self.zone(QRectF(right, 6, wide, 24), kind)
            if hot or kind == "before" and self.bypass:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(LINE))
                p.drawRoundedRect(QRectF(right, 6, wide, 24), 4, 4)
            art.sign(p, icon, QRectF(right + 9, 11.5, 13, 13), FG, 1.7)
            if words:
                text(p, QRectF(right + 27, 6, wide - 27, 24), words, 11.5, FG, 600, align=LEFT)
        low = min(262, max(232, h * .44)) if self.tab == "wheels" else min(320, max(232, h * .46))
        top, mid = 37, h - low - 37
        side, scope = (150 if w < 980 else 178), (0 if w < 900 else 250)
        # LUT
        p.fillRect(QRectF(0, top, side, mid), QColor(PANEL))
        text(p, QRectF(14, top + 6, 60, 22), "LUT", 11, MUTE, 800, align=LEFT)
        add = QRectF(side - 66, top + 5, 58, 22)
        hot = self.zone(add, "addlut")
        p.setPen(QPen(QColor(MUTE if hot else LINE), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(add, 4, 4)
        text(p, add, "+ .cube", 11, FG, 600, align=Qt.AlignCenter)
        rows = [("", "Без LUT"), *grade.LOOKS] + [(str(f), f.stem) for f in sorted(luts_dir().glob("*.cube"))]
        room = max(1, int((mid - 72) // 24))
        if len(rows) > room:
            chosen = next((i for i, r in enumerate(rows) if r[0] == s["lut"]), 0)
            first = max(0, min(len(rows) - room, chosen - room // 2))
            rows = rows[first:first + room]
        for i, (path, name) in enumerate(rows):
            box = QRectF(6, top + 32 + i * 24, side - 12, 23)
            hot = self.zone(box, "lut", path)
            on = s["lut"] == path
            if on or hot:
                p.fillRect(box, QColor(LINE if on else WELL))
            if on:
                p.fillRect(QRectF(box.left(), box.top(), 2, box.height()), QColor(FG))
            text(p, box.adjusted(10, 0, -4, 0), name, 11.5, FG if on else MUTE, 600, align=LEFT, elide=True)
        self.track_small(p, QRectF(14, top + mid - 32, side - 28, 22), s["mix"])
        # кадр и перемотка под ним
        area = QRectF(side + 12, top + 10, w - side - scope - 24, mid - 48)
        if not self.frame.isNull():
            fit = min(area.width() / self.frame.width(), area.height() / self.frame.height())
            box = QRectF(0, 0, self.frame.width() * fit, self.frame.height() * fit)
            box.moveCenter(area.center())
            self.zone(box, "eyedrop" if self.picking else "play", box)
            p.drawImage(box, self.frame)
            if self.tab == "pick" and not self.picking:
                self.paint_window(p, s, box)
        play = QRectF(side + 10, top + mid - 32, 24, 24)
        if self.zone(play, "play"):
            p.fillRect(play, QColor(LINE))
        art.sign(p, "cut:pause" if self.page.engine.playing else "cut:play", play.adjusted(5, 5, -5, -5), FG, 1.7)
        bar = QRectF(play.right() + 10, play.top() + 2, w - scope - play.right() - 74, 20)
        self.zone(bar, "scrub", (bar.left(), bar.width()))
        part = max(0.0, min(1.0, (self.page.engine.t - clip.start) / max(.001, clip.dur)))
        p.fillRect(QRectF(bar.left(), bar.center().y() - .5, bar.width(), 1), QColor(LINE))
        p.fillRect(QRectF(bar.left(), bar.center().y() - 1, bar.width() * part, 2), QColor(MUTE))
        p.fillRect(QRectF(bar.left() + bar.width() * part - 1.5, bar.center().y() - 7, 3, 14), QColor(FG))
        left = max(0.0, self.page.engine.t - clip.start)
        text(p, QRectF(bar.right() + 8, play.top(), 50, 24), f"{int(left // 60)}:{left % 60:04.1f}", 10.5, MUTE, 600, align=LEFT)
        if scope:
            p.fillRect(QRectF(w - scope, top, scope, mid), QColor(PANEL))
            text(p, QRectF(w - scope + 12, top + 6, 100, 22), "Волна", 11, MUTE, 800, align=LEFT)
            box = QRectF(w - scope + 34, top + 34, scope - 44, mid - 46)
            self.paint_wave(p, box)
            for k in (0, .25, .5, .75, 1):
                y = box.bottom() - k * box.height()
                text(p, QRectF(w - scope + 4, y - 7, 26, 14), str(int(k * 1023)), 9, MUTE, 500, align=Qt.AlignRight | Qt.AlignVCenter)
        else:                                                   # узко: волна маленьким окошком на углу кадра
            p.setOpacity(.88)
            self.paint_wave(p, QRectF(w - 160, top + 10, 150, 80))
            p.setOpacity(1)
        # низ
        base = h - low
        p.fillRect(QRectF(0, base, w, low), QColor(PANEL))
        p.fillRect(QRectF(0, base, w, 1), QColor(LINE))
        x = 8
        for key, name in TABS:
            x = self.word(p, x, base + 6, name, "tab", key, self.tab == key)
        self.word(p, w - 118, base + 6, "На все клипы", "all")
        if self.tab == "pick":
            self.paint_pick(p, s, base + 38, low - 38)
        elif self.tab == "wheels":
            self.paint_wheels(p, s, base + 34, low - 34)
        else:
            self.paint_curves(p, s, base + 34, low - 34)

    # --- выборочная коррекция ---------------------------------------------------
    def pick_of(self, s=None):
        return {**grade.PICK, **((s or self.settings())["pick"] or {})}

    def set_pick(self, **changes):
        data = self.settings()
        data["pick"] = {**self.pick_of(data), **changes}
        self.save(data)

    def paint_window(self, p, s, box):
        """Окно прямо на кадре: тянут за середину или за уголок."""
        pick = self.pick_of(s)
        if not pick["shape"]:
            return
        shape = QRectF(0, 0, pick["w"] * box.width(), pick["h"] * box.height())
        shape.moveCenter(QPointF(box.left() + pick["x"] * box.width(), box.top() + pick["y"] * box.height()))
        self.zone(shape.intersected(box), "window", box)
        corner = QPointF(min(box.right() - 6, shape.right()), min(box.bottom() - 6, shape.bottom()))
        hot = self.zone(QRectF(corner.x() - 9, corner.y() - 9, 18, 18), "corner", box)
        p.save()
        p.setClipRect(box)
        p.setBrush(Qt.NoBrush)
        for ink, width in ((QColor(0, 0, 0, 150), 3), (QColor(255, 255, 255, 220), 1)):
            p.setPen(QPen(ink, width))
            p.drawEllipse(shape) if pick["shape"] == "ellipse" else p.drawRect(shape)
        p.restore()
        p.setPen(QPen(QColor(0, 0, 0, 150), 1))
        p.setBrush(QColor(FG))
        p.drawEllipse(corner, 6 if hot else 5, 6 if hot else 5)

    def chip(self, p, x, y, words, kind, arg=None, on=False, icon=None):
        """Кнопка со значком и рамкой по ширине слова."""
        wide = QFontMetricsF(face(11.5, 600)).horizontalAdvance(words) + 36
        box = QRectF(x, y, wide, 24)
        hot = self.zone(box, kind, arg)
        p.setPen(QPen(QColor(FG if on else MUTE if hot else LINE), 1))
        p.setBrush(QColor(LINE) if on or hot else Qt.NoBrush)
        p.drawRoundedRect(box, 4, 4)
        art.sign(p, icon, QRectF(x + 9, y + 5.5, 13, 13), FG, 1.7)
        text(p, box.adjusted(27, 0, 0, 0), words, 11.5, FG, 600, align=LEFT)
        return x + wide + 6

    def pick_track(self, p, box, name, words, low, high, value):
        self.track(p, box, "pick:" + name, words, low, high, value, grade.PICK[name])

    def paint_pick(self, p, s, top, tall):
        pick, w = self.pick_of(s), self.width()
        cell = (w - 28 - 2 * 28) / 3
        xs = [14 + i * (cell + 28) for i in range(3)]
        for x, title in zip(xs, ("Какой цвет", "Какая область", "Что сделать")):
            text(p, QRectF(x, top, cell, 16), title, 11, MUTE, 800, align=LEFT)
        for x in xs[1:]:
            p.fillRect(QRectF(x - 14, top, 1, tall - 12), QColor(LINE))
        # цвет
        x = self.chip(p, xs[0], top + 24, "Пипетка", "dropper", on=self.picking, icon="cut:pipette")
        if pick["color"]:
            swatch = QRectF(x, top + 24, 24, 24)
            p.setPen(QPen(QColor(LINE), 1))
            p.setBrush(QColor(pick["color"]))
            p.drawRoundedRect(swatch, 4, 4)
            drop = QRectF(swatch.right() + 4, top + 24, 24, 24)
            if self.zone(drop, "nocolour"):
                p.fillRect(drop, QColor(LINE))
            art.sign(p, "x", drop.adjusted(6, 6, -6, -6), FG, 1.7)
            for n, (key, words, low, high) in enumerate(PICK_COLOUR):
                self.pick_track(p, QRectF(xs[0], top + 58 + n * 24, cell, 20), key, words, low, high, pick[key])
        else:
            text(p, QRectF(xs[0], top + 58, cell, 20), "Возьми цвет с кадра", 11, MUTE, 500, align=LEFT, elide=True)
        # область
        x = self.chip(p, xs[1], top + 24, "Круг", "shape", "ellipse", pick["shape"] == "ellipse", "cut:ellipse")
        self.chip(p, x, top + 24, "Прямоугольник", "shape", "rect", pick["shape"] == "rect", "cut:rect")
        if pick["shape"]:
            self.track(p, QRectF(xs[1], top + 58, cell, 20), "pick:edge", "Край", 0, 100, pick["edge"] * 100, 20)
            self.chip(p, xs[1], top + 86, "Наоборот", "invert", None, pick["invert"], "again")
        else:
            text(p, QRectF(xs[1], top + 58, cell, 20), "Без окна: весь кадр", 11, MUTE, 500, align=LEFT, elide=True)
        # что сделать
        if pick["color"] or pick["shape"]:
            for n, (key, words, low, high) in enumerate(PICK_DO):
                self.pick_track(p, QRectF(xs[2], top + 24 + n * 24, cell, 20), key, words, low, high, pick[key])
            x = self.chip(p, xs[2], top + 124, "Что выделено", "marked", None, self.show_pick, "eyeon")
            self.chip(p, x, top + 124, "Убрать", "unpick", None, False, "cut:undo")
        else:
            text(p, QRectF(xs[2], top + 24, cell, 20), "Сначала выбери цвет или окно", 11, MUTE, 500, align=LEFT, elide=True)

    def eyedrop(self, box, pos):
        image = self.source_frame
        self.picking = False
        if not image.isNull():
            x = min(image.width() - 1, max(0, int((pos.x() - box.left()) / box.width() * image.width())))
            y = min(image.height() - 1, max(0, int((pos.y() - box.top()) / box.height() * image.height())))
            self.set_pick(color=image.pixelColor(x, y).name().upper())

    def paint_wave(self, p, box):
        p.fillRect(box, QColor(WELL))
        if not self.wave.isNull():
            p.drawImage(box, self.wave)
        for k in (.25, .5, .75):
            p.fillRect(QRectF(box.left(), box.bottom() - k * box.height(), box.width(), 1), QColor(255, 255, 255, 22))

    def track_small(self, p, box, value):
        self.zone(box, "slider", ("mix", 0, 100, box.left() + 36, box.width() - 40))
        text(p, QRectF(box.left(), box.top(), 34, box.height()), "Сила", 11, MUTE, 500, align=LEFT)
        x, wide, mid = box.left() + 36, box.width() - 40, box.center().y()
        p.fillRect(QRectF(x, mid - .5, wide, 1), QColor(LINE))
        p.fillRect(QRectF(x, mid - 1, wide * value / 100, 2), QColor(MUTE))
        p.fillRect(QRectF(x + wide * value / 100 - 1.5, mid - 6, 3, 12), QColor(FG))

    def paint_wheels(self, p, s, top, tall):
        w = self.width()
        cell = w / 4
        rows = 3 if cell * 4 < 900 else 2                # ползунки под колёсами: в узком окне по два в ряд
        per = len(SLIDERS) // rows
        size = max(56, min(cell - 30, tall - 24 - 34 - rows * 22 - 6))
        for i, (name, note) in enumerate(WHEELS):
            cx = cell * i + cell / 2
            x, y, master = s["wheels"][i]
            text(p, QRectF(cx - 80, top, 160, 16), f"{name} · {note}", 11, MUTE, 600, align=Qt.AlignCenter)
            ring = QRectF(cx - size / 2, top + 20, size, size)
            hot = self.zone(ring, "wheel", i)
            p.setBrush(QColor(WELL))
            p.setPen(QPen(QColor(MUTE if hot else LINE), 1))
            p.drawEllipse(ring)
            for n, a in enumerate((0, -2.094, 2.094)):             # три тихие метки: где красный, зелёный, синий
                spot = ring.center() + QPointF(np.cos(a), np.sin(a)) * (size / 2 - 5)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(CHANNELS[n + 1][1]))
                p.drawEllipse(spot, 2, 2)
            p.setPen(QPen(QColor(LINE), 1))
            p.drawLine(QPointF(ring.center().x(), ring.top() + 10), QPointF(ring.center().x(), ring.bottom() - 10))
            p.drawLine(QPointF(ring.left() + 10, ring.center().y()), QPointF(ring.right() - 10, ring.center().y()))
            p.setPen(QPen(QColor(FG), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(ring.center() + QPointF(x, y) * (size / 2 - 7), 5, 5)
            jog = QRectF(cx - size / 2, ring.bottom() + 6, size, 12)
            self.zone(jog, "master", i)
            p.setPen(QPen(QColor(LINE), 1))
            shift = (master * 300) % 6
            at = jog.left() + shift
            while at < jog.right():
                p.drawLine(QPointF(at, jog.top() + 2), QPointF(at, jog.bottom() - 2))
                at += 6
            text(p, QRectF(cx - 40, jog.bottom() + 1, 80, 14), f"{1 + master:.2f}" if i == 2 else f"{master:+.2f}", 10.5, FG, 600, align=Qt.AlignCenter)
        start = top + tall - rows * 22 - 4
        wide = (w - 28 - (per - 1) * 24) / per
        for n, (key, words, lo, hi) in enumerate(SLIDERS):
            box = QRectF(14 + (n % per) * (wide + 24), start + (n // per) * 22, wide, 20)
            self.track(p, box, key, words, lo, hi, s[key], ZERO_OF[key])

    def paint_curves(self, p, s, top, tall):
        x = 14
        for i, (name, _) in enumerate(CHANNELS):
            x = self.word(p, x, top, name, "channel", i, self.channel == i)
        self.word(p, x + 8, top, "Выпрямить", "flat", icon="cut:undo")
        box = QRectF(14, top + 30, min(self.width() - 28, 720), tall - 40)
        self.zone(box, "curve", box)
        p.fillRect(box, QColor(WELL))
        for k in (1, 2, 3):
            p.fillRect(QRectF(box.left() + box.width() * k / 4, box.top(), 1, box.height()), QColor(LINE))
            p.fillRect(QRectF(box.left(), box.top() + box.height() * k / 4, box.width(), 1), QColor(LINE))
        table = grade.spline(s["curves"][self.channel])
        line = QPainterPath()
        for i, v in enumerate(table):
            spot = QPointF(box.left() + i / 255 * box.width(), box.bottom() - v * box.height())
            line.lineTo(spot) if i else line.moveTo(spot)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(CHANNELS[self.channel][1]), 1.6))
        p.drawPath(line)
        p.setBrush(QColor(CHANNELS[self.channel][1]))
        p.setPen(Qt.NoPen)
        for a, b in s["curves"][self.channel]:
            p.drawEllipse(QPointF(box.left() + a * box.width(), box.bottom() - b * box.height()), 4, 4)
        if self.width() - box.right() > 250:
            text(p, QRectF(box.right() + 18, box.top(), self.width() - box.right() - 30, 16), "Тяни точку, щелчок добавит новую.", 11, MUTE, 500, align=LEFT, elide=True)
            text(p, QRectF(box.right() + 18, box.top() + 18, self.width() - box.right() - 30, 16), "Двойной щелчок по точке уберёт.", 11, MUTE, 500, align=LEFT, elide=True)

    # --- мышь ------------------------------------------------------------------
    def under(self, pos):
        return next(((box, kind, arg) for box, kind, arg in reversed(self.zones) if box.contains(pos)), None)

    def mouseMoveEvent(self, event):
        if self.held:
            return self.drag(event.position())
        found = self.under(event.position())
        hot = (found[1], found[2]) if found else None
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def mousePressEvent(self, event):
        self.setFocus()
        found = self.under(event.position())
        if not found or event.button() != Qt.LeftButton:
            return
        box, kind, arg = found
        s = self.settings()
        if kind == "play":
            self.page.engine.toggle()
        elif kind == "scrub":
            self.held = kind, arg, box, event.position(), s
            self.drag(event.position())
        elif kind in ("wheel", "slider", "master", "window", "corner"):
            self.held = kind, arg, box, event.position(), s
            return self.drag(event.position())
        if kind == "curve":
            points = s["curves"][self.channel]
            x = (event.position().x() - box.left()) / box.width()
            y = (box.bottom() - event.position().y()) / box.height()
            at = next((i for i, (a, b) in enumerate(points) if abs(a - x) * box.width() < 10 and abs(b - y) * box.height() < 10), None)
            if at is None:
                if len(points) >= 16:
                    return
                points = [*points, [x, y]]
                at = len(points) - 1
                s["curves"] = [points if i == self.channel else c for i, c in enumerate(s["curves"])]
                self.save(s)
            self.held = kind, at, box, event.position(), s
        elif kind == "dropper":
            self.picking = not self.picking
        elif kind == "eyedrop":
            self.eyedrop(box, event.position())
        elif kind == "nocolour":
            self.set_pick(color="")
        elif kind == "shape":
            self.set_pick(shape="" if self.pick_of(s)["shape"] == arg else arg)
        elif kind == "invert":
            self.set_pick(invert=not self.pick_of(s)["invert"])
        elif kind == "marked":
            self.show_pick = not self.show_pick
        elif kind == "unpick":
            self.show_pick = False
            self.change("pick", {})
        elif kind == "cam":
            self.change("cam", arg)
        elif kind == "lut":
            self.change("lut", arg)
        elif kind == "addlut":
            self.ask_lut()
        elif kind == "tab":
            self.tab, self.picking = arg, False
        elif kind == "channel":
            self.channel = arg
        elif kind == "flat":
            s["curves"][self.channel] = grade.LINE
            self.save(s)
        elif kind == "reset":
            self.save({})
        elif kind == "before":
            self.bypass = True
        elif kind == "done":
            return self.close_studio()
        elif kind == "all":
            mine = self.clip().grade
            for other in self.page.project.clips:
                if other.kind in ("video", "image") and not self.page.project.locked(other):
                    other.grade = grade.clean(grade.full(mine)) if mine else {}
            self.page.commit(False)
            self.page.say("Цвет перенесён на все клипы")
        self.update()
        self.refresh()

    def drag(self, pos):
        kind, arg, box, start, before = self.held
        if kind == "scrub":
            clip = self.clip()
            part = max(0.0, min(.999, (pos.x() - arg[0]) / max(1.0, arg[1])))
            self.page.engine.seek(clip.start + part * clip.dur)
            return self.update()
        s = grade.full(self.settings())
        if kind == "window":
            was = self.pick_of(before)
            return self.set_pick(x=max(0.0, min(1.0, was["x"] + (pos.x() - start.x()) / arg.width())),
                                 y=max(0.0, min(1.0, was["y"] + (pos.y() - start.y()) / arg.height())))
        if kind == "corner":
            was = self.pick_of(before)
            return self.set_pick(w=max(.04, min(2.0, was["w"] + 2 * (pos.x() - start.x()) / arg.width())),
                                 h=max(.04, min(2.0, was["h"] + 2 * (pos.y() - start.y()) / arg.height())))
        if kind == "slider" and arg[0].startswith("pick:"):
            name, low, high, x, wide = arg
            value = round(low + max(0.0, min(1.0, (pos.x() - x) / max(1.0, wide))) * (high - low))
            name = name[5:]
            return self.set_pick(**{name: value / 100 if name == "edge" else value})
        if kind == "wheel":
            v = (pos - box.center()) / (box.width() / 2 - 7)
            far = max(1.0, (v.x() ** 2 + v.y() ** 2) ** .5)
            x, y = v.x() / far, v.y() / far
            s["wheels"][arg][:2] = [0.0 if abs(x) < .05 else x, 0.0 if abs(y) < .05 else y]
        elif kind == "master":
            s["wheels"][arg][2] = max(-.3, min(.3, before["wheels"][arg][2] + (pos.x() - start.x()) / 600))
        elif kind == "slider":
            name, low, high, x, wide = arg
            s[name] = round(low + max(0.0, min(1.0, (pos.x() - x) / max(1.0, wide))) * (high - low))
        else:
            points = s["curves"][self.channel]
            if arg < len(points):
                end = points[arg][0] in (0, 1)
                x = points[arg][0] if end else max(.01, min(.99, (pos.x() - box.left()) / box.width()))
                points = [list(q) for q in points]
                points[arg] = [x, max(0.0, min(1.0, (box.bottom() - pos.y()) / box.height()))]
                s["curves"] = [points if i == self.channel else c for i, c in enumerate(s["curves"])]
        self.save(s)

    def mouseReleaseEvent(self, _):
        self.held, self.bypass = None, False
        self.refresh()
        self.update()

    def mouseDoubleClickEvent(self, event):
        found = self.under(event.position())
        if not found:
            return
        box, kind, arg = found
        s = grade.full(self.settings())
        if kind in ("wheel", "master"):
            s["wheels"][arg] = [0.0, 0.0, 0.0] if kind == "wheel" else [*s["wheels"][arg][:2], 0.0]
        elif kind == "slider" and arg[0].startswith("pick:"):
            return self.set_pick(**{arg[0][5:]: grade.PICK[arg[0][5:]]})
        elif kind == "slider":
            s[arg[0]] = grade.ZERO[arg[0]]
        elif kind == "curve":
            x = (event.position().x() - box.left()) / box.width()
            points = s["curves"][self.channel]
            s["curves"] = [[q for q in points if q[0] in (0, 1) or abs(q[0] - x) * box.width() >= 10] if i == self.channel else c for i, c in enumerate(s["curves"])]
        else:
            return self.mousePressEvent(event)
        self.held = None
        self.save(s)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.picking:
            self.picking = False
            return self.refresh()
        if event.key() == Qt.Key_Escape:
            return self.close_studio()
        if event.key() == Qt.Key_Space:
            self.page.engine.toggle()
            return self.update()
        if event.modifiers() & Qt.ControlModifier:
            return super().keyPressEvent(event)          # отмена и сохранение работают; Delete и прочее клип под студией не трогают
        event.accept()

    def ask_lut(self):
        path, _ = QFileDialog.getOpenFileName(self, "Таблица цвета", "", "LUT (*.cube)")
        if not path:
            return
        try:
            self.change("lut", keep_lut(path))
        except (OSError, ValueError) as error:
            self.page.say(f"Не подошёл файл: {error}")


ZERO_OF = {"exposure": 0, "temp": 0, "tint": 0, "con": 0, "pivot": 44, "sat": 50}
