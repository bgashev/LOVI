"""«LOVI ИИ»: открытые языковые модели на своём компьютере — скачать и разговаривать."""
import os
import time
import uuid

from PySide6.QtCore import QEvent, QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPen, QTextDocument
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QProgressBar, QScrollArea, QSizePolicy,
                               QStackedWidget,
                               QTextBrowser, QVBoxLayout, QWidget)

from .. import stats, store as appstore
from ..studio import FullPage, drop_menu
from ..toolbox import Work
from ..toolwork import Cancelled
from ..widgets import T, Segmented, button, restyle
from . import catalog, engine, store

ROLES = (
    ("plain", "Обычный", "Ты полезный помощник. Отвечай по делу и на языке собеседника."),
    ("editor", "Редактор", "Ты редактор. Исправляй ошибки и делай текст яснее, сохраняя смысл "
                           "и голос автора. Отвечай на языке текста."),
    ("translate", "Переводчик", "Ты переводчик. Русский переводи на английский, любой другой язык "
                                "— на русский. Отвечай только переводом."),
    ("ads", "Реклама и сценарии", "Ты копирайтер. Пиши рекламные тексты, радиоролики и сценарии "
                                  "коротких видео: конкретно, без штампов, на языке собеседника."),
    ("code", "Код", "Ты программист. Давай рабочий код и короткое объяснение."),
)
TEXTS = (".txt", ".md", ".csv", ".json", ".srt", ".vtt", ".log", ".py", ".js", ".html", ".css",
         ".xml", ".yml", ".yaml", ".ini", ".pdf")
ATTACH_LIMIT = 12000  # знаков: больше в память модели всё равно не поместится
IDLE = 10 * 60        # секунд без дела — модель уходит из памяти
FIT = {"ok": ("Пойдёт легко", "ok"), "tight": ("Впритык по памяти", "mu"),
       "no": ("Не хватит памяти", "bad")}


def read_document(path):
    """Текст из файла, который прикладывают к вопросу."""
    if path.lower().endswith(".pdf"):
        from PySide6.QtPdf import QPdfDocument
        document = QPdfDocument(None)
        if document.load(path) != QPdfDocument.Error.None_:
            raise ValueError("PDF не открылся")
        parts, size = [], 0
        for page in range(document.pageCount()):
            parts.append(document.getAllText(page).text())
            size += len(parts[-1])
            if size > ATTACH_LIMIT:
                break
        content = "\n".join(parts)
        document.close()
    else:
        with open(path, "rb") as file:
            raw = file.read(ATTACH_LIMIT * 4 + 4)
        if b"\0" in raw[:4000] and not raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise ValueError("это не текстовый файл")
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            content = raw.decode("utf-16", "replace")
        else:
            try:
                content = raw.decode("utf-8-sig")
            except UnicodeDecodeError as error:
                if error.start > len(raw) - 4:
                    content = raw[:error.start].decode("utf-8-sig")
                else:
                    content = raw.decode("cp1251", "replace")
    content = content.strip()
    if not content:
        raise ValueError("в файле нет текста")
    return content


class Markdown(QTextBrowser):
    """Ответ модели. Разметка без HTML, ничего не подгружает и никуда не переходит."""

    def __init__(self, color="fg"):
        super().__init__()
        self.source = ""
        self.color = color
        self.setOpenLinks(False)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.paint_style()

    def paint_style(self):
        self.setStyleSheet(f"QTextBrowser {{ background: transparent; border: none; "
                           f"color: {T[self.color]}; font-size: 14px; }}")

    def loadResource(self, kind, url):
        return None

    def set(self, text):
        self.source = text
        self.document().setMarkdown(text, QTextDocument.MarkdownNoHTML
                                    | QTextDocument.MarkdownDialectGitHub)
        self.fit()

    def fit(self):
        self.document().setTextWidth(max(80, self.viewport().width()))
        self.setFixedHeight(int(self.document().size().height()) + 4)
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()

    def wheelEvent(self, event):
        event.ignore()  # крутится вся переписка, а не отдельный ответ


