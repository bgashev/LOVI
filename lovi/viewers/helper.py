"""Помощники плеера: слова с подсветкой, расслышанные субтитры, главы и отметки, кадр под мышью на перемотке,
повтор отрезка, пропуск тишины, одинаковая громкость, таймер сна. Сам плеер — в player.py."""
import math
import os
import threading
import time
from collections import OrderedDict

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainterPath
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QFileDialog, QVBoxLayout, QWidget

from .. import pace
from ..llm import lens
from ..parts import font
from ..playlist import clock
from ..prefs.kit import SwitchRow
from ..toolbox import Work
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T, reduced_motion
from . import blank, listen
from .capsule import plate
from .stage import Fader, alpha, link
from .. import journal

FADE_OUT = 20.0         # столько секунд таймер сна плавно убирает звук
FOLLOW = 4.0            # крутил слова сам — столько секунд не возвращаем к поющейся строке


def big(size, weight=QFont.Bold):
    item = QFont(DISPLAY)
    item.setPixelSize(size)
    item.setWeight(weight)
    return item


class Words(QWidget):
    """Слова песни или речи: звучащая строка яркая, слова в ней загораются по очереди. Нажал на строку — плеер там."""
    seek = Signal(int)

    def __init__(self):
        super().__init__()
        self.lines, self.now, self.hot, self.speech = None, -1, -1, False
        self.ms, self.scroll, self.goal, self.touched, self.stamp = 0, 0.0, 0.0, -10.0, 0.0
        self.laid, self.wide, self.glow = [], 0, {}
        self.caption, self.share, self.bad = "", None, False      # что написать, пока слов нет; ход работы; не вышло
        self.alive = QTimer(self)                   # сценка живая, только пока её видно
        self.alive.setInterval(33)
        self.alive.timeout.connect(self.breathe)
        self.setMouseTracking(True)
        self.setAccessibleName("Слова")
        self.motion = QTimer(self)
        self.motion.setTimerType(Qt.PreciseTimer)
        pace.tune(self.motion)
        self.motion.timeout.connect(self.step)

    def show_lines(self, lines, caption=""):
        self.lines, self.caption, self.share, self.bad = lines, caption, None, bool(caption)
        if not lines and self.isVisible():
            self.alive.start()
        self.now, self.scroll, self.goal, self.wide, self.glow = -1, 0.0, 0.0, 0, {}
        self.update()

    def breathe(self):
        if self.lines or not self.isVisible() or reduced_motion():
            return self.alive.stop()
        self.update()

    def showEvent(self, _):
        if not self.lines:
            self.alive.start()

    def tell(self, share, caption):
        self.bad = False
        self.share, self.caption = share, caption
        self.update()

    # --- раскладка ---
    def lay(self):
        """[(строка, верх, высота, [(кусок, x, y, номер слова)])]: переносим сами, чтобы красить по словам."""
        if self.wide == self.width() and self.laid:
            return
        self.wide, self.laid, y = self.width(), [], 8.0
        size = 15 if self.speech else 17
        metrics_font = big(size)
        from PySide6.QtGui import QFontMetricsF
        m = QFontMetricsF(metrics_font)
        gap, high = m.horizontalAdvance(" "), size * 1.32
        for n, (_, _, text, _) in enumerate(self.lines.rows if self.lines else ()):
            x, top, bits, k = 0.0, y, [], 0
            for word in text.split():
                wide = m.horizontalAdvance(word)
                if x and x + wide > self.width() - 14:
                    x, y = 0.0, y + high
                bits.append((word, x, y, k))
                x += wide + gap
                k += 1
            y += high
            self.laid.append((n, top, y - top, bits))
            y += 12 if text else 4
        self.tall, self.face_, self.high = y, metrics_font, high

    def far(self):
        return max(0.0, getattr(self, "tall", 0) + 40 - self.height())

    def aim(self):
        if 0 <= self.now < len(self.laid):
            _, top, high, _ = self.laid[self.now]
            self.goal = max(0.0, min(self.far(), top + high / 2 - self.height() * .38))

    def moved(self, ms):
        """Плеер сообщает время: переходим к строке."""
        self.ms = ms
        if not self.lines or not self.lines.timed or not self.isVisible():
            return
        now = self.lines.index(ms)
        self.lay()
        if now != self.now:
            self.now = now
            if time.monotonic() - self.touched > FOLLOW:
                self.aim()
            if reduced_motion():
                self.scroll, self.glow = self.goal, {now: 1.0}
            else:
                self.run()
        self.update()

    def run(self):
        if not self.motion.isActive():
            self.stamp = time.monotonic()
            self.motion.start()

    def step(self):
        now = time.monotonic()
        part, self.stamp = 1 - math.exp(-9 * min(.05, now - self.stamp)), now
        self.scroll += (self.goal - self.scroll) * part
        busy = abs(self.goal - self.scroll) > .3
        for key in {*self.glow, self.now}:
            to = 1.0 if key == self.now else 0.0
            value = self.glow.get(key, 0.0)
            value += (to - value) * part
            if abs(to - value) < .01:
                value = to
            else:
                busy = True
            self.glow[key] = value
            if not value:
                self.glow.pop(key)
        if not busy:
            self.scroll = self.goal
            self.motion.stop()
        self.update()

    # --- мышь ---
    def row_at(self, y):
        y += self.scroll
        return next((n for n, top, high, _ in self.laid if top - 5 <= y < top + high + 6), -1)

    def wheelEvent(self, event):
        self.touched = time.monotonic()
        self.goal = max(0.0, min(self.far(), self.goal - event.angleDelta().y() * .7))
        self.scroll = self.goal if reduced_motion() else self.scroll
        self.run()

    def mouseMoveEvent(self, event):
        hot = self.row_at(event.position().y()) if self.lines and self.lines.timed else -1
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot >= 0 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = -1
        self.update()

    def mousePressEvent(self, event):
        n = self.row_at(event.position().y()) if self.lines and self.lines.timed else -1
        if event.button() == Qt.LeftButton and n >= 0:
            self.touched = -10.0
            self.seek.emit(self.lines.rows[n][0])

    def resizeEvent(self, _):
        self.wide = 0

    def paintEvent(self, _):
        p = painter(self)
        if not self.lines:
            box = QRectF(self.rect())
            if self.share is not None:
                return blank.draw(p, box, "words", f"{self.caption} · {round(self.share * 100)}%",
                                  "Можно слушать дальше: слова появятся здесь сами", (), self.share)
            title = self.caption if self.bad else "Речь станет субтитрами" if self.speech else "Слов пока нет"
            return blank.draw(p, box, "words", title, "Попробуй ещё раз" if self.bad else "Послушаю и запишу, что говорят" if self.speech
                              else "Рядом с песней их не нашлось. Послушаю её сам и запишу",
                              (("text", "Строки загораются вместе с голосом"), ("press", "Нажал на строку, и песня там"),
                               ("lock", "Всё на этом компьютере")))
        self.lay()
        p.setFont(self.face_)
        ground = p.fontMetrics().ascent() + (self.high - p.fontMetrics().height()) / 2
        for n, top, high, bits in self.laid:
            y = top - self.scroll
            if y > self.height() or y + high < 0:
                continue
            edge = min(1.0, max(0.0, (y + high) / 34), max(0.0, (self.height() - y) / 60))      # края тают
            glow = self.glow.get(n, 0.0)
            row = self.lines.rows[n]
            plain = not self.lines.timed
            for word, x, at, k in bits:
                lit = glow
                if glow and row[3] and len(row[3]) == len(bits):
                    lit = glow * max(0.0, min(1.0, (self.ms - row[3][k][1] + 90) / 180))
                tone = .82 if plain else .34 + .2 * (n == self.hot) + (.24 * glow) + (.66 - .24 * glow) * lit
                p.setPen(alpha("fg", round(255 * edge * min(1.0, tone))))
                p.drawText(QPointF(x, at - self.scroll + ground), word)


