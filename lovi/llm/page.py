"""«LOVI AI»: один разговор. Текст, картинки, видео и голос считает сам компьютер."""
import os
import re
import time
import uuid

from PySide6.QtCore import QEvent, QObject, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication, QImage, QTextDocument
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox,
                               QPlainTextEdit, QScrollArea, QSizePolicy, QTextBrowser,
                               QVBoxLayout, QWidget)

from .. import stats, store as appstore
from ..studio import FullPage, drop_menu
from ..toolbox import Work
from ..toolwork import Cancelled
from ..widgets import T, button, restyle
from . import catalog, engine, media, parts, store
from .dropfx import DropField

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
FIT = {"ok": "На этом компьютере пойдёт легко", "tight": "На этом компьютере впритык по памяти",
       "no": "На этом компьютере не хватит памяти"}
MODES = (("auto", "Авто"), ("text", "Текст"), ("image", "Картинка"), ("video", "Видео"),
         ("voice", "Голос"))
HINTS = {"auto": "Спроси, или начни с «Нарисуй…», «Сними видео…», «Озвучь…»",
         "text": "Спроси что-нибудь", "image": "Опиши картинку", "video": "Опиши ролик на пару секунд",
         "voice": "Текст для озвучки"}
ASKS = (
    ("video", r"((сними|сгенерируй|сделай|создай)( (короткое |короткий )?(видео|ролик|анимацию))|сними)"),
    ("image", r"(нарисуй|изобрази|(сгенерируй|сделай|создай) (картинку|изображение|фото|обложку|"
              r"постер|логотип|иллюстрацию))"),
    ("voice", r"(озвучь|произнеси|прочитай вслух)"),
)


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


def intent(question, mode="auto"):
    """(что сделать, с каким текстом). В режиме «Авто» решают первые слова."""
    text = question.strip()
    kind, match = mode, None
    for name, pattern in ASKS:
        found = re.match(pattern + r"(?![а-яё])", text, re.I)
        if found and mode in ("auto", name):
            kind, match = name, found
            break
    if kind == "auto":
        kind = "text"
    if match:
        rest = text[match.end():]
        if kind == "voice" and ":" in rest:
            rest = rest.split(":", 1)[1]
        text = rest.strip(" :,.—-\n")
        if kind == "voice" and text.lower() in ("", "это", "ответ", "его", "её"):
            text = ""
    return kind, text


def size_text(gb):
    return f"{gb * 1000:.0f} МБ" if gb < 1 else f"{gb:g}".replace(".", ",") + " ГБ" \
        if gb == round(gb, 1) else f"{gb:.1f} ГБ".replace(".", ",")


