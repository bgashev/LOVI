"""Документы LOVI Word на диске: DOCX, TXT, Markdown, HTML и PDF.

Внутри редактора документ — QTextDocument. DOCX читается и пишется через python-docx: абзацы,
заголовки, списки, жирный, курсив, подчёркнутый, зачёркнутый, цвет, маркер, шрифт, размер,
над- и подстрочный, выравнивание, отступы, интервал, таблицы, картинки, ссылки, разрывы
страниц. Сложная вёрстка (колонки, обтекание, колонтитулы, сноски) открывается упрощённо."""
import io
import os

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QMarginsF, QSizeF, Qt, QUrl
from PySide6.QtGui import (QColor, QFont, QImage, QPageLayout, QPageSize, QPdfWriter, QTextBlockFormat,
                           QTextCharFormat, QTextCursor, QTextDocument, QTextFormat, QTextImageFormat,
                           QTextLength, QTextListFormat, QTextTableFormat)

KINDS = (".docx", ".txt", ".md", ".markdown", ".html", ".htm")
FAMILY, POINTS = "Georgia", 11
HEADINGS = {1: 20, 2: 15, 3: 13}          # кегль заголовков, пт
PAGE_BREAK = QTextFormat.UserProperty + 1  # отметка «с этого абзаца новая страница»
RULE = QTextFormat.BlockTrailingHorizontalRulerWidth
HIGHLIGHT = {"YELLOW": "#FFE48A", "BRIGHT_GREEN": "#CDEFD8", "GREEN": "#CDEFD8", "TURQUOISE": "#D6E8FF",
             "PINK": "#FFD6DE", "BLUE": "#D6E8FF", "RED": "#FFD6DE", "GRAY_25": "#E6E2DA", "VIOLET": "#E6DFF8"}


def new_document():
    doc = QTextDocument()
    base = QFont(FAMILY)
    base.setPointSizeF(POINTS)
    doc.setDefaultFont(base)
    doc.setDocumentMargin(0)
    doc.setUndoRedoEnabled(True)
    return doc


def heading_format(level):
    fmt = QTextCharFormat()
    if level:
        fmt.setFontPointSize(HEADINGS.get(level, 12))
        fmt.setFontWeight(QFont.Bold)
    else:
        fmt.setFontPointSize(POINTS)
        fmt.setFontWeight(QFont.Normal)
    return fmt


# --- чтение -------------------------------------------------------------------------------------
def load(path, doc):
    """Открыть файл в документ. Возвращает предупреждение для человека или пустую строку."""
    ext = os.path.splitext(path)[1].lower()
    doc.clear()
    if ext == ".docx":
        return load_docx(path, doc)
    with open(path, "rb") as handle:
        raw = handle.read()
    text = _decode(raw)
    if ext in (".md", ".markdown"):
        doc.setMarkdown(text)
    elif ext in (".html", ".htm"):
        doc.setHtml(text)
    else:
        doc.setPlainText(text)
    return ""


def _decode(raw):
    for codec in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(codec)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def load_docx(path, doc):
    from docx import Document
    from docx.oxml.ns import qn
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    source = Document(path)
    cursor = QTextCursor(doc)
    state = {"first": True, "list": None, "list_style": None, "images": 0, "break": False}
    simplified = False
    for child in source.element.body.iterchildren():
        if child.tag == qn("w:p"):
            _paragraph(cursor, doc, Paragraph(child, source), state)
        elif child.tag == qn("w:tbl"):
            _table(cursor, Table(child, source), state)
            state["list"] = None
        elif child.tag == qn("w:sectPr"):
            continue
        else:
            simplified = True
    section = source.sections[0] if source.sections else None
    if section is not None and (section.header.paragraphs and any(p.text.strip() for p in section.header.paragraphs)):
        simplified = True
    return "Часть сложного оформления открыта упрощённо" if simplified else ""


def _new_block(cursor, state, block, char):
    if state["first"]:
        cursor.setBlockFormat(block)
        cursor.setBlockCharFormat(char)
        state["first"] = False
    else:
        cursor.insertBlock(block, char)