class Places(QWidget):
    """Главы файла и отметки человека одним списком: нажал — плеер там."""
    seek = Signal(int)
    drop = Signal(int)
    HIGH = 44

    def __init__(self):
        super().__init__()
        self.rows, self.now, self.hot, self.bin, self.scroll = [], -1, -1, False, 0.0
        self.setMouseTracking(True)
        self.setAccessibleName("Главы и отметки")
        self.alive = QTimer(self)
        self.alive.setInterval(33)
        self.alive.timeout.connect(self.breathe)

    def breathe(self):
        if self.rows or not self.isVisible() or reduced_motion():
            return self.alive.stop()
        self.update()

    def showEvent(self, _):
        if not self.rows:
            self.alive.start()

    def fill(self, rows):
        """rows: [(мс, название, отметка ли)]"""
        if not rows and self.isVisible():
            self.alive.start()
        self.rows, self.now = sorted(rows), -1
        self.update()

    def moved(self, ms):
        now = max((n for n, row in enumerate(self.rows) if row[0] <= ms + 200), default=-1)
        if now != self.now:
            self.now = now
            self.update()

    def far(self):
        return max(0, len(self.rows) * self.HIGH - self.height())

    def wheelEvent(self, event):
        if self.coast is None:
            from ..coast import Coast
            self.coast = Coast(self, lambda: self.scroll, self.slide_to, lambda: (0, self.far()))
        self.coast.wheel(event, 96)

    coast = None

    def slide_to(self, value):
        self.scroll = value
        self.update()

    def spot(self, point):
        n = int((point.y() + self.scroll) // self.HIGH)
        n = n if 0 <= n < len(self.rows) else -1
        return n, n >= 0 and self.rows[n][2] and point.x() > self.width() - 38

    def mouseMoveEvent(self, event):
        found = self.spot(event.position())
        if found != (self.hot, self.bin):
            self.hot, self.bin = found
            self.setCursor(Qt.PointingHandCursor if self.hot >= 0 else Qt.ArrowCursor)
            self.setToolTip("Убрать отметку" if self.bin else "")
            self.update()

    def leaveEvent(self, _):
        self.hot, self.bin = -1, False
        self.update()

    def mousePressEvent(self, event):
        n, away = self.spot(event.position())
        if event.button() == Qt.LeftButton and n >= 0:
            (self.drop if away else self.seek).emit(self.rows[n][0])

    def paintEvent(self, _):
        p = painter(self)
        if not self.rows:
            return blank.draw(p, QRectF(self.rect()), "marks", "Отметь любимое место", "Нажми B, когда оно звучит. Потом вернёшься сюда одним нажатием",
                              (("press", "Нажал на отметку, и ты там"), ("save", "Останутся и после закрытия")))
        for n, (ms, name, mine) in enumerate(self.rows):
            box = QRectF(0, n * self.HIGH - self.scroll, self.width(), self.HIGH - 2)
            if box.bottom() < 0 or box.y() > self.height():
                continue
            p.setPen(Qt.NoPen)
            if n == self.now or n == self.hot:
                p.setBrush(alpha("ac", 34) if n == self.now else alpha("fg", 14))
                p.drawRoundedRect(box, 13, 13)
            lens.draw(p, "check" if mine else "list", QPointF(18, box.center().y()), 16, QColor(T["ac"] if mine else T["mu"]))
            p.setFont(font(12))
            time_ = clock(ms / 1000)
            side = p.fontMetrics().horizontalAdvance(time_) + 12
            bin_ = mine and n == self.hot
            right = box.right() - (38 if bin_ else 12)
            p.setPen(QColor(T["fg"]))
            room = right - 38 - side
            p.drawText(QRectF(38, box.y(), room, box.height()), Qt.AlignVCenter, p.fontMetrics().elidedText(name, Qt.ElideRight, round(room)))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(38, box.y(), right - 38, box.height()), Qt.AlignRight | Qt.AlignVCenter, time_)
            if bin_:
                lens.draw(p, "trash", QPointF(box.right() - 19, box.center().y()), 16, QColor(T["fg"] if self.bin else T["mu"]))


