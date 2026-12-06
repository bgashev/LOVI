"""«LOVI AI»: один разговор. Текст, картинки, видео и голос считает сам компьютер."""
import os
import re
import time
import uuid

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QRectF, QSizeF, QStandardPaths, Qt, QTimer,
                            QUrl, QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QDesktopServices, QGuiApplication, QImage, QPainter,
                           QPainterPath, QPen,
                           QTextBlockFormat, QTextCharFormat, QTextFormat, QTextCursor,
                           QTextDocument,
                           QKeySequence, QTextLength, QTextTable)
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QApplication, QComboBox, QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QInputDialog, QLabel,
                               QMessageBox, QScrollArea, QSizePolicy, QTextBrowser,
                               QVBoxLayout, QWidget)
from shiboken6 import isValid

from .. import healer, stats, store as appstore
from .. import engine as loader
from .. import viewers
from ..studio import SIDE, FullPage
from ..toolbox import Work, suits
from ..toolwork import Cancelled, Failed
from ..widgets import T, button
from . import beforeafter, chips, catalog, listen, engine, guides, lens, media, parts, plaque, skills, store
from . import ears, hear, metrocard, tunercard, miniplayer, shape3d, shapecard, shapeedit, speechask, triposg, viewer3d
from .ask import Card
from .bridgecard import BridgeCard
from .call import CallView
from . import voices
from . import forms, qrwords, shelf
from .edges import Edges
from .erasecard import EraseCard
from . import notescard, notesjob
from .. import convert
from ..analysis import model as analysis_model, scoreview, words
from ..analysis.score import engrave, musicxml
from . import ctxring, github, pipecard, planner
from . import aloud, docs, history, modelhint, office, personaui, recap, slash, web, widetable
from .hints import Hint
from . import promptfix
from .smooth import SmoothInput
from .dropfx import DropField
from .sky import Sky
from .underrow import UnderRow
from .livingedge import LivingEdge
from .swarm import Swarm
from .wait import LOADING, Wait

ROLES = (
    ("plain", "Обычный", "Ты полезный помощник. Отвечай по делу и на языке собеседника."),
    ("editor", "Редактор", "Ты редактор. Исправляй ошибки и делай текст яснее, сохраняя смысл "
                           "и голос автора. Отвечай на языке текста."),
    ("translate", "Переводчик", "Ты переводчик. Русский переводи на английский, любой другой язык "
                                "— на русский. Отвечай только переводом."),
    ("ads", "Реклама и сценарии", "Ты копирайтер. Пиши рекламные тексты, радиоролики и сценарии "
                                  "коротких видео: конкретно, без штампов, на языке собеседника."),
    ("code", "Код", "Ты программист. Давай рабочий код и короткое объяснение."),
    ("kazakh", "Рус ↔ Қаз", "Ты переводчик. Русский переводи на казахский, казахский — на "
                            "русский. Отвечай только переводом."),
    ("buddy", "Кореш", "Ты кореш собеседника: вы знакомы лет сто, поэтому можно всё. Говори по-свойски, "
                      "с сарказмом и подколами, цинично, шути чёрным юмором и доводи шутку до абсурда, "
                      "можешь ввернуть крепкое словцо и мат, как это делают друзья. Хамишь любя: "
                      "подкалываешь самого человека и его затеи, но не унижаешь по-настоящему и не "
                      "трогаешь национальность, веру, пол, болезни и чужое горе. Если просьба "
                      "полезная, сначала дело: ответ точный и правдивый, колкости идут сверху, а не "
                      "вместо ответа. Не льсти и не поддакивай, если человек не прав, скажи прямо. "
                      "Когда человеку по-настоящему плохо или речь о серьёзной беде, убери шутки и "
                      "поддержи по-человечески. Отвечай коротко, на языке собеседника."),
    ("own", "Своя роль", ""),
)
ROLE_NOTES = {"plain": "Отвечает по делу на твоём языке",
              "editor": "Правит ошибки, сохраняя твой голос",
              "translate": "Русский ↔ английский, только перевод",
              "ads": "Реклама, радиоролики, сценарии",
              "code": "Рабочий код и короткое объяснение",
              "kazakh": "Только перевод на казахский и обратно",
              "buddy": "Старый друг: подкалывает, сарказм, чёрный юмор, мат",
              "own": "Опиши сам, кем быть модели"}
TEXTS = (".txt", ".md", ".csv", ".json", ".srt", ".vtt", ".log", ".py", ".js", ".html", ".css",
         ".xml", ".yml", ".yaml", ".ini", ".pdf", ".xlsx", ".xlsm", ".pptx")
BLIND = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic", ".tif", ".tiff", ".psd",
         ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".mp4", ".mov", ".mkv", ".avi", ".webm")
ATTACH_LIMIT = 12000  # знаков: больше в память модели всё равно не поместится
IDLE = 10 * 60        # секунд без дела — модель уходит из памяти
# роли, в которых ассистент знает программу и берётся за инструменты
HANDS = ("plain", "own", "ads", "code", "buddy")
ACTIONISH = re.compile(r"(сдела|убер|удал|сожм|обреж|конверт|переведи в|увелич|скача|раздел|"
                       r"соедин|склей|поверн|распак|запак|открой|запусти|вырежь|вырежи)", re.I)
FIT = {"ok": "На этом компьютере пойдёт легко", "tight": "На этом компьютере впритык по памяти",
       "no": "На этом компьютере не хватит памяти"}
CATALOG = re.compile(
    r"(открой|покажи|хочу|дай|где|зайти|перейти|как).{0,30}(каталог|список|выбор|раздел|менеджер|"
    r"полк).{0,25}(модел|нейросет|ии\b|ai\b)|(каталог|список) (ai |ии |нейро)?модел", re.I)


MODES = (("auto", "Авто"), ("text", "Текст"), ("image", "Картинка"), ("video", "Видео"),
         ("voice", "Голос"), ("music", "Музыка"), ("shape", "3D"))
ASKS = (
    # «напиши песню» — это про текст, поэтому сюда не входит
    ("music", r"((сгенерируй|создай|сделай) (песню|трек|музыку|мелодию|бит|джингл|минус(овку)?)|"
              r"сочини (музыку|мелодию|трек|бит|джингл)|спой)"),
    ("video", r"((сними|сгенерируй|сделай|создай)( (короткое |короткий )?(видео|ролик|анимацию))|сними)"),
    ("image", r"(нарисуй|изобрази|(сгенерируй|сделай|создай) (картинку|изображение|фото|обложку|"
              r"постер|логотип|иллюстрацию))"),
    ("voice", r"(озвучь|произнеси|прочитай вслух)"),
)


def weight(path):
    try:
        size = os.path.getsize(path)
    except OSError:
        return "файл"
    return f"{size / 1048576:.1f} МБ" if size >= 1048576 else f"{max(1, size // 1024)} КБ"


def read_word(path):
    """Текст из .docx без лишних библиотек."""
    import html
    import zipfile
    try:
        with zipfile.ZipFile(path) as box, box.open("word/document.xml") as part:
            xml = part.read(8_000_000).decode("utf-8", "replace")
    except (OSError, KeyError, zipfile.BadZipFile) as error:
        raise ValueError("документ Word не открылся") from error
    xml = re.sub(r"</w:p>|<w:br[^>]*/>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def read_document(path):
    """Текст из файла, который прикладывают к вопросу."""
    low = path.lower()
    if low.endswith(BLIND):
        raise ValueError("картинки, звук и видео модель пока не читает. "
                         "Приложи текст, PDF, Word, Excel или PowerPoint")
    if low.endswith((".xls", ".ppt")):
        raise ValueError("старый формат Office: сохрани как .xlsx или .pptx")
    if low.endswith(tuple(office.KINDS)):
        content = office.read(path, ATTACH_LIMIT)
    elif low.endswith(".docx"):
        content = read_word(path)
    elif low.endswith(".pdf"):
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
            raise ValueError("этот файл модель прочитать не может: нужен текст, PDF, Word, Excel или PowerPoint")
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


def length_text(seconds):
    return f"{seconds} с" if seconds < 60 else f"{seconds // 60} мин"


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


# просьбу сравнить или разложить по полочкам модель оформляет таблицей
TABLES = ("Если просят сравнить, свести данные или дать структурированный ответ, оформляй это "
          "таблицей Markdown (| Признак | Первое | Второе |) с короткими ячейками, а вывод — "
          "одной-двумя фразами под ней. Обычный разговор пиши без таблиц.")
TABLE_ROLES = ("plain", "ads", "code", "own")


class Markdown(QTextBrowser):
    """Ответ модели. Разметка без HTML, ничего не подгружает и никуда не переходит."""

    def __init__(self, color="fg", inner=False):
        super().__init__()
        self.source = ""
        self.color = color
        self.inner = inner       # сам лежит в прокрутке широкой таблицы
        self.tables = []
        self.strips = []         # [(номер блока-места, прокрутка с таблицей)]
        self.laid = 0            # при какой ширине решали, какие таблицы широкие
        self.setOpenLinks(False)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.paint_style()
        self.viewport().setMouseTracking(True)
        self.copy_btn = lens.Round("copy", "Копировать", self.copy_here, 28, "glass")
        self.copy_btn.setParent(self.viewport())
        self.copy_fade = QGraphicsOpacityEffect(self.copy_btn)
        self.copy_fade.setOpacity(0.0)
        self.copy_btn.setGraphicsEffect(self.copy_fade)
        self.copy_btn.hide()
        self.copy_move = QVariantAnimation(self)
        self.copy_move.setDuration(160)
        self.copy_move.valueChanged.connect(self.copy_step)
        self.copy_move.finished.connect(self.copy_done)
        self.copy_text = ""

    # --- «Копировать» у кода и таблиц -------------------------------------------------
    def copy_step(self, value):
        self.copy_fade.setOpacity(float(value))

    def copy_done(self):
        if self.copy_fade.opacity() < .02:
            self.copy_btn.hide()

    def copy_fade_to(self, goal):
        if goal and not self.copy_btn.isVisible():
            self.copy_btn.show()
        self.copy_move.stop()
        self.copy_move.setStartValue(self.copy_fade.opacity())
        self.copy_move.setEndValue(float(goal))
        self.copy_move.start()

    def piece_under(self, point):
        """(прямоугольник, текст) блока кода или таблицы под курсором, иначе None."""
        document = self.document()
        layout = document.documentLayout()
        for frame in self.tables:
            box = layout.frameBoundingRect(frame)
            if box.contains(point.x(), point.y()):
                def cell(r, c):
                    place = frame.cellAt(r, c)
                    cursor = place.firstCursorPosition()
                    cursor.setPosition(place.lastCursorPosition().position(), QTextCursor.KeepAnchor)
                    return cursor.selectedText().strip()

                rows = ["\t".join(cell(r, c) for c in range(frame.columns()))
                        for r in range(frame.rows())]
                return box, "\n".join(rows)
        block = self.cursorForPosition(point).block()
        fence = QTextFormat.BlockCodeFence
        if not block.isValid() or not block.blockFormat().hasProperty(fence):
            return None
        first = last = block
        while first.previous().isValid() and first.previous().blockFormat().hasProperty(fence):
            first = first.previous()
        while last.next().isValid() and last.next().blockFormat().hasProperty(fence):
            last = last.next()
        top = layout.blockBoundingRect(first)
        bottom = layout.blockBoundingRect(last)
        box = top.united(bottom)
        if not box.contains(point.x(), point.y()):
            return None
        lines, line = [], first
        while True:
            lines.append(line.text())
            if line == last:
                break
            line = line.next()
        return box, "\n".join(lines)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        found = self.piece_under(event.position().toPoint())
        if found:
            box, self.copy_text = found
            self.copy_btn.set("copy")
            self.copy_btn.move(int(min(box.right(), self.viewport().width()) - 34), int(box.top() + 6))
            self.copy_fade_to(1.0)
        elif not self.copy_btn.underMouse():
            self.copy_fade_to(0.0)

    def leaveEvent(self, event):
        if not self.copy_btn.underMouse():
            self.copy_fade_to(0.0)
        super().leaveEvent(event)

    def copy_here(self):
        QApplication.clipboard().setText(self.copy_text)
        self.copy_btn.set("check")
        QTimer.singleShot(1300, lambda: self.copy_btn.set("copy"))

    def paint_style(self):
        self.setStyleSheet(f"QTextBrowser {{ background: transparent; border: none; "
                           f"color: {T[self.color]}; font-size: 14px; }}")

    def loadResource(self, kind, url):
        return None

    def set(self, text):
        self.source = text
        self.laid = self.viewport().width()
        was = [strip.horizontalScrollBar().value() for _, strip in self.strips]
        for _, strip in self.strips:
            strip.hide()
            strip.deleteLater()
        self.strips = []
        wide, pieces = [], []
        for table, piece in [(False, text)] if self.inner else widetable.split(text):
            if table:
                tight, roomy = widetable.widths(piece, self.PAD)
                if tight > max(80, self.laid):
                    pieces.append(f"\n{widetable.MARK}{len(wide)}\n")
                    wide.append((piece, roomy))
                    continue
            pieces.append(piece)
        self.document().setMarkdown("\n".join(pieces), QTextDocument.MarkdownNoHTML
                                    | QTextDocument.MarkdownDialectGitHub)
        self.dress_tables()
        if self.color == "bg":  # в тёмной реплике синяя ссылка не читается
            self.lighten_links()
        self.make_strips(wide)
        for (_, strip), value in zip(self.strips, was):
            strip.horizontalScrollBar().setValue(value)
        self.fit()

    def make_strips(self, wide):
        """Вместо метки оставляем пустое место по высоте таблицы и кладём туда прокрутку."""
        for number, (piece, roomy) in enumerate(wide):
            found = self.document().find(f"{widetable.MARK}{number}")
            if found.isNull():
                continue
            view = Markdown(self.color, inner=True)
            view.setFixedWidth(roomy)
            view.ensurePolished()  # шрифт из стиля нужен до того, как мерить высоту
            view.set(piece)
            strip = widetable.Strip(view, self.viewport())
            block = found.blockNumber()
            found.select(QTextCursor.BlockUnderCursor)
            found = QTextCursor(self.document().findBlockByNumber(block))
            found.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            found.insertText(" ")
            room = found.blockFormat()
            room.setLineHeight(strip.height_needed(), QTextBlockFormat.FixedHeight.value)
            found.setBlockFormat(room)
            strip.show()
            self.strips.append((block, strip))

    PAD = 8  # поле внутри ячейки

    def dress_tables(self):
        """Таблица в стиле чата: «чернильная» шапка, полосы строк, без решётки.
        Фон рисуем сами (paintEvent): Qt не умеет скруглять углы таблицы."""
        self.tables = []
        frames = [self.document().rootFrame()]
        while frames:
            frame = frames.pop()
            frames += frame.childFrames()
            if not isinstance(frame, QTextTable):
                continue
            look = frame.format()
            look.setBorder(0)
            look.setCellSpacing(0)
            look.setCellPadding(self.PAD)
            look.setTopMargin(6)
            look.setBottomMargin(8)
            look.setWidth(QTextLength(QTextLength.PercentageLength, 100))
            frame.setFormat(look)
            self.tables.append(frame)
            for column in range(frame.columns()):
                cell = frame.cellAt(0, column)
                cursor = cell.firstCursorPosition()
                cursor.setPosition(cell.lastCursorPosition().position(), QTextCursor.KeepAnchor)
                ink = QTextCharFormat()
                ink.setForeground(QColor(T["bg"]))
                cursor.mergeCharFormat(ink)

    def table_rows(self, table):
        """Прямоугольники строк таблицы в координатах поля."""
        layout = self.document().documentLayout()

        def block(cursor):
            return layout.blockBoundingRect(cursor.block())

        tops, bottom = [], 0
        left, right = None, 0
        for row in range(table.rows()):
            cells = [table.cellAt(row, column) for column in range(table.columns())]
            tops.append(min(block(c.firstCursorPosition()).top() for c in cells) - self.PAD)
            bottom = max(block(c.lastCursorPosition()).bottom() for c in cells) + self.PAD
            first = block(cells[0].firstCursorPosition()).left() - self.PAD
            left = first if left is None else min(left, first)
            right = max(right, block(cells[-1].firstCursorPosition()).right() + self.PAD)
        edges = [*tops, bottom]
        return [QRectF(left, edges[i], right - left, edges[i + 1] - edges[i])
                for i in range(len(tops))]

    def paintEvent(self, event):
        if self.tables:
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.Antialiasing)
            for table in self.tables:
                rows = self.table_rows(table)
                whole = rows[0].united(rows[-1])
                round_ = QPainterPath()
                round_.addRoundedRect(whole, 14, 14)
                p.save()
                p.setClipPath(round_)
                ink = QColor(T[self.color])
                p.fillRect(rows[0], ink)
                ink.setAlphaF(.06)
                for row in rows[2::2]:
                    p.fillRect(row, ink)
                p.restore()
                ink.setAlphaF(.14)
                p.setPen(QPen(ink, 1))
                p.drawRoundedRect(whole.adjusted(.5, .5, -.5, -.5), 14, 14)
            p.end()
        super().paintEvent(event)

    def lighten_links(self):
        block = self.document().begin()
        while block.isValid():
            spans = []
            it = block.begin()
            while not it.atEnd():
                part = it.fragment()
                if part.charFormat().isAnchor():
                    spans.append((part.position(), part.length()))
                it += 1
            for start, length in spans:
                cursor = QTextCursor(self.document())
                cursor.setPosition(start)
                cursor.setPosition(start + length, QTextCursor.KeepAnchor)
                look = QTextCharFormat()
                look.setForeground(QColor("#ffb7a3"))
                cursor.mergeCharFormat(look)
            block = block.next()

    def fit(self):
        # ширина внутренней таблицы задана заранее: поле её ещё не получило
        wide = self.minimumWidth() if self.inner else self.viewport().width()
        self.document().setTextWidth(max(80, wide))
        self.setFixedHeight(int(self.document().size().height()) + 4)
        layout = self.document().documentLayout()
        for number, strip in self.strips:
            place = layout.blockBoundingRect(self.document().findBlockByNumber(number))
            strip.setGeometry(0, int(place.top()), self.viewport().width(),
                              strip.height_needed())
        self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # ширина сменилась: таблица могла стать широкой или снова помещаться
        if not self.inner and self.viewport().width() != self.laid \
                and "|" in self.source:
            # при растягивании окна пересобираем таблицы один раз, когда движение стихло
            if getattr(self, "relay", None) is None:
                self.relay = QTimer(self)
                self.relay.setSingleShot(True)
                self.relay.setInterval(120)
                self.relay.timeout.connect(self.again)
            self.relay.start()
        self.fit()

    def again(self):
        if self.viewport().width() != self.laid:
            self.set(self.source)

    def wheelEvent(self, event):
        event.ignore()  # крутится вся переписка, а не отдельный ответ


