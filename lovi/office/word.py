"""LOVI Word: свой редактор документов в стиле LOVI.

Логика как в Office: вкладки сверху, под ними лента групп команд, по центру лист A4. Лист — это
QGraphicsTextItem на сцене, поэтому масштаб честный: текст, картинки и таблицы растут вместе с листом.
Файлы: DOCX, TXT, Markdown, HTML; сохранить как DOCX, PDF, TXT, Markdown; печать; LOVI Drop."""
import math
import os
import shutil
import tempfile
import time

from PySide6.QtCore import QMimeData, QPointF, QRectF, QSize, QSizeF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QPen, QShortcut,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTextDocument, QTextFormat,
                           QTextImageFormat, QTextLength, QTextListFormat)
from PySide6.QtWidgets import (QApplication, QFileDialog, QGraphicsObject, QGraphicsScene, QGraphicsTextItem,
                               QGraphicsView, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QWidget)

from ..parts import font
from ..showcase import glass_lens
from ..studio import TOP, FullPage
from ..toolparts import blend, painter
from ..voiceparts import Segments, cool, header, place_header
from ..widgets import T, button
from . import ai as officeai, docxio, glyphs, ribbon, wordkit
from .ribbon import RButton, Ribbon

SIDE = 22
PAGE_W, PAGE_H, MARGIN = 794, 1123, 76     # A4 при 96 точках на дюйм, поля 2 см
INK = "#1E1C19"
TABS = (("file", "Файл"), ("home", "Главная"), ("ins", "Вставка"), ("layout", "Макет"), ("view", "Вид"),
        ("ai", "LOVI AI"))
TABLE_TAB = ("table", "Таблица")   # появляется сама, когда курсор в таблице — как в Office
FONTS = ("Georgia", "Times New Roman", "Arial", "Calibri", "Segoe UI", "Verdana", "Courier New")
SIZES = ("8", "9", "10", "11", "12", "14", "16", "18", "20", "24", "28", "36", "48", "72")
SYMBOLS = list("₸€$₽№©®™§°±×÷≈≠≤≥→←↑↓•…«»—–½¼∞√∑πӘҒҚҢӨҰҮҺ")
FIELD = "#FFE48A"


def field(text):
    return f'<span style="background:{FIELD}">[{text}]</span>'


TEMPLATES = {
    "Договор": f"""<h1>Договор № {field('номер')}</h1><p>г. Павлодар · {field('дата')}</p>
<p>{field('Заказчик')}, именуемый в дальнейшем «Заказчик», и {field('Исполнитель')}, именуемый «Исполнитель», заключили настоящий договор о нижеследующем.</p>
<h2>1. Предмет договора</h2><p>Исполнитель обязуется {field('описание услуг')}, а Заказчик обязуется принять и оплатить услуги.</p>
<h2>2. Стоимость и порядок расчётов</h2><p>Стоимость услуг составляет {field('сумма')} тенге. Оплата в течение {field('срок')} банковских дней.</p>
<h2>3. Срок действия</h2><p>Договор действует с {field('дата начала')} по {field('дата окончания')}.</p>
<h2>4. Подписи сторон</h2><table width="100%"><tr><td>Заказчик<br><br>__________________</td><td>Исполнитель<br><br>__________________</td></tr></table>""",
    "Счёт на оплату": f"""<h1>Счёт на оплату № {field('номер')}</h1><p>от {field('дата')}</p>
<p><b>Поставщик:</b> {field('название, БИН')}<br><b>Покупатель:</b> {field('название, БИН')}</p>
<table width="100%"><tr><th>№</th><th>Наименование</th><th>Кол-во</th><th>Цена, ₸</th><th>Сумма, ₸</th></tr>
<tr><td>1</td><td>{field('услуга')}</td><td>1</td><td>{field('цена')}</td><td>{field('сумма')}</td></tr></table>
<p><b>Итого к оплате:</b> {field('сумма прописью')}</p>""",
    "Акт выполненных работ": f"""<h1>Акт выполненных работ № {field('номер')}</h1><p>г. Павлодар · {field('дата')}</p>
<p>Исполнитель {field('название')} выполнил, а Заказчик {field('название')} принял следующие работы:</p>
<table width="100%"><tr><th>Работа</th><th>Срок</th><th>Сумма, ₸</th></tr><tr><td>{field('работа')}</td><td>{field('срок')}</td><td>{field('сумма')}</td></tr></table>
<p>Работы выполнены полностью и в срок. Стороны претензий друг к другу не имеют.</p>""",
    "Деловое письмо": f"""<p style="text-align:right">{field('Кому')}<br>{field('должность, компания')}</p>
<h2>{field('Тема письма')}</h2><p>Уважаемый {field('Имя Отчество')}!</p><p>{field('текст письма')}</p>
<p>С уважением,<br>{field('Ваше имя')}<br>{field('телефон')}</p>""",
}


# --- лист ----------------------------------------------------------------------------------------
class Sheet(QGraphicsTextItem):
    """Текст листа. Сообщает странице, когда отпустили мышь (для «Формата по образцу»)."""

    def __init__(self, page):
        super().__init__()
        self.page = page

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.page.after_mouse()

    def mousePressEvent(self, event):
        self.page.mini.hide()
        if event.button() == Qt.RightButton and self.textCursor().hasSelection():
            return event.accept()      # правый щелчок по выделению не сбрасывает его
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        super().mouseDoubleClickEvent(event)
        self.page.after_mouse()

    def contextMenuEvent(self, event):
        if not self.textCursor().hasSelection():
            cursor = self.document().documentLayout().hitTest(event.pos(), Qt.FuzzyHit)
            if cursor >= 0:
                here = self.textCursor()
                here.setPosition(cursor)
                self.setTextCursor(here)
        wordkit.context_menu(self.page, event.screenPos())
        event.accept()

    def paint(self, p, option, widget=None):
        from PySide6.QtWidgets import QStyle
        option.state &= ~(QStyle.State_HasFocus | QStyle.State_Selected)   # без пунктирной рамки вокруг текста
        super().paint(p, option, widget)

    def keyPressEvent(self, event):
        self.page.mini.hide()
        if event.key() == Qt.Key_Tab and self.page.next_field():
            return
        if wordkit.autoformat(self.page, event):
            return
        super().keyPressEvent(event)


