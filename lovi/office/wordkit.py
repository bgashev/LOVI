"""Всё, что делает LOVI Word похожим на настоящий Word: страницы по отдельности, поля и ориентация,
колонтитулы и номера, автоформат при наборе, меню правой кнопки, мини-панель над выделением,
навигация по заголовкам, работа с таблицами и картинками, LOVI AI прямо в тексте."""
import re

from PySide6.QtCore import QPoint, QPointF, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QIcon, QPainter, QPen, QTextBlockFormat, QTextCharFormat,
                           QTextCursor, QTextFormat, QTextImageFormat, QTextLength, QTextListFormat,
                           QTextTableFormat)
from PySide6.QtWidgets import QGraphicsObject, QMenu, QWidget

from ..parts import font
from ..widgets import T
from . import glyphs
from .ribbon import menu_style, round_menu

# --- страница ------------------------------------------------------------------------------------
SIZES = {"A4": (210, 297), "A5": (148, 210), "Letter": (216, 279), "Legal": (216, 356)}
MARGINS = {"normal": ("Обычные · 2 см", 20), "narrow": ("Узкие · 1,27 см", 12.7),
           "wide": ("Широкие · 3 см", 30), "mid": ("Средние · 2,5 см", 25)}
GAP = 26          # щель между листами на экране


def mm(value):
    return value * 96 / 25.4


def default_setup():
    return {"size": "A4", "portrait": True, "margin": "normal", "header": "", "footer": "", "numbers": True}


def page_px(setup):
    w, h = SIZES.get(setup.get("size"), SIZES["A4"])
    if not setup.get("portrait", True):
        w, h = h, w
    return round(mm(w)), round(mm(h))


def margin_px(setup):
    return round(mm(MARGINS.get(setup.get("margin"), MARGINS["normal"])[1]))


class Seams(QGraphicsObject):
    """Поверх сплошного листа рисует щели между страницами — выглядит как отдельные листы,
    а в полях каждой страницы — колонтитулы и номер. Текст в поля не заходит, поэтому ничего не прячем."""

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setZValue(10)
        self.setAcceptedMouseButtons(Qt.NoButton)

    def boundingRect(self):
        w, _ = page_px(self.page.setup)
        return QRectF(-20, -20, w + 40, self.page.paper.high + 40)

    def paint(self, p, *_):
        page = self.page
        w, h = page_px(page.setup)
        m = margin_px(page.setup)
        count = page.paper.pages()
        desk = QColor(page.desk_colour())
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(font(10, False))
        for index in range(count):
            top = index * h
            if index:
                band = QRectF(-20, top - GAP / 2, w + 40, GAP)
                p.fillRect(band, desk)
                for k, alpha in ((1, 22), (3, 10), (6, 5)):      # тень у нижнего края листа выше
                    p.fillRect(QRectF(0, top - GAP / 2, w, k), QColor(40, 25, 10, alpha))
            self.margin_text(p, page.setup.get("header", ""), QRectF(m, top + 22 + (GAP / 2 if index else 0),
                                                                     w - 2 * m, 20), index + 1, count)
            foot = page.setup.get("footer", "")
            line = QRectF(m, top + h - 22 - 20 - (GAP / 2 if index < count - 1 else 0), w - 2 * m, 20)
            self.margin_text(p, foot, line, index + 1, count, Qt.AlignLeft if page.setup.get("numbers") else Qt.AlignHCenter)
            if page.setup.get("numbers", True):
                p.setPen(QColor("#8C8378"))
                p.drawText(line, Qt.AlignRight | Qt.AlignVCenter if foot else Qt.AlignHCenter | Qt.AlignVCenter,
                           str(index + 1))

    def margin_text(self, p, text, rect, number, count, align=Qt.AlignHCenter):
        if not text:
            return
        p.setPen(QColor("#8C8378"))
        text = text.replace("{n}", str(number)).replace("{N}", str(count))
        p.drawText(rect, align | Qt.AlignVCenter, p.fontMetrics().elidedText(text, Qt.ElideRight, int(rect.width())))


def apply_setup(doc, setup):
    w, h = page_px(setup)
    doc.setPageSize(QSizeF(w, h))
    doc.setDocumentMargin(margin_px(setup))