def _paragraph(cursor, doc, para, state):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn

    style = para.style.name if para.style is not None else ""
    level = 0
    if style.startswith("Heading "):
        tail = style.split(" ")[-1]
        level = int(tail) if tail.isdigit() else 1
    elif style == "Title":
        level = 1
    block = QTextBlockFormat()
    block.setHeadingLevel(min(level, 6))
    align = {WD_ALIGN_PARAGRAPH.CENTER: Qt.AlignHCenter, WD_ALIGN_PARAGRAPH.RIGHT: Qt.AlignRight,
             WD_ALIGN_PARAGRAPH.JUSTIFY: Qt.AlignJustify}.get(para.alignment, Qt.AlignLeft)
    block.setAlignment(align)
    pf = para.paragraph_format
    if pf.left_indent:
        block.setLeftMargin(pf.left_indent.pt * 96 / 72)
    if pf.first_line_indent:
        block.setTextIndent(pf.first_line_indent.pt * 96 / 72)
    if pf.line_spacing and isinstance(pf.line_spacing, float):
        block.setLineHeight(pf.line_spacing * 100, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
    block.setBottomMargin(6 if not level else 4)
    if level:
        block.setTopMargin(12)
    if state["break"] or pf.page_break_before:
        block.setPageBreakPolicy(QTextFormat.PageBreak_AlwaysBefore)
        block.setProperty(PAGE_BREAK, True)
        state["break"] = False
    ppr = para._p.pPr
    if ppr is not None and ppr.find(qn("w:pBdr")) is not None and not para.text.strip():
        block.setProperty(RULE, QTextLength(QTextLength.PercentageLength, 100))
    _new_block(cursor, state, block, heading_format(level))

    numbered = ppr is not None and ppr.numPr is not None
    if style.startswith("List") or numbered:
        decimal = "Number" in style or (numbered and _decimal(para))
        kind = QTextListFormat.ListDecimal if decimal else QTextListFormat.ListDisc
        if state["list"] is not None and state["list_style"] == kind:
            state["list"].add(cursor.block())
        else:
            fmt = QTextListFormat()
            fmt.setStyle(kind)
            state["list"] = cursor.createList(fmt)
            state["list_style"] = kind
    else:
        state["list"] = None

    for item in para.iter_inner_content():
        runs = getattr(item, "runs", None)
        if runs is not None:                         # ссылка
            for run in runs:
                fmt = _run_format(run, level)
                fmt.setAnchor(True)
                fmt.setAnchorHref(item.url or item.address or "")
                fmt.setForeground(QColor("#C93A1B"))
                fmt.setFontUnderline(True)
                cursor.insertText(run.text, fmt)
            continue
        _run(cursor, doc, item, level, state)


def _decimal(para):
    """Нумерованный ли это список (смотрим формат уровня в numbering.xml)."""
    try:
        from docx.oxml.ns import qn
        num_id = para._p.pPr.numPr.numId.val
        numbering = para.part.numbering_part.element
        for num in numbering.findall(qn("w:num")):
            if num.get(qn("w:numId")) == str(num_id):
                abstract = num.find(qn("w:abstractNumId")).get(qn("w:val"))
                for node in numbering.findall(qn("w:abstractNum")):
                    if node.get(qn("w:abstractNumId")) == abstract:
                        fmt = node.find(qn("w:lvl")).find(qn("w:numFmt"))
                        return fmt is not None and fmt.get(qn("w:val")) not in ("bullet", "none")
    except Exception:
        return False
    return False


def _run_format(run, level):
    from docx.oxml.ns import qn
    fmt = heading_format(level)
    f = run.font
    if run.bold is not None:
        fmt.setFontWeight(QFont.Bold if run.bold else QFont.Normal)
    if run.italic:
        fmt.setFontItalic(True)
    if run.underline:
        fmt.setFontUnderline(True)
    if f.strike:
        fmt.setFontStrikeOut(True)
    if f.size:
        fmt.setFontPointSize(f.size.pt)
    if f.name:
        fmt.setFontFamilies([f.name])
    if f.superscript:
        fmt.setVerticalAlignment(QTextCharFormat.AlignSuperScript)
    elif f.subscript:
        fmt.setVerticalAlignment(QTextCharFormat.AlignSubScript)
    try:
        if f.color is not None and f.color.type is not None and f.color.rgb is not None:
            fmt.setForeground(QColor("#" + str(f.color.rgb)))
    except (AttributeError, ValueError):
        pass
    if f.highlight_color is not None:
        name = getattr(f.highlight_color, "name", "")
        fmt.setBackground(QColor(HIGHLIGHT.get(name, "#FFE48A")))
    rpr = run._r.rPr
    shade = rpr.find(qn("w:shd")) if rpr is not None else None
    if shade is not None and shade.get(qn("w:fill")) not in (None, "auto"):
        fmt.setBackground(QColor("#" + shade.get(qn("w:fill"))))
    return fmt


def _run(cursor, doc, run, level, state):
    from docx.oxml.ns import qn
    fmt = _run_format(run, level)
    for node in run._r.iterchildren():
        tag = node.tag
        if tag == qn("w:t"):
            cursor.insertText(node.text or "", fmt)
        elif tag == qn("w:tab"):
            cursor.insertText("\t", fmt)
        elif tag == qn("w:br"):
            if node.get(qn("w:type")) == "page":
                state["break"] = True
            else:
                cursor.insertText("\u2028", fmt)
        elif tag == qn("w:drawing"):
            _picture(cursor, doc, run, node, state)


def _picture(cursor, doc, run, node, state):
    from docx.oxml.ns import qn
    blip = node.find(".//" + qn("a:blip"))
    extent = node.find(".//" + qn("wp:extent"))
    if blip is None:
        return
    rel = blip.get(qn("r:embed"))
    part = run.part.related_parts.get(rel)
    if part is None:
        return
    image = QImage.fromData(QByteArray(part.blob))
    if image.isNull():
        return
    state["images"] += 1
    name = f"docx-image-{state['images']}"
    doc.addResource(QTextDocument.ImageResource, QUrl(name), image)
    fmt = QTextImageFormat()
    fmt.setName(name)
    if extent is not None:
        fmt.setWidth(int(extent.get("cx")) / 9525)    # EMU → пиксели при 96 dpi
        fmt.setHeight(int(extent.get("cy")) / 9525)
    else:
        fmt.setWidth(min(image.width(), 640))
    cursor.insertImage(fmt)


def table_format():
    fmt = QTextTableFormat()
    fmt.setBorder(1)
    fmt.setBorderStyle(QTextTableFormat.BorderStyle_Solid)
    fmt.setBorderBrush(QColor("#CFC8BD"))
    fmt.setCellPadding(6)
    fmt.setCellSpacing(0)
    fmt.setBorderCollapse(True)
    fmt.setWidth(QTextLength(QTextLength.PercentageLength, 100))
    fmt.setBottomMargin(8)
    return fmt


def _table(cursor, table, state):
    rows, columns = len(table.rows), len(table.columns)
    if not rows or not columns:
        return
    if state["first"]:
        state["first"] = False
    else:
        cursor.insertBlock(QTextBlockFormat(), heading_format(0))
    grid = cursor.insertTable(rows, columns, table_format())
    for r, row in enumerate(table.rows):
        for c, cell in enumerate(row.cells[:columns]):
            at = grid.cellAt(r, c).firstCursorPosition()
            for i, para in enumerate(cell.paragraphs):
                if i:
                    at.insertBlock()
                for run in para.runs:
                    at.insertText(run.text, _run_format(run, 0))
    cursor.movePosition(QTextCursor.End)


# --- запись -------------------------------------------------------------------------------------
def save(path, doc):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return save_docx(path, doc)
    if ext == ".pdf":
        return save_pdf(path, doc)
    if ext in (".md", ".markdown"):
        text = doc.toMarkdown()
    elif ext in (".html", ".htm"):
        text = doc.toHtml()
    else:
        text = doc.toPlainText().replace("\u2028", "\n")
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def _png(image):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.WriteOnly)
    image.save(buffer, "PNG")
    buffer.close()
    return io.BytesIO(bytes(data))