class Message(QFrame):
    def __init__(self, role, content="", thought="", attached=""):
        super().__init__()
        self.role = role
        self.setObjectName("mine" if role == "user" else "theirs")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        box = QVBoxLayout(self)
        box.setContentsMargins(14, 10, 14, 10)
        box.setSpacing(4)
        self.think_btn = button("", "chip", self.toggle)
        self.thought = Markdown("mu")
        self.text = Markdown()
        self.note = QLabel(attached)
        self.note.setObjectName("muted")
        self.note.setVisible(bool(attached))
        box.addWidget(self.note)
        box.addWidget(self.think_btn, 0, Qt.AlignLeft)
        box.addWidget(self.thought)
        box.addWidget(self.text)
        self.tools = QWidget()
        row = QHBoxLayout(self.tools)
        row.setContentsMargins(0, 0, 0, 0)
        self.copy_btn = button("Копировать", "", self.copy)
        row.addWidget(self.copy_btn)
        self.speed = QLabel()
        self.speed.setObjectName("muted")
        row.addWidget(self.speed)
        row.addStretch()
        box.addWidget(self.tools)
        self.open = False
        self.show_parts(content, thought)
        self.tools.setVisible(role != "user" and bool(content))

    def show_parts(self, content, thought):
        self.content, self.reason = content, thought
        self.text.set(content or ("" if thought else "…"))
        self.text.setVisible(bool(content) or not thought)
        self.think_btn.setVisible(bool(thought))
        self.think_btn.setText(("▾ " if self.open else "▸ ")
                               + ("Рассуждение" if content else "Думаю…"))
        self.thought.setVisible(bool(thought) and self.open)
        if self.thought.isVisibleTo(self):
            self.thought.set(thought)

    def toggle(self):
        self.open = not self.open
        self.show_parts(self.content, self.reason)

    def copy(self):
        QGuiApplication.clipboard().setText(self.content)
        self.copy_btn.setText("Скопировано")
        QTimer.singleShot(1400, lambda: self.copy_btn.setText("Копировать"))


class ModelCard(QFrame):
    def __init__(self, page, model):
        super().__init__()
        self.page, self.model = page, model
        self.setObjectName("model")
        self.setMinimumHeight(156)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 14, 16, 12)
        box.setSpacing(4)
        head = QHBoxLayout()
        name = QLabel(model["name"])
        name.setObjectName("head")
        head.addWidget(name)
        head.addStretch()
        tag = QLabel(model["tag"])
        tag.setObjectName("accent")
        head.addWidget(tag)
        box.addLayout(head)
        about = QLabel(model["about"])
        about.setWordWrap(True)
        box.addWidget(about)
        self.facts = QLabel()
        self.facts.setWordWrap(True)
        box.addWidget(self.facts)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        box.addWidget(self.bar)
        box.addStretch()
        row = QHBoxLayout()
        self.state = QLabel()
        self.state.setObjectName("muted")
        row.addWidget(self.state, 1)
        self.delete = button("Удалить", "", lambda: page.remove_model(model["key"]))
        row.addWidget(self.delete)
        self.main = button("Скачать", "soft", lambda: page.act(model["key"]))
        row.addWidget(self.main)
        box.addLayout(row)

    def sync(self):
        key = self.model["key"]
        page = self.page
        have = page.models.path(key)
        part = page.models.partial(key)
        busy = page.loading == key
        word, color = FIT[store.fit(self.model["gb"], page.ram)]
        self.facts.setText(
            f"<span style='color:{T['mu']}'>≈ {self.model['gb']} ГБ · {self.model['license']} · "
            f"</span><span style='color:{T[color]}'>{word}</span>")
        self.bar.setVisible(busy)
        self.delete.setVisible(bool(have or part) and not busy)
        if busy:
            self.main.setText("Пауза")
            restyle(self.main, "soft")
        else:
            self.state.setText("Скачана" if have else
                               f"Лежит {part / 1e9:.1f} ГБ" if part else "")
            self.main.setText("Открыть чат" if have else "Продолжить" if part else "Скачать")
            restyle(self.main, "acc" if have else "soft")
        self.main.setEnabled(busy or not page.work.running or bool(have))


