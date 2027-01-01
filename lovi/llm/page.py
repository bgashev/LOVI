"""«LOVI AI»: один разговор. Текст, картинки, видео и голос считает сам компьютер."""
import math
import os
import re
import threading
import time
import uuid

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, QSizeF,
                            QStandardPaths, Qt, QTimer, QUrl, QVariantAnimation, Signal)
from PySide6.QtGui import (QWindow, QColor, QDesktopServices, QGuiApplication, QImage, QPainter,
                           QPainterPath, QPen,
                           QTextBlockFormat, QTextCharFormat, QTextFormat, QTextCursor,
                           QTextDocument,
                           QKeySequence, QShortcut, QTextLength, QTextTable)
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QApplication, QComboBox, QFileDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                               QScrollArea, QSizePolicy, QTextBrowser,
                               QVBoxLayout, QWidget)
from shiboken6 import isValid

from .. import pace
from .. import healer, songname, stats, store as appstore
from .. import engine as loader
from .. import viewers
from ..studio import TOP, SIDE, FullPage
from ..toolbox import Work, suits
from ..toolwork import Cancelled, Failed
from ..widgets import T, button, reduced_motion
from ..engine import preload as engine_preload
from . import retire, beforeafter, chain, chips, catalog, listen, device, engine, guides, lens, media, parts, plaque, skills, store
from . import ears, glasscard, hear, memos, metrocard, modelpop, nocode, persona, squeeze, sure, tunercard, speechask
from . import ready as warmup
from . import switches
from . import callcheck, notebook
from .ask import Card
from .. import photo
from . import cards
from .bridgecard import BridgeCard
from . import forms, qrwords, shelf
from .edges import Edges
from ..glidescroll import GlideScroll
from .erasecard import EraseCard
from . import notescard, notesjob
from .. import convert, holidays, snow
from ..analysis import model as analysis_model, scoreview, words
from ..analysis.score import engrave, musicxml
from . import ctxring
from . import chatlook, docs, modelhint, office, recap, slash, widetable
from .hints import Hint
from .smooth import SmoothInput
from .dropfx import DropField
from .gate import Gate
from . import flight, flow, history, route, shapes, toolbook, trust, web
from .. import voiceparts
from ..screentext import service as screentext
from ..screentext import engine as screenengine
from .sky import Sky
from .underrow import UnderRow
from .livingedge import LivingEdge
from . import after, ahead, greeting, hero, shots, swarm, voyage
from .swarm import Swarm
from .wait import LOADING, Wait
from ..viewers import sheet

TEXTS = (".txt", ".md", ".csv", ".json", ".srt", ".vtt", ".log", ".py", ".js", ".html", ".css",
         ".xml", ".yml", ".yaml", ".ini", ".pdf", ".xlsx", ".xlsm", ".pptx")
BLIND = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".heic", ".tif", ".tiff", ".psd",
         ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".mp4", ".mov", ".mkv", ".avi", ".webm")
ATTACH_LIMIT = 12000  # знаков: больше в память модели всё равно не поместится
IDLE = engine.IDLE    # секунд без дела — модель уходит из памяти
# роли, в которых ассистент знает программу и берётся за инструменты
ACTIONISH = re.compile(r"(нарисуй|сгенерир|подпиши|напиши на|диктовк|тему|трей|слайд|сравни|сдела|убер|удал|сожм|обреж|конверт|переведи в|увелич|скача|раздел|"
                       r"соедин|склей|поверн|распак|запак|открой|запусти|вырежь|вырежи|включи|поставь|проиграй|нарежь|порежь|паспорт|тональност|темп\b|торрент|раздач)", re.I)
# правка документа или таблицы словами: сами по себе эти слова про файл не говорят
EDITISH = re.compile(r"\b(исправ|поправ|замен|поменя|измени|впиши|допиши|добав|вставь|заполн|обнов|переимен|очист|"
                     r"(по|рас)считай[^.]{0,30}(столб|колон|строк|ячей|итог))", re.I)
FIT = {"ok": "На этом компьютере пойдёт легко", "tight": "На этом компьютере впритык по памяти",
       "no": "На этом компьютере не хватит памяти"}