def render_pages(doc, setup, painter, scale=1.0, first=True):
    """Нарисовать документ по страницам: для PDF и печати, с колонтитулами и номерами."""
    copy = doc.clone()
    apply_setup(copy, setup)
    w, h = page_px(setup)
    m = margin_px(setup)
    count = max(1, copy.pageCount())
    device = painter.device()
    for index in range(count):
        if index:
            device.newPage()
        painter.save()
        painter.scale(scale, scale)
        painter.translate(0, -index * h)
        copy.drawContents(painter, QRectF(0, index * h, w, h))
        painter.restore()
        painter.save()
        painter.scale(scale, scale)
        face = QFont("Arial")
        face.setPixelSize(12)
        painter.setFont(face)
        painter.setPen(QColor("#8C8378"))
        head, foot = setup.get("header", ""), setup.get("footer", "")
        sub = lambda text: text.replace("{n}", str(index + 1)).replace("{N}", str(count))
        if head:
            painter.drawText(QRectF(m, 22, w - 2 * m, 20), Qt.AlignHCenter | Qt.AlignVCenter, sub(head))
        line = QRectF(m, h - 42, w - 2 * m, 20)
        if foot:
            painter.drawText(line, (Qt.AlignLeft if setup.get("numbers") else Qt.AlignHCenter) | Qt.AlignVCenter, sub(foot))
        if setup.get("numbers", True):
            painter.drawText(line, (Qt.AlignRight if foot else Qt.AlignHCenter) | Qt.AlignVCenter, str(index + 1))
        painter.restore()
    return count


def save_pdf(path, doc, setup):
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter
    writer = QPdfWriter(path)
    w, h = SIZES.get(setup.get("size"), SIZES["A4"])
    size = QPageSize(QSizeF(w, h), QPageSize.Millimeter)
    writer.setPageLayout(QPageLayout(size, QPageLayout.Portrait if setup.get("portrait", True) else QPageLayout.Landscape,
                                     QMarginsF(0, 0, 0, 0)))
    writer.setResolution(96)
    writer.setCreator("LOVI Word")
    painter = QPainter(writer)
    try:
        render_pages(doc, setup, painter)
    finally:
        painter.end()


def print_pages(doc, setup, printer):
    printer.setFullPage(True)
    painter = QPainter(printer)
    try:
        w, _ = page_px(setup)
        scale = painter.device().width() / w
        render_pages(doc, setup, painter, scale)
    finally:
        painter.end()


def write_setup(path, setup):
    """Поля, размер, ориентация, колонтитулы и номера страниц — в разметку DOCX."""
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm
    document = Document(path)
    w, h = SIZES.get(setup.get("size"), SIZES["A4"])
    margin = MARGINS.get(setup.get("margin"), MARGINS["normal"])[1]
    for section in document.sections:
        portrait = setup.get("portrait", True)
        section.orientation = WD_ORIENT.PORTRAIT if portrait else WD_ORIENT.LANDSCAPE
        section.page_width, section.page_height = (Mm(w), Mm(h)) if portrait else (Mm(h), Mm(w))
        for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(section, side, Mm(margin))
        if setup.get("header"):
            para = section.header.paragraphs[0]
            para.text = setup["header"].replace("{n}", "").replace("{N}", "")
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if setup.get("footer") or setup.get("numbers"):
            para = section.footer.paragraphs[0]
            para.text = (setup.get("footer") or "").replace("{n}", "").replace("{N}", "")
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if setup.get("numbers"):
                if para.text:
                    para.add_run("   ·   ")
                field = OxmlElement("w:fldSimple")
                field.set(qn("w:instr"), "PAGE")
                run = OxmlElement("w:r")
                text = OxmlElement("w:t")
                text.text = "1"
                run.append(text)
                field.append(run)
                para._p.append(field)
    document.save(path)


def read_setup(path):
    setup = default_setup()
    try:
        from docx import Document
        section = Document(path).sections[0]
        w, h = section.page_width.mm, section.page_height.mm
        portrait = h >= w
        short, long_ = sorted((w, h))
        setup["size"] = min(SIZES, key=lambda k: abs(SIZES[k][0] - short) + abs(SIZES[k][1] - long_))
        setup["portrait"] = portrait
        left = section.left_margin.mm if section.left_margin is not None else 20
        setup["margin"] = min(MARGINS, key=lambda k: abs(MARGINS[k][1] - left))
        setup["header"] = " ".join(p.text for p in section.header.paragraphs if p.text).strip()
        footer = " ".join(p.text for p in section.footer.paragraphs if p.text).strip()
        setup["footer"] = footer.replace("·", "").strip(" 1")
        setup["numbers"] = "PAGE" in section.footer._element.xml
    except Exception:
        pass
    return setup


