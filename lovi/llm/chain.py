"""Цепочка действий в разговоре по эталону, вариант «Нить».

Шаги идут сверху вниз: у каждого свой значок-иллюстрация, между ними нить, которая заливается
цветом программы по мере работы. Та же карточка показывает план до запуска (шаги можно снять),
ход работы, ошибку с выбором «Повторить / Пропустить / Стоп» и готовые файлы.
"""
import math
import os
import time
from urllib.parse import urlparse

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import clip, voiceparts
from ..parts import font
from ..showcase import glass_lens
from ..widgets import T, reduced_motion
from . import dots, glasscard, lens, skills
from .plaque import Files

WIDE = 460
WEB, SIZE, SOUND, STUDY, NOTES, VOICE, PHOTO, PDF = (
    "#2F80ED", "#F6AA28", "#20BFDF", "#7D67E9", "#B26CE5", "#35B675", "#EC6A8C", "#E5533D")
# действие → (короткое имя шага, значок, цвет шара). "lens:…" — значок из набора разговора
LOOKS = {
    "download": ("Скачать", "lens:load", WEB),
    "compress": ("Сжать", "size", SIZE),
    "convert": ("Конвертировать", "lens:swap", SOUND),
    "trim": ("Обрезать", "scissors", SOUND),
    "sound": ("Обработать звук", "wave", SOUND),
    "voice_style": ("Обработать голос", "wave", VOICE),
    "clean_voice": ("Почистить голос", "mic", VOICE),
    "pdf_marks": ("Оформить PDF", "doc", PDF),
    "remove_voice": ("Минусовка", "mic", VOICE),
    "analyze_audio": ("Анализ звука", "bars", STUDY),
    "piano_notes": ("Ноты", "piano", NOTES),
    "remove_background": ("Убрать фон", "layers", PHOTO),
    "upscale": ("Увеличить", "lens:fit", PHOTO),
    "erase_object": ("Стереть лишнее", "lens:rubber", PHOTO),
    "photo_filter": ("Фильтр", "drop", PHOTO),
    "photo_adjust": ("Цвет и свет", "eye", PHOTO),
    "vectorize": ("В вектор", "lens:shape", PHOTO),
    "fill_photo": ("Убрать объект", "lens:brush", PHOTO),
    "pdf_pages": ("Страницы PDF", "doc", PDF),
    "pdf_join": ("Склеить PDF", "layers", PDF),
    "pdf_split": ("Разделить PDF", "split", PDF),
    "pdf_rotate": ("Повернуть PDF", "lens:undo", PDF),
    "pack": ("Упаковать", "box", SIZE),
    "unpack": ("Распаковать", "box", SIZE),
    "make_qr": ("QR-код", "scan", STUDY),
    "disk_usage": ("Что занимает место", "lens:folder", STUDY),
    "record_screen": ("Запись экрана", "film", WEB),
    "metronome": ("Метроном", "note", NOTES),
    "metro_song": ("Темп песни", "speed", NOTES),
    "tuner": ("Тюнер", "strings", NOTES),
    "timer": ("Таймер", "speed", WEB),
    "hotkey": ("Сценарий", "star", STUDY),
    "to_phone": ("На телефон", "lens:send", WEB),
    "scan_document": ("Скан из фото", "scan", PDF),
    "video_edit": ("Собрать видео", "film", SOUND),
    "pdf_stamp": ("Подписать PDF", "lens:pencil", PDF),
    "pdf_password": ("Пароль на PDF", "doc", PDF),
    "pdf_ocr": ("Распознать скан", "scan", PDF),
    "doc_convert": ("Другой формат", "lens:swap", SIZE),
    "edit_document": ("Правки в документе", "lens:pencil", SIZE),
    "make_document": ("Собрать документ", "lens:compose", SIZE),
    "read_aloud": ("Прочитать вслух", "lens:speaker", VOICE),
    "transcribe": ("Речь в текст", "lens:text", VOICE),
    "cdr_export": ("Вектор из макета", "lens:shape", PHOTO),
    "photo_show": ("Показать фото", "lens:slides", PHOTO),
    "play_music": ("Включить музыку", "lens:music", NOTES),
    "track_card": ("Паспорт трека", "bars", STUDY),
    "trim_card": ("Обрезать", "scissors", SOUND),
    "torrent_status": ("Торрент", "lens:magnet", WEB),
    "card_control": ("Управление", "lens:play", NOTES),
    "app_settings": ("Настройки", "lens:auto", STUDY),
    "dictation": ("Диктовка", "mic", VOICE),
    "switch": ("Тумблер", "lens:play", NOTES),
}