class Peek(QWidget):
    """Плашка над перемоткой: время, глава и кадр оттуда. Отдельное окошко: над видео обычный виджет не виден."""
    SIDE, PIC = 6, 112

    def __init__(self, host):
        super().__init__(host, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint | Qt.WindowTransparentForInput
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.time_, self.name, self.image, self.film = "", "", None, False

    def tell(self, spot, time_, name, image, film):
        """spot — точка экрана, над которой встать."""
        self.time_, self.name, self.image, self.film = time_, name, image, film
        ratio = 16 / 9 if image is None or image.isNull() else image.width() / image.height()
        wide = round(self.PIC * max(.6, min(2.2, ratio))) if film else 0
        from PySide6.QtGui import QFontMetrics
        text = QFontMetrics(font(12)).horizontalAdvance(f"{time_}  {name}" if name else time_) + 22
        wide = max(wide, min(260, text)) + 2 * self.SIDE
        high = (self.PIC + 26 if film else 28) + 2 * self.SIDE
        place = QPoint(spot.x() - wide // 2, spot.y() - high)
        room = self.parentWidget().window().screen().availableGeometry()
        place.setX(max(room.left(), min(room.right() - wide, place.x())))
        self.setGeometry(place.x(), place.y(), wide, high)
        if not self.isVisible():
            self.show()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(self.SIDE, self.SIDE, -self.SIDE, -self.SIDE)
        plate(p, box, 1.0, 15 if self.film else None)
        if self.film:
            pic = QRectF(box.x() + 4, box.y() + 4, box.width() - 8, self.PIC - 6)
            shape = QPainterPath()
            shape.addRoundedRect(pic, 11, 11)
            p.setPen(Qt.NoPen)
            p.fillPath(shape, QColor("#000000") if self.image is not None else alpha("fg", 18))
            if self.image is not None and not self.image.isNull():
                k = min(pic.width() / self.image.width(), pic.height() / self.image.height())
                size = (self.image.width() * k, self.image.height() * k)
                p.save()
                p.setClipPath(shape)
                p.drawImage(QRectF(pic.center().x() - size[0] / 2, pic.center().y() - size[1] / 2, *size), self.image)
                p.restore()
            box = QRectF(box.x(), pic.bottom(), box.width(), box.bottom() - pic.bottom())
        p.setFont(font(12))
        text = f"{self.time_}  {self.name}" if self.name else self.time_
        p.setPen(QColor(T["fg"]))
        p.drawText(box, Qt.AlignCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, round(box.width() - 16)))


class Frames:
    """Кадры для перемотки: считаем в фоне только последний запрошенный, готовые помним."""

    def __init__(self, ready):
        self.ready, self.kept, self.want, self.busy = ready, OrderedDict(), None, False

    def ask(self, path, ms):
        key = (path, ms)
        if key in self.kept:
            self.kept.move_to_end(key)
            return self.kept[key]
        self.want = key
        if not self.busy:
            self.busy = True
            threading.Thread(target=self.work, daemon=True).start()
        return None

    def work(self):
        from ..editor import media
        while self.want:
            key, self.want = self.want, None
            image = QImage()
            try:
                data = media.frame(key[0], key[1] / 1000, 200)
                if data:
                    image.loadFromData(data)
            except Exception:       # кадр под мышью — удобство: не вышел, значит просто время
                journal.note()
            self.kept[key] = image
            while len(self.kept) > 160:
                self.kept.popitem(last=False)
            try:
                self.ready.emit()
            except RuntimeError:
                return
        self.busy = False


class Row(SwitchRow):
    """Тумблер по ширине панели плеера."""

    def __init__(self, *args, **more):
        super().__init__(*args, **more)
        self.setMinimumWidth(200)


class Helper:
    """Часть плеера (подмешивается в player.Viewer)."""

    def helper_start(self):
        self.ab, self.breaks, self.gain, self.sleep_at = None, None, 1.0, None
        self.chapters, self.lines, self.warned, self.peek_at = [], None, 0, None
        self.learned.connect(self.keep_learned)
        self.framed.connect(self.show_peek)
        self.frames, self.peek = Frames(self.framed), None
        self.work = Work(self)
        self.work.progress.connect(self.hearing)
        self.work.finished.connect(self.heard)
        self.hearing_path = None
        for deck in self.decks:
            deck.wave.hovered.connect(self.look_ahead)
        self.nap = QTimer(self)
        self.nap.setInterval(250)
        self.nap.timeout.connect(self.doze)

    def helper_pages(self, page):
        self.words = Words()
        self.words.seek.connect(self.go)
        self.hear_button = blank.Pill("Расслышать слова", "mic", self.hear_words)
        self.lrc_button = blank.Pill("Есть файл со словами", "file", self.pick_words, main=False)
        self.words_out = link("Сохранить", self.save_words)
        holder = QWidget()
        box = QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(12)
        box.addWidget(self.words, 1)
        box.addWidget(self.hear_button)
        box.addWidget(self.lrc_button)
        self.panel.add("words", "Слова", holder, self.words_out)

        self.places = Places()
        self.places.seek.connect(self.go)
        self.places.drop.connect(self.drop_mark)
        self.panel.add("marks", "Главы и отметки", self.places, link("Отметить", self.add_mark))

        self.even = Row("even", "Ровная громкость", "Громкие песни тише", bool(self.memory.get("even")), top=False)
        self.even.toggled.connect(lambda on: self.wish("even", on))
        self.skip = Row("leap", "Пропускать тишину", "Паузы проскакивают сами", bool(self.memory.get("skip")))
        self.skip.toggled.connect(lambda on: self.wish("skip", on))
        self.sleep_slider = Fader("Остановить через", 0, 24, 0, lambda v: f"{v * 5} мин" if v else "Не останавливать", self.set_sleep)
        self.panel.add("hear", "Прослушивание", page(self.even, self.skip, self.sleep_slider))

    # --- новый файл -----------------------------------------------------------------
    def helper_load(self, path):
        self.ab, self.breaks, self.chapters, self.lines = None, None, [], None
        self.set_gain(1.0)
        self.words.speech = not self.sound
        for deck in self.decks:
            deck.wave.band = None
        self.show_words(None)
        self.show_marks()
        song, even, skip = self.sound, self.memory.get("even"), self.memory.get("skip")

        def work():
            self.learn(path, "words", (listen.lyrics(path) if song else None) or listen.kept(path, song))
            self.learn(path, "chapters", listen.chapters(path))
            if even:
                self.learn(path, "gain", listen.loudness(path))
            if skip:
                self.learn(path, "breaks", listen.silences(path))
        threading.Thread(target=work, daemon=True).start()

    def learn(self, path, kind, value):
        try:
            self.learned.emit(path, (kind, value))
        except RuntimeError:
            pass

    def keep_learned(self, path, found):
        if path != self.path:
            return
        kind, value = found
        if kind == "words" and value and self.lines is None:
            self.use_words(value)
        elif kind == "chapters":
            self.chapters = value
            self.show_marks()
        elif kind == "gain":
            self.set_gain(value if self.memory.get("even") else 1.0)
        elif kind == "breaks":
            self.breaks = value

    def wish(self, key, on):
        """Тумблер: запоминаем и сразу применяем к тому, что играет."""
        self.memory[key] = bool(on)
        path = self.path
        if key == "even" and not on:
            self.set_gain(1.0)
        if path and on:
            job = (lambda: ("gain", listen.loudness(path))) if key == "even" else (lambda: ("breaks", listen.silences(path)))
            if key == "even" or self.breaks is None:
                threading.Thread(target=lambda: self.learn(path, *job()), daemon=True).start()

    # --- громкость --------------------------------------------------------------------
    def set_gain(self, gain):
        self.gain = gain
        self.loudly()

    def loudly(self):
        """Настоящая громкость: ползунок × выравнивание × засыпание."""
        rest = 1.0
        if self.sleep_at is not None:
            rest = max(0.0, min(1.0, (self.sleep_at - time.monotonic()) / FADE_OUT))
        self.audio.setVolume(self.volume.value() / 100 * self.gain * rest)
        self.pipe.volume()

    def set_sleep(self, steps):
        self.sleep_at = time.monotonic() + steps * 300 if steps else None
        self.nap.start() if steps else self.nap.stop()
        self.loudly()

    def doze(self):
        left = self.sleep_at - time.monotonic() if self.sleep_at is not None else None
        if left is None:
            return self.nap.stop()
        if left < FADE_OUT:
            self.loudly()
        if left <= 0:
            self.player.pause()
            self.sleep_slider.setValue(0)       # заодно вернёт громкость

    # --- слова ------------------------------------------------------------------------
    def show_words(self, lines, caption=None):
        song = self.sound
        self.words.show_lines(lines, caption or "")
        self.lrc_button.setVisible(not lines and song)
        self.hear_button.setVisible(not lines)
        self.hear_button.say("Расслышать слова" if song else "Расслышать речь", "mic")
        self.words_out.setVisible(bool(lines and lines.timed))
        self.panel.rename("words", "Слова песни" if song else "Речь")

    def use_words(self, lines):
        self.lines = lines
        self.show_words(lines)
        if not self.sound and not self.subs:            # у видео это и есть субтитры
            self.subs = lines
            self.sub_name.setText("Расслышал сам")
            self.player.setActiveSubtitleTrack(-1)
            self.surface()
        self.moved()

    def pick_words(self):
        """Слова из файла .lrc или .txt."""
        if not self.path:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Слова песни", os.path.dirname(self.path), "Слова (*.lrc *.txt)")
        if not path:
            return
        from .subs import decode
        try:
            with open(path, "rb") as file:
                found = listen._words_of(decode(file.read(2_000_000)))
        except OSError:
            found = None
        self.use_words(found) if found else self.say("В этом файле нет слов")

    def hear_words(self):
        """Расслышать речь своей моделью. Модель скачивается один раз."""
        path, song = self.path, self.sound
        if not path or self.work.running:
            return self.work.cancel() if path else None
        from ..analysis import words as talk
        from ..llm import store as shop
        folder = self.host.settings.get("llm_folder") if self.host is not None else None

        def run(say, stop):
            from ..editor import speech
            models = shop.Store(folder or None)
            for key in talk.missing(models, "ru"):
                models.download(key, lambda share, line: say(share * .3, "Скачиваю модель речи"), stop)
            found = speech.words(path, models, "auto", lambda share, line: say(share, "Слушаю"), stop)
            listen.keep(path, found)
            return found, song
        self.hearing_path = path
        self.hear_button.say("Остановить", "stop")
        self.lrc_button.hide()
        self.words.tell(0.0, "Слушаю")
        self.work.start(run)

    def hearing(self, share, caption):
        if self.path == self.hearing_path and not self.lines:
            self.words.tell(share, caption or "Слушаю")

    def heard(self, found, error, stopped):
        if self.path != self.hearing_path:
            return
        if stopped or error:
            return self.show_words(self.lines, None if stopped else "Не получилось расслышать")
        self.use_words(listen.rows(*found))
        self.say("Слова готовы" if self.sound else "Субтитры готовы")

    def save_words(self):
        if not self.lines or not self.path:
            return
        stem = os.path.splitext(self.path)[0]
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить слова", stem + ".srt", "Субтитры (*.srt);;Текст (*.txt)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as file:
                file.write("\n".join(r[2] for r in self.lines.rows) if path.lower().endswith(".txt") else self.lines.srt())
            self.say("Сохранил")
        except OSError:
            self.say("Не получилось сохранить")

    # --- главы, отметки, повтор отрезка ------------------------------------------------
    def go(self, ms):
        self.pipe.clear()
        self.player.setPosition(ms)
        if self.player.playbackState() != QMediaPlayer.PlayingState:
            self.moved()

    def marks(self):
        return self.memory.get("marks", {}).get(self.path, [])

    def show_marks(self):
        self.places.fill([(ms, name, False) for ms, name in self.chapters] + [(ms, name, True) for ms, name in self.marks()])
        length = self.player.duration()
        for deck in self.decks:
            deck.wave.ticks = [ms / length for ms, _, _ in self.places.rows if 0 < ms < length] if length else []
            deck.wave.update()

    def add_mark(self):
        if not self.path:
            return
        at, rows = self.player.position(), self.marks()
        if any(abs(ms - at) < 1000 for ms, _ in rows):
            return self.say("Здесь отметка уже есть")
        name = ""
        if self.lines and self.lines.timed:
            i = self.lines.index(at)
            name = self.lines.rows[i][2] if i >= 0 else ""
        kept = self.memory.setdefault("marks", {})
        kept.pop(self.path, None)
        numbers = {n for _, n in rows}
        k = 1
        while f"Отметка {k}" in numbers:
            k += 1
        kept[self.path] = sorted([*rows, [at, name or f"Отметка {k}"]])
        while len(kept) > 200:
            kept.pop(next(iter(kept)))
        self.show_marks()
        self.say(f"Отметил {clock(at / 1000)}")

    def drop_mark(self, ms):
        kept = self.memory.get("marks", {})
        rows = [r for r in self.marks() if r[0] != ms]
        if rows:
            kept[self.path] = rows
        else:
            kept.pop(self.path, None)
        self.show_marks()

    def next_place(self, direction):
        rows, at = [r[0] for r in self.places.rows], self.player.position()
        if not rows:
            return self.say("Глав и отметок здесь нет")
        found = next((ms for ms in rows if ms > at + 300), None) if direction > 0 else next((ms for ms in reversed(rows) if ms < at - 2000), rows[0])
        if found is not None:
            self.go(found)
            self.say(next(r[1] for r in self.places.rows if r[0] == found))

    def toggle_ab(self):
        """Первое нажатие — начало отрезка, второе — конец, третье — выключить."""
        if not self.path:
            return
        at = self.player.position()
        if self.ab is None:
            self.ab = (at, None)
            self.say("Начало отрезка. Нажми A ещё раз там, где конец")
        elif self.ab[1] is None and abs(at - self.ab[0]) > 300:
            self.ab = tuple(sorted((self.ab[0], at)))
            self.say(f"Повторяю {clock(self.ab[0] / 1000)}–{clock(self.ab[1] / 1000)}")
            self.go(self.ab[0])
        else:
            self.ab = None
            self.say("Отрезок больше не повторяю")
        length = max(1, self.player.duration())
        for deck in self.decks:
            deck.wave.band = None if self.ab is None else (self.ab[0] / length, None if self.ab[1] is None else self.ab[1] / length)
            deck.wave.update()

    # --- на каждом такте времени ---------------------------------------------------------
    def helper_moved(self, at):
        self.words.moved(at - self.pipe.lag - (self.shift_ms if self.subs is self.lines else 0))
        self.places.moved(at)
        if self.player.playbackState() != QMediaPlayer.PlayingState:
            return
        if self.ab and self.ab[1] is not None and at >= self.ab[1]:
            return self.go(self.ab[0])
        if self.breaks and self.memory.get("skip"):
            for a, b in self.breaks:
                if a <= at < b - 120:
                    return self.go(min(b, max(0, self.player.duration() - 50)))
                if a > at:
                    break

    # --- кадр под мышью -------------------------------------------------------------------
    def look_ahead(self, share):
        if share < 0 or not self.path or not self.player.duration():
            self.peek_at = None
            if self.peek:
                self.peek.hide()
            return
        self.peek_at = share
        self.show_peek()

    def show_peek(self):
        if self.peek_at is None or not self.path or not self.isVisible():
            return
        if self.peek is None:
            self.peek = Peek(self)
        length, wave = self.player.duration(), self.deck.wave
        at = round(self.peek_at * length)
        image, film = None, not self.sound
        if film:
            step = max(1000, length // 150)
            image = self.frames.ask(self.path, at // step * step)
            film = image is None or not image.isNull()
        name = next((row[1] for row in reversed(self.places.rows) if row[0] <= at), "")
        spot = wave.mapToGlobal(QPoint(round(self.peek_at * wave.width()), -14))
        self.peek.tell(spot, clock(at / 1000), name, image, film)

    def helper_stop(self):
        self.work.cancel()
        self.nap.stop()
        self.peek_at = None
        if self.peek:
            self.peek.hide()
