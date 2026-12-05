"""«Анализ звука», макет «Пульт»: большой инструмент внутри главного окна."""
import os
import subprocess
import tempfile
import threading
import wave

from PySide6.QtCore import QEasingCurve, QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from .. import convert, engine as downloader, stats, toolwork, voice
from ..store import data_dir
from ..studio import FullPage, Invite, card, drop_menu, text
from ..toolparts import painter
from ..widgets import T, animate, button, label, restyle
from . import dsp, engine, model, rhythm
from .lanes import Now, Stats, Timeline, warn

RATES = (1.0, .85, .7, .5)


def write_wav(audio, target):
    """Своя копия для плеера: перемотка по ней точна до отсчёта, в отличие от MP3."""
    with wave.open(target, "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(dsp.RATE)
        for i in range(0, audio.shape[1], dsp.RATE * 10):
            piece = audio[:, i:i + dsp.RATE * 10].T.clip(-1, 1)
            out.writeframes((piece * 32767).astype("<i2").tobytes())


def stretch(source, target, rate):
    """Замедлить без изменения высоты (фильтр atempo из FFmpeg)."""
    ran = subprocess.run(
        [downloader.ffmpeg_path(), "-v", "error", "-nostdin", "-y", "-i", source,
         "-af", f"atempo={rate}", target], capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return ran.returncode == 0 and os.path.getsize(target) > 44


class Inspector(QWidget):
    """Правка выбранного места: занимает место аккордов, закрывается крестиком."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.title = label("")
        self.state = label("", "muted")
        self.why = label("", "muted")
        for item in (self.title, self.state, self.why):
            item.setParent(self)
        self.entry = QLineEdit(self)
        self.entry.setObjectName("time")
        self.entry.returnPressed.connect(lambda: page.apply(self.entry.text()))
        self.save = button("Записать", "chip", lambda: page.apply(self.entry.text()))
        self.back = button("◀ доля", "chip", lambda: page.nudge(-1))
        self.forth = button("доля ▶", "chip", lambda: page.nudge(1))
        self.verify = button("✓ Верно", "chip", page.verify)
        self.restore = button("↺ Как было", "chip", page.restore)
        self.listen = button("▶ Участок", "chip", page.listen)
        self.next = button("Дальше →", "go", page.jump)
        self.close = button("✕", "round", page.close_inspector)
        self.close.setAccessibleName("Закрыть правку")
        for item in (self.save, self.back, self.forth, self.verify, self.restore, self.listen,
                     self.next, self.close):
            item.setParent(self)
        self.options = []
        self.hide()

    def show_item(self, item, result):
        names = {"chord": "Аккорд", "parts": "Тональность", "part": "Тональность",
                 "meter": "Размер", "bpm": "Темп всего трека"}
        value = "—" if item["val"] == "?" else model.key_title(item["val"]) \
            if item["kind"] == "part" else item["val"]
        self.title.setText(value)
        self.title.setStyleSheet("font-family: 'LOVI Display', 'Unbounded'; font-size: 22px; "
                                 "font-weight: 900;")
        state = f"{names[item['kind']]} · {model.stamp(item['start'])}–{model.stamp(item['end'])} · " \
                f"{model.STATES[item['st']]}"
        if item["kind"] == "chord":
            roman, function = model.degree(result, item)
            state += f" · {roman} · {function}" if roman else ""
        self.state.setText(state)
        self.why.setText(item["why"] if item["st"] != "ok" else "")
        self.entry.setText("" if item["val"] == "?" else item["val"])
        self.entry.setPlaceholderText({"bpm": "BPM", "meter": "7/8", "part": "Am"}.get(item["kind"], "Am7"))
        for old in self.options:
            old.hide()
            old.deleteLater()
        self.options = []
        for option in item["alt"][:2]:
            extra = button(option, "chipon" if option == item["val"] else "chip",
                           lambda v=option: self.page.apply(v))
            extra.setParent(self)
            extra.show()
            self.options.append(extra)
        movable = item["kind"] != "bpm" and item["start"] > 0
        self.back.setVisible(movable)
        self.forth.setVisible(movable)
        self.show()
        self.arrange()

    def arrange(self):
        w, h = self.width(), self.height()
        self.title.adjustSize()
        self.title.move(18, 10)
        self.close.setGeometry(w - 56, 10, 44, 44)
        left = 18 + self.title.width() + 14
        self.state.setGeometry(left, 12, w - left - 66, 18)
        self.why.setGeometry(left, 32, w - left - 66, 18)
        y = h - 56
        x = 14
        self.entry.setGeometry(x, y, 76, 44)
        x += 82
        for item in (self.save, *self.options, self.back, self.forth, self.verify, self.restore,
                     self.listen):
            if item.isHidden():
                continue
            item.adjustSize()
            wide = item.sizeHint().width()
            if x + wide > w - 130:  # не влезло: второй ряд выше
                y, x = h - 106, 14
            item.setGeometry(x, y, wide, 44)
            x += wide + 6
        self.next.adjustSize()
        self.next.setGeometry(w - self.next.sizeHint().width() - 14, h - 56,
                              self.next.sizeHint().width(), 44)

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        card(painter(self), self.rect(), 20, edge=T["ac"])


class FragmentBar(QWidget):
    """Плашка выделенного отрывка: средний темп, поправка счёта вдвое, прослушать, убрать."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.range, self.found = page, None, None
        self.half_btn = button("½", "chip", lambda: self.scale(.5))
        self.double_btn = button("×2", "chip", lambda: self.scale(2))
        self.play_btn = button("▶ Отрывок", "chip", lambda: page.play(*self.range))
        self.close_btn = button("✕", "chip", page.lanes.drop_fragment)
        self.items = (self.half_btn, self.double_btn, self.play_btn, self.close_btn)
        tips = ("Счёт вдвое медленнее", "Счёт вдвое быстрее", "Послушать отрывок", "Убрать выделение")
        for item, tip in zip(self.items, tips):
            item.setParent(self)
            item.setToolTip(tip)
            item.setAccessibleName(tip)
            item.setStyleSheet("padding: 0 4px;")
        self.hide()

    def show_range(self, span, found):
        self.range, self.found = span, found
        for item in (self.half_btn, self.double_btn):
            item.setEnabled(bool(found))
        self.show()
        self.raise_()
        self.update()

    def scale(self, factor):
        self.found = {k: v if k == "beats" else round(v * factor, 1) for k, v in self.found.items()}
        self.update()

    def lines(self):
        a, b = self.range
        where = f"ОТРЫВОК {model.stamp(a)} – {model.stamp(b)} · {b - a:.1f} с"
        f = self.found
        if not f:
            return where, ("Выдели хотя бы 4 секунды" if b - a < rhythm.SHORTEST
                           else "Ровных ударов тут не слышно")
        spread = "темп ровный" if f["high"] - f["low"] < 2 else f"гуляет {f['low']:.0f}–{f['high']:.0f}"
        return where, f"{f['bpm']:.1f} BPM в среднем · {spread}"

    def resizeEvent(self, _):
        x, y = 16, self.height() - 56
        for item, wide in zip(self.items, (56, 56, 130, 44)):
            item.setGeometry(x, y, wide, 44)
            x += wide + 8

    def paintEvent(self, _):
        if not self.range:
            return
        p = painter(self)
        card(p, QRectF(self.rect()), 20)
        where, value = self.lines()
        room = self.width() - 32
        align = Qt.AlignLeft | Qt.AlignVCenter
        text(p, QRectF(16, 10, room, 16), where, 10, T["mu"], 800, align=align, elide=True)
        text(p, QRectF(16, 30, room, max(24, self.height() - 94)), value, 22, None, 800, True,
             align, elide=True)


class AnalysisPage(FullPage):
    key, title, empty = "analysis", "Анализ звука", "Аудио или видео"
    want, least = (1180, 780), (900, 640)
    masks = "Звук и видео (%s);;Все файлы (*)" % " ".join(
        "*" + e for e in (*convert.AUDIO_TYPES, *convert.VIDEO_TYPES))
    slowed = Signal(int, float, str)

    def __init__(self, box):
        super().__init__(box)
        self.home = os.path.join(str(data_dir()), "analysis")
        self.path = self.audio = self.result = self.selected = self.until = None
        self.number, self.clip_number, self.move_number, self.rate = 0, 0, 0, 1.0
        self.pending, self.note, self.loop = None, "", False
        self.temp = tempfile.TemporaryDirectory(prefix="lovi-analysis-", ignore_cleanup_errors=True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.player.mediaStatusChanged.connect(self.media)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.slowed.connect(self.slow_ready)
        self.invite = Invite(self, "Разберём трек по косточкам", "Перетащи сюда аудио или видео",
                             "Аккорды, тональности, модуляции, разделы, темп и громкость · до 15 минут",
                             self.browse)
        self.stats = Stats(self)
        self.stats.tempo.connect(lambda: self.select(self.result["bpm"], False))
        self.stats.keys.connect(self.next_move)
        self.stats.sound.connect(self.next_clip)
        self.stats.check.connect(self.jump)
        self.lanes = Timeline(self)
        self.lanes.picked.connect(self.select)
        self.lanes.sought.connect(self.play)
        self.lanes.edited.connect(self.changed)
        self.lanes.jumped.connect(self.play_move)
        self.lanes.ranged.connect(self.show_fragment)
        self.fragment_bar = FragmentBar(self)
        self.now = Now(self)
        self.now.picked.connect(self.select)
        self.now.jumped.connect(self.play_move)
        self.inspector = Inspector(self)
        self.play_btn = button("▶", "go", self.toggle)
        self.play_btn.setStyleSheet("min-height: 52px; max-height: 52px; min-width: 52px; "
                                    "max-width: 52px; border-radius: 26px; padding: 0; font-size: 17px;")
        self.play_btn.setAccessibleName("Играть или пауза")
        self.prev_btn = button("⏮", "chip", lambda: self.section_step(-1))
        self.next_btn = button("⏭", "chip", lambda: self.section_step(1))
        self.loop_btn = button("⟲ Петля", "chip", self.toggle_loop)
        self.rate_btn = button("×1", "chip", self.change_rate)
        self.out_btn = button("−", "chip", lambda: self.lanes.zoom(1.6))
        self.in_btn = button("+", "chip", lambda: self.lanes.zoom(.6))
        self.fit_btn = button("⤢", "chip", self.lanes.fit)
        self.move_btn = button("К модуляции ⤳", "chip", self.next_move)
        tips = ((self.prev_btn, "Предыдущий раздел"), (self.next_btn, "Следующий раздел"),
                (self.loop_btn, "Крутить текущий раздел по кругу (L)"),
                (self.rate_btn, "Замедлить без изменения высоты"), (self.out_btn, "Отдалить"),
                (self.in_btn, "Приблизить (колесо с Ctrl)"), (self.fit_btn, "Весь трек"),
                (self.move_btn, "Послушать следующий переход тональности"))
        self.transport = [self.play_btn]
        self.play_btn.setParent(self)
        for item, tip in tips:
            item.setToolTip(tip)
            item.setAccessibleName(tip)
            item.setParent(self)
            self.transport.append(item)
        self.clock_text = label("")
        self.clock_text.setParent(self)
        self.clock_text.setStyleSheet("font-family: 'LOVI Display', 'Unbounded'; font-size: 12px; "
                                      "font-weight: 800;")
        self.another_btn = self.action_button("Другой файл", self.browse)
        self.export_btn = self.action_button("Экспорт ▾", self.export_menu)
        self.transport_box = QRect()
        self.found = []
        self.show_state()

    # --- что видно -------------------------------------------------------------------
    def loaded(self):
        return self.result is not None

    def status(self):
        if self.note:
            return self.note
        return os.path.basename(self.path) if self.path and self.result else \
            "Всё считается на этом компьютере"

    def show_state(self):
        ready = self.result is not None and not self.work.running
        self.invite.setVisible(not ready)
        for item in (self.stats, self.lanes, self.clock_text, *self.transport,
                     self.another_btn, self.export_btn):
            item.setVisible(ready)
        self.now.setVisible(ready and not self.selected)
        if not ready:
            self.inspector.hide()
            self.fragment_bar.hide()
        self.move_btn.setEnabled(bool(ready and model.changes(self.result)))
        self.arrange()
        self.update()

    def refresh(self):
        self.show_state()

    def layout_page(self, area):
        self.invite.setGeometry(area)
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        self.stats.setGeometry(x, y, w, 74)
        bottom = y + h
        self.transport_box = QRect(x, bottom - 64, w, 64)
        under = max(126, min(196, int(h * .26)))
        under_y = self.transport_box.y() - 8 - under
        self.now.setGeometry(x, under_y, w, under)
        self.inspector.setGeometry(x, under_y, w, under)
        self.lanes.setGeometry(x, y + 82, w, max(160, under_y - 8 - (y + 82)))
        self.fragment_bar.setGeometry(x, under_y, w, under)
        mid = self.transport_box.y() + 10
        self.play_btn.setGeometry(x + 10, self.transport_box.y() + 6, 52, 52)
        self.clock_text.setGeometry(x + 72, mid, 148, 44)
        tight = w < 880
        self.loop_btn.setText("⟲" if tight else "⟲ Петля")
        left = x + 224
        for item in (self.prev_btn, self.next_btn, self.loop_btn, self.rate_btn, self.out_btn,
                     self.in_btn, self.fit_btn):
            wide = max(44, item.sizeHint().width() if item in (self.loop_btn, self.rate_btn) else 44)
            if item in (self.prev_btn, self.next_btn, self.out_btn, self.in_btn, self.fit_btn):
                item.setStyleSheet("padding: 0;")
            item.setGeometry(left, mid, wide, 44)
            left += wide + (18 if item in (self.next_btn, self.rate_btn) else 6)
        self.move_btn.setText("⤳" if tight else "К модуляции ⤳")
        wide = max(44, self.move_btn.sizeHint().width())
        self.move_btn.setGeometry(x + w - wide - 10, mid, wide, 44)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.result is not None and not self.work.running:
            card(painter(self), self.transport_box, 20)

    def retheme(self):
        super().retheme()
        self.lanes.redraw()
        self.now.update()

    # --- файл и разбор ---------------------------------------------------------------
    def add(self, paths):
        self.load(paths[0])

    def load(self, path, forced_bpm=None):
        if self.work.running:
            return
        self.halt()
        self.number += 1
        number = self.number
        self.path, self.result, self.selected, self.note = path, None, None, ""
        self.invite.problem = ""
        saved = None
        if not forced_bpm:
            try:
                saved = model.load(model.session(self.home, path))
            except OSError:
                pass

        def job(progress, cancelled):
            progress(0.0, "Читаем файл")
            try:
                audio = voice.read_audio(path)[:, :engine.LONGEST * dsp.RATE]
                result = saved or engine.analyze(audio, progress, cancelled, forced_bpm)
            except engine.Cancelled:
                raise toolwork.Cancelled()
            except engine.TooShort as problem:
                raise toolwork.Failed(str(problem))
            write_wav(audio, os.path.join(self.temp.name, f"{number}.wav"))
            return [audio, result]

        self.invite.busy(0.0, "Читаем файл")
        self.work.start(job)
        self.show_state()
        self.box.busy.emit()

    def on_progress(self, share, caption):
        self.invite.busy(share, caption)

    def on_finished(self, result, error, stopped):
        self.invite.busy(None)
        if error or stopped or not result:
            self.invite.problem = "Разбор остановлен" if stopped else \
                "Не получилось: " + (error or "неизвестная ошибка")
            if error:
                stats.track("tool.fail")
        else:
            self.show_result(*result)
            stats.track("tool.analysis")
        self.show_state()
        self.box.busy.emit()

    def show_result(self, audio, result):
        self.audio, self.result = audio, model.prepare(result)
        self.rate = 1.0
        self.rate_btn.setText("×1")
        self.loop = False
        restyle(self.loop_btn, "chip")
        self.player.setSource(QUrl.fromLocalFile(os.path.join(self.temp.name, f"{self.number}.wav")))
        self.stats.result = self.result
        self.lanes.show_result(self.result)
        self.fragment_bar.hide()
        self.now.show_result(self.result)
        self.lanes.reveal = 0.0
        animate(self, 0.0, 1.0, 1100, self.revealing, QEasingCurve.InOutSine)
        self.selected = None
        self.changed()
        self.show_time(0)
        self.setFocus()

    def revealing(self, value):
        self.lanes.reveal = float(value)
        self.lanes.update()

    def clear(self):
        if self.work.running:
            return
        self.halt()
        self.result = self.path = self.selected = None
        self.show_state()

    # --- плеер -----------------------------------------------------------------------
    def playing(self):
        return self.player.playbackState() == QMediaPlayer.PlayingState

    def position(self):
        """Где мы в песне: у замедленной копии свои часы."""
        return self.player.position() / 1000 * self.rate

    def set_position(self, t):
        self.player.setPosition(int(t / self.rate * 1000))

    def play(self, at=None, until=None):
        if not self.result:
            return
        self.until = until
        if at is not None:
            self.set_position(at)
            self.move_head(at)
        self.player.play()
        self.play_btn.setText("❚❚")
        self.clock.start(33)

    def pause(self):
        self.player.pause()
        self.clock.stop()
        self.play_btn.setText("▶")

    def toggle(self):
        if not self.result:
            return
        if self.playing():
            return self.pause()
        self.play(0 if self.lanes.position >= self.result["duration"] - .1 else None)

    def move_head(self, at):
        self.lanes.follow(at)
        self.now.follow(at)
        self.show_time(at)

    def seek(self, delta):
        at = max(0.0, min(self.result["duration"] - .05, self.lanes.position + delta))
        self.set_position(at)
        self.move_head(at)

    def tick(self):
        at = self.position()
        if self.until is not None and at >= self.until:
            self.pause()
            at = self.until - .001
        elif self.loop and self.lanes.loop and at >= self.lanes.loop[1] - .02:
            at = self.lanes.loop[0]
            self.set_position(at)
        self.move_head(at)

    def media(self, status):
        if status == QMediaPlayer.EndOfMedia and self.result:
            if self.loop and self.lanes.loop:
                return self.play(self.lanes.loop[0])
            self.pause()
            self.move_head(self.result["duration"])
        elif status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.pending:
            (at, resume), self.pending = self.pending, None
            self.set_position(at)
            if resume:
                self.play()

    def show_time(self, at):
        bar = sum(1 for b in self.result["bars"] if b <= at + .01)
        line = f"{model.stamp(at)} / {model.stamp(self.result['duration'])}\nтакт {max(1, bar)}"
        if line != self.clock_text.text():
            self.clock_text.setText(line)

    def section_at(self, t):
        found = self.result.get("sections") or [[0, self.result["duration"], "Весь трек", "A"]]
        index = next((i for i, s in enumerate(found) if s[0] <= t < s[1]), len(found) - 1)
        return found, index

    def section_step(self, direction):
        found, index = self.section_at(self.lanes.position)
        if direction < 0 and self.lanes.position - found[index][0] > 2:
            direction = 0
        target = found[max(0, min(len(found) - 1, index + direction))]
        if self.loop:
            self.lanes.loop = (target[0], target[1])
            self.lanes.update()
        self.play(target[0])

    def toggle_loop(self):
        self.loop = not self.loop
        restyle(self.loop_btn, "chipon" if self.loop else "chip")
        if self.loop:
            found, index = self.section_at(self.lanes.position)
            self.lanes.loop = (found[index][0], found[index][1])
        else:
            self.lanes.loop = None
        self.lanes.update()

    def change_rate(self):
        rate = RATES[(RATES.index(self.rate) + 1) % len(RATES)] if self.rate in RATES else 1.0
        source = os.path.join(self.temp.name, f"{self.number}.wav")
        if rate == 1.0:
            return self.slow_ready(self.number, rate, source)
        target = os.path.join(self.temp.name, f"{self.number}-{int(rate * 100)}.wav")
        if os.path.exists(target):
            return self.slow_ready(self.number, rate, target)
        self.rate_btn.setEnabled(False)
        self.rate_btn.setText("…")
        number = self.number

        def work():
            part = target + ".part.wav"
            try:
                ok = stretch(source, part, rate)
                if ok:
                    os.replace(part, target)
            except OSError:
                ok = False
            self.slowed.emit(number, rate, target if ok else "")

        threading.Thread(target=work, daemon=True).start()

    def slow_ready(self, number, rate, target):
        if number != self.number:
            return
        self.rate_btn.setEnabled(True)
        if not target:
            self.rate_btn.setText("×1" if self.rate == 1 else f"×{self.rate}")
            return self.toast("Замедлить не получилось")
        at, resume = self.lanes.position, self.playing()
        self.pause()
        self.rate = rate
        self.rate_btn.setText("×1" if rate == 1 else f"×{rate}")
        self.pending = (at, resume)
        self.player.setSource(QUrl.fromLocalFile(target))

    def next_clip(self):
        places = self.result["clips"]
        if not places:
            return self.toast("Клиппинга в треке нет")
        t = places[self.clip_number % len(places)]
        self.clip_number += 1
        self.lanes.reveal_marker({"start": t})
        self.play(max(0, t - .5), t + 1.2)

    def play_move(self, change):
        """Переход тональности: чуть раньше и немного после."""
        self.lanes.reveal_marker({"start": change["at"]})
        beat = 60 / max(40.0, float(self.result["bpm"]["val"]))
        span = beat * self.result.get("size", 4) * 2
        self.play(max(0, change["at"] - span), min(self.result["duration"], change["at"] + span))
        self.toast(f"{change['from']} → {change['to']}: {change['how']}")

    def next_move(self):
        found = model.changes(self.result)
        if not found:
            return self.toast("Модуляций в треке не найдено")
        later = [c for c in found if c["at"] > self.lanes.position + 4]
        self.play_move(later[0] if later else found[0])

    # --- отрывок -------------------------------------------------------------------------
    def show_fragment(self, span):
        if not span or not self.result:
            self.fragment_bar.hide()
            self.now.setVisible(bool(self.result) and not self.selected)
            return
        if self.selected:
            self.close_inspector()
        self.now.hide()
        near = float(self.result["bpm"]["val"]) if self.result["bpm"]["st"] != "none" else None
        self.fragment_bar.show_range(span, rhythm.fragment(self.audio, *span, near))

    # --- выбор и правка --------------------------------------------------------------
    def select(self, item, listen=True):
        self.lanes.drop_fragment()
        self.selected = self.lanes.selected = item
        if item["kind"] != "bpm":
            self.lanes.reveal_marker(item)
        if listen:
            self.play(item["start"], item["end"])
        self.now.hide()
        self.inspector.show_item(item, self.result)
        self.lanes.redraw()

    def close_inspector(self):
        self.selected = self.lanes.selected = None
        self.inspector.hide()
        self.now.show()
        self.lanes.redraw()

    def jump(self):
        if not self.found:
            return self.toast("Сомнительных мест не осталось")
        now = next((i for i, m in enumerate(self.found) if m is self.selected), None)
        if now is None:  # после правки идём дальше по времени, а не в начало
            after = self.selected["start"] if self.selected else -1
            now = next((i for i, m in enumerate(self.found) if m["start"] > after), 0) - 1
        self.select(self.found[(now + 1) % len(self.found)])

    def changed(self):
        """После любой правки: пересчитать вид и сохранить."""
        r = self.result
        self.found = model.issues(r)
        if self.selected:
            self.inspector.show_item(self.selected, r)
        self.stats.update()
        self.lanes.redraw()
        self.now.refresh()
        self.move_btn.setEnabled(bool(model.changes(r)))
        try:
            model.save(model.session(self.home, self.path), r)
        except OSError:
            self.toast("Правки не сохранились: проверь диск")

    def apply(self, value):
        item = self.selected
        value = model.tidy(item["kind"], value)
        if not model.valid(item["kind"], value):
            return self.toast("Не понял значение: " + (value or "пусто"))
        if item["kind"] == "bpm" and value != item["val"]:
            self.close_inspector()
            return self.load(self.path, float(value))  # такты и аккорды пересчитаются
        model.edit(item, value)
        self.changed()

    def verify(self):
        if self.selected["val"] == "?":
            return self.toast("Сначала впиши, что там звучит")
        self.selected["st"] = "ok"
        self.changed()

    def restore(self):
        model.revert(self.result, self.selected)
        self.changed()

    def nudge(self, direction):
        if model.nudge(self.result, self.selected, direction):
            self.selected["st"] = "ok"
            self.changed()

    def listen(self):
        self.play(self.selected["start"], self.selected["end"])

    # --- выгрузка --------------------------------------------------------------------
    def toast(self, line):
        self.note = line
        self.update()
        QTimer.singleShot(5000, lambda: self.untoast(line))

    def untoast(self, line):
        if self.note == line:
            self.note = ""
            self.update()

    def export(self, tail, mask, data):
        stem = os.path.splitext(self.path)[0]
        target, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить", stem + tail, mask)
        if not target:
            return
        try:
            with open(target, "wb") as out:
                out.write(data)
            self.toast("Сохранено: " + os.path.basename(target))
        except OSError:
            self.toast("Не получилось сохранить")

    def export_midi(self):
        self.export(" (маркеры).mid", "MIDI (*.mid)", model.midi(self.result))

    def report_text(self):
        return model.report(self.result, os.path.basename(self.path))

    def sheet_text(self):
        return model.sheet(self.result, os.path.basename(self.path))

    def export_report(self):
        self.export(" (анализ).txt", "Текст (*.txt)", self.report_text().encode("utf-8-sig"))

    def export_sheet(self):
        self.export(" (аккорды).txt", "Текст (*.txt)", self.sheet_text().encode("utf-8-sig"))

    def copy(self, line, what):
        QGuiApplication.clipboard().setText(line)
        self.toast(what + " скопирован")

    def export_menu(self):
        drop_menu(self.export_btn, [
            ("Маркеры в MIDI", self.export_midi),
            ("Лист аккордов по тактам", self.export_sheet),
            ("Полный отчёт", self.export_report),
            ("Скопировать лист", lambda: self.copy(self.sheet_text(), "Лист")),
            ("Скопировать отчёт", lambda: self.copy(self.report_text(), "Отчёт"))])

    # --- клавиши и уход --------------------------------------------------------------
    def keyPressEvent(self, event):
        if not self.result or self.work.running:
            return super().keyPressEvent(event)
        key, native = event.key(), event.nativeVirtualKey()
        if key == Qt.Key_Space:
            self.toggle()
        elif key == Qt.Key_J or native == 74:  # J и L работают и в русской раскладке
            self.jump()
        elif key == Qt.Key_L or native == 76:
            self.toggle_loop()
        elif key in (Qt.Key_Left, Qt.Key_Right):
            self.until = None
            self.seek(-3 if key == Qt.Key_Left else 3)
        else:
            super().keyPressEvent(event)

    def escape(self):
        if self.lanes.fragment:
            self.lanes.drop_fragment()
            return True
        if self.inspector.isVisible():
            self.close_inspector()
            return True
        return False

    def hideEvent(self, event):
        if self.result:
            self.pause()
        super().hideEvent(event)

    def halt(self):
        if self.result:
            self.pause()
        self.pending = None
        self.player.setSource(QUrl())

    def shutdown(self):
        self.halt()
        self.temp.cleanup()
