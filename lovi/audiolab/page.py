"""LOVI Audio Editor: страница инструмента.

Сверху — транспорт (в начало, играть, стоп, запись, повтор, время, темп, магнит) и вид «Монтаж /
Микшер». Слева — дорожки, по центру — шкала времени с клипами, справа — инспектор: Клип, Дорожка
(цепочка эффектов), Голос (готовые обработки и тональность), Мастер. Внизу — итоги и масштаб."""
import os
import tempfile
import time

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPen, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMenu, QScrollArea, QVBoxLayout,
                               QWidget)

from ..office import glyphs, ribbon
from ..office.ribbon import menu_style, round_menu
from ..office.details import Capsule, Pill
from ..parts import font
from ..studio import TOP, FullPage
from ..toolparts import painter
from ..voiceparts import Segments, cool, header, place_header
from ..widgets import T, button
from . import core
from .clicks import track as clicks_track
from .parts import HEAD, ROW, RULER, Chip, EqGraph, Glass, Heads, Mixer, Timeline

SIDE = 22
PANEL = 312
AUDIO = (".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wma", ".aiff", ".aif", ".mp4", ".mov",
         ".mkv", ".webm", ".avi")


class Inspector(QWidget):
    """Правая колонка: вкладки и карточки с ползунками «Стекло»."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.tabs = Segments((("clip", "Клип"), ("track", "Дорожка"), ("voice", "Голос"), ("master", "Мастер")),
                             "track", 70, 34, True)
        self.tabs.setParent(self)
        self.tabs.changed.connect(lambda _: self.page.refresh_inspector())
        self.area = QScrollArea(self)
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QScrollArea.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.holder = None

    def resizeEvent(self, _):
        self.tabs.move((self.width() - self.tabs.width()) // 2, 10)
        self.area.setGeometry(8, 54, self.width() - 12, self.height() - 60)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)

    def fill(self, build):
        holder = QWidget()
        holder.setStyleSheet(f"QWidget {{ background: {T['card']}; }}")
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(10, 4, 14, 14)
        lay.setSpacing(10)
        build(lay)
        lay.addStretch(1)
        self.area.setStyleSheet(f"QScrollArea {{ background: {T['card']}; border: none; }}"
                                f"QScrollBar {{ background: transparent; width: 8px; }}"
                                f"QScrollBar::handle {{ background: {T['line']}; border-radius: 3px; min-height: 30px; }}"
                                "QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page "
                                "{ height: 0; background: none; }")
        self.area.setWidget(holder)
        self.holder = holder


def title(text, hint=""):
    label = QLabel(f"<b>{text}</b>" + (f"<br><span style='color:{T['mu']}; font-weight:400'>{hint}</span>" if hint else ""))
    label.setTextFormat(Qt.RichText)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {T['fg']}; font-size: 13px; background: transparent;")
    return label


class Card(QWidget):
    """Плашка эффекта: название, включатель, удалить, вверх/вниз, ползунки."""

    def __init__(self, page, t, index):
        super().__init__()
        self.page, self.t, self.index = page, t, index
        fx = t["fx"][index] if t is not None else page.project.master[index]
        self.fx = fx
        name, group, params = core.EFFECTS[fx["kind"]]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 12, 12)
        lay.setSpacing(4)
        top = QHBoxLayout()
        label = QLabel(f"<b>{name}</b>")
        label.setToolTip(group)
        label.setMinimumWidth(40)
        label.setStyleSheet(f"color: {T['fg']}; font-size: 12px; background: transparent;")
        top.addWidget(label, 1)
        top.setSpacing(2)
        for glyph, tip, slot in (("up", "Выше в цепочке", lambda: self.move(-1)), ("dn", "Ниже", lambda: self.move(1)),
                                 ("save" if fx.get("on", True) else "x", "Включить / выключить", self.toggle),
                                 ("trash", "Убрать эффект", self.remove)):
            chip = Chip(glyph, "", tip)
            chip.setFixedSize(26, 26)
            chip.on = glyph == "save"
            chip.clicked.connect(slot)
            top.addWidget(chip)
        lay.addLayout(top)
        values = {**core.default_params(fx["kind"]), **fx.get("params", {})}
        self.sliders, self.graph = {}, None
        if fx["kind"] == "eq":                      # только кривая (точки тянутся мышью) и меню пресетов
            self.graph = EqGraph(self, values)
            lay.addWidget(self.graph)
            presets = Chip("tune", "Пресет", "Готовые настройки тембра")
            presets.clicked.connect(self.preset_menu)
            lay.addWidget(presets, 0, Qt.AlignLeft)
        for key, text, low, high, default, unit in (() if fx["kind"] == "eq" else params):
            slider = Glass(text, low, high, values[key], unit, None, self, default)
            slider.moved.connect(lambda value, key=key: self.set(key, value))
            slider.settled.connect(lambda _: self.page.edited(record=False))
            self.sliders[key] = slider
            lay.addWidget(slider)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]) if self.fx.get("on", True) else cool())
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, -1, -1), 16, 16)

    def chain(self):
        return self.t["fx"] if self.t is not None else self.page.project.master

    def preset_menu(self):
        menu = round_menu(QMenu(self))
        menu.setStyleSheet(menu_style())
        for name, gains in core.EQ_PRESETS.items():
            menu.addAction(name).triggered.connect(lambda _=False, g=gains: self.apply_preset(g))
        menu.popup(self.cursor().pos())

    def apply_preset(self, gains):
        self.page.before_edit()
        for (_, _, key), gain in zip(core.EQ_BANDS, gains):
            self.fx.setdefault("params", {})[key] = float(gain)
            if key in self.sliders:
                self.sliders[key].set_value(gain)
        if self.graph is not None:
            self.graph.update()
        self.page.edited(record=False)

    def set(self, key, value):
        if self.graph is not None:
            self.graph.update()
        if not getattr(self, "touched", False):
            self.page.before_edit()
            self.touched = True
        self.fx.setdefault("params", {})[key] = value
        self.page.live_change(delay=650)

    def toggle(self):
        self.page.before_edit()
        self.fx["on"] = not self.fx.get("on", True)
        self.page.edited(record=False)
        self.page.refresh_inspector()

    def remove(self):
        self.page.before_edit()
        self.chain().pop(self.index)
        self.page.edited(record=False)
        self.page.refresh_inspector()

    def move(self, step):
        chain = self.chain()
        to = self.index + step
        if 0 <= to < len(chain):
            self.page.before_edit()
            chain.insert(to, chain.pop(self.index))
            self.page.edited(record=False)
            self.page.refresh_inspector()


class AudioPage(FullPage):
    key, title = "audiolab", "LOVI Audio Editor"
    empty = "Открыть звук"
    masks = "Звук и видео (" + " ".join("*" + e for e in AUDIO) + ")"
    want, least = (1280, 820), (1120, 700)
    many = True

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.project = core.Project()
        self.project.master_volume = 0.0
        self.path, self.dirty, self.note = "", False, ""
        self.playhead, self.loop, self.looping = 0.0, None, False
        self.track_index, self.chosen_clips, self.armed = 0, set(), None
        self.past, self.future, self.pending = [], [], None
        self.render_file, self.render_stale, self.want_play = "", True, False
        self.view_mode = "edit"
        self.timeline = Timeline(self)
        self.timeline.changed.connect(lambda: self.edited(record=False))
        self.timeline.picked.connect(self.refresh_inspector)
        self.heads = Heads(self)
        self.mixer = Mixer(self)
        self.mixer.hide()
        self.inspector = Inspector(self)
        self.views = Segments((("edit", "Монтаж"), ("mix", "Микшер")), "edit", 90, 38, True)
        self.views.setParent(self)
        self.views.changed.connect(self.set_view)
        self.chips = {}
        for key, glyph, tip in (("start", "back", "В начало · Home"), ("play", "play", "Играть · Пробел"),
                                ("stop", "stop", "Стоп"), ("rec", "rec", "Запись с микрофона · R"),
                                ("loop", "loop", "Повтор области · L (тяни по линейке)"),
                                ("snap", "magnet", "Магнит: липнуть к долям и краям"),
                                ("click", "metro", "Метроном: щелчки по долям при проигрывании")):
            chip = Chip(glyph, "", tip, self, toggle=key in ("loop", "snap", "click"))
            chip.clicked.connect(lambda key=key: self.transport(key))
            self.chips[key] = chip
        self.chips["snap"].on = True
        self.clock = QLabel(self)
        self.clock.setAlignment(Qt.AlignCenter)
        self.bpm_chip = Chip("tune", "120 BPM", "Темп для сетки и магнита · щёлкни, чтобы задать", self)
        self.bpm_chip.clicked.connect(self.ask_bpm)
        self.cap = Capsule((("undo", "Отменить", "Ctrl+Z", self.undo), ("redo", "Вернуть", "Ctrl+Y", self.redo),
                            ("share", "Отправить · LOVI Drop", "", self.to_drop)), self)
        self.export_btn = button("Экспорт", "acc", self.export_menu)
        self.export_btn.setParent(self)
        self.add_chip = Chip("plus", "Дорожка", "Новая пустая дорожка", self)
        self.add_chip.clicked.connect(self.add_track)
        self.import_chip = Chip("open", "Импорт", "Добавить звук · Ctrl+I", self)
        self.import_chip.clicked.connect(self.browse)
        self.length_pill = Pill("wave", self)
        self.zoom_chip_in = Chip("plus", "", "Крупнее · Ctrl+колесо", self)
        self.zoom_chip_out = Chip("minus", "", "Мельче · Ctrl+колесо", self)
        self.zoom_chip_in.clicked.connect(lambda: self.zoom(1.4))
        self.zoom_chip_out.clicked.connect(lambda: self.zoom(1 / 1.4))
        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.player.mediaStatusChanged.connect(self.media_status)
        self.ticker = QTimer(self)
        self.ticker.setTimerType(Qt.PreciseTimer)
        self.ticker.setInterval(8)          # ~120 раз в секунду: движение головки ограничено только экраном
        self.ticker.timeout.connect(self.tick)
        self.clock_raw, self.clock_pos, self.clock_at, self.meter_at = None, 0.0, 0.0, 0.0
        self.loud = None        # блоки громкости последнего сведения (для LUFS мастера)
        self.metronome = False  # щелчки по долям подмешиваются в сведение для прослушивания
        self.counting = None  # предсчёт перед записью идёт
        self.counted = False
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.timeout.connect(self.rerender)
        from ..toolbox import Work
        self.work = Work(self)
        self.work.finished.connect(self.rendered)
        self.loader = Work(self)
        self.loader.finished.connect(self.loaded_files)
        self.recorder = None
        for combo, slot in (("Space", self.toggle_play), ("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo),
                            ("Ctrl+Shift+Z", self.redo), ("S", lambda: self.split_at(self.playhead)),
                            ("Delete", self.delete_clips), ("Backspace", self.delete_clips), ("Ctrl+D", self.duplicate),
                            ("Home", lambda: self.seek(0)), ("End", lambda: self.seek(self.project.length())),
                            ("R", lambda: self.transport("rec")), ("L", lambda: self.transport("loop")),
                            ("Ctrl+E", self.export_menu), ("Ctrl+I", self.browse), ("Ctrl+=", lambda: self.zoom(1.4)),
                            ("Ctrl+-", lambda: self.zoom(1 / 1.4)), ("M", self.mute_track), ("Ctrl+A", self.select_all),
                            ("Escape", self.deselect), ("Ctrl+M", self.add_marker),
                            ("]", lambda: self.jump_marker(1)), ("[", lambda: self.jump_marker(-1))):
            short = QShortcut(QKeySequence(combo), self)
            short.setContext(Qt.WidgetWithChildrenShortcut)
            short.activated.connect(slot)
        self.restyle()
        self.refresh_inspector()
        self.arrange()

    # --- витрина ---
    def loaded(self):
        return True

    def status(self):
        if self.note:
            return self.note
        count = sum(len(t["clips"]) for t in self.project.tracks)
        if not count:
            return "Многодорожечный монтаж, эффекты и обработка голоса"
        return f"Дорожек {len(self.project.tracks)} · клипов {count}" + (" · изменён" if self.dirty else "")

    def add(self, paths):
        files = [p for p in paths if os.path.splitext(p)[1].lower() in AUDIO]
        if not files:
            return self.box.say("Нужен звук или видео со звуком")
        self.note = "Читаю звук…"
        self.update()

        def job(progress, cancelled):
            done = []
            for n, path in enumerate(files):
                progress(n / len(files), os.path.basename(path))
                done.append((path, core.read(path)))
            return done
        self.loader.start(job)

    def take(self, paths):
        self.add(paths)

    def clear(self):
        pass

    def loaded_files(self, result, error, stopped):
        self.note = ""
        if error:
            self.update()
            return self.box.say("Не получилось открыть: " + error)
        if not result:
            return
        self.before_edit()
        at = self.playhead
        for path, audio in result:
            name = os.path.splitext(os.path.basename(path))[0]
            source = self.project.add_source(audio, name)
            target = self.project.tracks[self.track_index] if self.track_index < len(self.project.tracks) else None
            if target is None or (target["clips"] and len(result) == 1 and self.overlaps(target, at, audio.shape[1] / core.RATE)) \
                    or (len(result) > 1 and target["clips"]):
                target = core.track(name, len(self.project.tracks))
                self.project.tracks.append(target)
            elif not target["clips"]:
                target["name"] = name if target["name"].startswith("Дорожка") else target["name"]
            target["clips"].append(core.clip(source, at if len(result) == 1 else 0.0, audio.shape[1] / core.RATE, name))
            self.track_index = self.project.tracks.index(target)
        self.edited(record=False)
        if self.timeline.pps * self.project.length() < self.timeline.width() * .5 or self.project.length() * self.timeline.pps > self.timeline.width() * 3:
            self.fit()
        self.box.say(f"Добавлено: {len(result)}")

    @staticmethod
    def overlaps(t, start, length):
        return any(c["start"] < start + length and start < c["start"] + c["length"] for c in t["clips"])

    # --- вид ---
    def restyle(self):
        self.clock.setStyleSheet(f"QLabel {{ background: {cool().name()}; color: {T['fg']}; border-radius: 18px; "
                                 f"font-size: 15px; font-weight: 700; font-family: 'Consolas', 'Menlo', monospace; }}")

    def retheme(self):
        self.restyle()
        self.refresh_inspector()
        self.update()

    def arrange(self):
        if not hasattr(self, "inspector"):
            return
        w, h = self.width(), self.height()
        place_header(self, TOP, SIDE)
        self.export_btn.setFixedHeight(40)
        self.export_btn.setIcon(QIcon(glyphs.pixmap("export", "#FFFFFF", 18)))
        self.export_btn.setIconSize(QSize(18, 18))
        self.export_btn.setStyleSheet("min-height: 40px; max-height: 40px; border-radius: 20px; padding: 0 18px;"
                                      " font-weight: 700;")
        self.export_btn.adjustSize()
        right = w - SIDE - self.export_btn.width()
        self.export_btn.move(right, TOP)
        self.cap.move(right - 8 - self.cap.width(), TOP + (40 - self.cap.height()) // 2)
        row = TOP + 54
        self.views.move(SIDE, row)
        order = ("start", "play", "stop", "rec", "loop", "snap", "click")
        x = (w - (len(order) * 40 + 150 + 12 + self.bpm_chip.width())) // 2
        for key in order[:4]:
            self.chips[key].move(x, row + 1)
            x += 40
        self.clock.setGeometry(x + 4, row + 1, 142, 36)
        x += 154
        for key in order[4:]:
            self.chips[key].move(x, row + 1)
            x += 40
        self.bpm_chip.move(x + 4, row + 1)
        self.add_chip.move(w - SIDE - self.add_chip.width() - self.import_chip.width() - 8, row + 1)
        self.import_chip.move(w - SIDE - self.import_chip.width(), row + 1)
        top = row + 52
        bottom = h - 56
        body = bottom - top
        panel = PANEL
        self.inspector.setGeometry(w - SIDE - panel, top, panel, body)
        room = w - 2 * SIDE - panel - 10
        if self.view_mode == "edit":
            self.heads.setGeometry(SIDE, top, HEAD, body)
            self.timeline.setGeometry(SIDE + HEAD, top, room - HEAD, body)
        else:
            self.mixer.setGeometry(SIDE, top, room, body)
        self.heads.setVisible(self.view_mode == "edit")
        self.timeline.setVisible(self.view_mode == "edit")
        self.mixer.setVisible(self.view_mode == "mix")
        self.length_pill.move(SIDE, h - 44)
        self.zoom_chip_out.move(SIDE + room - 76, h - 46)
        self.zoom_chip_in.move(SIDE + room - 36, h - 46)
        self.sync_transport()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        room = self.cap.x() - (SIDE + 52) - 24
        header(p, self.title, self.status(), TOP, SIDE, room)
        if self.view_mode == "edit":
            box = QRectF(self.heads.geometry().united(self.timeline.geometry())).adjusted(-1, -1, 1, 1)
            p.setPen(QPen(QColor(T["line"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 12, 12)

    def set_view(self, key):
        self.view_mode = key
        self.arrange()

    def zoom(self, k):
        line = self.timeline
        anchor = self.playhead
        line.pps = max(4.0, min(1200.0, line.pps * k))
        line.x0 = max(0.0, anchor - line.width() / line.pps / 2)
        line.update()

    def fit(self):
        length = max(10.0, self.project.length() * 1.1)
        self.timeline.pps = max(4.0, (self.timeline.width() - 20) / length)
        self.timeline.x0 = 0.0
        self.timeline.update()

    # --- транспорт ---
    def add_marker(self, at=None):
        """Метка на шкале в точке головки (или в указанной): навигация и привязка клипов."""
        at = round(self.playhead if at is None else at, 3)
        if any(abs(m["at"] - at) < .02 for m in self.project.markers):
            return
        self.before_edit()
        number = max([int(m["name"]) for m in self.project.markers if m["name"].isdigit()] + [0]) + 1
        self.project.markers.append({"id": core.new_id(), "at": at, "name": str(number)})
        self.edited()

    def jump_marker(self, way):
        marks = sorted(m["at"] for m in self.project.markers)
        spots = [m for m in marks if (m > self.playhead + .01 if way > 0 else m < self.playhead - .01)]
        if spots:
            self.seek(min(spots) if way > 0 else max(spots))

    def deselect(self):
        """Снять выделение: сначала отрезок цикла, потом выбранные клипы."""
        if self.loop:
            self.loop, self.looping = None, False
        else:
            self.chosen_clips = set()
        self.sync_transport()
        self.timeline.update()
        self.picked_refresh()

    def picked_refresh(self):
        self.refresh_inspector()

    def sync_transport(self):
        playing = self.player.playbackState() == QMediaPlayer.PlayingState or self.want_play
        self.chips["play"].glyph = "pause" if playing else "play"
        self.chips["play"].on = playing
        self.chips["rec"].on = self.recorder is not None or self.counting is not None
        self.chips["loop"].on = self.looping
        self.chips["snap"].on = self.project.snap
        self.chips["click"].on = self.metronome
        for chip in self.chips.values():
            chip.update()
        self.clock.setText(core.seconds_text(self.playhead))
        self.bpm_chip.text = f"{self.project.bpm:g} BPM"
        self.bpm_chip.update()
        length = self.project.length()
        self.length_pill.say(f"Длина <b style='color:{T['fg']}'>{core.seconds_text(length, False)}</b> · "
                             f"дорожек <b style='color:{T['fg']}'>{len(self.project.tracks)}</b>"
                             + (" · <span style='color:%s'>свожу…</span>" % T["ac"] if self.work.running else ""))

    def transport(self, key):
        if key == "play":
            return self.toggle_play()
        if key == "stop":
            self.stop()
            return self.seek(self.loop[0] if self.looping and self.loop else 0.0)
        if key == "start":
            return self.seek(0.0)
        if key == "rec":
            return self.toggle_record()
        if key == "loop":
            if not self.loop:
                length = self.project.length()
                self.loop = (0.0, length or 8.0)
            self.looping = not self.looping
        if key == "snap":
            self.project.snap = not self.project.snap
        if key == "click":
            self.metronome = not self.metronome
            self.render_stale = True
            if self.player.playbackState() == QMediaPlayer.PlayingState or self.want_play:
                self.later.start(80)
        self.sync_transport()
        self.timeline.update()

    def ask_bpm(self):
        from .tempo import TempoDialog
        has_sound = any(t["clips"] for t in self.project.tracks)
        dialog = TempoDialog(self.window(), self.project.bpm,
                             (lambda: self.project.mix(master=False)) if has_sound else None)
        if dialog.exec():
            self.project.bpm = dialog.value()
            self.sync_transport()
            self.timeline.update()

    def seek(self, second):
        self.playhead = max(0.0, second)
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.setPosition(int(self.playhead * 1000))
            self.anchor(self.playhead)
        self.follow_view()
        self.sync_transport()
        self.timeline.update()

    def follow_view(self):
        line = self.timeline
        x = line.x_of(self.playhead)
        if x > line.width() - 40 or x < 0:
            line.x0 = max(0.0, self.playhead - 40 / line.pps)

    def toggle_play(self):
        if self.player.playbackState() == QMediaPlayer.PlayingState or self.want_play:
            return self.stop()
        if not any(t["clips"] for t in self.project.tracks):
            return self.box.say("Сначала добавь звук: «Импорт» или перетащи файл")
        self.want_play = True
        if self.render_stale or not self.render_file:
            self.rerender()
        else:
            self.start_player()
        self.sync_transport()

    def start_player(self):
        self.player.setSource(QUrl.fromLocalFile(self.render_file))
        self.player.setPosition(int(self.playhead * 1000))
        self.player.play()
        self.anchor(self.playhead)
        self.ticker.start()
        self.sync_transport()

    def media_status(self, status):
        if status == QMediaPlayer.LoadedMedia and self.want_play:
            self.player.setPosition(int(self.playhead * 1000))
            self.player.play()
            self.anchor(self.playhead)
        if status == QMediaPlayer.EndOfMedia:
            if self.looping and self.loop:
                self.seek(self.loop[0])
                self.player.play()
            else:
                self.stop()

    def stop(self):
        self.want_play = False
        self.player.pause()
        self.ticker.stop()
        if self.recorder is not None:
            self.toggle_record()
        self.sync_transport()

    def anchor(self, second):
        """Привязать «часы» головки к моменту: между показаниями плеера время считаем сами."""
        self.clock_raw, self.clock_pos, self.clock_at = self.player.position() / 1000, second, time.perf_counter()

    def tick(self):
        if self.player.playbackState() != QMediaPlayer.PlayingState:
            return
        now = time.perf_counter()
        raw = self.player.position() / 1000
        if raw != self.clock_raw:           # плеер сообщает позицию редкими шагами
            self.clock_raw, self.clock_pos, self.clock_at = raw, raw, now
        guess = self.clock_pos + (now - self.clock_at)
        before = self.playhead
        # между показаниями идём по своим часам; назад без перемотки не прыгаем
        self.playhead = max(before, guess) if abs(guess - before) < .15 else guess
        if self.looping and self.loop and self.playhead >= self.loop[1] > self.loop[0]:
            self.playhead = self.loop[0]
            self.player.setPosition(int(self.playhead * 1000))
            self.anchor(self.playhead)
        line = self.timeline
        scrolled = line.x0
        self.follow_view()
        if line.x0 != scrolled or self.playhead < before:
            line.update()
        else:
            line.playhead_moved(line.x_of(before), line.x_of(self.playhead))
        text = core.seconds_text(self.playhead)
        if text != self.clock.text():
            self.clock.setText(text)
        if self.view_mode == "mix" and now - self.meter_at > .033:
            self.meter_at = now
            self.meter()

    def meter(self):
        """Уровни дорожек (левый и правый канал) под головкой. Только по готовому кэшу: считать фильтры в такте
        проигрывания нельзя. Пока дорожка не пересчитана, уровень плавно спадает. Пики держатся ~1,2 с,
        перегруз (≥ 0 дБ) зажигает красную лампу."""
        import math
        now = time.perf_counter()
        levels = self.mixer.levels
        spot = int(self.playhead * core.RATE)
        project = self.project
        total = int((project.length() + .5) * core.RATE) + (core.RATE * 2 if any(t["fx"] for t in project.tracks) else 0)

        def share(value):
            return max(0.0, min(1.0, 1 + 20 * math.log10(max(value, 1e-5)) / 60))

        def put(key, left, right):
            old = levels.get(key, {"l": 0.0, "r": 0.0, "hold": 0.0, "at": 0.0, "clip": -9.0})
            left, right = max(left, old["l"] * .9), max(right, old["r"] * .9)
            top = max(left, right)
            if top >= old["hold"]:
                old["hold"], old["at"] = top, now
            elif now - old["at"] > 1.2:
                old["hold"] = max(top, old["hold"] - .012)
            if top >= .995:
                old["clip"] = now
            old["l"], old["r"] = left, right
            levels[key] = old

        loud_l = loud_r = 0.0
        for t in project.tracks:
            audio = project.peek(t, total)
            left = right = 0.0
            if audio is not None and not t["mute"] and spot < audio.shape[1]:
                gain = 10 ** (t["volume"] / 20)
                piece = audio[:, spot:spot + 2048]
                if piece.size:
                    pan = max(-1.0, min(1.0, t["pan"]))
                    gl = math.cos((pan + 1) * math.pi / 4) * math.sqrt(2)
                    gr = math.sin((pan + 1) * math.pi / 4) * math.sqrt(2)
                    left = share(float((piece[0] ** 2).mean() ** .5) * gain * gl)
                    right = share(float((piece[1] ** 2).mean() ** .5) * gain * gr)
            put(t["id"], left, right)
            loud_l, loud_r = max(loud_l, left), max(loud_r, right)
        put("master", loud_l, loud_r)
        self.mixer.update()

    # --- сведение для прослушивания ---
    def live_change(self, delay=350):
        self.render_stale = True
        self.dirty = True
        self.timeline.update()
        self.heads.update()
        self.mixer.update()
        if self.player.playbackState() == QMediaPlayer.PlayingState or self.want_play:
            self.later.start(delay)

    def rerender(self):
        if self.work.running:
            return self.later.start(200)
        project = self.project
        master = project.master_volume
        clicks, bpm = self.metronome, project.bpm

        def job(progress, cancelled):
            progress(.1, "Свожу")
            audio = project.mix()
            if master:
                audio = audio * (10 ** (master / 20))
            self.loud = core.loud_blocks(audio)        # громкость считаем без щелчков метронома
            if clicks and audio.shape[1]:
                audio = audio + clicks_track(audio.shape[1], bpm)[None, :]
            folder = os.path.join(tempfile.gettempdir(), "lovi-audiolab")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, f"mix-{time.time_ns()}.wav")
            core.write(audio, path)
            return path
        self.render_stale = False
        self.work.start(job)
        self.sync_transport()

    def rendered(self, result, error, stopped):
        if error:
            self.want_play = False
            self.sync_transport()
            return self.box.say("Не получилось свести: " + error)
        if not result:
            return
        old, self.render_file = self.render_file, result
        if self.want_play:
            was = self.player.position() / 1000 if self.player.playbackState() == QMediaPlayer.PlayingState else self.playhead
            self.playhead = was
            self.start_player()
        if old and os.path.exists(old):
            QTimer.singleShot(3000, lambda: os.path.exists(old) and self._drop(old))
        self.sync_transport()

    @staticmethod
    def _drop(path):
        try:
            os.remove(path)
        except OSError:
            pass

    # --- отмена ---
    def before_edit(self):
        self.pending = self.project.state()

    def edited(self, record=True):
        if record and self.pending is None:
            self.pending = self.project.state()
        if self.pending is not None:
            self.past.append(self.pending)
            self.past = self.past[-80:]
            self.future = []
            self.pending = None
        self.live_change()
        self.refresh_inspector()
        self.sync_transport()
        self.update()

    def undo(self):
        if self.past:
            self.future.append(self.project.state())
            self.project.restore(self.past.pop())
            self.after_restore()

    def redo(self):
        if self.future:
            self.past.append(self.project.state())
            self.project.restore(self.future.pop())
            self.after_restore()

    def after_restore(self):
        self.track_index = min(self.track_index, len(self.project.tracks) - 1)
        self.chosen_clips = set()
        self.live_change()
        self.refresh_inspector()
        self.update()

    # --- клипы и дорожки ---
    def select_clip(self, cid, track):
        self.chosen_clips = {cid}
        self.track_index = track
        self.refresh_inspector()
        self.timeline.update()

    def chosen(self):
        return [(t, c) for t in self.project.tracks for c in t["clips"] if c["id"] in self.chosen_clips]

    def select_all(self):
        self.chosen_clips = {c["id"] for t in self.project.tracks for c in t["clips"]}
        self.timeline.update()

    def split_at(self, second):
        targets = self.chosen() or [(t, c) for t in self.project.tracks for c in t["clips"]
                                     if c["start"] < second < c["start"] + c["length"]
                                     and self.project.tracks.index(t) == self.track_index]
        if not targets:
            return self.box.say("Поставь головку на клип и нажми S")
        self.before_edit()
        made = [self.project.split(c["id"], second) for _, c in targets]
        self.chosen_clips = {m["id"] for m in made if m}
        self.edited(record=False)

    def delete_clips(self):
        if not self.chosen_clips:
            return
        self.before_edit()
        for t in self.project.tracks:
            t["clips"] = [c for c in t["clips"] if c["id"] not in self.chosen_clips]
        self.chosen_clips = set()
        self.edited(record=False)

    def duplicate(self):
        made = set()
        if not self.chosen_clips:
            return
        self.before_edit()
        for t, c in self.chosen():
            twin = dict(c, id=core.new_id(), start=c["start"] + c["length"])
            t["clips"].append(twin)
            made.add(twin["id"])
        self.chosen_clips = made
        self.edited(record=False)

    def add_track(self):
        self.before_edit()
        self.project.tracks.append(core.track(f"Дорожка {len(self.project.tracks) + 1}", len(self.project.tracks)))
        self.track_index = len(self.project.tracks) - 1
        self.edited(record=False)

    def rename_track(self, i):
        name, ok = QInputDialog.getText(self.window(), "Дорожка", "Название:", text=self.project.tracks[i]["name"])
        if ok and name.strip():
            self.before_edit()
            self.project.tracks[i]["name"] = name.strip()
            self.edited(record=False)

    def mute_track(self):
        if self.project.tracks:
            self.before_edit()
            t = self.project.tracks[self.track_index]
            t["mute"] = not t["mute"]
            self.edited(record=False)

    def remove_track(self):
        if len(self.project.tracks) <= 1:
            return self.box.say("Последнюю дорожку не убрать")
        self.before_edit()
        self.project.tracks.pop(self.track_index)
        self.track_index = max(0, self.track_index - 1)
        self.edited(record=False)

    def track_menu(self, where):
        menu = round_menu(QMenu(self))
        menu.setStyleSheet(menu_style())
        menu.addAction("Переименовать").triggered.connect(lambda: self.rename_track(self.track_index))
        menu.addAction("Цвет…").triggered.connect(self.recolour)
        menu.addAction("Новая дорожка").triggered.connect(self.add_track)
        menu.addSeparator()
        menu.addAction("Убрать дорожку").triggered.connect(self.remove_track)
        menu.popup(where)

    def recolour(self):
        anchor = self.heads
        ribbon.palette_menu(anchor, "Цвет дорожки", self.set_colour)

    def set_colour(self, colour):
        if colour:
            self.before_edit()
            self.project.tracks[self.track_index]["colour"] = colour
            self.edited(record=False)

    def clip_menu(self, where):
        menu = round_menu(QMenu(self))
        menu.setStyleSheet(menu_style())
        for glyph, text, slot in (("cut2", "Разрезать по головке\tS", lambda: self.split_at(self.playhead)),
                                  ("copy", "Дублировать\tCtrl+D", self.duplicate),
                                  ("loop", "Задом наперёд", self.reverse),
                                  ("gain", "Нормализовать громкость", self.normalize),
                                  ("noise", "Убрать шум", self.denoise),
                                  ("split", "Убрать паузы", self.remove_pauses),
                                  ("fadein", "Плавное начало 1 с", lambda: self.set_fade("fade_in", 1.0)),
                                  ("fadeout", "Плавный конец 1 с", lambda: self.set_fade("fade_out", 1.0)),
                                  ("export", "Сохранить клип в файл…", self.export_clip), None,
                                  ("trash", "Удалить\tDelete", self.delete_clips)):
            if glyph is None:
                menu.addSeparator()
                continue
            item = menu.addAction(text)
            item.setIcon(QIcon(glyphs.pixmap(glyph, T["fg"], 16)))
            item.triggered.connect(lambda _=False, slot=slot: slot())
        menu.popup(where)

    def reverse(self):
        self.before_edit()
        for _, c in self.chosen():
            c["reverse"] = not c.get("reverse")
        self.edited(record=False)

    def normalize(self):
        self.before_edit()
        for _, c in self.chosen():
            c["gain"] = 0.0
            peak = float(abs(self.project.clip_audio(c)).max() or 0)
            if peak > 1e-4:
                c["gain"] = round(20 * __import__("math").log10(.891 / peak), 1)
        self.edited(record=False)

    def denoise(self):
        """Шумодав для выбранных клипов: чистая копия звука становится новым источником клипа."""
        from PySide6.QtWidgets import QApplication
        done = 0
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.before_edit()
            for _, c in self.chosen():
                audio = self.project.sources.get(c["source"])
                if audio is None:
                    continue
                a = int(c["offset"] * core.RATE)
                piece = audio[:, a:a + int(c["length"] * core.RATE)]
                cleaned = core.denoise(piece)
                name = (c.get("name") or self.project.names.get(c["source"], "звук")) + " · без шума"
                c["source"] = self.project.add_source(cleaned, name)
                c["name"], c["offset"] = name, 0.0
                done += 1
        finally:
            QApplication.restoreOverrideCursor()
        if done:
            self.edited(record=False)
            self.box.say("Шум убран" if done == 1 else f"Шум убран в клипах: {done}")

    def remove_pauses(self):
        """Режет клип на куски с речью и сдвигает их вплотную; клипы правее не двигаются."""
        self.before_edit()
        made, removed = [], 0.0
        for t, c in self.chosen():
            if c.get("reverse"):
                continue
            spans = core.speech_spans(self.project.clip_audio(dict(c, fade_in=0.0, fade_out=0.0, gain=0.0)))
            if len(spans) < 2 and not (spans and (spans[0][0] > .2 or c["length"] - spans[0][1] > .2)):
                continue
            at, pieces = c["start"], []
            for a, b in spans:
                twin = dict(c, id=core.new_id(), start=at, offset=c["offset"] + a, length=b - a,
                            fade_in=min(.02, (b - a) / 3), fade_out=min(.02, (b - a) / 3))
                pieces.append(twin)
                at += b - a
            removed += c["length"] - sum(p["length"] for p in pieces)
            t["clips"].remove(c)
            t["clips"].extend(pieces)
            made += [p["id"] for p in pieces]
        if made:
            self.chosen_clips = set(made)
            self.edited(record=False)
            self.box.say(f"Убрал пауз: {removed:.1f} с")
        else:
            self.pending = None
            self.box.say("Пауз не нашёл")

    def set_fade(self, key, value):
        self.before_edit()
        for _, c in self.chosen():
            c[key] = min(value, c["length"] / 2)
        self.edited(record=False)

    # --- инспектор ---
    def inspector_tab(self, key):
        self.inspector.tabs.select(key)
        self.refresh_inspector()

    def refresh_inspector(self):
        key = self.inspector.tabs.key()
        self.inspector.fill(getattr(self, "panel_" + key))

    def panel_clip(self, lay):
        found = self.chosen()
        if not found:
            lay.addWidget(title("Клип не выбран", "Щёлкни по клипу на шкале. Двойной щелчок режет клип, "
                                                  "края тянутся, а белые кружки сверху — плавные начало и конец."))
            return
        t, c = found[0]
        lay.addWidget(title(c.get("name") or "Клип", f"{core.seconds_text(c['start'])} · длина {core.seconds_text(c['length'])}"))
        for key, text, low, high, unit, step in (("gain", "Громкость клипа", -24, 18, "дБ", .5),
                                                 ("fade_in", "Плавное начало", 0, min(20, c["length"]), "с", .05),
                                                 ("fade_out", "Плавный конец", 0, min(20, c["length"]), "с", .05)):
            slider = Glass(text, low, high, c.get(key, 0.0), unit, step, None, 0.0)
            slider.moved.connect(lambda value, key=key: self.clip_value(key, value))
            slider.settled.connect(lambda _: self.edited(record=False))
            lay.addWidget(slider)
        row = QHBoxLayout()
        for glyph, text, slot in (("cut2", "Разрезать", lambda: self.split_at(self.playhead)), ("copy", "Копия", self.duplicate)):
            chip = Chip(glyph, text, text)
            chip.clicked.connect(slot)
            row.addWidget(chip)
        row.addStretch(1)
        lay.addLayout(row)
        row = QHBoxLayout()
        for glyph, text, slot in (("loop", "Реверс", self.reverse), ("gain", "Нормализовать", self.normalize)):
            chip = Chip(glyph, text, text)
            chip.clicked.connect(slot)
            row.addWidget(chip)
        row.addStretch(1)
        lay.addLayout(row)
        remove = Chip("trash", "Удалить клип", "Delete")
        remove.clicked.connect(self.delete_clips)
        lay.addWidget(remove)

    def clip_value(self, key, value):
        if self.pending is None:
            self.before_edit()
        for _, c in self.chosen():
            c[key] = value
        self.live_change(600)

    def panel_track(self, lay):
        if not self.project.tracks:
            return
        t = self.project.tracks[self.track_index]
        lay.addWidget(title(t["name"], "Эффекты срабатывают сверху вниз. Двойной щелчок по ползунку — как было."))
        for i in range(len(t["fx"])):
            lay.addWidget(Card(self, t, i))
        add = Chip("plus", "Добавить эффект", "Эквалайзер, компрессор, реверб…")
        add.clicked.connect(lambda: self.fx_menu(add, t))
        lay.addWidget(add)

    def fx_menu(self, anchor, t):
        groups = {}
        for kind, (name, group, _) in core.EFFECTS.items():
            if t is None or group != "Мастер":
                groups.setdefault(group, []).append((kind, name))
        menu = round_menu(QMenu(self))
        menu.setStyleSheet(menu_style())
        for group, items in groups.items():
            sub = menu.addMenu(group)
            sub.setStyleSheet(menu_style())
            for kind, name in items:
                sub.addAction(name).triggered.connect(lambda _=False, kind=kind: self.add_fx(t, kind))
        menu.popup(anchor.mapToGlobal(QPoint(0, anchor.height() + 4)))
        self.fx_popup = menu

    def add_fx(self, t, kind):
        self.before_edit()
        chain = t["fx"] if t is not None else self.project.master
        chain.append({"kind": kind, "params": core.default_params(kind), "on": True})
        self.edited(record=False)

    def panel_voice(self, lay):
        if not self.project.tracks:
            return
        t = self.project.tracks[self.track_index]
        lay.addWidget(title("Обработка голоса", f"Для дорожки «{t['name']}». Готовая цепочка заменит её эффекты — "
                                                "потом их можно подкрутить во вкладке «Дорожка»."))
        grid = QVBoxLayout()
        for key, (name, chain) in core.PRESETS.items():
            chip = Chip("spark", name, " → ".join(core.EFFECTS[k][0] for k, _ in chain))
            chip.setFixedWidth(PANEL - 48)
            chip.clicked.connect(lambda key=key: self.apply_preset(key))
            grid.addWidget(chip)
        lay.addLayout(grid)
        pitch = next((fx for fx in t["fx"] if fx["kind"] == "pitch"), None)
        slider = Glass("Тональность", -12, 12, (pitch or {}).get("params", {}).get("semitones", 0), "пт", 1, None, 0)
        slider.moved.connect(lambda value: self.set_pitch(t, value))
        slider.settled.connect(lambda _: self.edited(record=False))
        lay.addWidget(slider)
        speed = next((fx for fx in t["fx"] if fx["kind"] == "speed"), None)
        tempo = Glass("Скорость без смены тона", 50, 200, (speed or {}).get("params", {}).get("percent", 100), "%", 1, None, 100)
        tempo.moved.connect(lambda value: self.set_speed(t, value))
        tempo.settled.connect(lambda _: self.edited(record=False))
        lay.addWidget(tempo)

    def apply_preset(self, key):
        t = self.project.tracks[self.track_index]
        self.before_edit()
        t["fx"] = [{"kind": kind, "params": {**core.default_params(kind), **params}, "on": True}
                   for kind, params in core.PRESETS[key][1]]
        self.edited(record=False)
        self.box.say(f"«{core.PRESETS[key][0]}» на дорожке «{t['name']}»")

    def set_pitch(self, t, value):
        if self.pending is None:
            self.before_edit()
        fx = next((fx for fx in t["fx"] if fx["kind"] == "pitch"), None)
        if fx is None:
            fx = {"kind": "pitch", "params": {}, "on": True}
            t["fx"].insert(0, fx)
        fx["params"]["semitones"] = value
        self.live_change(650)

    def set_speed(self, t, value):
        if self.pending is None:
            self.before_edit()
        fx = next((fx for fx in t["fx"] if fx["kind"] == "speed"), None)
        if fx is None:
            fx = {"kind": "speed", "params": {}, "on": True}
            t["fx"].insert(0, fx)
        fx["params"]["percent"] = value
        self.live_change(650)

    def panel_master(self, lay):
        lay.addWidget(title("Мастер", "Звучит поверх всех дорожек. Для публикации: громкость по стандарту −14 LUFS "
                                      "(YouTube, Spotify) и лимитер."))
        volume = Glass("Общая громкость", -24, 12, self.project.master_volume, "дБ", .5, None, 0.0)
        volume.moved.connect(self.set_master)
        volume.settled.connect(lambda _: self.edited(record=False))
        lay.addWidget(volume)
        for i in range(len(self.project.master)):
            lay.addWidget(Card(self, None, i))
        add = Chip("plus", "Добавить на мастер", "Эквалайзер, компрессор, лимитер, громкость по стандарту")
        add.clicked.connect(lambda: self.fx_menu(add, None))
        lay.addWidget(add)

    def set_master(self, value):
        if self.pending is None:
            self.before_edit()
        self.project.master_volume = value
        self.live_change(500)

    # --- запись ---
    def toggle_record(self):
        if self.recorder is not None:
            recorder, path, start, self.recorder = self.recorder, self.rec_path, self.rec_start, None
            recorder.stop()
            self.stop_session = recorder
            QTimer.singleShot(600, lambda: self.take_recording(path, start))
            self.sync_transport()
            return
        if self.counting is not None:
            return self.cancel_count()
        if self.metronome and not self.counted:
            return self.count_in()
        self.counted = False
        try:
            from PySide6.QtMultimedia import QAudioInput, QMediaCaptureSession, QMediaFormat, QMediaRecorder
        except ImportError:
            return self.box.say("Запись недоступна на этом компьютере")
        session = QMediaCaptureSession(self)
        source = QAudioInput(self)
        session.setAudioInput(source)
        recorder = QMediaRecorder(self)
        session.setRecorder(recorder)
        fmt = QMediaFormat()
        fmt.setFileFormat(QMediaFormat.Wave)
        fmt.setAudioCodec(QMediaFormat.AudioCodec.Wave)
        recorder.setMediaFormat(fmt)
        recorder.setQuality(QMediaRecorder.HighQuality)
        folder = os.path.join(tempfile.gettempdir(), "lovi-audiolab")
        os.makedirs(folder, exist_ok=True)
        self.rec_path = os.path.join(folder, f"Запись {time.strftime('%H-%M-%S')}.wav")
        recorder.setOutputLocation(QUrl.fromLocalFile(self.rec_path))
        recorder.errorOccurred.connect(lambda *_: self.box.say("Микрофон не отвечает: проверь разрешение на запись"))
        self.session_keep = (session, source)
        self.rec_start = self.playhead
        recorder.record()
        self.recorder = recorder
        if any(t["clips"] for t in self.project.tracks):
            self.want_play = True
            self.rerender() if self.render_stale or not self.render_file else self.start_player()
        self.box.say("Идёт запись · R или «Стоп» — закончить")
        self.sync_transport()

    def count_in(self):
        """Предсчёт 1-2-3-4 щелчками метронома перед записью (когда метроном включён)."""
        import numpy as np
        from scipy.io import wavfile
        bpm = max(20.0, self.project.bpm)
        gap = 60.0 / bpm
        samples = int(gap * 4 * core.RATE)
        folder = os.path.join(tempfile.gettempdir(), "lovi-audiolab")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "count-in.wav")
        wavfile.write(path, core.RATE, (np.clip(clicks_track(samples, bpm), -1, 1) * 32767).astype(np.int16))
        self.stop()
        player = QMediaPlayer(self)
        out = QAudioOutput(self)
        player.setAudioOutput(out)
        player.setSource(QUrl.fromLocalFile(path))
        player.play()
        timers = []
        for i in range(4):
            t = QTimer(self)
            t.setSingleShot(True)
            t.timeout.connect(lambda n=i + 1: self.box.say(f"Предсчёт · {n}"))
            t.start(int(i * gap * 1000))
            timers.append(t)
        done = QTimer(self)
        done.setSingleShot(True)
        done.timeout.connect(self.finish_count)
        done.start(int(4 * gap * 1000))
        self.counting = (player, out, timers, done)
        self.sync_transport()

    def finish_count(self):
        if self.counting is None:
            return
        self.counting = None
        self.counted = True
        self.toggle_record()

    def cancel_count(self):
        player, _, timers, done = self.counting
        self.counting = None
        for t in (*timers, done):
            t.stop()
        player.stop()
        self.box.say("Запись отменена")
        self.sync_transport()

    def take_recording(self, path, start):
        real = path
        if not os.path.exists(real):
            folder = os.path.dirname(path)
            found = sorted((os.path.join(folder, f) for f in os.listdir(folder) if f.startswith(os.path.splitext(os.path.basename(path))[0])),
                           key=os.path.getmtime)
            real = found[-1] if found else ""
        if not real:
            return self.box.say("Запись не сохранилась")
        try:
            audio = core.read(real)
        except Exception as problem:
            return self.box.say(f"Запись не прочиталась: {problem}")
        self.before_edit()
        target = next((t for t in self.project.tracks if t["id"] == self.armed), None)
        if target is None:
            target = core.track("Голос", len(self.project.tracks))
            self.project.tracks.append(target)
        name = os.path.splitext(os.path.basename(real))[0]
        source = self.project.add_source(audio, name)
        target["clips"].append(core.clip(source, start, audio.shape[1] / core.RATE, name))
        self.track_index = self.project.tracks.index(target)
        self.edited(record=False)

    # --- экспорт ---
    def export_menu(self):
        if not any(t["clips"] for t in self.project.tracks):
            return self.box.say("Нечего сохранять: добавь звук")
        ribbon.glass_menu(self.export_btn, [("export", "Весь трек…", "mix"), ("mixer", "Каждую дорожку отдельно…", "stems"),
                                            ("loop", "Только область повтора…", "loop")], self.export)

    def export(self, what):
        folder = self.box.host.settings.get("folder", "") or os.path.expanduser("~/Music")
        if what == "stems":
            target = QFileDialog.getExistingDirectory(self.window(), "Куда сохранить дорожки", folder)
            if not target:
                return
        else:
            target, _ = QFileDialog.getSaveFileName(self.window(), "Экспорт", os.path.join(folder, "Микс.mp3"),
                                                    "MP3 (*.mp3);;WAV 24 бит (*.wav);;FLAC (*.flac);;M4A (*.m4a)")
            if not target:
                return
            if not os.path.splitext(target)[1]:
                target += ".mp3"
        project, loop, master = self.project, self.loop, self.project.master_volume

        def job(progress, cancelled):
            made = []
            if what == "stems":
                for n, t in enumerate(project.tracks):
                    progress(n / len(project.tracks), t["name"])
                    audio = project.mix(master=False, only=t["id"])
                    path = os.path.join(target, f"{n + 1:02d} {t['name']}.wav")
                    core.write(audio, path)
                    made.append(path)
                return made
            progress(.2, "Свожу")
            audio = project.mix() * (10 ** (master / 20))
            if what == "loop" and loop:
                audio = audio[:, int(loop[0] * core.RATE):int(loop[1] * core.RATE)]
            core.write(audio, target)
            return [target]
        self.exporter = getattr(self, "exporter", None)
        from ..toolbox import Work
        if self.exporter is None:
            self.exporter = Work(self)
            self.exporter.finished.connect(self.exported)
        self.note = "Сохраняю…"
        self.update()
        self.exporter.start(job)

    def exported(self, result, error, stopped):
        self.note = ""
        self.update()
        if error:
            return self.box.say("Не получилось: " + error)
        if result:
            self.outputs = result
            self.dirty = False
            self.box.say(f"Сохранено: {os.path.basename(result[0])}" + (f" и ещё {len(result) - 1}" if len(result) > 1 else ""))

    def export_clip(self):
        found = self.chosen()
        if not found:
            return
        _, c = found[0]
        folder = self.box.host.settings.get("folder", "") or os.path.expanduser("~/Music")
        target, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить клип", os.path.join(folder, (c.get("name") or "Клип") + ".wav"),
                                                "WAV (*.wav);;MP3 (*.mp3);;FLAC (*.flac)")
        if target:
            core.write(self.project.clip_audio(c), target)
            self.box.say("Клип сохранён")

    def to_drop(self):
        if not any(t["clips"] for t in self.project.tracks):
            return
        folder = os.path.join(tempfile.gettempdir(), "lovi-audiolab")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "Микс.mp3")
        core.write(self.project.mix() * (10 ** (self.project.master_volume / 20)), path)
        self.box.send([path], "phone")

    def hideEvent(self, event):
        if hasattr(self, "player"):
            self.stop()
        super().hideEvent(event)
