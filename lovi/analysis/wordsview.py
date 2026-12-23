"""Экран «Расшифровки» внутри «Анализа звука»: язык, ход работы, абзацы с прослушиванием."""
import hashlib
import os

from PySide6.QtCore import QPointF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QGuiApplication, QIcon, QPainter, QPen, QPixmap, QPolygonF)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QScrollArea,
                               QTextEdit, QVBoxLayout, QWidget)

from .. import stats, toolwork
from ..llm import catalog, engine as brain, store as models
from ..store import data_dir
from ..studio import Invite, drop_menu
from ..widgets import T, Segmented, button, label
from . import words
from ..viewers import sheet


def play_icon():
    """Треугольник «играть», нарисованный, а не символом из шрифта."""
    mark = QPixmap(24, 24)
    mark.fill(Qt.transparent)
    p = QPainter(mark)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(T["fg"]))
    p.setPen(QPen(QColor(T["fg"]), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolygon(QPolygonF([QPointF(8, 6), QPointF(18, 12), QPointF(8, 18)]))
    p.end()
    return QIcon(mark)


class Line(QTextEdit):
    """Абзац, который растёт по высоте вместе с текстом."""

    def __init__(self, value):
        super().__init__()
        self.setAcceptRichText(False)
        self.setPlainText(value)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.textChanged.connect(self.fit)

    def fit(self):
        self.document().setTextWidth(max(80, self.viewport().width()))
        self.setFixedHeight(int(self.document().size().height()) + 6)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


def text_model(store, chosen=""):
    """Модель для корректуры: выбранная в LOVI AI, иначе самая крупная из скачанных."""
    if chosen and store.path(chosen):
        return store.path(chosen)
    ready = [m for m in catalog.models() if store.path(m["key"])]
    return store.path(max(ready, key=lambda m: m["gb"])["key"]) if ready else None


class WordsView(QWidget):
    closed = Signal()

    def __init__(self, page):
        super().__init__(page)
        self.page, self.store = page, models.Store()
        self.path, self.result, self.job, self.summary = None, None, "", ""
        self.lines, self.until = [], None
        self.language = Segmented(list(words.LANGUAGES), "auto", 84, 36, True)
        self.proof_btn = button("Корректура", "soft", self.proofread)
        self.brief_btn = button("Кратко", "soft", self.make_brief)
        self.copy_btn = button("Копировать", "soft", self.copy)
        self.save_btn = button("Сохранить", "soft", self.save_menu, menu=True)
        self.other_btn = button("Другой файл", "flat", page.browse)
        self.close_btn = button("Закрыть", "flat", self.close_view)
        bar = QHBoxLayout()
        bar.setSpacing(6)
        bar.addStretch(1)
        for item in (self.proof_btn, self.brief_btn, self.copy_btn, self.save_btn, self.other_btn,
                     self.close_btn):
            bar.addWidget(item)
        self.note = label("")
        self.note.setWordWrap(True)
        self.invite = Invite(self, "Брось сюда запись голоса или видео",
                             "Русский, казахский, английский · до 3 часов", page.browse, "letters")
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.top = top = QHBoxLayout()  # кнопки на отдельной строке: в узком окне не наезжают на языки
        top.addStretch(1)
        top.addWidget(self.language)
        top.addStretch(1)
        box.addLayout(top)
        box.addLayout(bar)
        box.addWidget(self.note)
        box.addWidget(self.scroll, 1)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.player.positionChanged.connect(self.tick)
        self.keep = QTimer(self)
        self.keep.setSingleShot(True)
        self.keep.setInterval(700)
        self.keep.timeout.connect(self.store_result)
        self.show_state()

    # --- состояние -----------------------------------------------------------------------
    @property
    def busy(self):
        return bool(self.job)

    def session(self, path):
        stat = os.stat(path)
        mark = hashlib.sha1(f"{os.path.abspath(path)}|{stat.st_size}|{int(stat.st_mtime)}"
                            .encode("utf-8")).hexdigest()[:20]
        return os.path.join(str(data_dir()), "analysis", "words", mark + ".json")

    def place_language(self, ready):
        """Пока файла нет, выбор языка лежит внутри поля: само поле у всех инструментов одинаковое."""
        if ready and self.language.parentWidget() is not self:
            self.top.insertWidget(1, self.language)
        elif not ready:
            if self.language.parentWidget() is not self.invite:
                self.top.removeWidget(self.language)
                self.language.setParent(self.invite)
            self.invite.setGeometry(self.rect())
            self.invite.raise_()
            self.language.move((self.invite.width() - self.language.width()) // 2,
                               self.invite.height() // 2 + 124)
        self.language.show()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self, lambda: self.place_language(self.result is not None and not self.busy))

    def show_state(self):
        ready = self.result is not None and not self.busy
        self.invite.setVisible(not ready)
        self.note.setVisible(ready or bool(self.note.text()))
        self.place_language(ready)
        self.scroll.setVisible(ready)
        for item in (self.proof_btn, self.brief_btn, self.copy_btn, self.save_btn, self.other_btn):
            item.setVisible(ready)
        self.language.setEnabled(not self.busy)
        self.note.setVisible(bool(self.note.text()))

    def say(self, value):
        self.note.setText(value)
        self.note.setStyleSheet(f"color: {T['mu']}; font-size: 12px; padding: 2px 4px;")
        self.note.setVisible(bool(value))

    def fill(self):
        holder = QWidget()
        column = QVBoxLayout(holder)
        column.setContentsMargins(2, 6, 10, 12)
        column.setSpacing(8)
        self.lines = []
        line_style = f"QTextEdit {{ background: transparent; color: {T['fg']}; font-size: 14px; border: none; }}"
        if self.summary:
            card = QFrame()
            card.setObjectName("brief")
            card.setStyleSheet(f"#brief {{ background: {T['card']}; border: 1px solid {T['line']};"
                               " border-radius: 14px; }")
            inner = QVBoxLayout(card)
            title = label("Кратко")
            title.setStyleSheet(f"color: {T['mu']}; font-weight: 800;")
            inner.addWidget(title)
            self.brief_text = Line(self.summary)
            self.brief_text.setReadOnly(True)
            self.brief_text.setStyleSheet(line_style)
            inner.addWidget(self.brief_text)
            column.addWidget(card)
        for number, item in enumerate(self.result["paragraphs"]):
            row = QHBoxLayout()
            play = button(words.clock(item["start"]), "chip",
                          lambda n=number: self.listen(n))
            play.setAccessibleName(f"Слушать абзац {number + 1}")
            play.setIcon(play_icon())
            play.setIconSize(QSize(11, 11))
            play.setFixedWidth(86)
            row.addWidget(play, 0, Qt.AlignTop)
            line = Line(item["text"])
            line.setStyleSheet(line_style)
            line.textChanged.connect(lambda n=number: self.edited(n))
            row.addWidget(line, 1)
            column.addLayout(row)
            self.lines.append(line)
        column.addStretch(1)
        self.scroll.setWidget(holder)
        self.scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget "
                                  "{ background: transparent; }")

    def edited(self, number):
        self.result["paragraphs"][number]["text"] = self.lines[number].toPlainText()
        self.keep.start()

    def store_result(self):
        if self.path and self.result:
            try:
                words.save(self.session(self.path), {**self.result, "summary": self.summary})
            except OSError:
                self.say("Не получилось запомнить правки: проверь место на диске")

    def flush(self):
        if self.keep.isActive():
            self.keep.stop()
            self.store_result()

    def close_view(self):
        self.flush()
        self.player.stop()
        if self.busy:
            self.page.work.cancel()
        self.closed.emit()

    # --- плеер -----------------------------------------------------------------------------
    def listen(self, number):
        item = self.result["paragraphs"][number]
        if self.player.playbackState() == QMediaPlayer.PlayingState and self.until == item["end"]:
            return self.player.pause()
        self.until = item["end"]
        self.player.setPosition(int(item["start"] * 1000))
        self.player.play()

    def tick(self, ms):
        if self.until is not None and ms >= self.until * 1000 + 200:
            self.until = None
            self.player.pause()

    # --- работа ----------------------------------------------------------------------------
    def start(self, kind, job, caption):
        self.job = kind
        self.say("")
        self.invite.problem = ""
        self.invite.busy(0.0, caption)
        self.page.work.start(job)
        self.show_state()
        self.page.box.busy.emit()

    def load(self, path):
        if self.busy or self.page.work.running:
            return
        self.flush()
        self.player.stop()
        self.path, self.result, self.summary = path, None, ""
        self.player.setSource(QUrl.fromLocalFile(path))
        try:
            saved = words.load_saved(self.session(path))
        except OSError:
            saved = None
        language = self.language.key()
        if saved and language in ("auto", saved["language"]):
            self.summary = saved.pop("summary", "")
            return self.show_result(saved)
        absent = words.missing(self.store, language)
        if absent and not self.confirm(absent):
            self.path = None
            return self.show_state()
        store = self.store

        def job(progress, cancelled):
            for key in absent:
                store.download(key, lambda share, line: progress(share, f"Скачиваю модель · {line}"),
                               cancelled)
            return words.transcribe(path, store, language, progress, cancelled)

        self.start("text", job, "Читаем файл")

    def confirm(self, absent):
        sizes = " и ".join(words.SIZES[key] for key in absent)
        return sheet.confirm(
            self.window(), "Расшифровка",
            f"Нужно один раз скачать модели распознавания речи: {sizes}.\n"
            "Дальше всё работает без интернета. Скачать?", "Скачать")

    def think(self, kind, caption, work):
        model = text_model(self.store, self.page.box.host.settings.get("llm_model", ""))
        if not model:
            return self.say("Для этого нужна языковая модель: скачай любую в LOVI AI.")
        source = self.result

        def job(progress, cancelled):
            server = brain.Server()
            try:
                progress(0.0, "Бужу модель")
                server.start(model, progress, cancelled)

                def ask(rule, value):
                    return server.chat([{"role": "system", "content": rule},
                                        {"role": "user", "content": value}],
                                       False, lambda *_: None, cancelled, temperature=.1)[0]

                return work(source, ask, progress, cancelled)
            finally:
                server.stop()

        self.flush()
        self.start(kind, job, caption)

    def proofread(self):
        self.think("proof", "Корректура", words.proofread)

    def make_brief(self):
        self.think("brief", "Пишу выжимку", words.brief)

    def on_progress(self, share, caption):
        self.invite.busy(share, caption)

    def on_finished(self, result, error, stopped):
        kind, self.job = self.job, ""
        self.invite.busy(None)
        if error or stopped or not result:
            problem = "Остановлено" if stopped else "Не получилось: " + (error or "модель не ответила")
            if kind == "text":
                self.invite.problem = problem
                self.path = None
            else:
                self.say(problem)
            if error:
                stats.track("tool.fail")
        elif kind == "text":
            self.show_result(result)
            self.store_result()
            stats.track("tool.words")
        elif kind == "brief":
            self.summary = result
            self.fill()
            self.store_result()
        else:
            refused = result.pop("refused", 0)
            self.result = result
            self.fill()
            self.store_result()
            self.say(f"Корректура готова. Абзацев, где модель пыталась менять слова: {refused} — "
                     "там оставил как было." if refused else "Корректура готова.")
        self.show_state()
        self.page.box.busy.emit()

    def show_result(self, result):
        self.result = result
        self.fill()
        self.say(f"Язык: {words.NAMES[result['language']]}. Машина ошибается в отдельных словах: "
                 "нажми на время, чтобы переслушать, текст можно править прямо здесь.")
        self.show_state()

    # --- вывод -----------------------------------------------------------------------------
    def copy(self):
        QGuiApplication.clipboard().setText(words.plain(self.result))
        self.say("Текст скопирован")

    def save_menu(self):
        drop_menu(self.save_btn, [("Текст (TXT)", lambda: self.export("txt")),
                                  ("Субтитры (SRT)", lambda: self.export("srt"))])

    def export(self, kind):
        stem = os.path.splitext(self.path)[0]
        target, _ = QFileDialog.getSaveFileName(
            self.window(), "Сохранить", stem + (" (текст).txt" if kind == "txt" else ".srt"),
            "Текст (*.txt)" if kind == "txt" else "Субтитры (*.srt)")
        if not target:
            return
        value = words.srt(self.result) if kind == "srt" else words.plain(self.result)
        try:
            with open(target, "w", encoding="utf-8-sig") as out:
                out.write(value)
        except OSError:
            return self.say("Не получилось сохранить: проверь место на диске")
        self.say(f"Сохранено: {os.path.basename(target)}")

    def retheme(self):
        if self.result:
            self.fill()
