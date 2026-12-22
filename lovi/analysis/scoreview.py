"""Экран нот: три уровня, листы A4, прослушивание роялем и выгрузка в PDF с предпросмотром."""
import bisect
import os
import threading
from dataclasses import replace

from PySide6.QtCore import QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import store, toolwork, voice
from ..llm.sure import Ask
from . import backing, model, rechord, songnet, transcribe
from ..studio import face, sheet, text
from ..widgets import T, Segmented, button, label, restyle
from .icons import IconButton
from .score import arrange, engrave, musicxml, piano


def split_name(path):
    """«Исполнитель - Песня.mp3» → (название, исполнитель)."""
    stem = os.path.splitext(os.path.basename(path or ""))[0].replace("_", " ").strip()
    artist, sep, title = stem.partition(" - ")
    return (title.strip(), artist.strip()) if sep and title.strip() else (stem, "")


def build(result, level, options, target, progress=lambda *_: None, cancelled=lambda: False,
          how=None):
    """Всё для одного уровня: партитура, листы, звук в файле target."""
    progress(.1, "Выстраиваю гармонию")
    score = arrange.arrange(result, level, **(how or {}))
    if not score.measures:
        raise toolwork.Failed("в разборе нет ни одного аккорда")
    progress(.35, "Раскладываю ноты по листам")
    pages = engrave.layout(musicxml.write(score), options)
    if cancelled():
        raise toolwork.Cancelled()
    progress(.55, "Настраиваю рояль")
    audio, starts = piano.render(score, lambda v: progress(.55 + .4 * v, "Настраиваю рояль"), cancelled)
    voice.write_audio(audio, target, "wav")
    progress(1.0, "Готово")
    return {"score": score, "pages": pages, "starts": starts, "audio": target}


def picture(page, number, total, options, width, ratio):
    """Лист как картинка шириной width (с учётом плотности экрана)."""
    high = width * page.height / page.width
    image = QImage(int(width * ratio), int(high * ratio), QImage.Format_RGB32)
    image.fill(QColor("white"))
    p = QPainter(image)
    engrave.paint(p, page, number, total, options, QRectF(0, 0, image.width(), image.height()))
    p.end()
    made = QPixmap.fromImage(image)
    made.setDevicePixelRatio(ratio)
    return made


class Sheets(QWidget):
    """Листы один под другим; звучащий такт подсвечен, по такту можно щёлкнуть."""
    picked = Signal(int)
    GAP = 18

    def __init__(self):
        super().__init__()
        self.pages, self.options, self.cache = [], engrave.Options(), {}
        self.current = -1
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Ноты")

    def show_pages(self, pages, options):
        self.pages, self.options, self.cache, self.current = pages, options, {}, -1
        self.fit(self.width())

    def paper(self, width):
        landscape = self.options.landscape
        return max(320, min(width - 36, 1120 if landscape else 880))

    def fit(self, width):
        if self.pages:
            wide = self.paper(width)
            self.setFixedHeight(int(sum(wide * p.height / p.width + self.GAP for p in self.pages)) + 8)
        self.update()

    def rects(self):
        wide, y = self.paper(self.width()), 4.0
        out = []
        for page in self.pages:
            high = wide * page.height / page.width
            out.append(QRectF((self.width() - wide) / 2, y, wide, high))
            y += high + self.GAP
        return out

    def measure_rect(self, index):
        for page, rect in zip(self.pages, self.rects()):
            for number, box in page.measures:
                if number == index:
                    k = rect.width() / page.width
                    return QRectF(rect.x() + box.x() * k, rect.y() + box.y() * k,
                                  box.width() * k, box.height() * k).adjusted(0, -12, 0, 12)
        return None

    def resizeEvent(self, event):
        if event.oldSize().width() != event.size().width():
            self.cache = {}
            self.fit(event.size().width())

    def mousePressEvent(self, event):
        for page, rect in zip(self.pages, self.rects()):
            if rect.contains(event.position()):
                k = rect.width() / page.width
                x, y = (event.position().x() - rect.x()) / k, (event.position().y() - rect.y()) / k
                pad = 60 * page.inner
                for number, box in page.measures:
                    if box.adjusted(0, -pad, 0, pad).contains(x, y):
                        return self.picked.emit(number)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        for number, (page, rect) in enumerate(zip(self.pages, self.rects())):
            if not rect.intersects(QRectF(event.rect())):
                continue
            key = (number, int(rect.width()))
            if key not in self.cache:
                self.cache[key] = picture(page, number, len(self.pages), self.options,
                                          rect.width(), self.devicePixelRatioF())
            p.fillRect(rect.translated(0, 4), QColor(0, 0, 0, 28))
            p.drawPixmap(rect.topLeft(), self.cache[key])
        box = self.measure_rect(self.current) if self.current >= 0 else None
        if box:
            fill = QColor(T["ac"])
            fill.setAlpha(48)
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(box, 8, 8)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(box.x(), box.y(), 3.5, box.height()), 2, 2)
        p.end()