def _hex(colour):
    return colour.name()[1:].upper()


def _style_run(run, fmt, base_points):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    if fmt.fontWeight() >= QFont.Bold:
        run.bold = True
    if fmt.fontItalic():
        run.italic = True
    if fmt.fontUnderline() and not fmt.isAnchor():
        run.underline = True
    if fmt.fontStrikeOut():
        run.font.strike = True
    size = fmt.fontPointSize()
    if size and abs(size - base_points) > .01:
        run.font.size = Pt(size)
    families = fmt.fontFamilies()
    if families:
        run.font.name = families[0] if isinstance(families, list) else str(families)
    if fmt.verticalAlignment() == QTextCharFormat.AlignSuperScript:
        run.font.superscript = True
    elif fmt.verticalAlignment() == QTextCharFormat.AlignSubScript:
        run.font.subscript = True
    if fmt.hasProperty(QTextFormat.ForegroundBrush):
        colour = fmt.foreground().color()
        if colour.isValid() and colour != QColor("#000000"):
            run.font.color.rgb = RGBColor.from_string(_hex(colour))
    if fmt.hasProperty(QTextFormat.BackgroundBrush) and fmt.background().style() != Qt.NoBrush:
        shade = OxmlElement("w:shd")
        shade.set(qn("w:val"), "clear")
        shade.set(qn("w:color"), "auto")
        shade.set(qn("w:fill"), _hex(fmt.background().color()))
        run._r.get_or_add_rPr().append(shade)


def _hyperlink(para, url, text, fmt, base):
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.text.run import Run
    rel = para.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), rel)
    node = OxmlElement("w:r")
    link.append(node)
    para._p.append(link)
    run = Run(node, para)
    run.text = text
    _style_run(run, fmt, base)
    run.font.underline = True


def _rule(para):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    border = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for key, value in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "CFC8BD")):
        bottom.set(qn(key), value)
    border.append(bottom)
    para._p.get_or_add_pPr().append(border)