class Generation(QObject):
    """Куски ответа из фонового потока в окно."""
    piece = Signal(str, str)


class LlmPage(FullPage):
    key, title, empty = "llm", "LOVI ИИ · ALFA", "Документ"
    masks = "Текст и PDF (%s)" % " ".join("*" + e for e in TEXTS)
    want, least = (1100, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        settings = box.host.settings
        self.models = store.Store(settings.get("llm_folder") or None)
        self.server = engine.Server()
        self.ram = store.memory_gb()
        self.loading = ""
        self.problem = ""
        self.stage = ""
        self.attached = []  # [(имя, текст)]
        self.chats = [c for c in appstore._read("llm_chats.json", []) if c.get("messages")]
        self.chat = self.fresh_chat()
        self.model = settings.get("llm_model", "")
        self.role = settings.get("llm_role", "plain")
        self.think = bool(settings.get("llm_think", False))
        self.reply = Work(self)
        self.reply.progress.connect(self.reply_progress)
        self.reply.finished.connect(self.reply_done)
        self.stream = Generation(self)
        self.stream.piece.connect(self.on_piece)
        self.answer = None
        self.buffer = ["", ""]
        self.flush = QTimer(self)
        self.flush.setInterval(90)
        self.flush.timeout.connect(self.show_answer)
        self.idle = QTimer(self)
        self.idle.setSingleShot(True)
        self.idle.timeout.connect(self.unload)
        self.build()
        self.tab.select("chat" if self.ready_models() else "models")
        self.switch(self.tab.key())
        self.show_chat()

    # --- сборка экрана ----------------------------------------------------------------
    def build(self):
        self.tab = Segmented((("chat", "Чат"), ("models", "Модели")), "models", 88, 34, True)
        self.tab.setParent(self)
        self.tab.changed.connect(self.switch)
        self.stack = QStackedWidget(self)

        shop = QWidget()
        outer = QVBoxLayout(shop)
        outer.setContentsMargins(0, 0, 0, 0)
        self.shop_note = QLabel()
        self.shop_note.setObjectName("muted")
        self.shop_note.setWordWrap(True)
        outer.addWidget(self.shop_note)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 4, 8, 4)
        column.setSpacing(10)
        self.cards = []
        row = None
        for index, model in enumerate(catalog.models()):
            if index % 2 == 0:
                row = QHBoxLayout()
                row.setSpacing(10)
                column.addLayout(row)
            card = ModelCard(self, model)
            self.cards.append(card)
            row.addWidget(card, 1)
        column.addStretch()
        scroll.setWidget(inner)
        outer.addWidget(scroll, 1)
        foot = QHBoxLayout()
        foot.addWidget(button("Своя модель (.gguf)…", "soft", self.own_model))
        foot.addWidget(button("Папка моделей…", "", self.choose_folder))
        foot.addStretch()
        outer.addLayout(foot)
        self.stack.addWidget(shop)

        talk = QWidget()
        pair = QHBoxLayout(talk)
        pair.setContentsMargins(0, 0, 0, 0)
        pair.setSpacing(14)
        side = QWidget()
        side.setFixedWidth(196)
        left = QVBoxLayout(side)
        left.setContentsMargins(0, 0, 0, 0)
        left.addWidget(button("＋ Новый разговор", "soft", self.new_chat))
        history = QScrollArea()
        history.setWidgetResizable(True)
        history.setFrameShape(QFrame.NoFrame)
        history.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        holder = QWidget()
        self.history = QVBoxLayout(holder)
        self.history.setContentsMargins(0, 0, 0, 0)
        self.history.setSpacing(2)
        self.history.setAlignment(Qt.AlignTop)
        history.setWidget(holder)
        left.addWidget(history, 1)
        pair.addWidget(side)

        main = QVBoxLayout()
        main.setSpacing(8)
        top = QHBoxLayout()
        self.model_btn = button("", "soft", self.pick_model)
        self.role_btn = button("", "chip", self.pick_role)
        self.think_btn = button("", "chip", self.toggle_think)
        self.think_btn.setToolTip("Модели с рассуждением отвечают умнее, но дольше")
        self.unload_btn = button("Выгрузить из памяти", "", self.unload)
        for item in (self.model_btn, self.role_btn, self.think_btn):
            top.addWidget(item)
        top.addStretch()
        top.addWidget(self.unload_btn)
        main.addLayout(top)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        feed = QWidget()
        self.feed = QVBoxLayout(feed)
        self.feed.setContentsMargins(0, 0, 8, 0)
        self.feed.setSpacing(8)
        self.feed.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(feed)
        self.scroll.verticalScrollBar().rangeChanged.connect(self.follow)
        self.stick = True
        self.scroll.verticalScrollBar().valueChanged.connect(self.scrolled)
        main.addWidget(self.scroll, 1)
        self.status_line = QLabel()
        self.status_line.setObjectName("muted")
        self.status_line.setWordWrap(True)
        main.addWidget(self.status_line)
        self.files_btn = button("", "chip", self.detach)
        main.addWidget(self.files_btn, 0, Qt.AlignLeft)
        bottom = QHBoxLayout()
        self.attach_btn = button("＋ Файл", "soft", self.browse)
        self.attach_btn.setToolTip("Приложить текст или PDF к вопросу")
        self.input = QPlainTextEdit()
        self.input.setObjectName("ask")
        self.input.setFixedHeight(66)
        self.input.setPlaceholderText("Спроси что-нибудь. Enter — отправить, Shift+Enter — строка")
        self.input.installEventFilter(self)
        self.send_btn = button("Отправить", "go", self.press_send)
        bottom.addWidget(self.attach_btn, 0, Qt.AlignBottom)
        bottom.addWidget(self.input, 1)
        bottom.addWidget(self.send_btn, 0, Qt.AlignBottom)
        main.addLayout(bottom)
        pair.addLayout(main, 1)
        self.stack.addWidget(talk)
        self.paint_style()

    def paint_style(self):
        self.stack.setStyleSheet(f"""
QFrame#model {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 18px; }}
QFrame#model QLabel {{ border: none; }}
QFrame#mine {{ background: {T['soft']}; border-radius: 16px; }}
QFrame#theirs {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 16px; }}
QPlainTextEdit#ask {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 16px;
  padding: 8px 10px; font-size: 14px; }}
QPlainTextEdit#ask:focus {{ border: 1px solid {T['ac']}; }}
QProgressBar {{ background: {T['soft']}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ background: {T['ac']}; border-radius: 3px; }}
""")

    def retheme(self):
        super().retheme()
        self.paint_style()
        for view in self.findChildren(Markdown):
            view.paint_style()
        self.sync()

    def layout_page(self, area):
        edge = self.nav_btn.x() - 12
        self.tab.move(edge - self.tab.width(), self.nav_btn.y() + 5)
        self.head_edge = self.tab.x() - 8
        self.stack.setGeometry(area)

    def switch(self, key):
        self.stack.setCurrentIndex(0 if key == "models" else 1)
        self.sync()
        if key == "chat":
            self.input.setFocus()
        self.update()

    def refresh(self):
        super().refresh()
        self.sync()

    def status(self):
        if self.tab.key() == "models":
            return "Модели скачиваются один раз и работают без интернета"
        return "Всё остаётся на этом компьютере"

    # --- модели ----------------------------------------------------------------------
    def ready_models(self):
        found = [(m["key"], m["name"]) for m in catalog.models() if self.models.path(m["key"])]
        own = self.box.host.settings.get("llm_own", [])
        found += [("file:" + p, os.path.basename(p)) for p in own if os.path.isfile(p)]
        return found

    def sync(self):
        ready = self.ready_models()
        names = dict(ready)
        if self.model not in names:
            self.model = ready[0][0] if ready else ""
        if self.tab.key() == "models":
            for card in self.cards:
                card.sync()
        memory = f"В компьютере {self.ram:.0f} ГБ памяти. " if self.ram else ""
        note = ("" if engine.server_path() else "В этой сборке нет движка: скачать можно, "
                                                 "запустить — нет. ")
        self.shop_note.setText(
            note + memory + "Модели берутся с Hugging Face прямо отсюда и проверяются по "
            "контрольной сумме. " + (self.problem if self.tab.key() == "models" else ""))
        self.model_btn.setText((names.get(self.model) or "Нет скачанных моделей") + "  ▾")
        self.role_btn.setText(next(r[1] for r in ROLES if r[0] == self.role) + " ▾")
        self.think_btn.setText(("✓ " if self.think else "") + "Думать глубже")
        restyle(self.think_btn, "chipon" if self.think else "chip")
        self.unload_btn.setVisible(self.server.alive and not self.reply.running)
        self.send_btn.setText("Стоп" if self.reply.running else "Отправить")
        self.files_btn.setVisible(bool(self.attached))
        self.files_btn.setText("  ".join(name for name, _ in self.attached) + "  ✕")

    def act(self, key):
        if self.loading == key:
            return self.work.cancel()
        if self.models.path(key):
            self.model = key
            self.remember_setting("llm_model", key)
            self.tab.select("chat")
            return self.switch("chat")
        if self.work.running:
            return
        model = catalog.find(key)
        if store.fit(model["gb"], self.ram) == "no" and not self.models.partial(key):
            answer = QMessageBox.question(
                self.window(), "LOVI ИИ", f"{model['name']} вряд ли запустится: памяти мало.\n"
                f"Всё равно скачать {model['gb']} ГБ?")
            if answer != QMessageBox.Yes:
                return
        self.loading, self.problem = key, ""
        self.work.start(lambda progress, cancelled: self.models.download(key, progress, cancelled))
        self.sync()

    def on_progress(self, share, caption):
        for card in self.cards:
            if card.model["key"] == self.loading:
                card.bar.setValue(int(share * 1000))
                card.state.setText(caption)

    def on_finished(self, result, error, stopped):
        key, self.loading = self.loading, ""
        self.problem = "Не получилось: " + error if error else ""
        if result:
            self.model = key
            self.remember_setting("llm_model", key)
            self.box.say(f"{catalog.find(key)['name']} скачана, можно разговаривать")
        self.sync()

    def remove_model(self, key):
        answer = QMessageBox.question(self.window(), "LOVI ИИ",
                                      "Удалить файлы этой модели с диска?")
        if answer != QMessageBox.Yes:
            return
        if self.server.model and self.server.model.startswith(str(self.models.place(key))):
            if self.reply.running:
                return self.box.say("Модель сейчас отвечает")
            self.server.stop()
        self.models.remove(key)
        self.sync()

    def own_model(self):
        path, _ = QFileDialog.getOpenFileName(self.window(), "Своя модель", "", "Модель (*.gguf)")
        if not path:
            return
        own = [p for p in self.box.host.settings.get("llm_own", []) if p != path]
        self.remember_setting("llm_own", [path, *own][:8])
        self.model = "file:" + path
        self.tab.select("chat")
        self.switch("chat")

    def choose_folder(self):
        if self.work.running:
            return self.box.say("Сначала дождись конца скачивания")
        folder = QFileDialog.getExistingDirectory(self.window(), "Где хранить модели",
                                                  str(self.models.folder))
        if folder:
            self.remember_setting("llm_folder", folder)
            self.models = store.Store(folder)
            self.sync()

    def remember_setting(self, name, value):
        self.box.host.settings[name] = value
        appstore.save_settings(self.box.host.settings)

    def pick_model(self):
        items = [(("✓ " if key == self.model else "") + name,
                  lambda key=key: self.set_model(key)) for key, name in self.ready_models()]
        items.append(("Все модели…", lambda: (self.tab.select("models"), self.switch("models"))))
        drop_menu(self.model_btn, items)

    def set_model(self, key):
        self.model = key
        self.remember_setting("llm_model", key)
        self.sync()

    def pick_role(self):
        drop_menu(self.role_btn, [(("✓ " if k == self.role else "") + name,
                                   lambda k=k: self.set_role(k)) for k, name, _ in ROLES])

    def set_role(self, key):
        self.role = key
        self.remember_setting("llm_role", key)
        self.sync()

    def toggle_think(self):
        self.think = not self.think
        self.remember_setting("llm_think", self.think)
        self.sync()

    def unload(self):
        if not self.reply.running:
            self.server.stop()
            self.sync()

    # --- вложения --------------------------------------------------------------------
    def add(self, paths):
        for path in paths:
            try:
                content = read_document(path)
            except (OSError, ValueError) as error:
                self.box.say(f"{os.path.basename(path)}: {error}")
                continue
            used = sum(len(t) for _, t in self.attached)
            room = ATTACH_LIMIT - used
            if room < 200:
                self.box.say("Больше текста модели не поместится")
                break
            if len(content) > room:
                content = content[:room]
                self.box.say("Файл большой: взял только начало")
            self.attached.append((os.path.basename(path), content))
        self.tab.select("chat")
        self.switch("chat")

    def detach(self):
        self.attached = []
        self.sync()

    # --- разговор --------------------------------------------------------------------
    def fresh_chat(self):
        return {"id": uuid.uuid4().hex, "title": "Новый разговор", "messages": []}

    def save_chats(self):
        if self.chat["messages"] and self.chat not in self.chats:
            self.chats.insert(0, self.chat)
        del self.chats[40:]
        try:
            appstore._write("llm_chats.json", self.chats)
        except OSError:
            pass

    def new_chat(self):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        self.chat = self.fresh_chat()
        self.show_chat()
        self.input.setFocus()

    def open_chat(self, chat):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        self.chat = chat
        self.show_chat()

    def delete_chat(self, chat):
        if self.reply.running and chat is self.chat:
            return
        self.chats.remove(chat)
        if chat is self.chat:
            self.chat = self.fresh_chat()
        self.save_chats()
        self.show_chat()

    def chat_menu(self, anchor, chat):
        drop_menu(anchor, [("Открыть", lambda: self.open_chat(chat)),
                           ("Удалить разговор", lambda: self.delete_chat(chat))])

    def clean(self, layout):
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()

    def show_history(self):
        self.clean(self.history)
        for chat in self.chats:
            item = button(chat["title"], "tabon" if chat is self.chat else "tab",
                          lambda chat=chat: self.open_chat(chat))
            item.setStyleSheet("text-align: left;")
            item.setFixedWidth(190)
            item.setToolTip("Правая кнопка — удалить")
            item.setContextMenuPolicy(Qt.CustomContextMenu)
            item.customContextMenuRequested.connect(
                lambda _, item=item, chat=chat: self.chat_menu(item, chat))
            self.history.addWidget(item)

    def show_chat(self):
        self.clean(self.feed)
        for message in self.chat["messages"]:
            self.feed.addWidget(Message(message["role"], message.get("shown", message["content"]),
                                        message.get("thought", ""), message.get("files", "")))
        if not self.chat["messages"]:
            hello = QLabel("Модель работает прямо на твоём компьютере: без подписок, ключей и "
                           "отправки текста в сеть.\n\nОна может ошибаться и выдумывать факты — "
                           "проверяй важное.")
            hello.setObjectName("muted")
            hello.setWordWrap(True)
            self.feed.addWidget(hello)
        self.status_line.setText("")
        self.stick = True
        self.show_history()
        self.sync()

    def scrolled(self, value):
        self.stick = value >= self.scroll.verticalScrollBar().maximum() - 24

    def follow(self, _low, high):
        if self.stick:
            self.scroll.verticalScrollBar().setValue(high)

    def eventFilter(self, watched, event):
        if watched is self.input and event.type() == QEvent.KeyPress \
                and event.key() in (Qt.Key_Return, Qt.Key_Enter) \
                and not event.modifiers() & Qt.ShiftModifier:
            if not self.reply.running:
                self.send()
            return True
        return super().eventFilter(watched, event)

    def press_send(self):
        if self.reply.running:
            self.reply.cancel()
        else:
            self.send()

    def send(self):
        question = self.input.toPlainText().strip()
        if not question and not self.attached:
            return
        path = self.models.path(self.model) if self.model else None
        if not path:
            self.tab.select("models")
            self.problem = "Сначала скачай модель."
            return self.switch("models")
        files = "  ".join("📎 " + name for name, _ in self.attached)
        content = question
        if self.attached:
            content = "\n\n".join(f"Файл «{name}»:\n{text}" for name, text in self.attached) \
                + "\n\n" + (question or "Кратко перескажи это.")
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.chat["title"] = (question or self.attached[0][0]).splitlines()[0][:22]
        message = {"role": "user", "content": content, "shown": question, "files": files}
        self.chat["messages"].append(message)
        self.feed.addWidget(Message("user", question, "", files))
        self.input.clear()
        self.attached = []
        self.answer = Message("assistant")
        self.feed.addWidget(self.answer)
        self.buffer = ["", ""]
        self.stick = True
        self.idle.stop()
        system = next(r[2] for r in ROLES if r[0] == self.role)
        history = [{"role": "system", "content": system}] + [
            {"role": m["role"], "content": m["content"]} for m in self.chat["messages"]]
        think, server, emit = self.think, self.server, self.stream.piece.emit

        def job(progress, cancelled):
            server.start(path, progress, cancelled)
            progress(1.0, "Читаю вопрос")
            result = server.chat(history, think, emit, cancelled)
            if cancelled():
                raise Cancelled()
            return result

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.flush.start()
        self.status_line.setText("")
        self.sync()

    def reply_progress(self, share, caption):
        if self.reply.running and not any(self.buffer):
            self.status_line.setText(caption + "…")

    def on_piece(self, thought, text):
        self.buffer[0] += text
        self.buffer[1] += thought
        if self.status_line.text():
            self.status_line.setText("")

    def show_answer(self):
        text, thought = self.buffer
        if self.answer and (text, thought) != (self.answer.content, self.answer.reason):
            self.answer.show_parts(text, thought)

    def reply_done(self, result, error, stopped):
        self.flush.stop()
        text, thought = self.buffer
        speed = result[1] if result else 0
        self.show_answer()
        if text or thought:
            self.chat["messages"].append({"role": "assistant", "content": text,
                                          "thought": thought})
            self.answer.tools.setVisible(bool(text))
            stats.track("tool.llm")
            if speed:
                self.answer.speed.setText(f"{speed:.0f} токенов в секунду")
        else:  # ответа нет: вопрос возвращаем в поле
            question = self.chat["messages"].pop() if self.chat["messages"] else None
            if question:
                self.input.setPlainText(question.get("shown", ""))
            self.show_chat()
        self.answer = None
        self.status_line.setText("Не получилось: " + error if error else
                                 "Остановил" if stopped else "")
        self.save_chats()
        self.idle.start(IDLE * 1000)
        self.sync()

    # --- общее с остальными инструментами ----------------------------------------------
    def clear(self):
        self.attached = []
        self.sync()

    def loaded(self):
        return bool(self.chat["messages"])

    def escape(self):
        if self.reply.running:
            self.reply.cancel()
            return True
        return False

    def shutdown(self):
        self.work.cancel()
        self.reply.cancel()
        self.server.stop()
        for work in (self.work, self.reply):
            if work.thread:
                work.thread.join(3)