class ScoreView(QWidget):
    """Живёт внутри «Анализа звука» поверх пульта."""
    built = Signal(int, int, object, str)
    stepped = Signal(float, str)
    closed = Signal()

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.result, self.level, self.token, self.made = None, 2, 0, {}
        self.busy = False
        self.tuned = 0          # сколько долей поправили ноты: пульту пора перерисовать аккорды
        self.title, self.artist = "", ""
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.back = IconButton("back", "К разбору", self.close_view, parent=self)
        self.levels = Segmented([(str(k), v) for k, v in arrange.LEVELS.items()], "2", 82, 38, True)
        self.levels.setParent(self)
        self.levels.changed.connect(lambda key: self.choose(int(key)))
        # только для «Аккордов»: как играть правой и нужна ли педаль
        # «По записи»: чем слушать (net) и записывать ли все ноты (full) — выбор запоминается
        kept = store.load_settings()
        self.how = {"repeat": True, "pedal": True,
                    "net": kept.get("notes_net") if kept.get("notes_net") in transcribe.NETS else "fast",
                    "full": bool(kept.get("notes_full", True)), "live": True}
        if self.how["net"] == "song" and not kept.get(songnet.AGREED):
            self.how["net"] = "fast"
        self.net = Segmented([(k, v[0]) for k, v in transcribe.NETS.items()], self.how["net"], 142, 36, True)
        self.full = Segmented([("simple", "Упрощённо"), ("full", "Подробно")],
                              "full" if self.how["full"] else "simple", 112, 36, True)
        self.live = Segmented([("live", "Как в записи"), ("even", "Ровно")], "live", 104, 36, True)
        self.live.setToolTip("Темп прослушивания: дышит вместе с записью или идёт по метроному")
        for item in (self.net, self.full, self.live):
            item.setParent(self)
            item.hide()
        self.net.changed.connect(self.pick_net)
        self.live.changed.connect(lambda key: self.change_how("live", key == "live"))
        self.full.changed.connect(lambda key: self.change_how("full", key == "full"))
        self.hint = label("")
        self.hint.setParent(self)
        self.hint.setWordWrap(True)
        self.hint.setStyleSheet(f"color: {T['mu']}; font-size: 11px;")
        self.hint.hide()
        self.repeat = Segmented([("on", "Повторять аккорд"), ("off", "Держать")], "on", 142, 36, True)
        self.pedal = Segmented([("on", "С педалью"), ("off", "Без педали")], "on", 112, 36, True)
        for name, item in (("repeat", self.repeat), ("pedal", self.pedal)):
            item.setParent(self)
            item.hide()
            item.changed.connect(lambda key, name=name: self.change_how(name, key == "on"))
        self.play_btn = IconButton("play", "", self.toggle, "go", self)
        self.play_btn.setAccessibleName("Играть или пауза")
        self.time = label("")
        self.time.setParent(self)
        self.export_btn = IconButton("pdf", "PDF", self.export, parent=self)
        self.note = label("")
        self.note.setParent(self)
        self.note.setAlignment(Qt.AlignCenter)
        self.sheets = Sheets()
        self.sheets.picked.connect(self.play_measure)
        self.scroll = QScrollArea(self)
        self.scroll.setWidget(self.sheets)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.sheets.setAttribute(Qt.WA_TranslucentBackground)
        self.scroll.viewport().setAutoFillBackground(False)
        self.built.connect(self.on_built)
        self.stepped.connect(lambda _, line: self.busy and self.note.setText(line + "…"))
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    # --- подготовка --------------------------------------------------------------------
    def open(self, result, path):
        """Новый разбор или правки: всё пересчитывается заново."""
        self.stop()
        self.result, self.made = result, {}
        self.title, self.artist = split_name(path)
        self.sheets.show_pages([], engrave.Options())
        self.choose(self.level)

    def options(self, level):
        names = " · ".join(x for x in (self.artist, arrange.LEVELS[level]) if x)
        return engrave.Options(title=self.title, subtitle=names)

    def pick_net(self, key):
        """MuScriptor — чужая модель со своими условиями: до первой загрузки человек их видит."""
        if key == "song" and not store.load_settings().get(songnet.AGREED):
            self.net.select(self.how["net"])

            def agreed():
                settings = store.load_settings()
                settings[songnet.AGREED] = True
                store.save_settings(settings)
                self.net.select("song")
            return Ask(self.window(), "Условия MuScriptor", songnet.TERMS, yes="Согласен", no="Отмена",
                       on_yes=agreed, danger=False, high=270)
        self.change_how("net", key)

    def change_how(self, name, value):
        if self.how[name] != value:
            self.how[name] = value
            if name in ("net", "full"):
                settings = store.load_settings()
                settings["notes_" + name] = value
                store.save_settings(settings)
                self.made.pop(4, None)
            else:
                self.made.pop(4 if name == "live" else 5, None)
            self.choose(self.level)

    def choose(self, level):
        self.stop()
        self.level = level
        self.repeat.setVisible(level == 5)
        self.pedal.setVisible(level == 5)
        for item in (self.net, self.full, self.live, self.hint):
            item.setVisible(level == 4)
        self.hint.setText(transcribe.NETS[self.how["net"]][1])
        self.arrange_rows()
        if self.levels.key() != str(level):
            self.levels.select(str(level))
        if level in self.made:
            return self.show_level()
        self.token += 1
        self.busy = True
        self.play_btn.setEnabled(False)
        self.export_btn.setEnabled(False)
        self.note.setText("Пишу ноты…")
        self.note.show()
        self.sheets.show_pages([], engrave.Options())
        token, result, options = self.token, self.result, self.options(level)
        target = os.path.join(self.page.temp.name, f"score-{self.page.number}-{token}.wav")
        how = dict(self.how)

        page = self.page

        def work():
            made, error = None, ""
            try:
                heard = transcribe.slot(how["net"])
                if level == 4 and heard not in result:
                    say = lambda share, line: self.stepped.emit(share, line)
                    stop = lambda: token != self.token
                    if how["net"] == "piano":
                        result[heard] = transcribe.hear_piano(page.audio, say, stop)
                    elif how["net"] == "song":
                        result[heard] = transcribe.hear_song(page.audio, say, stop)
                    else:
                        result[heard] = transcribe.hear(
                            page.audio, backing.cache(model.session(page.home, page.path)), say, stop)
                if level == 4:
                    self.tuned = rechord.apply(result, result[heard], transcribe.TRUST[how["net"]])
                made = build(result, level, options, target,
                             lambda share, line: self.stepped.emit(share, line),
                             lambda: token != self.token, how)
            except toolwork.Cancelled:
                return
            except Exception as problem:
                error = str(problem)[:160] or "неизвестная ошибка"
            self.built.emit(token, level, made, error)

        threading.Thread(target=work, daemon=True).start()

    def on_built(self, token, level, made, error):
        if token != self.token:
            return
        self.busy = False
        if error:
            self.note.setText("Ноты не получились: " + error)
        else:
            self.made[level] = made
            self.show_level()

    def show_level(self):
        made = self.made[self.level]
        self.busy = False
        self.note.hide()
        self.sheets.show_pages(made["pages"], self.options(self.level))
        self.scroll.verticalScrollBar().setValue(0)
        self.player.setSource(QUrl.fromLocalFile(made["audio"]))
        self.play_btn.setEnabled(True)
        self.export_btn.setEnabled(True)
        self.show_time(0)

    # --- звук ----------------------------------------------------------------------------
    def playing(self):
        return self.player.playbackState() == QMediaPlayer.PlayingState

    def toggle(self):
        if self.level not in self.made:
            return
        if self.playing():
            return self.pause()
        total = self.made[self.level]["starts"][-1]
        if self.player.position() / 1000 >= total - .05:
            self.player.setPosition(0)
        self.start()

    def start(self):
        self.player.play()
        self.play_btn.set_icon("pause")
        self.clock.start(40)

    def pause(self):
        self.player.pause()
        self.clock.stop()
        self.play_btn.set_icon("play")

    def stop(self):
        self.pause()
        self.player.setSource(QUrl())
        self.sheets.current = -1

    def play_measure(self, index):
        if self.level in self.made:
            self.player.setPosition(int(self.made[self.level]["starts"][index] * 1000) + 1)
            self.mark(index)
            self.start()

    def tick(self):
        made = self.made.get(self.level)
        if not made:
            return
        at = self.player.position() / 1000
        starts = made["starts"]
        if at >= starts[-1] + 1.5 or self.player.mediaStatus() == QMediaPlayer.EndOfMedia:
            self.pause()
        self.show_time(at)
        self.mark(max(0, min(len(starts) - 2, bisect.bisect_right(starts, at) - 1)))

    def mark(self, index):
        if index == self.sheets.current:
            return
        self.sheets.current = index
        self.sheets.update()
        box = self.sheets.measure_rect(index)
        if box:
            bar, high = self.scroll.verticalScrollBar(), self.scroll.viewport().height()
            if not bar.value() + 20 < box.top() or not box.bottom() < bar.value() + high - 20:
                bar.setValue(int(box.top() - high * .2))

    def show_time(self, at):
        total = self.made[self.level]["starts"][-1] if self.level in self.made else 0
        at = min(at, total)
        self.time.setText(f"{int(at // 60)}:{int(at % 60):02d} / {int(total // 60)}:{int(total % 60):02d}\n"
                          f"♩ = {self.made[self.level]['score'].bpm}" if total else "")

    # --- вид -----------------------------------------------------------------------------
    def resizeEvent(self, _):
        w, h = self.width(), self.height()
        self.back.setGeometry(0, 2, self.back.sizeHint().width(), 44)
        self.levels.move(self.back.width() + 14, 5)
        wide = self.export_btn.sizeHint().width()
        self.export_btn.setGeometry(w - wide, 2, wide, 44)
        self.time.setGeometry(w - wide - 128, 4, 116, 40)
        self.play_btn.setGeometry(w - wide - 192, 0, 48, 48)
        self.arrange_rows()

    def arrange_rows(self):
        """Под шапкой листы; у «По записи» и «Аккордов» между ними строка настроек."""
        top = 58
        if self.level == 5:
            self.repeat.move(0, top)
            self.pedal.move(self.repeat.width() + 12, top)
            top += 48
        if self.level == 4:
            self.net.move(0, top)
            self.full.move(self.net.width() + 12, top)
            self.live.move(self.net.width() + self.full.width() + 24, top)
            left = self.live.x() + self.live.width() + 14
            self.hint.setVisible(self.width() - left >= 170)     # тесно — пояснение не втискиваем
            self.hint.setGeometry(left, top, max(0, self.width() - left), 36)
            top += 48
        self.scroll.setGeometry(0, top, self.width(), self.height() - top)
        self.note.setGeometry(0, top, self.width(), self.height() - top)
        self.note.raise_()

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        p.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space:
            self.toggle()
        else:
            super().keyPressEvent(event)

    def close_view(self):
        self.stop()
        self.token += 1
        self.busy = False
        self.hide()
        self.closed.emit()

    def hideEvent(self, event):
        self.pause()
        super().hideEvent(event)

    def export(self):
        if self.level in self.made:
            self.pause()
            ExportDialog(self).exec()