def poster(video):
    """Первый кадр ролика — чтобы было что показать в разговоре."""
    import subprocess

    import imageio_ffmpeg
    target = os.path.splitext(video)[0] + ".jpg"
    flags = 0x08000000 if os.name == "nt" else 0
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-v", "error", "-i", video,
                    "-frames:v", "1", target], capture_output=True, creationflags=flags)
    return target if os.path.isfile(target) else ""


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
    def __init__(self, role, content="", thought="", attached="", made=None, page=None):
        super().__init__()
        self.role, self.made, self.page = role, made, page
        self.setObjectName("mine" if role == "user" else "theirs")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 11, 16, 11)
        box.setSpacing(5)
        self.think_btn = button("", "chip", self.toggle)
        self.thought = Markdown("mu")
        self.text = Markdown("bg" if role == "user" else "fg")
        self.note = QLabel(attached)
        self.note.setObjectName("note")
        self.note.setVisible(bool(attached))
        box.addWidget(self.note)
        box.addWidget(self.think_btn, 0, Qt.AlignLeft)
        box.addWidget(self.thought)
        box.addWidget(self.text)
        self.canvas = None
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
        self.fog = None
        self.content = self.reason = ""
        if made:
            self.think_btn.hide()
            self.thought.hide()
            self.text.hide()
            self.tools.hide()
            self.show_made(box)
        else:
            self.show_parts(content, thought)
            self.tools.setVisible(role != "user" and bool(content))

    def live(self):
        """Ответ пишется прямо сейчас: слова выходят из тумана."""
        self.fog = parts.Fog(self.text)

    def show_parts(self, content, thought):
        changed = content != self.content
        self.content, self.reason = content, thought
        self.text.set(content or ("" if thought else "…"))
        self.text.setVisible(bool(content) or not thought)
        self.think_btn.setVisible(bool(thought))
        self.think_btn.setText(("▾ " if self.open else "▸ ")
                               + ("Рассуждение" if content else "Думаю…"))
        self.thought.setVisible(bool(thought) and self.open)
        if self.thought.isVisibleTo(self):
            self.thought.set(thought)
        if self.fog and content:
            if changed:
                self.fog.reveal()
            else:
                self.fog.step()

    # --- картинка, видео, голос -------------------------------------------------------
    def show_made(self, box):
        made = self.made
        path = made.get("path", "")
        there = bool(path) and os.path.isfile(path)
        if made["kind"] == "voice":
            if there:
                box.addWidget(parts.Voice(path))
        else:
            wide, high = media.size_for(made.get("shape", "1:1"), 340, 4)
            self.canvas = parts.Develop(wide, high)
            box.addWidget(self.canvas)
            if there:
                self.picture(animate=False)
        self.after = QWidget()
        row = QHBoxLayout(self.after)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button("Открыть", "soft", lambda: self.reveal(False)))
        row.addWidget(button("Папка", "", lambda: self.reveal(True)))
        row.addWidget(button("Ещё вариант", "", lambda: self.page.again(self.made)))
        row.addStretch()
        box.addWidget(self.after)
        self.after.setVisible(there)
        self.gone = QLabel("Файл удалён или перемещён")
        self.gone.setObjectName("muted")
        self.gone.setVisible(bool(path) and not there)
        box.addWidget(self.gone)

    def picture(self, animate=True):
        path = self.made.get("poster") or self.made["path"]
        image = QImage(path)
        self.canvas.path = self.made["path"]
        self.canvas.finish(image, animate)

    def finished(self, made):
        self.made = made
        if made["kind"] == "voice":
            self.layout().insertWidget(self.layout().indexOf(self.after), parts.Voice(made["path"]))
        else:
            self.picture()
        self.after.show()

    def reveal(self, folder):
        path = self.made.get("path", "")
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path) if folder else path))

    def toggle(self):
        self.open = not self.open
        self.show_parts(self.content, self.reason)

    def copy(self):
        QGuiApplication.clipboard().setText(self.content)
        self.copy_btn.setText("Скопировано")
        QTimer.singleShot(1400, lambda: self.copy_btn.setText("Копировать"))


class Generation(QObject):
    """Куски ответа из фонового потока в окно."""
    piece = Signal(str, str)