FRESH = re.compile(r"(?i)^\s*/?(нов(ый|ого)\s+(разговор|чат)|новый)\s*[.!]?\s*$")
CATALOG = re.compile(
    r"(открой|покажи|хочу|дай|где|зайти|перейти|как).{0,30}(каталог|список|выбор|раздел|менеджер|"
    r"полк).{0,25}(модел|нейросет|ии\b|ai\b)|(каталог|список) (ai |ии |нейро)?модел", re.I)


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
    # вычеркнутое в режиме правок и коды полей — не текст документа
    xml = re.sub(r"<w:(delText|instrText)\b[^>]*>.*?</w:\1>", "", xml, flags=re.S)
    xml = re.sub(r"</w:p>\s*</w:tc>", "\t", xml)      # ячейки таблицы — в одну строку
    xml = re.sub(r"</w:p>|</w:tr>|<w:br[^>]*/>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def read_document(path):
    """Текст из файла, который прикладывают к вопросу."""
    low = path.lower()
    if low.endswith(BLIND):
        raise ValueError("картинки, звук и видео модель пока не читает. "
                         "Приложи текст, PDF, Word, Excel или PowerPoint")
    if low.endswith((".doc", ".xls", ".ppt")):
        raise ValueError("старый формат Office: сохрани как .docx, .xlsx или .pptx")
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


def length_text(seconds):
    return f"{seconds} с" if seconds < 60 else f"{seconds // 60} мин"


def size_text(gb):
    return f"{gb * 1000:.0f} МБ" if gb < 1 else f"{gb:g}".replace(".", ",") + " ГБ" \
        if gb == round(gb, 1) else f"{gb:.1f} ГБ".replace(".", ",")


def heaviness(size):
    """Сколько файлы занимают на диске, словами."""
    return size_text(size / 1e9) if size >= 1e9 else f"{max(1, round(size / 1e6))} МБ"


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


def reading_words(share):
    """Что сказать, пока модель читает вопрос: вместо процентов — ход мысли."""
    return "Вникаю" if share < .4 else "Ловлю мысль" if share < .8 else "Собираю ответ"


SETTLE = 1.1        # с: столько идут анимации отправки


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

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() != Qt.LeftButton:
            return
        owner = self.parentWidget()
        while owner is not None and not isinstance(owner, Message):
            owner = owner.parentWidget()
        if owner is not None and owner.role != "user" and owner.page is not None:
            owner.page.offer_quote(self, event.globalPosition().toPoint())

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
                           f"color: {T[self.color]}; {chatlook.style()} }}")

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
        self.document().setMarkdown(chatlook.airy("\n".join(pieces)), QTextDocument.MarkdownNoHTML
                                    | QTextDocument.MarkdownDialectGitHub)
        self.air()
        self.dress_code()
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

    def air(self):
        """Воздух между абзацами, заголовками и пунктами: модель пишет плотно, а читать
        удобнее, когда у каждого куска своё место."""
        size = chatlook.px()
        block = self.document().firstBlock()
        first, last_list = True, None
        while block.isValid():
            cursor = QTextCursor(block)
            if cursor.currentTable() is None and not block.blockFormat().hasProperty(QTextFormat.BlockCodeFence):
                look = block.blockFormat()
                listed = block.textList()
                if look.headingLevel():
                    look.setTopMargin(0 if first else round(size * .95))
                    look.setBottomMargin(round(size * .3))
                elif listed is not None:
                    look.setTopMargin(round(size * .15) if listed is not last_list and not first else 0)
                    look.setBottomMargin(round(size * .28))
                elif block.text().strip():
                    look.setTopMargin(round(size * .55) if last_list is not None else 0)
                    look.setBottomMargin(round(size * .6))
                cursor.setBlockFormat(look)
                last_list = listed
                first = first and not block.text().strip()
            block = block.next()

    def dress_code(self):
        """Код: своя плашка, ровный шрифт поменьше, строки вплотную. Длинная строка переносится, а не уходит за край."""
        self.codes, block = [], self.document().firstBlock()
        fence, size = QTextFormat.BlockCodeFence, max(11, round(chatlook.px() * .84))
        while block.isValid():
            look = block.blockFormat()
            if look.hasProperty(fence) or look.hasProperty(QTextFormat.BlockCodeLanguage):
                if not self.codes or self.codes[-1][1] != block.blockNumber() - 1:
                    self.codes.append([block.blockNumber(), block.blockNumber()])
                self.codes[-1][1] = block.blockNumber()
            block = block.next()
        if not self.codes:
            return
        ink = QTextCharFormat()
        ink.setFontFamilies(["Cascadia Mono", "Consolas", "SF Mono", "Menlo", "DejaVu Sans Mono", "monospace"])
        ink.setProperty(QTextFormat.FontPixelSize, size)
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()                     # всё одной правкой: длинный код иначе раскладывался бы заново на каждой строке
        for first, last in self.codes:
            head, tail = self.document().findBlockByNumber(first), self.document().findBlockByNumber(last)
            cursor.setPosition(head.position())
            cursor.setPosition(tail.position() + tail.length() - 1, QTextCursor.KeepAnchor)
            look = QTextBlockFormat()
            look.setNonBreakableLines(False)
            look.setLeftMargin(16)
            look.setRightMargin(16)
            look.setTopMargin(0)
            look.setBottomMargin(0)
            look.setLineHeight(135, QTextBlockFormat.ProportionalHeight.value)
            cursor.mergeBlockFormat(look)
            cursor.mergeCharFormat(ink)
            for block, edge in ((head, "setTopMargin"), (tail, "setBottomMargin")):
                cursor.setPosition(block.position())
                look = QTextBlockFormat()
                getattr(look, edge)(18 if block == head and edge == "setTopMargin" else 26)
                cursor.mergeBlockFormat(look)
        cursor.endEditBlock()

    def paint_code(self, p):
        layout, wide = self.document().documentLayout(), self.viewport().width()
        for first, last in self.codes:
            a = layout.blockBoundingRect(self.document().findBlockByNumber(first))
            b = layout.blockBoundingRect(self.document().findBlockByNumber(last))
            box = QRectF(.5, a.top() - 12, wide - 1, b.bottom() - a.top() + 24)
            ink = QColor(T[self.color])
            ink.setAlphaF(.055)
            p.setBrush(ink)
            ink.setAlphaF(.10)
            p.setPen(QPen(ink, 1))
            p.drawRoundedRect(box, 14, 14)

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
        if getattr(self, "codes", None):
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.Antialiasing)
            self.paint_code(p)
            p.end()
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
        fog = getattr(self, "fog", None)
        if fog is not None and fog.words:
            p = QPainter(self.viewport())
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            fog.paint(p)
            p.end()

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
    after = None        # «что дальше» под готовой работой
    album = None        # вложенные фото и видео картинками

    def show_pictures(self, paths):
        """Вложения-картинки и ролики показываем самими собой, а не именем файла."""
        if self.album is not None or self.made:
            return
        left, seen = list(self.chips), []
        for path in paths or []:
            chip = next((c for c in left if c.name == os.path.basename(path)), None)
            if chip is not None and shots.shown(path) and os.path.isfile(path):
                left.remove(chip)
                chip.hide()
                seen.append(path)
        if seen:
            self.album = shots.Album(seen)
            self.layout().insertWidget(0, self.album, 0, Qt.AlignLeft)
            self.layout().insertSpacing(1, 4)

    def show_next(self, rows):
        if self.after is not None or not rows or self.page is None:
            return
        self.after = after.After(rows)
        self.after.said.connect(self.page.wish)
        self.layout().addWidget(self.after)

    def drop_next(self):
        """Разговор пошёл дальше: просьбы под прошлым результатом больше не нужны."""
        if self.after is not None:
            self.after.hide()
            self.after.deleteLater()
            self.after = None

    def __init__(self, role, content="", thought="", attached="", made=None, page=None):
        super().__init__()
        self.role, self.made, self.page = role, made, page
        self.setObjectName("mine" if role == "user" else "theirs" if made else "flow")
        self.latest = False   # последний ответ: значки под ним видны без наведения
        self.pill = None
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)
        box = QVBoxLayout(self)
        box.setContentsMargins(16, 11, 16, 11)
        box.setSpacing(5)
        self.think_btn = button("", "chip", self.toggle)
        self.thought = Markdown("mu")
        self.text = Markdown("fg")
        found = chips.parse(attached) if role == "user" else []
        self.chips = [chips.Chip(*row) for row in found]
        for chip in self.chips:
            box.addWidget(chip)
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
        self.again_btn = lens.Round("retry", "Другой вариант", self.again_answer, 28)
        self.miss_btn = lens.Round("thumb", "Не то: записать промах", self.missed, 28)
        self.pill = flow.Pill(self.copy_btn, self.again_btn, self.miss_btn)
        row.addWidget(self.pill)
        self.say_btn = None
        self.speed = QLabel()
        self.speed.setObjectName("muted")
        row.addWidget(self.speed)
        row.addStretch()
        box.addWidget(self.tools)
        flow.keep_room(self.tools)
        if role != "user" and not made:
            box.setContentsMargins(0, 4, 24, 2)
        self.open = False
        self.fog = None
        self.typing = False   # ответ ещё приходит по кусочкам
        self.content = self.reason = self.shown = ""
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
            elif made["kind"] == "ask" and made.get("tool") == "plan":
                self.setObjectName("bare")  # план цепочки — карточка «Нить» с тумблерами
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = chain.Thread(made)
                box.addWidget(self.card)
                page.listen_card(self, made)
                self.card.edit.connect(page.plan_words)
            elif made["kind"] == "ask":
                self.setObjectName("bare")  # у плашки своя карточка и тень
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = Card(made)
                box.addWidget(self.card)
                page.listen_card(self, made)
            elif made["kind"] == "lens":   # живые плашки: плеер, торрент, запись и другие
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = cards.build(made["card"], made, page)
                box.addWidget(self.card)
            elif made["kind"] == "metro":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = metrocard.MetroCard(page.box.host)
                box.addWidget(self.card)
            elif made["kind"] == "timer":
                self.setObjectName("bare")
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = None
                self.card = glasscard.TimerCard(page.box.host)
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
                                         made.pop("fresh", False), page.add))
            elif made["kind"] == "tool" and len(made.get("plan") or made.get("chain") or []) > 1:
                self.setObjectName("bare")  # цепочка из нескольких шагов — «Нить»
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = chain.Thread(made, page.compare if page else None,
                                           page.hear_tracks if page else None,
                                           (lambda path="": page.open_place({"tool": "disk", "path": path}, []))
                                           if page else None,
                                           page.open_in_player if page else None)
                if page:
                    self.plaque.act.connect(lambda mode: page.chain_act(self, made, mode))
                box.addWidget(self.plaque)
            elif made["kind"] == "tool":
                self.setObjectName("bare")  # у плашки своё стекло по эталону
                box.setContentsMargins(0, 0, 0, 0)
                self.plaque = plaque.Plaque(made, page.compare if page else None,
                                            page.hear_tracks if page else None,
                                            (lambda path="": page.open_place({"tool": "disk", "path": path}, []))
                                            if page else None,
                                            page.open_in_player if page else None)
                if page:   # «Стоп» в шапке останавливает только свою работу
                    self.plaque.act.connect(
                        lambda _mode: page.reply.cancel() if page.answer is self and page.reply.running
                        else None)
                box.addWidget(self.plaque)
        else:
            self.show_parts(content, thought)
            self.tools.setVisible(False)

    def equip(self, page):
        """Значки у своего сообщения: изменить и переспросить."""
        if self.made or self.say_btn:
            return
        if self.role != "user":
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
        flow.keep_room(self.bar)
        self.layout().addWidget(self.bar)
        self.bar.hide()   # свои значки показываются при наведении

    def size_own(self):
        """Своя реплика шире вместе с буквами."""
        widest = chatlook.scaled(430)
        self.setMaximumWidth(widest)
        self.setMinimumWidth(min(widest, max(150, chatlook.scaled(len(self.content) * 8 + 40))))

    def again_answer(self):
        if self.page:
            self.page.answer_again(self)

    def show_tools(self, over=False):
        """Значки: у ответа — при наведении и всегда у последнего, у своей реплики — при наведении."""
        if self.made:
            return
        if self.role == "user":
            if self.bar:
                self.bar.setVisible(over)
        elif self.pill:
            self.again_btn.setVisible(self.page is not None)
            self.tools.setVisible(bool(self.content) and not self.wait and (over or self.latest))

    def moveEvent(self, event):
        super().moveEvent(event)
        if self.role != "user" and self.latest and self.page:
            self.page.marks_soon()   # ответ переехал: рой следом

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.role != "user" and self.page:
            self.page.marks_soon()

    def enterEvent(self, event):
        self.show_tools(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.show_tools(False)
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.objectName() == "mine":
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            box = QRectF(self.rect())
            if self.bar:
                box.setBottom(self.text.geometry().bottom() + 11)
            p.setPen(Qt.NoPen)
            p.setBrush(flow.plate())
            p.drawRoundedRect(box, 22, 22)
            p.end()
        if self.objectName() == "theirs":
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            lens.matte(p, self.rect(), 20)
            p.end()

    def live(self):
        """Ответ пишется прямо сейчас: слова выходят из тумана."""
        self.fog = parts.Fog(self.text)
        self.typing = True
        self.wait = Wait(self)
        self.wait.bare = True
        self.layout().insertWidget(self.layout().indexOf(self.text), self.wait)
        self.text.hide()
        self.setMaximumWidth(430)
        self.setMinimumWidth(360)

    def awake(self):
        """Пошли первые слова: ожидание убираем, карточка снова во всю ширину."""
        wait, self.wait = self.wait, None
        wait.hide()
        wait.deleteLater()
        QTimer.singleShot(0, self, self.show_tools)
        self.setMinimumWidth(0)
        self.setMaximumWidth(16777215)
        if self.parentWidget() and self.parentWidget().layout():
            self.parentWidget().layout().setAlignment(self, Qt.Alignment())

    def show_parts(self, content, thought):
        if self.role != "user" and content:
            content = chatlook.short_dashes(content)
        # пока ответ печатается, недописанную разметку в конце не рисуем: мелькает чертой
        shown = chatlook.steady(content) if self.fog and self.typing else content
        changed = shown != self.shown
        self.content, self.reason, self.shown = content, thought, shown
        if self.wait:
            if not (shown or thought):
                self.text.hide()
                return
            self.awake()
        self.text.set(shown or ("" if thought else "…"))
        self.text.setVisible(bool(shown) or not thought)
        self.think_btn.setVisible(bool(thought))
        self.think_btn.setText("Рассуждение" if content else "Думаю…")
        self.think_btn.setIcon(chain.icon("think", T["mu"]))
        self.thought.setVisible(bool(thought) and self.open)
        if self.thought.isVisibleTo(self):
            self.thought.set(thought)
        if self.fog and shown:
            if changed:
                self.fog.reveal()
            else:
                self.fog.step()

    def settle(self):
        """Ответ дописан: показываем его целиком, вместе с разделителем в самом конце."""
        if not self.typing:
            return
        self.typing = False
        if self.shown != self.content:
            self.show_parts(self.content, self.reason)

    # --- картинка, видео, голос -------------------------------------------------------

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

    def missed(self):
        if self.page is not None:
            self.page.missed(self)
            self.miss_btn.set("check")

    def copy(self):
        QGuiApplication.clipboard().setText(self.content)
        self.copy_btn.set("check")
        self.copy_btn.setToolTip("Скопировано")

        def back():
            self.copy_btn.set("copy")
            self.copy_btn.setToolTip("Копировать")

        QTimer.singleShot(1400, self.copy_btn, back)


RAIL_X = 162      # сразу за «LOVI Studio» в шапке
RAIL_ROOMY = 860   # в окне уже этого капсуле с просторными полями тесно в шапке
SYSTEM = persona.PERSONA
SQUASH = "Сжимаю начало разговора в конспект"


def squash(server, chat, upto, progress, cancelled):
    """Начало разговора → конспект. Ход настоящий: сначала сколько прочитано, потом сколько записано."""
    count = [0]

    def piece(*_):
        count[0] += 1
        progress(.6 + .4 * (1 - .985 ** count[0]), SQUASH)
    progress(0.0, SQUASH)
    server.reading = lambda share: progress(.6 * share, SQUASH)
    try:
        return server.chat(recap.request(chat, upto), False, piece, cancelled, temperature=.2)[0]
    finally:
        server.reading = None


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
        content = message["content"]
        if message.get("now"):      # когда спрошено и на каком компьютере: хранится с репликой, начало не меняется
            content = message["now"] + "\n" + content
        if out and out[-1]["role"] == message["role"]:
            out[-1]["content"] += "\n\n" + content
        else:
            out.append({"role": message["role"], "content": content})
    return out


def with_help(history, words):
    """Памятки LOVI к последней реплике человека: всё до неё остаётся тем же, что в прошлый раз."""
    if words and history and history[-1]["role"] == "user":
        history[-1] = dict(history[-1], content=f"(Справка LOVI, это не слова человека)\n{words}\n"
                                                f"(Конец справки. Вопрос человека)\n{history[-1]['content']}")
    return history


class TypeThrough(QObject):
    """Пока чат на виду и окно активно, любая печатная клавиша попадает в поле ввода, даже если
    курсор в нём не стоял. В другие поля ввода и в диалоги не лезем.

    Слушаем только своё окно, а не всё приложение: фильтр на всё приложение прогонял через
    Python каждый служебный объект браузерных вкладок и ронял программу."""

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
            if not field.isVisible():
                return False   # поле закрыто замком
            if watched is field or not isinstance(watched, (QWidget, QWindow)):
                return False
            focus = QApplication.focusWidget()
            if focus is not None and getattr(focus, "takes_keys", False):
                return False   # свои поля ввода без QLineEdit (клетки кода) печатают сами
            if focus is not None and (isinstance(focus, (QAbstractSpinBox, QComboBox))
                                      or (hasattr(focus, "isReadOnly") and not focus.isReadOnly())
                                      or focus is field or field.isAncestorOf(focus)):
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
        self.back_btn.setAccessibleName("Назад на главный экран")
        self.nav_btn.hide()
        self.consent.hide()
        settings = box.host.settings
        self.models = store.Store(settings.get("llm_folder") or None)
        self.shelf = shelf.read(self.models.folder)  # список и метки с прошлой проверки
        catalog.overlay(self.shelf["list"])
        self.updating, self.asked_check = "", False
        self.server = engine.shared()   # тот же, что греет фоновая подготовка
        self.ram = store.memory_gb()
        self.loading = ""
        self.queue = []             # модели, которые скачаем следом, одну за другой
        self.after_download = None  # (модель, плашка, подсказка): что сделать после загрузки
        self.hinted = set()         # про эти просьбы уже советовали
        self.problem = ""
        self.stage = ""
        self.attached = []  # [(имя, текст)]
        self.paths = []     # пути приложенных документов, в том же порядке
        self.loose = []     # файлы не для чтения: с ними работают инструменты
        self.task = None    # что делает инструмент прямо сейчас
        self.chats = [c for c in appstore._read("llm_chats.json", []) if c.get("messages")]
        saved = appstore._read("llm_chat.json", {})   # открытый в прошлый раз разговор
        if saved.get("messages"):   # остаётся в «Разговорах» в самом свежем виде
            at = next((i for i, c in enumerate(self.chats) if c["id"] == saved.get("id")), None)
            if at is None:
                self.chats.insert(0, saved)
            else:
                self.chats[at] = saved
        self.chat = self.fresh_chat()   # каждый запуск LOVI Studio начинается с нового пустого разговора
        self.online = False   # читаю страницу по ссылке
        self.offered = False
        self.asking = None    # открытый вопрос «удали старые модели»
        self.model = settings.get("llm_model", "")
        self.image_model = settings.get("media_image", "")   # для фоторедактора
        self.think = False   # долгих раздумий перед ответом больше нет: отвечаем сразу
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
        self.editing = None  # (разговор, номер сообщения), которое правят
        self.build()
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
        self.scroll = GlideScroll()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        feed = flow.Gutter(self)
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
        self.launched = 0.0
        self.float = flow.Float(self, self.quote_ask, self.quote_copy)
        self.down = flow.Down(self, self.to_end)
        self.picked_text = ""
        self.scroll.verticalScrollBar().valueChanged.connect(self.marks_soon)
        self.scroll.verticalScrollBar().rangeChanged.connect(self.marks_soon)
        self.status_line = QLabel()
        self.status_line.setObjectName("muted")
        self.status_line.setWordWrap(True)
        self.status_line.setAlignment(Qt.AlignHCenter)
        self.holder = QWidget()   # статус и поле ввода: колонка по центру, а прокрутка — во всю ширину
        hold = QVBoxLayout(self.holder)
        hold.setContentsMargins(0, 0, 0, 0)
        hold.setSpacing(8)
        hold.addWidget(self.status_line)
        self.squeeze = squeeze.Squeeze(self.holder)
        hold.addWidget(self.squeeze)

        self.dock = lens.Glass(32)
        self.dock.black = True
        dock = QVBoxLayout(self.dock)
        dock.setContentsMargins(10, 10, 14, 10)
        dock.setSpacing(6)
        self.files_btn = QWidget()  # лоток приложенных файлов
        self.tray = QHBoxLayout(self.files_btn)
        self.tray.setContentsMargins(2, 0, 2, 0)
        self.tray.setSpacing(8)
        self.tray.setAlignment(Qt.AlignLeft)
        self.cite = flow.Cite(self.set_quote)
        dock.addWidget(self.cite)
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
        self.send_btn = lens.Round("send", "Отправить", self.press_send, 48, "go")
        self.send_btn.halo = 3      # круг прежний, вокруг место под свечение
        self.send_btn.lit = self.send_btn.goal = 0.0   # пустое поле: стрелка тихая
        self.ctx_ring = ctxring.CtxRing(self.compress_now)
        top.addWidget(self.ctx_ring, 0, Qt.AlignBottom)
        top.addWidget(self.attach_btn, 0, Qt.AlignVCenter)
        top.addWidget(self.input, 1)
        self.mic_btn = lens.Round("mic", "Сказать голосом", self.listen, 44)
        spacer = QWidget()
        spacer.setFixedSize(1, 30)   # строка под полем: слева в ней живёт плашка модели
        self.under_row = UnderRow(spacer, ())
        # микрофон и отправка стоят по середине высоты обеих строк, а не прижаты к верхней
        rows = QVBoxLayout()
        rows.setSpacing(6)
        rows.addLayout(top)
        rows.addWidget(self.under_row)
        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        bottom.addLayout(rows, 1)
        bottom.addWidget(self.mic_btn, 0, Qt.AlignVCenter)
        bottom.addSpacing(-4)
        bottom.addWidget(self.send_btn, 0, Qt.AlignVCenter)
        dock.addLayout(bottom)
        hold.addWidget(self.dock)
        main.addWidget(self.holder)
        self.input.setAcceptDrops(False)  # брошенный файл — вложение, а не текст с путём
        self.input.viewport().setAcceptDrops(False)
        self.drop_fx = DropField(self, self.dock, self.files_btn)
        # пока модели нет, поля ввода нет: вместо него капсула «Скачать»
        self.gate = Gate(self.dock, self.starter_size, self.starter_name,
                         lambda: self.act(self.loading or self.starter()),
                         lambda: self.open_models("text"))
        self.work.progress.connect(lambda *_: self.gate_sync())
        self.work.finished.connect(lambda *_: QTimer.singleShot(0, self, self.gate_sync))

        self.chip = lens.Chip(lambda: self.open_models("text"))
        self.chip.setParent(self.stack)
        self.chip.hide()   # название модели теперь на плашке у поля ввода

        # «Разговоры» и «Новый» стоят в шапке рядом с названием, а не посреди переписки
        self.history_btn = lens.Round("talks", "Разговоры", self.toggle_history, 26)
        self.plus_btn = lens.Round("compose", "Новый разговор", self.new_chat, 26)
        self.look_btn = lens.Round("typesize", "Масштаб чата", self.open_look, 26)
        self.rail = flow.Pill(self.history_btn, self.plus_btn, self.look_btn)
        self.rail.setParent(self)
        self.size_rail(False)
        chatlook.load(self.box.host.settings)
        self.look = None
        for keys, way in (("Ctrl+=", 1), ("Ctrl++", 1), ("Ctrl+-", -1), ("Ctrl+0", 0)):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda way=way: self.set_look(
                chatlook.step(way) if way else 100, chatlook.face))

        self.unload_btn = lens.Capsule("Выгрузить из памяти", self.unload, "bare")
        self.drawer = history.Shelf(self, self.open_chat, self.new_chat, self.delete_chat,
                                    self.rename_chat, self.pin_chat, self.unload_btn)
        self.drawer.solid = True
        self.drawer.hide()
        self.slide = history.Slide(self)       # пока едет, вместо живой полки — её снимок
        self.toast = history.Toast(self.stack)
        self.drawer_open, self.drawer_share = False, 0.0
        self.drawer_move = QVariantAnimation(self)
        self.drawer_move.setDuration(420)
        self.drawer_move.setEasingCurve(QEasingCurve.OutCubic)
        self.drawer_move.valueChanged.connect(self.drawer_step)
        self.drawer_move.finished.connect(self.drawer_rest)
        self.ahead = ahead.Ahead(self.stack)
        self.ahead.go.connect(self.press_send)
        self.ahead.file.connect(self.browse)
        self.ahead_timer = QTimer(self)
        self.ahead_timer.setSingleShot(True)
        self.ahead_timer.timeout.connect(self.look_ahead)
        self.input.textChanged.connect(lambda: self.ahead_timer.start(70))
        self.slash = slash.Menu(self.stack)
        self.slash.chosen.connect(self.slash_chosen)
        self.drift = snow.Drift(self.stack, self.dock, self)   # сугроб на поле ввода: под меню и подсказками
        self.drift.stackUnder(self.ahead)
        self.net_down = False   # сети нет: плашка модели становится янтарной
        self.edge_line = LivingEdge(self.dock, self.edge_state,
                                    lambda: self.open_models("text"), self.is_calm,
                                    lambda: self.net_down)
        self.edge_line.under = self.under_row
        self.under_row.reserve = lambda: 0 if self.edge_line.rect_now.isEmpty() else int(
            self.edge_line.rect_now.right() - 10 + 8 - self.under_row.x())
        self.panel = modelpop.ModelPop(self)
        self.sky = Sky(self)  # на всю страницу: свечение у нижнего края не срезается
        self.sky.target = lambda: QRectF(self.dock.mapTo(self, QPoint(0, 0)),
                                         QSizeF(self.dock.size())) if self.dock.isVisible() else None
        self.dict_before = ""
        self.ears = ears.Ears(self)
        self.document = None  # (формат, просьба): ответ сохранить в файл
        self.coded = False    # модель начала писать код: ответ остановлен
        self.ears.level.connect(self.sky.hear)
        self.ears.words.connect(self.dictation_words)
        self.ears.ready.connect(lambda: setattr(self.sky, "note", "Слушаю…"))
        self.ears.finished.connect(self.heard)
        self.fetching = Work(self)
        self.watch = Work(self)  # проверка списка и серверов, четыре раза в сутки
        self.watch.finished.connect(self.checked_models)
        self.rounds = QTimer(self)
        self.rounds.setInterval(20 * 60 * 1000)  # сама проверка — не чаще раза в 6 часов
        self.rounds.timeout.connect(lambda: self.check_models())
        self.rounds.start()
        QTimer.singleShot(45000, self, lambda: self.check_models())
        self.snow = snow.Snowfall(self, busy=lambda: bool(self.reply.running or self.task),
                                  drift=lambda: self.drift)
        self.fetching.progress.connect(self.fetch_progress)
        self.fetching.finished.connect(self.fetched)
        self.forget_ears = QTimer(self)  # модель речи держим в памяти ещё три минуты
        self.forget_ears.setSingleShot(True)
        self.forget_ears.setInterval(180_000)
        self.forget_ears.timeout.connect(self.ears.forget)
        self.paint_style()

    def settle_rail(self):
        """Место капсуле даёт шапка: сразу за открытыми инструментами."""
        head = getattr(self.box.host, "head", None)
        if head is not None:
            head.arrange()
        else:
            self.rail.move(RAIL_X, 12)

    def place_parts(self):
        """Расставить всё внутри рабочего поля: колонка стоит по центру окна."""
        wide, high = self.stack.width(), self.stack.height()
        self.pulled = time.monotonic()         # окно тянут: рой доплывает, а не прыгает за каждой строкой
        self.rail.move(self.rail.x() or RAIL_X, 12)
        self.settle_rail()
        self.rail.raise_()
        self.place_drawer()
        room = wide - 140
        # на большом экране колонка шире, до +18%: текст не ютится посередине пустоты
        roomy = max(0.0, min(1.0, (wide - 1240) / 460))
        column = min(round(760 + 140 * roomy), room)
        x = 70 + (room - column) // 2
        self.chip.move(x + column // 2, 0)
        # сначала поля колонки, потом размер: окно рисуется прямо из изменения размера, и со старыми
        # полями правый край поля ввода на каждом шаге забегал вперёд и тут же возвращался
        left_pad, right_pad = x - 70, max(0, wide - x - column)
        if (left_pad, right_pad) != getattr(self, "pads", None):
            self.pads = (left_pad, right_pad)
            self.holder.layout().setContentsMargins(left_pad, 0, right_pad, 0)
            self.feed.setContentsMargins(left_pad + flow.GUTTER, 0, right_pad + 8, 0)
        self.center.setGeometry(70, 4, wide - 70, high - 4)
        for layout in (self.center.layout(), self.holder.layout()):
            layout.activate()      # в этом же кадре, а не отложенным запросом
        sky = getattr(self, "sky", None)
        if sky is not None and sky.isVisible():
            sky.setGeometry(self.rect())
        mini = getattr(self, "mini", None)
        if mini is not None and mini.isVisible() and getattr(self, "mini_goal", None):
            # колонка поехала вместе с окном: рой в том же кадре, не дожидаясь перекладки текста
            self.mini_goal = (max(0, self.stack.x() + 70 + left_pad + flow.GUTTER - mini.width() - 12), self.mini_goal[1])
            mini.move(self.mini_goal[0], mini.y())

    def grow_input(self):
        lines = self.input.document().size().height()  # строк, не пикселей
        self.input.setFixedHeight(int(min(5, max(1, lines)) * self.input.fontMetrics()
                                      .lineSpacing()) + 22)

    def model_name(self, key):
        found = (media.find(key) or catalog.find(key)) if key else None
        if found:
            return found["name"]
        return ""

    def edge_state(self):
        """Для кромки панели: (кто, что делает, вид модели, занят, в интернете)."""
        if self.reply.running and not self.task:
            return self.model_name(self.model), "пишет", "text", True, self.online
        if self.task:
            web = bool(self.task.get("web"))
            return "Инструменты", "скачивают" if web else "работают", "text", True, web
        if self.loading:
            kind = media.kind_of(self.loading) or "text"
            return self.model_name(self.loading), "скачивается", kind, True, False
        name = self.model_name(self.model)
        if not name or not self.models.path(self.model):
            return "Нет модели", "", "text", False, False
        return name, "", "text", False, False

    def is_calm(self):
        """Чат в покое: ничего не печатают, не говорят, никто не отвечает и не работает."""
        return not (self.reply.running or self.task or self.loading
                    or self.mic_btn.on or self.input.toPlainText().strip())

    def mood(self):
        """Что происходит, пока разговор пуст: это показывает рой в центре."""
        heat = self.server.heat if hasattr(self.server, "heat") else None
        if heat and heat[1].is_alive() and not getattr(self.server, "gentle", False):
            return "think"   # тихий фоновый прогрев роем не показываем: человек его не ждёт
        return "hear" if self.input.toPlainText().strip() else "idle"

    def sign(self):
        """Во что сложиться рою: в приложенный файл или ссылку. Пока модель занята, он ждёт с ней."""
        return "" if reduced_motion() else shapes.of(self.paths + self.loose, self.input.toPlainText())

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
        title = greeting.Greeting(holidays.greeting(snow.festive()) or said, name)
        title.plain = said                       # вернётся, когда праздник снят
        title.renamed.connect(self.keep_name)
        return title

    def keep_name(self, name):
        self.box.host.settings["user_name"] = name
        appstore.save_settings(self.box.host.settings)
        if not name:                    # стёр имя: здороваемся именем из системы, если оно есть
            self.hero.welcome.name = self.user_name()
            self.hero.welcome.fit()

    def fit_hero(self):
        """Сфера растёт вместе с окном, чтобы приветствие и подписи всегда помещались."""
        card = getattr(self, "hero", None)
        if card is not None and isValid(card):
            low = self.height() < 760   # в низком окне приветствие скромнее, сфере больше места
            card.welcome.set_size(30 if low else 40)
            room = self.scroll.viewport().height()   # всё, кроме сферы: приветствие, подписи, кнопка
            card.orb.set_zoom(min(1.08, max(.5, (room - (185 if low else 225)) / 210)))

    def hello(self):
        """Пустой экран: приветствие, сфера и приглашение."""
        ready = bool(self.ready_models())
        card = hero.Hero(self.welcome(), self.mood, ready, self.choose_form)
        card.orb.sign = self.sign
        self.hero = card
        QTimer.singleShot(0, self, self.fit_hero)
        if not getattr(self, "hero_wired", False):
            self.hero_wired = True
            self.work.progress.connect(self.hero_progress)
            self.work.finished.connect(self.hero_fetched)
        return card

    def hero_progress(self, share, _caption):
        """Модель качается: искры слетаются в сферу."""
        orb = self.hero_sphere()
        if orb is None or not self.loading or media.find(self.loading):
            return
        orb.cloud.gather = share

    def hero_fetched(self, *_):
        if self.hero_sphere() is not None:
            QTimer.singleShot(0, self, lambda: self.chat["messages"] or self.show_chat())

    def chosen_from(self):
        """Откуда выезжает сфера при выборе: большая на пустом экране или маленькая в разговоре."""
        big = self.hero_sphere()
        return big or (self.mini if getattr(self, "mini", None) is not None else None)

    def hero_sphere(self):
        """Сфера пустого экрана (туда садится рой с экрана входа); None — идёт разговор."""
        card = getattr(self, "hero", None)
        return card.orb if card is not None and isValid(card) and not self.chat["messages"] \
            else None

    def choose_form(self):
        orb = self.chosen_from()
        if orb is None:
            return
        if getattr(self, "chooser", None) is None:
            self.chooser = hero.Chooser(self)
            self.chooser.picked.connect(self.picked_form)
            self.chooser.closed.connect(self.form_closed)
            self.chooser.leaving.connect(self.form_leaving)
        start = orb.mapTo(self, QPoint(orb.width() // 2, orb.height() // 2))
        top = 52
        keep = self.scroll.sizePolicy()
        keep.setRetainSizeWhenHidden(True)   # иначе поле ввода уезжает на место переписки
        self.scroll.setSizePolicy(keep)
        self.scroll.setVisible(False)
        self.chooser.open(QRect(0, top, self.width(), self.holder.mapTo(self, QPoint(0, 0)).y() - top),
                          start, 72 * orb.zoom, self.form_home, orb.cloud if orb is self.hero_sphere() else None)
        self.talk_parts()

    def picked_form(self, key):
        swarm.choose(key)
        self.box.host.settings["sphere_form"] = key
        appstore.save_settings(self.box.host.settings)
        self.chooser.update()

    def form_home(self):
        """Куда садится фигура: центр и радиус сферы, из которой её открыли (в координатах страницы)."""
        orb = self.chosen_from()
        if orb is None or not isValid(orb):
            return None
        return QPointF(orb.mapTo(self, QPoint(orb.width() // 2, orb.height() // 2))), 72 * orb.zoom

    def form_leaving(self):
        """Выбор закрывается: переписка встаёт на место сразу, пока фигура летит к своей сфере,
        а сама маленькая сфера ждёт, пока фигура в неё сядет (иначе было две и рывок)."""
        self.scroll.setVisible(True)
        orb = self.chosen_from()
        if orb is not None and isValid(orb):
            orb.ghost = True

    def form_closed(self):
        orb = self.chosen_from()
        if orb is not None and isValid(orb):
            orb.ghost = False
            orb.update()
        self.scroll.setVisible(True)
        self.talk_parts()
        self.input.setFocus()

    def paint_style(self):
        base, edge = (lens.css(c) for c in lens.glass())
        style = f"""
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
QFrame#mine {{ background: transparent; border: none; }}
QFrame#mine QLabel#note {{ color: {T['mu']}; }}
QFrame#flow {{ background: transparent; border: none; }}
QFrame#theirs {{ background: {base}; border: 1px solid {edge}; border-radius: 20px; }}
QLabel#cap {{ color: {T['mu']}; font-size: 10px; font-weight: 800; padding: 0 8px; }}
QLabel#hello {{ color: {T['fg']}; font-size: 26px; }}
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

    def open_look(self):
        if self.look is None:
            self.look = chatlook.Panel(self, self.set_look)
        if self.look.isVisible() and not self.look.closing:
            return self.look.leave()
        self.look.open_at(QPoint(self.rail.x(), self.rail.y() + self.rail.height() + 8))

    def set_look(self, zoom, face):
        """Новый масштаб: переписка перекладывается сразу, выбор запоминается."""
        self.box.host.settings.update(llm_zoom=zoom, llm_font=face)
        appstore.save_settings(self.box.host.settings)
        chatlook.load(self.box.host.settings)
        for view in self.findChildren(Markdown):
            view.paint_style()
            view.ensurePolished()
            if not view.inner:
                view.set(view.source)
        for message in self.findChildren(Message):
            if message.role == "user":
                message.size_own()
        if self.look:
            self.look.sync()
        self.marks_soon()

    def as_tab(self):
        """Своя страница рядом с инструментами: без шторки, без «Назад» и без своего заголовка."""
        self.full = False   # окно не растёт и не сжимается при переключении вкладок
        self.back_btn.hide()
        self.rail.show()
        self.chip.hide()
        if getattr(self, "mini", None) is None:   # во время разговора: маленькая сфера и «новый»
            self.mini = hero.Orb(self.mood, zoom=.36)
            self.mini.setParent(self)
            self.mini.pressed.connect(self.choose_form)
            # поверх переписки — один раз: иначе при каждой перестановке они вылезали на открытые окна
            self.down.raise_()
            self.mini.raise_()
            for over in (self.panel, getattr(self, "chooser", None), self.drawer):
                if over is not None and over.isVisible():
                    over.raise_()
        if not self.chat["messages"]:
            self.show_chat()
        self.talk_parts()

    def size_rail(self, talk):
        """Капсула «Разговоры · Новый · Масштаб»: значкам не тесно у скруглённых краёв."""
        side, gap = (6, 2) if self.window().width() >= RAIL_ROOMY else (2, 1)
        row = self.rail.layout()
        row.setContentsMargins(side, 2, side, 2)
        row.setSpacing(gap)
        buttons = 3 if talk else 2
        self.rail.setFixedSize(2 * side + 26 * buttons + gap * (buttons - 1), 30)

    def talk_parts(self):
        """Что видно только во время разговора."""
        if getattr(self, "mini", None) is None:
            return
        busy = getattr(self, "chooser", None) is not None and self.chooser.isVisible()
        talk = bool(self.chat["messages"])
        self.mini.setVisible(talk and not busy and not self.drawer_open)
        self.plus_btn.setVisible(talk)   # на пустом экране начинать заново нечего
        self.size_rail(talk)
        self.rail.setVisible(not busy)
        self.settle_rail()
        self.marks_soon()

    def paintEvent(self, event):
        p = QPainter(self)   # заголовка и подписи здесь нет: только фон
        p.setRenderHint(QPainter.Antialiasing)
        shape = lens.outline(self)
        p.fillPath(shape, QColor(T["bg"]))
        p.setClipPath(shape)
        lens.backdrop(p, self.rect().adjusted(0, self.body().top() - 14, 0, 0))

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

    def body(self):
        """У разговора нет своего заголовка: переписка начинается сразу под шапкой программы."""
        area = super().body()
        area.setTop(TOP + 6)
        return area

    def layout_page(self, area):
        self.head_edge = self.width() - SIDE
        self.stack.setGeometry(area)
        self.place_parts()
        self.panel.setGeometry(area)
        QTimer.singleShot(0, self, self.fit_hero)   # когда переписка получит свою высоту
        self.talk_parts()

    def refresh(self):
        super().refresh()
        self.sync()

    def status(self):
        return "Всё считается на этом компьютере"

    # --- модели ----------------------------------------------------------------------
    def ready_models(self):
        return [(m["key"], m["name"]) for m in catalog.models() if self.models.path(m["key"])]

    def ready(self, kind):
        if kind == "text":
            return self.ready_models()
        return [(m["key"], m["name"]) for m in media.KINDS[kind] if self.models.path(m["key"])]

    def chosen(self, kind):
        return self.model if kind == "text" else self.image_model

    def choose(self, key):
        kind = media.kind_of(key)
        if kind:
            self.image_model = key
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
                         works=({"image": "Картинки", "video": "Видео", "voice": "Голос",
                                "music": "Музыка"}[kind],),
                         rate=m["rate"], weight=size_text(m["gb"]), new=m.get("new", False),
                         adult=m.get("adult", False))
                    for m in media.KINDS.get(kind, ())]
        return [dict(key=m["key"], name=m["name"], tag=m["tag"], license=m["license"],
                     line=f"{size_text(m['gb'])} · {m['tag']}", about=m["about"],
                     tip="Умеет рассуждать перед ответом." if m["thinks"]
                         else "Отвечает сразу, без режима рассуждения.",
                     facts=(f"Вес ≈ {size_text(m['gb'])}",
                            f"Память от {catalog.memory_for(m['gb'])} ГБ"),
                     works=("Текст", "Код"),
                     rate=tuple(zip(catalog.RATE_NAMES, catalog.RATES.get(m["key"], ()))),
                     weight=size_text(catalog.disk(m)), new=False)
                for m in catalog.models()]

    def state(self, key):
        model = media.find(key) or catalog.find(key)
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
        return dict(have=have, busy=busy, mark=mark, news=news.strip(), queued=key in self.queue,
                    partial=self.models.partial(key),
                    share=self.work.share if busy else 0.0, caption=self.stage if busy else "",
                    chosen=self.chosen(media.kind_of(key) or "text") == key,
                    fit="" if not model else FIT[store.fit(model["gb"], self.ram)],
                    best=key in (self.starter(), *(m["key"] for m in media.IMAGE[:1])))

    def toggle_models(self, kind):
        if self.panel.isVisible() and self.panel.kind == kind:
            self.panel.hide()
        else:
            self.open_models(kind)

    def offer_models(self):
        """Первый заход без моделей: список открывается сам, а Esc уводит из инструмента."""
        if self.quiet or self.models.legacy():   # сначала старые модели: скачаем после их удаления
            return
        key = self.starter()   # «из коробки»: нужная модель качается сама, ничего выбирать не надо
        if not self.models.path(key) and not self.work.running and not self.loading:
            QTimer.singleShot(500, lambda: None if (self.loading or self.models.path(key))
                              else self.act(key))

    def starter(self):
        return catalog.starter(self.ram, store.fit)

    def open_models(self, kind):
        self.offered = False
        self.panel.open_for(kind)
        self.sync()

    def sync(self):
        ready = dict(self.ready("text"))
        if self.model not in ready:
            self.model = next(iter(ready), "")
        name = ready.get(self.model, "") or f"{lens.KIND_TITLES['text']}: скачать модель"
        if self.loading and not self.models.path(self.loading) and (media.kind_of(self.loading) or "text") == "text":
            name = f"Скачиваю · {int(self.work.share * 100)}%"
        self.chip.set(name)
        recap.set_room(getattr(self.server, "ctx", engine.CONTEXT * 2))
        self.ctx_ring.set(recap.usage(self.chat))
        self.unload_btn.setVisible(self.server.alive and not self.reply.running)
        self.send_face()
        self.show_files()
        self.place_parts()
        self.panel.sync()
        self.talk_parts()
        self.gate_sync()

    def starter_name(self):
        return catalog.find(self.starter())["name"]

    def starter_size(self):
        return f"{catalog.find(self.starter())['gb']:.1f}".replace(".", ",") + " ГБ"

    def gate_sync(self):
        """Замок на поле ввода: закрыт, пока нет ни одной текстовой модели."""
        locked = not self.ready_models()
        share = self.work.share if locked and self.work.running and self.loading \
            and not media.find(self.loading) else None
        self.gate.lock(locked, share)

    def send_face(self):
        if not hasattr(self, "ears"):
            return
        icon = "stop" if self.reply.running else "send"
        tip = "Стоп" if self.reply.running else "Отправить (Enter)"
        self.send_btn.set(icon)
        self.send_btn.setToolTip(tip)
        self.send_btn.setAccessibleName(tip)
        self.send_btn.light(bool(self.reply.running or self.input.toPlainText().strip()
                                 or self.attached or self.loose))

    def show_files(self):
        shown = getattr(self, "shown_files", None)
        names = [(name, len(text)) for name, text in self.attached]
        names += [(os.path.basename(path), weight(path)) for path in self.loose]
        self.files_btn.setVisible(bool(names))
        self.send_face()
        self.dock.accent = bool(names)
        self.dock.update()
        if names == shown:
            return
        self.shown_files = names
        self.clean(self.tray)
        for index, (name, size) in enumerate(names):
            chip = lens.FileChip(name, size, lambda i=index: self.detach(i))
            path = next((p for p in self.loose if os.path.basename(p) == name and shots.shown(p)), "")
            if path:                # фото и видео в лотке тоже видно в лицо
                small = shots.Shot(path, 32, lambda: list(self.loose), 9)
                small.setParent(chip)
                small.move(5, 5)
                chip.bare = True
            self.tray.addWidget(chip)

    def act(self, key):
        if self.loading == key:
            return self.work.cancel()
        if key in self.queue:   # повторное нажатие убирает модель из очереди
            self.queue.remove(key)
            self.panel.build()
            return
        mark = self.state(key)["mark"]
        if self.models.path(key) and not (mark == shelf.UPDATE and self.peeking_update(key)):
            self.choose(key)
            self.panel.hide()
            return self.input.setFocus()
        if mark == shelf.GONE:
            return self.box.say("Этой модели на сервере больше нет")
        if self.work.running and not self.loading:
            return self.box.say("Сначала дождись конца работы")
        model = catalog.find(key) or media.find(key)
        if store.fit(model["gb"], self.ram) == "no" and not self.models.partial(key):
            sure.Ask(self.window(), "Памяти маловато",
                     f"{model['name']} вряд ли запустится. Всё равно скачать {size_text(catalog.disk(model) if 'repo' in model else model['gb'])}?",
                     yes="Скачать", no="Не надо", on_yes=lambda: self.begin_download(key),
                     danger=False)
            return
        self.begin_download(key)

    def begin_download(self, key):
        if self.work.running:   # уже что-то качается: эту скачаем следом, по очереди
            if key != self.loading and key not in self.queue:
                self.queue.append(key)
            self.panel.build()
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
        if self.server.uses(self.models.place(key)):
            self.server.let_go()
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
            soon = self.wake_model(key)             # только что скачали: значит, сейчас спросят
            self.box.say(f"{name} скачана" + (", готовлю к первому вопросу" if soon else ""))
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
        if self.queue:   # очередь: следующая модель сразу после этой, даже если эту остановили
            following = self.queue.pop(0)
            QTimer.singleShot(0, self, lambda: self.begin_download(following))

    def wake_model(self, key):
        """Поднять модель в память и дать ей прочитать наставления, не дожидаясь вопроса."""
        model = catalog.find(key)
        path = self.models.path(key) if model else None
        if not path or key != self.model or store.fit(model["gb"], self.ram) == "no":
            return False
        self.server.warm(path)
        self.rest()
        return True

    def remove_model(self, key):
        warning = "\n\nОсторожно: на сервере её больше нет, скачать снова не получится." \
            if self.state(key)["mark"] == shelf.GONE else ""
        sure.Ask(self.window(), "Удалить модель?",
                 "Файлы этой модели исчезнут с диска." + warning.replace("\n\nОсторожно: ", " Осторожно: "),
                 on_yes=lambda: self.drop_model(key))

    def drop_model(self, key):
        if self.server.uses(self.models.place(key)):
            if self.reply.running:
                return self.box.say("Модель сейчас отвечает")
            self.server.let_go()
        self.models.remove(key)
        self.panel.build()
        self.sync()

    # --- модели прошлых версий ---------------------------------------------------------
    def check_legacy(self, trouble=""):
        """Лежат модели прошлых версий: LOVI AI просит их удалить и без этого дальше не пускает.
        Сами ничего не стираем: только по кнопке."""
        if not self.isVisible() or self.asking is not None and isValid(self.asking) and not self.asking.isHidden():
            return
        old = self.models.legacy()
        if not old:
            return
        after = f"{self.starter_name()} · {self.starter_size()}" if not self.ready_models() and not self.quiet else ""
        self.panel.hide()
        self.asking = retire.Retire(self, old, heaviness, after, trouble, on_yes=self.drop_legacy, on_no=self.box.back)

    def drop_legacy(self):
        for key, _, _ in self.models.legacy():
            if self.server.uses(self.models.place(key)):
                self.server.let_go()
            self.models.remove(key)
        if self.models.legacy():     # файл занят другой программой: просим ещё раз
            return self.check_legacy("Не всё удалилось: перезапусти LOVI и попробуй снова")
        self.sync()
        self.box.say("Старые модели удалены")
        if not self.ready_models():
            self.offer_models()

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

    def system_prompt(self):
        return SYSTEM

    def squeezing_shown(self, share):
        """Разговор сжимается: капсула над полем и кольцо живут вместе."""
        if self.squeeze.state != "run":
            self.squeeze.begin()
            self.ctx_ring.press(True)
        self.squeeze.tell(share)

    def squeezed(self, was, now):
        self.ctx_ring.set(now)
        self.ctx_ring.press(False)
        self.squeeze.end("Готово, суть сохранил", f"Память разговора: было {round(min(1, was) * 100)}%, стало {round(min(1, now) * 100)}%")

    def compress_now(self):
        """Нажали на кольцо памяти: начало разговора сжимается в конспект."""
        if self.reply.running or not self.model or not self.models.path(self.model):
            return
        upto = recap.cut(self.chat, force=True)
        if not upto:
            return self.status_line.setText("Сжимать пока нечего: разговор ещё короткий")
        if getattr(self, "squeezer", None) is None:
            self.squeezer = Work(self)
            self.squeezer.progress.connect(lambda share, _: self.squeezing_shown(share))

            def got(result, error, stopped):
                if result and not error and not stopped:
                    chat, upto_, text = self.squeezing
                    was = recap.usage(chat)
                    recap.keep(chat, upto_, text)
                    self.save_chats()
                    self.squeezed(was, recap.usage(chat))
                else:
                    self.ctx_ring.press(False)
                    self.squeeze.end("Не получилось сжать", error or "Остановлено", False)
                self.sync()

            self.squeezer.finished.connect(lambda r, e, s: got(r, e, s))
        chat, server, path = self.chat, self.server, self.models.path(self.model)
        self.status_line.setText("")
        self.squeezing_shown(0.0)

        def job(progress, cancelled):
            server.await_warm(path, lambda *_: None, cancelled)
            server.start(path, lambda *_: None, cancelled)
            text = squash(server, chat, upto, progress, cancelled)
            self.squeezing = (chat, upto, text)
            return text

        self.squeezing = (chat, upto, "")
        self.squeezer.start(job)

    def keeper(self):
        """Фоновая подготовка LOVI AI из главного окна (в тестах её нет)."""
        return getattr(getattr(self.box, "host", None), "ai_keeper", None)

    def rest(self):
        """LOVI AI закончил дело: отсчёт до выгрузки модели начинается заново."""
        keeper = self.keeper()
        if keeper is None:
            return self.idle.start(IDLE * 1000)
        self.idle.stop()
        keeper.touch()

    def get_ready(self):
        """Открыли LOVI AI: модель тихо готовится в фоне, к первому вопросу уже в памяти."""
        keeper = self.keeper()
        if keeper is not None and self.isVisible():
            keeper.prepare()

    def unload(self):
        """Выгрузить модель. Ждать движок (до 13 секунд) — не в окне: иначе раздел замирает."""
        if self.reply.running:
            return
        server, was, page = self.server, self.server.model, self

        def job():
            server.cool()
            with server.lock:   # пока ждали, мог начаться новый ответ на той же модели
                if server.model == was and not page.reply.running:
                    server.stop()

        threading.Thread(target=job, daemon=True).start()
        self.unload_btn.hide()
        for wait in (400, 2500, 6000):
            QTimer.singleShot(wait, self, self.sync)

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
            appstore._write("llm_chat.json", self.chat)
        except OSError:
            pass
        if getattr(self, "drawer", None) is not None and self.drawer_open:
            self.show_history()

    def busy_talk(self):
        """Пока ответ пишется или инструмент работает, разговор не меняем."""
        if self.reply.running or self.task:
            self.box.say("Дождись ответа или нажми «Стоп»")
            return True
        return False

    def new_chat(self):
        if self.busy_talk():
            return
        self.close_history()
        self.chat = self.fresh_chat()
        self.save_chats()
        self.show_chat()
        self.input.setFocus()

    def open_chat(self, chat):
        if chat is not self.chat and self.busy_talk():
            return
        self.close_history()
        if chat is not self.chat:
            self.chat = chat
            self.save_chats()
            self.show_chat()

    def delete_chat(self, chat):
        if chat is self.chat and self.busy_talk():
            return
        at, was = self.chats.index(chat), chat is self.chat
        self.chats.remove(chat)
        self.toast.show_for(chat["title"], lambda: self.restore_chat(chat, at, was))
        if was:
            self.chat = self.fresh_chat()
        self.save_chats()
        if was:
            self.show_chat()

    def restore_chat(self, chat, at, was):
        self.chats.insert(at, chat)
        back = was and not self.chat["messages"] and not self.reply.running and not self.task
        if back:
            self.chat = chat
        self.save_chats()
        if back:
            self.show_chat()

    def rename_chat(self, chat, name):
        if name:
            chat["title"] = name
        QTimer.singleShot(0, self, self.save_chats)

    def pin_chat(self, chat):
        chat["pin"] = not chat.get("pin")
        self.save_chats()

    def show_history(self):
        self.drawer.fill(self.chats, self.chat)

    def toggle_history(self):
        self.slide_history(not self.drawer_open)

    def close_history(self):
        if self.drawer_open:
            self.slide_history(False)

    def slide_history(self, opening):
        self.drawer_open = opening
        self.history_btn.set(on=opening)
        self.talk_parts()
        self.drawer_move.stop()
        self.drawer_move.setStartValue(float(self.drawer_share))
        self.drawer_move.setEndValue(1.0 if opening else 0.0)
        if opening:
            self.drawer.restyle_shelf(self.stack.styleSheet())
            self.show_history()
        self.place_drawer()
        self.slide.take(self.drawer)
        self.slide.step(self.drawer_share)
        self.slide.show()
        self.slide.raise_()
        self.drawer.hide()
        self.drawer_move.start()

    def drawer_step(self, share):
        self.drawer_share = float(share)
        self.slide.step(self.drawer_share)

    def drawer_rest(self):
        """Доехала: снимок меняем на живую полку."""
        self.drawer.setVisible(self.drawer_open)
        if self.drawer_open:
            self.drawer.raise_()
        self.slide.hide()

    def place_drawer(self):
        if getattr(self, "drawer", None) is None:
            return
        high = self.stack.height()
        side = history.WIDE
        top = self.stack.y() + 62
        self.drawer.setGeometry(history.GAP, top, side, high - 68)
        self.slide.setGeometry(0, top, side + history.GAP, high - 68)
        if self.toast.isVisible():
            self.toast.move((self.stack.width() - self.toast.width()) // 2,
                            high - self.toast.height() - 18)

    def mousePressEvent(self, event):
        self.close_history()   # нажали мимо списка разговоров
        super().mousePressEvent(event)

    def refuse_files(self):
        """Принесли файл, а модели нет: капсула дёргается и объясняет."""
        self.gate.nudge()
        self.box.say("Сначала скачай модель — тогда приму файл")

    def set_off(self):
        """Первая просьба: сфера с пустого экрана летит к месту ответа."""
        card = getattr(self, "hero", None)
        if card is None or not isValid(card) or not card.orb.isVisible() or card.orb.ghost or reduced_motion():
            return

        def landing():
            mini = getattr(self, "mini", None)
            if mini is not None:
                mini.ghost = True       # пока летит большая, маленькой ещё нет
            ready = mini is not None and mini.isVisible() and getattr(self, "mini_home", None) is not None
            return mini if ready else None

        voyage.Voyage(self, card.orb, landing)

    def clean(self, layout):
        if layout is self.feed and time.monotonic() - self.launched < 1.5:
            self.set_off()
        while layout.count():
            widget = layout.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()

    def show_chat(self):
        if self.editing and self.editing[0] != self.chat["id"]:
            self.cancel_edit()
        if getattr(self, "chooser", None) is not None:
            self.chooser.drop()
        self.clean(self.feed)
        self.older = self.older + 1 if hasattr(self, "older") else 1   # новый показ отменяет старую подгрузку
        everything = self.chat["messages"]
        recent = len(everything) - self.RECENT if len(everything) > self.RECENT + 6 else 0
        for message in everything[recent:]:
            self.place(self.make_message(message), fade=False)
        if recent:   # старые реплики достраиваем сверху порциями: длинная переписка открывается сразу
            QTimer.singleShot(0, lambda: self.fill_older(self.older, everything[:recent], 0))
        self.feed.setAlignment(Qt.AlignTop if self.chat["messages"] else Qt.Alignment())
        if not self.chat["messages"]:
            self.feed.addWidget(self.hello())
        self.status_line.setText("")
        self.stick = True
        self.sync()

    RECENT, BATCH = 24, 6

    def make_message(self, message):
        made = Message(message["role"], message.get("shown", message["content"]),
                       message.get("thought", ""), message.get("files", ""),
                       message.get("media"), self)
        if message["role"] == "user":
            made.show_pictures(message.get("paths"))
        return made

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

    # --- «Поток» ----------------------------------------------------------------
    def messages(self):
        shown = (self.feed.itemAt(i).widget() for i in range(self.feed.count()))
        return [w for w in shown if isinstance(w, Message)]

    def marks_soon(self, *_):
        if not getattr(self, "marking", False):
            self.marking = True
            QTimer.singleShot(0, self, self.place_marks)

    def place_marks(self):
        """Рой у последнего ответа, значки у него же и кнопка «вниз»."""
        self.marking = False
        self.float.hide()
        shown = self.messages()
        answers = [m for m in shown if m.role != "user"]
        for message in shown:
            latest = bool(answers) and message is answers[-1]
            if message.after is not None and message is not shown[-1]:
                message.drop_next()
            if message.latest != latest:
                message.latest = latest
                message.show_tools()
            elif latest:
                message.show_tools(message.underMouse())
        self.scroll.widget().update()
        bar = self.scroll.verticalScrollBar()
        view = self.scroll.viewport()
        low = view.mapTo(self, QPoint(0, view.height())).y()
        self.down.move(view.mapTo(self, QPoint(view.width() // 2, 0)).x() - 18, low - 44)
        self.down.setVisible(bool(self.chat["messages"]) and bar.maximum() - bar.value() > 90)
        mini = getattr(self, "mini", None)
        if mini is None or not mini.isVisible():
            return
        park = self.stack.y() + 6
        # новый ответ пока проявляется снимком: сам он спрятан, но место за ним уже есть
        there = bool(answers) and (answers[-1].isVisible() or answers[-1].sizePolicy().retainSizeWhenHidden() and answers[-1].height() > 30)
        if not there:
            self.mini_home = None
            return mini.move(8, park)
        spot = answers[-1].mapTo(self, QPoint(0, 0))
        left = self.scroll.widget().mapTo(self, QPoint(self.feed.contentsMargins().left(), 0)).x()
        y = spot.y() + 16 - mini.height() // 2
        # текст переложился (окно тянут, пришёл новый ответ) — рой доплывает; просто прокрутка — едет с текстом
        home = (answers[-1], y + bar.value())
        was, self.mini_home = getattr(self, "mini_home", None), home
        goal = max(park, min(y, low - mini.height()))
        if was is None or reduced_motion():
            self.mini_off = 0.0
        elif was != home or time.monotonic() - getattr(self, "pulled", 0.0) < .3:
            self.mini_off = float(mini.y() - goal)
        self.mini_goal = (max(0, left - mini.width() - 12), goal)
        self.swim_mini()

    def swim_mini(self):
        """Рой мягко догоняет своё место: по высоте, а по ширине стоит вровень с колонкой."""
        clock = getattr(self, "mini_clock", None)
        if clock is None:
            clock = self.mini_clock = QTimer(self)
            clock.setTimerType(Qt.PreciseTimer)
            pace.tune(clock)
            clock.timeout.connect(self.swim_step)
        x, y = self.mini_goal
        self.mini.move(x, round(y + self.mini_off))
        if abs(self.mini_off) > .5 and not clock.isActive():
            self.mini_stamp = time.monotonic()
            clock.start()

    def swim_step(self):
        now = time.monotonic()
        passed, self.mini_stamp = min(.05, now - self.mini_stamp), now
        self.mini_off *= math.exp(-passed * 11)
        if abs(self.mini_off) <= .5:
            self.mini_off = 0.0
            self.mini_clock.stop()
        self.swim_mini()

    def to_end(self):
        bar = self.scroll.verticalScrollBar()
        self.stick = True
        self.glide = QVariantAnimation(self)
        self.glide.setDuration(380)
        self.glide.setEasingCurve(QEasingCurve.OutCubic)
        self.glide.setStartValue(bar.value())
        self.glide.setEndValue(bar.maximum())
        self.glide.valueChanged.connect(lambda v: bar.setValue(int(v)))
        self.glide.start()

    def answer_again(self, message):
        """«Другой вариант»: переспрашиваем реплику, после которой стоит этот ответ."""
        before = None
        for other in self.messages():
            if other is message:
                break
            if other.role == "user":
                before = other
        if before is not None:
            self.ask_again(before)

    def offer_quote(self, view, point):
        self.picked_text = view.textCursor().selectedText().replace("\u2029", "\n").strip()
        if self.picked_text:
            self.float.open_at(self.mapFromGlobal(point))
        else:
            self.float.hide()

    def quote_ask(self):
        self.float.hide()
        self.set_quote(self.picked_text[:600])
        self.input.setFocus()

    def quote_copy(self):
        QGuiApplication.clipboard().setText(self.picked_text)
        self.float.hide()

    def set_quote(self, text=""):
        self.cite.set(text)

    def fly_in(self, message):
        """Своя реплика вылетает из поля ввода и встаёт на место."""
        if not self.isVisible() or not isValid(message) or not self.dock.isVisible():
            return
        bar = self.scroll.verticalScrollBar()
        bar.setValue(bar.maximum())
        height = message.text.geometry().bottom() + 12 if message.bar else message.height()
        target = QRect(message.mapTo(self, QPoint(0, 0)), QSize(message.width(), height))
        start = QRect(self.dock.mapTo(self, QPoint(0, 0)), QSize(self.dock.width(), 62))
        if target.width() < 20:
            return
        shot = flow.snapshot(self, message)
        view = self.scroll.viewport()
        seen = QRect(view.mapTo(self, QPoint(0, 0)), view.size())
        flow.keep_room(message)     # место в ленте за ней, а рисует её пока призрак
        message.hide()

        def land():
            if isValid(message):
                message.show()

        field = "#000000" if QColor(T["bg"]).lightness() < 128 else T["card"]
        flow.Fly(self, shot, start, target, seen, field, land)

    def place(self, message, at=-1, fade=True):
        """Свои реплики справа, ответы слева. at — куда вставить (по умолчанию в конец).
        fade — новая плашка мягко проявляется, а не выскакивает разом."""
        message.equip(self)
        if message.role == "user" and fade and self.chat["messages"] and message.album is None:
            message.show_pictures(self.chat["messages"][-1].get("paths"))
        if message.page is None:
            message.page = self
        if at < 0:
            self.marks_soon()
            if message.role == "user" and time.monotonic() - self.launched < 1.5:
                self.launched = 0.0
                self.set_quote("")
                QTimer.singleShot(30, self, lambda: self.fly_in(message))
                fade = False   # своя реплика прилетает из поля ввода
            if fade and self.isVisible():
                if message.made or message.role != "user" and message.content:   # пустой ответ оживает сам
                    flow.arrive(self, self.scroll, message)
            if message.role == "user":
                self.saying = message
            else:
                self.send_words(message)
        if message.role == "user":
            message.size_own()
            self.feed.insertWidget(at, message, 0, Qt.AlignRight)
        elif message.made:
            self.feed.insertWidget(at, message, 0, Qt.AlignLeft)
        else:
            self.feed.insertWidget(at, message)
        return message

    def send_words(self, message):
        """Слова просьбы улетают в карточку, которая по ней появилась."""
        steps, self.flying = getattr(self, "flying", None), None
        mine, self.saying = getattr(self, "saying", None), None
        card = message.plaque or getattr(message, "card", None)
        if not steps or mine is None or card is None or not self.isVisible() or reduced_motion():
            return
        question = mine.content

        def go():       # своя реплика уже села на место
            if isValid(mine) and isValid(card) and card.isVisible():
                flight.launch(self, mine, card, question, steps)

        QTimer.singleShot(560, self, go)

    def warm_up(self):
        """Человек печатает вопрос: модель грузим сразу, чтобы потом не ждать."""
        text = self.input.toPlainText().strip()
        if (not text or not self.isVisible() or not self.model or self.reply.running
                or self.work.running or skills.understand(text, self.paths + self.loose)
                or route.guess(text, self.paths + self.loose or self.earlier_files())[0]):
            return
        path = self.models.path(self.model)
        if path:
            self.server.warm(path)
            self.rest()

    def scrolled(self, value):
        self.stick = not self.scroll.rising() and value >= self.scroll.verticalScrollBar().maximum() - 24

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

    def look_ahead(self):
        """Человек пишет: сразу показываем, каким инструментом это будет сделано."""
        said = self.input.toPlainText()
        files = self.paths + self.loose
        if skills.URL.search(said):
            engine_preload()                    # загрузчик читается с диска, пока дописывают просьбу, а не при «отправить»
        found = None
        if self.isVisible() and not self.gate.locked and not self.reply.running and not self.editing and self.slash.isHidden():
            known = files or ([] if skills.URL.search(said) else self.earlier_files())
            found = ahead.read(said, known)
            if found and known and found["steps"] and skills.SKILLS[found["steps"][0][0]].need_files:
                found["file"] = ahead.named_file(known)
        words = [w for w, _ in flight.pieces(said, found["steps"])] if found and found["steps"] else []
        self.input.mark(words)
        if found or self.ahead.goal:
            at = self.dock.mapTo(self.stack, QPoint(0, 0))
            self.ahead.show_for(found, at.x() + 6, at.y())

    def slash_chosen(self, name, text):
        if name in (slash.ADD, slash.DROP):
            self.input.clear()
            return self.slash_add() if name == slash.ADD else self.slash_drop()
        self.type_in(text)

    def slash_add(self):
        name, ok = sheet.text(self.window(), "Своя заготовка", "Имя без «/»", yes="Дальше")
        if not ok or not name.strip():
            return
        text, ok = sheet.lines(self.window(), "Своя заготовка",
                               "Что подставлять в поле")
        if ok:
            try:
                self.box.say("Готово: набери /" + slash.save(name, text))
            except (OSError, ValueError) as error:
                self.box.say(f"Не сохранил: {error}")

    def slash_drop(self):
        names = [name for name, _ in slash.mine()]
        name, ok = sheet.item(self.window(), "Убрать заготовку", "Какую убрать?", names)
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
        if self.gate.locked:
            return False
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

    def start_listening(self, granted):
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
        self.input.setReadOnly(on)   # слова пишутся в поле сами, руками в это время не правим
        if on:
            self.sky.setGeometry(self.rect())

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
        if text:
            self.put_input(f"{self.dict_before} {text}".strip())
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
        self.window().winId()   # окну нужен системный двойник, клавиши приходят сначала ему
        self.window().windowHandle().installEventFilter(self.typer)
        call = getattr(self, "call", None)
        if call is not None and getattr(call, "mini", None) is not None and call.mini.isVisible():
            call.mini.leave()
        super().showEvent(event)
        QTimer.singleShot(700, self, self.get_ready)   # после того как экран доехал
        QTimer.singleShot(700, self, self.check_legacy)

    def hideEvent(self, event):
        if getattr(self, "chooser", None) is not None:
            self.chooser.drop()
        if getattr(self, "typer", None) is not None:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.removeEventFilter(self.typer)
            self.slash.hide()
        ears_ = getattr(self, "ears", None)  # прячется ещё до сборки
        call = getattr(self, "call", None)
        if not event.spontaneous() and call is not None and call.clock.isActive():
            call.mini.appear()  # созвон идёт дальше: Рой уменьшается и улетает в шапку
        if not event.spontaneous() and ears_ and ears_.listening:
            self.stop_hearing()
        elif not event.spontaneous() and ears_ and not self.box.host.settings.get("dictate_on"):
            self.forget_ears.start()    # ушли из LOVI AI: модель речи тоже не держим вечно
        super().hideEvent(event)

    def press_send(self):
        if self.ears.listening:
            return self.listen()
        if self.reply.running:
            self.reply.cancel()
        else:
            self.send()

    def send(self):
        self.ahead_timer.stop()
        self.ahead.drop()
        question = self.input.toPlainText().strip()
        files = self.paths + self.loose
        if question and not files and FRESH.match(question):   # «новый разговор»
            self.input.clear()
            return self.new_chat()
        if question and not files and CATALOG.search(question):   # «открой каталог моделей»
            self.input.clear()
            return self.open_models("text")
        self.launched = time.monotonic()
        self.float.hide()
        quoted = bool(self.cite.text and question)
        if quoted:   # вопрос о выделенном: цитата идёт вместе с ним
            question = "> " + " ".join(self.cite.text.split()) + "\n\n" + question
        if question and not files and self.chat["messages"] and notebook.NOT_THAT.match(question.lower()):
            self.input.clear()
            return self.missed()
        self.rewind(question)
        if question and nocode.task(question):      # задание виджета или персонажа для большого ИИ
            return self.say_fixed("Задание для ИИ", nocode.TASK)
        if self.wants_words(question, files):
            return
        if not question and not self.attached:
            torrents = [p for p in self.loose if p.lower().endswith(".torrent")]
            if torrents:     # приложили .torrent без слов — сразу «что скачать»
                return self.run_steps("Добавь торрент", [("torrent_status", {"source": torrents[0]})])
            if self.loose:
                self.status_line.setText("Напиши, что сделать с файлом: «убери голос», "
                                         "«сожми», «конвертируй в mp3»…")
            return
        if question and files and self.wants_ocr(question, files):
            return
        self.panel.hide()
        document = docs.wanted(question, bool(files)) if question else None
        if document and document[1]:
            if self.last_answer():
                return self.save_answer(question, document[0])
            if self.earlier_files():  # «переведи в pdf» после файла — это конвертация
                document = None
        chained = []
        if question and (skills.URL.search(question) or skills.IN_WORD.search(question)):
            # несколько действий («достань текст и положи в Word») важнее разбора «в Word»
            chained = skills.understand(question, files)
            if any(key == "transcribe" for key, _ in chained):
                document = None
        link = web.wanted(question) if not files and not document and not chained else ""
        if link and web.is_video(link):
            self.status_line.setText("Видео по ссылке не пересказываю: скачай его и попроси "
                                     "«расшифруй кратко».")
            return
        if question and not document and not link:
            # со ссылкой в сообщении прошлые файлы ни при чём: иначе после первой же
            # загрузки или QR следующая ссылка переставала пониматься
            known = files or ([] if skills.URL.search(question) else self.earlier_files())
            if not files and not quoted and self.notes_change(question):
                return
            tool = "" if files or quoted or skills.understand(question, []) else toolbook.named(question)
            if tool:
                return self.tool_here(question, tool)
            steps = [] if quoted or route.talk(question) else skills.understand(question, known)
            if not steps and not quoted:     # правила не узнали — ищем по смыслу
                mode, found = route.guess(question, known)
                if mode == "ask":
                    return self.which_here(question, found)
                steps = found
            wish = self.wants_notes(question, files, known, steps)
            if wish:
                return self.notes_here(question, *wish)
            if steps:
                if self.hint_first(question, steps):
                    return
                return self.run_steps(question, steps)
        if question and not files and not document and nocode.asked(question):
            return self.say_fixed(question, nocode.WORDS)
        path = self.models.path(self.model) if self.model else None
        if not path:
            self.status_line.setText("Сначала скачай модель для текста.")
            return self.open_models("text")
        if question and not files and not self.attached and not document and not link \
                and self.hint_first(question, None):
            return
        names = [name for name, _ in self.attached] + [os.path.basename(p) for p in self.loose]
        files = "  ".join("📎 " + name for name in names)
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
        # файл в разговоре — действия под рукой при любой фразе; раз выданы, остаются до конца
        # разговора: описания стоят в самом начале, и их перемена заставляла бы читать всё заново
        beside = self.paths + self.loose or self.earlier_files()
        tools = None
        if not document and not link and (beside or self.chat.get("acts") or skills.URL.search(question)
                                          or ACTIONISH.search(question) or self.wants_edit(question)):
            tools = skills.schemas()
            self.chat["acts"] = True
            self.chat["kit"] = kit = route.kit(question, beside, self.chat.get("kit") or ())
        message["now"] = device.note()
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
        memo = guides.context(question, lambda key: bool(self.models.path(key)))
        guide = "\n\n".join(filter(None, (memos.context(question), switches.context(self.box.host, question),
                                       notebook.context(self.box.host, question))))
        # Начало у всех вопросов одинаковое: прочитав его раз, модель дальше берёт готовое. Всё, что
        # зависит от вопроса (памятки, вид документа), едет вместе с последней репликой.
        prompt, called = self.system_prompt(), skills.IN_CHAT if tools else ""
        system = "\n\n".join(filter(None, (prompt, skills.ABOUT, called, TABLES)))
        ending = docs.instruction(document[0]).strip() if document else ""
        extra = "\n\n".join(filter(None, (memo, guide, ending)))
        # процессору полные указания — минуты чтения: даём выжимку, каталог только к вопросу о LOVI
        brief = "\n\n".join(filter(None, (persona.BRIEF, skills.IN_CHAT if tools else "")))
        about = skills.BRIEF if tools or skills.ASKS_LOVI.search(question) else ""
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
            recap.set_room(getattr(server, "ctx", engine.CONTEXT * 2))
            upto = recap.cut(chat)
            if upto:
                recap.keep(chat, upto, squash(server, chat, upto, progress, cancelled))
                if cancelled():
                    raise Cancelled()
            progress(1.0, reading_words(0))
            note = recap.note(chat)
            lean = not server.slow and warmup.tight(getattr(server, "ctx", engine.CONTEXT * 2))
            given = brief if server.slow else system
            if lean:    # памяти мало: характер тот же, каталог короткий, действия только подходящие
                given = "\n\n".join(filter(None, (prompt, skills.BRIEF, called, TABLES)))
            server.reading = lambda share: progress(1.0, reading_words(share))
            history = [{"role": "system", "content": given + ("\n\n" + note if note else "")}] \
                + with_help(spoken(chat["messages"][recap.start(chat):]),
                            "\n\n".join(filter(None, (about if server.slow else "", extra))))
            if tools:
                offer = tools
                if server.slow:
                    offer = [skills.SKILLS[key].schema() for key in kit] or None
                elif lean and tools:    # «открыть инструмент» есть всегда: им чат дотянется до любого
                    names = route.kit(question, beside, kit, most=12)
                    offer = [skills.SKILLS[key].schema() for key in names] + [skills.OPEN.schema()]
                result = server.chat(history, think, emit, cancelled, tools=offer)
            else:
                result = server.chat(history, think, emit, cancelled)
            if cancelled():
                raise Cancelled()
            calls = list(getattr(server, "calls", ())) if tools else []
            if calls:   # кривые настройки правим сами, а если нельзя — один раз переспрашиваем модель
                calls = callcheck.ask(server, history, calls, think, emit, cancelled, offer)
            return (*result, calls)

        self.reply.start(job)
        self.save_chats()
        self.flush.setInterval(90)
        self.flush.start()
        self.status_line.setText("")
        self.sync()

    # --- текст с картинки ------------------------------------------------------------
    OCR_ASK = re.compile(r"текст|распозна|\bocr\b|оцр|транскриб|перепиш|списа|прочита|"
                         r"что написано|вытащи|скопируй|text|transcri|extract", re.I)
    CODE_ASK = re.compile(r"\bqr\b|кьюар|куар|кюар|зашит", re.I)
    PICTURE = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")

    # --- текст и QR с приложенной картинки ---
    def screen_ask(self, question="Прочитай картинку", image=""):
        """Реплика человека в разговоре перед чтением картинки."""
        self.panel.hide()
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = question.splitlines()[0][:60]
        name = "📎 " + os.path.basename(image) if image else ""
        self.chat["messages"].append({"role": "user", "content": question, "shown": question,
                                      **({"files": name, "paths": [image]} if image else {})})
        self.place(Message("user", question, "", name))
        self.input.clear()
        self.attached, self.paths, self.loose = [], [], []
        self.stick = True
        self.screen_for = self.chat["id"]
        self.save_chats()

    def screen_reply(self, text, codes, image=None, error=""):
        """Прочитанное ложится ответом в разговор: дальше о нём можно спрашивать."""
        self.status_line.setText("")
        if self.chat["id"] != getattr(self, "screen_for", None):
            return   # пока читали, открыли другой разговор: чужой ответ туда не кладём
        if image is not None and self.chat["messages"]:
            try:   # сам снимок остаётся при вопросе: его можно сжать, переслать, убрать фон
                folder = os.path.join(self.out_folder(), "Захваты")
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, f"экран-{time.strftime('%Y%m%d-%H%M%S')}.png")
                if image.save(path, "PNG"):
                    self.chat["messages"][-1]["paths"] = [path]
            except OSError:
                pass
        parts = []
        if error:
            parts.append(error[:1].upper() + error[1:])
        elif text is None:
            parts.append("Отменил.")
        else:
            if text:
                parts.append("```\n" + text.replace("```", "ʼʼʼ") + "\n```")
            for raw in codes:
                kind, rows, _ = screenengine.explain(raw)
                lines = "\n".join(f"{a}: {b}" for a, b in rows).replace("```", "ʼʼʼ")
                parts.append(f"**В QR-коде: {kind}**\n```\n{lines}\n```")
            if not parts:
                parts.append("Текста тут не нашёл. Попробуй картинку покрупнее.")
        answer = "\n\n".join(parts)
        self.chat["messages"].append({"role": "assistant", "content": answer})
        self.place(Message("assistant", answer, page=self))
        self.stick = True
        self.save_chats()
        self.sync()

    def wants_ocr(self, question, files):
        images = [p for p in files if p.lower().endswith(self.PICTURE) and os.path.isfile(p)]
        code = self.CODE_ASK.search(question)
        if not images or not (code or self.OCR_ASK.search(question)):
            return False
        self.screen_ask(question, images[0])     # читает быстрый движок, «Точнее» — LOVI AI с «глазом»
        screentext.shared(self.box.host).read(images[0], self.screen_reply)
        return True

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

    def wants_edit(self, question):
        """«Исправь ошибки», «добавь столбец» про документ или таблицу: модели нужен инструмент правки."""
        fits = skills.SKILLS["edit_document"].fits
        return bool(EDITISH.search(question)) and any(map(fits, self.paths or self.earlier_files()))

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

    def run_steps(self, question, steps, asked=True, using=None, planned=False):
        """steps: [(действие, настройки)]. asked=False: вопрос уже в разговоре (позвала модель)."""
        steps = skills.renamed(steps)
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
        steps = [(key, args) for key, args in steps if (key in skills.SKILLS or key == "open_tool")]
        steps = [(key, args) for key, args in steps
                 if key != "download" or str(args.get("url", "")) in said]
        steps, fixes = skills.tidy(steps, attached or earlier)
        self.flying = steps if asked else None
        self.last_did = [key for key, _ in steps]
        phone = [key == "to_phone" or (key == "open_tool" and args.get("tool") == "phone")
                 for key, args in steps]
        steps = [step for step, mine in zip(steps, phone) if not mine]
        if any(phone) and not steps:
            return self.bridge_here(attached or earlier)
        if len(steps) > 1:   # плашки, которыми управляет человек, в цепочку не встают
            plain = [s for s in steps if s[0] not in ("play_music", "torrent_status", "trim_card", "track_card", "switch")]
            steps = plain or steps[:1]
        if len(steps) > 1 and not planned and all(key in skills.SKILLS for key, _ in steps):
            return self.plan_offer(steps, attached or earlier, any(phone))
        if len(steps) == 1 and steps[0][0] == "erase_object" and not steps[0][1].get("mask"):
            photos = skills.inputs("erase_object", (attached, earlier))
            if photos:
                return self.erase_here(photos[0], str(steps[0][1].get("what") or ""))
        if len(steps) == 1 and steps[0][0] in ("analyze_audio", "piano_notes") \
                and not steps[0][1].get("chosen"):
            sound = self.notes_files(skills.inputs("analyze_audio", (attached, earlier)))
            if sound:
                said = next((m.get("shown", "") for m in reversed(self.chat["messages"])
                             if m["role"] == "user"), "")
                pick = notesjob.asked(said) or notesjob.asked(
                    "ноты" if steps[0][0] == "piano_notes" else "разбор трека")
                args = steps[0][1]
                if args.get("style") and notesjob.styles.style_of(args["style"]) != "pop":
                    pick.update(style=notesjob.styles.style_of(args["style"]), level=6)
                if args.get("strings") and not any((pick.get("band") or {}).values()):
                    pick["band"] = notesjob.band_asked(str(args["strings"])) or notesjob.strings.band_of(args["strings"])
                if pick.pop("sure", False) or pick["task"] in ("info", "chords"):   # «анализ песни» — сразу анализ, без вопросов
                    return self.notes_run(pick, sound[0])
                return self.add_note_step("task", pick, sound[0])
        if len(steps) == 1:
            key, args = steps[0]
            if key == "play_music":
                pools = (attached,) if args.get("where") else (attached, earlier)   # «из загрузок» — не прошлые треки
                return self.music_here(args, skills.inputs("play_music", pools))
            if key == "torrent_status":
                return self.torrent_here(args, attached or earlier, said)
            if key == "card_control":
                return self.card_control(args)
            if key == "switch":
                return self.switch_here(args, question)
            if key == "record_screen":
                if args:   # что снимать и со звуком ли — сказано: пульт сразу начинает отсчёт
                    return self.record_here(args)
                return self.lens_here("record", fresh=False)   # иначе выбирают на самом пульте
            if key == "open_tool" and args.get("tool") in ("webcam", "touchpad"):
                return self.lens_here("phone", mode="cam" if args["tool"] == "webcam" else "pad")
            if key == "trim" and not args.get("start") and not args.get("end"):
                key = "trim_card"
            if key in ("trim_card", "track_card", "photo_adjust"):
                found = skills.inputs(key, (attached, earlier))
                if found and (key != "photo_adjust" or len(found) == 1):
                    look = {}
                    if key == "photo_adjust":
                        neutral = photo.neutral()
                        look = {"look": {k: v for k, v in skills.look_from_args(args).items() if v != neutral[k]}}
                    return self.lens_here({"trim_card": "trim", "track_card": "track",
                                           "photo_adjust": "develop"}[key], found[:1], **look)
                if key != "photo_adjust":
                    return self.note_here("Пришли файл: перетащи его сюда или нажми «+».")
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
        if len(steps) == 1 and steps[0][0] == "metronome":
            return self.metro_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] == "tuner":
            return self.tuner_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] == "timer":
            return self.timer_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] == "hotkey":
            return self.hotkey_here(steps[0][1])
        if len(steps) == 1 and steps[0][0] in ("app_settings", "photo_show", "dictation"):
            key, args = steps[0]
            if key == "photo_show":
                return self.photo_show(args, skills.inputs("photo_show", (attached, earlier)))
            return self.settings_here(args) if key == "app_settings" else self.dictation_here(args)
        if len(steps) == 1 and steps[0][0] == "metro_song":
            songs = skills.inputs("metro_song", (attached, earlier))
            if songs:
                return self.metro_song_here(songs[0])
        opening = [args for key, args in steps if key == "open_tool"]
        if opening and len(steps) == 1 and toolbook.key_of(opening[0].get("tool")) in toolbook.BOOK:
            files = [p for p in attached or earlier if suits(toolbook.key_of(opening[0]["tool"]), p)]
            self.lens_here("tool", files[:20], tool=toolbook.key_of(opening[0]["tool"]), opened=True)
            return self.open_place(opening[0], attached or earlier)
        steps = [(key, args) for key, args in steps if key != "open_tool"]
        title = skills.SKILLS[steps[0][0]].title if steps else "Открываю"
        made = {"kind": "tool", "title": title, "state": "run", "files": [], "notes": [],
                "key": steps[0][0] if steps else ""}   # по ключу карточка берёт значок и итоговый заголовок
        if len(steps) == 1:      # работа видна на самом файле
            made["src"] = next(iter(skills.inputs(steps[0][0], (attached, earlier))), "")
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
            return self.open_place(args, attached or earlier)
        made["notes"].extend(fixes)
        if len(steps) > 1:   # цепочка: карточка «Нить» помнит план, чтобы повторить шаг
            made["plan"] = [[key, args] for key, args in steps]
            made["inputs"] = list(attached)
            made["phone"] = any(phone)
        made["trust"] = trust.of(steps)
        self.launch(made, steps, attached, earlier, any(phone))

    def launch(self, made, steps, attached, earlier, phone, offset=0):
        """Запуск шагов в фоне. offset: продолжаем цепочку с этого шага."""
        context = {"folder": self.out_folder(), "settings": dict(self.box.host.settings),
                   "store": self.models,
                   "notes": made["notes"], "analysis_home": self.notes_home(),
                   "offset": offset, "kept": list(made.get("files", [])) if offset else []}
        self.task = {"made": made, "began": time.monotonic(), "phone": phone,
                     "web": any(key == "download" for key, _ in steps)}
        self.idle.stop()

        # пока реплика летит и раскрывается карточка, тяжёлую работу не начинаем: она отбирает у окна кадры
        calm = time.monotonic() + (SETTLE if self.isVisible() and not reduced_motion() else 0.0)

        def job(progress, cancelled):
            while time.monotonic() < calm and not cancelled():
                time.sleep(.05)
            return skills.run_plan(steps, attached, earlier, context, progress, cancelled, made)

        self.reply.start(job)
        self.save_chats()
        self.sync()

    def chain_act(self, message, made, mode):
        """Шаг цепочки не вышел: повторить его, пропустить или остановиться на готовом."""
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        chain = made.get("chain") or []
        plan = made.get("plan") or []
        broken = next((i for i, entry in enumerate(chain) if entry.get("state") == "err"), -1)
        if broken < 0 or len(plan) != len(chain):
            return
        record = next((m for m in self.chat["messages"] if m.get("media") is made), None)
        if mode == "stop":
            chain[broken]["state"] = "stop"
            made.update(state="stop", error="")
            if record:
                record["content"] = "(остановлено, готовое из прошлых шагов в плашке)"
            message.plaque.show_made(made)
            self.save_chats()
            return self.sync()
        start = broken
        if mode == "skip":
            chain[broken]["state"] = "skip"
            start = broken + 1
        if record:   # итог допишет task_end, когда цепочка снова закончится
            self.chat["messages"].remove(record)
        for entry in chain[start:]:
            entry.update(state="wait", error="")
        made.update(state="run", error="")
        self.answer = message
        if start >= len(plan):   # пропустили последний шаг: всё, что можно, уже сделано
            made["time"] = made.get("time", "")
            return self.task_end(made, "done")
        message.plaque.show_made(made)
        inputs = [p for p in made.get("files", []) + made.get("inputs", []) if os.path.isfile(p)]
        steps = [(key, args) for key, args in plan[start:]]
        self.launch(made, steps, inputs, self.earlier_files(), bool(made.get("phone")), start)

    def plan_words(self):
        """Карандаш у плана: план правят обычной просьбой в поле ввода."""
        self.input.setFocus()
        self.status_line.setText("Напиши, что поменять в плане, и я соберу его заново")

    # --- задача из нескольких этапов ---------------------------------------------------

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

    def missed(self, message=None):
        """«Не то»: последняя просьба и что по ней сделали — в файл на этом компьютере."""
        said = [m for m in self.chat["messages"] if m["role"] == "user" and not notebook.NOT_THAT.match(m.get("content", "").lower())]
        if not said:
            return self.note_here("Пока нечего записывать.")
        asked = said[-1]
        if message is not None and message.content:      # кнопка под старым ответом: берём просьбу перед ним
            for n, one in enumerate(self.chat["messages"]):
                if one["role"] == "assistant" and one.get("content") == message.content:
                    asked = next((m for m in reversed(self.chat["messages"][:n]) if m["role"] == "user"), asked)
        did = (getattr(self, "last_did", None) if asked is said[-1] else None) or ["ответ текстом"]
        try:
            notebook.miss(asked.get("shown") or asked.get("content", ""), asked.get("paths", []), did)
        except OSError:
            return self.status_line.setText("Не получилось записать промах")
        self.status_line.setText("Записал промах в llm_misses.jsonl. Скажи иначе или нажми «Другой вариант»")

    def note_here(self, line):
        """Короткий ответ без плашки: что сделано или почему не вышло."""
        self.chat["messages"].append({"role": "assistant", "content": line})
        self.place(Message("assistant", line, page=self))
        self.stick = True
        self.save_chats()

    def settings_here(self, args):
        host, done = self.box.host, []
        theme = args.get("theme")
        if theme in ("light", "dark", "system"):
            host.set_theme(theme)
            done.append({"light": "Светлая тема", "dark": "Тёмная тема", "system": "Тема как в системе"}[theme])
        if args.get("tray") in ("on", "off"):
            on = args["tray"] == "on"
            if on and not host.tray_ready():
                done.append("В этой системе нет трея")
            else:
                switch = getattr(host, "tray_switch", None)
                if switch:
                    switch.setChecked(on)
                host.set_catch(on)
                done.append("Значок в трее включён" if on else "Значок в трее выключен")
        if args.get("folder") == "open":
            host.open_folder()
            done.append("Открыл папку загрузок")
        elif args.get("folder") == "change":
            host.open_target("settings")
            done.append("Открыл настройки: выбери папку в разделе «Загрузки»")
        if done and args.get("folder"):
            return self.note_here(". ".join(done))
        if done:
            self.note_here(". ".join(done))
        self.lens_here("settings")

    def switch_here(self, args, question):
        """Тумблер инструмента из чата. Камеру и клики включаем, только если инструмент назвал сам человек."""
        host, key, on = self.box.host, args.get("tool"), args.get("on") != "off"
        if not key:
            self.note_here(switches.report(host))
            return self.lens_here("switches")
        if key not in switches.TOOLS:
            return self.note_here("Такого тумблера у меня нет.")
        said = next((m.get("shown", "") for m in reversed(self.chat["messages"]) if m["role"] == "user"), question)
        if on and key in ("visor", "clicker") and not switches.named(key, said):
            return self.note_here(f"Чтобы включить {switches.TOOLS[key][0]}, напиши это прямо.")
        if key == "locker" and args.get("on") == "show":
            return self.lens_here("locker")
        self.note_here(switches.flip(host, key, on))
        if key == "locker" and on:
            self.lens_here("locker")

    def dictation_here(self, args):
        from ..dictate import keys
        host, action = self.box.host, args.get("action")
        key = args.get("key")
        done = []
        if key in keys.COMBOS:
            host.dictate.put("dictate_key", key)
            done.append(f"Клавиша диктовки: {keys.COMBOS[key][0]}")
        if action in ("on", "off"):
            works = host.dictate.enable(action == "on")
            done.append("Диктовка выключена" if action == "off" else
                        "Диктовка включена" if works else
                        "Диктовку отметил включённой, но клавиша не отвечает: проверь её настройки")
        if action == "open" or not done:
            host.open_target("dictate")
        if done:
            self.note_here(". ".join(done))
        self.lens_here("dictate")

    def photo_show(self, args, photos):
        action = args.get("action")
        if action == "compare":
            if len(photos) < 2:
                return self.note_here("Для сравнения пришли два фото.")
            self.compare(photos[0], photos[1])
            return self.note_here("Открыл сравнение двух фото.")
        if action == "slideshow" and not photos:
            folder = QFileDialog.getExistingDirectory(self.window(), "Из какой папки показать фото")
            if not folder:
                return self.note_here("Папку не выбрали.")
            photos = sorted(os.path.join(folder, n) for n in os.listdir(folder)
                            if os.path.splitext(n)[1].lower() in skills.PHOTO)
            if not photos:
                return self.note_here("В этой папке нет фото.")
        window = viewers.open_here(self.box.host, "photo", photos[0] if photos else None)
        if action == "slideshow" and photos and not window.slides.isActive():
            window.slideshow()
        self.note_here("Слайд-шоу запущено." if action == "slideshow" and photos else "Открыл Photo.")

    def hotkey_here(self, args):
        """«Создай сценарий…», «запусти рабочее место»: карточка HotKey. Собранное само не включается."""
        from ..hotkey import ready, service, words
        mine, asked = service.shared(self.window()), str(args.get("text") or "")
        act = args.get("act")
        if act == "run":
            one = words.named(asked, mine.all)
            if one is None:
                return self.note_here("Такого сценария нет. Скажи, что он должен делать, и я соберу.")
            mine.go(one)
            return self.note_here(f"Запустил «{one['name']}».")
        if act == "list":
            return self.lens_here("scripts")
        if act == "open":
            self.note_here("Открываю HotKey.")
            return self.box.open("hotkey")
        self.lens_here("hotkey", asked=asked, one=words.build(asked))

    def timer_here(self, args):
        """«Выключи комп через час»: ставит Timer. Время не названо — спрашивает; за минуту
        до отбоя таймер сам предупредит и даст отменить."""
        from ..timer import engine as clock
        timer = clock.shared(self.window())
        act, minutes = args.get("act"), args.get("minutes")

        def say(line, card=False):
            made = {"kind": "timer"} if card else None
            self.chat["messages"].append({"role": "assistant", "content": line,
                                          **({"media": made} if made else {})})
            self.place(Message("assistant", "" if card else line, made=made, page=self))
            self.stick = True
            self.save_chats()

        if act == "awake":
            from ..timer.dial import span as length
            wait = 60 if minutes is None else (
                min(clock.DURATIONS[:-1], key=lambda m: abs(m - minutes)) if minutes else 0)
            timer.set_awake(True, wait)
            if timer.problem:
                return say(timer.problem)
            return say("(Timer: компьютер не заснёт " + (length(wait) if wait else "пока ты не выключишь")
                       + ")", True)
        if act not in clock.ACTS:
            return say("Что сделать с компьютером: выключить, усыпить или перезагрузить? И через сколько минут?")
        clock_at = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(args.get("at") or ""))
        if clock_at or args.get("after"):
            if timer.running:
                timer.cancel()
            if clock_at:
                now = time.localtime()
                stamp = time.mktime((now.tm_year, now.tm_mon, now.tm_mday, int(clock_at[1]),
                                     int(clock_at[2]), 0, 0, 0, -1))
                timer.set_at(stamp)
                when, words = "at", f"в {int(clock_at[1]):02d}:{clock_at[2]}"
            else:
                when, words = "after", "после текущей задачи"
            if timer.start(act, when):
                return say(f"(Timer: {clock.ACTS[act][2].lower()} компьютер {words})", True)
            return say(timer.problem or "Таймер не запустился.")
        if not minutes:
            return say(f"Через сколько минут: {clock.ACTS[act][0].lower()} компьютер? Скажи, например: «через 40 минут».")
        timer.set_minutes(min(minutes, clock.LIMIT))
        if timer.start(act, "in"):
            say(f"(Timer: {clock.ACTS[act][2].lower()} компьютер через {min(minutes, clock.LIMIT)} мин)", True)
        else:
            say(timer.problem or "Таймер не запустился.")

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
        """«Выдели и залей»: Photo открывается на этом фото во вкладке «Убрать»; если названо,
        что убрать, оно выделяется само, а человеку остаётся нажать на искру."""
        host = self.box.host
        made = {"kind": "tool", "title": "Открываю заливку", "state": "run", "files": [], "notes": []}
        self.answer = self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        host.open_target("photo")
        page = getattr(host.tools, "page", None)
        if page is None or not hasattr(page, "fill"):
            return self.task_end(made, "fail", error="Не получилось открыть Photo.")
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

    def tool_here(self, question, tool):
        """Инструмент просто назвали: показать его карточку, не гоняя модель."""
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = question.splitlines()[0][:60]
        self.chat["messages"].append({"role": "user", "content": question, "shown": question})
        self.place(Message("user", question))
        self.input.clear()
        self.lens_here("tool", tool=tool)

    def wish(self, words):
        """Готовая просьба с карточки инструмента: уходит в чат сразу; нужен файл, а его нет — попросим."""
        need = words.startswith(":file")
        words = words.removeprefix(":file").strip()
        if self.reply.running:
            return self.status_line.setText("Сначала закончу начатое")
        fits = not need or bool(skills.understand(words, self.paths + self.loose or self.earlier_files())
                                or route.guess(words, self.paths + self.loose or self.earlier_files())[0])
        self.input.setPlainText(words[:1].upper() + words[1:])
        if fits:
            return self.send()
        self.input.setFocus()
        self.input.moveCursor(QTextCursor.End)
        self.status_line.setText("Приложи файл: перетащи его сюда или нажми «+»")

    def lens_here(self, card, files=(), **extra):
        """Живая плашка в разговоре. Запоминаются только пути и настройки."""
        made = {"kind": "lens", "card": card, "fresh": True,
                "files": [p for p in files if os.path.isfile(p)], **extra}
        names = ", ".join(map(os.path.basename, made["files"][:5]))
        words = {"player": "плеер", "torrent": "загрузки торрента", "record": "запись экрана",
                 "phone": "телефон", "trim": "обрезка", "develop": "проявка фото",
                 "track": "паспорт трека", "settings": "настройки LOVI", "dictate": "диктовка везде", "hotkey": "сценарий HotKey",
                 "switches": "тумблеры инструментов", "locker": "Locker", "scripts": "сценарии",
                 "tool": ("открыл инструмент " if extra.get("opened") else "карточка инструмента ")
                 + skills.PLACES.get(extra.get("tool"), "")}[card]
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": f"(плашка: {words}. {names})".replace(". )", ")")})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.sync()

    def torrent_here(self, args, files, said=""):
        """Плашка торрента под просьбу. Ссылку берём только из слов человека, файл — из приложенных."""
        source, make = str(args.get("source", "")), str(args.get("make", ""))
        if source and not (source in said if source.startswith("magnet:") else source in files):
            source = ""
        if make not in files:
            make = ""
        if "limit" in args:
            service = self.box.host.start_torrents()
            if service:
                kb = max(0, int(args["limit"]))
                names = ("up_limit",) if args.get("up") else \
                    ("down_limit",) if kb else ("down_limit", "up_limit")
                for name in names:
                    service.engine.set(name, kb)
                return self.lens_here("torrent", panel="speed")
        extra = {"source": source} if source else {"make": make} if make else \
            {"panel": args["panel"]} if args.get("panel") in ("add", "files", "speed", "remove") else {}
        self.lens_here("torrent", **extra)

    def card_control(self, args):
        """«Пауза», «следующий трек», «стоп запись»: управляем тем, что уже идёт."""
        card, action = args.get("card", ""), args.get("action", "pause")
        host = self.box.host
        if card in ("", "record"):
            tool = host.tools.pages.get("record")
            state = tool.state if tool else "idle"
            if state == "wait" and action == "stop" and tool.overlay is not None:
                tool.overlay.finish(False)
                return self.note_here("Отсчёт отменил, запись не начиналась.")
            if state == "rec":
                if action == "stop":
                    tool.finish()
                    return self.note_here("Останавливаю запись: готовый файл появится на пульте.")
                paused = tool.reading()[2]
                if paused != (action == "pause"):
                    tool.toggle_pause()
                return self.note_here("Запись на паузе." if action == "pause" else "Пишу дальше.")
            if card == "record":
                return self.note_here("Запись сейчас не идёт.")
        if card == "torrent":
            service = host.start_torrents()
            resume = action == "resume"
            items = [i for i in (service.items if service else []) if not i.finished and bool(i.paused) == resume]
            for item in items:
                (service.engine.resume if resume else service.engine.pause)(item.key)
            if not items:
                return self.note_here("Нечего продолжать." if resume else "Сейчас ничего не качается.")
            service.refresh()
            return self.note_here(("Продолжил загрузки: " if resume else "Поставил на паузу, не удалил: ")
                                  + str(len(items)) + ".")
        players = [c for c in self.findChildren(cards.PlayerCard) if not c.isHidden() and c.files]
        playing = [c for c in players if c.player.playbackState() == QMediaPlayer.PlayingState]
        if not players:
            return self.note_here("Сейчас нечем управлять: плеер не открыт.")
        player = (playing or players)[-1]
        if action == "pause":
            player.hush()
            return self.note_here("Пауза.")
        if action in ("next", "prev"):
            player.step(1 if action == "next" else -1)
        if not playing or action == "resume":
            player.toggle(True)
        self.note_here("Играет: " + os.path.splitext(os.path.basename(player.files[player.at]))[0])

    def record_here(self, args):
        """«Запиши экран»: пульт прямо в чате; запись стартует сама (область выделяют руками)."""
        keep = self.box.host.settings
        sound = args.get("sound", "system")
        for key, value in (("record_mode", args["what"] if args.get("what") in ("area", "window") else "screen"),
                           ("record_system", sound in ("system", "both")),
                           ("record_mic", sound in ("mic", "both")),
                           ("record_wait", max(0, min(10, int(float(args.get("wait", 3) or 0)))))):
            keep[key] = value
        self.lens_here("record", what=keep["record_mode"])

    def music_here(self, args, files):
        """«Включи музыку»: приложенные треки, названная папка или выбор папки."""
        songs = [p for p in files if p.lower().endswith(skills.AUDIO)]
        if not songs:
            home = os.path.expanduser("~")
            folder = {"music": "Music", "downloads": "Downloads", "desktop": "Desktop"}.get(args.get("where"))
            folder = os.path.join(home, folder) if folder else \
                QFileDialog.getExistingDirectory(self.window(), "Из какой папки включить музыку")
            if not folder or not os.path.isdir(folder):
                return self.note_here("Папку не выбрали.")
            for base, inner, names in os.walk(folder):
                inner.sort()
                songs += [os.path.join(base, n) for n in sorted(names) if n.lower().endswith(skills.AUDIO)]
                if len(songs) >= 200:
                    break
            songs = songs[:200]
            if not songs:
                return self.note_here("В этой папке нет музыки.")
        self.lens_here("player", songs)

    def bridge_here(self, files):
        made = {"kind": "bridge", "files": [p for p in files if os.path.isfile(p)], "fresh": True}
        names = ", ".join(map(os.path.basename, made["files"]))
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": f"(открыт Drop в чате. {names})"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.sync()

    def erase_here(self, path, what=""):
        made = {"kind": "erase", "files": [path], "what": what[:60]}
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": "(жду, пока закрасят лишнее кистью на фото)"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.sync()

    # --- расшифровка записи в текст ------------------------------------------------
    def wants_words(self, question, attached):
        """Приложили запись и ждут текст (или просят расшифровать прошлую)."""
        pick = words.wanted(question)
        if not pick or skills.URL.search(question) or skills.IN_WORD.search(question):
            return False
        asked = words.ASKED.search(question) or words.SUBS.search(question) \
            and words.ORDER.search(question)
        if not (attached or question and asked):
            return False
        sound = self.notes_files(attached or self.earlier_files())
        if not sound:
            return False
        self.words_here(question, pick, sound[0])
        return True

    def words_here(self, question, pick, path):
        if self.reply.running:
            return self.box.say("Дождись ответа или нажми «Стоп»")
        absent = words.missing(self.models, pick["language"])
        if absent:
            sure.Ask(self.window(), "Нужны модели речи",
                     "Чтобы расшифровать запись, один раз скачаем модели распознавания: "
                     f"{' и '.join(words.SIZES[key] for key in absent)}.",
                     yes="Скачать", no="Отмена", on_yes=lambda: self.words_go(question, pick, path, absent),
                     danger=False)
            return
        self.words_go(question, pick, path, absent)

    def words_go(self, question, pick, path, absent):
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
        pick, sound = notesjob.asked(question), self.notes_files(known)
        ours = ("analyze_audio", "piano_notes") + (("convert", "sound", "voice_style") if pick and pick.get("sure") else ())
        if any(key not in ours for key, _ in steps):
            return None                      # «переделай в джаз» правила принимают за конвертер, а это ноты
        if not pick or not sound:
            return None
        if not attached and not re.search(
                r"(сдела|напиши|дай|покажи|разбери|проанализируй|определи|сними|собери|выпиши|передел|перелож|аранжир|добав|хочу)",
                question, re.I):
            return None  # вопрос о прошлом результате: пусть отвечает модель
        return pick, sound

    def notes_change(self, question):
        """Правка словами к последним нотам в разговоре: «теперь в джазе», «добавь скрипку», «открой в редакторе»."""
        last = next((m.get("media") or {} for m in reversed(self.chat["messages"]) if m["role"] == "assistant"), {})
        if last.get("kind") != "notes" or last.get("step") != "result":
            return False
        edit = notesjob.to_editor(question) and os.path.isfile(last["out"].get("notes", ""))
        pick = None if edit else notesjob.changed(question, last["pick"])
        if not edit and not pick:
            return False
        if self.reply.running:
            self.box.say("Дождись ответа или нажми «Стоп»")
            return True
        self.input.clear()
        if edit:                                     # просто открывается: отвечать тут нечего
            self.notes_open(last, "editor")
            return True
        self.chat["messages"].append({"role": "user", "content": question, "shown": question})
        self.place(Message("user", question))
        self.notes_run(pick, last["src"])
        return True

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
        if pick.pop("sure", False):
            return self.notes_run(pick, files[0])
        self.add_note_step("task", pick, files[0])

    def add_note(self, made, content):
        self.chat["messages"].append({"role": "assistant", "media": made, "content": content})
        message = self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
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
            pick.update(level=5, style="pop")
        elif key in ("quartet", "nostrings"):
            pick["band"] = notesjob.strings.band_of("quartet" if key == "quartet" else "none")
        elif key in ("jazz", "pop"):
            pick.update(style=key, level=6)
        elif key == "down":
            pick["shift"] -= 2
        elif key == "chords":
            pick["task"] = "chords"
        elif key == "relisten":
            return self.add_note_step("net", pick, path)      # три нейросети: пусть выберет человек
        self.notes_run(pick, path)

    def notes_open(self, made, what):
        if what == "analysis":
            return self.open_place({"tool": "analysis"}, [made["src"]])
        if what == "editor":
            from ..notation.model import Score
            try:
                with open(made["out"]["notes"], encoding="utf-8") as source:
                    score = Score.parse(source.read())
            except (OSError, ValueError, KeyError):
                return self.box.say("Эти ноты больше не открыть: сделай их заново")
            from ..notation import warm
            warm.finish()
            tools = self.box.host.tools
            self.open_place({"tool": "notes"}, [])
            if tools.page is not None and tools.page.key == "notes":
                tools.page.take(score, made["src"])
            return
        if os.path.isfile(what) and not QDesktopServices.openUrl(QUrl.fromLocalFile(what)):
            self.box.say("Нечем открыть этот файл: для правки нот поставь MuseScore")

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
        if notesjob.needs_ears(pick) and pick["net"] in ("piano", "song") and self.server.alive:
            self.server.let_go()  # нейросети рояля нужна память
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
                    level = notesjob.kind(pick)
                    data["options"] = engrave.Options(
                        title=title, subtitle=" · ".join(x for x in (artist, level) if x))
                    data["xml"] = musicxml.write(score)
                    from ..notation.model import from_arranged
                    data["notes"] = from_arranged(score, title, artist).dump()
                    data["pages"] = engrave.layout(data["xml"], data["options"])
                    data["wav"] = notesjob.sound(
                        score, cache, lambda v: progress(.94 + .05 * v, "Собираю ансамбль" if score.strings else "Настраиваю рояль"),
                        cancelled)
            return data

        self.reply.start(job)
        self.save_chats()
        self.sync()

    def notes_files_out(self, pick, path, data):
        """Сложить PDF, MIDI и тексты в «LOVI AI», первый лист — картинкой для карточки."""
        folder, cache = str(self.out_folder()), self.notes_cache()
        stem, name = songname.tidy(os.path.splitext(os.path.basename(path))[0]), songname.short(path)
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
            if data.get("notes"):                    # эти же ноты для «Нотного редактора»
                out["notes"] = os.path.splitext(data["wav"])[0] + ".lovinotes"
                with open(out["notes"], "w", encoding="utf-8") as file:
                    file.write(data["notes"])
        if data.get("midi"):
            write("midi", "ноты", "mid", data["midi"])
        if data.get("xml"):
            write("xml", "ноты", "musicxml", data["xml"])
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
        self.add_note(made, notesjob.told(pick, info, songname.short(path)))

    # --- 3D-объекты ------------------------------------------------------------------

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
        flow.part(self, self.scroll, message)      # следующая карточка вырастет из этой
        self.feed.removeWidget(message)
        message.hide()
        message.deleteLater()

    def plan_offer(self, steps, files, phone):
        """Цепочка из нескольких шагов: сначала плашка с планом, лишние шаги можно снять."""
        rows = [forms.row("steps", "Шаги", [(str(i), f"{i + 1}. {skills.SKILLS[key].title}")
                                             for i, (key, _) in enumerate(steps)], many=True)]
        rows[0]["pick"] = list(range(len(steps)))
        form = {"title": "План", "sub": "Сними галочку с лишнего шага", "button": "Запустить", "rows": rows}
        self.offer("form", {}, form=form, tool="plan", steps=[[key, args] for key, args in steps],
                   files=list(files), phone=phone)

    def which_here(self, question, steps):
        """Подходят два действия: спросить кнопками, одно касание — и работа пошла."""
        attached = self.paths + self.loose
        files = attached or self.earlier_files()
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
        options = [(str(n), chain.look(key)[0] + (f" в {args['format'].upper()}" if args.get("format") else ""))
                   for n, (key, args) in enumerate(steps)] + [("", "Другое")]
        form = {"title": "Что сделать?", "sub": "Подходит и то и другое", "now": True,
                "rows": [forms.row("which", "", options, pick=-1)]}
        self.offer("form", {}, form=form, tool="which", question=question, files=list(files),
                   steps=[[key, args] for key, args in steps])

    def offer(self, ask, args, **extra):
        made = {"kind": "ask", "ask": ask, "args": dict(args), **extra}
        self.chat["messages"].append({"role": "assistant", "media": made,
                                      "content": "(жду выбора настроек в плашке)"})
        self.place(Message("assistant", made=made, page=self))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
        self.sync()

    def say_fixed(self, question, answer):
        """Ответ, для которого модель не нужна: сразу и всегда одинаково."""
        if not self.chat["messages"]:
            self.clean(self.feed)
            self.feed.setAlignment(Qt.AlignTop)
            self.chat["title"] = question.splitlines()[0][:60]
        self.chat["messages"] += [{"role": "user", "content": question, "shown": question}, {"role": "assistant", "content": answer}]
        self.place(Message("user", question))
        self.input.clear()
        self.place(Message("assistant", answer))
        self.stick = True
        self.status_line.setText("")
        self.save_chats()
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

    def hint_first(self, question, steps):
        """Перед просьбой подсказать, какую нейросеть взять: рисовать нечем или код на слабой
        модели. Каждый вид — не чаще раза за запуск: проигнорировали и повторили — делаем."""
        if question in self.hinted or self.reply.running or self.work.running or self.loading:
            return False
        has = lambda key: bool(self.models.path(key))
        if steps:   # рисования больше нет: подсказка нужна только про код на слабой модели
            return False
        if ("kind", "code") in self.hinted or not re.search(modelhint.CODE, question, re.I):
            return False
        hint, kind = modelhint.code(self.model, has, self.ram), "code"
        if not hint or not hint["options"]:
            return False
        self.hinted.add(("kind", kind))
        self.suggest(hint, question)
        return True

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
        if made["ask"] == "form" and made.get("tool") == "plan":
            keep = {int(n) for n in args.get("steps", [])}
            steps = [(key, arg) for n, (key, arg) in enumerate(made["steps"]) if n in keep]
            if made.get("phone"):
                steps.append(("to_phone", {}))
            if not steps:
                return self.box.say("Снял все шаги: запускать нечего")
            return self.run_steps("", steps, asked=False, using=made["files"], planned=True)
        if made["ask"] == "form" and made.get("tool") == "which":
            if not args.get("which"):    # «Другое»: слова возвращаются в поле, их проще дополнить
                self.input.setPlainText(made.get("question", ""))
                self.input.setFocus()
                return self.status_line.setText("Добавь пару слов, что именно сделать.")
            key, settings = made["steps"][int(args["which"])]
            return self.run_steps("", [(key, settings)], asked=False, using=made["files"])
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
            link = str(args["url"])
            said = " ".join(m.get("shown", "") for m in self.chat["messages"] if m["role"] == "user")
            return self.torrent_here({"source": link}, [], said)
        if key.startswith("view") and key != "viewpdf":
            kind = key[4:]
            fit = [p for p in files if viewers.kind_of(p) == kind]
            return viewers.open_here(host, kind, fit[0] if fit else None)
        if key in ("split", "join", "order"):  # бывшие PDF-инструменты: теперь PDF
            key = "viewpdf"
        host.open_target(key)
        if key == "disk" and hasattr(host.tools.page, "go"):
            host.tools.page.go("disk")           # звали «Память»: сразу её раздел в Analyzer
        if key == "disk" and args.get("path") and host.tools.page is not None:
            return host.tools.page.show_path(args["path"])   # уже посчитано: показываем сразу
        if host.tools.page is not None and host.tools.page is not self and files:
            fit = [p for p in files if suits(key, p)]
            if fit:
                host.tools.page.add(fit)
            if key == "cutout" and args.get("brush"):
                page = host.tools.page
                if page.ready_here():          # фон уже снят — кисть сразу
                    page.open_brush()
                else:
                    page.want_brush = True     # откроется, как только фон будет снят

    def open_in_player(self, path, position=0):
        """Из встроенного плеера в окно «Плеер» с того же места."""
        window = viewers.open_here(self.box.host, "player", path)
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
            self.answer.show_next(after.offer(made))
        files = ", ".join(map(os.path.basename, made["files"]))
        said = {"done": f"(сделано инструментом LOVI: {made['title']}. {files} "
                        f"{' '.join(made['notes'])})",
                "stop": "(остановлено)"}.get(state, f"(не получилось: {error})")
        self.chat["messages"].append({"role": "assistant", "content": said, "media": made})
        self.answer = None
        self.save_chats()
        self.sync()

    def task_done(self, error, stopped, result=None):
        task, self.task = self.task, None
        made = task["made"]
        if task.get("words"):
            self.words_done(task, result, error, stopped)
            return self.rest()
        if task.get("notes"):
            self.notes_done(task, result, error, stopped)
            return self.rest()
        seconds = time.monotonic() - task["began"] + made.get("spent", 0)
        if made.get("plan"):   # цепочку могли продолжить после ошибки: время складываем
            made["spent"] = round(seconds)
        made["time"] = f"{seconds / 60:.0f} мин" if seconds >= 90 else f"{max(1, round(seconds))} с"
        if not stopped and not error:
            stats.track("tool.llm")
        self.task_end(made, "stop" if stopped else "fail" if error else "done", error)
        if error and not stopped:
            notebook.error(f"действие в чате: {error}")
        if made.get("compare") and not stopped and not error:
            self.compare(*made["compare"])
        if task.get("phone") and not stopped and not error:  # «сожми и отправь на телефон»
            self.bridge_here(made["files"])
        self.rest()

    # --- картинка, видео, голос --------------------------------------------------------
    def out_folder(self):
        base = self.box.host.settings.get("folder") or \
            QStandardPaths.writableLocation(QStandardPaths.DownloadLocation)
        folder = os.path.join(base, "LOVI AI")
        os.makedirs(folder, exist_ok=True)
        return folder

    def reply_progress(self, share, caption):
        if self.task:
            if self.reply.running and self.answer and self.answer.plaque:
                self.answer.plaque.progress(share, caption, self.task["made"])
            return
        if caption == SQUASH:
            self.fullness = getattr(self, "fullness", None) or recap.usage(self.chat)
            return self.squeezing_shown(share)
        if self.squeeze.state == "run":
            self.squeezed(self.fullness, recap.usage(self.chat))
            self.fullness = None
        if self.reply.running and not any(self.buffer):
            if self.answer and self.answer.wait:
                return self.answer.wait.say(caption)
            self.status_line.setText(caption + "…")

    def on_piece(self, thought, text):
        self.buffer[0] += text
        if not self.document and not self.coded and nocode.started(self.buffer[0]):
            self.coded = True               # модель всё-таки начала писать код: останавливаем
            self.reply.cancel()
        if self.coded:
            return
        self.buffer[1] += thought
        if self.status_line.text():
            self.status_line.setText("")

    def show_answer(self):
        if self.task:
            return
        text, thought = self.buffer
        if self.answer and (text, thought) != (self.answer.content, self.answer.reason):
            self.answer.show_parts(text, thought)
            # чем длиннее ответ, тем дороже его пересобирать: обновляем реже, интерфейс не залипает
            self.flush.setInterval(min(400, 90 + len(text) // 60))

    def reply_done(self, result, error, stopped):
        self.flush.stop()
        if self.task:
            return self.task_done(error, stopped, result)
        if self.squeeze.state == "run":
            self.ctx_ring.press(False)
            self.squeeze.end("Не получилось сжать", error or "Остановлено", False)
            self.fullness = None
        if self.coded:
            self.coded, self.buffer[0] = False, nocode.cut(self.buffer[0])
            result, error, stopped = None, "", False
        text, thought = self.buffer
        calls = result[2] if result and len(result) > 2 else []
        if calls:  # позвала инструмент: «Хорошо, сжимаю» рядом с ним не нужно, ответ — сама карточка
            if self.answer:
                self.answer.hide()
                self.answer.deleteLater()
                self.answer = None
            return self.run_steps("", calls, asked=False)
        speed = result[1] if result else 0
        self.show_answer()
        if self.answer:
            self.answer.settle()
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
        asked = next((m.get("shown", "") for m in reversed(self.chat["messages"]) if m["role"] == "user"), "")
        tool = toolbook.advised(text, asked) if text and not (error or stopped or self.document) else ""
        if tool:          # посоветовал инструмент — он тут же, под ответом
            self.lens_here("tool", tool=tool)
        document, self.document = self.document, None
        if document and text.strip() and not error and not stopped:
            self.make_document(text, *document)
        self.status_line.setText("Не получилось: " + error if error else
                                 "Остановил" if stopped else "")
        self.save_chats()
        self.rest()
        self.sync()

    # --- общее с остальными инструментами ----------------------------------------------
    def clear(self):
        self.attached, self.paths, self.loose = [], [], []
        self.sync()

    def loaded(self):
        return bool(self.chat["messages"])

    def escape(self):
        if getattr(self, "chooser", None) is not None and self.chooser.isVisible():
            self.chooser.shut()
            return True
        if not self.slash.isHidden():
            self.slash.hide()
            return True
        if self.drawer_open:
            self.close_history()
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
        return True   # своя вкладка: Esc отсюда никуда не уводит

    # --- шторка: разговор поверх размытого главного экрана ----------------------------
    SHEET_HEAD, SHEET_FOOT = 44, 14   # полоса с ручкой сверху и отступ снизу

    def shutdown(self):
        self.ears.cancel()
        self.fetching.cancel()
        self.work.cancel()
        self.reply.cancel()
        self.server.let_go()
        for work in (self.work, self.reply):
            if work.thread:
                work.thread.join(3)