# --- автоформат при наборе -----------------------------------------------------------------------
HEADS = {"#": 1, "##": 2, "###": 3}


def autoformat(page, event):
    """Как в Word: «- » и «1. » — список, «# » — заголовок, «--» — тире, кавычки «ёлочками».
    Возвращает True, если нажатие уже обработано."""
    sheet = page.sheet
    cursor = sheet.textCursor()
    key, text = event.key(), event.text()
    mods = event.modifiers()
    table = cursor.currentTable()
    if key == Qt.Key_Tab and table is not None and not mods & Qt.ControlModifier:
        cell = table.cellAt(cursor)
        row, col = cell.row(), cell.column()
        if mods & Qt.ShiftModifier:
            row, col = (row, col - 1) if col else (row - 1, table.columns() - 1)
            if row < 0:
                return True
        else:
            col += 1
            if col >= table.columns():
                row, col = row + 1, 0
                if row >= table.rows():
                    table.appendRows(1)
        sheet.setTextCursor(table.cellAt(row, col).firstCursorPosition())
        return True
    listing = cursor.currentList()
    if key == Qt.Key_Tab and listing is not None and cursor.atBlockStart() is False and not cursor.hasSelection():
        page.shift(-1 if mods & Qt.ShiftModifier else 1)
        return True
    if key in (Qt.Key_Return, Qt.Key_Enter) and listing is not None and not cursor.block().text().strip():
        listing.remove(cursor.block())    # Enter на пустом пункте — выйти из списка, как в Word
        fmt = cursor.blockFormat()
        fmt.setIndent(0)
        fmt.clearProperty(QTextFormat.ObjectIndex)
        cursor.setBlockFormat(fmt)
        page.sheet.setTextCursor(cursor)
        return True
    if text == " " and not cursor.hasSelection():
        line = cursor.block().text()[:cursor.positionInBlock()]
        if listing is None and line in ("-", "*", "•", "—"):
            return _start_list(cursor, len(line), QTextListFormat.ListDisc)
        if listing is None and re.fullmatch(r"(1|а|a)[.)]", line):
            style = QTextListFormat.ListDecimal if line[0] == "1" else QTextListFormat.ListLowerAlpha
            return _start_list(cursor, len(line), style)
        if line in HEADS and cursor.block().text() == line:
            cursor.movePosition(QTextCursor.StartOfBlock, QTextCursor.KeepAnchor)
            cursor.removeSelectedText()
            sheet.setTextCursor(cursor)
            page.apply_style(f"h{HEADS[line]}")
            return True
    if text == "-" and cursor.positionInBlock() and cursor.block().text()[cursor.positionInBlock() - 1:cursor.positionInBlock()] == "-":
        cursor.deletePreviousChar()
        cursor.insertText("—")
        return True
    if text == '"':
        before = cursor.block().text()[:cursor.positionInBlock()]
        opening = not before or before[-1] in " (\t\u00a0[«—-"
        cursor.insertText("«" if opening else "»")
        return True
    return False


def _start_list(cursor, length, style):
    cursor.beginEditBlock()
    for _ in range(length):
        cursor.deletePreviousChar()
    fmt = QTextListFormat()
    fmt.setStyle(style)
    fmt.setIndent(1)
    cursor.createList(fmt)
    cursor.endEditBlock()
    return True