class LlmPage(FullPage):
    key, title, empty = "llm", "LOVI AI · ALFA", "Документ"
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
        self.mode = "auto"
        self.offered = False
        self.shape = settings.get("media_shape", "1:1")
        self.speech = 1.0
        self.job = None  # что сейчас делается: dict для картинки, видео и голоса
        self.picked = {kind: settings.get("media_" + kind, "") for kind in media.KINDS}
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
        self.show_chat()
        if not self.ready_models():
            QTimer.singleShot(0, self.offer_models)

    # --- сборка экрана ----------------------------------------------------------------
    def build(self):
        self.stack = QWidget(self)
        pair = QHBoxLayout(self.stack)
        pair.setContentsMargins(0, 0, 0, 0)
        pair.setSpacing(14)

        main = QVBoxLayout()
        main.setSpacing(8)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        feed = QWidget()
        self.feed = QVBoxLayout(feed)
        self.feed.setContentsMargins(0, 0, 8, 0)
        self.feed.setSpacing(10)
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
        modes = QHBoxLayout()
        modes.setSpacing(4)
        self.mode_btns = {}
        for key, name in MODES:
            item = button(name, "mini", lambda key=key: self.set_mode(key))
            self.mode_btns[key] = item
            modes.addWidget(item)
        modes.addStretch()
        self.shape_btn = button("", "mini", self.pick_shape)
        self.speech_btn = button("", "mini", self.pick_speech)
        modes.addWidget(self.shape_btn)
        modes.addWidget(self.speech_btn)
        main.addLayout(modes)
        bottom = QHBoxLayout()
        self.attach_btn = button("＋", "soft", self.browse)
        self.attach_btn.setToolTip("Приложить текст или PDF к вопросу")
        self.attach_btn.setAccessibleName("Приложить файл")
        self.input = QPlainTextEdit()
        self.input.setObjectName("ask")
        self.input.setFixedHeight(66)
        self.input.installEventFilter(self)
        self.send_btn = button("Отправить", "go", self.press_send)
        bottom.addWidget(self.attach_btn, 0, Qt.AlignBottom)
        bottom.addWidget(self.input, 1)
        bottom.addWidget(self.send_btn, 0, Qt.AlignBottom)
        main.addLayout(bottom)
        pair.addLayout(main, 1)
        self.input.setAcceptDrops(False)  # брошенный файл — вложение, а не текст с путём
        self.input.viewport().setAcceptDrops(False)
        self.drop_fx = DropField(self, self.input, self.files_btn)

        side = QWidget()
        side.setFixedWidth(240)
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        top = QFrame()
        top.setObjectName("set")
        box = QVBoxLayout(top)
        box.setContentsMargins(12, 10, 12, 12)
        box.setSpacing(3)
        self.model_btns = {}
        for kind, title in parts.KIND_TITLES.items():
            label = QLabel(title.upper())
            label.setObjectName("cap")
            box.addWidget(label)
            item = button("", "model", lambda kind=kind: self.toggle_models(kind))
            self.model_btns[kind] = item
            box.addWidget(item)
        self.model_btn = self.model_btns["text"]
        extra = QHBoxLayout()
        extra.setSpacing(4)
        self.role_btn = button("", "mini", self.pick_role)
        self.think_btn = button("", "mini", self.toggle_think)
        self.think_btn.setToolTip("Модели с рассуждением отвечают умнее, но дольше")
        extra.addWidget(self.role_btn, 1)
        extra.addWidget(self.think_btn)
        box.addSpacing(6)
        box.addLayout(extra)
        self.unload_btn = button("Выгрузить из памяти", "mini", self.unload)
        box.addWidget(self.unload_btn)
        column.addWidget(top)
        column.addWidget(button("＋ Новый разговор", "soft", self.new_chat))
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
        column.addWidget(history, 1)
        pair.addWidget(side)

        self.panel = parts.ModelPanel(self)
        self.paint_style()

    def paint_style(self):
        base = f"""
QFrame#mine {{ background: {T['fg']}; border-radius: 18px; }}
QFrame#mine QLabel#note {{ color: {T['bg']}; }}
QFrame#theirs {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 18px; }}
QFrame#set {{ background: {T['card']}; border-radius: 18px; }}
QLabel#cap {{ color: {T['mu']}; font-size: 10px; font-weight: 800; padding-top: 4px; }}
QPushButton#model {{ background: {T['soft']}; border: none; border-radius: 15px; min-height: 30px;
  padding: 0 12px; text-align: left; font-size: 12px; font-weight: 700; color: {T['fg']}; }}
QPushButton#mini, QPushButton#minion {{ border: none; border-radius: 14px; min-height: 28px;
  padding: 0 11px; font-size: 12px; font-weight: 700; background: {T['soft']}; color: {T['fg']}; }}
QPushButton#minion {{ background: {T['fg']}; color: {T['bg']}; }}
QPlainTextEdit#ask {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 20px;
  padding: 8px 12px; font-size: 14px; }}
QPlainTextEdit#ask:focus {{ border: 1px solid {T['ac']}; }}
"""
        self.stack.setStyleSheet(base)
        self.panel.setStyleSheet(f"""
QFrame#panel {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QPushButton#row, QPushButton#rowon {{ border: none; border-radius: 13px; padding: 7px 11px;
  text-align: left; font-size: 12px; font-weight: 700; background: transparent; color: {T['fg']}; }}
QPushButton#row:hover, QPushButton#rowon {{ background: {T['soft']}; }}
QLabel#fact {{ background: {T['soft']}; border-radius: 10px; padding: 3px 9px; font-size: 11px;
  font-weight: 700; }}
QLabel#factoff {{ border: 1px dashed {T['line']}; border-radius: 10px; padding: 2px 8px;
  font-size: 11px; color: {T['mu']}; }}
QProgressBar {{ background: {T['soft']}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ background: {T['ac']}; border-radius: 3px; }}
""")

    def retheme(self):
        super().retheme()
        self.paint_style()
        for view in self.findChildren(Markdown):
            view.paint_style()
            if view.source:
                view.set(view.source)
        self.panel.hide()
        self.sync()

    def layout_page(self, area):
        self.head_edge = self.nav_btn.x() - 8
        self.stack.setGeometry(area)
        right = area.right() - 250  # левее колонки: кнопки моделей остаются под рукой
        wide = min(580, right - area.x())
        self.panel.setGeometry(right - wide, area.y(), wide, area.height())

    def refresh(self):
        super().refresh()
        self.sync()

    def status(self):
        return "Всё считается на этом компьютере"

    def set_mode(self, mode):
        self.mode = mode
        self.sync()
        self.input.setFocus()

    def pick_shape(self):
        drop_menu(self.shape_btn, [(("✓ " if s == self.shape else "") + s,
                                    lambda s=s: self.set_shape(s)) for s in media.SHAPES])

    def set_shape(self, shape):
        self.shape = shape
        self.remember_setting("media_shape", shape)
        self.sync()

    def pick_speech(self):
        drop_menu(self.speech_btn, [(("✓ " if v == self.speech else "") + name,
                                     lambda v=v: self.set_speech(v))
                                    for v, name in ((.85, "Медленнее"), (1.0, "Обычный темп"),
                                                    (1.15, "Бодрее"), (1.3, "Быстро"))])

    def set_speech(self, value):
        self.speech = value
        self.sync()

    # --- модели ----------------------------------------------------------------------
    def ready_models(self):
        found = [(m["key"], m["name"]) for m in catalog.models() if self.models.path(m["key"])]
        own = self.box.host.settings.get("llm_own", [])
        found += [("file:" + p, os.path.basename(p)) for p in own if os.path.isfile(p)]
        return found

    def ready(self, kind):
        if kind == "text":
            return self.ready_models()
        return [(m["key"], m["name"]) for m in media.KINDS[kind] if self.models.path(m["key"])]

    def chosen(self, kind):
        return self.model if kind == "text" else self.picked[kind]

    def choose(self, key):
        kind = media.kind_of(key)
        if kind:
            self.picked[kind] = key
            self.remember_setting("media_" + kind, key)
        else:
            self.model = key
            self.remember_setting("llm_model", key)
        self.sync()

    def rows(self, kind):
        """Всё для списка моделей одного вида."""
        if kind != "text":
            return [dict(key=m["key"], name=m["name"], tag=m["tag"], license=m["license"],
                         line=f"{size_text(m['gb'])} · {m['tag']}", about=m["about"], tip=m["tip"],
                         facts=(f"Вес ≈ {size_text(m['gb'])}", f"Память от {m['ram']} ГБ"),
                         works=({"image": "Картинки", "video": "Видео", "voice": "Голос"}[kind],),
                         rate=m["rate"]) for m in media.KINDS[kind]]
        rows = [dict(key=m["key"], name=m["name"], tag=m["tag"], license=m["license"],
                     line=f"{size_text(m['gb'])} · {m['tag']}", about=m["about"],
                     tip="Умеет рассуждать перед ответом." if m["thinks"]
                         else "Отвечает сразу, без режима рассуждения.",
                     facts=(f"Вес ≈ {size_text(m['gb'])}",
                            f"Память от {catalog.memory_for(m['gb'])} ГБ"),
                     works=("Текст", "Код"),
                     rate=tuple(zip(catalog.RATE_NAMES, catalog.RATES[m["key"]])))
                for m in catalog.models()]
        for key, name in self.ready_models():
            if key.startswith("file:"):
                rows.append(dict(key=key, name=name, tag="Своя модель", license="лицензия неизвестна",
                                 line="свой файл", about="Файл с этого компьютера.",
                                 tip="Что умеет, зависит от самой модели.", facts=(),
                                 works=("Текст",), rate=()))
        return rows

    def state(self, key):
        model = media.find(key) or catalog.find(key)
        own = key.startswith("file:")
        have = bool(self.models.path(key))
        busy = self.loading == key
        return dict(have=have, busy=busy, partial=0 if own else self.models.partial(key),
                    share=self.work.share if busy else 0.0, caption=self.stage if busy else "",
                    chosen=self.chosen(media.kind_of(key) or "text") == key,
                    fit="" if own or not model else FIT[store.fit(model["gb"], self.ram)])

    def toggle_models(self, kind):
        if self.panel.isVisible() and self.panel.kind == kind:
            self.panel.hide()
        else:
            self.open_models(kind)

    def offer_models(self):
        """Первый заход без моделей: список открывается сам, а Esc уводит из инструмента."""
        self.open_models("text")
        self.offered = True

    def open_models(self, kind):
        self.offered = False
        self.panel.open_for(kind)
        self.sync()

    def sync(self):
        for kind in parts.KIND_TITLES:
            ready = dict(self.ready(kind))
            if self.chosen(kind) not in ready:
                first = next(iter(ready), "")
                if kind == "text":
                    self.model = first
                else:
                    self.picked[kind] = first
            name = ready.get(self.chosen(kind), "Скачать модель")
            self.model_btns[kind].setText(f"{name}  ▾")
        for key, item in self.mode_btns.items():
            restyle(item, "minion" if key == self.mode else "mini")
        self.shape_btn.setVisible(self.mode in ("image", "video"))
        self.shape_btn.setText(f"Формат {self.shape} ▾")
        self.speech_btn.setVisible(self.mode == "voice")
        self.speech_btn.setText(f"Темп ×{self.speech:g} ▾")
        self.input.setPlaceholderText(HINTS[self.mode] + ". Enter — отправить")
        self.role_btn.setText(next(r[1] for r in ROLES if r[0] == self.role) + " ▾")
        self.think_btn.setText(("✓ " if self.think else "") + "Думать")
        restyle(self.think_btn, "minion" if self.think else "mini")
        self.unload_btn.setVisible(self.server.alive and not self.reply.running)
        self.send_btn.setText("Стоп" if self.reply.running else "Отправить")
        self.files_btn.setVisible(bool(self.attached))
        self.files_btn.setText("  ".join(name for name, _ in self.attached) + "  ✕")
        self.panel.sync()

    def act(self, key):
        if self.loading == key:
            return self.work.cancel()
        if self.models.path(key):
            self.choose(key)
            self.panel.hide()
            return self.input.setFocus()
        if self.work.running:
            return self.box.say("Сначала дождись конца другой загрузки")
        model = catalog.find(key) or media.find(key)
        if store.fit(model["gb"], self.ram) == "no" and not self.models.partial(key):
            answer = QMessageBox.question(
                self.window(), "LOVI AI", f"{model['name']} вряд ли запустится: памяти мало.\n"
                f"Всё равно скачать {size_text(model['gb'])}?")
            if answer != QMessageBox.Yes:
                return
        self.loading, self.problem, self.stage = key, "", ""
        self.work.start(lambda progress, cancelled: self.models.download(key, progress, cancelled))
        self.panel.build()
        self.sync()

    def on_progress(self, share, caption):
        self.stage = caption
        self.panel.sync()

    def on_finished(self, result, error, stopped):
        key, self.loading = self.loading, ""
        self.problem = "Не получилось: " + error if error else ""
        self.status_line.setText(self.problem)
        if result:
            self.choose(key)
            name = (catalog.find(key) or media.find(key))["name"]
            self.box.say(f"{name} скачана")
        if self.panel.isVisible():
            self.panel.build()
        if error:
            self.box.say(self.problem)
        self.sync()

    def remove_model(self, key):
        answer = QMessageBox.question(self.window(), "LOVI AI",
                                      "Удалить файлы этой модели с диска?")
        if answer != QMessageBox.Yes:
            return
        if self.server.model and self.server.model.startswith(str(self.models.place(key))):
            if self.reply.running:
                return self.box.say("Модель сейчас отвечает")
            self.server.stop()
        if self.reply.running and self.job and self.job["model"] == key:
            return self.box.say("Модель сейчас работает")
        if key.startswith("file:"):  # свой файл только убираем из списка, на диске он остаётся
            own = [p for p in self.box.host.settings.get("llm_own", []) if p != key[5:]]
            self.remember_setting("llm_own", own)
        else:
            self.models.remove(key)
        self.panel.build()
        self.sync()

    def own_model(self):
        path, _ = QFileDialog.getOpenFileName(self.window(), "Своя модель", "", "Модель (*.gguf)")
        if not path:
            return
        own = [p for p in self.box.host.settings.get("llm_own", []) if p != path]
        self.remember_setting("llm_own", [path, *own][:8])
        self.choose("file:" + path)
        self.panel.hide()

    def choose_folder(self):
        if self.work.running or self.reply.running:
            return self.box.say("Сначала дождись конца работы")
        folder = QFileDialog.getExistingDirectory(self.window(), "Где хранить модели",
                                                  str(self.models.folder))
        if folder:
            self.remember_setting("llm_folder", folder)
            self.models = store.Store(folder)
            self.panel.build()
            self.sync()

    def remember_setting(self, name, value):
        self.box.host.settings[name] = value
        appstore.save_settings(self.box.host.settings)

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
        self.panel.hide()
        self.sync()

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
        if self.reply.running:  # ответ ещё пишется: ленту не пересобираем
            return self.show_history()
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
            self.place(Message(message["role"], message.get("shown", message["content"]),
                               message.get("thought", ""), message.get("files", ""),
                               message.get("media"), self))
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

    def place(self, message):
        """Свои реплики справа, ответы слева."""
        if message.role == "user":
            message.setMaximumWidth(430)
            message.setMinimumWidth(min(430, max(150, len(message.content) * 8 + 40)))
            self.feed.addWidget(message, 0, Qt.AlignRight)
        elif message.made:
            self.feed.addWidget(message, 0, Qt.AlignLeft)
        else:
            self.feed.addWidget(message)
        return message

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
        self.panel.hide()
        if not self.attached:
            kind, wanted = intent(question, self.mode)
            if kind != "text":
                return self.create(kind, wanted, question)
        path = self.models.path(self.model) if self.model else None
        if not path:
            self.status_line.setText("Сначала скачай модель для текста.")
            return self.open_models("text")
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
        self.place(Message("user", question, "", files))
        self.input.clear()
        self.attached = []
        self.answer = self.place(Message("assistant"))
        self.answer.live()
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

    # --- картинка, видео, голос --------------------------------------------------------
    def out_folder(self):
        base = self.box.host.settings.get("folder") or \
            QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        folder = os.path.join(base, "LOVI AI")
        os.makedirs(folder, exist_ok=True)
        return folder

    def create(self, kind, wanted, question):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        if kind == "voice" and not wanted:  # «озвучь это» — последний ответ
            wanted = next((m["content"] for m in reversed(self.chat["messages"])
                           if m["role"] == "assistant" and not m.get("media")), "")
        if not wanted:
            self.status_line.setText("Напиши, что сделать: после команды нужно описание.")
            return
        self.sync()
        model = self.picked[kind]
        problem = "" if kind == "voice" else media.engine_problem()
        if problem:
            self.status_line.setText("Не получится: " + problem)
            return
        if not model or not self.models.path(model):
            self.status_line.setText("Сначала скачай модель.")
            return self.open_models(kind)
        suffix = {"image": ".png", "video": ".mp4", "voice": ".wav"}[kind]
        name = f"{kind}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
        try:
            folder = self.out_folder()
        except OSError:
            self.status_line.setText("Не получилось создать папку для результата.")
            return
        output = os.path.join(folder, name + suffix)
        preview = os.path.join(folder, f".{name}-preview.png") if kind != "voice" else ""
        made = {"kind": kind, "model": model, "prompt": wanted, "shape": self.shape, "path": ""}
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.chat["title"] = wanted.splitlines()[0][:22]
        self.chat["messages"].append({"role": "user", "content": question, "shown": question})
        self.place(Message("user", question))
        self.input.clear()
        self.answer = self.place(Message("assistant", made=dict(made), page=self))
        self.job = dict(made, output=output, preview=preview, stamp=0.0)
        self.buffer = ["", ""]
        self.stick = True
        self.idle.stop()
        models, server, speed, shape = self.models, self.server, self.speech, self.shape

        def work(progress, cancelled):
            if kind == "voice":
                media.speak_apart(models, model, wanted, speed, output, progress, cancelled)
                return {"path": output}
            server.stop()  # языковая модель освобождает память
            run = media.make_picture if kind == "image" else media.make_video
            path = run(models, model, wanted, shape, output, preview, progress, cancelled)
            return {"path": path, "poster": poster(path) if kind == "video" else ""}

        if self.answer.canvas:
            self.answer.canvas.start()
        self.reply.start(work)
        self.save_chats()
        self.show_history()
        self.flush.start()
        self.status_line.setText("")
        self.sync()

    def again(self, made):
        if not self.reply.running:
            self.set_shape(made.get("shape", self.shape))
            self.picked[made["kind"]] = made.get("model") or self.picked[made["kind"]]
            self.create(made["kind"], made["prompt"], made["prompt"])

    def show_preview(self):
        job = self.job
        if not job or not job["preview"] or not self.answer or not self.answer.canvas:
            return
        try:
            stamp = os.path.getmtime(job["preview"])
        except OSError:
            return
        if stamp != job["stamp"]:
            image = QImage(job["preview"])
            if not image.isNull():  # файл мог быть дописан не до конца
                job["stamp"] = stamp
                self.answer.canvas.preview(image)

    def made_done(self, result, error, stopped):
        job, self.job = self.job, None
        if job["preview"] and os.path.exists(job["preview"]):
            try:
                os.remove(job["preview"])
            except OSError:
                pass
        if result:
            made = {key: job[key] for key in ("kind", "model", "prompt", "shape")}
            made.update(result)
            word = {"image": "картинку", "video": "видео", "voice": "озвучку"}[made["kind"]]
            self.chat["messages"].append({"role": "assistant", "media": made,
                                          "content": f"(сделал {word}: {made['prompt'][:300]})"})
            self.answer.finished(made)
            stats.track("tool.llm")
        else:
            if self.chat["messages"]:
                self.input.setPlainText(self.chat["messages"].pop().get("shown", ""))
            self.show_chat()
        self.answer = None
        self.status_line.setText("Не получилось: " + error if error else
                                 "Остановил" if stopped else "")
        self.save_chats()
        self.sync()

    def reply_progress(self, share, caption):
        if self.job:
            if self.reply.running:
                self.status_line.setText(f"{caption} · {share * 100:.0f}%")
                if self.answer and self.answer.canvas:
                    self.answer.canvas.progress(share)
            return
        if self.reply.running and not any(self.buffer):
            self.status_line.setText(caption + "…")

    def on_piece(self, thought, text):
        self.buffer[0] += text
        self.buffer[1] += thought
        if self.status_line.text():
            self.status_line.setText("")

    def show_answer(self):
        if self.job:
            return self.show_preview()
        text, thought = self.buffer
        if self.answer and (text, thought) != (self.answer.content, self.answer.reason):
            self.answer.show_parts(text, thought)

    def reply_done(self, result, error, stopped):
        self.flush.stop()
        if self.job:
            return self.made_done(result, error, stopped)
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
        if self.panel.isVisible():
            self.panel.hide()
            if not self.offered:
                return True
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
