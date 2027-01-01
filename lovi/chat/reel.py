"""Разбор видео: останавливаешь на кадре и пишешь, что не так. Уходят только замечания с таймкодами."""
import os
import subprocess

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from ..convert import AUDIO_TYPES as AUDIO
from ..lazynp import np
from ..studio import face, text
from ..toolbox import Work
from ..toolparts import painter
from ..voicelab import NO_WINDOW, ffmpeg
from ..widgets import T
from . import marks
from .sound import bars
from .draw import Round, appear, icon, mix, square

SIDE, TOP, ROW, LIMIT, LETTERS = 300, 52, 52, 30, 200


PEAKS = 140


def peaks(path):
    """Высоты волны 0..1: декодируем в моно и берём среднее по кускам."""
    result = subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", "4000",
                             "-f", "s16le", "-"], capture_output=True, creationflags=NO_WINDOW, timeout=120)
    sound = np.abs(np.frombuffer(result.stdout[:len(result.stdout) // 2 * 2], np.int16).astype(np.float32))
    if len(sound) < PEAKS:
        return None
    levels = [float(part.mean()) for part in np.array_split(sound, PEAKS)]
    top = max(levels) or 1.0
    return [max(.04, level / top) for level in levels]


def clock(seconds):
    seconds = int(max(0, seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def stamp(note):
    return clock(note["s"]) + (f"–{clock(note['e'])}" if note.get("e") else "")


class Screen(QObject):
    """Проигрыватель: отдаёт кадры картинками, чтобы поверх можно было рисовать."""
    changed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.player = self.sound = self.sink = None
        self.image, self.problem = None, ""

    def load(self, path, data=None):
        self.image, self.problem = None, ""
        if self.player is None:
            try:
                from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
                self.player, self.sound, self.sink = QMediaPlayer(self), QAudioOutput(self), QVideoSink(self)
                self.player.setAudioOutput(self.sound)
                self.player.setVideoSink(self.sink)
                self.sink.videoFrameChanged.connect(self.frame)
                self.player.positionChanged.connect(lambda _: self.changed.emit())
                self.player.durationChanged.connect(lambda _: self.changed.emit())
                self.player.playbackStateChanged.connect(lambda _: self.changed.emit())
                self.player.errorOccurred.connect(self.failed)
            except (ImportError, AttributeError, TypeError):
                self.problem = "Видео здесь не проигрывается, но таймкоды писать можно"
                return
        if data is None:
            self.player.setSource(QUrl.fromLocalFile(path))
        else:
            self.buffer = QBuffer(self)
            self.buffer.setData(QByteArray(data))
            self.buffer.open(QIODevice.ReadOnly)
            self.player.setSourceDevice(self.buffer, QUrl("voice.wav"))
        self.player.play()          # пауза сразу после старта: так появляется первый кадр
        self.player.pause()

    def frame(self, frame):
        image = frame.toImage()
        if not image.isNull():
            self.image = image
            self.changed.emit()

    def failed(self, *_):
        self.problem = "Этот формат не проигрывается. Открой файл снаружи и пиши таймкоды здесь"
        self.changed.emit()

    @property
    def length(self):
        return self.player.duration() / 1000 if self.player else 0.0

    @property
    def now(self):
        return self.player.position() / 1000 if self.player else 0.0

    @property
    def playing(self):
        return bool(self.player) and self.player.isPlaying()

    def play(self, on):
        if self.player:
            self.player.play() if on else self.player.pause()

    def seek(self, seconds):
        if self.player:
            self.player.setPosition(int(max(0.0, min(self.length, seconds)) * 1000))

    def unload(self):
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())
        self.image = None


class Reel(QWidget):
    def showEvent(self, event):
        appear(self)
        super().showEvent(event)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.page.field.setFocus()              # иначе фокус уезжает на случайную кнопку и она обводится

    def __init__(self, page):
        super().__init__(page)
        self.page, self.path, self.ref, self.pid = page, "", "", None
        self.notes, self.pick, self.spot, self.span = [], None, None, None
        self.drafts, self.scroll, self.dragged, self.held = {}, 0, None, 0.0
        self.screen = Screen(self)
        self.screen.changed.connect(self.refresh)
        self.audio, self.wave = False, []                  # звук: вместо кадра волна, она же дорожка
        self.work = Work(self)
        self.work.finished.connect(self.heard)
        self.setMouseTracking(True)
        self.field = QLineEdit(self)
        self.field.setAccessibleName("Замечание к видео")
        self.field.setMaxLength(LETTERS)
        self.field.setStyleSheet(f"QLineEdit {{ background: {marks.RAISE}; color: {marks.INK}; border: 1px solid {marks.HAIR}; "
                                 f"border-radius: 8px; padding: 0 12px; font-size: 13px; selection-background-color: {T['ac']}; }}")
        self.field.returnPressed.connect(self.add)
        self.field.textEdited.connect(self.typing)
        self.field.installEventFilter(self)
        self.play_btn = Round(self, "play", "Пуск и пауза (пробел)", self.toggle, 32, marks.RAISE, marks.INK)
        self.add_btn = Round(self, "plus", "Добавить замечание", self.add, 40, marks.RAISE, marks.INK)
        self.send_btn = Round(self, "up", "Отправить правки", self.send, 34, "ac", "on", "Отправить правки")
        self.shut = Round(self, "x", "Закрыть", self.close_, 30, marks.PANEL, marks.DIM)
        self.trash = Round(self, "trash", "Убрать замечание", self.remove, 26, marks.RAISE, marks.DIM)
        for button in (self.play_btn, self.add_btn, self.send_btn, self.shut, self.trash):
            button.corner = 8
        self.hide()

    # --- открыть и закрыть ---
    def present(self, pid, ref, path, existing=(), my_message=False, at=None, data=None):
        """path — файл; у голосового его нет, тогда data, а path — только подпись."""
        self.pid, self.ref, self.path = pid, ref, path
        self.audio = data is not None or path.lower().endswith(AUDIO)
        self.wave = []
        self.work.cancel()
        if data is not None:
            self.wave = bars(data, PEAKS)
        elif self.audio:
            self.work.start(lambda progress, cancelled: peaks(path))
        self.notes = [dict(n, mine=bool(n.get("mine")) == my_message, new=False) for n in existing]
        self.notes += [dict(n) for n in self.drafts.get(ref, ())]
        self.pick = self.spot = self.span = None
        self.scroll = 0
        self.field.clear()
        self.fill()
        self.show()
        self.raise_()
        if data is None:
            self.screen.load(path)
        else:
            self.screen.load(path, data)
        if at is not None:
            self.jump(at)
        self.arrange()
        self.setFocus()
        return True

    def heard(self, found, error, stopped):
        if not stopped:
            self.wave = found or [.25] * PEAKS
            self.update()

    def fill(self):
        self.setGeometry(self.page.rect().adjusted(8, 48, -8, -8))

    def fresh(self):
        return [n for n in self.notes if n.get("new")]

    def close_(self):
        self.drafts[self.ref] = self.fresh()
        self.screen.unload()
        self.hide()

    def send(self):
        if self.field.text().strip():
            self.add()
        if not self.fresh():
            return
        peer = self.page.engine.peers.get(self.pid)
        if not peer or not peer.online:
            return self.page.say("Отправить можно, когда он в сети")
        ready = sorted(self.notes, key=lambda n: n["s"])
        if self.page.engine.send_review(peer.id, self.ref, os.path.basename(self.path), ready):
            self.drafts.pop(self.ref, None)
            self.screen.unload()
            self.hide()
        self.page.reload()

    # --- замечания ---
    def moment(self):
        return self.span[0] if self.span else self.screen.now

    def typing(self, _):
        if self.screen.playing:               # начал писать: кадр замирает
            self.screen.play(False)

    def add(self):
        words = self.field.text().strip()
        if not words:
            return
        if len(self.notes) >= LIMIT:
            return self.page.say(f"Больше {LIMIT} замечаний за раз не отправить")
        note = {"s": round(self.moment(), 2), "t": words, "mine": True, "new": True, "done": False}
        if self.span and self.span[1] - self.span[0] >= .5:
            note["e"] = round(self.span[1], 2)
        if self.spot:
            note["x"], note["y"] = self.spot
        self.notes.append(note)
        self.notes.sort(key=lambda n: n["s"])
        self.pick, self.spot, self.span = None, None, None
        self.field.clear()
        self.arrange()

    def remove(self):
        if self.pick is not None and self.notes[self.pick].get("new"):
            del self.notes[self.pick]
            self.pick = None
            self.arrange()

    def jump(self, n):
        if 0 <= n < len(self.notes):
            self.pick, self.spot, self.span = n, None, None
            self.screen.play(False)
            self.screen.seek(self.notes[n]["s"])
            area = self.list_box()
            top = n * ROW
            self.scroll = int(max(min(self.scroll, top), top + ROW - area.height(), 0))
            self.arrange()

    def toggle(self):
        self.pick, self.spot, self.span = None, None, None
        self.screen.play(not self.screen.playing)
        self.arrange()

    # --- геометрия ---
    def stage(self):
        return QRectF(16, TOP, self.width() - SIDE - 32, self.height() - TOP - 112)

    def picture(self):
        stage, image = self.stage(), self.screen.image
        return marks.fit(stage, image) if image is not None else stage

    def track(self):
        stage = self.stage()
        if self.audio:                                     # у звука дорожка — сама волна
            return QRectF(stage.x() + 16, stage.center().y() - 2, stage.width() - 32, 4)
        return QRectF(stage.x() + 44, stage.bottom() + 26, stage.width() - 132, 4)

    def list_box(self):
        return QRectF(self.width() - SIDE, TOP + 24, SIDE, self.height() - TOP - 88)

    def rows(self):
        box = self.list_box()
        return [QRectF(box.x() + 1, box.y() + n * ROW - self.scroll, box.width() - 1, ROW)
                for n in range(len(self.notes))]

    def arrange(self):
        stage = self.stage()
        self.shut.move(self.width() - 40, 10)
        self.play_btn.move(int(stage.x()), int(stage.bottom() + 12))
        y = int(stage.bottom() + 58)
        self.field.setGeometry(int(stage.x()), y, int(stage.width() - 50), 40)
        self.add_btn.move(int(stage.right() - 40), y)
        self.send_btn.move(int(self.width() - 16 - self.send_btn.width()), self.height() - 52)
        self.send_btn.setVisible(bool(self.fresh()))
        own = self.pick is not None and self.pick < len(self.notes) and self.notes[self.pick].get("new")
        self.trash.setVisible(False)
        if own:
            row = self.rows()[self.pick]
            if self.list_box().contains(row.center()):
                self.trash.move(int(row.right() - 38), int(row.center().y() - 13))
                self.trash.setVisible(True)
        self.refresh()

    def refresh(self):
        self.play_btn.glyph = "pause" if self.screen.playing else "play"
        self.play_btn.update()
        where = f"{clock(self.span[0])}–{clock(self.span[1])}" if self.span else clock(self.screen.now)
        self.field.setPlaceholderText(f"{'Место отмечено · ' if self.spot else ''}Что поправить на {where}? Enter")
        self.update()

    def resizeEvent(self, _):
        self.arrange()

    # --- мышь и клавиши ---
    def seconds_at(self, x):
        track = self.track()
        return max(0.0, min(1.0, (x - track.x()) / track.width())) * self.screen.length

    def mousePressEvent(self, event):
        at = event.position()
        if event.button() != Qt.LeftButton:
            return
        if self.list_box().contains(at):
            for n, row in enumerate(self.rows()):
                if row.contains(at):
                    return self.jump(n)
            return
        track = self.track()
        if self.zone().contains(at) and self.screen.length:
            for n, note in enumerate(self.notes):
                x = track.x() + track.width() * note["s"] / self.screen.length
                if abs(at.x() - x) <= 7 and at.y() < (self.stage().y() + 34 if self.audio else track.y()):
                    return self.jump(n)
            self.screen.play(False)
            self.dragged = self.held = self.seconds_at(at.x())
            self.pick, self.span = None, None
            self.screen.seek(self.dragged)
            return self.arrange()
        picture = self.picture()
        if not self.audio and picture.contains(at):
            if self.screen.playing:
                return self.toggle()
            self.pick = None
            self.spot = ((at.x() - picture.x()) / picture.width(), (at.y() - picture.y()) / picture.height())
            self.field.setFocus()
            self.arrange()

    def zone(self):
        """Где по дорожке можно нажимать и тянуть."""
        return self.stage() if self.audio else self.track().adjusted(-6, -12, 6, 12)

    def mouseMoveEvent(self, event):
        at = event.position()
        if self.dragged is not None:                      # тянем по дорожке: получается отрезок
            to = self.seconds_at(at.x())
            self.span = tuple(sorted((self.dragged, to))) if abs(to - self.dragged) >= .5 else None
            self.screen.seek(to)
            return self.refresh()
        hot = self.list_box().contains(at) or self.zone().contains(at)
        self.setCursor(Qt.PointingHandCursor if hot else Qt.CrossCursor if self.picture().contains(at) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, _):
        if self.dragged is not None:
            self.dragged = None
            if self.span:
                self.screen.seek(self.span[0])
                self.field.setFocus()
            self.refresh()

    def wheelEvent(self, event):
        spare = max(0, len(self.notes) * ROW - int(self.list_box().height()))
        self.scroll = max(0, min(spare, self.scroll - event.angleDelta().y() // 2))
        self.arrange()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key_Escape:
            return self.close_()
        if key == Qt.Key_Space:
            return self.toggle()
        if key in (Qt.Key_Left, Qt.Key_Right):
            step = 5 if event.modifiers() & Qt.ShiftModifier else 1
            self.screen.seek(self.screen.now + (step if key == Qt.Key_Right else -step))
        elif key == Qt.Key_Delete:
            self.remove()

    def eventFilter(self, item, event):
        if item is self.field and event.type() == event.Type.KeyPress and event.key() == Qt.Key_Escape:
            if self.field.text():
                self.field.clear()
            else:
                self.setFocus()
            return True
        return super().eventFilter(item, event)

    # --- рисунок ---
    def shown(self, n, note):
        """Видна ли метка на текущем кадре."""
        if n == self.pick:
            return True
        return note["s"] - .25 <= self.screen.now <= note.get("e", note["s"] + 1.2)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(marks.PANEL))
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)
        icon(p, "wave" if self.audio else "film", square(25, 27, 20), T["ac"])
        text(p, QRectF(42, 10, 300, 18), "Разбор звука" if self.audio else "Разбор видео", 14, marks.INK, 800, align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(42, 29, self.width() - SIDE - 58, 14), os.path.basename(self.path), 11, marks.DIM, 500,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        stage, picture = self.stage(), self.picture()
        clip = QPainterPath()
        clip.addRoundedRect(stage, 8, 8)
        p.save()
        p.setClipPath(clip)
        p.fillRect(stage, QColor("#000000"))
        if self.audio:
            p.fillRect(stage, QColor(marks.RAISE))
        elif self.screen.image is not None:
            p.drawImage(picture, self.screen.image)
        else:
            text(p, stage.adjusted(30, 0, -30, 0), self.screen.problem or "Открываю видео…", 12, marks.DIM, 500)
        for n, note in enumerate(self.notes):
            if "x" in note and self.shown(n, note):
                at = QPointF(picture.x() + note["x"] * picture.width(), picture.y() + note["y"] * picture.height())
                marks.pin(p, at, n + 1, marks.MINE if note["mine"] else marks.THEIRS, 24)
        if self.spot:
            at = QPointF(picture.x() + self.spot[0] * picture.width(), picture.y() + self.spot[1] * picture.height())
            p.setPen(QPen(QColor(marks.MINE), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(square(at.x(), at.y(), 34), 6, 6)
            marks.pin(p, at, len(self.notes) + 1, marks.MINE, 22)
        showing = next((n for n, note in enumerate(self.notes) if self.shown(n, note)), None)
        if self.pick is not None or (showing is not None and self.screen.playing):
            self.caption(p, self.pick if self.pick is not None else showing, stage)
        p.restore()
        if self.audio:
            self.waveform(p)
        else:
            self.timeline(p)
        self.side(p)
        p.end()

    def caption(self, p, n, stage):
        """Замечание внизу кадра, как субтитр."""
        from .view import lines
        note = self.notes[n]
        body = lines(note["t"], face(13, 600), min(440, int(stage.width() - 72)))
        wide, high = body[1] + 32, body[2] + 14
        box = QRectF(stage.center().x() - wide / 2, stage.bottom() - high - 14, wide, high)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 185))
        p.drawRoundedRect(box, 6, 6)
        p.setPen(QColor("#FFFFFF"))
        for layout, top in body[0]:
            layout.draw(p, QPointF(box.x() + 16, box.y() + 7 + top))

    def waveform(self, p):
        """Волна во весь кадр: сыгранное светлее, замечания — черты сверху донизу, отрезок — подсветка."""
        stage, track, length = self.stage(), self.track(), self.screen.length

        def place(seconds):
            return track.x() + track.width() * min(1.0, seconds / length)

        top, bottom = stage.y() + 34, stage.bottom() - 70
        p.setPen(Qt.NoPen)
        spans = [(n["s"], n["e"], n["mine"], .22) for n in self.notes if n.get("e")] if length else []
        if self.span and length:
            spans.append((*self.span, True, .38))
        for start, end, mine, strength in spans:
            tone = QColor(marks.MINE if mine else marks.THEIRS)
            tone.setAlphaF(strength)
            p.setBrush(tone)
            p.drawRect(QRectF(place(start), top, max(2.0, place(end) - place(start)), bottom - top))
        levels = self.wave or [.06] * PEAKS
        step = track.width() / len(levels)
        played = self.screen.now / length if length else 0
        for i, level in enumerate(levels):
            high = 3 + level * (bottom - top - 40)
            p.setBrush(QColor(marks.INK if i / len(levels) < played else "#4A433C"))
            p.drawRoundedRect(QRectF(track.x() + i * step, (top + bottom) / 2 - high / 2, max(1.5, step - 1.5), high), 1, 1)
        if length:
            for n, note in enumerate(self.notes):
                x, tone = place(note["s"]), marks.MINE if note["mine"] else marks.THEIRS
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(tone))
                p.drawRect(QRectF(x - .5, top - 4, 1 if n != self.pick else 2, bottom - top + 4))
                marks.pin(p, QPointF(x, top - 12), n + 1, tone, 22 if n == self.pick else 18)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRect(QRectF(place(self.screen.now) - 1, top, 2, bottom - top))
        if not self.wave:
            text(p, QRectF(stage.x(), bottom + 2, stage.width(), 16), "Рисую волну…", 11, marks.DIM, 500)
        clock_text = f"{clock(self.screen.now)} / {clock(length)}"
        text(p, QRectF(stage.x(), stage.bottom() + 16, stage.width() - 4, 20), clock_text, 12, marks.DIM, 700,
             align=Qt.AlignRight | Qt.AlignVCenter)

    def timeline(self, p):
        """Тонкая дорожка: замечание — короткая черта, отрезок — полоса над ней."""
        track, length = self.track(), self.screen.length
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(marks.HAIR))
        p.drawRoundedRect(track, 2, 2)
        text(p, QRectF(track.right() + 12, track.center().y() - 10, 80, 20), f"{clock(self.screen.now)} / {clock(length)}",
             11, marks.DIM, 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        if not length:
            return

        def place(seconds):
            return track.x() + track.width() * min(1.0, seconds / length)

        p.setBrush(QColor(marks.INK))
        p.drawRoundedRect(QRectF(track.x(), track.y(), max(2.0, place(self.screen.now) - track.x()), 4), 2, 2)
        spans = [(n["s"], n["e"], n["mine"], .45) for n in self.notes if n.get("e")]
        if self.span:
            spans.append((*self.span, True, .7))
        for start, end, mine, strength in spans:
            tone = QColor(marks.MINE if mine else marks.THEIRS)
            tone.setAlphaF(strength)
            p.setBrush(tone)
            p.drawRect(QRectF(place(start), track.y() - 4, max(2.0, place(end) - place(start)), 12))
        for n, note in enumerate(self.notes):
            on = n == self.pick
            x = place(note["s"])
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(marks.MINE if note["mine"] else marks.THEIRS))
            p.drawRect(QRectF(x - 1, track.y() - (9 if on else 6), 2, 16 if on else 12))
            text(p, QRectF(x - 12, track.y() - 22, 24, 12), str(n + 1), 9, marks.INK if on else marks.DIM, 800)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(place(self.screen.now) - 1.5, track.center().y() - 9, 3, 18), 1.5, 1.5)

    def side(self, p):
        """Список: таймкод колонкой, текст рядом, между строками волосяные линии."""
        left = self.width() - SIDE
        p.setPen(QPen(QColor(marks.HAIR), 1))
        p.drawLine(QPointF(left + .5, TOP), QPointF(left + .5, self.height()))
        p.drawLine(QPointF(left, self.height() - 64.5), QPointF(self.width(), self.height() - 64.5))
        text(p, QRectF(left + 16, TOP, 200, 18), f"ЗАМЕЧАНИЯ  {len(self.notes)}", 10, marks.DIM, 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        if not self.notes:
            text(p, QRectF(left, TOP + 110, SIDE, 18), "Пока без замечаний", 12, marks.INK, 700)
            text(p, QRectF(left, TOP + 130, SIDE, 16), "Останови на нужном месте и пиши", 11, marks.DIM, 500)
            return
        p.save()
        p.setClipRect(self.list_box())
        for n, (note, row) in enumerate(zip(self.notes, self.rows())):
            tone = marks.MINE if note["mine"] else marks.THEIRS
            own = n == self.pick and note.get("new")
            p.setPen(Qt.NoPen)
            if n == self.pick:
                p.setBrush(QColor(marks.RAISE))
                p.drawRect(row)
                p.setBrush(QColor(tone))
                p.drawRect(QRectF(row.x(), row.y(), 2, row.height()))
            p.setBrush(QColor(marks.HAIR))
            p.drawRect(QRectF(row.x() + 16, row.bottom() - 1, row.width() - 16, 1))
            text(p, QRectF(row.x() + 15, row.y() + 9, 58, 16), clock(note["s"]), 12, tone, 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
            under = f"до {clock(note['e'])}" if note.get("e") else f"№ {n + 1}"
            text(p, QRectF(row.x() + 15, row.y() + 27, 58, 14), "✓ готово" if note.get("done") else under, 10,
                 T["ok"] if note.get("done") else marks.DIM, 600, align=Qt.AlignLeft | Qt.AlignVCenter)
            from .view import lines
            body = lines(note["t"], face(12, 500), row.width() - (124 if own else 88))
            p.setPen(QColor(marks.DIM if note.get("done") else marks.INK))
            p.save()
            p.setClipRect(row.adjusted(0, 0, 0, -1), Qt.IntersectClip)
            top = max(7.0, (row.height() - min(body[2], 36)) / 2)
            for layout, at in body[0]:
                layout.draw(p, QPointF(row.x() + 76, row.y() + top + at))
            p.restore()
        p.restore()


# --- пузырь в переписке ----------------------------------------------------
WIDE, SHOWN = 288.0, 4


def sounds(message):
    name = message.get("name", "")
    return name == "Голосовое" or name.lower().endswith(AUDIO)


def measure(talk, item, message):
    every = (message["id"], "all") in talk.unfolded
    rows = message["items"] if every else message["items"][:SHOWN]
    from .view import lines
    laid = [lines(note["t"], face(12, 600), WIDE - 118) for note in rows]
    more = len(message["items"]) - SHOWN
    item["review"] = laid, more
    return WIDE, 74 + sum(max(30.0, body[2] + 12) + 2 for body in laid) + (28 if more > 0 else 0) + 20


def paint(talk, p, item, box):
    message, mid, me = item["m"], item["m"]["id"], item["m"]["me"]
    laid, more = item["review"]
    notes = message["items"]
    done = sum(note["done"] for note in notes)
    badge = QRectF(box.x() + 12, box.y() + 12, 32, 32)
    p.setPen(Qt.NoPen)
    p.setBrush(mix(T["card"], T["ac"], .18))
    p.drawRoundedRect(badge, 11, 11)
    icon(p, "play", square(badge.center().x() + 1, badge.center().y(), 15), T["ac"], 2.2, True)
    text(p, QRectF(box.x() + 52, box.y() + 11, box.width() - 64, 18), "Правки по звуку" if sounds(message) else "Правки по видео", 13, T["fg"], 800,
         align=Qt.AlignLeft | Qt.AlignVCenter)
    note = "Всё исправлено 🎉" if done == len(notes) else f"{message['name']} · {done} из {len(notes)}"
    text(p, QRectF(box.x() + 52, box.y() + 29, box.width() - 64, 16), note, 11, T["ok"] if done == len(notes) else T["mu"],
         600, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
    talk.hits.append((QRectF(box.x(), box.y(), box.width(), 50), "reel", mid, ""))
    strip = QRectF(box.x() + 16, box.y() + 56, box.width() - 32, 5)
    p.setPen(Qt.NoPen)
    p.setBrush(mix(T["card"], T["mu"], .22))
    p.drawRoundedRect(strip, 2.5, 2.5)
    last = max(1.0, max(n.get("e", n["s"]) for n in notes) * 1.08)
    for entry in notes:
        tone = QColor(T["ok"] if entry["done"] else marks.colour(entry, me))
        p.setBrush(tone)
        x = strip.x() + strip.width() * entry["s"] / last
        wide = max(9.0, strip.width() * (entry.get("e", entry["s"]) - entry["s"]) / last)
        p.drawRoundedRect(QRectF(min(x, strip.right() - wide), strip.y() - 2, wide, 9), 4.5, 4.5)
    y = box.y() + 72
    for n, (entry, body) in enumerate(zip(notes, laid)):
        high = max(30.0, body[2] + 12)
        line = QRectF(box.x() + 6, y, box.width() - 12, high)
        if line.contains(talk.mouse):
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .10))
            p.drawRoundedRect(line, 10, 10)
        tone = marks.colour(entry, me)
        chip = QRectF(box.x() + 12, y + high / 2 - 10, 58, 20)
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], tone, .18))
        p.drawRoundedRect(chip, 10, 10)
        text(p, chip, clock(entry["s"]) + ("+" if entry.get("e") else ""), 11, tone, 900)
        p.setPen(QColor(T["mu"] if entry["done"] else T["fg"]))
        for layout, top in body[0]:
            layout.draw(p, QPointF(box.x() + 78, y + (high - body[2]) / 2 + top))
        tick = QRectF(box.right() - 32, y + high / 2 - 9, 18, 18)
        size = talk.pop((mid, n), entry["done"])
        tick = square(tick.center().x(), tick.center().y(), 18 * size)
        if entry["done"]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok"]))
            p.drawRoundedRect(tick, 6, 6)
            icon(p, "check", square(tick.center().x(), tick.center().y(), 13), "#FFFFFF", 3)
        else:
            p.setPen(QPen(mix(T["card"], T["mu"], .75), 1.6))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(tick, 6, 6)
        talk.hits.append((line, "reel", mid, str(n)))
        talk.hits.append((tick.adjusted(-6, -6, 6, 6), "tick", mid, str(n)))
        y += high + 2
    if more > 0:
        line = QRectF(box.x() + 8, y, box.width() - 16, 24)
        every = (mid, "all") in talk.unfolded
        text(p, line, "Свернуть" if every else f"Ещё замечания: {more}", 11, T["ac"], 800)
        talk.hits.append((line, "marks_all", mid, ""))