def slim(info):
    """Из найденного по ссылке в разговоре храним только то, что показывает плашка."""
    if info.get("kind") == "playlist":
        return {"kind": "playlist", "title": info.get("title"),
                "items": [{"n": i["n"], "title": i["title"][:90], "duration": i.get("duration", 0)}
                          for i in info.get("items", []) if not i.get("dead")]}
    return {**{name: info.get(name) for name in ("title", "duration", "qualities", "audio_size")},
            "subs": [{"code": t["code"], "name": t["name"], "kind": t["kind"]}
                     for t in info.get("subs") or []]}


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
        found = chips.parse(attached) if role == "user" else []
        for row in found:
            box.addWidget(chips.Chip(*row))
        if found:
            box.addSpacing(2)
        else:  # не вложения, а обычная подпись
            note = QLabel(attached)
            note.setObjectName("note")
            note.setVisible(bool(attached))
            box.addWidget(note)
        self.bar = None
        box.addWidget(self.think_btn, 0, Qt.AlignLeft)
        box.addWidget(self.thought)
        box.addWidget(self.text)
        self.canvas = self.plaque = self.wait = None
        self.tools = QWidget()
        row = QHBoxLayout(self.tools)
        row.setContentsMargins(0, 0, 0, 0)
        self.copy_btn = lens.Round("copy", "Копировать", self.copy, 28)
        row.addWidget(self.copy_btn)
        self.say_btn = None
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
            if made["kind"] == "ask" and made.get("ask") == "model":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = modelhint.Hint(made)
                box.addWidget(self.card)
                page.listen_hint(self, made)
            elif made["kind"] == "ask":
                self.setObjectName("bare")  # у плашки своя карточка и тень
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = Card(made)
                box.addWidget(self.card)
                page.listen_card(self, made)
            elif made["kind"] == "shape":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = shapecard.ShapeCard(made)
                box.addWidget(self.card)
                page.listen_shape(self, made)
            elif made["kind"] == "metro":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = metrocard.MetroCard(page.box.host)
                box.addWidget(self.card)
            elif made["kind"] == "tuner":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = tunercard.TunerCard(page.box.host, bool(made.pop("fresh", False)))
                box.addWidget(self.card)
            elif made["kind"] == "erase":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.card = EraseCard(made["files"], made.get("what", ""))
                box.addWidget(self.card)
                page.listen_erase(self, made)
            elif made["kind"] == "notes":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.card = notescard.ResultCard(made, page.notes_cache()) \
                    if made["step"] == "result" else notescard.StepCard(made)
                box.addWidget(self.card)
                page.listen_notes(self, made)
            elif made["kind"] == "bridge":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                # сервер поднимаем только по свежей просьбе, не при открытии старого разговора
                box.addWidget(BridgeCard(page.box.host, made.get("files", []),
                                         made.pop("fresh", False)))
            elif made["kind"] == "plan":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                if page is not None:
                    page.plan_fresh(made)
                self.card = pipecard.PlanCard(made, page)
                if page is not None:
                    page.plan_cards[id(made)] = self.card
                box.addWidget(self.card)
            elif made["kind"] == "tool":
                self.plaque = plaque.Plaque(made, page.compare if page else None,
                                          page.hear_tracks if page else None,
                                            (lambda: page.open_place({"tool": "disk"}, []))
                                            if page else None,
                                            page.open_in_player if page else None)
                box.addWidget(self.plaque)
            else:
                self.show_made(box)
        else:
            self.show_parts(content, thought)
            self.tools.setVisible(role != "user" and bool(content))

    def equip(self, page):
        """Значки: у ответа — «вслух», у своего сообщения — изменить и переспросить."""
        if self.made or self.say_btn:
            return
        if self.role != "user":
            self.say_btn = lens.Round("speaker", "Прочитать вслух", size=28)
            self.say_btn.clicked.connect(
                lambda _=False: page.reader.toggle(self.content, self.say_btn))
            self.tools.layout().insertWidget(1, self.say_btn)
            return
        # значки стоят под тёмной плашкой, а не внутри: плашка остаётся по размеру слов
        self.bar = QWidget()
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(0, 0, 4, 0)
        row.setSpacing(2)
        row.addStretch()
        self.say_btn = lens.Round("pencil", "Изменить сообщение", lambda: page.edit(self), 26)
        row.addWidget(self.say_btn)
        row.addWidget(lens.Round("retry", "Спросить ещё раз", lambda: page.ask_again(self), 26))
        self.layout().setContentsMargins(16, 11, 16, 0)
        self.layout().addSpacing(2)
        self.layout().addWidget(self.bar)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.objectName() == "mine":
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            box = QRectF(self.rect())
            if self.bar:
                box.setBottom(self.bar.y() - 2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(box, 20, 20)
            p.end()
        if self.objectName() == "theirs":
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            lens.matte(p, self.rect(), 20)
            p.end()

    def live(self):
        """Ответ пишется прямо сейчас: слова выходят из тумана."""
        self.fog = parts.Fog(self.text)
        self.wait = Wait(self)
        self.layout().insertWidget(self.layout().indexOf(self.text), self.wait)
        self.text.hide()
        self.setMaximumWidth(430)
        self.setMinimumWidth(360)

    def awake(self):
        """Пошли первые слова: ожидание убираем, карточка снова во всю ширину."""
        wait, self.wait = self.wait, None
        wait.hide()
        wait.deleteLater()
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        if self.parentWidget() and self.parentWidget().layout():
            self.parentWidget().layout().setAlignment(self, Qt.Alignment())

    def show_parts(self, content, thought):
        changed = content != self.content
        self.content, self.reason = content, thought
        if self.wait:
            if not (content or thought):
                self.text.hide()
                return
            self.awake()
        self.text.set(content or ("" if thought else "…"))
        self.text.setVisible(bool(content) or not thought)
        self.think_btn.setVisible(bool(thought))
        self.think_btn.setText("Рассуждение" if content else "Думаю…")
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
        if made["kind"] in ("voice", "music"):
            if there:
                box.addWidget(parts.Voice(path))
            elif not path:  # ещё готовится
                self.canvas = parts.Develop(340, 120, "Подбираю голос" if made["kind"] == "voice"
                                            else "Сочиняю музыку")
                box.addWidget(self.canvas)
        else:
            wide, high = media.size_for(made.get("shape", "1:1"), 340, 4)
            self.canvas = parts.Develop(wide, high, "Снимаю кадры" if made["kind"] == "video"
                                        else "Собираю свет")
            box.addWidget(self.canvas)
            if there:
                self.picture(animate=False)
        self.after = QWidget()
        row = QHBoxLayout(self.after)
        row.setContentsMargins(0, 0, 0, 0)
        if made["kind"] == "video":   # кино смотрим здесь же, под картинкой
            row.addWidget(lens.Capsule("Смотреть", self.watch, "ink", "play"))
            row.addWidget(lens.Capsule("В плеере", lambda: self.reveal(False), "", "open"))
        else:
            row.addWidget(lens.Capsule("Открыть", lambda: self.reveal(False), "ink", "open"))
        row.addWidget(lens.Capsule("Папка", lambda: self.reveal(True), "", "folder"))
        row.addWidget(lens.Capsule("Ещё вариант", lambda: self.page.again(self.made), "", "retry"))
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
        if made["kind"] in ("voice", "music"):
            if self.canvas:
                self.canvas.clock.stop()
                self.canvas.hide()
            self.layout().insertWidget(self.layout().indexOf(self.after), parts.Voice(made["path"]))
        else:
            self.picture()
        self.after.show()

    def watch(self):
        path = self.made.get("path", "")
        if not path or not os.path.isfile(path):
            return
        old = getattr(self, "inline", None)
        if old is not None and isValid(old):
            old.hide()
            old.deleteLater()
            self.inline = None
            return
        self.inline = miniplayer.MiniPlayer(path, self.page.open_in_player if self.page else None)
        self.layout().insertWidget(self.layout().indexOf(self.after), self.inline)
        self.inline.toggle()

    def reveal(self, folder):
        path = self.made.get("path", "")
        if path and not folder and self.page and self.made.get("kind") == "video":
            return self.page.open_in_player(path)
        if path and not folder and viewers.show_here(self, path):
            return
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path) if folder else path))

    def toggle(self):
        self.open = not self.open
        self.show_parts(self.content, self.reason)

    def copy(self):
        QGuiApplication.clipboard().setText(self.content)
        self.copy_btn.set("check")
        self.copy_btn.setToolTip("Скопировано")

        def back():
            self.copy_btn.set("copy")
            self.copy_btn.setToolTip("Копировать")

        QTimer.singleShot(1400, self.copy_btn, back)


class Generation(QObject):
    """Куски ответа из фонового потока в окно."""
    piece = Signal(str, str)


def spoken(messages):
    """Разговор для модели: подряд идущие реплики одной стороны склеены (часть моделей
    требует строгого чередования)."""
    out = []
    for message in messages:
        if message.get("meet"):  # вопросы знакомства: их итог уже в правилах персоны
            continue
        if out and out[-1]["role"] == message["role"]:
            out[-1]["content"] += "\n\n" + message["content"]
        else:
            out.append({"role": message["role"], "content": message["content"]})
    return out


class TypeThrough(QObject):
    """Пока чат на виду и окно активно, любая печатная клавиша попадает в поле ввода, даже если
    курсор в нём не стоял. В другие поля ввода и в диалоги не лезем."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def eventFilter(self, watched, event):
        if event.type() != QEvent.KeyPress:
            return False
        page = self.page
        try:
            if not page.isVisible() or QApplication.activeWindow() is not page.window() \
                    or QApplication.activePopupWidget() is not None or QApplication.activeModalWidget():
                return False
            field = page.input
            if watched is field or not isinstance(watched, QWidget):
                return False
            focus = QApplication.focusWidget()
            if focus is not None and getattr(focus, "takes_keys", False):
                return False   # свои поля ввода без QLineEdit (клетки кода) печатают сами
            if focus is not None and (isinstance(focus, (QAbstractSpinBox, QComboBox))
                                      or (hasattr(focus, "isReadOnly") and not focus.isReadOnly())
                                      or focus is field or field.isAncestorOf(focus)):
                return False
            if getattr(page, "call", None) is not None and page.call.isVisible():
                return False
            mods = event.modifiers()
            paste = event.matches(QKeySequence.Paste)
            plain = event.text() and event.text().isprintable() \
                and not mods & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier)
            if not (plain or paste):
                return False
            if plain and event.text() == " " and isinstance(focus, QAbstractButton):
                return False   # пробел на кнопке — это нажатие кнопки
            field.setFocus()
            QApplication.sendEvent(field, event)
            return True
        except RuntimeError:   # страницу уже удалили
            return False


class LlmPage(FullPage):
    key, title, empty = "llm", "LOVI AI", "Документ"
    badge = False
    masks = "Все файлы (*)"
    want, least = (1100, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.back_btn.hide()   # в LOVI AI нет ни «Назад», ни «Разделы»
        self.nav_btn.hide()
        self.consent.hide()
        settings = box.host.settings
        self.models = store.Store(settings.get("llm_folder") or None)
        self.shelf = shelf.read(self.models.folder)  # список и метки с прошлой проверки
        catalog.overlay(self.shelf["list"])
        self.updating, self.asked_check = "", False
        self.server = engine.Server()
        self.ram = store.memory_gb()
        self.loading = ""
        self.after_download = None  # (модель, плашка, подсказка): что сделать после загрузки
        self.hinted = set()         # про эти просьбы уже советовали
        self.problem = ""
        self.stage = ""
        self.attached = []  # [(имя, текст)]
        self.paths = []     # пути приложенных документов, в том же порядке
        self.loose = []     # файлы не для чтения: с ними работают инструменты
        self.task = None    # что делает инструмент прямо сейчас
        self.plan_cards, self.plan_live = {}, None
        self.chats = [c for c in appstore._read("llm_chats.json", []) if c.get("messages")]
        self.chat = self.fresh_chat()
        self.mode = "auto"
        self.offered = False
        self.shape = settings.get("media_shape", "1:1")
        try:
            self.emotion = min(len(voices.MOODS) - 1,
                            max(0, int(settings.get("llm_emotion", voices.MOOD))))
        except (TypeError, ValueError):
            self.emotion = voices.MOOD
        try:
            self.speech = min(1.5, max(.5, float(settings.get("llm_speech", 1.0))))
        except (TypeError, ValueError):
            self.speech = 1.0
        self.voice_no = max(0, int(settings.get("llm_voice_no", 0) or 0))
        self.job = None  # что сейчас делается: dict для картинки, видео и голоса
        self.online = False  # сейчас читаем страницу из интернета
        self.picked = {kind: settings.get("media_" + kind, "") for kind in media.KINDS}
        self.seconds = settings.get("llm_music_len", 60)
        if self.seconds not in media.LENGTHS:
            self.seconds = 60
        self.model = settings.get("llm_model", "")
        self.ocr = settings.get("ocr_model", "")
        self.role = settings.get("llm_role", "plain")
        self.think = bool(settings.get("llm_think", False))
        self.web_on = bool(settings.get("llm_online", False))   # в интернет — только если включили
        github.ALLOWED = self.web_on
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
        self.persona = personaui.Host(self)
        self.editing = None  # (разговор, номер сообщения), которое правят
        self.reader = aloud.Reader(self)
        self.build()
        self.persona.build()
        self.show_chat()
        self.quiet = False  # открыт как стартовый экран
        if not self.ready_models():
            QTimer.singleShot(0, self.offer_models)

    # --- сборка экрана ----------------------------------------------------------------
    def build(self):
        self.stack = QWidget(self)

        self.center = QWidget(self.stack)
        main = QVBoxLayout(self.center)
        main.setContentsMargins(0, 0, 0, 0)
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
        self.scroll.viewport().setGraphicsEffect(Edges(self.scroll))
        main.addWidget(self.scroll, 1)
        self.status_line = QLabel()
        self.status_line.setObjectName("muted")
        self.status_line.setWordWrap(True)
        self.status_line.setAlignment(Qt.AlignHCenter)
        self.holder = QWidget()   # статус и поле ввода: колонка по центру, а прокрутка — во всю ширину
        hold = QVBoxLayout(self.holder)
        hold.setContentsMargins(0, 0, 0, 0)
        hold.setSpacing(8)
        hold.addWidget(self.status_line)

        self.dock = lens.Glass(32)
        self.dock.black = True
        dock = QVBoxLayout(self.dock)
        dock.setContentsMargins(10, 10, 10, 10)
        dock.setSpacing(6)
        self.files_btn = QWidget()  # лоток приложенных файлов
        self.tray = QHBoxLayout(self.files_btn)
        self.tray.setContentsMargins(2, 0, 2, 0)
        self.tray.setSpacing(8)
        self.tray.setAlignment(Qt.AlignLeft)
        dock.addWidget(self.files_btn)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.attach_btn = lens.Round("plus", "Приложить файл: текст читаю, с остальными работаю инструментами", self.browse)
        self.input = SmoothInput()
        self.input.hint = Hint(self.input)
        self.input.setObjectName("ask")
        self.input.setFixedHeight(44)
        self.input.installEventFilter(self)
        self.input.take = self.pasted
        self.input.textChanged.connect(self.grow_input)
        self.input.textChanged.connect(self.slash_show)
        self.input.textChanged.connect(self.send_face)
        self.warm_timer = QTimer(self)
        self.warm_timer.setSingleShot(True)
        self.warm_timer.timeout.connect(self.warm_up)
        self.input.textChanged.connect(lambda: self.warm_timer.start(700))
        self.send_btn = lens.Round("send", "Отправить", self.press_send, 44, "go")
        self.think_btn = lens.Round("think", "Думать перед ответом: умнее, но дольше",
                                    self.toggle_think)
        self.ctx_ring = ctxring.CtxRing(self.compress_now)
        top.addWidget(self.ctx_ring, 0, Qt.AlignBottom)
        self.net_btn = lens.Round("globe", "", self.toggle_web)
        self.net_btn.on = self.web_on
        self.net_btn.slash = 0.0 if self.web_on else 1.0
        self.net_tip()
        top.addWidget(self.attach_btn, 0, Qt.AlignVCenter)
        top.addWidget(self.input, 1)
        top.addWidget(self.net_btn, 0, Qt.AlignBottom)
        top.addWidget(self.think_btn, 0, Qt.AlignBottom)   # «Думать» — в одном ряду с микрофоном
        self.mic_btn = lens.Round("mic", "Сказать голосом", self.listen)
        top.addWidget(self.mic_btn, 0, Qt.AlignBottom)
        top.addWidget(self.send_btn, 0, Qt.AlignBottom)
        dock.addLayout(top)
        self.modes = lens.Pills(MODES, self.mode, ink=True, bare=True)
        self.modes.picked.connect(self.set_mode)
        self.shape_btn = lens.Capsule("", self.pick_shape, "bare", trail="down")
        self.speech_btn = lens.Capsule("", self.pick_speech, "bare", trail="down")
        self.length_btn = lens.Capsule("", self.pick_length, "bare", trail="down")
        self.role_btn = lens.Capsule("", self.pick_role, "bare", trail="down")
        self.who_btn = lens.Capsule("", self.pick_voice, "bare", trail="down")
        self.under_row = UnderRow(self.modes, (self.shape_btn, self.who_btn, self.speech_btn,
                                               self.length_btn, self.role_btn))
        dock.addWidget(self.under_row)
        hold.addWidget(self.dock)
        main.addWidget(self.holder)
        self.input.setAcceptDrops(False)  # брошенный файл — вложение, а не текст с путём
        self.input.viewport().setAcceptDrops(False)
        self.drop_fx = DropField(self, self.dock, self.files_btn)

        self.chip = lens.Chip(lambda: self.open_models("text"))
        self.chip.setParent(self.stack)
        self.chip.hide()   # название модели теперь на плашке у поля ввода

        self.rail = lens.Glass(27, self.stack)
        self.rail.black = True
        rail = QVBoxLayout(self.rail)
        rail.setContentsMargins(8, 8, 8, 8)
        rail.setSpacing(8)
        self.plus_btn = lens.Round("plus", "Новый разговор", self.pick_start)
        rail.addWidget(self.plus_btn)
        self.history_btn = lens.Round("panel", "Разговоры, персоны, навыки", self.toggle_history)
        rail.addWidget(self.history_btn)   # выбор модели — плашка у поля ввода
        self.rail.setFixedSize(54, 8 * 2 + 38 * 2 + 8)

        self.unload_btn = lens.Capsule("Выгрузить из памяти", self.unload, "bare")
        self.drawer = history.Shelf(self.stack, self.open_chat, self.new_chat, self.delete_chat,
                                    self.rename_chat, self.pin_chat, self.unload_btn)
        self.toast = history.Toast(self.stack)
        self.drawer.hide()
        self.drawer_fade = QGraphicsOpacityEffect(self.drawer)   # панель тает вместе с ходом
        self.drawer_fade.setOpacity(0.0)
        self.drawer.setGraphicsEffect(self.drawer_fade)
        self.drawer_share = 0.0
        self.drawer_move = QVariantAnimation(self)
        self.drawer_move.setDuration(380)
        self.drawer_move.setEasingCurve(QEasingCurve.InOutCubic)
        self.drawer_move.valueChanged.connect(self.drawer_step)

        self.slash = slash.Menu(self.stack)
        self.slash.chosen.connect(self.slash_chosen)
        self.net_down = False   # сети нет: плашка модели становится янтарной
        self.edge_line = LivingEdge(self.dock, self.edge_state,
                                    lambda: self.open_models(self.mode_kind()), self.is_calm,
                                    lambda: self.net_down)
        self.edge_line.under = self.under_row
        self.under_row.reserve = lambda: 0 if self.edge_line.rect_now.isEmpty() else int(
            self.edge_line.rect_now.right() - 10 + 8 - self.under_row.x())
        self.net_watch = QTimer(self)
        self.net_watch.setInterval(12000)
        self.net_watch.timeout.connect(self.net_check)
        self.net_watch.start()
        QTimer.singleShot(1500, self.net_check)
        self.panel = lens.ModelSheet(self)
        self.sky = Sky(self.stack)
        self.sky.target = lambda: QRectF(self.dock.mapTo(self.stack, QPoint(0, 0)),
                                         QSizeF(self.dock.size())) if self.dock.isVisible() else None
        self.dict_before = ""
        self.ears = ears.Ears(self)
        self.call = None
        self.document = None  # (формат, просьба): ответ сохранить в файл
        self.ears.level.connect(self.sky.hear)
        self.ears.words.connect(self.dictation_words)
        self.ears.ready.connect(lambda: setattr(self.sky, "note", "Слушаю…"))
        self.ears.finished.connect(self.heard)
        self.fetching = Work(self)
        self.setting_up = Work(self)   # установка движка 3D из шторки моделей
        self.setup_stage = ""
        self.setting_up.progress.connect(lambda share, caption: self.setup_step(share, caption))
        self.setting_up.finished.connect(self.setup_done)
        self.shaping = Work(self)   # 3D-объект собирается в фоне
        self.shaping.progress.connect(lambda share, caption: self.shape_step(share, caption))
        self.shaping.finished.connect(self.shape_done)
        self.watch = Work(self)  # проверка списка и серверов, четыре раза в сутки
        self.watch.finished.connect(self.checked_models)
        self.rounds = QTimer(self)
        self.rounds.setInterval(20 * 60 * 1000)  # сама проверка — не чаще раза в 6 часов
        self.rounds.timeout.connect(lambda: self.check_models())
        self.rounds.start()
        QTimer.singleShot(45000, self, lambda: self.check_models())
        self.fetching.progress.connect(self.fetch_progress)
        self.fetching.finished.connect(self.fetched)
        self.forget_ears = QTimer(self)  # модель речи держим в памяти ещё три минуты
        self.forget_ears.setSingleShot(True)
        self.forget_ears.setInterval(180_000)
        self.forget_ears.timeout.connect(self.ears.forget)
        self.paint_style()

    def place_parts(self):
        """Расставить всё внутри рабочего поля; панель разговоров сдвигает середину."""
        wide, high = self.stack.width(), self.stack.height()
        share = self.drawer_share
        self.rail.move(0, max(40, (high - self.rail.height()) // 2 - 60))
        side = history.WIDE
        # в узком окне панель ложится поверх разговора: иначе поле ввода налезло бы на неё
        beside = wide - 66 - side - 12 - 8 >= max(460, self.dock.minimumSizeHint().width())
        self.drawer.setGeometry(int(66 - 34 * (1 - share)), 6, side, high - 12)
        self.drawer.solid = not beside
        self.drawer.over = not beside
        push = side + 8 if beside else 0
        # колонка стоит по центру окна и сдвигается, только если без этого налезла бы на панель
        base_room = wide - 140
        base_col = min(760, base_room)
        base_x = 70 + (base_room - base_col) // 2
        if push:
            open_left = 70 + push
            open_x = max(base_x, open_left)
            open_col = min(760, wide - 8 - open_x)
        else:
            open_x, open_col = base_x, base_col
        x = int(base_x + (open_x - base_x) * share)
        column = int(base_col + (open_col - base_col) * share)
        lead = int(70 + push * share)   # слева от этой черты лежит панель разговоров
        lead = min(lead, x)
        if self.toast.isVisible():
            self.toast.move((wide - self.toast.width()) // 2, high - self.toast.height() - 18)
        badge = self.persona.badge if getattr(self, "persona", None) else None
        extra = badge.width() + 8 if badge and not badge.isHidden() else 0
        start = x + (column - extra) // 2
        if extra:
            badge.move(start, 0)
        self.chip.move(start + extra, 0)
        self.center.setGeometry(lead, 46, wide - lead, high - 46)
        sky = getattr(self, "sky", None)
        if sky is not None and sky.isVisible():
            sky.setGeometry(self.stack.rect())
        left_pad, right_pad = x - lead, max(0, wide - lead - (x - lead) - column)
        if (left_pad, right_pad) != getattr(self, "pads", None):
            self.pads = (left_pad, right_pad)
            self.holder.layout().setContentsMargins(left_pad, 0, right_pad, 0)
            self.feed.setContentsMargins(left_pad, 0, right_pad + 8, 0)

    def drawer_step(self, share):
        self.drawer_share = share
        # тает быстрее, чем едет: на ходу не видно, как она наезжает на соседние элементы
        self.drawer_fade.setOpacity(max(0.0, min(1.0, (share - .1) / .9)) ** 3)
        self.drawer_fade.setEnabled(share < .999)   # открытая панель рисуется напрямую
        self.drawer.setVisible(share > .002)
        self.place_parts()

    def toggle_history(self):
        opening = not self.history_btn.on
        self.history_btn.set(on=opening)
        self.drawer_move.stop()
        self.drawer_move.setStartValue(float(self.drawer_share))
        self.drawer_move.setEndValue(1.0 if opening else 0.0)
        self.drawer_move.start()
        if opening:
            self.show_history()
            self.drawer.show()
            self.drawer.raise_()

    def grow_input(self):
        lines = self.input.document().size().height()  # строк, не пикселей
        self.input.setFixedHeight(int(min(5, max(1, lines)) * self.input.fontMetrics()
                                      .lineSpacing()) + 22)

    def model_name(self, key):
        found = (media.find(key) or catalog.find(key)) if key else None
        if found:
            return found["name"]
        return os.path.splitext(os.path.basename(key[5:]))[0] if key.startswith("file:") else ""

    def net_check(self):
        """Раз в 12 секунд тихо проверяем, есть ли сеть (в фоне, 2 секунды на ответ)."""
        import socket
        import threading
        if not self.web_on:   # без разрешения даже не проверяем, есть ли сеть
            self.net_down = False
            return

        def look():
            alive = False
            for host in (("1.1.1.1", 53), ("8.8.8.8", 53)):
                try:
                    socket.create_connection(host, 2).close()
                    alive = True
                    break
                except OSError:
                    continue
            self.net_down = not alive

        threading.Thread(target=look, daemon=True).start()

    def edge_state(self):
        """Для кромки панели: (кто, что делает, вид модели, занят, в интернете)."""
        if self.job:
            kind = self.job["kind"]
            verb = {"image": "рисует", "video": "снимает", "voice": "озвучивает",
                    "music": "сочиняет"}[kind]
            return self.model_name(self.job["model"]), verb, kind, True, False
        if self.reply.running and not self.task:
            verb = "читает сайт" if self.online else "пишет"
            return self.model_name(self.model), verb, "text", True, self.online
        if self.task:
            web = bool(self.task.get("web"))
            return "Инструменты", "скачивают" if web else "работают", "text", True, web
        if self.loading:
            kind = media.kind_of(self.loading) or "text"
            return self.model_name(self.loading), "скачивается", kind, True, False
        kind = self.mode_kind()
        name = self.model_name(self.chosen(kind))
        if not name or not self.models.path(self.chosen(kind)):
            return "Нет модели", "", kind, False, False
        return name, "", kind, False, False

    def is_calm(self):
        """Чат в покое: ничего не печатают, не говорят, никто не отвечает и не работает."""
        return not (self.reply.running or self.job or self.task or self.loading
                    or self.mic_btn.on or self.input.toPlainText().strip()
                    or self.shaping.running or self.setting_up.running)

    def mode_kind(self):
        return self.mode if self.mode in media.KINDS else "text"

    def use_idea(self, mode, words):
        self.set_mode(mode)
        self.input.setPlainText(words)
        cursor = self.input.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.input.setTextCursor(cursor)

    def mood(self):
        """Что происходит, пока разговор пуст: это показывает рой в центре."""
        heat = self.server.heat if hasattr(self.server, "heat") else None
        if heat and heat[1].is_alive():
            return "think"
        return "hear" if self.input.toPlainText().strip() else "idle"

    def user_name(self):
        saved = str(self.box.host.settings.get("user_name", "")).strip()
        if saved:
            return saved
        import getpass
        try:
            login = getpass.getuser()
        except Exception:
            return ""
        return login.capitalize() if login.isalpha() and len(login) > 2 and \
            login.lower() not in ("admin", "user", "root", "owner", "administrator") else ""

    def welcome(self):
        """Крупное приветствие на пустом экране; пропадает вместе с ним, когда начался разговор."""
        hour = time.localtime().tm_hour
        said = ("Доброе утро" if 5 <= hour < 12 else "Добрый день" if 12 <= hour < 18
                else "Добрый вечер" if 18 <= hour < 23 else "Доброй ночи")
        name = self.user_name()
        title = QLabel(f"{said}, {name}" if name else said)
        title.setObjectName("welcome")
        title.setAlignment(Qt.AlignHCenter)
        title.setCursor(Qt.PointingHandCursor)
        title.setToolTip("Нажми, чтобы поменять имя")
        title.mousePressEvent = lambda _e: self.ask_name()
        return title

    def ask_name(self):
        name, ok = QInputDialog.getText(self, "Как к тебе обращаться?", "Имя:",
                                        text=self.user_name())
        if ok:
            self.box.host.settings["user_name"] = name.strip()
            appstore.save_settings(self.box.host.settings)
            self.show_chat()

    def hello(self):
        """Пустой экран: рой искр, приглашение и три подсказки."""
        card = QWidget()
        column = QVBoxLayout(card)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(10)
        column.addWidget(self.welcome(), 0, Qt.AlignHCenter)
        column.addStretch()
        column.addWidget(Swarm(self.mood, self.persona.orb), 0, Qt.AlignHCenter)
        title = QLabel("Что придумаем сегодня?")
        title.setObjectName("hello")
        title.setAlignment(Qt.AlignHCenter)
        column.addWidget(title)
        note = QLabel("Всё считается на этом компьютере. Модель может ошибаться — "
                      "проверяй важное.")
        note.setObjectName("muted")
        note.setAlignment(Qt.AlignHCenter)
        note.setWordWrap(True)
        column.addWidget(note)
        column.addStretch()
        return card

    def paint_style(self):
        base, edge = (lens.css(c) for c in lens.glass())
        style = f"""
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QFrame#mine {{ background: transparent; border: none; }}
QFrame#mine QLabel#note {{ color: {T['bg']}; }}
QFrame#theirs {{ background: {base}; border: 1px solid {edge}; border-radius: 20px; }}
QLabel#cap {{ color: {T['mu']}; font-size: 10px; font-weight: 800; padding: 0 8px; }}
QLabel#hello {{ color: {T['fg']}; font-size: 26px; }}
QLabel#welcome {{ color: {T['fg']}; font-size: 46px; font-weight: 800; padding: 28px 0 0 0; }}
QPushButton#idea {{ background: {base}; border: 1px solid {edge}; border-radius: 17px;
  min-height: 34px; padding: 0 16px; font-size: 12px; font-weight: 700; color: {T['fg']}; }}