def _lens_sign(p, name, rect, colour):
    lens.draw(p, name[5:], rect.center(), rect.width(), colour, 1.8)


def look(key):
    skill = skills.SKILLS.get(key)
    name, glyph, tone = LOOKS.get(key, (skill.title if skill else key, "star", None))
    if glyph.startswith("lens:"):
        voiceparts.EXTRA.setdefault(glyph, _lens_sign)
    return name, glyph, tone


def tip(key, args):
    """Подпись шага в плане: из настроек, если они ясны, иначе — что шаг делает."""
    args = args or {}
    if key == "download" and args.get("url"):
        host = urlparse(str(args["url"])).netloc.removeprefix("www.")
        return " · ".join(filter(None, (host, str(args.get("quality") or "")))) or "по ссылке"
    if key == "convert" and args.get("format"):
        return "в " + str(args["format"]).upper()
    if key == "compress" and args.get("target_mb"):
        return f"до {args['target_mb']:g} МБ" if isinstance(args["target_mb"], (int, float)) \
            else f"до {args['target_mb']} МБ"
    say = skills.SKILLS[key].say if key in skills.SKILLS else ""
    return say.split(" (")[0]


def count(n):
    word = "шаг" if n % 10 == 1 and n % 100 != 11 else \
        "шага" if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else "шагов"
    return f"{n} {word}"


def clock(seconds):
    seconds = round(seconds or 0)
    return f"{seconds // 60}:{seconds % 60:02d}"


def icon(name, colour, size=16):
    """Значок разговора как QIcon: для обычных кнопок-«фишек»."""
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    lens.draw(p, name, QPointF(size, size), size * 2, colour, 3.4)
    p.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


def switch(p, rect, t, focus=False):
    """Тумблер эталона: подложка светлее плашки, ручка — матовая линза."""
    p.save()
    p.setPen(QPen(QColor(T["fg"]), 1.5) if focus else Qt.NoPen)
    p.setBrush(clip.blend(voiceparts.fill().name(), T["ac"], min(max(t, 0.0), 1.0)))
    p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
    side = rect.height() - 6
    glass_lens(p, QRectF(rect.x() + 3 + (rect.width() - side - 6) * t, rect.y() + 3, side, side),
               side / 2)
    p.restore()


def tween(owner, start, end, ms, step, curve=QEasingCurve.OutCubic):
    move = QVariantAnimation(owner)
    move.setDuration(ms)
    move.setEasingCurve(curve)
    move.setStartValue(float(start))
    move.setEndValue(float(end))
    move.valueChanged.connect(lambda v: step(float(v)))
    move.start(QVariantAnimation.DeleteWhenStopped)
    return move


