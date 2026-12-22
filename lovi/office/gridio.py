"""Файлы таблиц: XLSX (формулы, оформление, ширины, закрепление), CSV/TSV, PDF."""
import csv
import datetime
import io
import os

from .gridcore import Book, Sheet, col_name, literal, shown

KINDS = (".xlsx", ".xlsm", ".csv", ".tsv", ".txt")
NUMBER_FORMATS = {"num": "#,##0.00", "int": "#,##0", "money": '#,##0.00 "₸"', "pct": "0%", "date": "dd.mm.yyyy",
                  "text": "@"}


def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return load_xlsx(path)
    with open(path, "rb") as handle:
        raw = handle.read()
    for code in ("utf-8-sig", "cp1251", "latin-1"):
        try:
            text = raw.decode(code)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    if ext == ".tsv" or ("\t" in sample and sample.count("\t") >= sample.count(";")):
        delimiter = "\t"
    else:
        try:
            delimiter = csv.Sniffer().sniff(sample, ";,\t|").delimiter
        except csv.Error:
            delimiter = ";" if sample.count(";") > sample.count(",") else ","
    book = Book()
    sheet = book.sheets[0]
    sheet.name = os.path.splitext(os.path.basename(path))[0][:31] or "Лист 1"
    for r, row in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter)):
        for c, value in enumerate(row):
            if value != "":
                sheet.cells[(r, c)] = value
    return book


def _colour(value):
    try:
        rgb = value.rgb if value is not None else None
    except AttributeError:
        return None
    if isinstance(rgb, str) and len(rgb) == 8 and rgb not in ("00000000", "FF000000") and not rgb.startswith("00"):
        return "#" + rgb[2:]
    return None


def load_xlsx(path):
    from openpyxl import load_workbook
    source = load_workbook(path, data_only=False)
    book = Book()
    book.sheets = []
    for ws in source.worksheets:
        sheet = Sheet(ws.title)
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is None:
                    continue
                r, c = cell.row - 1, cell.column - 1
                value = cell.value
                if isinstance(value, datetime.datetime):
                    value = value.strftime("%d.%m.%Y") if not (value.hour or value.minute) else value.strftime("%d.%m.%Y %H:%M")
                elif isinstance(value, datetime.date):
                    value = value.strftime("%d.%m.%Y")
                elif not isinstance(value, (int, float, str)):
                    value = str(value)
                sheet.cells[(r, c)] = value
                style = {}
                if cell.font is not None:
                    if cell.font.b:
                        style["bold"] = True
                    if cell.font.i:
                        style["italic"] = True
                    if cell.font.u:
                        style["underline"] = True
                    colour = _colour(cell.font.color)
                    if colour and colour.upper() != "#000000":
                        style["fg"] = colour
                    if cell.font.sz and abs(float(cell.font.sz) - 11) > .1:
                        style["size"] = float(cell.font.sz)
                if cell.fill is not None and cell.fill.fill_type == "solid":
                    colour = _colour(cell.fill.fgColor)
                    if colour and colour.upper() != "#FFFFFF":
                        style["bg"] = colour
                if cell.alignment is not None and cell.alignment.horizontal in ("left", "center", "right"):
                    style["align"] = cell.alignment.horizontal
                if cell.alignment is not None and cell.alignment.wrap_text:
                    style["wrap"] = True
                fmt = cell.number_format or "General"
                if "%" in fmt:
                    style["fmt"] = "pct"
                elif "₸" in fmt or "$" in fmt or "₽" in fmt:
                    style["fmt"] = "money"
                elif "0.00" in fmt:
                    style["fmt"] = "num"
                if style:
                    sheet.styles[(r, c)] = style
        for letter, dim in ws.column_dimensions.items():
            if dim.width:
                from openpyxl.utils import column_index_from_string
                sheet.widths[column_index_from_string(letter) - 1] = int(dim.width * 7 + 10)
        for number, dim in ws.row_dimensions.items():
            if dim.height:
                sheet.heights[number - 1] = int(dim.height * 96 / 72)
        for merged in ws.merged_cells.ranges:
            sheet.spans.append((merged.min_row - 1, merged.min_col - 1, merged.max_row - merged.min_row + 1,
                                merged.max_col - merged.min_col + 1))
        if ws.freeze_panes:
            from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
            letter, number = coordinate_from_string(ws.freeze_panes)
            sheet.freeze = (number - 1, column_index_from_string(letter) - 1)
        book.sheets.append(sheet)
    if not book.sheets:
        book.sheets = [Sheet("Лист 1")]
    return book


def save(path, book):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".csv", ".tsv", ".txt"):
        return save_csv(path, book, "\t" if ext == ".tsv" else ";")
    if ext == ".pdf":
        return save_pdf(path, book)
    return save_xlsx(path, book)


def save_csv(path, book, delimiter):
    sheet = book.sheets[0]
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        out = csv.writer(handle, delimiter=delimiter)
        for r in range(sheet.last_row() + 1):
            out.writerow([shown(book.value(sheet, r, c), sheet.style(r, c).get("fmt", "auto"))
                          for c in range(sheet.last_col() + 1)])