# --- меню правой кнопки --------------------------------------------------------------------------
def context_menu(page, where):
    menu = round_menu(QMenu(page))
    menu.setStyleSheet(menu_style())
    cursor = page.sheet.textCursor()

    def add(glyph, text, slot, keys="", target=None, enabled=True):
        item = (target or menu).addAction(text + (f"\t{keys}" if keys else ""))
        if glyph:
            item.setIcon(QIcon(glyphs.pixmap(glyph, T["fg"], 16)))
        item.setEnabled(enabled)
        item.triggered.connect(lambda _=False: slot())
        return item

    picked = cursor.hasSelection()
    add("cut", "Вырезать", page.cut, "Ctrl+X", enabled=picked)
    add("copy", "Копировать", page.copy, "Ctrl+C", enabled=picked)
    add("paste", "Вставить", lambda: page.paste("all"), "Ctrl+V")
    add("tpl", "Вставить только текст", lambda: page.paste("text"), "Ctrl+Shift+V")
    menu.addSeparator()
    image = image_at(page)
    if image is not None:
        size = menu.addMenu("Размер картинки")
        size.setStyleSheet(menu_style())
        for share in (25, 50, 75, 100):
            add(None, f"{share} % ширины страницы", lambda share=share: resize_image(page, share / 100), target=size)
        add(None, "Исходный размер", lambda: resize_image(page, 0), target=size)
        where_ = menu.addMenu("Положение")
        where_.setStyleSheet(menu_style())
        for glyph, text, align in (("al", "Слева", Qt.AlignLeft), ("ac", "По центру", Qt.AlignHCenter),
                                   ("ar", "Справа", Qt.AlignRight)):
            add(glyph, text, lambda align=align: page.block(lambda f: f.setAlignment(align)), target=where_)
        menu.addSeparator()
    if cursor.currentTable() is not None:
        grid = menu.addMenu("Таблица")
        grid.setStyleSheet(menu_style())
        for key, glyph, text in TABLE_ACTIONS:
            if key is None:
                grid.addSeparator()
                continue
            add(glyph, text, lambda key=key: table_action(page, key), target=grid)
        menu.addSeparator()
    style = menu.addMenu("Стиль абзаца")
    style.setStyleSheet(menu_style())
    for key, text in (("h1", "Заголовок 1"), ("h2", "Заголовок 2"), ("h3", "Заголовок 3"), ("p", "Обычный"),
                      ("quote", "Цитата"), ("code", "Код")):
        add(None, text, lambda key=key: page.apply_style(key), target=style)
    add("link", "Ссылка…", page.link, "Ctrl+K")
    add("clear", "Очистить формат", page.plain)
    menu.addSeparator()
    smart = menu.addMenu("LOVI AI")
    smart.setIcon(QIcon(glyphs.pixmap("spark", T["ac"], 16)))
    smart.setStyleSheet(menu_style())
    for mode in ("better", "fix", "short", "long", "formal", "simple", "sum"):
        from .ai import TITLES
        add(None, TITLES[mode], lambda mode=mode: page.ai(mode), target=smart)
    smart.addSeparator()
    for mode in ("en", "kk", "ru"):
        from .ai import TITLES
        add(None, "Перевести · " + TITLES[mode], lambda mode=mode: page.ai(mode), target=smart)
    menu.popup(where)
    return menu


def image_at(page):
    """Картинка рядом с курсором (сразу справа или слева), если есть."""
    cursor = page.sheet.textCursor()
    for step in (0, -1):
        probe = QTextCursor(cursor)
        if step:
            if not probe.movePosition(QTextCursor.PreviousCharacter):
                continue
        probe.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
        fmt = probe.charFormat()
        if fmt.isImageFormat():
            return probe
    return None


def resize_image(page, share):
    probe = image_at(page)
    if probe is None:
        return
    fmt = probe.charFormat().toImageFormat()
    image = page.doc.resource(page.doc.ImageResource, fmt.name())
    w, h = image.width() if hasattr(image, "width") else fmt.width(), image.height() if hasattr(image, "height") else fmt.height()
    room = page.text_room()
    wide = min(room, w) if share == 0 else room * share
    fmt.setWidth(wide)
    fmt.setHeight(h * wide / max(1, w))
    probe.setCharFormat(fmt)
    page.focus_sheet()


# --- таблицы -------------------------------------------------------------------------------------
TABLE_ACTIONS = (("row-up", "rowup", "Строка выше"), ("row-down", "rowdn", "Строка ниже"),
                 ("col-left", "colle", "Столбец слева"), ("col-right", "colri", "Столбец справа"), (None, None, None),
                 ("merge", "merge", "Объединить ячейки"), ("split", "split", "Разделить ячейку"), (None, None, None),
                 ("row-del", "trash", "Удалить строку"), ("col-del", "trash", "Удалить столбец"),
                 ("tbl-del", "trash", "Удалить таблицу"))