class ExportDialog(QDialog):
    """Предпросмотр листов A4 и настройки перед сохранением."""

    def __init__(self, view):
        super().__init__(view.window())
        self.view = view
        self.parts, self.scores = [], {}
        self.setWindowTitle("Ноты в PDF")
        self.resize(940, 700)
        self.setStyleSheet(sheet() + f"""
            QDialog {{ background: {T['bg']}; }}
            QLineEdit {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 10px;
                         padding: 8px 10px; color: {T['fg']}; }}
            QCheckBox {{ color: {T['fg']}; spacing: 8px; }}
            QScrollArea {{ border: 1px solid {T['line']}; border-radius: 14px; background: {T['soft']}; }}""")
        self.title = QLineEdit(view.title)
        self.author = QLineEdit(view.artist)
        self.title.setAccessibleName("Название")
        self.author.setAccessibleName("Подпись под названием")
        self.levels = {}
        levels = QGridLayout()
        for n, (key, name) in enumerate(arrange.LEVELS.items()):
            item = button(name, "tabon" if key == view.level else "tab", lambda key=key: self.flip(key))
            self.levels[key] = (item, key == view.level)
            levels.addWidget(item, n // 2, n % 2)
        self.size = Segmented([("small", "Мелко"), ("normal", "Обычно"), ("large", "Крупно")],
                              "normal", 90, 32, True)
        self.turn = Segmented([("tall", "Книжная"), ("wide", "Альбомная")], "tall", 135, 32, True)
        self.chords = QCheckBox("Названия аккордов над нотами")
        self.sections = QCheckBox("Названия разделов")
        self.numbers = QCheckBox("Номера страниц")
        for item in (self.chords, self.sections, self.numbers):
            item.setChecked(True)
        self.count = label("")
        self.save_btn = button("Сохранить PDF", "go", self.save)
        side = QVBoxLayout()
        side.setSpacing(9)
        for title, item in (("НАЗВАНИЕ", self.title), ("ИСПОЛНИТЕЛЬ", self.author), ("УРОВНИ В ФАЙЛЕ", levels),
                            ("РАЗМЕР НОТ", self.size), ("ЛИСТ A4", self.turn)):
            head = label(title)
            head.setStyleSheet(f"color: {T['mu']}; font-size: 10px; font-weight: 800;")
            side.addSpacing(6)
            side.addWidget(head)
            side.addLayout(item) if isinstance(item, QGridLayout) else side.addWidget(item)
        side.addSpacing(8)
        for item in (self.chords, self.sections, self.numbers):
            side.addWidget(item)
        side.addStretch(1)
        side.addWidget(self.count)
        side.addWidget(self.save_btn)
        side.addWidget(button("Отмена", "soft", self.reject))
        panel = QWidget()
        panel.setLayout(side)
        panel.setFixedWidth(320)
        self.shown = QWidget()
        self.column = QVBoxLayout(self.shown)
        self.column.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.column.setSpacing(16)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.shown)
        row = QHBoxLayout(self)
        row.addWidget(scroll, 1)
        row.addWidget(panel)
        self.wait = QTimer(self)
        self.wait.setSingleShot(True)
        self.wait.setInterval(350)
        self.wait.timeout.connect(self.refresh)
        for signal in (self.title.textChanged, self.author.textChanged, self.chords.toggled,
                       self.sections.toggled, self.numbers.toggled, self.size.changed, self.turn.changed):
            signal.connect(lambda *_: self.wait.start())
        self.refresh()

    def flip(self, key):
        item, on = self.levels[key]
        if on and sum(v for _, v in self.levels.values()) == 1:
            return  # хотя бы один уровень должен остаться
        self.levels[key] = (item, not on)
        restyle(item, "tabon" if not on else "tab")
        self.wait.start()

    def chosen(self):
        return [key for key, (_, on) in self.levels.items() if on]

    def options(self, level):
        base = engrave.Options(title=self.title.text().strip() or "Без названия",
                               size=self.size.key(), landscape=self.turn.key() == "wide",
                               chords=self.chords.isChecked(), sections=self.sections.isChecked(),
                               numbers=self.numbers.isChecked())
        names = " · ".join(x for x in (self.author.text().strip(), arrange.LEVELS[level]) if x)
        return replace(base, subtitle=names)

    def layouts(self):
        parts = []
        for level in self.chosen():
            if level == 4 and transcribe.slot(self.view.how["net"]) not in self.view.result:
                raise toolwork.Failed("сначала открой уровень «По записи»")
            if level not in self.scores:
                self.scores[level] = arrange.arrange(self.view.result, level, **self.view.how)
            options = self.options(level)
            per_line = 0
            if options.landscape:
                per_line = musicxml.PER_LINE[level] + 1
            elif options.size == "large" and level < 3:
                per_line = 3
            xml = musicxml.write(self.scores[level], options.chords, options.sections, per_line)
            parts.append((engrave.layout(xml, options), options))
        return parts

    def refresh(self):
        self.wait.stop()
        try:
            self.parts = self.layouts()
        except Exception as problem:
            self.parts = []
            self.count.setText("Не получилось: " + str(problem)[:80])
        while self.column.count():
            self.column.takeAt(0).widget().deleteLater()
        total = 0
        for pages, options in self.parts:
            wide = 760 if options.landscape else 520
            wide = min(wide, 540)
            for number, page in enumerate(pages):
                total += 1
                if total > 12:      # длинные выгрузки целиком не рисуем
                    continue
                item = QLabel()
                item.setPixmap(picture(page, number, len(pages), options, wide, self.devicePixelRatioF()))
                self.column.addWidget(item, 0, Qt.AlignHCenter)
        if self.parts:
            self.count.setText(f"Листов в файле: {total}" + (" · показаны первые 12" if total > 12 else ""))
        self.save_btn.setEnabled(bool(self.parts))

    def save(self):
        if self.wait.isActive():
            self.refresh()
        if not self.parts:
            return
        folder = os.path.dirname(self.view.page.path or "")
        name = "".join(c for c in self.parts[0][1].title if c not in '\\/:*?"<>|') or "Ноты"
        target, _ = QFileDialog.getSaveFileName(self, "Сохранить ноты",
                                                os.path.join(folder, name + " (ноты).pdf"), "PDF (*.pdf)")
        if not target:
            return
        try:
            engrave.pdf(target, self.parts)
        except OSError:
            return self.count.setText("Не получилось сохранить: файл занят или папка недоступна")
        self.view.page.toast("Сохранено: " + os.path.basename(target))
        self.accept()