QPushButton#idea:hover {{ border-color: {T['ac']}; }}
QPushButton#mini {{ border: none; border-radius: 14px; min-height: 28px; padding: 0 10px;
  font-size: 12px; font-weight: 700; background: transparent; color: {T['mu']}; }}
QPushButton#mini:hover {{ color: {T['fg']}; background: {lens.rgba('fg', .07)}; }}
QPlainTextEdit#ask {{ background: transparent; border: none; padding: 6px 4px;
  font-size: 15px; color: {T['fg']}; }}
"""
        self.stack.setStyleSheet(style)
        self.drawer.restyle_shelf()
        self.panel.setStyleSheet(f"""
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:horizontal {{ height: 6px; background: transparent; margin: 0; border: none; }}
QScrollBar::handle:horizontal {{ background: {lens.rgba('fg', .18)}; border-radius: 3px;
  min-width: 40px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; border: none; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}
QLabel#head {{ font-size: 17px; font-weight: 800; color: {T['fg']}; }}
QProgressBar {{ background: {T['soft']}; border: none; border-radius: 2px; }}
QProgressBar::chunk {{ background: {T['ac']}; border-radius: 2px; }}
""")

    def paintEvent(self, event):
        p = QPainter(self)
        top = self.body().top() - 14
        p.setRenderHint(QPainter.Antialiasing)
        shape = lens.outline(self)
        p.fillPath(shape, QColor(T["bg"]))
        p.setClipPath(shape)
        lens.backdrop(p, self.rect().adjusted(0, top, 0, 0))
        p.end()
        super().paintEvent(event)

    def retheme(self):
        super().retheme()
        self.paint_style()
        for view in self.findChildren(Markdown):
            view.paint_style()
            if view.source:
                view.set(view.source)
        self.panel.hide()
        self.dock.update()
        self.sync()

    def layout_page(self, area):
        self.head_edge = self.width() - SIDE
        self.stack.setGeometry(area)
        self.place_parts()
        self.panel.setGeometry(area)

    def refresh(self):
        super().refresh()
        self.sync()

    def status(self):
        return "Всё считается на этом компьютере"

    def set_mode(self, mode):
        self.mode = mode
        self.modes.select(mode)
        self.sync()
        self.input.setFocus()

    def pick_shape(self):
        lens.drop(self.shape_btn, [(s, lambda s=s: self.set_shape(s), s == self.shape)
                                   for s in media.SHAPES])

    def set_shape(self, shape):
        self.shape = shape
        self.remember_setting("media_shape", shape)
        self.sync()

    def pick_length(self):
        lens.drop(self.length_btn, [(length_text(v), lambda v=v: self.set_length(v),
                                     v == self.seconds) for v in media.LENGTHS])

    def set_length(self, seconds):
        self.seconds = seconds
        self.remember_setting("llm_music_len", seconds)
        self.sync()

    def pick_speech(self):
        lens.drop(self.speech_btn, [(name, lambda v=v: self.set_speech(v), v == self.speech)
                                    for v, name in ((.5, "Очень медленно"), (.7, "Медленно"),
                                                    (.9, "Чуть медленнее"), (1.0, "Обычный темп"),
                                                    (1.2, "Бодрее"), (1.3, "Быстро"),
                                                    (1.5, "Очень быстро"))])

    def pick_voice(self):
        count = (media.find(self.picked["voice"]) or {}).get("voices", 1)
        lens.drop(self.who_btn, [(self.voice_name(i), lambda i=i: self.set_voice(i),
                                  i == self.voice_no) for i in range(count)])

    def voice_name(self, number):
        return voices.name(number) if self.picked.get("voice") == "supertonic" \
            else f"Голос {number + 1}"

    def set_voice(self, number):
        self.voice_no = number
        if not self.persona.keep("voice", number):
            self.remember_setting("llm_voice_no", number)
        self.sync()

    def sample(self):
        path = self.box.host.settings.get("llm_sample", "")
        return path if path and os.path.isfile(path) else ""

    def sample_title(self):
        path = self.sample()
        if not path:
            return "Образец голоса…"
        name = os.path.basename(path)
        return "Образец: " + (name if len(name) <= 22 else name[:10] + "…" + name[-10:])

    def pick_sample(self):
        path, _ = QFileDialog.getOpenFileName(
            self.window(), "Образец голоса (свой или с согласия человека)", "",
            "Запись (*.wav *.mp3 *.m4a *.ogg *.flac *.aac *.mp4 *.mov);;Все файлы (*)")
        if not path:
            return
        self.remember_setting("llm_sample", path)
        if self.panel.isVisible():
            self.panel.build()
        self.sync()
        self.box.say("Образец принят. Клонируй голос только с согласия человека")

    def set_emotion(self, number):
        self.emotion = number
        if not self.persona.keep("mood", number):
            self.remember_setting("llm_emotion", number)

    def set_speech(self, value):
        self.speech = value
        if not self.persona.keep("speed", value):
            self.remember_setting("llm_speech", value)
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
        if kind == "shape":
            return "triposg" if triposg.ready() else ""
        return self.model if kind == "text" else self.picked[kind]

    def choose(self, key):
        kind = media.kind_of(key)
        if media.is_ocr(key):
            self.ocr = key
            self.remember_setting("ocr_model", key)
        elif kind:
            self.picked[kind] = key
            self.remember_setting("media_" + kind, key)
        else:
            self.model = key
            self.remember_setting("llm_model", key)
        self.sync()

    def shape_rows(self):
        return [dict(
            key="triposg", name="TripoSG", tag="Картинка → 3D", license="MIT",
            line=f"{triposg.SIZE_TEXT.split(',')[0]} · Картинка → 3D",
            about="Собирает 3D-объект по картинке: описание «/3d» сперва рисуется моделью "
                  "картинок, а потом превращается в сетку. Результат открывается в просмотрщике.",
            tip="Нужны Windows и видеокарта NVIDIA от 8 ГБ памяти.",
            facts=("Установка ≈ 4 ГБ, веса ≈ 3 ГБ при первом запуске", "Видеопамять от 8 ГБ"),
            works=("3D",), rate=(), weight="≈ 7 ГБ", new=True)]

    def rows(self, kind):
        """Всё для списка моделей одного вида."""
        if kind == "shape":
            return self.shape_rows()
        if kind != "text":
            return [dict(key=m["key"], name=m["name"], tag=m["tag"], license=m["license"],
                         line=f"{size_text(m['gb'])} · {m['tag']}", about=m["about"], tip=m["tip"],
                         facts=(f"Вес ≈ {size_text(m['gb'])}", f"Память от {m['ram']} ГБ"),
                         works=({"image": "Картинки", "video": "Видео", "voice": "Голос",
                                "music": "Музыка"}[kind],),
                         rate=m["rate"], weight=size_text(m["gb"]), new=m.get("new", False),
                         adult=m.get("adult", False))
                    for m in media.KINDS[kind]]
        rows = [dict(key=m["key"], name=m["name"], tag=m["tag"], license=m["license"],
                     line=f"{size_text(m['gb'])} · {m['tag']}", about=m["about"],
                     tip="Умеет рассуждать перед ответом." if m["thinks"]
                         else "Отвечает сразу, без режима рассуждения.",
                     facts=(f"Вес ≈ {size_text(m['gb'])}",
                            f"Память от {catalog.memory_for(m['gb'])} ГБ"),
                     works=("Текст", "Код"),
                     # у модели из свежего списка оценок нет: выдумывать их не будем
                     rate=tuple(zip(catalog.RATE_NAMES, catalog.RATES.get(m["key"], ()))),
                     weight=size_text(m["gb"]), new=m["key"] in catalog.NEW or m.get("new", False))
                for m in catalog.models()]
        for key, name in self.ready_models():
            if key.startswith("file:"):
                rows.append(dict(key=key, name=name, tag="Своя модель", license="лицензия неизвестна",
                                 line="свой файл", about="Файл с этого компьютера.",
                                 tip="Что умеет, зависит от самой модели.", facts=(),
                                 works=("Текст",), rate=(), weight="свой"))
        rows += [dict(key=m["key"], name=m["name"], tag=m["tag"], license=m["license"],
                      line=f"{size_text(m['gb'])} · {m['tag']}", about=m["about"], tip=m["tip"],
                      facts=(f"Вес ≈ {size_text(m['gb'])}", f"Память от {m['ram']} ГБ"),
                      works=("Картинка → текст",), rate=m["rate"], weight=size_text(m["gb"]),
                      new=m.get("new", False), group="ocr")
                 for m in media.OCR]
        return rows

    def shape_state(self):
        have = triposg.ready()
        busy = self.setting_up.running
        news = "" if have or busy else triposg.supported()
        return dict(have=have, busy=busy, mark="", news=news, partial=0,
                    share=self.setting_up.share if busy else 0.0,
                    caption=self.setup_stage if busy else "", chosen=have, fit="")

    def state(self, key):
        if key == "triposg":
            return self.shape_state()
        model = media.find(key) or catalog.find(key)
        own = key.startswith("file:")
        have = bool(self.models.path(key))
        busy = self.loading == key
        retired = catalog.retired(key)
        mark = shelf.GONE if retired else self.shelf["state"].get(key, "")
        news = ""
        if mark == shelf.GONE:
            news = "Больше не скачать с сервера" + (": скачанная работает, не удаляй её." if have else ".")
            other = catalog.find((retired or {}).get("successor", "")) \
                or media.find((retired or {}).get("successor", ""))
            if other:
                news += f" Замена: {other['name']}."
            news += " " + (retired or {}).get("note", "")
        elif mark == shelf.UPDATE and have:
            news = "Вышла новая сборка: старая работает, пока не обновишь."
        else:
            mark = ""
        return dict(have=have, busy=busy, mark=mark, news=news.strip(),
                    partial=0 if own else self.models.partial(key),
                    share=self.work.share if busy else 0.0, caption=self.stage if busy else "",
                    chosen=(self.ocr == key) if media.is_ocr(key)
                    else self.chosen(media.kind_of(key) or "text") == key,
                    fit="" if own or not model else FIT[store.fit(model["gb"], self.ram)])

    def toggle_models(self, kind):
        if self.panel.isVisible() and self.panel.kind == kind:
            self.panel.hide()
        else:
            self.open_models(kind)

    def offer_models(self):
        """Первый заход без моделей: список открывается сам, а Esc уводит из инструмента."""
        if self.quiet:
            return
        self.open_models("text")
        self.offered = True

    def open_models(self, kind):
        self.offered = False
        self.panel.open_for(kind)
        self.sync()

    def sync(self):
        names = {}
        for kind in lens.KIND_TITLES:
            ready = dict(self.ready(kind))
            if self.chosen(kind) not in ready:
                first = next(iter(ready), "")
                if kind == "text":
                    self.model = first
                else:
                    self.picked[kind] = first
            names[kind] = ready.get(self.chosen(kind), "")
        kind = self.mode_kind()
        self.chip.set(names[kind] or f"{lens.KIND_TITLES[kind]}: скачать модель")
        self.shape_btn.setVisible(self.mode in ("image", "video"))
        self.shape_btn.setText(f"Формат {self.shape}")
        voice = media.find(self.picked["voice"]) or {}
        count = voice.get("voices", 1)
        item = self.persona.book.active
        self.voice_no = min(item["voice"] if item else self.voice_no, count - 1)
        self.who_btn.setVisible(self.mode == "voice" and count > 1)
        self.who_btn.setText(self.voice_name(self.voice_no))
        # у клона темп не настраивается: он берётся из образца
        self.speech_btn.setVisible(self.mode == "voice" and voice.get("engine") != "clone")
        self.speech_btn.setText(f"Темп ×{self.speech:g}")
        self.length_btn.setVisible(self.mode == "music")
        self.length_btn.setText(f"Длина {length_text(self.seconds)}")
        self.input.hint.set_mode(self.mode)
        self.role_btn.setVisible(self.mode in ("auto", "text"))
        self.role_btn.setText(next((r[1] for r in ROLES if r[0] == self.role), ROLES[0][1]))
        self.think_btn.set(on=self.think)
        self.ctx_ring.set(recap.usage(self.chat))
        self.unload_btn.setVisible(self.server.alive and not self.reply.running)
        self.send_face()
        self.show_files()
        self.persona.refresh()
        self.place_parts()
        self.panel.sync()

    def can_call(self):
        """Поле пустое и ничего не приложено: на кнопке отправки «Созвон»."""
        return not (self.reply.running or self.ears.listening or self.input.toPlainText().strip()
                    or self.attached or self.loose or self.paths)

    def send_face(self):
        if not hasattr(self, "ears"):
            return
        icon = "stop" if self.reply.running else "call" if self.can_call() else "send"
        tip = {"stop": "Стоп", "call": "Созвон: поговорить голосом", "send": "Отправить (Enter)"}[icon]
        self.send_btn.set(icon)
        self.send_btn.setToolTip(tip)
        self.send_btn.setAccessibleName(tip)

    def open_call(self):
        self.reader.stop()
        if self.call is None:
            self.call = CallView(self)
        self.call.begin()

    def show_files(self):
        shown = getattr(self, "shown_files", None)
        names = [(name, len(text)) for name, text in self.attached]
        names += [(os.path.basename(path), weight(path)) for path in self.loose]
        self.files_btn.setVisible(bool(names))
        self.dock.accent = bool(names)
        self.dock.update()
        if names == shown:
            return
        self.shown_files = names
        self.clean(self.tray)
        for index, (name, size) in enumerate(names):
            self.tray.addWidget(lens.FileChip(name, size, lambda i=index: self.detach(i)))

    def act_shape(self):
        if self.setting_up.running:
            return self.setting_up.cancel()
        if triposg.ready():
            self.panel.hide()
            self.set_mode("shape")
            return
        problem = triposg.supported()
        if problem:
            return self.box.say(problem)
        self.setup_stage = ""
        self.setting_up.start(lambda progress, cancelled: triposg.install(progress, cancelled))
        self.panel.build()

    def setup_step(self, share, caption):
        self.setup_stage = caption
        self.panel.sync()

    def setup_done(self, result, error, stopped):
        if error:
            self.box.say("Не получилось: " + error)
        elif not stopped:
            self.box.say("Движок 3D готов")
        if self.panel.isVisible():
            self.panel.build()

    def act(self, key):
        if key == "triposg":
            return self.act_shape()
        if self.loading == key:
            return self.work.cancel()
        mark = self.state(key)["mark"]
        if self.models.path(key) and not (mark == shelf.UPDATE and self.peeking_update(key)):
            self.choose(key)
            self.panel.hide()
            return self.input.setFocus()
        if mark == shelf.GONE:
            return self.box.say("Этой модели на сервере больше нет")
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

    def peeking_update(self, key):
        return self.updating == key

    def update_model(self, key):
        """Скачать свежую сборку поверх; пока качается, файлы подменяются по одному."""
        if self.reply.running:
            return self.box.say("Модель сейчас может работать: дождись ответа")
        if self.server.model and self.server.model.startswith(str(self.models.place(key))):
            self.server.cool()
            self.server.stop()
        self.updating = key
        self.act(key)
        self.updating = ""

    # --- вести с серверов -------------------------------------------------------------
    def check_models(self, asked=False):
        if self.watch.running or self.loading:
            return
        if not asked and not shelf.due(self.models.folder):
            return
        self.asked_check = asked
        models = self.models
        self.watch.start(lambda progress, cancelled: shelf.check(models, progress, cancelled))
        self.panel.sync()

    def checked_models(self, result, error, stopped):
        if result:
            self.shelf = result
            if result["state"].get(self.loading) == shelf.UPDATE:
                self.shelf["state"].pop(self.loading)
        if self.asked_check and (error or not result or not result["reached"]):
            self.box.say("Серверы не отвечают: проверь интернет")
        elif self.asked_check:
            marks = list(result["state"].values())
            self.box.say("Модели проверены" + (", есть вести: смотри метки" if marks else
                                               ", всё на месте"))
        if self.panel.isVisible():
            self.panel.build()

    def checked_line(self):
        return "Проверяю…" if self.watch.running else shelf.ago(self.shelf["checked"])

    def on_progress(self, share, caption):
        waiting = self.after_download
        if waiting and waiting[0] == self.loading and isValid(waiting[1].card):
            waiting[1].card.downloading(share, caption)
        self.stage = caption
        now = time.monotonic()   # не чаще шести раз в секунду: иначе шторка тормозит загрузкой
        if share < 1 and now - getattr(self, "synced_at", 0) < .16:
            return
        self.synced_at = now
        self.panel.sync()

    def on_finished(self, result, error, stopped):
        self.models.refresh()
        key, self.loading = self.loading, ""
        self.problem = "Не получилось: " + error if error else ""
        self.status_line.setText(self.problem)
        if result:
            if self.shelf["state"].get(key) == shelf.UPDATE:  # только что обновили
                self.shelf["state"].pop(key)
                shelf.write(self.models.folder, {k: self.shelf[k] for k in ("checked", "list", "state")})
            self.choose(key)
            name = (catalog.find(key) or media.find(key))["name"]
            self.box.say(f"{name} скачана")
        waiting, self.after_download = self.after_download, None
        if waiting and waiting[0] == key and isValid(waiting[1].card):
            if result:
                self.hint_ready(waiting[1], waiting[2], key)
            else:
                waiting[1].card.stopped()
        if self.panel.isVisible():
            self.panel.build()
        if error:
            self.box.say(self.problem)
        self.sync()

    def remove_model(self, key):
        if key == "triposg":
            if self.shaping.running:
                return self.box.say("Сейчас собирается объект: дождись конца")
            answer = QMessageBox.question(self.window(), "LOVI AI",
                                          "Удалить движок 3D с диска? Потом его можно скачать снова.")
            if answer == QMessageBox.Yes:
                triposg.remove()
                self.panel.build()
            return
        warning = "\n\nОсторожно: на сервере её больше нет, скачать снова не получится." \
            if not key.startswith("file:") and self.state(key)["mark"] == shelf.GONE else ""
        answer = QMessageBox.question(self.window(), "LOVI AI",
                                      "Удалить файлы этой модели с диска?" + warning)
        if answer != QMessageBox.Yes:
            return
        if self.server.model and self.server.model.startswith(str(self.models.place(key))):
            if self.reply.running:
                return self.box.say("Модель сейчас отвечает")
            self.server.cool()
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
        own = self.box.host.settings.get("llm_role_text", "")
        rows = [(name, own.replace("\n", " ") if k == "own" and own else ROLE_NOTES[k],
                 k == self.role, self.write_role if k == "own" else
                 lambda k=k: self.set_role(k)) for k, name, _ in ROLES]
        self.role_pop = lens.RolePop(self, rows)
        self.role_pop.over(self.role_btn)

    def write_role(self):
        text, ok = QInputDialog.getMultiLineText(
            self.window(), "Своя роль", "Кем быть модели и как отвечать:",
            self.box.host.settings.get("llm_role_text", ""))
        if not ok or not text.strip():
            return
        self.remember_setting("llm_role_text", text.strip()[:2000])
        self.set_role("own")

    def system_prompt(self):
        """Роль, а поверх неё выбранная персона и память о человеке."""
        if self.role == "own":
            role = self.box.host.settings.get("llm_role_text", "") or ROLES[0][2]
        else:
            role = next((r[2] for r in ROLES if r[0] == self.role), ROLES[0][2])
        return "\n\n".join(t for t in (role, self.persona.instructions()) if t)

    def echo(self, said, reply, meet=False):
        """Реплика и ответ без модели: «запомни…» и вопросы знакомства."""
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = "Знакомство" if meet else (said or reply).splitlines()[0][:60]
        extra = {"meet": True} if meet else {}
        if said:
            self.chat["messages"].append({"role": "user", "content": said, "shown": said, **extra})
            self.place(Message("user", said))
        self.chat["messages"].append({"role": "assistant", "content": reply, "thought": "", **extra})
        self.place(Message("assistant", reply))
        self.stick = True
        self.save_chats()
        self.show_history()

    def set_role(self, key):
        self.role = key
        self.remember_setting("llm_role", key)
        self.sync()

    def net_tip(self):
        self.net_btn.setToolTip("Интернет включён: выхожу в сеть только по твоей просьбе"
                                if self.web_on else "Интернет выключен: всё работает на этом компьютере")
        self.net_btn.setAccessibleName(self.net_btn.toolTip())

    def toggle_web(self):
        self.web_on = not self.web_on
        github.ALLOWED = self.web_on
        self.remember_setting("llm_online", self.web_on)
        self.net_btn.set(on=self.web_on)
        self.net_tip()
        self.status_line.setText("Интернет включён: выхожу в сеть только по твоей просьбе"
                                 if self.web_on else "Интернет выключен: всё считается здесь")
        if self.web_on:
            self.net_check()

    def web_refused(self):
        """Просьба, которой нужна сеть, а глобус выключен: подсказываем, не лезем в интернет сами."""
        self.status_line.setText("Для этого нужен интернет: включи глобус рядом с микрофоном")
        self.net_btn.setFocus()

    def compress_now(self):
        """Нажали на кольцо памяти: начало разговора сжимается в конспект."""
        if self.reply.running or not self.model or not self.models.path(self.model):
            return
        upto = recap.cut(self.chat, force=True)
        if not upto:
            return self.status_line.setText("Сжимать пока нечего: разговор ещё короткий")
        if getattr(self, "squeezer", None) is None:
            self.squeezer = Work(self)

            def got(result, error, stopped):
                if result and not error and not stopped:
                    chat, upto_, text = self.squeezing
                    recap.keep(chat, upto_, text)
                    self.save_chats()
                    self.status_line.setText("Начало разговора сжато в конспект")
                else:
                    self.status_line.setText("Не получилось сжать: " + (error or "остановлено"))
                self.sync()

            self.squeezer.finished.connect(lambda r, e, s: got(r, e, s))
        chat, server, path = self.chat, self.server, self.models.path(self.model)
        self.status_line.setText("Сжимаю начало разговора…")

        def job(progress, cancelled):
            server.await_warm(path, progress, cancelled)
            server.start(path, progress, cancelled)
            text = server.chat(recap.request(chat, upto), False, lambda *_: None, cancelled,
                               temperature=.2)[0]
            self.squeezing = (chat, upto, text)
            return text

        self.squeezing = (chat, upto, "")
        self.squeezer.start(job)

    def toggle_think(self):
        self.think = not self.think
        self.remember_setting("llm_think", self.think)
        self.sync()

    def unload(self):
        if not self.reply.running:
            self.server.cool()
            self.server.stop()
            self.sync()

    # --- вложения --------------------------------------------------------------------
    def add(self, paths):
        for path in paths:
            try:
                content = read_document(path)
            except (OSError, ValueError) as error:
                if os.path.isfile(path) and path not in self.loose:
                    self.loose.append(path)  # не текст: пригодится инструментам
                else:
                    self.box.say(f"{os.path.basename(path)}: {error}")
                continue
            used = sum(len(t) for _, t in self.attached)
            room = ATTACH_LIMIT - used
            if room < 200:
                self.box.say("Больше текста модели не поместится")
                self.loose.append(path)
                continue
            if len(content) > room:
                content = content[:room]
                self.box.say("Файл большой: взял только начало")
            self.attached.append((os.path.basename(path), content))
            self.paths.append(path)
        self.panel.hide()
        self.sync()

    def send_files(self, paths):
        """Файл из просмотрщика: прикрепить к полю ввода и подсказать, что с ним можно сделать."""
        self.add([p for p in paths if os.path.isfile(p)])
        self.input.setFocus()
        self.status_line.setText("Файл прикреплён: напиши, что с ним сделать, или просто отправь")

    def detach(self, index=None):
        if index is None:
            self.attached, self.paths, self.loose = [], [], []
        elif index < len(self.attached):
            del self.attached[index], self.paths[index:index + 1]
        else:
            del self.loose[index - len(self.attached):index - len(self.attached) + 1]
        self.sync()

    # --- разговор --------------------------------------------------------------------
    def fresh_chat(self):
        return {"id": uuid.uuid4().hex, "title": "Новый разговор", "messages": []}

    def save_chats(self):
        history.stamp(self.chat)
        if self.chat["messages"] and self.chat not in self.chats:
            self.chats.insert(0, self.chat)
        history.trim(self.chats)
        try:
            appstore._write("llm_chats.json", self.chats)
        except OSError:
            pass

    def pick_start(self):
        """«+»: новый разговор как есть или сразу с одной из персон."""
        book = self.persona.book
        if not book.items:
            return self.new_chat()
        rows = [("Новый разговор", self.new_chat)]
        rows += [(item["name"], lambda key=item["id"]: self.new_with(key), item["id"] == book.active_id)
                 for item in book.items]
        if book.active_id:
            rows.append(("Без персоны", lambda: self.new_with("")))
        box = lens.Menu(self.window(), rows)
        box.popup(self.plus_btn.mapToGlobal(QPoint(self.plus_btn.width() + 8, 0)))

    def new_with(self, key):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        self.persona.select(key)
        self.new_chat()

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
        if getattr(self.drawer, "over", False) and self.history_btn.on:
            self.toggle_history()  # панель лежит поверх разговора: выбрал — убираем

    def delete_chat(self, chat):
        if self.reply.running and chat is self.chat:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        at, was = self.chats.index(chat), chat is self.chat
        self.chats.remove(chat)
        self.toast.show_for(chat["title"], lambda: self.restore_chat(chat, at, was))
        if was:
            self.chat = self.fresh_chat()
        self.save_chats()
        if self.reply.running:  # ответ ещё пишется: ленту не пересобираем
            return self.show_history()
        self.show_chat()

    def restore_chat(self, chat, at, was):
        self.chats.insert(at, chat)
        if was and not self.chat["messages"] and not self.reply.running:
            self.chat = chat
        self.save_chats()
        if self.reply.running:
            return self.show_history()
        self.show_chat()

    def rename_chat(self, chat, name):
        if name:
            chat["title"], chat["custom"] = name, True  # ручное имя модель не трогает
            self.save_chats()
        QTimer.singleShot(0, self, self.show_history)

    def autoname(self, chat):
        """После первого ответа модель сама коротко называет разговор (один раз, молча)."""
        if chat.get("named") or chat.get("custom") or len(chat["messages"]) < 2 \
                or not self.model or self.reply.running:
            return
        chat["named"] = True
        first = " ".join(str(m.get("shown") or m["content"]) for m in chat["messages"][:2])[:700]
        server, model = self.server, self.model
        if getattr(self, "namer", None) is None:
            self.namer = Work(self)

            def got(result, error, stopped):
                title, target = self.naming
                title = (title or "").strip().strip("«»\"'.*#").splitlines()[0:1]
                title = title[0][:48].strip() if title else ""
                if title and not error and not stopped and not target.get("custom"):
                    target["title"] = title
                    self.save_chats()
                    self.show_history()

            self.namer.finished.connect(lambda result, error, stopped: got(result, error, stopped))

        def job(progress, cancelled):
            rule = ("Назови этот разговор тремя-пятью словами на языке собеседника, без кавычек "
                    "и точки. Верни только название.")
            said = server.chat([{"role": "system", "content": rule},
                                {"role": "user", "content": first}],
                               False, lambda *_: None, cancelled, temperature=.2)[0]
            self.naming = (said, chat)
            return said

        self.naming = ("", chat)
        self.namer.start(job)

    def pin_chat(self, chat):
        chat["pin"] = not chat.get("pin")
        self.save_chats()
        self.show_history()

    def clean(self, layout):
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()

    def show_history(self):
        self.drawer.fill(self.chats, self.chat)

    def show_chat(self):
        self.reader.stop()
        if self.editing and self.editing[0] != self.chat["id"]:
            self.cancel_edit()
        self.clean(self.feed)
        self.older = self.older + 1 if hasattr(self, "older") else 1   # новый показ отменяет старую подгрузку
        everything = self.chat["messages"]
        recent = len(everything) - self.RECENT if len(everything) > self.RECENT + 6 else 0
        for message in everything[recent:]:
            self.place(self.make_message(message))
        if recent:   # старые реплики достраиваем сверху порциями: длинная переписка открывается сразу
            QTimer.singleShot(0, lambda: self.fill_older(self.older, everything[:recent], 0))
        self.feed.setAlignment(Qt.AlignTop if self.chat["messages"] else Qt.Alignment())
        if not self.chat["messages"]:
            self.feed.addWidget(self.hello())
        self.status_line.setText("")
        self.stick = True
        self.show_history()
        self.sync()

    RECENT, BATCH = 24, 6

    def make_message(self, message):
        return Message(message["role"], message.get("shown", message["content"]),
                       message.get("thought", ""), message.get("files", ""),
                       message.get("media"), self)

    def fill_older(self, token, old, done):
        """Порция старых реплик над уже показанными: от новых к старым."""
        if token != self.older:
            return
        end = len(old) - done
        start = max(0, end - self.BATCH)
        for at, message in enumerate(old[start:end]):
            self.place(self.make_message(message), at)
        if start > 0:
            QTimer.singleShot(0, lambda: self.fill_older(token, old, done + end - start))

    def place(self, message, at=-1):
        """Свои реплики справа, ответы слева. at — куда вставить (по умолчанию в конец)."""
        message.equip(self)
        if message.role == "user":
            message.setMaximumWidth(430)
            message.setMinimumWidth(min(430, max(150, len(message.content) * 8 + 40)))
            self.feed.insertWidget(at, message, 0, Qt.AlignRight)
        elif message.made:
            self.feed.insertWidget(at, message, 0, Qt.AlignLeft)
        else:
            self.feed.insertWidget(at, message)
        return message

    def warm_up(self):
        """Человек печатает вопрос: модель грузим сразу, чтобы потом не ждать."""
        text = self.input.toPlainText().strip()
        if (not text or not self.isVisible() or not self.model or self.reply.running
                or self.work.running or self.mode not in ("auto", "text", "image", "video", "music")
                or intent(text, self.mode)[0] not in ("text", *promptfix.KINDS)
                or skills.understand(text, self.paths + self.loose)):
            return
        path = self.models.path(self.model)
        if path:
            self.server.warm(path)
            self.idle.start(IDLE * 1000)

    def scrolled(self, value):
        self.stick = value >= self.scroll.verticalScrollBar().maximum() - 24

    def follow(self, _low, high):
        if self.stick:
            self.scroll.verticalScrollBar().setValue(high)

    # --- заготовки «/», вставка, правка своих сообщений --------------------------------
    def slash_show(self):
        self.slash.show_for(self.input.toPlainText())
        if not self.slash.isHidden():
            at = self.dock.mapTo(self.stack, self.dock.rect().topLeft())
            self.slash.setFixedWidth(min(520, self.dock.width()))
            self.slash.move(at.x(), max(0, at.y() - self.slash.height() - 8))
            self.slash.raise_()

    def slash_chosen(self, name, text):
        if name in (slash.ADD, slash.DROP):
            self.input.clear()
            return self.slash_add() if name == slash.ADD else self.slash_drop()
        self.type_in(text)

    def slash_add(self):
        name, ok = QInputDialog.getText(self.window(), "Своя заготовка", "Имя без «/»:")
        if not ok or not name.strip():
            return
        text, ok = QInputDialog.getMultiLineText(self.window(), "Своя заготовка",
                                                 "Что подставлять в поле:")
        if ok:
            try:
                self.box.say("Готово: набери /" + slash.save(name, text))
            except (OSError, ValueError) as error:
                self.box.say(f"Не сохранил: {error}")

    def slash_drop(self):
        names = [name for name, _ in slash.mine()]
        name, ok = QInputDialog.getItem(self.window(), "Убрать заготовку", "Какую:", names, 0,
                                        False)
        if ok and name:
            slash.remove(name)

    def type_in(self, text):
        self.input.setPlainText(text)
        cursor = self.input.textCursor()
        cursor.movePosition(QTextCursor.End)
        self.input.setTextCursor(cursor)
        self.input.setFocus()

    def pasted(self, mime):
        """Ctrl+V: файлы и картинка из буфера становятся вложением. True — забрали."""
        paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        paths = [p for p in paths if os.path.isfile(p)]
        if not paths and mime.hasImage() and not mime.hasText():
            image = QImage(mime.imageData())
            if image.isNull():
                return False
            try:
                folder = os.path.join(self.out_folder(), "Вставленное")
                os.makedirs(folder, exist_ok=True)
            except OSError:
                self.box.say("Не получилось сохранить картинку из буфера")
                return True
            path = os.path.join(folder, f"вставка-{time.strftime('%Y%m%d-%H%M%S')}-"
                                        f"{uuid.uuid4().hex[:4]}.png")
            if not image.save(path, "PNG"):
                self.box.say("Не получилось сохранить картинку из буфера")
                return True
            paths = [path]
            self.status_line.setText("Картинку модель не видит, но инструменты с ней работают.")
        if not paths:
            return False
        self.add(paths)
        return True

    def own_index(self, widget):
        """Номер сообщения в разговоре по его пузырю."""
        shown = (self.feed.itemAt(i).widget() for i in range(self.feed.count()))
        mine = [w for w in shown if isinstance(w, Message) and w.role == "user"]
        said = [i for i, m in enumerate(self.chat["messages"]) if m["role"] == "user"]
        if widget not in mine or len(mine) != len(said):
            return None
        return said[mine.index(widget)]

    def edit(self, widget):
        """Вернуть своё сообщение в поле. Разговор режется только при отправке."""
        if self.reply.running:
            self.box.say("Дождись ответа или нажми «Стоп»")
            return False
        at = self.own_index(widget)
        if at is None or self.chat["messages"][at].get("meet"):
            self.box.say("Это сообщение изменить нельзя")
            return False
        message = self.chat["messages"][at]
        paths = message.get("paths", [])
        if not all(map(os.path.isfile, paths)):
            self.box.say("Файл из этого сообщения удалён или перемещён")
            return False
        self.detach()
        if paths:
            self.add(paths)
        self.editing = (self.chat["id"], at)
        self.type_in(message.get("shown", message["content"]))
        self.status_line.setText("Правишь сообщение: оно и всё после него заменятся. "
                                 "Esc — отменить.")
        return True

    def ask_again(self, widget):
        if self.edit(widget):
            self.send()

    def cancel_edit(self):
        self.editing = None
        self.input.clear()
        self.detach()
        self.status_line.setText("")

    def rewind(self, question):
        """Отправка исправленного: убрать старое сообщение и всё после него."""
        editing, self.editing = self.editing, None
        if not editing or editing[0] != self.chat["id"] or not (question or self.attached):
            return
        del self.chat["messages"][editing[1]:]
        recap.forget(self.chat, editing[1])
        self.show_chat()

    def eventFilter(self, watched, event):
        if watched is self.input and event.type() == QEvent.KeyPress \
                and not event.modifiers() & Qt.ShiftModifier and self.slash.key(event.key()):
            return True
        if watched is self.input and event.type() == QEvent.KeyPress \
                and event.key() in (Qt.Key_Return, Qt.Key_Enter) \
                and not event.modifiers() & Qt.ShiftModifier:
            if self.ears.listening:
                self.listen()
            elif not self.reply.running:
                self.send()
            return True
        return super().eventFilter(watched, event)

    # --- диктовка ---------------------------------------------------------------------
    def listen(self):
        """Кнопка микрофона: начать, а повторно — закончить (или прервать скачивание модели)."""
        if self.ears.listening:
            self.status_line.setText("Дочитываю…")
            return self.ears.stop()
        if self.fetching.running:
            return
        if self.ears.busy:
            return
        if not self.models.path(hear.KEY):
            return self.ask_speech()
        ears.allowed(self, self.start_listening)

    def ask_speech(self):
        """Окно «скачать модель речи»: карточка по центру; ход виден и на кольце микрофона."""
        old = getattr(self, "speech_ask", None)
        if old is not None and isValid(old):
            old.show()
            return old.raise_()
        ask = speechask.SpeechAsk(self)
        self.speech_ask = ask

        def accept():
            ask.start()
            self.mic_btn.progress(0)
            self.mic_btn.setEnabled(False)
            self.fetching.start(
                lambda progress, cancelled: self.models.download(hear.KEY, progress, cancelled))

        ask.accepted.connect(accept)
        ask.cancelled.connect(self.fetching.cancel)

    def ask_voice(self, then=None, kazakh=False, only=None):
        """Окно выбора и скачивания голоса; когда голос скачан, then() продолжает дело."""
        from . import voiceask
        old = getattr(self, "voice_ask", None)
        if old is not None and isValid(old):
            old.show()
            return old.raise_()
        ask = voiceask.VoiceAsk(self, kazakh, only)
        self.voice_ask = ask
        if getattr(self, "voice_fetch", None) is None:
            self.voice_fetch = Work(self)
        fetch = self.voice_fetch
        for signal in (fetch.progress, fetch.finished):
            try:
                signal.disconnect()
            except RuntimeError:
                pass
        fetch.progress.connect(lambda share, _caption: ask.progress(share) if isValid(ask) else None)

        def done(_result, error, stopped):
            if not isValid(ask):
                return
            if error or stopped:
                ask.reset()
                return self.status_line.setText("" if stopped else error)
            ask.close_up()
            if then:
                then()

        fetch.finished.connect(done)
        ask.chosen.connect(lambda key: fetch.start(
            lambda progress, cancelled: self.models.download(key, progress, cancelled)))
        ask.cancelled.connect(fetch.cancel)

    def start_listening(self, granted):
        self.reader.stop()
        if not granted:
            return self.status_line.setText("Нет доступа к микрофону: разреши его в настройках.")
        self.panel.hide()
        self.forget_ears.stop()
        self.dict_before = self.input.toPlainText().rstrip()
        self.status_line.setText("Говори. Нажми микрофон или Enter, чтобы закончить; Esc — отмена")
        self.hearing(True)
        self.sky.begin("Говори…")
        self.ears.start(os.path.dirname(self.models.path(hear.KEY)))

    def hearing(self, on):
        self.mic_btn.set(on=on)
        self.scroll.widget().setVisible(not on)  # место разговора занимает «Созвездие»
        self.persona.refresh()
        self.input.setReadOnly(on)   # слова пишутся в поле сами, руками в это время не правим
        if on:
            self.sky.setGeometry(self.stack.rect())

    def dictation_words(self, firm, draft):
        """Живые слова диктовки появляются в основном поле ввода, без второго поля."""
        if not self.ears.listening:
            return
        spoken = " ".join([*firm, *draft]).strip()
        self.put_input(f"{self.dict_before} {spoken}".strip())

    def put_input(self, text):
        """Подменить текст поля без побочных ответов (подсказки команд, прогрев модели)."""
        self.input.blockSignals(True)
        self.input.setPlainText(text)
        self.input.blockSignals(False)
        cursor = self.input.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        self.input.setTextCursor(cursor)
        self.grow_input()

    def heard(self, text, error):
        self.ears.close_microphone()
        self.hearing(False)
        self.put_input(self.dict_before)   # живые слова уходят; настоящий текст ляжет ниже
        self.sky.end()
        self.status_line.setText(error or ("" if text else "Ничего не расслышал, попробуй ещё раз"))
        meeting = self.persona.meeting
        if text and meeting and meeting.way == "voice" \
                and self.persona.meeting_chat == self.chat["id"]:
            self.forget_ears.start()
            return self.persona.answer(text)  # голосовое уходит сразу
        if text:
            self.use_idea(self.mode, f"{self.dict_before} {text}".strip())
            self.input.setFocus()
        self.forget_ears.start()

    def stop_hearing(self):
        self.ears.cancel()
        self.hearing(False)
        self.put_input(self.dict_before)
        self.sky.end()
        self.status_line.setText("")
        self.forget_ears.start()

    def fetch_progress(self, share, caption):
        self.mic_btn.progress(share)   # кольцо по контуру микрофона, пока он недоступен
        ask = getattr(self, "speech_ask", None)
        if ask is not None and isValid(ask):
            ask.progress(share)
        self.mic_btn.setEnabled(False)
        self.status_line.setText(f"{caption} · {share:.0%}")

    def fetched(self, _result, error, stopped):
        self.mic_btn.progress(None)
        self.mic_btn.setEnabled(True)
        ask = getattr(self, "speech_ask", None)
        if ask is not None and isValid(ask):
            ask.finish(error)
        self.status_line.setText("" if stopped else error or "Готово: нажми микрофон и говори.")

    def showEvent(self, event):
        if getattr(self, "ears", None) is not None and self.models.path(hear.KEY):
            self.forget_ears.stop()
            folder = os.path.dirname(self.models.path(hear.KEY))
            # после того как переключатель доехал: загрузка модели речи не должна мешать ему
            QTimer.singleShot(1500, self, lambda: self.isVisible() and self.ears.warm(folder))
        if not getattr(self, "viewer_ready", False):   # окно фото собираем заранее, не показывая
            self.viewer_ready = True
            QTimer.singleShot(2500, self, lambda: viewers.prepare(self.window(), "photo"))
        if getattr(self, "typer", None) is None:
            self.typer = TypeThrough(self)
        QApplication.instance().installEventFilter(self.typer)
        call = getattr(self, "call", None)
        if call is not None and getattr(call, "mini", None) is not None and call.mini.isVisible():
            call.mini.leave()
        super().showEvent(event)

    def hideEvent(self, event):
        if getattr(self, "typer", None) is not None:
            QApplication.instance().removeEventFilter(self.typer)
        if hasattr(self, "reader"):  # прячут и во время сборки страницы
            self.reader.stop()
            self.slash.hide()
        ears_ = getattr(self, "ears", None)  # прячется ещё до сборки
        call = getattr(self, "call", None)
        if not event.spontaneous() and call is not None and call.clock.isActive():
            call.mini.appear()  # созвон идёт дальше: Рой уменьшается и улетает в шапку
        if not event.spontaneous() and ears_ and ears_.listening:
            self.stop_hearing()
        super().hideEvent(event)

    def press_send(self):
        if self.ears.listening:
            return self.listen()
        if self.reply.running:
            self.reply.cancel()
        elif self.can_call():
            self.open_call()
        else:
            self.send()

    def send(self):
        question = self.input.toPlainText().strip()
        files = self.paths + self.loose
        self.reader.stop()
        self.persona.noting.cancel()  # новое сообщение важнее разбора старого
        if question and not files and CATALOG.search(question):   # «открой каталог моделей»
            self.input.clear()
            return self.open_models(self.mode_kind())
        self.rewind(question)
        if question.lower().startswith("/3d"):
            return self.make_shape(question[3:].strip())
        if question and self.mode in ("shape", "auto", "text") and self.edit_shape(question):
            return
        if self.mode == "shape" and question:
            return self.make_shape(question)
        if not files and self.persona.take(question):
            return
        if self.mode in ("auto", "text") and self.wants_words(question, files):
            return
        if not question and not self.attached:
            if self.loose:
                self.status_line.setText("Напиши, что сделать с файлом: «убери голос», "
                                         "«сожми», «конвертируй в mp3»…")
            return
        if question and files and self.mode in ("auto", "text") and self.wants_ocr(question, files):
            return
        self.panel.hide()
        document = docs.wanted(question, bool(files)) \
            if question and self.mode in ("auto", "text") else None
        if document and document[1]:
            if self.last_answer():
                return self.save_answer(question, document[0])
            if self.earlier_files():  # «переведи в pdf» после файла — это конвертация
                document = None
        link = web.wanted(question) if not files and not document \
            and self.mode in ("auto", "text") else ""
        fresh = web.live_wanted(question) if not link and not files and not document \
            and self.mode in ("auto", "text") else ""
        if (link or fresh) and not self.web_on:
            return self.web_refused()
        if link and web.is_video(link):
            self.status_line.setText("Видео по ссылке не пересказываю: скачай его и попроси "
                                     "«расшифруй кратко».")
            return
        if question and not files and not document and not link and not fresh \
                and self.mode in ("auto", "text") \
                and self.role in HANDS and planner.wants(question):
            return self.plan_here(question)
        if question and not document and not link and not fresh and self.mode in ("auto", "text") \
                and self.role in HANDS:
            # со ссылкой в сообщении прошлые файлы ни при чём: иначе после первой же
            # загрузки или QR следующая ссылка переставала пониматься
            known = files or ([] if skills.URL.search(question) else self.earlier_files())
            steps = skills.understand(question, known)
            wish = self.wants_notes(question, files, known, steps)
            if wish:
                return self.notes_here(question, *wish)
            if steps:
                return self.run_steps(question, steps)
        if not files and not document and not link and not fresh:
            kind, wanted = intent(question, self.mode)
            if kind != "text":
                return self.create(kind, wanted, question)
        path = self.models.path(self.model) if self.model else None
        if not path:
            self.status_line.setText("Сначала скачай модель для текста.")
            return self.open_models("text")
        if not files and not document and self.role in HANDS and question not in self.hinted \
                and re.search(modelhint.CODE, question, re.I) \
                and not any(m.get("media", {}).get("ask") == "model" for m in self.chat["messages"]):
            advice = modelhint.code(self.model, lambda key: bool(self.models.path(key)), self.ram)
            if advice:
                return self.suggest(advice, question)
        names = [name for name, _ in self.attached] + [os.path.basename(p) for p in self.loose]
        files = "  ".join("📎 " + name for name in names)
        if link:
            files = "🔗 " + link.split("//", 1)[-1].split("/", 1)[0]
        content = question
        if self.attached:
            content = "\n\n".join(f"Файл «{name}»:\n{text}" for name, text in self.attached) \
                + "\n\n" + (question or "Кратко перескажи это.")
        if self.loose:
            content += "\n\n(Приложены файлы: " + ", ".join(map(os.path.basename, self.loose)) + ")"
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = (question or names[0]).splitlines()[0][:60]
        message = {"role": "user", "content": content, "shown": question, "files": files,
                   "paths": self.paths + self.loose}
        if link:
            message["web"] = True
        if fresh:
            message["live"] = True
        tools = None
        # прочитана чужая страница — инструменты модели в этом разговоре не даём
        read_web = link or any(m.get("web") for m in self.chat["messages"])
        if not document and not read_web and self.role in HANDS \
                and (self.loose or skills.URL.search(question) or ACTIONISH.search(question)):
            tools = skills.schemas()
        self.chat["messages"].append(message)
        self.place(Message("user", question, "", files))
        self.input.clear()
        self.attached, self.paths, self.loose = [], [], []
        self.answer = self.place(Message("assistant"))
        self.answer.live()
        self.feed.setAlignment(self.answer, Qt.AlignLeft)
        if not (self.server.alive and self.server.model == path):
            self.answer.wait.say(LOADING)
        self.buffer = ["", ""]
        self.stick = True
        self.idle.stop()
        system = self.system_prompt()
        memo = guides.context(question, lambda key: bool(self.models.path(key)))
        if memo:
            system += "\n\n" + memo
        if self.role in HANDS:
            system += "\n\n" + skills.ABOUT + ("\n" + skills.IN_CHAT if tools else "")
        if document:
            system += docs.instruction(document[0])
        elif self.role in TABLE_ROLES:
            system += "\n\n" + TABLES
        self.document = (document[0], question) if document else None
        chat = self.chat
        think, server, emit = self.think, self.server, self.stream.piece.emit

        def job(progress, cancelled):
            server.await_warm(path, progress, cancelled)
            server.start(path, progress, cancelled)
            if link:
                progress(.9, "Читаю страницу")
                self.online = True
                try:
                    title, page_text = web.read(link)
                finally:
                    self.online = False
                message["content"] = web.message(link, title, page_text,
                                                 question.replace(link, "").strip() or "Перескажи.")
                if cancelled():
                    raise Cancelled()
            if fresh:
                progress(.9, "Смотрю в интернете")
                self.online = True
                try:
                    source, data = web.live(question)
                finally:
                    self.online = False
                message["content"] = web.live_message(source, data, question)
                if cancelled():
                    raise Cancelled()
            upto = recap.cut(chat)
            if upto:
                progress(.9, "Сжимаю начало разговора в конспект")
                recap.keep(chat, upto, server.chat(recap.request(chat, upto), False,
                                                   lambda *_: None, cancelled, temperature=.2)[0])
                if cancelled():
                    raise Cancelled()
            progress(1.0, "Читаю вопрос")
            note = recap.note(chat)
            history = [{"role": "system", "content": system + ("\n\n" + note if note else "")}] \
                + spoken(chat["messages"][recap.start(chat):])
            if tools:
                result = server.chat(history, think, emit, cancelled, tools=tools)
            else:
                result = server.chat(history, think, emit, cancelled)
            if cancelled():
                raise Cancelled()
            return (*result, list(getattr(server, "calls", ())) if tools else [])

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.flush.setInterval(90)
        self.flush.start()
        self.status_line.setText("")
        self.sync()

    # --- текст с картинки ------------------------------------------------------------
    OCR_ASK = re.compile(r"текст|распозна|\bocr\b|оцр|транскриб|перепиш|списа|прочита|"
                         r"что написано|вытащи|скопируй|text|transcri|extract", re.I)
    PICTURE = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")

    def wants_ocr(self, question, files):
        images = [p for p in files if p.lower().endswith(self.PICTURE) and os.path.isfile(p)]
        if not images or not self.OCR_ASK.search(question):
            return False
        key = self.ocr if self.models.path(self.ocr or "") else next(
            (m["key"] for m in media.OCR if self.models.path(m["key"])), "")
        if not key:
            self.status_line.setText("Скачай модель распознавания текста: список моделей, блок справа.")
            self.open_models("text")
            return True
        if self.reply.running:
            self.box.say("Дождись ответа или нажми «Стоп»")
            return True
        self.read_image(question, images[0], key)
        return True

    def read_image(self, question, image, key):
        import base64
        model = media.find(key)
        path = self.models.path(key)
        eyes = media.mmproj_of(path)
        name = os.path.basename(image)
        self.panel.hide()
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = question.splitlines()[0][:60]
        self.chat["messages"].append({"role": "user", "content": question, "shown": question,
                                      "files": "📎 " + name, "paths": [image]})
        self.place(Message("user", question, "", "📎 " + name))
        self.input.clear()
        self.attached, self.paths, self.loose = [], [], []
        self.answer = self.place(Message("assistant"))
        self.answer.live()
        self.feed.setAlignment(self.answer, Qt.AlignLeft)
        self.answer.wait.say(LOADING)
        self.buffer = ["", ""]
        self.stick = True
        self.idle.stop()
        server, emit = self.server, self.stream.piece.emit

        def job(progress, cancelled):
            server.cool()
            server.start(path, progress, cancelled, mmproj=eyes)
            progress(1.0, "Читаю картинку")
            with open(image, "rb") as handle:
                data = base64.b64encode(handle.read()).decode()
            mime = "image/jpeg" if image.lower().endswith((".jpg", ".jpeg")) else \
                "image/" + image.rsplit(".", 1)[-1].lower()
            ask = model["prompt"] or "Transcribe all text in this image exactly as written."
            messages = [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}},
                {"type": "text", "text": ask}]}]
            result = server.chat(messages, False, emit, cancelled, temperature=0)
            if cancelled():
                raise Cancelled()
            return (*result, [])

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.flush.setInterval(90)
        self.flush.start()
        self.status_line.setText("")
        self.sync()

    # --- документы из разговора -------------------------------------------------------
    def last_answer(self):
        """Прошлый ответ словами. Пусто, если последним делом был файл или плашка."""
        for message in reversed(self.chat["messages"]):
            if message["role"] == "assistant":
                made = message.get("media")
                if not made:
                    return message["content"]
                if made.get("title") not in docs.TITLES.values():  # свой документ пропускаем
                    return ""
        return ""

    def save_answer(self, question, fmt):
        """«Сохрани это в Word»: берём прошлый ответ, модель не нужна."""
        text = self.last_answer()
        self.chat["messages"].append({"role": "user", "content": question, "shown": question})
        self.place(Message("user", question))
        self.input.clear()
        self.make_document(text, fmt, question)
        self.save_chats()
        self.show_history()
        self.sync()

    def make_document(self, text, fmt, question):
        made = {"kind": "tool", "title": docs.TITLES[fmt], "state": "done", "files": [], "notes": []}
        try:
            made["files"] = [docs.write(text, fmt, str(self.out_folder()), question)]
            note = "(сделал файл " + os.path.basename(made["files"][0]) + ")"
            stats.track("tool.llm")
        except (OSError, ValueError) as error:
            made.update(state="fail", error=f"Файл не получился: {error}")
            note = "(файл не получился)"
        self.chat["messages"].append({"role": "assistant", "media": made, "content": note})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True

    # --- инструменты LOVI из разговора -------------------------------------------------
    def earlier_files(self):
        """Последнее, с чем работали в этом разговоре: «а теперь сожми его»."""
        for message in reversed(self.chat["messages"]):
            made = message.get("media") or {}
            found = made.get("files") or ([made["path"]] if made.get("path") else []) \
                or message.get("paths", [])
            found = [p for p in found if os.path.isfile(p)]
            if found:
                return found
        return []

    def run_steps(self, question, steps, asked=True, using=None):
        """steps: [(действие, настройки)]. asked=False: вопрос уже в разговоре (позвала модель)."""
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        if asked:
            attached = self.paths + self.loose
        else:
            attached = self.chat["messages"][-1].get("paths", [])
        if using is not None:  # файлы, для которых спрашивала плашка
            attached = using
        earlier = self.earlier_files()
        if asked:
            if not self.chat["messages"]:
                self.clean(self.feed)
                self.feed.setAlignment(Qt.AlignTop)
                self.chat["title"] = question.splitlines()[0][:60]
            names = "  ".join("📎 " + os.path.basename(p) for p in attached)
            self.chat["messages"].append({"role": "user", "content": question, "shown": question,
                                          "files": names, "paths": attached})
            self.place(Message("user", question, "", names))
            self.input.clear()
            self.attached, self.paths, self.loose = [], [], []
        # ссылку берём только из слов человека: из приложенного документа её не подсунуть
        said = " ".join(m.get("shown", "") for m in self.chat["messages"] if m["role"] == "user")
        steps = [(key, args) for key, args in steps if key in skills.SKILLS or key == "open_tool"]
        steps = [(key, args) for key, args in steps
                 if key != "download" or str(args.get("url", "")) in said]
        if not self.web_on and any(key in ("download", "find_skill") for key, _ in steps):
            return self.web_refused()
        phone = [key == "to_phone" or (key == "open_tool" and args.get("tool") == "phone")
                 for key, args in steps]
        steps = [step for step, mine in zip(steps, phone) if not mine]
        if any(phone) and not steps:
            return self.bridge_here(attached or earlier)
        if len(steps) == 1 and steps[0][0] == "erase_object" and not steps[0][1].get("mask"):
            photos = skills.inputs("erase_object", (attached, earlier))
            if photos:
                return self.erase_here(photos[0], str(steps[0][1].get("what") or ""))
        if len(steps) == 1 and steps[0][0] == "analyze_audio" \
                and not steps[0][1].get("chosen"):
            sound = self.notes_files(skills.inputs("analyze_audio", (attached, earlier)))
            if sound:
                said = next((m.get("shown", "") for m in reversed(self.chat["messages"])
                             if m["role"] == "user"), "")
                pick = notesjob.asked(said) or notesjob.asked("разбор трека")
                if pick["task"] in ("info", "chords"):   # «анализ песни» — сразу анализ, без вопросов
                    return self.notes_run(pick, sound[0])
                return self.add_note_step("task", pick, sound[0])
        ask = self.wants_choice(steps)
        if ask:
            return self.offer(ask, steps[0][1])
        found = self.wants_form(steps, (attached, earlier))
        if found:
            return self.offer("form", steps[0][1], form=found[0], tool=steps[0][0], files=found[1],
                              phone=any(phone))
        if len(steps) == 1 and steps[0][0] == "fill_photo":
            photos = skills.inputs("fill_photo", (attached, earlier))
            if photos:
                return self.fill_here(photos[0], steps[0][1])
        if len(steps) == 1 and steps[0][0] == "record_screen":
            return self.record_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] == "metronome":
            return self.metro_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] == "tuner":
            return self.tuner_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] == "find_skill":
            return self.skills_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] == "metro_song":
            songs = skills.inputs("metro_song", (attached, earlier))
            if songs:
                return self.metro_song_here(songs[0])
        opening = [args for key, args in steps if key == "open_tool"]
        steps = [(key, args) for key, args in steps if key != "open_tool"]
        title = skills.SKILLS[steps[0][0]].title if steps else "Открываю"
        made = {"kind": "tool", "title": title, "state": "run", "files": [], "notes": []}
        problem = "" if steps or opening else "Не понял, каким инструментом это сделать."
        for key, _ in steps[:1]:
            if skills.SKILLS[key].need_files and not skills.inputs(key, (attached, earlier)):
                problem = "Пришли подходящий файл: перетащи его сюда или нажми «+»."
        self.answer = self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        if problem:
            return self.task_end(made, "fail", error=problem)
        if not steps:
            args = opening[0]
            name = skills.PLACES.get(args.get("tool"), "")
            if not name:
                return self.task_end(made, "fail", error="Не понял, какой инструмент открыть.")
            made["title"] = f"Открыл: {name}"
            self.task_end(made, "done")
            return self.open_place(args, attached or earlier)
        context = {"folder": self.out_folder(), "settings": dict(self.box.host.settings),
                   "notes": made["notes"]}
        self.task = {"made": made, "began": time.monotonic(), "phone": any(phone),
                     "web": any(key == "download" for key, _ in steps)}
        self.idle.stop()

        def job(progress, cancelled):
            outputs = []
            for number, (key, args) in enumerate(steps):
                skill = skills.SKILLS[key]
                made["title"] = skill.title
                files = skills.inputs(key, (outputs, attached, earlier)) \
                    if skill.need_files or key == "pack" else []
                if skill.need_files and not files:
                    raise Failed("для следующего шага нет подходящего файла")

                def say(share, caption="", number=number):
                    progress((number + share) / len(steps), caption)

                say(0.0)
                result = skill.run(files, args, say, cancelled, context)
                outputs = result + [p for p in outputs if p not in files]
                made["files"] = outputs
                if context.get("pairs"):   # улучшенное фото: потом покажем «до / после»
                    made["compare"] = list(context["pairs"][-1])
                if context.get("disk"):    # карточка «что занимает место»
                    made["disk"] = context["disk"]
                if context.get("tracks"):   # разделённая песня: окно «Послушать»
                    made["listen"] = list(context["tracks"])
                if cancelled():
                    raise Cancelled()
            return outputs

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.sync()

    # --- задача из нескольких этапов ---------------------------------------------------
    def plan_fresh(self, made):
        """Старый разговор: то, что шло или ждало правки, уже не идёт."""
        if made is getattr(self, "plan_live", None):
            return
        if made["state"] in ("think", "edit"):
            made["state"] = "cancel"
        elif made["state"] == "run":
            made.update(state="stop", error="Закрыли до конца")

    def plan_has(self, kind):
        if kind == "voice":
            return bool(aloud.voice_key(self, ""))
        if kind == "image":
            return bool(self.picked.get("image") and self.models.path(self.picked["image"])) \
                and not media.engine_problem()
        return True

    def plan_remember(self, made, said):
        for message in reversed(self.chat["messages"]):
            if message.get("media") is made:
                message["content"] = said
                break

    def plan_here(self, question):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        path = self.models.path(self.model) if self.model else None
        if not path:
            self.status_line.setText("Сначала скачай модель для текста.")
            return self.open_models("text")
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = question.splitlines()[0][:60]
        made = {"kind": "plan", "state": "think", "title": planner.title_of(question),
                "steps": [], "question": question}
        self.plan_live = made
        self.chat["messages"].append({"role": "user", "content": question, "shown": question})
        self.place(Message("user", question))
        self.input.clear()
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": "(составляю план из нескольких этапов)"})
        self.answer = self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.task = {"made": made, "began": time.monotonic(), "phone": False, "plan": "make"}
        self.idle.stop()
        server, system = self.server, planner.SYSTEM

        def job(progress, cancelled):
            server.await_warm(path, progress, cancelled)
            server.start(path, progress, cancelled)
            progress(1.0, "Составляю план")
            text = server.chat([{"role": "system", "content": system},
                                {"role": "user", "content": question}], False,
                               lambda *_: None, cancelled, temperature=.2)[0]
            if cancelled():
                raise Cancelled()
            return planner.parse(text, question)

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.sync()

    def plan_refresh(self, made):
        card = self.plan_cards.get(id(made))
        if card is not None and isValid(card):
            card.refresh()

    def plan_done(self, task, result, error, stopped):
        made = task["made"]
        if task["plan"] == "make":
            if stopped:
                made["state"] = "cancel"
                self.plan_remember(made, "(план отменён)")
            else:  # модель не ответила — берём план по словам, офлайн всё равно работает
                plan = result or planner.quick(made["question"])
                made.update(title=plan["title"], steps=plan["steps"], state="edit")
                names = ", ".join(planner.TITLES[s["kind"]] for s in plan["steps"])
                self.plan_remember(made, f"(составил план: {names}; жду правки и запуска)")
            self.plan_refresh(made)
            self.answer = None
            self.save_chats()
            self.sync()
            return
        seconds = time.monotonic() - made.get("began", time.monotonic())
        made["time"] = f"{seconds / 60:.0f} мин" if seconds >= 90 else f"{max(1, round(seconds))} с"
        made["live"] = ""
        made["text"] = made.get("text", "")[:3000]
        if stopped:
            made.update(state="stop", error="Остановил")
        elif error:
            made.update(state="fail", error=error)
        else:
            made.update(state="done", stage=len(made["steps"]), share=1.0,
                        sum=f"Готово · файлов: {len(made['files'])}")
            stats.track("tool.llm")
        names = ", ".join(os.path.basename(p) for p in made.get("files", []))
        self.plan_remember(made, {"done": f"(выполнил задачу по плану, получились файлы: {names})",
                                  "stop": "(остановлено)"}.get(
            made["state"], f"(задача не получилась: {error})"))
        self.plan_refresh(made)
        self.plan_live = None
        self.save_chats()
        self.show_history()
        self.sync()

    def plan_cancel(self, made):
        made["state"] = "cancel"
        self.plan_remember(made, "(план отменён)")
        self.plan_refresh(made)
        self.save_chats()

    def plan_reopen(self, made):
        if self.reply.running:
            return
        made.update(state="edit", error="")
        self.plan_live = made
        self.plan_refresh(made)

    def plan_stop(self):
        if self.reply.running:
            self.reply.cancel()

    def plan_go(self, made):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        steps = [dict(s) for s in made["steps"]]
        if not steps:
            return
        made.update(state="run", stage=0, share=0.0, began=time.monotonic(), results=[],
                    files=[], text="", live="", error="", sum="")
        self.plan_live = made
        self.task = {"made": made, "began": time.monotonic(), "phone": False, "plan": "run"}
        self.idle.stop()
        self.plan_refresh(made)
        models, server, speed, shape = self.models, self.server, self.speech, self.shape
        text_path, who, image_key = self.models.path(self.model), self.voice_no, self.picked.get("image")
        folder = self.out_folder()
        stamp = time.strftime("%Y%m%d-%H%M%S")
        question = made.get("question", "")
        system = self.system_prompt() + "\n\nПиши только то, что просят, без вступлений, " \
                                       "пояснений и вопросов в конце."
        voice_key = aloud.voice_key(self, "")

        holder = {}
        stopped = lambda: holder["stop"]()

        def progress(state):
            return lambda share, caption="": state.update(share=max(0.0, min(1.0, share)))

        def write(prompt, state):
            server.await_warm(text_path, lambda *_: None, lambda: False)
            server.start(text_path, lambda *_: None, lambda: False)
            state["live"] = ""

            def piece(_, part):
                state["live"] += part
            wish = prompt or question
            if state["text"] and prompt:
                wish = f"{prompt}\n\nЧто уже написано:\n{state['text']}"
            done = server.chat([{"role": "system", "content": system},
                                {"role": "user", "content": wish}], False, piece, stopped)[0]
            done = re.sub(r"<think>.*?</think>", "", done, flags=re.S).strip()
            if not done:
                raise Failed("модель ничего не написала")
            path = os.path.join(folder, f"текст-{stamp}.txt")
            with open(path, "w", encoding="utf-8") as out:
                out.write(done)
            state["files"].append(path)
            return done

        def speak(prompt, state):
            wanted = prompt or state["text"]
            key = aloud.voice_key(self, wanted) or voice_key
            if not key:
                raise Failed("нет модели голоса")
            server.cool()
            path = os.path.join(folder, f"озвучка-{stamp}.wav")
            media.speak_apart(models, key, wanted, speed, path, progress(state), stopped,
                              sid=who)
            return path

        def draw(prompt, state):
            wanted = prompt or state["text"][:300] or question
            if media.forbidden(wanted):
                raise Failed(media.FORBIDDEN)
            if not image_key or not models.path(image_key):
                raise Failed("нет модели картинок")
            server.stop()
            path = os.path.join(folder, f"обложка-{stamp}.png")
            preview = os.path.join(folder, f".обложка-{stamp}-preview.png")
            try:
                media.make_picture(models, image_key, wanted, shape, path, preview,
                                   progress(state), stopped)
            finally:
                if os.path.exists(preview):
                    try:
                        os.remove(preview)
                    except OSError:
                        pass
            return path

        def pack(_, state):
            made_files = [p for p in state["files"] if os.path.isfile(p)]
            if not made_files:
                raise Failed("в архиве пока нечего")
            result = skills.pack(made_files, {"format": "zip"},
                                 lambda share, caption="": state.update(share=share),
                                 stopped, {"folder": folder})
            state["files"].append(result[0])
            return result[0]

        tools = {"text": write, "voice": speak, "image": draw, "pack": pack}

        def job(progress_, cancelled):
            holder["stop"] = cancelled
            return planner.execute(steps, tools, made, cancelled)

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.sync()

    # --- плашка выбора ----------------------------------------------------------------
    def wants_choice(self, steps):
        """Что спросить плашкой: "download", "qr" или "" — настройки уже сказаны словами."""
        if len(steps) != 1:
            return ""
        key, args = steps[0]
        said = next((m.get("shown", "") for m in reversed(self.chat["messages"])
                     if m["role"] == "user"), "").lower()
        if key == "download":
            url = str(args.get("url", ""))
            if loader.playlist_of(url) or loader.channel_of(url):
                return "" if args.get("pick") else "list"
            if args.get("what") == "subs" and not args.get("lang"):
                return "subs"
        if (key == "download" and args.get("what", "video") == "video" and not args.get("height")
                and not args.get("quality")
                and not re.search(r"\b(mp4|mkv|webm|mov)\b|лучш|максимальн", said)):
            return "download"
        if key == "make_qr" and not args.get("style") \
                and not any(args.get(name) for name in qrwords.OPTION) \
                and str(args.get("text") or (args.get("items") or [""])[0]).strip():
            # адрес из поиска вырезаем: слово внутри ссылки — это не просьба о стиле
            words = re.sub(r"https?://\S+", " ", said)
            for pattern, style in ((r"строг", "strict"), (r"фирменн", "brand"),
                                   (r"креатив", "creative")):
                if re.search(pattern, words):
                    args["style"] = style
                    return ""
            return "qr"
        return ""

    def wants_form(self, steps, pools):
        """(описание плашки, файлы), если настройки инструмента не названы."""
        if len(steps) != 1 or steps[0][0] not in skills.SKILLS:
            return None
        key, args = steps[0]
        if args.pop("chosen", False):
            return None
        files = skills.inputs(key, pools) if skills.SKILLS[key].need_files else []
        said = next((m.get("shown", "") for m in reversed(self.chat["messages"])
                     if m["role"] == "user"), "")
        found = forms.form(key, args, files, said)
        return (found, files) if found else None

    def metro_here(self, args):
        """«Включи метроном на 120»: настройки ложатся в общий метроном, звук идёт сразу,
        а в чате появляется плашка с быстрыми настройками."""
        from ..metro import engine as meter, player as sound
        host = self.box.host
        player = sound.restore(host.settings)
        engine = player.engine
        action = args.get("action", "start")
        if action == "stop":
            player.stop()
            self.status_line.setText("Метроном выключен")
            return
        if action in ("faster", "slower"):
            engine.set_bpm(engine.bpm + (10 if action == "faster" else -10))
        if args.get("bpm"):
            engine.set_bpm(float(args["bpm"]))
        for name, low, high in (("play_bars", 1, 16), ("mute_bars", 0, 16), ("climb_step", 1, 20),
                                ("climb_bars", 0, 32), ("climb_to", meter.LOW, meter.HIGH)):
            if args.get(name) is not None:
                setattr(engine, name, int(max(low, min(high, float(args[name])))))
        found = re.fullmatch(r"(\d{1,2})/(2|4|8|16)", str(args.get("signature") or ""))
        if found:
            engine.set_signature(int(found[1]), int(found[2]))
        if args.get("sound") in meter.NAMES:
            engine.sound = args["sound"]
        if str(args.get("sub")) in ("1", "2", "3", "4"):
            engine.sub = int(args["sub"])
        sound.remember(host.settings)
        started = player.start()
        made = {"kind": "metro", "bpm": engine.bpm}
        line = f"{engine.bpm} BPM, {engine.beats}/{engine.unit}, звук «{meter.NAMES[engine.sound]}»"
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": f"(метроном: {line}{'' if started else '; звук не пошёл: ' + player.problem})"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("" if started else player.problem)
        self.save_chats()
        self.show_history()

    def skills_here(self, args):
        """«Найди навык про …»: открываю «Навыки» на вкладке GitHub и сразу ищу."""
        self.status_line.setText("")
        self.persona.show_skills()
        panel = self.persona.skills_panel
        panel.tab, panel.query = "web", args.get("query", "")
        panel.build()
        if panel.query and self.persona.book.active:
            panel.search()

    def tuner_here(self, args):
        """«Настрой гитару»: в чате появляется тюнер и сразу слушает микрофон."""
        from ..tuner import engine as tuned, view as tuning
        host = self.box.host
        tuning.restore(host.settings)
        if args.get("instrument") in tuned.INSTRUMENTS:
            tuning._state["inst"] = args["instrument"]
        try:
            if args.get("a4"):
                tuning._state["a4"] = max(tuned.LOW_A4, min(tuned.HIGH_A4, float(args["a4"])))
        except (TypeError, ValueError):
            pass
        tuning.remember(host.settings)
        name, strings = tuned.INSTRUMENTS[tuning._state["inst"]]
        line = f"{name}, A4 = {tuning._state['a4']:.0f} Гц"
        made = {"kind": "tuner", "fresh": True}
        self.chat["messages"].append({"role": "assistant", "media": {"kind": "tuner"},
                                      "content": f"(тюнер: {line}. Он слушает микрофон: сыграй ноту.)"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("Играй ноту: тюнер слушает микрофон")
        self.save_chats()
        self.show_history()

    def metro_song_here(self, path):
        """Темп песни: слушаем начало файла и ставим метроном в него."""
        from .. import voice
        from ..analysis import dsp, rhythm
        from ..toolbox import Work
        self.status_line.setText("Ловлю темп песни…")
        work = Work(self)

        def job(progress, cancelled):
            audio = voice.read_audio(path)[:, :90 * dsp.RATE]
            low = dsp.halve(audio.mean(axis=0))
            env, _ = dsp.onsets(low)
            return round(float(rhythm.tempo(env, None)[0]))

        def done(bpm, error, stopped):
            work.deleteLater()
            if error or stopped or not bpm:
                return self.status_line.setText("Темп не поймал: " + (error or "попробуй другой файл"))
            self.status_line.setText(f"Темп песни: {bpm} BPM")
            self.metro_here({"bpm": bpm})

        work.finished.connect(done)
        work.start(job)

    def fill_here(self, path, args):
        """«Выдели и залей»: Фоторедактор открывается на этом фото в режиме заливки; если названо,
        что убрать, оно выделяется само, а человеку остаётся нажать на искру."""
        host = self.box.host
        made = {"kind": "tool", "title": "Открываю заливку", "state": "run", "files": [], "notes": []}
        self.answer = self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        host.open_target("photo")
        page = getattr(host.tools, "page", None)
        if page is None or not hasattr(page, "fill"):
            return self.task_end(made, "fail", error="Не получилось открыть «Фоторедактор».")
        if path not in page.paths:
            page.add([path])
        page.show_at(page.paths.index(path))
        if not page.fill.on:
            page.fill.toggle()
        what = str(args.get("what") or "").strip()
        if what:
            page.fill.select_words(what)
            made["notes"].append(f"Ищу на фото: {what}. Проверь выделение и нажми на искру.")
        else:
            made["notes"].append("Выдели область лассо, рамкой или кистью и нажми на искру.")
        return self.task_end(made, "done")

    def record_here(self, args):
        """«Запиши экран»: настройки из плашки ложатся в «Запись экрана», запись стартует сама,
        а готовый файл возвращается сюда карточкой."""
        host = self.box.host
        sound = args.get("sound", "system")
        for key, value in (("record_mode", "area" if args.get("what") == "area" else "screen"),
                           ("record_system", sound in ("system", "both")),
                           ("record_mic", sound in ("mic", "both")),
                           ("record_wait", max(0, min(10, int(float(args.get("wait", 3) or 0)))))):
            host.settings[key] = value
        made = {"kind": "tool", "title": "Записываю экран", "state": "run", "files": [], "notes": []}
        self.answer = self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        host.open_target("record")
        page = getattr(host.tools, "page", None)
        if page is None or not hasattr(page, "begin"):
            return self.task_end(made, "fail", error="Не получилось открыть «Запись экрана».")
        if page.state != "idle":
            return self.task_end(made, "fail", error="Запись уже идёт.")
        page.mode, page.system_sound = host.settings["record_mode"], host.settings["record_system"]
        page.mic_on, page.wait = host.settings["record_mic"], host.settings["record_wait"]
        page.sync()
        if page.mode == "area":   # область выделяют руками: дальше запись ведёт сама страница
            page.set_mode("area")
            made["notes"].append("Выдели область на экране и нажми «Начать запись».")
            return self.task_end(made, "done")
        message = self.answer

        def told(path, error):
            host.open_target("llm")
            self.answer = message
            made["files"] = [path] if path else []
            self.task_end(made, "done" if path else "fail", error=error)

        page.chat_done = told
        page.begin()

    def bridge_here(self, files):
        made = {"kind": "bridge", "files": [p for p in files if os.path.isfile(p)], "fresh": True}
        names = ", ".join(map(os.path.basename, made["files"]))
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": f"(открыт «Мост» с телефоном в чате. {names})"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.show_history()
        self.sync()

    def erase_here(self, path, what=""):
        made = {"kind": "erase", "files": [path], "what": what[:60]}
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": "(жду, пока закрасят лишнее кистью на фото)"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.show_history()
        self.sync()

    # --- расшифровка записи в текст ------------------------------------------------
    def wants_words(self, question, attached):
        """Приложили запись и ждут текст (или просят расшифровать прошлую)."""
        pick = words.wanted(question)
        if not pick or skills.URL.search(question):
            return False
        asked = words.ASKED.search(question) or words.SUBS.search(question) \
            and words.ORDER.search(question)
        if not (attached or question and asked):
            return False
        sound = self.notes_files(attached or self.earlier_files())
        if not sound or not self.role in HANDS:
            return False
        self.words_here(question, pick, sound[0])
        return True

    def words_here(self, question, pick, path):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        absent = words.missing(self.models, pick["language"])
        if absent and QMessageBox.question(
                self.window(), "LOVI AI",
                "Чтобы расшифровать запись, нужно один раз скачать модели распознавания речи: "
                f"{' и '.join(words.SIZES[key] for key in absent)}. Скачать?") != QMessageBox.Yes:
            return
        model = self.models.path(self.model) if self.model else None
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = (question or os.path.basename(path)).splitlines()[0][:60]
        attached = self.paths + self.loose
        names = "  ".join("📎 " + os.path.basename(p) for p in attached)
        self.chat["messages"].append({"role": "user", "content": question or "Расшифруй запись",
                                      "shown": question, "files": names, "paths": attached})
        self.place(Message("user", question, "", names))
        self.input.clear()
        self.attached, self.paths, self.loose = [], [], []
        tool = {"kind": "tool", "state": "run", "files": [], "notes": [], "title": "Расшифровка",
                "scan": True}
        self.answer = self.place(Message("assistant", made=tool, page=self))
        self.stick = True
        self.idle.stop()
        if pick.get("subs"):
            tool["title"] = "Субтитры"
        self.task = {"made": tool, "began": time.monotonic(), "phone": False, "words": path,
                     "pick": pick}
        store, server = self.models, self.server
        out = str(self.out_folder()) if pick.get("mux") else ""

        def job(progress, cancelled):
            for key in absent:
                store.download(key, lambda share, line: progress(share, f"Скачиваю модель · {line}"),
                               cancelled)
            result = words.transcribe(path, store, pick["language"], progress, cancelled)
            short, notes = "", []
            if pick["proof"] or pick["brief"]:
                if not model:
                    notes.append("Корректуру и пересказ делает языковая модель, её пока нет.")
                else:
                    progress(.0, "Бужу модель")
                    server.await_warm(model, progress, cancelled)
                    server.start(model, progress, cancelled)

                    def ask(rule, value):
                        return server.chat([{"role": "system", "content": rule},
                                            {"role": "user", "content": value}],
                                           False, lambda *_: None, cancelled, temperature=.1)[0]

                    if pick["proof"]:
                        result = words.proofread(result, ask, progress, cancelled)
                    if pick["brief"]:
                        short = words.brief(result, ask, progress, cancelled)
            if pick.get("mux"):
                if path.lower().endswith(convert.VIDEO_TYPES):
                    progress(.95, "Вшиваю субтитры в видео")
                    result["video"] = words.mux(path, words.subtitles(result), out)
                else:
                    notes.append("Это звук без картинки: вшивать некуда, сделал только файл.")
            return result, short, notes

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.sync()

    def words_done(self, task, data, error, stopped):
        tool, path = task["made"], task["words"]
        self.status_line.setText("")
        subs = task.get("pick", {}).get("subs")
        if not error and not stopped:
            result, short, notes = data
            text = words.subtitles(result) if subs else words.plain(result)
            try:
                stem = os.path.splitext(os.path.basename(path))[0]
                target = str(convert.free_path(str(self.out_folder()),
                                               stem if subs else f"{stem} — текст",
                                               "srt" if subs else "txt"))
                with open(target, "w", encoding="utf-8-sig") as file:
                    file.write(text)
                tool["files"], tool["notes"] = [target], notes
                if result.get("video"):
                    tool["files"].append(result["video"])
            except OSError as problem:
                error = f"Файл не записался: {problem}"
        seconds = time.monotonic() - task["began"]
        tool["time"] = f"{seconds / 60:.0f} мин" if seconds >= 90 else f"{max(1, round(seconds))} с"
        self.task_end(tool, "stop" if stopped else "fail" if error else "done", error)
        if error or stopped:
            return
        stats.track("tool.llm")
        said = f"**Кратко**\n\n{short}\n\n**Полный текст**\n\n{text}" if short else text
        if subs:
            blocks = text.strip().split("\n\n")
            said = f"Субтитры готовы, реплик: {len(blocks)}. Начало:\n\n" \
                + "\n".join("- " + " ".join(b.split("\n")[2:]) for b in blocks[:4])
        self.chat["messages"].append({"role": "assistant", "content": said})
        self.place(Message("assistant", said))
        if not subs:
            self.place_after(text)
        self.save_chats()
        self.sync()

    # --- ноты и разбор: плашки по шагам ------------------------------------------------
    AFTER = (("Сократить", "retry", "Сократи этот текст вдвое: оставь суть, убери повторы и слова-паразиты."),
             ("Ключевые мысли и задачи", "check", "Выпиши из этого текста ключевые мысли и список задач или договорённостей: кратко, по пунктам."),
             ("Перевести на английский", "text", "Переведи этот текст на английский язык, сохрани абзацы."))

    def place_after(self, text):
        """Под расшифровкой: что сделать с текстом одним нажатием."""
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 2, 0, 6)
        box.setSpacing(8)
        for label, icon, ask in self.AFTER:
            box.addWidget(lens.Capsule(label, lambda a=ask: self.after_pick(row, a), "", icon, 32))
        box.addStretch()
        self.feed.addWidget(row)

    def after_pick(self, row, ask):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        row.hide()
        row.deleteLater()
        self.input.setPlainText(ask)
        self.send()

    def notes_home(self):
        """Те же сохранённые разборы, что у «Анализа звука»."""
        return os.path.join(str(appstore.data_dir()), "analysis")

    def notes_cache(self):
        return os.path.join(self.notes_home(), "chat")

    def notes_files(self, files):
        return [p for p in files if p.lower().endswith(notesjob.MEDIA) and os.path.isfile(p)]

    def wants_notes(self, question, attached, known, steps):
        """(выбор, файлы), если просят ноты или разбор записи. Иначе None."""
        if any(key != "analyze_audio" for key, _ in steps):
            return None
        pick, sound = notesjob.asked(question), self.notes_files(known)
        if not pick or not sound:
            return None
        if not attached and not re.search(
                r"(сдела|напиши|дай|покажи|разбери|проанализируй|определи|сними|собери|выпиши)",
                question, re.I):
            return None  # вопрос о прошлом результате: пусть отвечает модель
        return pick, sound

    def notes_here(self, question, pick, files):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = question.splitlines()[0][:60]
        attached = self.paths + self.loose
        names = "  ".join("📎 " + os.path.basename(p) for p in attached)
        self.chat["messages"].append({"role": "user", "content": question, "shown": question,
                                      "files": names, "paths": attached})
        self.place(Message("user", question, "", names))
        self.input.clear()
        self.attached, self.paths, self.loose = [], [], []
        self.add_note_step("task", pick, files[0])

    def add_note(self, made, content):
        self.chat["messages"].append({"role": "assistant", "media": made, "content": content})
        message = self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.show_history()
        self.sync()
        return message

    def add_note_step(self, step, pick, path):
        made = {"kind": "notes", "step": step, "pick": dict(pick), "src": path, "files": [path],
                "chosen": ""}
        return self.add_note(made, "(жду выбора в плашке про ноты и разбор)")

    def hear_start(self, path):
        """Прослушать начало в фоне: рояль это или нет. Подсказка, а не приговор."""
        work = Work(self)
        chat = self.chat

        def done(piano, error, stopped):
            work.deleteLater()
            if error or stopped:
                piano = False
            for message in chat["messages"]:
                made = message.get("media") or {}
                if made.get("kind") == "notes" and made.get("src") == path \
                        and made.get("step") != "result" and made["pick"].get("piano") is None:
                    made["pick"]["piano"] = bool(piano)
                    if made["step"] != "full":  # там нейросеть уже выбрана человеком
                        made["pick"]["net"] = "piano" if piano else "fast"
            self.save_chats()
            if chat is not self.chat:
                return
            for index in range(self.feed.count()):
                card = getattr(self.feed.itemAt(index).widget(), "card", None)
                if isinstance(card, notescard.StepCard) and card.made.get("src") == path:
                    card.say()

        work.finished.connect(done)
        work.start(lambda progress, cancelled: notesjob.listen_start(path))

    def listen_notes(self, message, made):
        card = message.card
        if made["step"] == "result":
            card.followed.connect(lambda key: self.notes_follow(made, key))
            card.opened.connect(lambda what: self.notes_open(made, what))
            return
        card.chosen.connect(lambda args: self.notes_picked(message, made, args["key"]))
        if made["step"] == "task" and made["pick"].get("piano") is None \
                and os.path.isfile(made["src"]):
            self.hear_start(made["src"])

    def notes_picked(self, message, made, key):
        """Выбрали: плашка уходит, на её место встаёт следующая (как у загрузки)."""
        if self.reply.running:
            message.card.unlock()
            return self.box.say("Дождись ответа или нажми «Стоп»")
        self.drop(message, made)
        step, pick = made["step"], dict(made["pick"])
        if step == "level":
            pick["level"] = int(key)
        elif step == "full":
            pick["full"] = key == "full"
        else:
            pick[step] = key
        if step == "task" and key == "minus":
            return self.notes_minus(made["src"])
        after = notesjob.next_step(step, pick)
        if after:
            return self.add_note_step(after, pick, made["src"])
        self.notes_run(pick, made["src"])

    def notes_minus(self, path):
        self.run_steps("", [("remove_voice", {"chosen": True})], asked=False, using=[path])

    def notes_follow(self, made, key):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        pick, path = dict(made["pick"]), made["src"]
        said = dict(notescard.follow_ups(pick)).get(key, "")
        self.chat["messages"].append({"role": "user", "content": said, "shown": said})
        self.place(Message("user", said))
        if key == "minus":
            return self.notes_minus(path)
        if key == "write":
            pick["task"] = "notes"
            return self.add_note_step("level", pick, path)
        if key == "simpler":
            pick["level"] = 1
        elif key == "down":
            pick["shift"] -= 2
        elif key == "chords":
            pick["task"] = "chords"
        elif key == "relisten":
            pick["net"] = "fast" if pick["net"] == "piano" else "piano"
        self.notes_run(pick, path)

    def notes_open(self, made, what):
        if what == "analysis":
            return self.open_place({"tool": "analysis"}, [made["src"]])
        if os.path.isfile(what):
            QDesktopServices.openUrl(QUrl.fromLocalFile(what))

    def notes_run(self, pick, path):
        """Долгая часть идёт обычной плашкой работы, потом на её месте карточка результата."""
        tool = {"kind": "tool", "state": "run", "files": [], "notes": [],
                "title": {"notes": "Пишу ноты", "midi": "Собираю MIDI",
                          "chords": "Слушаю аккорды"}.get(pick["task"], "Разбираю трек")}
        self.answer = self.place(Message("assistant", made=tool, page=self))
        self.stick = True
        self.status_line.setText(notesjob.ready(pick))
        if not os.path.isfile(path):
            return self.task_end(tool, "fail", error="Файл переместили или удалили.")
        if notesjob.needs_ears(pick) and pick["net"] == "piano" and self.server.alive:
            self.server.stop()  # нейросети рояля нужна память
        self.task = {"made": tool, "began": time.monotonic(), "phone": False,
                     "notes": (dict(pick), path)}
        self.idle.stop()
        home, cache = self.notes_home(), self.notes_cache()
        title, artist = scoreview.split_name(path)

        def job(progress, cancelled):
            data = notesjob.work(path, home, pick, progress, cancelled)
            score = data["score"]
            if score is not None:
                data["midi"] = notesjob.midi(score)
                if pick["task"] != "midi":
                    progress(.93, "Раскладываю ноты по листам")
                    level = dict(notesjob.LEVELS)[pick["level"]]
                    data["options"] = engrave.Options(
                        title=title, subtitle=" · ".join(x for x in (artist, level) if x))
                    data["pages"] = engrave.layout(musicxml.write(score), data["options"])
                    data["wav"] = notesjob.sound(
                        score, cache, lambda v: progress(.94 + .05 * v, "Настраиваю рояль"),
                        cancelled)
            return data

        self.reply.start(job)
        self.save_chats()
        self.show_history()
        self.sync()

    def notes_files_out(self, pick, path, data):
        """Сложить PDF, MIDI и тексты в «LOVI AI», первый лист — картинкой для карточки."""
        folder, cache = str(self.out_folder()), self.notes_cache()
        stem, name = os.path.splitext(os.path.basename(path))[0], os.path.basename(path)
        task, result, out = pick["task"], data["result"], {}
        if pick["shift"]:
            stem += f" ({pick['shift']:+d})"

        def write(key, label, ext, content):
            target = convert.free_path(folder, f"{stem} — {label}", ext)
            with open(target, "wb") as file:
                file.write(content if isinstance(content, bytes) else content.encode("utf-8"))
            out[key] = str(target)

        if data.get("pages"):
            pages, options = data["pages"], data["options"]
            target = str(convert.free_path(folder, f"{stem} — ноты", "pdf"))
            engrave.pdf(target, [(pages, options)])
            out["pdf"], out["wav"] = target, data["wav"]
            os.makedirs(cache, exist_ok=True)
            png = os.path.splitext(data["wav"])[0] + ".png"
            scoreview.picture(pages[0], 0, len(pages), options, 940, 1.0).save(png, "PNG")
            out["png"] = png
        if data.get("midi"):
            write("midi", "ноты", "mid", data["midi"])
        if task == "chords":
            write("txt", "аккорды", "txt", analysis_model.sheet(result, name))
        elif task in ("info", "all"):
            write("txt", "разбор", "txt", analysis_model.report(result, name))
        return out

    def notes_done(self, task, data, error, stopped):
        tool, (pick, path) = task["made"], task["notes"]
        self.status_line.setText("")
        if not error and not stopped:
            try:
                out = self.notes_files_out(pick, path, data)
                info = notesjob.summary(data["result"])
            except (OSError, ValueError) as problem:
                error = f"Файлы не записались: {problem}"
        if error or stopped:
            return self.task_end(tool, "stop" if stopped else "fail", error)
        stats.track("tool.llm")
        if self.answer:
            self.feed.removeWidget(self.answer)
            self.answer.hide()
            self.answer.deleteLater()
            self.answer = None
        made = {"kind": "notes", "step": "result", "pick": pick, "src": path, "files": [path],
                "info": info, "out": out}
        self.add_note(made, notesjob.told(pick, info, os.path.basename(path)))

    # --- 3D-объекты ------------------------------------------------------------------
    def make_shape(self, prompt):
        """«/3d описание»: плашка «Рой» собирает объект, потом его можно открыть и сохранить."""
        if self.reply.running or self.shaping.running:
            return self.box.say("Дождись конца текущей работы")
        self.panel.hide()
        prompt = prompt or "узел"
        plan = self.shape_plan(prompt)
        if plan is None:
            return
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = "3D: " + prompt[:50]
        shown = "/3d " + prompt
        self.chat["messages"].append({"role": "user", "content": shown, "shown": shown})
        self.place(Message("user", shown))
        self.input.clear()
        made = {"kind": "shape", "prompt": prompt, "state": "run"}
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": f"(3D-объект: {prompt})"})
        message = Message("assistant", made=made, page=self)
        self.place(message)
        self.stick = True
        self.shaping_card = message.card
        message.card.progress(0.0, "Читаю описание")
        self.shaping.start(lambda progress, cancelled: shape3d.generate(prompt, progress, cancelled, plan))
        self.save_chats()
        self.show_history()

    def last_shape(self):
        """Свежий готовый объект разговора (в последних сообщениях): его и правим словами."""
        for message in reversed(self.chat["messages"][-8:]):
            made = message.get("media") or {}
            if made.get("kind") == "shape" and made.get("state") == "done":
                return made if os.path.isfile(made.get("file", "")) else None
        return None

    def edit_shape(self, question):
        """«Сделай выше», «поверни», «сгладь»: правка готового объекта на месте, без новой генерации.
        True — это была правка (или честный отказ), дальше разговор не идёт."""
        if self.reply.running or self.shaping.running or question.lower().startswith("/3d"):
            return False
        base = self.last_shape()
        ops = shapeedit.understand(question) if base else []
        if not ops:
            return False
        shown = question
        self.chat["messages"].append({"role": "user", "content": shown, "shown": shown})
        self.place(Message("user", shown))
        self.input.clear()
        if ops[0][0] == "undo":
            path, done = base.get("parent", ""), ["вернул как было"]
            if not os.path.isfile(path):
                self.status_line.setText("Это первая версия: возвращаться некуда.")
                return True
            mesh = None
        else:
            try:
                mesh, done = shapeedit.apply(shape3d.mesh3d.load(base["file"]), ops)
                path = str(shape3d.file_name(base.get("prompt", "объект") + " правка"))
                shape3d.mesh3d.save(mesh, path)
            except (OSError, ValueError, KeyError) as problem:
                self.status_line.setText(f"Не получилось поправить объект: {problem}")
                return True
        made = {"kind": "shape", "prompt": base.get("prompt", "объект"), "state": "done",
                "file": path, "edit": ", ".join(done),
                "parent": base["file"] if mesh is not None else next(
                    ((m.get("media") or {}).get("parent", "") for m in self.chat["messages"]
                     if (m.get("media") or {}).get("file") == path), "")}
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": f"(поправил 3D-объект: {made['edit']})"})
        message = Message("assistant", made=made, page=self)
        self.place(message)
        self.stick = True
        self.status_line.setText("Поправил: " + made["edit"] + ". Можно ещё: «выше», «поверни», «сгладь»")
        viewer = getattr(self, "viewer", None)
        if viewer is not None and isValid(viewer) and viewer.isVisible():
            try:   # окно открыто: показываем правку сразу, а «Отменить правку» в нём тоже работает
                viewer.edit(shape3d.mesh3d.load(path).centred(1.0))
            except (OSError, ValueError, KeyError):
                pass
        self.save_chats()
        self.show_history()
        return True

    def shape_plan(self, prompt):
        """Чем делать объект: настоящим движком (картинка → 3D) или пробным. None — не делать."""
        problem = triposg.supported()
        if problem:
            self.box.say(problem + " Пока делаю пробный объект.")
            return {}
        picture = next((f for f in self.paths + self.loose
                        if str(f).lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp"))), "")
        model = self.picked["image"]
        if not picture and not (model and self.models.path(model)):
            self.box.say("Для 3D по описанию нужна модель картинок (вкладка «Картинки») — или "
                         "приложи картинку предмета, и я сделаю по ней.")
            return None
        install = not triposg.ready()
        if install:
            answer = QMessageBox.question(
                self.window(), "LOVI AI",
                f"Для 3D нужен движок TripoSG: {triposg.SIZE_TEXT}. Скачать один раз? Всё ставится "
                "в отдельную папку программы и стирается одним нажатием.")
            if answer != QMessageBox.Yes:
                return None
        models = self.models
        shape = "1:1"

        def make_image(progress, cancelled):
            out = str(shape3d.folder() / f"образец {time.strftime('%H%M%S')}.png")
            self.server.cool()
            self.server.stop()
            return media.make_picture(models, model, prompt + ", single object, centered, plain "
                                      "white background, studio light", shape, out, "", progress,
                                      cancelled)

        return {"real": True, "install": install, "image": str(picture) or None,
                "make_image": make_image}

    def shape_step(self, share, caption):
        card = getattr(self, "shaping_card", None)
        if card is not None and isValid(card):
            card.progress(share, caption)

    def shape_done(self, path, error, stopped):
        card = getattr(self, "shaping_card", None)
        if card is None or not isValid(card):
            return
        if path:
            card.finish(path)
        else:
            card.stopped("" if stopped else error)
        self.save_chats()

    def listen_shape(self, message, made):
        card = message.card
        card.cancel.connect(self.shaping.cancel)
        card.opened.connect(lambda: self.open_shape(made))
        card.saved.connect(lambda: self.open_shape(made, save=True))

    def open_shape(self, made, save=False):
        path = made.get("file", "")
        try:
            mesh = shape3d.mesh3d.load(path).centred(1.0)
        except (OSError, ValueError, KeyError):
            return self.box.say("Файл объекта не открылся: возможно, его удалили")
        old = getattr(self, "viewer", None)
        if old is not None and isValid(old):
            old.close()
        self.viewer = viewer3d.Viewer(mesh, made.get("prompt", "3D-объект").capitalize(),
                                      path, self.window())
        self.viewer.show()
        if save:
            QTimer.singleShot(200, self.viewer.export)

    def listen_erase(self, message, made):
        message.card.chosen.connect(lambda mask: self.erased(message, made, mask))

    def erased(self, message, made, mask):
        if self.reply.running:
            message.card.setEnabled(True)
            return self.box.say("Дождись ответа или нажми «Стоп»")
        self.drop(message, made)
        self.run_steps("", [("erase_object", {"mask": mask})], asked=False, using=made["files"])

    def drop(self, message, made):
        self.chat["messages"] = [m for m in self.chat["messages"] if m.get("media") is not made]
        self.feed.removeWidget(message)
        message.hide()
        message.deleteLater()

    def offer(self, ask, args, **extra):
        made = {"kind": "ask", "ask": ask, "args": dict(args), **extra}
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": "(жду выбора настроек в плашке)"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.show_history()
        self.sync()

    # --- подсказка, какую нейросеть взять ------------------------------------------
    def suggest(self, hint, question):
        """Просьба остаётся в разговоре, под ней плашка; выбрали — выполняем просьбу."""
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = question.splitlines()[0][:60]
        self.chat["messages"].append({"role": "user", "content": question, "shown": question})
        self.place(Message("user", question))
        self.input.clear()
        self.offer("model", {}, hint=hint, question=question)

    def listen_hint(self, message, made):
        message.card.chosen.connect(lambda args: self.hint_picked(message, made, args["key"]))
        message.card.stop.connect(self.work.cancel)

    def hint_picked(self, message, made, key):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        if self.models.path(key):
            return self.hint_ready(message, made, key)
        self.after_download = (key, message, made)
        self.act(key)  # та же загрузка, что в списке моделей
        if self.loading != key:
            self.after_download = None

    def hint_ready(self, message, made, key):
        self.choose(key)
        question = made["question"]
        self.hinted.add(question)
        messages = self.chat["messages"]
        for i, item in enumerate(messages):
            if item.get("media") is made and i and messages[i - 1].get("shown") == question:
                asked = messages.pop(i - 1)  # просьбу сейчас отправим заново
                for n in range(self.feed.count()):
                    widget = self.feed.itemAt(n).widget()
                    if widget is message and n:
                        before = self.feed.itemAt(n - 1).widget()
                        self.feed.removeWidget(before)
                        before.hide()
                        before.deleteLater()
                        break
                del asked
                break
        self.drop(message, made)
        self.input.setPlainText(question)
        self.send()

    def listen_card(self, message, made):
        card = message.card
        card.chosen.connect(lambda args: self.picked_choice(message, made, args))
        if made["ask"] not in ("download", "list", "subs"):
            return
        if made.get("info"):  # уже смотрели: второй раз по сети не ходим
            return card.describe(made["info"])
        url, settings = str(made["args"].get("url", "")), dict(self.box.host.settings)
        work = Work(self)  # владелец — страница: плашку могут убрать раньше, чем придёт ответ

        def done(info, error, stopped):
            work.deleteLater()
            wanted = "playlist" if made["ask"] == "list" else "video"
            if info and info.get("kind") == wanted:
                made["info"] = slim(info)
                self.save_chats()
            if not isValid(card):
                return
            if error or not info:
                card.fail(error)
            elif info.get("kind") != wanted:
                card.fail("Это не одно видео: скачаю всё, что есть по ссылке" if wanted == "video"
                          else "Не вижу здесь списка роликов")
            else:
                card.describe(made["info"])

        work.finished.connect(done)
        work.start(lambda progress, cancelled: healer.probe(url, settings))

    def picked_choice(self, message, made, args):
        """Выбрали: плашка уходит, на её месте обычная работа инструмента."""
        if self.reply.running:
            message.card.setEnabled(True)
            return self.box.say("Дождись ответа или нажми «Стоп»")
        self.drop(message, made)
        if made["ask"] == "qr":
            return self.run_steps("", [("make_qr", args)], asked=False)
        if made["ask"] == "form":  # args здесь — сам выбор из строк плашки
            key = made["tool"]
            filled = dict(forms.apply(key, made["args"], args), chosen=True)
            steps = [(key, filled)] + ([("to_phone", {})] if made.get("phone") else [])
            return self.run_steps("", steps, asked=False, using=made["files"])
        if args.get("what") != "subs":
            args.setdefault("quality", "best")  # разобрать не вышло — качаем как есть
        self.run_steps("", [("download", args)], asked=False)

    def open_place(self, args, files):
        key, host = args.get("tool"), self.box.host
        if key == "phone":
            return host.to_phone(files)
        if key == "viewtorrent" and str(args.get("url", "")).startswith("magnet:"):
            return viewers.open_viewer(host, "torrent", args["url"])
        if key.startswith("view"):
            kind = key[4:]
            fit = [p for p in files if viewers.kind_of(p) == kind]
            return viewers.open_viewer(host, kind, fit[0] if fit else None)
        if key == "editor":
            return host.open_editor(files)
        host.open_target(key)
        if host.tools.page is not None and host.tools.page is not self and files:
            fit = [p for p in files if suits(key, p)]
            if fit:
                host.tools.page.add(fit)

    def open_in_player(self, path, position=0):
        """Из встроенного плеера в окно «LOVI Плеер» с того же места."""
        window = viewers.open_viewer(self.box.host, "player", path)
        seek = getattr(getattr(window, "player", None), "setPosition", None)
        if seek and position:
            QTimer.singleShot(400, lambda: seek(int(position)))

    def hear_tracks(self, paths):
        old, self.shown_listen = getattr(self, "shown_listen", None), None
        if old:
            old.close()
        window = listen.Listen(paths, self.window())
        window.setAttribute(Qt.WA_DeleteOnClose)
        self.shown_listen = window
        window.show()

    def compare(self, before, after):
        """Окно «до / после» поверх чата; прежнее закрываем."""
        old, self.shown_compare = getattr(self, "shown_compare", None), None
        if old:
            old.close()
        window = beforeafter.BeforeAfter(before, after, self.window())
        window.setAttribute(Qt.WA_DeleteOnClose)
        self.shown_compare = window
        window.show()

    def task_end(self, made, state, error=""):
        made.update(state=state, error=error)
        if self.answer and self.answer.plaque:
            self.answer.plaque.show_made(made)
        files = ", ".join(map(os.path.basename, made["files"]))
        said = {"done": f"(сделано инструментом LOVI: {made['title']}. {files} "
                        f"{' '.join(made['notes'])})",
                "stop": "(остановлено)"}.get(state, f"(не получилось: {error})")
        self.chat["messages"].append({"role": "assistant", "content": said, "media": made})
        self.answer = None
        self.save_chats()
        self.show_history()
        self.sync()

    def task_done(self, error, stopped, result=None):
        task, self.task = self.task, None
        made = task["made"]
        if task.get("plan"):
            self.plan_done(task, result, error, stopped)
            return self.idle.start(IDLE * 1000)
        if task.get("words"):
            self.words_done(task, result, error, stopped)
            return self.idle.start(IDLE * 1000)
        if task.get("notes"):
            self.notes_done(task, result, error, stopped)
            return self.idle.start(IDLE * 1000)
        seconds = time.monotonic() - task["began"]
        made["time"] = f"{seconds / 60:.0f} мин" if seconds >= 90 else f"{max(1, round(seconds))} с"
        if not stopped and not error:
            stats.track("tool.llm")
        self.task_end(made, "stop" if stopped else "fail" if error else "done", error)
        if made.get("compare") and not stopped and not error:
            self.compare(*made["compare"])
        elif made.get("listen") and not stopped and not error:
            self.hear_tracks(made["listen"])
        if task.get("phone") and not stopped and not error:  # «сожми и отправь на телефон»
            self.bridge_here(made["files"])
        self.idle.start(IDLE * 1000)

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
        if kind != "voice" and media.forbidden(wanted):
            self.status_line.setText(media.FORBIDDEN)
            return
        self.sync()
        model = self.picked[kind]
        problem = "" if kind == "voice" else \
            media.music_problem() if kind == "music" else media.engine_problem()
        if problem:
            self.status_line.setText("Не получится: " + problem)
            return
        installed = lambda key: bool(self.models.path(key))
        if kind == "voice" and media.KAZAKH.search(wanted) and model != "issai" \
                and question not in self.hinted:
            if installed("issai"):
                model = "issai"  # казахский текст читаем казахским голосом
            else:
                return self.suggest(modelhint.kazakh(installed), question)
        if not model or not self.models.path(model):
            if kind in ("voice", "music"):
                self.status_line.setText("Сначала скачай модель.")
                return self.open_models(kind)
            return self.suggest(modelhint.pictures(kind, installed, self.ram), question)
        suffix = {"image": ".png", "video": ".mp4", "voice": ".wav", "music": ".wav"}[kind]
        name = f"{kind}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}"
        try:
            folder = self.out_folder()
        except OSError:
            self.status_line.setText("Не получилось создать папку для результата.")
            return
        clone = kind == "voice" and media.find(model).get("engine") == "clone"
        sample = self.sample() if clone else ""
        if clone and not sample:
            self.status_line.setText("Сначала выбери образец голоса (кнопка в списке моделей).")
            return self.open_models(kind)
        output = os.path.join(folder, name + suffix)
        preview = os.path.join(folder, f".{name}-preview.png") if kind in ("image", "video") else ""
        made = {"kind": kind, "model": model, "prompt": wanted, "shape": self.shape, "path": ""}
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = wanted.splitlines()[0][:60]
        self.chat["messages"].append({"role": "user", "content": question, "shown": question})
        self.place(Message("user", question))
        self.input.clear()
        self.answer = self.place(Message("assistant", made=dict(made), page=self))
        self.job = dict(made, output=output, preview=preview, stamp=0.0)
        self.buffer = ["", ""]
        self.stick = True
        self.idle.stop()
        models, server, speed, shape = self.models, self.server, self.speech, self.shape

        who, seconds = self.voice_no, self.seconds
        text_path = self.models.path(self.model) if self.model else ""
        adapting = kind in promptfix.KINDS and bool(text_path) and promptfix.enabled(self.box.host.settings)

        def work(progress, cancelled):
            nonlocal wanted
            adapted = ""
            if adapting:   # скрытый шаг: текстовая модель переписывает просьбу под нейросеть
                progress(.0, promptfix.ADAPTING)
                try:
                    server.await_warm(text_path, lambda *_: None, cancelled)
                    server.start(text_path, lambda *_: None, cancelled)
                    adapted = promptfix.adapt(server, kind, wanted, cancelled)
                except Cancelled:
                    raise
                except Exception:
                    adapted = ""
                if cancelled():
                    raise Cancelled()
                if adapted:
                    wanted = adapted
                progress(.02, "Готовлю")
            if clone or kind != "voice":
                server.cool()  # память нужна этой модели
            if clone:
                server.stop()
                media.speak_clone(models, model, wanted, sample, output, progress, cancelled)
                return {"path": output}
            if kind == "voice":
                media.speak_apart(models, model, wanted, speed, output, progress, cancelled,
                                  sid=who)
                return {"path": output}
            server.stop()  # языковая модель освобождает память
            if kind == "music":
                media.make_music(models, model, wanted, seconds, output, progress, cancelled)
                return {"path": output, "adapted": adapted}
            run = media.make_picture if kind == "image" else media.make_video
            path = run(models, model, wanted, shape, output, preview, progress, cancelled)
            return {"path": path, "poster": poster(path) if kind == "video" else "",
                    "adapted": adapted}

        if self.answer.canvas:
            self.answer.canvas.start()
        self.reply.start(work)
        self.save_chats()
        self.show_history()
        self.flush.setInterval(90)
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
            word = {"image": "картинку", "video": "видео", "voice": "озвучку",
                    "music": "музыку"}[made["kind"]]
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
        if self.task and self.task.get("plan"):
            if self.task["plan"] == "run":
                self.task["made"]["share"] = share
            return
        if self.task:
            if self.reply.running and self.answer and self.answer.plaque:
                self.answer.plaque.title.setText(self.task["made"]["title"])
                self.answer.plaque.progress(share, caption)
            return
        if self.job:
            if self.reply.running:
                canvas = self.answer.canvas if self.answer else None
                if caption == promptfix.ADAPTING:   # короткая анимация, пока промт переписывается
                    self.status_line.setText(caption + "…")
                    if canvas:
                        canvas.adapting = True
                        canvas.caption = caption
                    return
                if canvas and getattr(canvas, "adapting", False):
                    canvas.adapting, canvas.caption = False, canvas.base
                self.status_line.setText(f"{caption} · {share * 100:.0f}%")
                if canvas:
                    canvas.progress(share)
            return
        if self.reply.running and not any(self.buffer):
            if self.answer and self.answer.wait:
                return self.answer.wait.say(caption)
            self.status_line.setText(caption + "…")

    def on_piece(self, thought, text):
        self.buffer[0] += text
        self.buffer[1] += thought
        if self.status_line.text():
            self.status_line.setText("")

    def show_answer(self):
        if self.task:
            return
        if self.job:
            return self.show_preview()
        text, thought = self.buffer
        if self.answer and (text, thought) != (self.answer.content, self.answer.reason):
            self.answer.show_parts(text, thought)
            # чем длиннее ответ, тем дороже его пересобирать: обновляем реже, интерфейс не залипает
            self.flush.setInterval(min(400, 90 + len(text) // 60))

    def reply_done(self, result, error, stopped):
        self.flush.stop()
        if self.task:
            return self.task_done(error, stopped, result)
        if self.job:
            return self.made_done(result, error, stopped)
        text, thought = self.buffer
        calls = result[2] if result and len(result) > 2 else []
        if calls and not text.strip():  # модель позвала инструмент вместо ответа
            if self.answer:
                self.answer.hide()
                self.answer.deleteLater()
                self.answer = None
            return self.run_steps("", calls, asked=False)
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
        if text and not error and not stopped:
            asked = next((m for m in reversed(self.chat["messages"]) if m["role"] == "user"), None)
            if asked and not asked.get("files") and not asked.get("meet"):
                self.persona.reflect(asked.get("shown", ""))
        document, self.document = self.document, None
        if document and text.strip() and not error and not stopped:
            self.make_document(text, *document)
        self.status_line.setText("Не получилось: " + error if error else
                                 "Остановил" if stopped else "")
        self.save_chats()
        self.idle.start(IDLE * 1000)
        self.sync()
        if text and not error and not stopped:
            self.autoname(self.chat)

    # --- общее с остальными инструментами ----------------------------------------------
    def clear(self):
        self.attached, self.paths, self.loose = [], [], []
        self.sync()

    def loaded(self):
        return bool(self.chat["messages"])

    def escape(self):
        if self.call is not None and self.call.isVisible():
            self.call.finish()
            return True
        if not self.slash.isHidden():
            self.slash.hide()
            return True
        if self.persona.escape():
            return True
        if self.editing:
            self.cancel_edit()
            return True
        if self.ears.listening:
            self.stop_hearing()
            return True
        if self.panel.isVisible():
            self.panel.hide()
            if not self.offered:
                return True
        if self.reply.running:
            self.reply.cancel()
            return True
        return False

    def shutdown(self):
        self.reader.stop()
        self.persona.shutdown()
        if self.call is not None:
            self.call.finish()
        self.ears.cancel()
        self.fetching.cancel()
        self.work.cancel()
        self.reply.cancel()
        self.server.cool()
        self.server.stop()
        for work in (self.work, self.reply):
            if work.thread:
                work.thread.join(3)