def table_action(page, key):
    cursor = page.sheet.textCursor()
    table = cursor.currentTable()
    if table is None:
        return page.box.say("Поставь курсор в таблицу")
    cell = table.cellAt(cursor)
    row, col = cell.row(), cell.column()
    cursor.beginEditBlock()
    if key == "row-up":
        table.insertRows(row, 1)
    elif key == "row-down":
        table.insertRows(row + cell.rowSpan(), 1)
    elif key == "col-left":
        table.insertColumns(col, 1)
    elif key == "col-right":
        table.insertColumns(col + cell.columnSpan(), 1)
    elif key == "row-del":
        if table.rows() == 1:
            table.removeRows(0, 1)
        else:
            table.removeRows(row, 1)
    elif key == "col-del":
        if table.columns() == 1:
            table.removeColumns(0, 1)
        else:
            table.removeColumns(col, 1)
    elif key == "tbl-del":
        table.removeRows(0, table.rows())
    elif key == "merge":
        if cursor.hasSelection():
            table.mergeCells(cursor)
        else:
            page.box.say("Выдели несколько ячеек — потом «Объединить»")
    elif key == "split":
        if cell.rowSpan() > 1 or cell.columnSpan() > 1:
            table.splitCell(row, col, 1, 1)
    elif key == "fit":
        fmt = table.format()
        fmt.setWidth(QTextLength(QTextLength.PercentageLength, 100))
        table.setFormat(fmt)
    elif key == "borderless":
        fmt = table.format()
        fmt.setBorder(0 if fmt.border() else 1)
        table.setFormat(fmt)
    cursor.endEditBlock()
    page.focus_sheet()


def shade_cells(page, colour):
    cursor = page.sheet.textCursor()
    table = cursor.currentTable()
    if table is None:
        return
    if cursor.hasSelection():
        top, count_r, left, count_c = cursor.selectedTableCells()
        cells = [(r, c) for r in range(top, top + max(1, count_r)) for c in range(left, left + max(1, count_c))] \
            if top >= 0 else [(table.cellAt(cursor).row(), table.cellAt(cursor).column())]
    else:
        here = table.cellAt(cursor)
        cells = [(here.row(), here.column())]
    for r, c in cells:
        cell = table.cellAt(r, c)
        fmt = cell.format()
        fmt.setBackground(QColor(colour) if colour else Qt.transparent)
        cell.setFormat(fmt)


