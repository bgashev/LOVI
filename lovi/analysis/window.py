"""Окно «Анализ звука», макет «Партитура»."""
import os
import tempfile
import threading
import wave

from PySide6.QtCore import QEasingCurve, QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QRegion
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QVBoxLayout, QWidget)

from .. import stats, voice
from ..frame import Drops, make_grips, place_grips
from ..store import data_dir
from ..typeface import DISPLAY
from ..widgets import T, animate, button, label, window_shape
from . import dsp, engine, model
from .lanes import Lanes, Start, Stats, card, painter

RADIUS, TOP = 24, 52
TYPES = (".wav", ".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aif", ".aiff",
         ".mp4", ".mov", ".mkv", ".webm", ".avi")


class Panel(QWidget):
    def __init__(self, width=None):
        super().__init__()
        if width:
            self.setFixedWidth(width)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(14, 10, 14, 10)
        self.box.setSpacing(6)

    def paintEvent(self, _):
        card(painter(self), self.rect())


class Work(QObject):
    progress = Signal(int, float, str)
    done = Signal(int, object, object, str)  # номер задания, звук, разбор, ошибка


def write_wav(audio, target):
    """Своя копия для плеера: перемотка по ней точна до отсчёта, в отличие от MP3."""
    with wave.open(target, "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(dsp.RATE)
        for i in range(0, audio.shape[1], dsp.RATE * 10):
            piece = audio[:, i:i + dsp.RATE * 10].T.clip(-1, 1)
            out.writeframes((piece * 32767).astype("<i2").tobytes())


class AnalysisWindow(QWidget):
    def __init__(self, host=None, folder=None):
        super().__init__(host, Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinMaxButtonsHint)
        self.host = host
        self.home = folder or os.path.join(str(data_dir()), "analysis")
        self.path = self.audio = self.result = self.press_at = self.selected = None
        self.job, self.until, self.clip_number = 0, None, 0
        self.stop_event = threading.Event()
        self.temp = tempfile.TemporaryDirectory(prefix="lovi-analysis-", ignore_cleanup_errors=True)
        self.setWindowTitle("LOVI: анализ звука")
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.work = Work(self)
        self.work.progress.connect(self.progressed)
        self.work.done.connect(self.finished)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.build()
        self.drops = Drops(self, self.showMinimized, self.toggle_max, self.close)
        self.grips = make_grips(self)
        room = self.screen().availableGeometry()
        self.resize(min(1220, room.width() - 40), min(800, room.height() - 40))
        self.setMinimumSize(1040, 720)

    # --- разметка ------------------------------------------------------------------
    def build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 0, 14, 14)
        root.setSpacing(8)
        head = QHBoxLayout()
        head.setContentsMargins(8, 10, 110, 0)
        title = label("LOVI · Анализ звука")
        title.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 14px; font-weight: 800;")
        title.setAttribute(Qt.WA_TransparentForMouseEvents)
        head.addWidget(title)
        head.addStretch()
        self.name = label("", "muted")
        head.addWidget(self.name)
        self.open_button = button("Другой файл", "soft", self.choose)
        head.addWidget(self.open_button)
        root.addLayout(head)

        self.stats = Stats()
        self.stats.tempo.connect(lambda: self.select(self.result["bpm"], False))
        self.stats.clip.connect(self.next_clip)
        root.addWidget(self.stats)
        self.lanes = Lanes()
        self.lanes.picked.connect(self.select)
        self.lanes.sought.connect(self.play)
        self.lanes.edited.connect(self.changed)
        root.addWidget(self.lanes)

        dock = QHBoxLayout()
        dock.setSpacing(8)
        doubts = Panel(270)
        self.count = label("", "head")
        doubts.box.addWidget(self.count)
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.NoFocus)
        self.list.itemClicked.connect(lambda i: self.select(self.found[self.list.row(i)]))
        doubts.box.addWidget(self.list, 1)
        self.jump_button = button("Прыгать по сомнительным", "soft", self.jump)
        doubts.box.addWidget(self.jump_button)
        dock.addWidget(doubts)

        middle = Panel()
        row = QHBoxLayout()
        self.play_button = button("▶", "go", self.toggle)
        self.play_button.setFixedSize(64, 42)
        row.addWidget(self.play_button)
        self.time = label("")
        self.time.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 13px; font-weight: 800;")
        row.addWidget(self.time)
        row.addStretch()
        for text, slot in (("−", lambda: self.lanes.zoom(1.4)), ("+", lambda: self.lanes.zoom(.7)),
                           ("Весь трек", lambda: self.lanes.fit())):
            row.addWidget(button(text, "chip", slot))
        middle.box.addLayout(row)
        hint = label("Колесо: листать дорожки, с Ctrl: приближать. Край блока можно тянуть.\n"
                     "Пробел: пауза · J: следующее сомнение · ← →: на 3 секунды", "muted")
        hint.setWordWrap(True)
        middle.box.addWidget(hint)
        legend = label("Штриховка: под сомнением · пунктир: не определить · зелёная рамка: проверено", "muted")
        legend.setWordWrap(True)
        middle.box.addWidget(legend)
        middle.box.addStretch()
        row = QHBoxLayout()
        self.message = label("", "muted")
        row.addWidget(self.message, 1)
        row.addWidget(button("Маркеры в MIDI", "soft", self.export_midi))
        row.addWidget(button("Отчёт", "soft", self.export_report))
        row.addWidget(button("Копировать", "chip", self.copy_report))
        middle.box.addLayout(row)
        dock.addWidget(middle, 1)

        self.inspector = Panel(380)
        dock.addWidget(self.inspector)
        root.addLayout(dock, 1)
        self.content = [self.stats, self.lanes, doubts, middle, self.inspector]

        self.start = Start(self)
        self.start.clicked.connect(self.choose)
        self.found = []
        self.retheme()
        self.show_start()

    def retheme(self):
        # радиус больше половины высоты Qt не скругляет совсем, поэтому свой
        self.setStyleSheet("QPushButton#chip, QPushButton#chipon { border-radius: 11px; }")
        self.list.setStyleSheet(
            f"QListWidget {{ background: transparent; border: none; font-size: 12px; }}"
            f"QListWidget::item {{ border-radius: 9px; padding: 3px 6px; color: {T['fg']}; }}"
            f"QListWidget::item:selected {{ background: {T['soft']}; }}")
        self.update()

    def show_start(self, note="", share=None):
        self.start.share, self.start.note = share, note
        self.start.step = "Читаем файл"
        self.start.setGeometry(0, TOP, self.width(), self.height() - TOP)
        self.start.show()
        self.start.raise_()
        self.open_button.setVisible(False)
        for item in self.content:
            item.setEnabled(False)

    # --- файл и разбор -------------------------------------------------------------
    def choose(self):
        masks = " ".join("*" + e for e in TYPES)
        path, _ = QFileDialog.getOpenFileName(self, "Аудио или видео", "", f"Звук и видео ({masks});;Все файлы (*)")
        if path:
            self.load(path)

    def load(self, path, forced_bpm=None):
        self.halt()
        self.job += 1
        number, stop = self.job, threading.Event()
        self.stop_event = stop
        self.path = path
        self.name.setText(os.path.basename(path))
        self.show_start(share=0.0)
        saved = None
        if not forced_bpm:
            try:
                saved = model.load(model.session(self.home, path))
            except OSError:
                pass

        def run():
            audio = result = None
            error = ""
            try:
                audio = voice.read_audio(path)[:, :engine.LONGEST * dsp.RATE]
                result = saved or engine.analyze(
                    audio, lambda s, t: self.work.progress.emit(number, s, t), stop.is_set, forced_bpm)
                if not stop.is_set():
                    write_wav(audio, os.path.join(self.temp.name, f"{number}.wav"))
            except engine.Cancelled:
                return
            except engine.TooShort as problem:
                error = str(problem)
            except Exception as problem:
                error = str(problem) or type(problem).__name__
            if not stop.is_set():
                self.work.done.emit(number, audio, result, error)

        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def progressed(self, number, share, text):
        if number == self.job:
            self.start.share, self.start.step = share, text

    def finished(self, number, audio, result, error):
        if number != self.job:
            return
        if error or result is None:
            return self.show_start("Не получилось: " + (error or "неизвестная ошибка"))
        stats.track("tool.analysis")
        self.audio, self.result = audio, model.prepare(result)
        self.player.setSource(QUrl.fromLocalFile(os.path.join(self.temp.name, f"{number}.wav")))
        self.stats.result = result
        self.stats.listen(None, 0)
        self.lanes.show_result(result)
        self.lanes.reveal = 0.0
        animate(self, 0.0, 1.0, 1500, self.revealing, QEasingCurve.InOutSine)
        self.start.hide()
        self.open_button.setVisible(True)
        for item in self.content:
            item.setEnabled(True)
        self.selected = None
        self.changed()
        self.show_time(0)
        self.setFocus()

    def revealing(self, value):
        self.lanes.reveal = float(value)
        self.lanes.update()

    # --- плеер ---------------------------------------------------------------------
    def playing(self):
        return self.player.playbackState() == QMediaPlayer.PlayingState

    def play(self, at=None, until=None):
        if not self.result:
            return
        self.until = until
        if at is not None:
            self.player.setPosition(int(at * 1000))
            self.lanes.follow(at)
        self.player.play()
        self.play_button.setText("❚❚")
        self.clock.start(30)

    def pause(self):
        self.player.pause()
        self.clock.stop()
        self.play_button.setText("▶")
        if self.result:
            self.stats.listen(None, 0)

    def toggle(self):
        if self.playing():
            return self.pause()
        self.play(0 if self.lanes.position >= self.result["duration"] - .1 else None)

    def seek(self, delta):
        at = max(0.0, min(self.result["duration"] - .05, self.lanes.position + delta))
        self.player.setPosition(int(at * 1000))
        self.lanes.follow(at)
        self.show_time(at)

    def tick(self):
        at = self.player.position() / 1000
        if self.until is not None and at >= self.until:
            self.pause()
            at = self.until - .001
        elif self.player.mediaStatus() == QMediaPlayer.EndOfMedia:
            self.pause()
            at = self.result["duration"]
        else:
            self.stats.listen(self.audio, at)
        self.lanes.follow(at)
        self.show_time(at)

    def show_time(self, at):
        bar = sum(1 for b in self.result["bars"] if b <= at + .01)
        self.time.setText(f"{model.stamp(at)} / {model.stamp(self.result['duration'])} · такт {max(1, bar)}")

    def next_clip(self):
        places = self.result["clips"]
        if places:
            t = places[self.clip_number % len(places)]
            self.clip_number += 1
            self.lanes.reveal_marker({"start": t})
            self.play(max(0, t - .5), t + 1.2)

    # --- выбор и правка ------------------------------------------------------------
    def select(self, item, listen=True):
        self.selected = self.lanes.selected = item
        if item["kind"] != "bpm":
            self.lanes.reveal_marker(item)
        if listen:
            self.play(item["start"], item["end"])
        self.inspect()
        self.mark_list()
        self.lanes.update()

    def jump(self):
        if not self.found:
            return self.toast("Сомнительных мест не осталось")
        now = next((i for i, m in enumerate(self.found) if m is self.selected), None)
        if now is None:  # после правки идём дальше по времени, а не в начало
            after = self.selected["start"] if self.selected else -1
            now = next((i for i, m in enumerate(self.found) if m["start"] > after), 0) - 1
        self.select(self.found[(now + 1) % len(self.found)])

    def mark_list(self):
        row = next((i for i, m in enumerate(self.found) if m is self.selected), -1)
        self.list.setCurrentRow(row)

    def changed(self):
        """После любой правки: список сомнений, инспектор, сохранение."""
        r = self.result
        self.found = model.issues(r)
        self.list.clear()
        kinds = {"chord": "аккорд", "part": "тональность", "meter": "размер"}
        for m in self.found:
            what = "неясно" if m["val"] == "?" else m["val"]
            item = QListWidgetItem(f"{model.stamp(m['start'])}   {kinds[m['kind']]} {what}"
                                   + ("  ?" if m["st"] == "doubt" else ""))
            item.setToolTip(m["why"])
            self.list.addItem(item)
        self.count.setText(f"Стоит проверить: {len(self.found)}" if self.found else "Всё проверено ✓")
        self.mark_list()
        self.inspect()
        self.stats.update()
        self.lanes.update()
        try:
            model.save(model.session(self.home, self.path), r)
        except OSError:
            self.toast("Правки не сохранились: проверь диск")

    def inspect(self):
        box = self.inspector.box

        def clear(layout):
            while layout.count():
                child = layout.takeAt(0)
                if child.widget():
                    child.widget().hide()
                    child.widget().deleteLater()
                elif child.layout():
                    clear(child.layout())

        clear(box)
        item = self.selected
        if not item:
            box.addWidget(label("Выбери участок", "head"))
            hint = label("Щёлкни по аккорду, тональности или флажку: участок заиграет и откроется "
                         "для правки.", "muted")
            hint.setWordWrap(True)
            box.addWidget(hint)
            box.addStretch()
            return
        names = {"chord": "Аккорд", "part": "Тональность", "meter": "Размер", "bpm": "Темп всего трека"}
        box.addWidget(label(f"{names[item['kind']]} · {model.stamp(item['start'])}–{model.stamp(item['end'])}", "muted"))
        value = "—" if item["val"] == "?" else model.key_title(item["val"]) if item["kind"] == "part" else item["val"]
        row = QHBoxLayout()
        big = label(value)
        big.setStyleSheet(f"font-family: '{DISPLAY}'; font-size: 20px; font-weight: 800;")
        row.addWidget(big)
        state = model.STATES[item["st"]]
        if item["kind"] == "chord":
            roman, function = model.degree(self.result, item)
            state += f" · {roman} · {function}" if roman else ""
        row.addWidget(label(state, "accent" if item["st"] == "doubt" else "muted"), 1)
        box.addLayout(row)
        if item["why"] and item["st"] != "ok":
            why = label(item["why"], "muted")
            why.setWordWrap(True)
            box.addWidget(why)
        if item["alt"]:
            row = QHBoxLayout()
            for option in item["alt"]:
                row.addWidget(button(option, "chipon" if option == item["val"] else "chip",
                                     lambda _=False, v=option: self.apply(v)))
            row.addStretch()
            box.addLayout(row)
        row = QHBoxLayout()
        self.entry = QLineEdit("" if item["val"] == "?" else item["val"])
        self.entry.setObjectName("time")
        self.entry.setFixedSize(86, 30)
        self.entry.setPlaceholderText({"bpm": "BPM", "meter": "7/8", "part": "Am"}.get(item["kind"], "Am7"))
        self.entry.returnPressed.connect(lambda: self.apply(self.entry.text()))
        row.addWidget(self.entry)
        row.addWidget(button("Записать", "chip", lambda: self.apply(self.entry.text())))
        if item["kind"] != "bpm" and item["start"] > 0:
            row.addWidget(button("◀ доля", "chip", lambda: self.nudge(-1)))
            row.addWidget(button("доля ▶", "chip", lambda: self.nudge(1)))
        row.addStretch()
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(button("✓ Проверено мной", "chipon" if item["st"] == "ok" else "chip", self.verify))
        row.addWidget(button("↺ Как было", "chip", self.restore))
        row.addWidget(button("▶ Участок", "chip", lambda: self.play(item["start"], item["end"])))
        row.addStretch()
        box.addLayout(row)
        if item["kind"] == "bpm":
            note = label("Другой темп пересчитает такты и аккорды: ручные правки сбросятся.", "muted")
            note.setWordWrap(True)
            box.addWidget(note)
        box.addStretch()

    def apply(self, value):
        item = self.selected
        value = model.tidy(item["kind"], value)
        if not model.valid(item["kind"], value):
            return self.toast("Не понял значение: " + (value or "пусто"))
        if item["kind"] == "bpm" and value != item["val"]:
            self.selected = self.lanes.selected = None
            return self.load(self.path, float(value))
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

    # --- выгрузка ------------------------------------------------------------------
    def toast(self, text):
        self.message.setText(text)
        QTimer.singleShot(4000, lambda: self.message.setText("") if self.message.text() == text else None)

    def export(self, tail, mask, data):
        stem = os.path.splitext(self.path)[0]
        target, _ = QFileDialog.getSaveFileName(self, "Сохранить", stem + tail, mask)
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

    def export_report(self):
        self.export(" (анализ).txt", "Текст (*.txt)", self.report_text().encode("utf-8-sig"))

    def copy_report(self):
        QGuiApplication.clipboard().setText(self.report_text())
        self.toast("Отчёт скопирован")

    # --- окно ----------------------------------------------------------------------
    def open(self, paths=()):
        self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if paths:
            self.load(paths[0])

    def keyPressEvent(self, event):
        if not self.result or self.start.isVisible():
            return super().keyPressEvent(event)
        key = event.key()
        if key == Qt.Key_Space:
            self.toggle()
        elif key == Qt.Key_J or event.nativeVirtualKey() == 74:  # J и в русской раскладке
            self.jump()
        elif key in (Qt.Key_Left, Qt.Key_Right):
            self.until = None
            self.seek(-3 if key == Qt.Key_Left else 3)
        else:
            super().keyPressEvent(event)

    def dragEnterEvent(self, event):
        if any(u.toLocalFile().lower().endswith(TYPES) for u in event.mimeData().urls()):
            event.acceptProposedAction()
            self.start.over = True

    def dragLeaveEvent(self, _):
        self.start.over = False

    def dropEvent(self, event):
        self.start.over = False
        for url in event.mimeData().urls():
            if url.toLocalFile().lower().endswith(TYPES):
                return self.load(url.toLocalFile())

    def toggle_max(self):
        self.showNormal() if self.isMaximized() else self.showMaximized()

    def resizeEvent(self, _):
        if not hasattr(self, "grips"):
            return
        full = self.isMaximized() or self.isFullScreen()
        if full:
            self.clearMask()
        else:
            self.setMask(QRegion(window_shape(self.rect(), RADIUS).toFillPolygon().toPolygon()))
        self.start.setGeometry(0, TOP, self.width(), self.height() - TOP)
        for grip in self.grips:
            grip.setVisible(not full)
            grip.raise_()
        place_grips(self.grips, self.width(), self.height())
        self.drops.move(self.width() - self.drops.width() - 18, 10)
        self.drops.raise_()

    def paintEvent(self, _):
        QPainter(self).fillRect(self.rect(), QColor(T["bg"]))

    def mousePressEvent(self, event):
        top = event.button() == Qt.LeftButton and event.position().y() < TOP
        self.press_at = event.position() if top else None

    def mouseMoveEvent(self, event):
        if self.press_at is not None and (event.position() - self.press_at).manhattanLength() > 4:
            self.press_at = None
            if self.windowHandle():
                self.windowHandle().startSystemMove()

    def mouseReleaseEvent(self, _):
        self.press_at = None

    def closeEvent(self, event):
        if self.result:
            self.pause()
        if self.start.share is not None and self.start.isVisible():
            self.job += 1
            self.stop_event.set()
            self.show_start("Разбор остановлен: окно закрыли")
        super().closeEvent(event)

    def halt(self):
        self.stop_event.set()
        if self.result:
            self.pause()
        self.player.setSource(QUrl())

    def shutdown(self):
        self.job += 1
        self.halt()
        self.temp.cleanup()