class Paper(QGraphicsObject):
    """Белый лист с мягкой тенью; страницы разделяет Seams (щели поверх листа)."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.high = PAGE_H

    def pages(self):
        return max(1, self.page.doc.pageCount())

    def relayout(self):
        high = self.pages() * wordkit.page_px(self.page.setup)[1]
        if high != self.high:
            self.prepareGeometryChange()
            self.high = high
        self.update()

    def boundingRect(self):
        return QRectF(-16, -12, self.page.page_w() + 32, self.high + 34)

    def paint(self, p, *_):
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        wide = self.page.page_w()
        for grow, alpha in ((10, 6), (6, 8), (3, 10), (1, 14)):
            p.setBrush(QColor(40, 25, 10, alpha))
            p.drawRoundedRect(QRectF(-grow, -grow + 4, wide + 2 * grow, self.high + 2 * grow), 6 + grow, 6 + grow)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(QRectF(0, 0, wide, self.high), 4, 4)


class Desk(QGraphicsView):
    zoomed = Signal(float)

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setScene(QGraphicsScene(self))
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.setStyleSheet("QGraphicsView { background: transparent; border: none; }")
        self.viewport().setAutoFillBackground(False)
        tone = self.palette()                    # выделение текста — мягкий цвет программы, не системный синий
        pick = QColor(T["ac"])
        pick.setAlpha(70)
        tone.setColor(tone.ColorRole.Highlight, pick)
        tone.setColor(tone.ColorRole.HighlightedText, QColor(INK))
        self.setPalette(tone)
        self.scene().setPalette(tone)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        bar = (f"QScrollBar {{ background: transparent; width: 10px; height: 10px; margin: 4px; }}"
               f"QScrollBar::handle {{ background: {T['line']}; border-radius: 3px; min-height: 40px; min-width: 40px; }}"
               "QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { width: 0; height: 0; background: none; }")
        self.verticalScrollBar().setStyleSheet(bar)
        self.horizontalScrollBar().setStyleSheet(bar)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.page.set_zoom(self.page.zoom * (1.1 if event.angleDelta().y() > 0 else 1 / 1.1))
            return
        super().wheelEvent(event)


# --- мелкие детали окна ---------------------------------------------------------------------------
class Pill(QWidget):
    """Пилюля строки состояния: значок и текст на прохладной подложке."""

    def __init__(self, glyph, parent):
        super().__init__(parent)
        self.glyph = glyph
        row = QHBoxLayout(self)
        row.setContentsMargins(34, 0, 12, 0)
        self.label = QLabel()
        self.label.setTextFormat(Qt.RichText)
        self.label.setFont(font(12, False))
        row.addWidget(self.label)
        self.setFixedHeight(30)

    def say(self, html):
        self.label.setText(f"<span style='color:{T['mu']}'>{html}</span>")
        self.adjustSize()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 15, 15)
        glyphs.draw(p, self.glyph, QRectF(12, 8, 14, 14), QColor(T["mu"]))


class ZoomGlass(QWidget):
    """Масштаб ползунком «Стекло»: 50–200 %, двойной щелчок — вернуть 100 %."""
    changed = Signal(float)
    LOW, HIGH = .5, 2.0

    def __init__(self, parent):
        super().__init__(parent)
        self.value = 1.0
        self.down = False
        self.setFixedSize(160, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Масштаб · Ctrl + колесо мыши")

    def set_value(self, value):
        self.value = max(self.LOW, min(self.HIGH, value))
        self.update()

    def share(self):
        return (self.value - self.LOW) / (self.HIGH - self.LOW)

    def knob(self):
        return QRectF(3 + self.share() * (self.width() - 52 - 6), 3, 52, self.height() - 6)

    def pick(self, x):
        share = max(0.0, min(1.0, (x - 3 - 26) / (self.width() - 58)))
        self.set_value(self.LOW + share * (self.HIGH - self.LOW))
        self.changed.emit(self.value)

    def mousePressEvent(self, event):
        self.down = True
        self.pick(event.position().x())

    def mouseMoveEvent(self, event):
        if self.down:
            self.pick(event.position().x())

    def mouseReleaseEvent(self, _):
        self.down = False

    def mouseDoubleClickEvent(self, _):
        self.set_value(1.0)
        self.changed.emit(1.0)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 15, 15)
        knob = self.knob()
        tone = QColor(T["ac"])
        tone.setAlpha(55)
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(3, 3, knob.right() - 3, self.height() - 6), 12, 12)
        glass_lens(p, knob, knob.height() / 2)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(11, True))
        p.drawText(knob, Qt.AlignCenter, f"{round(self.value * 100)}%")


class Capsule(QWidget):
    """Группа значков на прохладной подложке (отменить, вернуть, LOVI Drop)."""

    def __init__(self, items, parent):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)
        self.buttons = {}
        for glyph, tip, keys, slot in items:
            item = RButton("icon", glyph, "", tip=tip, keys=keys)
            item.setFixedSize(34, 34)
            item.clicked.connect(lambda _=False, slot=slot: slot())
            row.addWidget(item)
            self.buttons[glyph] = item
        self.adjustSize()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)


class FindBar(QWidget):
    """Найти и заменить: строка под лентой."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 6, 8, 6)
        row.setSpacing(6)
        self.what = self.field("Найти")
        self.what.returnPressed.connect(lambda: page.find_next(False))
        self.what.textChanged.connect(lambda _: page.find_mark())
        self.instead = self.field("Заменить на")
        self.instead.returnPressed.connect(page.replace_one)
        self.count = QLabel("")
        self.count.setFont(font(12, False))
        self.count.setStyleSheet(f"color: {T['mu']}; background: transparent;")
        row.addWidget(self.what, 1)
        row.addWidget(self.instead, 1)
        row.addWidget(self.count)
        for glyph, tip, slot in (("up", "Предыдущее · Shift+Enter", lambda: page.find_next(True)),
                                 ("dn", "Следующее · Enter", lambda: page.find_next(False))):
            item = RButton("icon", glyph, "", tip=tip)
            item.clicked.connect(lambda _=False, slot=slot: slot())
            row.addWidget(item)
        for text, slot in (("Заменить", page.replace_one), ("Заменить все", page.replace_all)):
            item = RButton("word", "", text)
            item.setFont(font(12, False))
            item.setFixedWidth(item.fontMetrics().horizontalAdvance(text) + 22)
            item.clicked.connect(lambda _=False, slot=slot: slot())
            row.addWidget(item)
        close = RButton("icon", "x", "", tip="Закрыть · Esc")
        close.clicked.connect(page.close_find)
        row.addWidget(close)
        self.setFixedHeight(44)
        self.hide()

    def field(self, hint):
        item = QLineEdit()
        item.setPlaceholderText(hint)
        item.setClearButtonEnabled(True)
        item.setStyleSheet(f"QLineEdit {{ background: {T['card']}; border: none; border-radius: 10px; "
                           f"padding: 5px 10px; color: {T['fg']}; font-size: 13px; }}")
        return item

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)


