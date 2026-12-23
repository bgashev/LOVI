"""«Анализ звука», макет «Пульт»: большой инструмент внутри главного окна."""
import os
import subprocess
import tempfile
import threading

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QFileDialog, QLineEdit, QWidget

from .. import convert, engine as downloader, stats, store, toolwork, voice
from ..store import data_dir
from ..studio import TOP, FullPage, Invite, card, drop_menu, text
from ..toolparts import field_rect, painter
from ..voiceparts import Segments, cool
from ..widgets import T, Segmented, button, label
from . import apart, backing, beatnet, chordnet, dsp, engine, model, rhythm
from . import speech
from .apart import write_wav
from .cosmos import NoteBeam, StarDust
from .icons import IconButton
from . import pulse
from .pulse import Metronome
from .scoreview import ScoreView, split_name
from .vocalcard import VocalCard
from .wordsview import WordsView
from .deck import Now
from .lanes import LEFT, Stats, Timeline

RATES = (1.0, .85, .7, .5)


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
        self.title.setStyleSheet("font-family: 'LOVI Head'; font-size: 22px; "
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
    result = None          # окно может спрятаться раньше, чем страница собрана
    masks = "Звук и видео (%s);;Все файлы (*)" % " ".join(
        "*" + e for e in (*convert.AUDIO_TYPES, *convert.VIDEO_TYPES))
    slowed = Signal(int, float, str)
    vocal_step = Signal(int, float, str)
    vocal_done = Signal(int, object, str)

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
        self.invite = Invite(self, "Брось сюда песню или видео",
                             "Аккорды, тональности, разделы, темп и ноты · до 15 минут", self.browse)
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
        self.metronome = Metronome(self.temp.name, self)
        self.play_btn = IconButton("play", "", self.toggle, "go")
        self.play_btn.setAccessibleName("Играть или пауза")
        self.prev_btn = IconButton("prev", "", lambda: self.section_step(-1), "flat")
        self.next_btn = IconButton("next", "", lambda: self.section_step(1), "flat")
        self.loop_btn = IconButton("loop", "Петля", self.toggle_loop, "flat")
        self.rate_btn = IconButton("", "×1", self.change_rate, "flat")
        self.out_btn = IconButton("out", "", lambda: self.lanes.zoom(1.6), "flat")
        self.in_btn = IconButton("in", "", lambda: self.lanes.zoom(.6), "flat")
        self.fit_btn = IconButton("fit", "", self.lanes.fit, "flat")
        self.move_btn = IconButton("move", "", self.next_move, "flat")
        self.follow_btn = IconButton("aim", "Следить", self.toggle_follow, "flat")
        self.follow_btn.set_on(True)
        self.metro_btn = IconButton("metro", "Метроном", self.toggle_metro, "flat")
        tips = ((self.prev_btn, "Предыдущий раздел"), (self.next_btn, "Следующий раздел"),
                (self.loop_btn, "Крутить текущий раздел по кругу (L)"),
                (self.rate_btn, "Замедлить без изменения высоты"), (self.out_btn, "Отдалить"),
                (self.in_btn, "Приблизить (колесо с Ctrl)"), (self.fit_btn, "Весь трек"),
                (self.move_btn, "Послушать следующий переход тональности"),
                (self.follow_btn, "Дорожки едут за бегунком"),
                (self.metro_btn, "Ровный щелчок в среднем темпе трека или выбранного отрывка"))
        self.transport = [self.play_btn]
        self.play_btn.setParent(self)
        for item, tip in tips:
            item.setToolTip(tip)
            item.setAccessibleName(tip)
            item.setParent(self)
            self.transport.append(item)
        self.clock_text = label("")
        self.clock_text.setParent(self)
        self.clock_text.setStyleSheet("font-family: 'LOVI Head'; font-size: 12px; "
                                      "font-weight: 800;")
        # «Партитура» главная, «Клавиши» по желанию, «Разбор» — дорожки со всеми правками
        self.views = Segments([("sheet", "Партитура"), ("keys", "Клавиши"), ("desk", "Разбор")], "desk", 100, 44, True)
        self.views.setParent(self)
        self.views.changed.connect(self.show_view)
        self.voice_btn = IconButton("voice", "Убрать вокал", self.toggle_voice, "flat", self)
        self.another_btn = IconButton("file", "Другой файл", self.browse, "flat", self)
        self.export_btn = IconButton("export", "Экспорт", self.export_menu, "flat", self)
        self.group = (self.voice_btn, self.another_btn, self.export_btn)
        self.group_box = QRect()
        self.actions += [self.views]
        self.transport_box = QRect()
        self.capsules = []
        self.found = []
        self.listen_to = Segmented([("full", "Оригинал"), ("minus", "Без вокала")], "full", 96, 36, True)
        self.listen_to.setParent(self)
        self.listen_to.changed.connect(self.change_source)
        self.minus_file = ""
        self.source = "full"
        self.versions, self.mode = {}, "voice"
        self.vocal_token, self.vocal_busy, self.revision, self.written = 0, False, 0, -1
        self.score = ScoreView(self)
        self.score.built.connect(self.on_score)
        self.score.stepped.connect(lambda share, line: self.beam.progress(share, line))
        self.score.closed.connect(self.close_notes)
        self.score.changed.connect(self.save)
        self.score.opened.connect(self.open_chord)
        self.card = VocalCard(self)
        self.vocal_step.connect(self.on_vocal_step)
        self.vocal_done.connect(self.on_vocal_done)
        self.kind = Segmented([("music", "Разбор музыки"), ("words", "Расшифровка")], "music",
                              132, 36, True)
        self.kind.setParent(self)
        self.kind.changed.connect(self.change_kind)
        self.words = WordsView(self)
        self.words.closed.connect(self.leave_words)
        self.back_to_notes, self.talk = False, False
        self.words_btn = IconButton("doc", "Расшифровка", self.open_words, "flat", self)
        self.group = (self.words_btn, *self.group)
        self.dust, self.beam = StarDust(self), NoteBeam(self)
        self.show_state()

    # --- что видно -------------------------------------------------------------------
    def loaded(self):
        return self.result is not None

    def heading_text(self):
        return split_name(self.path)[0] if self.path and self.result else self.title

    def status(self):
        if self.note:
            return self.note
        if self.writing():
            return "Расшифровка: всё считается на этом компьютере"
        if not (self.path and self.result):
            return "Всё считается на этом компьютере"
        kind = os.path.splitext(self.path)[1][1:].upper()
        length = self.result.get("duration")
        time = f"{int(length) // 60}:{int(length) % 60:02d}" if length else ""
        return " · ".join(x for x in (split_name(self.path)[1], kind, time) if x)

    def skin(self):
        """«Назад» и «Разделы» — на той же прохладной подложке, что и все капсулы страницы."""
        base, over = cool().name(), T["card"]
        for item in (self.back_btn, self.nav_btn):
            item.setStyleSheet(f"QPushButton {{ background: {base}; border: none; "
                               f"border-radius: 22px; }} QPushButton:hover {{ background: {over}; }}")

    def arrange(self):
        """Справа: «Разделы», общая плашка действий и главная кнопка «Ноты»."""
        super().arrange()
        self.skin()
        shown = [b for b in self.group if not b.isHidden()]
        self.group_box = QRect()
        if not shown:
            return
        right = self.nav_btn.x()   # правый край шапки: «Разделов» больше нет
        tight = self.width() < 1100   # на узком окне в плашке остаются одни значки
        widths = []
        for item in self.group:
            item.setToolTip(item.text() if tight else "")
        for item in shown:
            widths.append(44 if tight else item.sizeHint().width() - 6)
        left = right - sum(widths) - 2 * (len(shown) - 1) - 8
        self.group_box = QRect(left, TOP + 4, right - left, 44)
        x = left + 4
        for item, wide in zip(shown, widths):
            item.compact = tight
            item.setGeometry(x, TOP + 8, wide, 36)
            x += wide + 2
        x = left - 8
        if not self.views.isHidden():
            self.views.set_cell(84 if tight else 100)
            x -= self.views.width()
            self.views.move(x, TOP + 4)
            x -= 8
        self.head_edge = x
        self.layout_page(self.body())

    def show_state(self):
        ready = self.result is not None and not self.work.running
        notes = ready and not self.score.isHidden()
        writing = self.writing()
        self.kind.setVisible(self.result is None)
        self.words.setVisible(writing)
        self.words_btn.setVisible(ready and not writing and self.talk)   # на песне она пишет кашу
        self.invite.setVisible(not ready and not writing)
        ready = ready and not writing
        notes = notes and not writing
        for item in (self.stats, self.lanes, self.clock_text, *self.transport):
            item.setVisible(ready and not notes)
        for item in (self.views, self.voice_btn, self.another_btn, self.export_btn):
            item.setVisible(ready)
        self.pick_view(self.score.look if notes else "desk")
        self.listen_to.setVisible(ready and not notes and bool(self.minus_file))
        self.now.setVisible(ready and not notes)
        if not ready:
            self.inspector.hide()
            self.fragment_bar.hide()
        self.move_btn.setVisible(ready and not notes and bool(model.changes(self.result)))
        if writing:
            self.words.raise_()
        self.arrange()
        self.update()

    def refresh(self):
        self.show_state()

    def layout_page(self, area):
        empty = self.result is None
        under = field_rect(self.width(), self.height()) if empty else area
        self.kind.move((self.width() - self.kind.width()) // 2, TOP + 4)     # в шапке, как режимы LOVI Photo
        if empty:
            self.head_edge = min(self.head_edge, self.kind.x() - 14)       # подпись не заезжает под него
        self.words.setGeometry(under)
        self.invite.setGeometry(under)
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        self.stats.setGeometry(x, y, w, Stats.HIGH)
        top = y + Stats.HIGH + 10
        bottom = y + h
        # низ: «играть», время, плашка «Сейчас», справа две капсулы с кнопками
        deck = Now.HIGH + 10
        self.transport_box = QRect(x, bottom - deck, w, deck)
        under_y = bottom - deck
        cover = 128    # карточки «разбор места» и «отрывок» всплывают над нижней панелью и накрывают низ дорожек
        self.inspector.setGeometry(x + 8, under_y - cover + 2, w - 16, cover)
        self.fragment_bar.setGeometry(x + 8, under_y - cover + 2, w - 16, cover)
        self.lanes.setGeometry(x, top, w, max(150, under_y - 10 - top))
        mid = under_y + (deck - 52) // 2
        self.play_btn.setGeometry(x + 6, mid, 52, 52)
        self.clock_text.setGeometry(x + 66, mid, 128, 52)
        tight = w < 1040
        self.loop_btn.setText("" if tight else "Петля")
        tight = w < 1240    # подписи «Следить» и «Метроном» уступают место значкам
        self.follow_btn.compact = self.metro_btn.compact = tight
        for item in (self.follow_btn, self.metro_btn):
            item.setToolTip(item.text() if tight and item.text() else item.toolTip())
        row, side = 44, 6
        first = (self.prev_btn, self.next_btn, self.loop_btn, self.rate_btn)
        second = [self.follow_btn, self.out_btn, self.in_btn, self.fit_btn]
        if not self.move_btn.isHidden():
            second.append(self.move_btn)
        second.append(self.metro_btn)

        def span(items):
            return sum(44 if (i.compact or not i.text()) and i is not self.rate_btn
                       else i.sizeHint().width() - (8 if tight and i.text() else 0) for i in items) \
                + 2 * (len(items) - 1) + 2 * side
        right = x + w
        widest = max(span(first), span(second))
        self.capsules = []
        for items, y0 in ((first, under_y + 4), (second, under_y + 4 + row + 10)):
            width = span(items)
            box = QRect(right - width, y0 - 3, width, row + 6)
            self.capsules.append(box)
            cx = box.x() + side
            for item in items:
                wide = 44 if (item.compact or not item.text()) and item is not self.rate_btn else \
                    item.sizeHint().width() - (8 if tight and item.text() else 0)
                item.setGeometry(cx, y0, wide, row)
                cx += wide + 2
        left_edge = right - widest - 12
        self.listen_to.set_cell(86 if tight else 104)
        self.listen_to.move(left_edge - self.listen_to.width(), under_y + 4)
        gap_left = self.listen_to.x() - 10 if not self.listen_to.isHidden() else left_edge
        self.now.setGeometry(x + 198, under_y + 1, max(300, gap_left - (x + 198)), Now.HIGH)
        self.score.setGeometry(area)
        for item in (self.dust, self.beam):
            if not item.isHidden():
                item.setGeometry(self.rect())
        if not self.card.isHidden():
            self.card.arrange()

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.group_box.isEmpty():
            p = painter(self)
            p.setPen(Qt.NoPen)
            p.setBrush(cool())
            p.drawRoundedRect(QRectF(self.group_box), 22, 22)
        if self.result is not None and not self.work.running and self.score.isHidden() \
                and not self.writing():
            q = painter(self)
            q.setPen(Qt.NoPen)
            q.setBrush(cool())
            for box in self.capsules:
                q.drawRoundedRect(QRectF(box), box.height() / 2, box.height() / 2)

    def retheme(self):
        super().retheme()
        self.skin()
        self.words.retheme()
        self.score.skin()
        self.score.update()
        self.lanes.redraw()
        self.now.update()

    # --- файл и разбор ---------------------------------------------------------------
    def add(self, paths):
        if self.writing():
            self.words.load(paths[0])
        else:
            self.load(paths[0])

    # --- расшифровка -----------------------------------------------------------------
    def writing(self):
        """Открыта «Расшифровка»: файлы идут в неё."""
        return self.kind.key() == "words"

    def change_kind(self, kind):
        if kind == "words":
            self.pause()
            self.words.show_state()
        self.show_state()
        self.arrange()
        self.update()

    def open_words(self):
        """Тот же файл, что разобран, — в текст."""
        self.back_to_notes = not (self.score.isHidden() and self.beam.isHidden())
        if self.back_to_notes:          # экран нот убираем: два экрана друг на друге не живут
            self.score.close_view()
        self.kind.select("words")
        if self.path and self.words.path != self.path:
            self.words.load(self.path)

    def leave_words(self):
        """Из «Расшифровки» — туда, откуда пришли."""
        self.kind.select("music")
        back, self.back_to_notes = self.back_to_notes, False
        if back:
            self.open_notes()

    def load(self, path, forced_bpm=None):
        if self.work.running:
            return
        self.halt()
        self.drop_voice()
        if not self.score.isHidden():
            self.score.close_view()
        self.written = -1
        if forced_bpm:      # такты поедут: разбор без вокала пересчитаем заново
            try:
                os.remove(self.session_file("clean", path))
            except OSError:
                pass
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

        wav = os.path.join(self.temp.name, f"{number}.wav")

        def job(progress, cancelled):
            progress(0.0, "Читаем файл")
            if not saved:       # считает отдельный процесс: пыль летит без рывков
                try:
                    result, audio = apart.run("read", {"path": path, "bpm": forced_bpm, "wav": wav},
                                              None, progress, cancelled)
                    return [audio, result]
                except apart.Unavailable:
                    pass
            try:
                audio = voice.read_audio(path)[:, :engine.LONGEST * dsp.RATE]
                result = saved or engine.analyze(
                    audio, progress, cancelled, forced_bpm,
                    grid=None if forced_bpm else beatnet.maker(progress, cancelled),
                    chords=chordnet.maker(progress, cancelled))
            except engine.Cancelled:
                raise toolwork.Cancelled()
            except engine.TooShort as problem:
                raise toolwork.Failed(str(problem))
            write_wav(audio, wav)
            return [audio, result]

        self.invite.busy(0.0, "Читаем файл")
        self.fresh_run = saved is None
        if self.fresh_run:      # новый разбор — со звёздной пылью; сохранённый открывается сразу
            self.dust.start(os.path.basename(path), self.work.cancel)
        self.work.start(job)
        self.show_state()
        self.box.busy.emit()

    def on_progress(self, share, caption):
        if self.words.busy:
            return self.words.on_progress(share, caption)
        self.invite.busy(share, caption)
        self.dust.progress(share, caption)

    def on_finished(self, result, error, stopped):
        if self.words.busy:
            return self.words.on_finished(result, error, stopped)
        self.invite.busy(None)
        if error or stopped or not result:
            self.invite.problem = "Разбор остановлен" if stopped else \
                "Не получилось: " + (error or "неизвестная ошибка")
            if error:
                stats.track("tool.fail")
            self.dust.stop()
        else:
            self.show_result(*result)
            stats.track("tool.analysis")
        self.show_state()
        if self.result and not error and not stopped and not self.writing() \
                and store.load_settings().get("notes_view") != "desk":
            self.dust.stop()        # сразу к нотам; кто ушёл в «Разбор», тому открываем его
            self.open_notes()
        elif self.result and not self.dust.isHidden():
            top, high = self.lanes.rows()["wave"]
            self.dust.land(QRectF(self.lanes.pos().x() + LEFT, self.lanes.y() + top, self.lanes.track(), high),
                           self.result["wave"])
        self.box.busy.emit()

    def show_result(self, audio, result):
        self.audio, self.result = audio, model.prepare(result)
        self.talk = speech.is_speech(audio)
        self.rate = 1.0
        self.rate_btn.setText("×1")
        self.loop = False
        self.loop_btn.set_on(False)
        self.versions, self.mode = {"voice": self.result}, "voice"
        self.player.setSource(QUrl.fromLocalFile(os.path.join(self.temp.name, f"{self.number}.wav")))
        self.stats.result = self.result
        self.lanes.show_result(self.result)
        self.fragment_bar.hide()
        self.now.show_result(self.result)
        self.metronome.reset()
        self.lanes.reveal = 1.0
        self.selected = None
        self.changed()
        self.show_time(0)
        self.setFocus()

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
        self.play_btn.set_icon("pause")
        self.clock.start(33)

    def pause(self):
        self.player.pause()
        self.clock.stop()
        self.play_btn.set_icon("play")

    def toggle(self):
        if not self.result:
            return
        if self.playing():
            return self.pause()
        self.play(0 if self.lanes.position >= self.result["duration"] - .1 else None)

    def move_head(self, at):
        self.lanes.follow(at)
        self.now.follow(at)
        if self.metronome.on:
            times, numbers = self.metro_grid()
            self.metronome.follow(at, times, pulse.number_at(times, numbers, at))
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

    def toggle_follow(self):
        self.lanes.follows = not self.lanes.follows
        self.follow_btn.set_on(self.lanes.follows)

    def metro_grid(self):
        """Сетка метронома: один средний темп на выбранный отрывок, петлю или весь трек."""
        r = self.result
        span = self.lanes.fragment or (self.lanes.loop if self.loop else None)
        key = (id(r), tuple(span) if span else None)
        if getattr(self, "grid_key", None) != key:
            self.grid_key = key
            self.grid = pulse.steady(r.get("beats") or [], r.get("bars") or [], r.get("size") or 4,
                                     *(span or (None, None)), duration=r.get("duration"))
            self.metronome.reset(self.lanes.position, self.grid[0])
        return self.grid

    def toggle_metro(self):
        self.metronome.on = not self.metronome.on
        self.metro_btn.set_on(self.metronome.on)
        if self.result:
            self.grid_key = None
            self.metronome.reset(self.lanes.position, self.metro_grid()[0])

    def toggle_loop(self):
        self.loop = not self.loop
        self.loop_btn.set_on(self.loop)
        if self.loop:
            found, index = self.section_at(self.lanes.position)
            self.lanes.loop = (found[index][0], found[index][1])
        else:
            self.lanes.loop = None
        self.lanes.update()

    def change_rate(self):
        rate = RATES[(RATES.index(self.rate) + 1) % len(RATES)] if self.rate in RATES else 1.0
        source = self.source_file()
        if rate == 1.0:
            return self.slow_ready(self.number, rate, source)
        target = f"{source[:-4]}-{int(rate * 100)}.wav"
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

    def source_file(self):
        """Что играть на обычной скорости: оригинал или минус."""
        if self.source == "minus" and self.minus_file:
            return self.minus_file
        return os.path.join(self.temp.name, f"{self.number}.wav")

    def change_source(self, key):
        if key == self.source or not self.result:
            return
        self.source = key
        at, resume = self.lanes.position, self.playing()
        self.pause()
        self.rate = 1.0
        self.rate_btn.setText("×1")
        self.pending = (at, resume)
        self.player.setSource(QUrl.fromLocalFile(self.source_file()))

    # --- без вокала --------------------------------------------------------------------
    def session_file(self, mode, path=None):
        base = model.session(self.home, path or self.path)
        return base if mode == "voice" else base[:-5] + "-clean.json"

    def drop_voice(self):
        """Забыть всё о минусе: открывается другой файл."""
        self.vocal_token += 1
        self.vocal_busy = False
        self.card.hide()
        self.minus_file, self.source, self.versions, self.mode = "", "full", {}, "voice"
        self.listen_to.select("full")
        self.lanes.fresh = []
        self.voice_btn.set_on(False)
        self.voice_btn.setText("Убрать вокал")
        self.arrange()

    def toggle_voice(self):
        if not self.result or self.vocal_busy:
            return self.card.show() if self.vocal_busy else None
        if "clean" in self.versions:
            self.card.hide()
            return self.switch("voice" if self.mode == "clean" else "clean")
        extra = "" if voice.ready() else " Сначала скачается нейросеть, 64 МБ."
        self.card.show_card(
            "Убрать вокал из разбора?",
            "Голос мешает слышать аккорды. Нейросеть отделит его на этом компьютере, и аккорды, "
            "тональности, строй и разделы пересчитаются по минусу. Темп и такты останутся прежними, "
            "проверенное тобой не изменится. Бэк-вокал тоже уйдёт. Первый раз это несколько минут, "
            "дальше переключается сразу." + extra,
            [("Убрать вокал", self.start_voice, "go"), ("Не надо", self.card.hide, "soft")])

    def cancel_voice(self):
        self.vocal_token += 1
        self.vocal_busy = False
        self.card.hide()

    def start_voice(self):
        self.vocal_busy = True
        self.vocal_token += 1
        token, path, audio, home = self.vocal_token, self.path, self.audio, self.home
        saved_file = self.session_file("clean")
        minus_cache = backing.cache(model.session(home, path))
        playable = os.path.join(self.temp.name, f"{self.number}-minus.wav")
        forced = float(self.result["bpm"]["val"]) if self.result["bpm"]["st"] == "ok" else None
        self.card.show_card("Убираю вокал", "Начинаю… Разбор можно смотреть и слушать.",
                            [("Остановить", self.cancel_voice, "soft")], 0.0)

        def stopped():
            return token != self.vocal_token

        original = self.result["sections"]

        def work():
            try:
                minus = backing.make(audio, minus_cache,
                                     lambda v, line: self.vocal_step.emit(token, v * .85, line), stopped)
                part = backing.share(audio, minus)
                sung = backing.sung_parts(audio, minus, original)
                made = None
                if part <= backing.ONLY:
                    made = model.load(saved_file)
                    if not made:
                        self.vocal_step.emit(token, .87, "Заново слушаю аккорды")
                        made = engine.analyze(
                            audio, lambda v, line: self.vocal_step.emit(token, .87 + v * .13, line),
                            stopped, forced, backing=minus,
                            grid=None if forced else beatnet.maker(cancelled=stopped),
                            chords=chordnet.maker(cancelled=stopped))
                        shares = backing.sung_parts(audio, minus, made["sections"])
                        made["sections"] = backing.name_by_voice(made["sections"], shares)
                        made["sung"] = backing.sung_parts(audio, minus, made["sections"])
                    if made is not None and "sung" not in made:
                        made["sung"] = backing.sung_parts(audio, minus, made["sections"])
                    write_wav(minus, playable)
                if not stopped():
                    self.vocal_done.emit(token, (made, part, playable, sung), "")
            except (toolwork.Cancelled, engine.Cancelled):
                pass
            except Exception as problem:
                if not stopped():
                    self.vocal_done.emit(token, None, str(problem)[:160] or "неизвестная ошибка")

        threading.Thread(target=work, daemon=True).start()

    def on_vocal_step(self, token, share, line):
        if token == self.vocal_token and self.vocal_busy:
            self.card.progress(share, f"{line} · {share * 100:.0f}%. Разбор можно смотреть и слушать.")

    def on_vocal_done(self, token, made, error):
        if token != self.vocal_token or not self.result:
            return
        self.vocal_busy = False
        ok = [("Понятно", self.card.hide, "go")]
        if error:
            return self.card.show_card("Не получилось", error + ". Разбор остался как был.", ok)
        result, part, playable, sung = made
        self.versions["voice"]["sung"] = sung
        self.lanes.redraw()
        if result is None:
            return self.card.show_card("Оставил с вокалом", backing.verdict(part), ok)
        self.versions["clean"] = model.prepare(result)
        self.minus_file = playable
        self.switch("clean")
        count = len(self.lanes.fresh)
        line = backing.verdict(part) or (
            f"Изменилось мест: {count}, они отмечены оранжевой чертой под аккордами. Темп и такты "
            "не менялись. Кнопка «Вокал убран» возвращает прежний разбор." if count else
            "Аккорды совпали с прежними: голос им не мешал.")
        self.card.show_card("Готово: без вокала", line, ok)
        stats.track("tool.analysis.novocal")

    def switch(self, mode):
        """Показать другой разбор: с вокалом или без. Позиция и масштаб не меняются."""
        if mode == self.mode or mode not in self.versions:
            return
        if self.selected:
            self.close_inspector()
        other = backing.carry(self.result, self.versions[mode])
        self.mode, self.result = mode, other
        self.stats.result = self.lanes.result = other
        self.lanes.fresh = backing.differences(other, self.versions["voice"]) if mode == "clean" else []
        self.now.show_result(other)
        self.now.follow(self.lanes.position, force=True)
        self.voice_btn.set_on(mode == "clean")
        self.voice_btn.setText("Вокал убран" if mode == "clean" else "Убрать вокал")
        if self.minus_file:   # звук идёт за разбором: убрали вокал — играет минус
            heard = "minus" if mode == "clean" else "full"
            self.listen_to.select(heard)
            self.change_source(heard)
        self.arrange()
        self.changed()
        self.show_state()
        if not self.score.isHidden():
            self.open_notes()

    # --- ноты --------------------------------------------------------------------------
    def pick_view(self, key):
        """Показать в шапке, какой вид открыт, никуда не переходя."""
        if self.views.key() != key:
            self.views.blockSignals(True)
            self.views.select(key)
            self.views.blockSignals(False)

    def show_view(self, key):
        settings = store.load_settings()
        if settings.get("notes_view") != key:
            store.save_settings({**settings, "notes_view": key})
        if key == "desk":
            return self.score.close_view()
        self.score.set_look(key)
        self.pick_view(key)
        if self.score.isHidden():
            self.open_notes()

    def open_chord(self, chord):
        """Аккорд из карточки «Сейчас»: открыть его в разборе, чтобы проверить или поправить."""
        self.score.close_view()
        if any(c is chord for c in self.result["chords"]):
            self.select(chord)
            self.lanes.reveal_marker(chord)

    def open_notes(self):
        if not self.result:
            return
        self.pause()
        if self.score.isHidden():
            self.score.moment = self.lanes.position
        self.card.setVisible(False)
        if self.written == self.revision and self.score.level in self.score.made:
            self.score.show()
            self.score.raise_()
            self.score.seek(self.score.moment)
            self.score.setFocus()
            return self.show_state()
        names = []
        for chord in self.result["chords"]:
            if chord["val"] != "?" and chord["val"] not in names:
                names.append(chord["val"])
        self.beam.chords = names[:8] or ["C"]
        self.beam.start(os.path.basename(self.path), self.score.close_view)
        self.written = self.revision
        self.score.open(self.result, self.path)

    def on_score(self, token, *_):
        if token != self.score.token:
            return
        if self.score.tuned:       # ноты поправили аккорды: пульт показывает уже исправленные
            self.score.tuned = 0
            if self.selected and self.selected["kind"] == "chord":
                self.selected = None
            self.changed()
            self.written = self.revision
        elif self.score.level in (1, 4): # услышанные ноты лежат в разборе: второй раз слушать не придётся
            self.save()
        if self.beam.isHidden():
            return
        self.score.show()
        self.score.raise_()
        self.score.setFocus()
        self.show_state()
        self.beam.raise_()
        self.beam.finish()

    def close_notes(self):
        self.beam.stop()
        self.score.hide()
        if self.result and self.score.made:
            self.set_position(self.score.moment)
            self.move_head(self.score.moment)
        if not self.score.made:
            self.written = -1
        self.show_state()
        self.setFocus()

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
            self.now.setVisible(bool(self.result))
            return
        if self.selected:
            self.close_inspector()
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
        self.revision += 1
        self.found = model.issues(r)
        if self.selected:
            self.inspector.show_item(self.selected, r)
        self.stats.update()
        self.lanes.redraw()
        self.now.refresh()
        self.move_btn.setVisible(bool(model.changes(r)) and self.score.isHidden())
        self.save()

    def save(self):
        try:
            model.save(self.session_file(self.mode), self.result)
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

    def export_notes(self):
        from ..llm import notesjob
        made = self.score.made.get(self.score.level)
        if made:
            self.export(" (ноты).mid", "MIDI (*.mid)", notesjob.midi(made["score"]))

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
        sheet = [] if self.score.isHidden() else [("Ноты в PDF", self.score.export),
                                                   ("Ноты в MIDI", self.export_notes)]
        drop_menu(self.export_btn, [
            *sheet,
            ("Маркеры в MIDI", self.export_midi),
            ("Лист аккордов по тактам", self.export_sheet),
            ("Полный отчёт", self.export_report),
            ("Скопировать лист", lambda: self.copy(self.sheet_text(), "Лист")),
            ("Скопировать отчёт", lambda: self.copy(self.report_text(), "Отчёт"))])

    # --- клавиши и уход --------------------------------------------------------------
    def keyPressEvent(self, event):
        if not self.result or self.work.running:
            return super().keyPressEvent(event)
        if not self.score.isHidden():
            return self.score.keyPressEvent(event)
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
        if self.writing() and self.result is not None:
            self.words.close_view()
            return True
        if not self.beam.isHidden():
            self.score.close_view()
            return True
        if not self.score.isHidden():
            if not self.score.escape():
                self.score.close_view()
            return True
        if not self.card.isHidden() and not self.vocal_busy:
            self.card.hide()
            return True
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
        self.words.flush()
        self.words.player.stop()
        self.vocal_token += 1
        self.score.token += 1
        self.score.leave_hall()
        self.score.stop()
        self.score.player.shutdown()
        self.halt()
        self.temp.cleanup()
