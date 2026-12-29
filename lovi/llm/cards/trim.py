"""Обрезка в разговоре: кадры (или волна), несколько кусков ручками, одним файлом или по отдельности."""
import os
import subprocess

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter, QPainterPath, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QWidget

from ... import convert, toolwork
from ...widgets import T
from .. import lens
from . import kit
from .player import peaks

FRAMES = 9
LEAST = .5        # секунд: короче куска не бывает
HANDLE = 14


def frames(path, duration, cancelled):
    """Кадры по всей длине ролика (байты PNG)."""
    shots = []
    for i in range(FRAMES):
        if cancelled():
            raise toolwork.Cancelled()
        run = subprocess.run([convert.tool(), "-v", "error", "-nostdin", "-ss", f"{duration * (i + .5) / FRAMES:.2f}",
                              "-i", path, "-frames:v", "1", "-vf", "scale=-2:96", "-f", "image2pipe",
                              "-vcodec", "png", "-"], capture_output=True, timeout=60,
                             creationflags=convert.NO_WINDOW)
        shots.append(run.stdout)
    return shots


def cut(path, parts, joined, folder, info, progress, cancelled):
    """Вырезать куски [(начало, конец)]: по отдельности или одним файлом (точно, с перекодированием)."""
    if not joined or len(parts) == 1:
        made = []
        for n, (start, end) in enumerate(parts):
            made.append(toolwork.trim(path, start, end, folder, cancelled=cancelled,
                                      progress=lambda v, n=n: progress((n + v) / len(parts))))
        return made
    video, audio = bool(info["video"]), bool(info["audio"])
    graph, pads = [], ""
    for n, (start, end) in enumerate(parts):
        if video:
            graph.append(f"[0:v:0]trim={start:.3f}:{end:.3f},setpts=PTS-STARTPTS[v{n}]")
            pads += f"[v{n}]"
        if audio:
            graph.append(f"[0:a:0]atrim={start:.3f}:{end:.3f},asetpts=PTS-STARTPTS[a{n}]")
            pads += f"[a{n}]"
    graph.append(f"{pads}concat=n={len(parts)}:v={int(video)}:a={int(audio)}"
                 + ("[v]" if video else "") + ("[a]" if audio else ""))
    command = [convert.tool(), "-y", "-v", "error", "-nostdin", "-i", path, "-filter_complex", ";".join(graph)]
    if video:
        command += ["-map", "[v]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p"]
    if audio:
        command += ["-map", "[a]"]
    ext = "mp4" if video else os.path.splitext(path)[1].lower().lstrip(".") or "mp3"
    if ext not in ("mp4", "mp3", "wav", "flac", "m4a", "ogg", "opus"):
        ext = "mp3"
    target = convert.free_path(folder, toolwork._stem(path) + " — склейка", ext)
    part = toolwork.draft(folder, ext)
    try:
        convert.run_ffmpeg([*command, "-progress", "pipe:1", part], sum(b - a for a, b in parts),
                           progress, cancelled)
        os.replace(part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return [target]


class Strip(QWidget):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(74)
        self.setCursor(Qt.PointingHandCursor)
        self.duration = 0.0
        self.shots, self.levels = [], []
        self.parts, self.current, self.drag = [], 0, None
        self.head = None

    def x_of(self, seconds):
        return seconds / max(.001, self.duration) * self.width()

    def time_at(self, x):
        return max(0.0, min(self.duration, x / max(1, self.width()) * self.duration))

    def mousePressEvent(self, event):
        x = event.position().x()
        for index, (start, end) in enumerate(self.parts):
            left, right = self.x_of(start), self.x_of(end)
            if left - 6 <= x <= right + 6:
                self.current = index
                edge = 0 if x - left <= HANDLE else 1 if right - x <= HANDLE else None
                self.drag = (edge, self.time_at(x), [start, end])
                self.changed.emit()
                return self.update()

    def mouseMoveEvent(self, event):
        if not self.drag:
            return
        edge, origin, was = self.drag
        at = self.time_at(event.position().x())
        low = self.parts[self.current - 1][1] if self.current else 0.0
        high = self.parts[self.current + 1][0] if self.current + 1 < len(self.parts) else self.duration
        part = self.parts[self.current]
        if edge == 0:
            part[0] = max(low, min(at, part[1] - LEAST))
        elif edge == 1:
            part[1] = min(high, max(at, part[0] + LEAST))
        else:
            size = was[1] - was[0]
            part[0] = max(low, min(high - size, was[0] + at - origin))
            part[1] = part[0] + size
        self.changed.emit()
        self.update()

    def mouseReleaseEvent(self, _):
        self.drag = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(box, 14, 14)
        p.setClipPath(clip)
        p.fillRect(box, kit.cool())
        if self.shots:
            wide = self.width() / len(self.shots)
            for i, image in enumerate(self.shots):
                cell = QRectF(i * wide, 0, wide - 1, self.height())
                size = image.size().scaled(cell.size().toSize(), Qt.KeepAspectRatioByExpanding)
                p.save()
                p.setClipRect(cell, Qt.IntersectClip)
                p.drawImage(QRectF(cell.center().x() - size.width() / 2, cell.center().y() - size.height() / 2,
                                   size.width(), size.height()), image)
                p.restore()
        if self.levels:
            p.setPen(Qt.NoPen)
            step = self.width() / len(self.levels)
            tall, middle = (18, self.height() - 11) if self.shots else (60, self.height() / 2)
            if self.shots:
                p.fillRect(QRectF(0, self.height() - 22, self.width(), 22), QColor(0, 0, 0, 100))
            p.setBrush(QColor(255, 255, 255, 215) if self.shots else QColor(T["fg"]))
            for i, value in enumerate(self.levels):
                high = max(2.0, value * tall)
                p.drawRoundedRect(QRectF(i * step, middle - high / 2, step * .6, high), 1.5, 1.5)
        shade = QColor(0, 0, 0, 120) if self.shots else QColor(kit.cool().red(), kit.cool().green(),
                                                              kit.cool().blue(), 190)
        last = 0.0
        for start, end in [*self.parts, [self.duration, self.duration]]:
            p.fillRect(QRectF(self.x_of(last), 0, max(0.0, self.x_of(start) - self.x_of(last)), self.height()), shade)
            last = end
        for index, (start, end) in enumerate(self.parts):
            colour = QColor(T["ac"] if index == self.current else T["fg"])
            left, right = self.x_of(start), self.x_of(end)
            p.setPen(QPen(colour, 2.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(left + 1.2, 1.2, max(4.0, right - left - 2.4), self.height() - 2.4), 11, 11)
            p.setPen(Qt.NoPen)
            p.setBrush(colour)
            wide = min(HANDLE, max(4.0, (right - left) / 2))
            for x in (left, right - wide):
                p.drawRoundedRect(QRectF(x, 0, wide, self.height()), 7, 7)
                p.setBrush(QColor(T["bg"]))
                p.drawRoundedRect(QRectF(x + wide / 2 - 1.5, self.height() / 2 - 10, 3, 20), 1.5, 1.5)
                p.setBrush(colour)
        if self.head is not None:
            p.setPen(QPen(QColor("white"), 2))
            x = self.x_of(self.head)
            p.drawLine(QPointF(x, 0), QPointF(x, self.height()))


class TrimCard(kit.Card):
    def __init__(self, made, page, fresh):
        super().__init__("scissors", "Обрезка")
        self.made, self.page = made, page
        files = [f for f in made.get("files", []) if os.path.isfile(f)]
        self.path = files[0] if files else ""
        self.info, self.history, self.joined = None, [], bool(made.get("joined", True))
        self.player = self.output = None
        self.play_key = kit.Glyph("play", "Послушать выбранное", self.play)
        self.add_key = kit.Glyph("plus", "Ещё кусок", self.add)
        self.del_key = kit.Glyph("trash", "Убрать этот кусок", self.remove)
        self.undo_key = kit.Glyph("undo", "Отменить", self.undo)
        self.actions(self.play_key, self.add_key, self.del_key, self.undo_key)
        self.strip = Strip()
        self.strip.changed.connect(self.marks)
        self.strip.mousePressEvent = self.pressed
        self.body.addWidget(self.strip)
        self.span, self.total = kit.Elide("", 11, muted=True), kit.Elide("", 11, muted=True)
        self.total.setFixedWidth(210)
        row = self.row()
        row.addWidget(self.span, 1)
        row.addWidget(self.total)
        self.switch = kit.Switch([("one", "file", "Одним файлом"), ("many", "copy", "По отдельности")],
                                 "one" if self.joined else "many")
        self.switch.picked.connect(self.mode)
        self.cut_key = lens.Capsule("Обрезать", self.cut, "ink", "scissors")
        self.row(self.switch, None, self.cut_key)
        self.saved = kit.Saved(self.reveal)
        self.body.addWidget(self.saved)
        self.cutting = False
        self.enable(False)
        if not self.path:
            self.title.put("Файла больше нет")
            self.sub.put("его переместили или удалили")
            return
        self.title.put(os.path.basename(self.path))
        self.sub.put("Открываю…")
        path = self.path
        kit.background(self, lambda cancelled: convert.probe(path), self.probed)

    def enable(self, on):
        for key in (self.play_key, self.add_key, self.del_key, self.undo_key, self.cut_key):
            key.setEnabled(on)

    def probed(self, info, error):
        if not info or info["duration"] < 1:
            self.sub.put(error or "слишком короткий или не медиафайл")
            return
        self.info = info
        duration = self.strip.duration = info["duration"]
        saved = [list(p) for p in self.made.get("parts", []) if 0 <= p[0] < p[1] <= duration + .1]
        self.strip.parts = saved or [[duration * .1, duration * .9]]
        video = bool(info["video"])
        self.sub.put(kit.mmss(duration) + (" · видео" if video else " · звук"))
        self.enable(True)
        self.marks()
        if self.kept():                     # разговор открыли заново: уже сохранено, копия не нужна
            self.show_saved(fresh=False)
        path = self.path
        if video:
            kit.background(self, lambda c: frames(path, duration, c), self.shots)
        if info["audio"]:
            kit.background(self, lambda c: peaks(path, c), self.levels)

    def shots(self, result, error):
        images = [QImage.fromData(data) for data in result or [] if data]
        self.strip.shots = [i for i in images if not i.isNull()]
        self.strip.update()

    def levels(self, result, error):
        self.strip.levels = result or []
        self.strip.update()

    def pressed(self, event):
        before = [list(p) for p in self.strip.parts]
        Strip.mousePressEvent(self.strip, event)
        if self.strip.drag:
            self.remember(before)

    def remember(self, parts=None):
        self.history = (self.history + [parts or [list(p) for p in self.strip.parts]])[-30:]

    def marks(self):
        parts = self.strip.parts
        if not parts:
            return
        self.strip.current = min(self.strip.current, len(parts) - 1)
        start, end = parts[self.strip.current]
        self.span.put(f"Кусок {self.strip.current + 1}: {kit.mmss(start)} – {kit.mmss(end)}")
        self.total.put(f"Останется {kit.mmss(sum(b - a for a, b in parts))} · кусков: {len(parts)}")
        self.del_key.setEnabled(len(parts) > 1)
        self.made["parts"] = [[round(a, 2), round(b, 2)] for a, b in parts]
        self.follow_saved()

    def add(self):
        last, best = 0.0, (0.0, 0.0)
        for start, end in [*self.strip.parts, [self.strip.duration] * 2]:
            if start - last > best[1] - best[0]:
                best = (last, start)
            last = end
        gap = best[1] - best[0]
        if gap < LEAST * 2:
            return
        self.remember()
        new = [best[0] + gap * .2, best[0] + gap * .8]
        self.strip.parts = sorted([*self.strip.parts, new])
        self.strip.current = self.strip.parts.index(new)
        self.marks()
        self.strip.update()

    def remove(self):
        if len(self.strip.parts) > 1:
            self.remember()
            del self.strip.parts[self.strip.current]
            self.marks()
            self.strip.update()

    def undo(self):
        if self.history:
            self.strip.parts = self.history.pop()
            self.marks()
            self.strip.update()

    def mode(self, key):
        self.joined = self.made["joined"] = key == "one"
        self.follow_saved()

    # --- сохранено или ещё нет ---
    def wanted(self):
        """Что именно сейчас выбрано: по этому видно, сохраняли ли уже такое."""
        parts = [[round(a, 2), round(b, 2)] for a, b in self.strip.parts]
        return [parts, self.joined or len(parts) == 1]

    def kept(self):
        """Файлы, если ровно этот выбор уже сохранён и они на месте."""
        was = self.made.get("saved") or {}
        files = was.get("files") or []
        return files if was.get("what") == self.wanted() and all(map(os.path.isfile, files)) else []

    def show_saved(self, fresh=True):
        files = self.kept()
        name = os.path.basename(files[0]) if len(files) == 1 else f"Файлов: {len(files)}"
        folder = os.path.basename(os.path.dirname(files[0]))
        self.saved.tell("Готово, сохранено", f"{name} · папка «{folder}»", fresh=fresh)
        self.key("Сохранено", "check", "done")

    def follow_saved(self):
        """Подвинули ручку — это уже другой отрезок: кнопка снова режет, вернули — снова «Сохранено»."""
        if self.info is None or self.cutting:
            return
        if self.kept():
            if self.cut_key.kind != "done":
                self.show_saved(fresh=False)
        elif self.cut_key.kind == "done" or not self.saved.isHidden():
            self.saved.hide()
            self.key("Обрезать", "scissors", "ink")

    def key(self, text, icon, kind):
        self.cut_key.kind, self.cut_key.icon_name = kind, icon
        self.cut_key.setText(text)
        self.cut_key.update()

    def play(self):
        """Проиграть подряд только выбранные куски."""
        if self.player is None:
            self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
            self.player.setAudioOutput(self.output)
            self.player.setSource(QUrl.fromLocalFile(self.path))
            self.player.positionChanged.connect(self.moved)
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            return self.halt()
        self.player.setPosition(int(self.strip.parts[0][0] * 1000))
        self.player.play()
        self.play_key.set("pause")

    def halt(self):
        self.player.pause()
        self.play_key.set("play")
        self.strip.head = None
        self.strip.update()

    def moved(self, ms):
        if self.player.playbackState() != QMediaPlayer.PlayingState:
            return
        at = ms / 1000
        part = next((p for p in self.strip.parts if at < p[1]), None)
        if part is None:
            return self.halt()
        if at < part[0] - .15:
            return self.player.setPosition(int(part[0] * 1000))
        self.strip.head = at
        self.strip.update()

    def cut(self):
        if self.cutting:
            return
        if self.kept():                     # то же самое ещё раз: не плодим копии
            return self.saved.flash()
        self.cutting = True
        self.cut_key.setEnabled(False)
        self.saved.hide()
        self.key("Сохраняю…", "scissors", "ink")
        path, parts, joined, info = self.path, [list(p) for p in self.strip.parts], self.joined, self.info
        folder, what = self.page.out_folder(), self.wanted()
        kit.background(self, lambda c: cut(path, parts, joined, folder, info, lambda v: None, c),
                       lambda made, error: self.done(made, error, what))

    def done(self, made, error, what):
        self.cutting = False
        self.cut_key.setEnabled(True)
        if not made:
            self.key("Обрезать", "scissors", "ink")
            return self.saved.tell("Не сохранилось", error or "отменено", bad=True)
        self.made["out"] = made[0]
        self.made["saved"] = {"what": what, "files": made}
        getattr(self.page, "save_chats", lambda: None)()
        if self.kept():
            self.show_saved()
        else:                               # пока резали, ручку подвинули
            self.key("Обрезать", "scissors", "ink")
            self.saved.tell("Готово, сохранено", os.path.basename(made[0]))

    def reveal(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.made.get("out", ""))))