class Step(QWidget):
    """Строка шага: значок, нить к следующему шагу, название и подпись, справа — состояние."""

    BASE = 50

    def __init__(self, thread, index, key, args):
        super().__init__()
        self.thread, self.index, self.key, self.args = thread, index, key, args
        self.name, self.glyph, self.tone = look(key)
        self.state, self.share, self.took, self.out, self.error = "plan", 0.0, 0, "", ""
        self.on, self.knob, self.pop = True, 1.0, 1.0
        self.slack = 0.0    # 0 — нить натянута, 1 — провисла: шаг не вышел
        self.setFocusPolicy(Qt.NoFocus)
        self.acts = QWidget(self)   # «Повторить / Пропустить / Стоп» под шагом, который не вышел
        row = QHBoxLayout(self.acts)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        row.addWidget(lens.Capsule("Повторить", lambda: thread.act.emit("retry"), "ink", "retry"))
        row.addWidget(lens.Capsule("Пропустить", lambda: thread.act.emit("skip"), "", "skip"))
        row.addWidget(lens.Round("stop", "Остановить цепочку", lambda: thread.act.emit("stop"), 30, "glass"))
        self.acts.adjustSize()
        self.acts.hide()

    # --- состояние -----------------------------------------------------------------
    def set(self, state, share=None, took=None, out=None, error=None):
        if state == "done" and self.state != "done" and self.thread.live:
            self.pop = 0.0   # галочка всплывает с отскоком
            tween(self, 0, 1, 450, self.popped, QEasingCurve.OutBack)
        changed = state != self.state
        if changed and "err" in (state, self.state):
            goal = 1.0 if state == "err" else 0.0
            if self.thread.live and not reduced_motion():     # провисает мягко, натягивается с дрожью
                tween(self, self.slack, goal, 900 if goal else 700, self.sagged, QEasingCurve.OutElastic)
            else:
                self.slack = goal
        self.state = state
        for name, value in (("share", share), ("took", took), ("out", out), ("error", error)):
            if value is not None:
                setattr(self, name, value)
        self.acts.setVisible(state == "err")
        self.setToolTip(self.error if state == "err" else "")
        if changed:
            self.setFixedHeight(self.high())
            self.setCursor(Qt.PointingHandCursor if state in ("plan", "off") else Qt.ArrowCursor)
        self.update()

    def high(self):
        return self.BASE + (16 if self.state == "live" else 0) + (42 if self.state == "err" else 0)

    def popped(self, value):
        self.pop = value
        self.update()

    def sagged(self, value):
        self.slack = value
        self.update()

    def flip(self):
        self.on = not self.on
        tween(self, self.knob, 1.0 if self.on else 0.0, 220, self.slid)
        self.set("plan" if self.on else "off")
        self.thread.toggled()

    def slid(self, value):
        self.knob = value
        self.update()

    def mousePressEvent(self, event):
        if self.state in ("plan", "off") and self.thread.mode == "plan" and event.button() == Qt.LeftButton:
            self.flip()
        else:
            super().mousePressEvent(event)

    def resizeEvent(self, _):
        self.acts.move(48, self.BASE - 4)

    # --- рисунок -------------------------------------------------------------------
    def tip(self):
        if self.state == "live":
            return self.thread.caption or "Работаю"
        if self.state == "err":
            return self.error or "Не вышло"
        if self.state == "done":
            return self.out or "Готово"
        if self.state == "skip":
            return "Пропустил"
        if self.state == "stop":
            return "Остановил здесь"
        if self.state == "off" and self.thread.mode != "plan":
            return "Снят"
        return tip(self.key, self.args)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        box = QRectF(.75, .75, w - 1.5, h - 1.5)
        if self.state == "live":   # идущий шаг: светлая подложка и тонкий контур акцента
            back = voiceparts.fill()
            back.setAlphaF(.7)
            p.setPen(voiceparts.pick())
            p.setBrush(back)
            p.drawRoundedRect(box, 16, 16)
        elif self.state == "err":
            ring = QColor(T["bad"])
            ring.setAlphaF(.58)
            p.setPen(QPen(ring, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 16, 16)
        self.paint_rail(p, h)
        dim = self.state in ("wait", "off", "skip", "stop")
        p.save()
        if self.state == "done":   # сделанный шаг: зелёная галочка в кружке, а не бледный значок
            ok = QColor(T["ok"])
            ring = QColor(ok)
            ring.setAlphaF(.55)
            back = QColor(ok)
            back.setAlphaF(.16)
            p.setPen(QPen(ring, 1.5))
            p.setBrush(back)
            p.drawEllipse(QRectF(7, 9.5, 29, 29))
            p.setPen(QPen(ok, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline(QPolygonF([QPointF(15.5, 24), QPointF(19.5, 28), QPointF(27.5, 20)]))
        else:
            p.setOpacity(.5 if dim else 1.0)
            p.drawImage(QRectF(6, 8, 31, 31), voiceparts.badge(self.glyph, self.tone))
        p.restore()
        right = self.paint_right(p, w)
        title = font(13, False)
        title.setWeight(QFont.Medium)
        title.setStrikeOut(self.state == "off")
        p.setFont(title)
        p.setPen(QColor(T["fg" if not dim else "mu"]))
        room = max(40, right - 48 - 8)
        p.drawText(QRectF(48, 7, room, 19), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.name, Qt.ElideRight, room))
        p.setFont(font(12, False))
        p.setPen(QColor(T["bad"] if self.state == "err" else T["mu"]))
        words = self.tip()
        p.drawText(QRectF(48, 25, room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(words, Qt.ElideRight, room))
        if self.state == "live":
            self.paint_dots(p, QRectF(48, 47, min(276, w - 48 - 14), 12))
        p.end()

    def paint_rail(self, p, h):
        """Нить к соседям: сверху — дошла ли работа сюда, снизу — насколько шаг сделан."""
        x = 21.5
        reached = self.state not in ("plan", "off", "wait")
        p.setPen(Qt.NoPen)
        if self.index > 0:
            p.setBrush(QColor(T["ac"]) if reached else voiceparts.cool())
            p.drawRoundedRect(QRectF(x - 1, 0, 2, 6), 1, 1)
        if self.index < self.thread.last_index:
            top, end = 43.0, float(h)
            if abs(self.slack) > .01:
                return self.paint_slack(p, x, top, end)
            p.setBrush(voiceparts.cool())
            p.drawRoundedRect(QRectF(x - 1, top, 2, end - top), 1, 1)
            share = 1.0 if self.state in ("done", "skip") else self.share if self.state == "live" else 0.0
            if share > 0:
                p.setBrush(QColor(T["ac"]))
                p.drawRoundedRect(QRectF(x - 1, top, 2, (end - top) * share), 1, 1)
                if self.state == "live":   # мягкое свечение на конце заливки
                    glow = QColor(T["ac"])
                    glow.setAlphaF(.35)
                    p.setBrush(glow)
                    p.drawEllipse(QPointF(x, top + (end - top) * share), 4, 4)

    def paint_slack(self, p, x, top, end):
        """Нить без натяжения: дугой висит под шагом, который не вышел."""
        bend, high = 15 * self.slack, end - top
        line = QPainterPath(QPointF(x, top))
        line.cubicTo(QPointF(x + bend, top + high * .3), QPointF(x + bend, top + high * .72), QPointF(x, end))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(voiceparts.cool().darker(112), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(line)
        p.setPen(Qt.NoPen)

    def paint_right(self, p, w):
        """Правый край строки; возвращает, где он начинается."""
        if self.thread.mode == "plan":
            rect = QRectF(w - 56, 11, 46, 26)
            switch(p, rect, self.knob)
            return rect.left()
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        if self.state == "done":   # галочка уже слева, справа только время шага
            if self.took:
                p.setFont(font(12, False))
                p.setPen(QColor(T["mu"]))
                p.drawText(QRectF(w - 60, 13, 48, 21), Qt.AlignRight | Qt.AlignVCenter, clock(self.took))
            return w - 62
        if self.state == "live":
            p.drawText(QRectF(w - 60, 13, 48, 21), Qt.AlignRight | Qt.AlignVCenter,
                       f"{self.share * 100:.0f}%")
            return w - 62
        if self.state == "err":
            lens.draw(p, "close", QPointF(w - 22, 23.5), 18, T["bad"], 2.2)
            return w - 36
        if self.state == "skip":
            lens.draw(p, "skip", QPointF(w - 22, 23.5), 15, T["mu"], 1.8)
            return w - 36
        if self.state == "stop":
            lens.draw(p, "stop", QPointF(w - 22, 23.5), 15, T["mu"], 1.8)
            return w - 36
        return w - 12

    def paint_dots(self, p, rect):
        """Маленький «Рой» под идущим шагом: три ряда точек, по ним плывут тёплые облака."""
        t = time.monotonic() - self.thread.born
        step = 6.0
        columns, rows = int(rect.width() // step), 3
        blobs = [(x + rect.left(), y * .2 + rect.top() - 1, r * r * .9)
                 for x, y, r in dots.clouds(rect.width(), rect.height() * 5, t)]
        idle = QColor(T["fg"])
        idle.setAlpha(30)
        warm = QColor(T["ac"])
        p.setPen(Qt.NoPen)
        for i in range(columns):
            x = rect.left() + i * step + 2
            done = i / max(1, columns - 1) <= self.share
            for j in range(rows):
                y = rect.top() + j * step + 1
                level = min(1.0, sum(math.exp(-((bx - x) ** 2 + (by - y) ** 2) / max(spread, 1))
                                     for bx, by, spread in blobs))
                if done:
                    level = max(level, .35)
                if level < .08:
                    p.setBrush(idle)
                    p.drawEllipse(QPointF(x, y), .9, .9)
                else:
                    warm.setAlphaF(.25 + .75 * level)
                    p.setBrush(warm)
                    p.drawEllipse(QPointF(x, y), .9 + level * 1.3, .9 + level * 1.3)


class Head(QWidget):
    """Шапка: что происходит и подпись, справа стопка значков (когда свёрнуто) и стрелка."""

    def __init__(self, thread):
        super().__init__()
        self.thread = thread
        self.title = self.sub = ""
        self.setFixedHeight(40)
        self.fold = lens.Round("fold", "Свернуть", thread.toggle_fold, 30, "glass")
        self.fold.setParent(self)

    def say(self, title, sub):
        if (title, sub) != (self.title, self.sub):
            self.title, self.sub = title, sub
            self.update()

    def resizeEvent(self, _):
        self.fold.move(self.width() - 32, 5)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.thread.mode != "plan":
            self.thread.toggle_fold()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        room = self.width() - 44
        if not self.thread.open:   # свёрнуто: значки шагов внахлёст
            looks = [step for step in self.thread.steps if step.state != "off"][:5]
            x = self.width() - 40 - 22 - 14 * (len(looks) - 1)
            room = x - 8
            for step in looks:
                p.drawImage(QRectF(x, 9, 22, 22), voiceparts.badge(step.glyph, step.tone))
                x += 14
        head = font(14, False)
        head.setWeight(QFont.DemiBold)
        p.setFont(head)
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(2, 1, room, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.title, Qt.ElideRight, room))
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(2, 20, room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.sub, Qt.ElideRight, room))
        p.end()


class Thread(Files, QFrame):
    """Карточка цепочки. mode "plan" — план до запуска, "run" — работа и её итог."""

    chosen = Signal(dict)   # план: {"steps": [номера оставленных шагов]}
    edit = Signal()         # план: поправить словами
    act = Signal(str)       # шаг не вышел: "retry", "skip" или "stop"
    icons = True

    def __init__(self, made, compare=None, listen=None, disk_open=None, in_player=None):
        super().__init__()
        self.mode = "plan" if made.get("kind") == "ask" else "run"
        self.last, self.open, self.caption = made, True, ""
        self.live = False   # анимации состояний только у живой цепочки, не у открытой из истории
        self.born = time.monotonic()
        self.setObjectName("chainCard")
        self.setFixedWidth(WIDE)
        self.setAttribute(Qt.WA_StyledBackground, False)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 12, 14, 14)
        box.setSpacing(8)
        self.head = Head(self)
        box.addWidget(self.head)
        self.body = QWidget()
        lines = QVBoxLayout(self.body)
        lines.setContentsMargins(0, 2, 0, 0)
        lines.setSpacing(0)
        plan = made.get("steps") if self.mode == "plan" else made.get("plan")
        plan = plan or [[entry.get("key"), {}] for entry in made.get("chain", [])]
        self.steps = []
        for index, (key, args) in enumerate(plan):
            step = Step(self, index, key, args)
            step.setFixedHeight(step.high())
            self.steps.append(step)
            lines.addWidget(step)
        self.last_index = len(self.steps) - 1
        box.addWidget(self.body)
        self.foot = QWidget()
        foot = QHBoxLayout(self.foot)
        foot.setContentsMargins(2, 4, 0, 0)
        foot.setSpacing(8)
        web = any(key == "download" for key, _ in plan)
        note = QLabel("Всё на этом компьютере. Интернет только для загрузки." if web
                      else "Всё на этом компьютере.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        foot.addWidget(note, 1)
        self.go = lens.Capsule("Запустить", self.start, "ink", "play")
        foot.addWidget(self.go)
        foot.addWidget(lens.Round("pencil", "Поправить план словами", self.edit.emit, 30, "glass"))
        box.addWidget(self.foot)
        self.foot.setVisible(self.mode == "plan")
        self.files_setup(box, compare, listen, disk_open, in_player)
        self.tick = QTimer(self)   # «Рой» у идущего шага
        self.tick.setInterval(16)
        self.tick.timeout.connect(self.breathe)
        if self.mode == "plan":
            for index, step in enumerate(self.steps):
                picked = made.get("pick")
                step.on = picked is None or index in picked
                step.knob = 1.0 if step.on else 0.0
                step.set("plan" if step.on else "off")
            self.head.fold.hide()
            self.head.say(f"План · {count(len(self.steps))}", "Сними лишнее и запусти")
        else:
            self.show_made(made)
        self.live = True

    # --- план ----------------------------------------------------------------------
    def toggled(self):
        kept = sum(step.on for step in self.steps)
        self.go.setEnabled(kept > 0)
        self.head.say(f"План · {count(kept)}" if kept else "План пуст",
                      "Сними лишнее и запусти" if kept else "Включи хотя бы один шаг")

    def start(self):
        kept = [str(i) for i, step in enumerate(self.steps) if step.on]
        if not kept:
            return
        self.setEnabled(False)
        self.chosen.emit({"steps": kept})

    # --- работа --------------------------------------------------------------------
    def progress(self, share, caption="", made=None):
        made = made or self.last
        self.caption = caption.rstrip(" ·")
        self.sync(made)

    def show_made(self, made):
        self.last = made
        self.sync(made)
        state = made.get("state", "run")
        self.show_files(made, state, error=False)

    def sync(self, made):
        chain = made.get("chain") or []
        state = made.get("state", "run")
        at = made.get("at", -1)
        for index, step in enumerate(self.steps):
            entry = chain[index] if index < len(chain) else {}
            mark = entry.get("state", "wait")
            if mark == "live" and state != "run":
                mark = "stop" if state == "stop" else "err"
            share = made.get("step_share", 0.0) if index == at and mark == "live" else None
            step.set(mark, share=share, took=entry.get("took"), out=entry.get("out", ""),
                     error=entry.get("error") or (made.get("error", "") if mark == "err" else ""))
        running = state == "run" and any(step.state == "live" for step in self.steps)
        if running and not self.tick.isActive():
            self.tick.start()
        elif not running:
            self.tick.stop()
        self.head.say(*self.words(made))

    def words(self, made):
        state = made.get("state", "run")
        steps = [s for s in self.steps if s.state != "off"]
        number = len(steps)
        live = next((i for i, s in enumerate(steps) if s.state in ("live", "err")), -1)
        if state == "run":
            if live < 0:
                return f"Цепочка · {count(number)}", "Начинаю"
            return f"Шаг {live + 1} из {number} · {steps[live].name}", self.caption or "Работаю"
        if state == "fail":
            if live < 0:
                return "Не вышло", made.get("error", "")
            return f"Остановился на шаге {live + 1}", steps[live].error or "Шаг не вышел"
        if state == "stop":
            halted = next((s for s in steps if s.state == "stop"), None)
            return "Остановил", (f"Шаг «{halted.name}» и дальше не делал" if halted
                                 else "Готовое из прошлых шагов ниже")
        took = made.get("time", "")
        skipped = sum(s.state == "skip" for s in steps)
        sub = count(number - skipped) + (f", {skipped} пропущено" if skipped else "")
        from .plaque import DONE
        results = [DONE[s.key].lower() for s in steps if s.state == "done" and s.key in DONE][-2:]
        head = ("Готово: " + " и ".join(results)) if results else "Готово"
        return head, sub + (f" · {took}" if took else "") + " · всё на этом компьютере"

    def breathe(self):
        for step in self.steps:
            if step.state == "live":
                step.update()

    # --- сворачивание --------------------------------------------------------------
    def toggle_fold(self):
        self.open = not self.open
        self.head.fold.set(icon="fold" if self.open else "down")
        self.head.fold.setToolTip("Свернуть" if self.open else "Развернуть")
        full = sum(step.height() for step in self.steps) + 2
        if self.open:
            self.body.show()
        start = self.body.height() if self.body.isVisible() else 0
        tween(self, start, full if self.open else 0, 420, self.unfold)
        self.head.update()

    def unfold(self, value):
        self.body.setMaximumHeight(round(value))
        if value <= 0.5 and not self.open:
            self.body.hide()
        elif self.open and value >= sum(step.height() for step in self.steps):
            self.body.setMaximumHeight(16777215)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        glasscard.frame(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 24)
        p.end()