def save_xlsx(path, book):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    out = Workbook()
    out.remove(out.active)
    thin = Side(style="thin", color="FFD9D2C7")
    for sheet in book.sheets:
        ws = out.create_sheet(sheet.name[:31] or "Лист")
        for (r, c), raw in sheet.cells.items():
            cell = ws.cell(row=r + 1, column=c + 1)
            if isinstance(raw, str) and raw.startswith("="):
                cell.value = english(raw)
            else:
                value = literal(raw)
                cell.value = value
            style = sheet.styles.get((r, c), {})
            if style:
                _style_cell(cell, style, Font, PatternFill, Alignment, Border, thin)
        for (r, c), style in sheet.styles.items():
            if (r, c) not in sheet.cells and style:
                _style_cell(ws.cell(row=r + 1, column=c + 1), style, Font, PatternFill, Alignment, Border, thin)
        for col, width in sheet.widths.items():
            ws.column_dimensions[col_name(col)].width = max(2, (width - 10) / 7)
        for row, height in sheet.heights.items():
            ws.row_dimensions[row + 1].height = height * 72 / 96
        for r, c, rows, cols in sheet.spans:
            ws.merge_cells(start_row=r + 1, start_column=c + 1, end_row=r + rows, end_column=c + cols)
        if sheet.freeze != (0, 0):
            ws.freeze_panes = f"{col_name(sheet.freeze[1])}{sheet.freeze[0] + 1}"
    out.save(path)


def _style_cell(cell, style, Font, PatternFill, Alignment, Border, thin):
    colour = style.get("fg", "#000000").lstrip("#")
    cell.font = Font(bold=style.get("bold", False), italic=style.get("italic", False),
                     underline="single" if style.get("underline") else None, color="FF" + colour.upper(),
                     size=style.get("size", 11))
    if style.get("bg"):
        cell.fill = PatternFill("solid", fgColor="FF" + style["bg"].lstrip("#").upper())
    if style.get("align") or style.get("wrap"):
        cell.alignment = Alignment(horizontal=style.get("align"), wrap_text=bool(style.get("wrap")), vertical="center")
    if style.get("fmt") in NUMBER_FORMATS:
        cell.number_format = NUMBER_FORMATS[style["fmt"]]
    if style.get("border"):
        cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)


def english(formula):
    """Русские имена функций → английские и «;» → «,», чтобы Excel понял формулу."""
    from .gridcore import ALIASES
    import re
    out, pieces = [], re.split(r'("(?:[^"]|"")*")', formula)
    bare = "".join(p for p in pieces if not p.startswith('"'))
    # «ОКРУГЛ(2,5;0)» и «B2*0,12»: запятая здесь десятичная, а не между аргументами
    decimal = ";" in bare or not re.search(r"[A-Za-zА-Яа-яЁё.]\s*\(", bare)
    for piece in pieces:
        if piece.startswith('"'):
            out.append(piece)
            continue
        piece = re.sub(r"([A-Za-zА-Яа-яЁё.]+)\s*\(", lambda m: ALIASES.get(m.group(1).upper(), m.group(1).upper()) + "(",
                       piece)
        if decimal:
            piece = re.sub(r"(?<=\d),(?=\d)", ".", piece)
        piece = piece.replace(";", ",")
        out.append(piece)
    return "".join(out)


def save_pdf(path, book):
    """Таблица листа в PDF: альбомный A4, сетка, заголовки столбцов, перенос на страницы."""
    from PySide6.QtCore import QMarginsF, QRectF, QSizeF, Qt
    from PySide6.QtGui import QColor, QFont, QPageLayout, QPageSize, QPainter, QPdfWriter, QPen
    sheet = book.sheets[0]
    writer = QPdfWriter(path)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Landscape, QMarginsF(12, 12, 12, 12),
                                     QPageLayout.Millimeter))
    writer.setResolution(96)
    writer.setCreator("LOVI Studio")
    p = QPainter(writer)
    try:
        page = writer.pageLayout().paintRectPixels(96)
        rows, cols = sheet.last_row() + 1, sheet.last_col() + 1
        widths = [sheet.widths.get(c, 96) for c in range(cols)]
        face = QFont("Arial")
        face.setPixelSize(12)
        y, high = 0, 24
        for r in range(rows):
            if r in sheet.hidden:
                continue
            row_high = sheet.heights.get(r, high)
            if y + row_high > page.height():
                writer.newPage()
                y = 0
            x = 0
            for c in range(cols):
                w = widths[c]
                if x + w > page.width():
                    break
                rect = QRectF(x, y, w, row_high)
                style = sheet.style(r, c)
                if style.get("bg"):
                    p.fillRect(rect, QColor(style["bg"]))
                p.setPen(QPen(QColor("#D9D2C7"), .6))
                p.drawRect(rect)
                cell_face = QFont(face)
                cell_face.setBold(bool(style.get("bold")))
                cell_face.setItalic(bool(style.get("italic")))
                p.setFont(cell_face)
                p.setPen(QColor(style.get("fg", "#1D1B18")))
                value = book.value(sheet, r, c)
                text = shown(value, style.get("fmt", "auto"))
                align = {"left": Qt.AlignLeft, "center": Qt.AlignHCenter, "right": Qt.AlignRight}.get(
                    style.get("align"), Qt.AlignRight if isinstance(value, (int, float)) and not isinstance(value, bool) else Qt.AlignLeft)
                p.drawText(rect.adjusted(5, 0, -5, 0), align | Qt.AlignVCenter, text)
                x += w
            y += row_high
    finally:
        p.end()