# --- страница -------------------------------------------------------------------------------------
class WordPage(FullPage):
    key, title = "wordcraft", "LOVI Word"
    empty = "Открыть документ"
    masks = "Документы (*.docx *.txt *.md *.markdown *.html *.htm)"
    want, least = (1200, 800), (1150, 700)   # уже — лента «Главная» не помещается

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.path, self.dirty, self.note = "", False, ""
        self.backed = set()
        self.zoom = 1.0
        self.painter_fmt = None
        self.tab_key = "home"
        self.doc = docxio.new_document()
        self.setup = wordkit.default_setup()
        wordkit.apply_setup(self.doc, self.setup)
        self.desk = Desk(self)
        self.desk.setParent(self)
        self.sheet = Sheet(self)
        self.sheet.setDocument(self.doc)
        self.sheet.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.sheet.setDefaultTextColor(QColor(INK))
        self.fit_sheet()
        self.paper = Paper(self)
        self.desk.scene().addItem(self.paper)
        self.sheet.setParentItem(self.paper)
        self.sheet.setPos(0, 0)
        self.seams = wordkit.Seams(self)
        self.seams.setParentItem(self.paper)
        self.mini = wordkit.MiniBar(self)
        self.outline = wordkit.Outline(self)
        self.outline.jump.connect(self.go_to)
        self.desk.verticalScrollBar().valueChanged.connect(lambda _: self.mini.hide())
        self.desk.horizontalScrollBar().valueChanged.connect(lambda _: self.mini.hide())
        self.focus_mode = False
        from ..toolbox import Work
        self.thinker = Work(self)
        self.thinker.progress.connect(lambda share, caption: self.say_ai(caption))
        self.thinker.finished.connect(self.ai_done)
        self.ai_target = None
        self.ticks = 0
        self.doc.contentsChanged.connect(self.changed)
        self.tab_list = TABS
        self.make_tabs()
        self.ribbon = Ribbon(self.act, self.pick, self)
        self.cap = Capsule((("undo", "Отменить", "Ctrl+Z", self.undo), ("redo", "Вернуть", "Ctrl+Y", self.redo),
                            ("share", "Отправить · LOVI Drop", "", self.to_drop)), self)
        self.save_btn = button("Сохранить", "acc", self.save)
        self.save_btn.setParent(self)
        self.save_btn.setToolTip("Сохранить  ·  Ctrl+S")
        self.find = FindBar(self)
        self.pages_pill = Pill("tpl", self)
        self.words_pill = Pill("count", self)
        self.state_pill = Pill("save", self)
        self.zoom_glass = ZoomGlass(self)
        self.zoom_glass.changed.connect(self.set_zoom)
        self.poll = QTimer(self)        # подсветка включённых кнопок и счёт слов
        self.poll.setInterval(180)
        self.poll.timeout.connect(self.sync)
        self.shortcuts()
        self.build_ribbon()
        self.relayout()
        self.arrange()

    # --- страница ---
    def page_w(self):
        return wordkit.page_px(self.setup)[0]

    def page_h(self):
        return wordkit.page_px(self.setup)[1]

    def text_room(self):
        return self.page_w() - 2 * wordkit.margin_px(self.setup)

    def fit_sheet(self):
        """Ширина текста = ширине листа; setTextWidth сбрасывает высоту страницы, поэтому разбивку
        на страницы возвращаем сразу же."""
        self.sheet.setTextWidth(self.page_w())
        wordkit.apply_setup(self.doc, self.setup)

    def desk_colour(self):
        return blend(T["bg"], cool().name(), .55)

    def set_setup(self, **change):
        self.setup.update(change)
        wordkit.apply_setup(self.doc, self.setup)
        self.fit_sheet()
        self.paper.prepareGeometryChange()
        self.seams.prepareGeometryChange()
        self.relayout()
        self.seams.update()
        if not getattr(self, "loading", False):
            self.dirty = True
        if "portrait" in change or "size" in change:
            self.fit_width()
        self.update()

    def make_tabs(self):
        old = getattr(self, "tabs", None)
        current = self.tab_key if any(k == self.tab_key for k, _ in self.tab_list) else "home"
        self.tab_key = current
        self.tabs = Segments(self.tab_list, current, 84, 38, True)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.pick_tab)
        self.tabs.show()
        if old is not None:
            old.hide()
            old.deleteLater()
        if hasattr(self, "ribbon"):
            self.arrange()

    def go_to(self, position):
        cursor = QTextCursor(self.doc)
        cursor.setPosition(position)
        self.sheet.setTextCursor(cursor)
        rect = self.doc.documentLayout().blockBoundingRect(cursor.block())
        self.desk.centerOn(QPointF(self.page_w() / 2, rect.top() + self.desk.height() / (3 * self.zoom)))
        self.focus_sheet()

    # --- LOVI AI в тексте ---
    def ai(self, mode):
        if self.thinker.running:
            return self.box.say("LOVI AI ещё пишет предыдущий ответ")
        cursor = self.sheet.textCursor()
        if not cursor.hasSelection() and mode not in ("more", "sum", "title"):
            cursor.select(QTextCursor.BlockUnderCursor)
            if not cursor.selectedText().strip():
                return self.box.say("Выдели текст, который нужно переписать")
        if mode in ("more", "sum", "title") and not cursor.hasSelection():
            cursor = QTextCursor(self.doc)
            cursor.select(QTextCursor.Document)
        text = cursor.selection().toPlainText()
        try:
            job = officeai.job(self.box.host.settings, mode, text)
        except Exception as problem:
            return self.box.say(str(problem).capitalize())
        self.ai_target = (QTextCursor(cursor), mode)
        self.say_ai("LOVI AI думает")
        self.thinker.start(job)

    def say_ai(self, caption):
        self.note = f"✦ {caption}…" if caption and caption != "Готово" else ""
        self.update()

    def ai_done(self, result, error, stopped):
        self.note = ""
        target, self.ai_target = self.ai_target, None
        self.update()
        if error or stopped or not result or target is None:
            if error:
                self.box.say("LOVI AI: " + error)
            return
        cursor, mode = target
        cursor.beginEditBlock()
        if mode in ("more",):
            end = QTextCursor(self.doc)
            end.setPosition(cursor.selectionEnd())
            end.insertBlock()
            end.insertText(result)
        elif mode in ("sum", "title") and cursor.selectionStart() == 0 and cursor.selectionEnd() >= self.doc.characterCount() - 1:
            end = QTextCursor(self.doc)
            end.movePosition(QTextCursor.End)
            end.insertBlock()
            end.insertText(("Кратко\n" if mode == "sum" else "") + result)
        else:
            fmt = cursor.charFormat()
            cursor.insertText(result, fmt)
        cursor.endEditBlock()
        self.box.say("LOVI AI: готово · Ctrl+Z — вернуть как было")
        self.focus_sheet()

    # --- то, что ждёт витрина ---
    def loaded(self):
        return True

    def status(self):
        name = os.path.basename(self.path) if self.path else "Новый документ"
        if self.note:
            return f"{name} · {self.note}"
        return f"{name} · изменён" if self.dirty else name

    def add(self, paths):
        docs = [p for p in paths if os.path.splitext(p)[1].lower() in docxio.KINDS]
        if docs and self.can_leave():
            self.open_file(docs[0])

    def take(self, paths):
        self.add(paths)

    def clear(self):
        pass

    def refresh(self):
        super().refresh()
        self.arrange()
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "poll"):
            self.poll.start()
        QTimer.singleShot(0, self.focus_sheet)

    def hideEvent(self, event):
        if hasattr(self, "poll"):
            self.poll.stop()
        super().hideEvent(event)

    def setFocus(self, *args):
        self.focus_sheet()

    def focus_sheet(self):
        self.desk.setFocus()
        self.sheet.setFocus()

    def retheme(self):
        self.build_ribbon()
        self.find.what.setStyleSheet(self.find.field("").styleSheet())
        self.update()

    # --- геометрия ---
    def arrange(self):
        if not hasattr(self, "ribbon"):
            return
        w, h = self.width(), self.height()
        place_header(self, TOP, SIDE)
        self.save_btn.setFixedHeight(40)
        self.save_btn.setIcon(QIcon(glyphs.pixmap("save", "#FFFFFF", 18)))
        self.save_btn.setIconSize(QSize(18, 18))
        self.save_btn.setStyleSheet("min-height: 40px; max-height: 40px; border-radius: 20px; padding: 0 18px;"
                                    " font-weight: 700;")
        self.save_btn.adjustSize()
        right = w - SIDE - self.save_btn.width()
        self.save_btn.move(right, TOP)
        self.cap.move(right - 8 - self.cap.width(), TOP + (40 - self.cap.height()) // 2)
        top = ribbon.place_tabs(self, self.tabs, TOP, SIDE, w)
        self.ribbon.setVisible(not self.focus_mode)
        self.ribbon.setGeometry(SIDE, top, w - 2 * SIDE, self.ribbon.height())
        y = (self.ribbon.geometry().bottom() + 8) if not self.focus_mode else top
        if self.find.isVisible():
            wide = min(760, w - 2 * SIDE)
            self.find.setGeometry((w - wide) // 2, y, wide, 44)
            y += 52
        left = SIDE
        if self.outline.isVisible():
            self.outline.setGeometry(SIDE, y, wordkit.Outline.WIDTH, h - y - 56)
            left = SIDE + wordkit.Outline.WIDTH + 4
        self.desk.setGeometry(left, y, w - left - SIDE, h - y - 56)
        bottom = h - 44
        x = SIDE
        for pill in (self.pages_pill, self.words_pill, self.state_pill):
            pill.move(x, bottom)
            x += pill.width() + 8
        self.zoom_glass.move(w - SIDE - self.zoom_glass.width(), bottom)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.arrange()
        if not getattr(self, "zoom_set", False) and self.desk.width() > 100:
            self.set_zoom(min(1.0, (self.desk.width() - 60) / self.page_w()))
            self.zoom_set = False

    def fit_width(self):
        if self.desk.width() > 100:
            self.set_zoom(min(1.25, (self.desk.width() - 60) / self.page_w()))

    def paintEvent(self, _):
        p = painter(self)
        room = (self.tabs.x() if getattr(self, "tabs_inline", False) else self.cap.x()) - (SIDE + 52) - 24
        header(p, self.title, self.status(), TOP, SIDE, room)
        area = QRectF(self.desk.geometry())
        p.setPen(Qt.NoPen)
        p.setBrush(self.desk_colour())
        p.drawRoundedRect(area, 20, 20)

    # --- лента ---
    def pick_tab(self, key):
        self.tab_key = key
        self.build_ribbon()

    def build_ribbon(self):
        self.ribbon.build(self.spec(self.tab_key))
        self.mark()

    def spec(self, tab):
        bar_fore = lambda: getattr(self, "fore", "#FF5C39")
        bar_mark = lambda: getattr(self, "marker", FIELD)
        if tab == "file":
            return [("Документ", [("big", "plus", "Новый", "new", "Ctrl+N", False),
                                  ("big", "open", "Открыть", "open", "Ctrl+O", False),
                                  ("big", "tpl", "Шаблоны", "templates", "", True)]),
                    ("Сохранить", [("big", "save", "Сохранить", "save", "Ctrl+S", False),
                                   ("col", [("small", "tpl", "Как DOCX", "as-docx", "", False),
                                            ("small", "pdf", "Как PDF", "as-pdf", "", False)]),
                                   ("col", [("small", "rows", "Как TXT", "as-txt", "", False),
                                            ("small", "rows", "Markdown", "as-md", "", False)])]),
                    ("Ещё", [("big", "print", "Печать", "print", "Ctrl+P", False),
                             ("big", "share", "LOVI Drop", "drop", "", False)])]
        if tab == "ins":
            return [("Страницы", [("big", "cover", "Титульный", "cover", "", False),
                                  ("big", "pb", "Разрыв", "pagebreak", "Ctrl+Enter", False)]),
                    ("Таблица", [("big", "tbl", "Таблица", "table", "", True)]),
                    ("Иллюстрации", [("big", "img", "Картинка", "image", "", False),
                                     ("big", "qr", "QR-код", "qr", "", False)]),
                    ("Ссылки", [("col", [("small", "link", "Ссылка", "link", "Ctrl+K", False),
                                         ("small", "hr", "Линия", "rule", "", False)])]),
                    ("Текст", [("col", [("small", "omega", "Символ", "symbol", "", True),
                                        ("small", "dt", "Дата", "date", "", False)])])]
        icon = lambda g, tip, a, keys="", bar=None: ("icon", g, tip, a, keys, bar)
        if tab == "layout":
            return [("Страница", [("big", "margin", "Поля", "margins", "", True),
                                  ("big", "orient", "Ориентация", "orient", "", True),
                                  ("big", "paper", "Размер", "papersize", "", True)]),
                    ("Колонтитулы", [("big", "head", "Верхний", "header", "", False),
                                     ("big", "foot", "Нижний", "footer", "", False),
                                     ("big", "num", "Номера", "pagenums", "", False)]),
                    ("Абзац", [("col", [("small", "spc", "Интервал", "spacing", "", True),
                                        ("small", "rows", "До и после", "paraspace", "", True)])]),
                    ("Разрывы", [("big", "pb", "Разрыв", "pagebreak", "Ctrl+Enter", False)])]
        if tab == "view":
            return [("Показ", [("big", "nav", "Навигация", "nav", "", False),
                               ("big", "focus", "Фокус", "focus", "F11", False)]),
                    ("Масштаб", [("big", "zoom", "100 %", "z100", "", False),
                                 ("big", "aj", "По ширине", "zfit", "", False),
                                 ("col", [("small", "up", "Крупнее", "zin", "Ctrl+=", False),
                                          ("small", "dn", "Мельче", "zout", "Ctrl+-", False)])]),
                    ("Документ", [("big", "count", "Статистика", "stats", "", False)])]
        if tab == "ai":
            return [("Текст", [("big", "spark", "Улучшить", "ai-better", "", False),
                               ("big", "clear", "Ошибки", "ai-fix", "", False),
                               ("col", [("small", "out", "Короче", "ai-short", "", False),
                                        ("small", "ind", "Подробнее", "ai-long", "", False)])]),
                    ("Тон", [("col", [("small", "tpl", "Деловой", "ai-formal", "", False),
                                      ("small", "quote", "Проще", "ai-simple", "", False)])]),
                    ("Перевод", [("big", "lang", "Перевести", "translate", "", True)]),
                    ("Документ", [("big", "rows", "Выжимка", "ai-sum", "", False),
                                  ("big", "plus", "Продолжить", "ai-more", "", False),
                                  ("big", "head", "Заголовок", "ai-title", "", False)])]
        if tab == "table":
            return [("Строки", [("col", [("small", "rowup", "Выше", "row-up", "", False),
                                         ("small", "rowdn", "Ниже", "row-down", "", False)])]),
                    ("Столбцы", [("col", [("small", "colle", "Слева", "col-left", "", False),
                                          ("small", "colri", "Справа", "col-right", "", False)])]),
                    ("Ячейки", [("col", [("small", "merge", "Объединить", "merge", "", False),
                                         ("small", "split", "Разделить", "split", "", False)]),
                                ("big", "fillc", "Заливка", "cell-fill", "", True)]),
                    ("Вид", [("col", [("small", "aj", "По ширине", "fit", "", False),
                                      ("small", "border", "Рамка", "borderless", "", False)])]),
                    ("Удалить", [("col", [("small", "trash", "Строку", "row-del", "", False),
                                          ("small", "trash", "Столбец", "col-del", "", False)]),
                                 ("big", "trash", "Таблицу", "tbl-del", "", False)])]
        return [("Буфер", [("big", "paste", "Вставить", "paste", "Ctrl+V", True),
                           ("col", [icon("cut", "Вырезать", "cut", "Ctrl+X"), icon("copy", "Копировать", "copy", "Ctrl+C")]),
                           ("col", [icon("brush", "Формат по образцу", "painter"), icon("undo", "Отменить", "undo", "Ctrl+Z")])]),
                ("Шрифт", [("col", [("row", [("drop", "font", 104, self.font_name, "Шрифт"),
                                             ("drop", "size", 56, self.font_size, "Размер")]),
                                    ("row", [icon("b", "Жирный", "bold", "Ctrl+B"), icon("i", "Курсив", "italic", "Ctrl+I"),
                                             icon("u", "Подчёркнутый", "underline", "Ctrl+U"),
                                             icon("s", "Зачёркнутый", "strike"), icon("sup", "Надстрочный", "sup"),
                                             icon("sub", "Подстрочный", "sub")])]),
                           ("col", [icon("color", "Цвет текста", "fore", "", bar_fore),
                                    icon("hl", "Маркер", "marker", "", bar_mark)]),
                           ("col", [icon("clear", "Очистить формат", "plain"), icon("case", "ПРОПИСНЫЕ / строчные", "case")])]),
                ("Абзац", [("col", [("row", [icon("ul", "Маркеры", "bullets"), icon("ol", "Нумерация", "numbers"),
                                             icon("out", "Меньше отступ", "outdent"), icon("ind", "Больше отступ", "indent")]),
                                    ("row", [icon("al", "Влево", "left", "Ctrl+L"), icon("ac", "По центру", "center", "Ctrl+E"),
                                             icon("ar", "Вправо", "right", "Ctrl+R"), icon("aj", "По ширине", "justify", "Ctrl+J")])]),
                           ("col", [icon("spc", "Межстрочный интервал", "spacing"), icon("quote", "Цитата", "quote")])]),
                ("Стили", [("widget", self.styles())]),
                ("Правка", [("col", [("small", "find", "Найти", "find", "Ctrl+F", False),
                                     ("small", "rep", "Заменить", "replace", "Ctrl+H", False)])])]

    def styles(self):
        holder = QWidget()
        grid = QHBoxLayout(holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        columns = [(("h1", "Заголовок 1", 12.5, True, False), ("p", "Обычный", 11, False, False)),
                   (("h2", "Заголовок 2", 11.5, True, False), ("quote", "Цитата", 11, False, True)),
                   (("h3", "Заголовок 3", 10.5, True, False), ("code", "Код", 10.5, False, False))]
        from PySide6.QtWidgets import QVBoxLayout
        for column in columns:
            box = QVBoxLayout()
            box.setSpacing(2)
            for key, text, size, bold, italic in column:
                item = RButton("word", "", text, tip=f"Стиль «{text}»")
                face = QFont("Courier New" if key == "code" else "Georgia")
                face.setPixelSize(round(size + 2))
                face.setBold(bold)
                face.setItalic(italic)
                item.setFont(face)
                item.setFixedSize(item.fontMetrics().horizontalAdvance(text) + 14, 31)
                item.clicked.connect(lambda _=False, key=key: self.apply_style(key))
                box.addWidget(item)
            grid.addLayout(box)
        return holder

    def font_name(self):
        families = self.sheet.textCursor().charFormat().fontFamilies()
        if families:
            return families[0] if isinstance(families, list) else str(families)
        return self.doc.defaultFont().family()

    def font_size(self):
        size = self.sheet.textCursor().charFormat().fontPointSize() or self.doc.defaultFont().pointSizeF()
        return f"{size:g}"

    def mark(self):
        cursor = self.sheet.textCursor()
        fmt = cursor.charFormat()
        block = cursor.blockFormat()
        align = int(block.alignment() & Qt.AlignHorizontal_Mask)
        listing = cursor.currentList()
        style = listing.format().style() if listing else None
        self.ribbon.mark({
            "bold": fmt.fontWeight() >= QFont.Bold, "italic": fmt.fontItalic(), "underline": fmt.fontUnderline(),
            "strike": fmt.fontStrikeOut(), "sup": fmt.verticalAlignment() == QTextCharFormat.AlignSuperScript,
            "sub": fmt.verticalAlignment() == QTextCharFormat.AlignSubScript,
            "left": align in (int(Qt.AlignLeft), 0), "center": align == int(Qt.AlignHCenter),
            "right": align == int(Qt.AlignRight), "justify": align == int(Qt.AlignJustify),
            "bullets": style == QTextListFormat.ListDisc, "numbers": style == QTextListFormat.ListDecimal,
            "painter": self.painter_fmt is not None, "find": self.find.isVisible(),
            "nav": self.outline.isVisible(), "focus": self.focus_mode,
            "pagenums": self.setup.get("numbers", True)})

    def sync(self):
        if not self.isVisible():
            return
        self.mark()
        text = self.doc.toPlainText()
        words = len(text.split())
        cursor = self.sheet.textCursor()
        rect = self.doc.documentLayout().blockBoundingRect(cursor.block())
        here = min(self.paper.pages(), int(rect.top() // self.page_h()) + 1)
        in_table = cursor.currentTable() is not None
        want = TABS + ((TABLE_TAB,) if in_table else ())
        if want != self.tab_list:
            self.tab_list = want
            if in_table and self.tab_key != "table":
                self.tab_key = "table"     # как в Office: вкладка таблицы сразу под рукой
                self.build_ribbon()
            elif not in_table and self.tab_key == "table":
                self.tab_key = "home"
                self.build_ribbon()
            self.make_tabs()
        if not cursor.hasSelection() and self.mini.isVisible():
            self.mini.hide()
        self.ticks += 1
        if self.outline.isVisible() and self.ticks % 5 == 0:
            self.outline.collect()
        self.pages_pill.say(f"Страница <b style='color:{T['fg']}'>{here}</b> из <b style='color:{T['fg']}'>{self.paper.pages()}</b>")
        self.words_pill.say(f"Слов <b style='color:{T['fg']}'>{words}</b> · знаков <b style='color:{T['fg']}'>{len(text)}</b>")
        self.state_pill.glyph = "save" if not self.dirty else "dt"
        self.state_pill.say("Не сохранено" if self.dirty else ("Сохранено" if self.path else "Новый документ"))
        self.arrange()

    # --- клавиши ---
    def shortcuts(self):
        keys = {"Ctrl+B": "bold", "Ctrl+I": "italic", "Ctrl+U": "underline", "Ctrl+L": "left", "Ctrl+E": "center",
                "Ctrl+R": "right", "Ctrl+J": "justify", "Ctrl+S": "save", "Ctrl+O": "open", "Ctrl+N": "new",
                "Ctrl+P": "print", "Ctrl+F": "find", "Ctrl+H": "replace", "Ctrl+K": "link",
                "Ctrl+Return": "pagebreak", "Ctrl+Y": "redo", "Ctrl+Shift+Z": "redo", "Ctrl+=": "sub",
                "Ctrl+Shift++": "sup", "Ctrl+Shift+L": "bullets", "Escape": "escape",
                "Ctrl+1": "h1", "Ctrl+2": "h2", "Ctrl+3": "h3", "Ctrl+0": "p", "Ctrl+Shift+V": "paste-text",
                "Ctrl+]": "bigger", "Ctrl+[": "smaller", "Ctrl+Shift+>": "bigger", "Ctrl+Shift+<": "smaller",
                "F11": "focus", "Ctrl+-": "zout", "Ctrl+Alt+=": "zin", "Ctrl+Alt+0": "z100",
                "Ctrl+Shift+S": "save"}
        for combo, action in keys.items():
            short = QShortcut(QKeySequence(combo), self)
            short.setContext(Qt.WidgetWithChildrenShortcut)
            short.activated.connect(lambda action=action: self.act(action, None))

    # --- общее для правок ---
    def cursor(self, word=True):
        """Курсор листа; без выделения правка ложится на слово под курсором, как в Word."""
        cursor = self.sheet.textCursor()
        if word and not cursor.hasSelection():
            probe = QTextCursor(cursor)
            probe.select(QTextCursor.WordUnderCursor)
            if probe.hasSelection():
                return probe
        return cursor

    def merge(self, fmt):
        cursor = self.cursor()
        cursor.beginEditBlock()
        cursor.mergeCharFormat(fmt)
        cursor.endEditBlock()
        if not cursor.hasSelection():   # пустая строка: формат для того, что будут печатать
            here = self.sheet.textCursor()
            here.mergeCharFormat(fmt)
            self.sheet.setTextCursor(here)
        self.focus_sheet()

    def block(self, change):
        cursor = self.sheet.textCursor()
        cursor.beginEditBlock()
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        walk = QTextCursor(self.doc)
        walk.setPosition(start)
        while True:
            fmt = walk.blockFormat()
            change(fmt)
            walk.setBlockFormat(fmt)
            if walk.block().position() + walk.block().length() > end or not walk.movePosition(QTextCursor.NextBlock):
                break
        cursor.endEditBlock()
        self.focus_sheet()

    def toggle(self, test, on, off):
        fmt = QTextCharFormat()
        (off if test(self.cursor().charFormat()) else on)(fmt)
        self.merge(fmt)

    # --- действия ---
    def act(self, action, anchor):
        cf = QTextCharFormat
        simple = {
            "bold": lambda: self.toggle(lambda f: f.fontWeight() >= QFont.Bold, lambda f: f.setFontWeight(QFont.Bold),
                                        lambda f: f.setFontWeight(QFont.Normal)),
            "italic": lambda: self.toggle(lambda f: f.fontItalic(), lambda f: f.setFontItalic(True),
                                          lambda f: f.setFontItalic(False)),
            "underline": lambda: self.toggle(lambda f: f.fontUnderline(), lambda f: f.setFontUnderline(True),
                                             lambda f: f.setFontUnderline(False)),
            "strike": lambda: self.toggle(lambda f: f.fontStrikeOut(), lambda f: f.setFontStrikeOut(True),
                                          lambda f: f.setFontStrikeOut(False)),
            "sup": lambda: self.toggle(lambda f: f.verticalAlignment() == cf.AlignSuperScript,
                                       lambda f: f.setVerticalAlignment(cf.AlignSuperScript),
                                       lambda f: f.setVerticalAlignment(cf.AlignNormal)),
            "sub": lambda: self.toggle(lambda f: f.verticalAlignment() == cf.AlignSubScript,
                                       lambda f: f.setVerticalAlignment(cf.AlignSubScript),
                                       lambda f: f.setVerticalAlignment(cf.AlignNormal)),
            "left": lambda: self.block(lambda f: f.setAlignment(Qt.AlignLeft)),
            "center": lambda: self.block(lambda f: f.setAlignment(Qt.AlignHCenter)),
            "right": lambda: self.block(lambda f: f.setAlignment(Qt.AlignRight)),
            "justify": lambda: self.block(lambda f: f.setAlignment(Qt.AlignJustify)),
            "indent": lambda: self.shift(1), "outdent": lambda: self.shift(-1),
            "bullets": lambda: self.listing(QTextListFormat.ListDisc),
            "numbers": lambda: self.listing(QTextListFormat.ListDecimal),
            "plain": self.plain, "case": self.case, "quote": lambda: self.apply_style("quote"),
            "undo": self.undo, "redo": self.redo, "cut": self.cut, "copy": self.copy,
            "painter": self.take_format, "find": lambda: self.open_find(False),
            "replace": lambda: self.open_find(True), "escape": self.escape,
            "new": self.new, "open": self.browse, "save": self.save, "print": self.print_out,
            "drop": self.to_drop, "as-docx": lambda: self.save_as("docx"), "as-pdf": lambda: self.save_as("pdf"),
            "as-txt": lambda: self.save_as("txt"), "as-md": lambda: self.save_as("md"),
            "cover": self.cover, "pagebreak": self.page_break, "image": self.image, "qr": self.qr,
            "link": self.link, "rule": self.rule, "date": self.date,
            "header": lambda: self.ask_margin_text("header"), "footer": lambda: self.ask_margin_text("footer"),
            "pagenums": lambda: self.set_setup(numbers=not self.setup.get("numbers", True)),
            "nav": self.toggle_nav, "focus": self.toggle_focus, "z100": lambda: self.set_zoom(1.0),
            "zfit": self.fit_width, "zin": lambda: self.set_zoom(self.zoom * 1.15),
            "zout": lambda: self.set_zoom(self.zoom / 1.15), "stats": self.stats,
            "h1": lambda: self.apply_style("h1"), "h2": lambda: self.apply_style("h2"),
            "h3": lambda: self.apply_style("h3"), "p": lambda: self.apply_style("p"),
            "paste-text": lambda: self.paste("text"), "bigger": lambda: self.step_size(1),
            "smaller": lambda: self.step_size(-1),
        }
        if action.startswith("ai-"):
            return self.ai(action[3:])
        if action in [k for k, _, _ in wordkit.TABLE_ACTIONS if k] + ["fit", "borderless"]:
            return wordkit.table_action(self, action)
        if action in simple:
            return simple[action]()
        if anchor is None:
            return
        if action == "fore":
            return ribbon.palette_menu(anchor, "Цвет текста", self.set_fore, ("Авто (чёрный)", INK))
        if action == "marker":
            return ribbon.palette_menu(anchor, "Маркер", self.set_marker, ("Без маркера", ""))
        if action == "paste":
            return ribbon.glass_menu(anchor, [("paste", "Вставить", "all"), ("tpl", "Только текст", "text")],
                                     self.paste)
        if action == "spacing":
            return ribbon.glass_menu(anchor, [(None, v, v) for v in ("1,0", "1,15", "1,5", "2,0", "3,0")],
                                     self.spacing)
        if action == "table":
            return ribbon.table_menu(anchor, self.table)
        if action == "symbol":
            return ribbon.chars_menu(anchor, SYMBOLS, self.insert_text)
        if action == "translate":
            return ribbon.glass_menu(anchor, [("lang", "На английский", "en"), ("lang", "На казахский", "kk"),
                                              ("lang", "На русский", "ru")], self.ai)
        if action == "margins":
            return ribbon.glass_menu(anchor, [("margin", text, key) for key, (text, _) in wordkit.MARGINS.items()],
                                     lambda key: self.set_setup(margin=key))
        if action == "orient":
            return ribbon.glass_menu(anchor, [("page", "Книжная", True), ("orient", "Альбомная", False)],
                                     lambda value: self.set_setup(portrait=value))
        if action == "papersize":
            return ribbon.glass_menu(anchor, [("paper", f"{key} · {w}×{h} мм", key)
                                              for key, (w, h) in wordkit.SIZES.items()],
                                     lambda key: self.set_setup(size=key))
        if action == "paraspace":
            return ribbon.glass_menu(anchor, [(None, "Без отступов", 0), (None, "Небольшие · 6 пт", 6),
                                              (None, "Обычные · 12 пт", 12), (None, "Крупные · 18 пт", 18)],
                                     self.para_space)
        if action == "cell-fill":
            return ribbon.palette_menu(anchor, "Заливка ячеек", lambda colour: wordkit.shade_cells(self, colour),
                                       ("Без заливки", ""))
        if action == "templates":
            return ribbon.glass_menu(anchor, [("tpl", name, name) for name in TEMPLATES] + [None, ("plus", "Пустой документ", "")],
                                     self.template)

    def ask_margin_text(self, which):
        title = "Верхний колонтитул" if which == "header" else "Нижний колонтитул"
        text, ok = QInputDialog.getText(self.window(), title,
                                        "Текст на каждой странице ({n} — номер страницы, {N} — всего страниц):",
                                        text=self.setup.get(which, ""))
        if ok:
            self.set_setup(**{which: text.strip()})

    def toggle_nav(self):
        self.outline.setVisible(not self.outline.isVisible())
        self.outline.collect()
        self.arrange()
        self.mark()

    def toggle_focus(self):
        self.focus_mode = not self.focus_mode
        self.arrange()
        self.mark()
        if self.focus_mode:
            self.box.say("Режим фокуса: лента спрятана · F11 — вернуть")

    def stats(self):
        text = self.doc.toPlainText()
        words = len(text.split())
        paragraphs = sum(1 for line in text.split("\n") if line.strip())
        minutes = max(1, round(words / 180))
        QMessageBox.information(self.window(), "Статистика",
                                f"Страниц: {self.paper.pages()}\nСлов: {words}\nЗнаков: {len(text)}\n"
                                f"Знаков без пробелов: {len(text.replace(' ', '').replace(chr(10), ''))}\n"
                                f"Абзацев: {paragraphs}\nЧтение вслух: ≈ {minutes} мин")

    def para_space(self, points):
        px = points * 96 / 72
        self.block(lambda f: (f.setTopMargin(px * .5), f.setBottomMargin(px)))

    def step_size(self, direction):
        now = float(self.font_size().replace(",", "."))
        sizes = [float(x) for x in SIZES]
        bigger = [x for x in sizes if x > now]
        smaller = [x for x in sizes if x < now]
        target = (bigger[0] if bigger else now + 4) if direction > 0 else (smaller[-1] if smaller else max(6, now - 1))
        self.set_points(f"{target:g}")

    def pick(self, key, anchor):
        if key == "font":
            return ribbon.glass_menu(anchor, [(None, name, name) for name in FONTS], self.set_family)
        if key == "size":
            return ribbon.glass_menu(anchor, [(None, size, size) for size in SIZES], self.set_points)

    # --- шрифт и цвет ---
    def set_family(self, name):
        fmt = QTextCharFormat()
        fmt.setFontFamilies([name])
        self.merge(fmt)

    def set_points(self, size):
        fmt = QTextCharFormat()
        fmt.setFontPointSize(float(size))
        self.merge(fmt)

    def set_fore(self, colour):
        self.fore = colour if colour != INK else "#FF5C39"
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(colour))
        self.merge(fmt)
        self.build_ribbon()

    def set_marker(self, colour):
        fmt = QTextCharFormat()
        if colour:
            self.marker = colour
            fmt.setBackground(QColor(colour))
            self.merge(fmt)
        else:
            cursor = self.cursor()
            for kind in (QTextFormat.BackgroundBrush,):
                fmt = cursor.charFormat()
                fmt.clearProperty(kind)
                cursor.setCharFormat(fmt)
        self.build_ribbon()

    def plain(self):
        cursor = self.cursor()
        base = QTextCharFormat()
        base.setFontFamilies([self.doc.defaultFont().family()])
        base.setFontPointSize(self.doc.defaultFont().pointSizeF())
        level = cursor.blockFormat().headingLevel()
        if level:
            base.merge(docxio.heading_format(level))
        cursor.setCharFormat(base)
        self.focus_sheet()

    def case(self):
        cursor = self.cursor()
        text = cursor.selectedText()
        if not text:
            return
        fmt = cursor.charFormat()
        start = cursor.selectionStart()
        changed = text.lower() if text == text.upper() else text.upper()
        cursor.insertText(changed, fmt)
        cursor.setPosition(start)
        cursor.setPosition(start + len(changed), QTextCursor.KeepAnchor)
        self.sheet.setTextCursor(cursor)

    # --- абзац ---
    def shift(self, step):
        cursor = self.sheet.textCursor()
        listing = cursor.currentList()
        if listing is not None:
            fmt = listing.format()
            fmt.setIndent(max(1, fmt.indent() + step))
            listing.setFormat(fmt)
            return
        self.block(lambda f: f.setIndent(max(0, f.indent() + step)))

    def listing(self, style):
        cursor = self.sheet.textCursor()
        current = cursor.currentList()
        cursor.beginEditBlock()
        if current is not None and current.format().style() == style:
            block = cursor.block()
            while block.isValid() and block.textList() is current:
                current.remove(block)
                fmt = block.blockFormat()
                fmt.setIndent(0)
                QTextCursor(block).setBlockFormat(fmt)
                block = block.next()
        elif current is not None:
            fmt = current.format()
            fmt.setStyle(style)
            current.setFormat(fmt)
        else:
            fmt = QTextListFormat()
            fmt.setStyle(style)
            cursor.createList(fmt)
        cursor.endEditBlock()
        self.focus_sheet()

    def spacing(self, value):
        height = float(value.replace(",", ".")) * 100
        self.block(lambda f: f.setLineHeight(height, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value))

    def apply_style(self, key):
        cursor = self.sheet.textCursor()
        cursor.beginEditBlock()
        level = {"h1": 1, "h2": 2, "h3": 3}.get(key, 0)
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        walk = QTextCursor(self.doc)
        walk.setPosition(start)
        while True:
            block = walk.blockFormat()
            block.setHeadingLevel(level)
            block.setTopMargin(12 if level else 0)
            block.setBottomMargin(4 if level else 6)
            block.setLeftMargin(24 if key == "quote" else 0)
            walk.setBlockFormat(block)
            whole = QTextCursor(walk.block())
            whole.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            fmt = docxio.heading_format(level)
            fmt.setFontItalic(key == "quote")
            fmt.setForeground(QColor("#5E5850" if key == "quote" else INK))
            fmt.setFontFamilies(["Courier New" if key == "code" else self.doc.defaultFont().family()])
            whole.mergeCharFormat(fmt)
            walk.mergeBlockCharFormat(fmt)     # и для того, что будут печатать в этой строке
            last = fmt
            if walk.block().position() + walk.block().length() > end or not walk.movePosition(QTextCursor.NextBlock):
                break
        cursor.endEditBlock()
        if not cursor.hasSelection():
            here = self.sheet.textCursor()
            here.mergeCharFormat(last)
            self.sheet.setTextCursor(here)
        self.focus_sheet()

    # --- буфер ---
    def undo(self):
        self.doc.undo()
        self.focus_sheet()

    def redo(self):
        self.doc.redo()
        self.focus_sheet()

    def copy(self):
        cursor = self.sheet.textCursor()
        if not cursor.hasSelection():
            return
        piece = cursor.selection()
        mime = QMimeData()
        mime.setHtml(piece.toHtml())
        mime.setText(piece.toPlainText())
        QApplication.clipboard().setMimeData(mime)

    def cut(self):
        self.copy()
        self.sheet.textCursor().removeSelectedText()

    def paste(self, how):
        mime = QApplication.clipboard().mimeData()
        cursor = self.sheet.textCursor()
        if how == "all" and mime.hasImage():
            image = QImage(mime.imageData())
            if not image.isNull():
                return self.put_image(image)
        if how == "all" and mime.hasHtml():
            cursor.insertHtml(mime.html())
        elif mime.hasText():
            cursor.insertText(mime.text())
        self.focus_sheet()

    def take_format(self):
        """«Формат по образцу»: запомнить оформление и применить к следующему выделению."""
        self.painter_fmt = None if self.painter_fmt is not None else self.sheet.textCursor().charFormat()
        self.mark()
        self.focus_sheet()
        if self.painter_fmt is not None:
            self.box.say("Выдели текст — оформление перенесётся")

    def after_mouse(self):
        if self.painter_fmt is not None and self.sheet.textCursor().hasSelection():
            self.sheet.textCursor().setCharFormat(self.painter_fmt)
            self.painter_fmt = None
            self.mark()
            return
        cursor = self.sheet.textCursor()
        if cursor.hasSelection() and cursor.selectedText().strip():
            start = QTextCursor(cursor)
            start.setPosition(cursor.selectionStart())
            line = self.doc.documentLayout().blockBoundingRect(start.block())
            layout = start.block().layout()
            spot = layout.lineForTextPosition(start.positionInBlock()) if layout else None
            y = line.top() + (spot.y() if spot is not None and spot.isValid() else 0)
            x = line.left() + (spot.cursorToX(start.positionInBlock())[0] if spot is not None and spot.isValid() else 0)
            view = self.desk.mapFromScene(self.paper.mapToScene(QPointF(x, y)))
            point = self.desk.mapTo(self, view)
            self.mini.lit = {"bold": cursor.charFormat().fontWeight() >= QFont.Bold,
                             "italic": cursor.charFormat().fontItalic(),
                             "underline": cursor.charFormat().fontUnderline()}
            self.mini.show_at(QPointF(point.x() + 40, point.y()))
        else:
            self.mini.hide()

    def escape(self):
        if self.find.isVisible():
            return self.close_find()
        if self.painter_fmt is not None:
            self.painter_fmt = None
            self.mark()
            return
        self.box.back()

    # --- вставка ---
    def insert_text(self, text):
        self.sheet.textCursor().insertText(text)
        self.focus_sheet()

    def date(self):
        months = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября",
                  "октября", "ноября", "декабря")
        now = time.localtime()
        self.insert_text(f"{now.tm_mday} {months[now.tm_mon - 1]} {now.tm_year} г.")

    def table(self, rows, columns):
        cursor = self.sheet.textCursor()
        cursor.beginEditBlock()
        grid = cursor.insertTable(rows, columns, docxio.table_format())
        bold = QTextCharFormat()
        bold.setFontWeight(QFont.Bold)
        for c in range(columns):
            grid.cellAt(0, c).firstCursorPosition().setBlockCharFormat(bold)
        cursor.endEditBlock()
        self.sheet.setTextCursor(grid.cellAt(0, 0).firstCursorPosition())
        self.focus_sheet()

    def put_image(self, image, wide=None):
        name = f"lovi-image-{time.time_ns()}"
        self.doc.addResource(QTextDocument.ImageResource, QUrl(name), image)
        fmt = QTextImageFormat()
        fmt.setName(name)
        room = self.text_room()
        shown = min(wide or image.width(), room)
        fmt.setWidth(shown)
        fmt.setHeight(image.height() * shown / max(1, image.width()))
        self.sheet.textCursor().insertImage(fmt)
        self.focus_sheet()

    def image(self):
        start = self.box.host.settings.get("folder", "")
        path, _ = QFileDialog.getOpenFileName(self.window(), "Картинка в документ", start,
                                              "Картинки (*.png *.jpg *.jpeg *.webp *.bmp *.gif)")
        if path:
            image = QImage(path)
            if image.isNull():
                return self.box.say("Не получилось открыть картинку")
            self.put_image(image)

    def qr(self):
        cursor = self.sheet.textCursor()
        text = cursor.selectedText().strip()
        if not text:
            text, ok = QInputDialog.getText(self.window(), "QR-код", "Что зашить в код (ссылка или текст):")
            if not ok or not text.strip():
                return
        import io
        import segno
        data = io.BytesIO()
        segno.make(text.strip(), error="m").save(data, kind="png", scale=8, border=2, dark=INK)
        image = QImage.fromData(data.getvalue())
        cursor.clearSelection()
        self.sheet.setTextCursor(cursor)
        self.put_image(image, 140)

    def link(self):
        cursor = self.cursor(False)
        current = cursor.charFormat().anchorHref() if cursor.charFormat().isAnchor() else "https://"
        url, ok = QInputDialog.getText(self.window(), "Ссылка", "Адрес ссылки:", text=current)
        if not ok or not url.strip():
            return
        fmt = QTextCharFormat()
        fmt.setAnchor(True)
        fmt.setAnchorHref(url.strip())
        fmt.setForeground(QColor("#C93A1B"))
        fmt.setFontUnderline(True)
        if not cursor.hasSelection():
            cursor.insertText(url.strip(), fmt)
        else:
            cursor.mergeCharFormat(fmt)
        self.focus_sheet()

    def rule(self):
        cursor = self.sheet.textCursor()
        cursor.beginEditBlock()
        block = QTextBlockFormat()
        block.setProperty(docxio.RULE, QTextLength(QTextLength.PercentageLength, 100))
        cursor.insertBlock(block)
        cursor.insertBlock(QTextBlockFormat())
        cursor.endEditBlock()
        self.focus_sheet()

    def page_break(self):
        cursor = self.sheet.textCursor()
        cursor.beginEditBlock()
        block = QTextBlockFormat()
        block.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
        block.setProperty(docxio.PAGE_BREAK, True)
        cursor.insertBlock(block, docxio.heading_format(0))
        cursor.endEditBlock()
        self.sheet.setTextCursor(cursor)
        self.paper.update()
        self.focus_sheet()

    def cover(self):
        cursor = QTextCursor(self.doc)
        cursor.movePosition(QTextCursor.Start)
        cursor.beginEditBlock()
        name = os.path.splitext(os.path.basename(self.path))[0] if self.path else "Название документа"
        top = QTextBlockFormat()
        top.setAlignment(Qt.AlignHCenter)
        top.setTopMargin(260)
        title = docxio.heading_format(1)
        title.setFontPointSize(30)
        cursor.insertBlock(top, title)
        cursor.insertText(name, title)
        under = QTextBlockFormat()
        under.setAlignment(Qt.AlignHCenter)
        small = docxio.heading_format(0)
        small.setForeground(QColor("#77716A"))
        cursor.insertBlock(under, small)
        cursor.insertText("Подзаголовок · автор · год", small)
        rest = QTextBlockFormat()
        rest.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
        rest.setProperty(docxio.PAGE_BREAK, True)
        cursor.insertBlock(rest, docxio.heading_format(0))
        first = self.doc.begin()       # первый пустой абзац документа уходит
        if not first.text():
            killer = QTextCursor(first)
            killer.deleteChar()
        cursor.endEditBlock()
        self.paper.update()

    # --- поиск ---
    def open_find(self, replace):
        self.find.show()
        self.find.instead.setVisible(replace or self.find.instead.isVisible())
        selected = self.sheet.textCursor().selectedText()
        if selected and "\u2029" not in selected:
            self.find.what.setText(selected)
        self.find.what.setFocus()
        self.find.what.selectAll()
        self.arrange()
        self.mark()

    def close_find(self):
        self.find.hide()
        self.find.instead.hide()
        self.arrange()
        self.focus_sheet()
        self.mark()

    def find_mark(self):
        word = self.find.what.text()
        found = 0
        if word:
            cursor = QTextCursor(self.doc)
            while True:
                cursor = self.doc.find(word, cursor)
                if cursor.isNull():
                    break
                found += 1
        self.find.count.setText(f"{found} совп." if word else "")

    def find_next(self, back):
        word = self.find.what.text()
        if not word:
            return
        flags = QTextDocument.FindBackward if back else QTextDocument.FindFlag(0)
        found = self.doc.find(word, self.sheet.textCursor(), flags)
        if found.isNull():   # по кругу
            start = QTextCursor(self.doc)
            if back:
                start.movePosition(QTextCursor.End)
            found = self.doc.find(word, start, flags)
        if not found.isNull():
            self.sheet.setTextCursor(found)
            self.desk.ensureVisible(self.sheet.mapRectToScene(self.cursor_rect(found)), 40, 80)

    def cursor_rect(self, cursor):
        layout = self.doc.documentLayout()
        rect = layout.blockBoundingRect(cursor.block())
        return QRectF(rect.left(), rect.top(), rect.width(), max(rect.height(), 20))

    def replace_one(self):
        cursor = self.sheet.textCursor()
        if cursor.hasSelection() and cursor.selectedText() == self.find.what.text():
            cursor.insertText(self.find.instead.text())
        self.find_next(False)
        self.find_mark()

    def replace_all(self):
        word, instead = self.find.what.text(), self.find.instead.text()
        if not word:
            return
        count = 0
        cursor = QTextCursor(self.doc)
        edit = QTextCursor(self.doc)
        edit.beginEditBlock()
        while True:
            cursor = self.doc.find(word, cursor)
            if cursor.isNull():
                break
            cursor.insertText(instead)
            count += 1
        edit.endEditBlock()
        self.find_mark()
        self.box.say(f"Заменено: {count}")

    def next_field(self):
        """Tab в шаблоне: к следующему жёлтому полю [..]."""
        start = self.sheet.textCursor()
        found = self.doc.find("[", start.selectionEnd())
        while not found.isNull():
            fmt = found.charFormat()
            if fmt.background().color() == QColor(FIELD):
                end = self.doc.find("]", found.position())
                if end.isNull():
                    return False
                pick = QTextCursor(self.doc)
                pick.setPosition(found.position() - 1)
                pick.setPosition(end.position(), QTextCursor.KeepAnchor)
                self.sheet.setTextCursor(pick)
                return True
            found = self.doc.find("[", found.position())
        return False

    # --- масштаб и раскладка листа ---
    def set_zoom(self, value):
        self.zoom_set = True
        if hasattr(self, "mini"):
            self.mini.hide()
        self.zoom = max(ZoomGlass.LOW, min(ZoomGlass.HIGH, value))
        self.desk.resetTransform()
        self.desk.scale(self.zoom, self.zoom)
        self.zoom_glass.set_value(self.zoom)

    def relayout(self):
        self.paper.relayout()
        self.desk.scene().setSceneRect(QRectF(-40, -28, self.page_w() + 80, self.paper.high + 72))
        if hasattr(self, "seams"):
            self.seams.prepareGeometryChange()
            self.seams.update()

    def changed(self):
        self.relayout()
        if not self.dirty and not getattr(self, "loading", False):
            self.dirty = True
            self.update()

    # --- файлы ---
    def can_leave(self):
        if not self.dirty or not self.doc.toPlainText().strip():
            return True
        box = QMessageBox(self.window())
        box.setWindowTitle("LOVI Word")
        box.setText("Сохранить изменения в документе?")
        save = box.addButton("Сохранить", QMessageBox.AcceptRole)
        drop = box.addButton("Не сохранять", QMessageBox.DestructiveRole)
        box.addButton("Отмена", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is save:
            return self.save()
        return box.clickedButton() is drop

    def reset(self, html=None):
        self.loading = True
        self.doc.clear()
        self.doc.setDefaultFont(docxio.new_document().defaultFont())
        self.setup = wordkit.default_setup()
        wordkit.apply_setup(self.doc, self.setup)
        self.fit_sheet()
        if html:
            self.doc.setHtml(html)
        self.doc.clearUndoRedoStacks()
        self.loading = False
        self.dirty = False
        self.relayout()
        self.update()

    def new(self):
        if self.can_leave():
            self.path, self.note = "", ""
            self.reset()

    def template(self, name):
        if not self.can_leave():
            return
        self.path, self.note = "", "шаблон" if name else ""
        self.reset(TEMPLATES.get(name) or None)
        self.sheet.setTextCursor(QTextCursor(self.doc))
        if name:
            self.next_field()
            self.note = "Tab — к следующему жёлтому полю"

    def open_file(self, path):
        self.loading = True
        try:
            note = docxio.load(path, self.doc)
        except Exception as problem:
            self.loading = False
            return self.box.say(f"Не получилось открыть: {problem}"[:160])
        self.doc.setDefaultFont(docxio.new_document().defaultFont())
        self.setup = wordkit.read_setup(path) if path.lower().endswith(".docx") else wordkit.default_setup()
        wordkit.apply_setup(self.doc, self.setup)
        self.fit_sheet()
        self.doc.clearUndoRedoStacks()
        self.loading = False
        self.path, self.dirty, self.note = path, False, note
        self.relayout()
        self.sheet.setTextCursor(QTextCursor(self.doc))
        self.desk.verticalScrollBar().setValue(0)
        self.update()
        if note:
            self.box.say(note + ": при сохранении в DOCX оно может упроститься")

    def write(self, path):
        try:
            if path in (self.path,) and os.path.exists(path) and path not in self.backed \
                    and path.lower().endswith(".docx"):
                folder = os.path.join(tempfile.gettempdir(), "lovi-word-backup")
                os.makedirs(folder, exist_ok=True)
                shutil.copy2(path, os.path.join(folder, time.strftime("%Y%m%d-%H%M%S-") + os.path.basename(path)))
                self.backed.add(path)
            if path.lower().endswith(".pdf"):
                wordkit.save_pdf(path, self.doc, self.setup)
            else:
                docxio.save(path, self.doc)
                if path.lower().endswith(".docx"):
                    wordkit.write_setup(path, self.setup)
            return True
        except Exception as problem:
            self.box.say(f"Не получилось сохранить: {problem}"[:160])
            return False

    def save(self):
        ext = os.path.splitext(self.path)[1].lower()
        if not self.path or ext not in docxio.KINDS:
            return self.save_as("docx")
        if self.write(self.path):
            self.dirty, self.note = False, ""
            self.update()
            self.box.say("Сохранено")
            return True
        return False

    def save_as(self, kind):
        stem = os.path.splitext(os.path.basename(self.path))[0] if self.path else "Документ"
        folder = os.path.dirname(self.path) if self.path else self.box.host.settings.get("folder", "") \
            or os.path.expanduser("~/Documents")
        masks = {"docx": "Документ Word (*.docx)", "pdf": "PDF (*.pdf)", "txt": "Текст (*.txt)",
                 "md": "Markdown (*.md)"}
        path, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить как", os.path.join(folder, f"{stem}.{kind}"),
                                              masks[kind])
        if not path:
            return False
        if not path.lower().endswith("." + kind):
            path += "." + kind
        if not self.write(path):
            return False
        if kind != "pdf":
            self.path, self.dirty, self.note = path, False, ""
        self.update()
        self.box.say(f"Сохранено: {os.path.basename(path)}")
        return True

    def print_out(self):
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        dialog = QPrintDialog(printer, self.window())
        dialog.setWindowTitle("Печать")
        if dialog.exec():
            wordkit.print_pages(self.doc, self.setup, printer)

    def to_drop(self):
        path = self.path
        if not path or self.dirty:
            if not path:
                folder = os.path.join(tempfile.gettempdir(), "lovi-word")
                os.makedirs(folder, exist_ok=True)
                path = os.path.join(folder, "Документ.docx")
            if not self.write(path):
                return
        self.box.send([path], "phone")