# --- мини-панель над выделением ------------------------------------------------------------------
class MiniBar(QWidget):
    """Капсула над выделенным текстом: жирный, курсив, подчёркнутый, цвет, маркер, ссылка, LOVI AI."""
    ITEMS = (("b", "bold", "Жирный"), ("i", "italic", "Курсив"), ("u", "underline", "Подчёркнутый"),
             ("color", "fore", "Цвет текста"), ("hl", "marker", "Маркер"), ("link", "link", "Ссылка"),
             ("spark", "ai-menu", "LOVI AI"))
    CELL = 34

    def __init__(self, page):
        super().__init__(page)
        self.page, self.hover, self.lit = page, -1, {}
        self.setMouseTracking(True)
        self.setFixedSize(12 + self.CELL * len(self.ITEMS), 46)
        self.hide()

    def show_at(self, point):
        x = max(8, min(self.parent().width() - self.width() - 8, int(point.x() - self.width() / 2)))
        y = max(8, int(point.y() - self.height() - 8))
        self.move(x, y)
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(3, 3, -3, -5)
        for grow, alpha in ((3, 10), (2, 14), (1, 18)):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 12, 6, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 2, grow, grow + 2), 20 + grow, 20 + grow)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawRoundedRect(box, 19, 19)
        for i, (glyph, action, _) in enumerate(self.ITEMS):
            cell = QRectF(6 + i * self.CELL + 2, 6, self.CELL - 4, self.CELL - 4)
            on = self.lit.get(action)
            if on or i == self.hover:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on else QColor(T["soft"]))
                p.drawRoundedRect(cell, 10, 10)
            colour = T["on"] if on else (T["ac"] if action == "ai-menu" else T["fg"])
            glyphs.draw(p, glyph, cell.adjusted(7, 7, -7, -7), colour)

    def index(self, pos):
        i = int((pos.x() - 6) // self.CELL)
        return i if 0 <= i < len(self.ITEMS) else -1

    def mouseMoveEvent(self, event):
        i = self.index(event.position())
        if i != self.hover:
            self.hover = i
            self.setToolTip(self.ITEMS[i][2] if i >= 0 else "")
            self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def mousePressEvent(self, event):
        i = self.index(event.position())
        if i < 0:
            return
        action = self.ITEMS[i][1]
        if action == "ai-menu":
            return ai_menu(self.page, self.mapToGlobal(QPoint(int(6 + i * self.CELL), self.height())))
        anchor = _Anchor(self, QRectF(6 + i * self.CELL, 0, self.CELL, self.height()))
        self.page.act(action, anchor)
        self.update()


class _Anchor(QWidget):
    """Невидимая «кнопка» под пунктом мини-панели: к ней привязываются палитры цвета."""

    def __init__(self, parent, rect):
        super().__init__(parent)
        self.setGeometry(rect.toRect())
        QTimer.singleShot(30000, self.deleteLater)


def ai_menu(page, where):
    from .ai import TITLES
    menu = round_menu(QMenu(page))
    menu.setStyleSheet(menu_style())
    for mode in ("better", "fix", "short", "long", "formal", "simple", None, "en", "kk", "ru", None, "sum", "more"):
        if mode is None:
            menu.addSeparator()
            continue
        item = menu.addAction(TITLES[mode])
        item.triggered.connect(lambda _=False, mode=mode: page.ai(mode))
    menu.popup(where)
    return menu


# --- навигация по заголовкам ---------------------------------------------------------------------
class Outline(QWidget):
    """Панель «Навигация»: заголовки документа; щелчок — перейти."""
    jump = Signal(int)
    WIDTH = 236

    def __init__(self, page):
        super().__init__(page)
        self.page, self.items, self.hover, self.here, self.scroll = page, [], -1, -1, 0
        self.setMouseTracking(True)
        self.hide()

    def collect(self):
        doc = self.page.doc
        found, block = [], doc.begin()
        while block.isValid():
            level = block.blockFormat().headingLevel()
            if not level:
                weight = block.charFormat().fontWeight()
                size = block.charFormat().fontPointSize()
                if weight >= QFont.Bold and size >= 15 and block.text().strip() and len(block.text()) < 120:
                    level = 1 if size >= 20 else 2
            if level and block.text().strip():
                found.append((level, block.text().strip(), block.position()))
            block = block.next()
        if found != self.items:
            self.items = found
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(0, 0, -6, 0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 18, 18)
        p.setFont(font(12, True))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(18, 12, box.width() - 30, 22), Qt.AlignVCenter, "Навигация")
        if not self.items:
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(18, 40, box.width() - 30, 60), Qt.TextWordWrap,
                       "Здесь появятся заголовки. Начни строку с «# » или выбери стиль «Заголовок».")
            return
        y = 44 - self.scroll
        for i, (level, text, _) in enumerate(self.items):
            row = QRectF(8, y, box.width() - 16, 30)
            if row.bottom() > 0 and row.top() < self.height():
                if i == self.hover or i == self.here:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(T["soft"]))
                    p.drawRoundedRect(row, 10, 10)
                if i == self.here:
                    p.setBrush(QColor(T["ac"]))
                    p.drawRoundedRect(QRectF(row.left() + 2, row.top() + 8, 3, 14), 1.5, 1.5)
                p.setFont(font(12 if level == 1 else 11, level == 1))
                p.setPen(QColor(T["fg"] if level < 3 else T["mu"]))
                inset = 12 + (level - 1) * 14
                p.drawText(row.adjusted(inset, 0, -8, 0), Qt.AlignVCenter,
                           p.fontMetrics().elidedText(text, Qt.ElideRight, int(row.width() - inset - 8)))
            y += 32

    def row_at(self, pos):
        i = int((pos.y() + self.scroll - 44) // 32)
        return i if 0 <= i < len(self.items) and pos.y() > 40 else -1

    def mouseMoveEvent(self, event):
        i = self.row_at(event.position())
        if i != self.hover:
            self.hover = i
            self.setCursor(Qt.PointingHandCursor if i >= 0 else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def wheelEvent(self, event):
        most = max(0, 44 + 32 * len(self.items) - self.height() + 12)
        self.scroll = max(0, min(most, self.scroll - event.angleDelta().y() // 2))
        self.update()

    def mousePressEvent(self, event):
        i = self.row_at(event.position())
        if i >= 0:
            self.here = i
            self.jump.emit(self.items[i][2])
            self.update()