def save_docx(path, doc):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    out = Document()
    base = doc.defaultFont()
    points = base.pointSizeF() if base.pointSizeF() > 0 else POINTS
    normal = out.styles["Normal"]
    normal.font.name = base.family() or FAMILY
    normal.font.size = Pt(points)
    out.paragraphs and out.paragraphs[0]._p.getparent().remove(out.paragraphs[0]._p)
    seen = set()
    block = doc.begin()
    while block.isValid():
        table = QTextCursor(block).currentTable()
        if table is not None:
            if id(table) not in seen and table.firstPosition() <= block.position():
                seen.add(id(table))
                _write_table(out, table, points)
            block = block.next()
            continue
        _write_block(out, doc, block, points, WD_ALIGN_PARAGRAPH, Pt)
        block = block.next()
    out.save(path)


def _write_block(out, doc, block, points, WD_ALIGN_PARAGRAPH, Pt):
    fmt = block.blockFormat()
    level = fmt.headingLevel()
    style = f"Heading {min(level, 3)}" if level else "Normal"
    listing = block.textList()
    if listing is not None:
        decimal = listing.format().style() in (QTextListFormat.ListDecimal, QTextListFormat.ListLowerAlpha,
                                               QTextListFormat.ListUpperAlpha, QTextListFormat.ListLowerRoman,
                                               QTextListFormat.ListUpperRoman)
        style = "List Number" if decimal else "List Bullet"
    para = out.add_paragraph(style=style)
    align = fmt.alignment() & Qt.AlignHorizontal_Mask
    para.alignment = {Qt.AlignHCenter: WD_ALIGN_PARAGRAPH.CENTER, Qt.AlignRight: WD_ALIGN_PARAGRAPH.RIGHT,
                      Qt.AlignJustify: WD_ALIGN_PARAGRAPH.JUSTIFY}.get(Qt.AlignmentFlag(align), None)
    if fmt.pageBreakPolicy() & QTextFormat.PageBreak_AlwaysBefore or fmt.property(PAGE_BREAK):
        para.paragraph_format.page_break_before = True
    if fmt.leftMargin() > 0 and listing is None:
        para.paragraph_format.left_indent = Pt(fmt.leftMargin() * 72 / 96)
    if fmt.indent() and listing is None:
        para.paragraph_format.left_indent = Pt(fmt.indent() * 36)
    if fmt.lineHeightType() == QTextBlockFormat.LineHeightTypes.ProportionalHeight.value and fmt.lineHeight() > 0:
        para.paragraph_format.line_spacing = fmt.lineHeight() / 100
    if fmt.hasProperty(RULE):
        _rule(para)
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        if frag.isValid():
            cf = frag.charFormat()
            if cf.isImageFormat():
                image_fmt = cf.toImageFormat()
                image = doc.resource(QTextDocument.ImageResource, QUrl(image_fmt.name()))
                if isinstance(image, QImage) and not image.isNull():
                    from docx.shared import Inches
                    wide = image_fmt.width() or image.width()
                    para.add_run().add_picture(_png(image), width=Inches(wide / 96))
            elif cf.isAnchor() and cf.anchorHref():
                _hyperlink(para, cf.anchorHref(), frag.text(), cf, points)
            else:
                parts = frag.text().split("\u2028")
                for i, part in enumerate(parts):
                    if i:
                        para.add_run().add_break()
                    if part:
                        run = para.add_run(part.replace("\ufffc", ""))
                        _style_run(run, cf, points)
        it += 1


def _write_table(out, table, points):
    rows, columns = table.rows(), table.columns()
    grid = out.add_table(rows=rows, cols=columns)
    grid.style = "Table Grid"
    for r in range(rows):
        for c in range(columns):
            cell = table.cellAt(r, c)
            target = grid.cell(r, c)
            target.text = ""
            para = target.paragraphs[0]
            first = True
            cursor = cell.firstCursorPosition()
            block = cursor.block()
            last = cell.lastCursorPosition().block()
            while block.isValid():
                if not first:
                    para = target.add_paragraph()
                first = False
                it = block.begin()
                while not it.atEnd():
                    frag = it.fragment()
                    if frag.isValid() and frag.text():
                        _style_run(para.add_run(frag.text()), frag.charFormat(), points)
                    it += 1
                if block == last:
                    break
                block = block.next()


def save_pdf(path, doc, margin_mm=20):
    writer = QPdfWriter(path)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageMargins(QMarginsF(margin_mm, margin_mm, margin_mm, margin_mm), QPageLayout.Millimeter)
    writer.setResolution(96)
    writer.setCreator("LOVI Word")
    copy = doc.clone()
    copy.setDocumentMargin(0)
    rect = writer.pageLayout().paintRectPixels(writer.resolution())
    copy.setPageSize(QSizeF(rect.size()))
    copy.print_(writer)


def print_document(doc, printer):
    copy = doc.clone()
    copy.setDocumentMargin(0)
    copy.print_(printer)
