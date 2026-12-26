"""Правка таблицы Excel словами из чата: ячейки, формулы на столбец, новые строки, замена текста.

Правится копия исходного файла через openpyxl, поэтому оформление, ширины и другие листы остаются.
Правки составляет модель, а в таблице может быть чужой текст, поэтому формулы — только из известного
списка функций: ссылок в интернет и запуска программ среди них нет."""
import copy
import os
import re
import zipfile

from ..office import gridcore, gridio
from ..toolwork import Failed
from . import docs

KINDS = (".xlsx", ".xlsm")
MOST = 20_000             # ячеек за одну правку
HEAVY = 300_000_000       # распакованный размер: защита от «архивных бомб»
TWINS = str.maketrans("АВЕКМНОРСТХавекмнорстх", "ABEKMHOPCTXabekmhopctx")   # «С2» кириллицей
SPLIT = re.compile(r"\s*(?:=>|->|→)\s*")
PLACE = re.compile(r"(?:'?([^'!|]+?)'?\s*!\s*)?\$?([A-Z]{1,3})\$?([1-9]\d{0,6})(?:\s*:\s*\$?([A-Z]{1,3})\$?([1-9]\d{0,6}))?", re.I)
ROW = re.compile(r"(?:'?([^'!|+]+?)'?\s*!\s*)?\+\s*(\S.*)")
TWIN_REF = re.compile(r"(?<![\w.$])\$?[АВЕКМНОРСТХавекмнорстх]{1,3}\$?\d+(?![\w(])")


def formula(text):
    """Формула словами модели → формула для Excel. Незнакомое не пропускаем."""
    pieces = re.split(r'("(?:[^"]|"")*")', str(text).strip())
    made = gridio.english("".join(p if p.startswith('"') else TWIN_REF.sub(lambda m: m[0].translate(TWINS), p)
                                  for p in pieces))
    bare = re.sub(r'"(?:[^"]|"")*"', '""', made)
    unknown = [n for n in re.findall(r"([^\W\d][\w.]*)\s*\(", bare) if n not in gridcore.NAMES]
    if unknown:
        raise Failed(f"функцию {unknown[0]} в формулу поставить не могу")
    try:
        if len(made) < 2 or re.search(r"[|\[\]{}#@]", bare):
            raise ValueError
        gridcore.Parser(gridcore.tokenize(made[1:])).parse()
    except (gridcore.FormulaError, ValueError, TypeError, IndexError):
        raise Failed(f"формула не читается: {text}") from None
    return made


def _value(raw):
    """Значение ячейки: формула, число, процент или текст (коды и телефоны остаются текстом)."""
    text = raw.strip()
    if text.startswith("="):
        return formula(text)
    if len(text) > 1 and text[0] + text[-1] in ("«»", '""', "''"):
        text = text[1:-1].strip()
    if not text:
        return None
    if text.endswith("%") and docs.number(text[:-1]) is not None:
        return docs.number(text[:-1]) / 100
    amount = docs.number(text)
    return text if amount is None else amount


def _spot(ws, row, col):
    """Ячейка, а внутри объединённых — их левая верхняя: остальные только для чтения."""
    for area in ws.merged_cells.ranges:
        if area.min_row <= row <= area.max_row and area.min_col <= col <= area.max_col:
            return ws.cell(area.min_row, area.min_col)
    return ws.cell(row, col)


def _put(ws, row, col, value, like=None):
    cell = _spot(ws, row, col)
    if like is not None and not cell.has_style and like.has_style:
        cell._style = copy.copy(like._style)
        if like.is_date and like.row == row:   # слева дата, а здесь сумма: формат даты не нужен
            cell.number_format = "General"
    cell.value = value
    return cell


def _sheet(book, name):
    if not name:
        return book.active if hasattr(book.active, "cell") else book.worksheets[0]
    for ws in book.worksheets:
        if ws.title.lower() == name.strip().lower():
            return ws
    raise Failed(f"листа «{name.strip()}» в таблице нет")


def _fill(book, found, raw, touched):
    from openpyxl.formula.translate import Translator
    from openpyxl.utils import column_index_from_string, get_column_letter
    ws = _sheet(book, found[1])
    top, left = int(found[3]), column_index_from_string(found[2].upper())
    bottom, right = (int(found[5]), column_index_from_string(found[4].upper())) if found[4] else (top, left)
    top, bottom, left, right = min(top, bottom), max(top, bottom), min(left, right), max(left, right)
    if (bottom - top + 1) * (right - left + 1) > MOST or bottom > 1_048_576:
        raise Failed("слишком большой кусок таблицы за один раз")
    value = _value(raw)
    percent = raw.strip().endswith("%") and isinstance(value, float)
    first = f"{get_column_letter(left)}{top}"
    for row in range(top, bottom + 1):
        for col in range(left, right + 1):
            here = value
            if isinstance(value, str) and value.startswith("="):
                here = Translator(value, origin=first).translate_formula(f"{get_column_letter(col)}{row}")
            cell = _put(ws, row, col, here, ws.cell(row, col - 1) if col > 1 else None)
            if percent and "%" not in cell.number_format:
                cell.number_format = "0%" if round(value * 100, 6).is_integer() else "0.00%"
            touched.append((ws.title, cell.row, cell.column))


def _append(book, found, touched):
    ws = _sheet(book, found[1])
    last = max((row for (row, _), cell in ws._cells.items() if cell.value not in (None, "")), default=0)
    for col, raw in enumerate(re.split(r"\s*\|\s*", found[2].strip().strip("|").strip()), 1):
        value = _value(raw)
        if value is not None:
            cell = _put(ws, last + 1, col, value, ws.cell(last, col) if last > 1 else None)
            touched.append((ws.title, cell.row, cell.column))


def _swap(book, old, new, touched):
    """«было => стало»: сначала ячейки целиком, если таких нет — кусок текста внутри ячеек."""
    old = old.strip(" «»\"'")
    amount, cells = docs.number(old), [(ws, c) for ws in book.worksheets for c in list(ws._cells.values())
                                       if c.value not in (None, "") and c.data_type != "f"]
    whole = [(ws, c) for ws, c in cells if str(c.value).strip() == old
             or amount is not None and not isinstance(c.value, (str, bool)) and c.value == amount]
    for ws, cell in whole:
        cell.value = _value(new)
        touched.append((ws.title, cell.row, cell.column))
    if whole or not old:
        return bool(whole)
    inside = [(ws, c) for ws, c in cells if isinstance(c.value, str) and old in c.value]
    for ws, cell in inside:
        cell.value = cell.value.replace(old, new.strip(" «»\"'"))
        cell.data_type = "s"
        touched.append((ws.title, cell.row, cell.column))
    return bool(inside)


def _place(book, text):
    """Адрес ячейки или None. Кириллическая «С2» — адрес, только если такого текста в таблице нет."""
    found = PLACE.fullmatch(text)
    if found or not re.search(r"\d", text):
        return found
    if any(str(c.value).strip() == text for ws in book.worksheets for c in ws._cells.values()):
        return None
    name, mark, spot = text.rpartition("!")
    return PLACE.fullmatch(name + mark + spot.translate(TWINS))


def edit(path, out, changes):
    """Внести правки в копию. Возвращает строки для человека: что изменилось и что посчиталось."""
    from openpyxl import load_workbook
    try:
        with zipfile.ZipFile(path) as box:
            if sum(part.file_size for part in box.infolist()) > HEAVY:
                raise Failed("таблица слишком большая")
            lost = any(name.startswith(("xl/charts/", "xl/drawings/drawing")) for name in box.namelist())
        book = load_workbook(path, keep_vba=path.lower().endswith(".xlsm"))
    except Failed:
        raise
    except Exception:
        raise Failed(f"{os.path.basename(path)} не открылась: файл повреждён или под паролем") from None
    touched, missed, seen = [], [], 0
    for line in str(changes or "").splitlines():
        line = line.strip().strip("`").strip()
        parts = SPLIT.split(line, maxsplit=1)
        if len(parts) == 2 and parts[0]:
            seen += 1
            found = _place(book, parts[0].strip(" «»\"`"))
            if found:
                _fill(book, found, parts[1], touched)
            elif not _swap(book, parts[0], parts[1], touched):
                missed.append(parts[0])
        elif row := ROW.fullmatch(line):
            seen += 1
            _append(book, row, touched)
    if not seen:
        raise Failed("не понял, что менять: нужны строки «D5 => 1200», «+ Лак | 3» или «было => стало»")
    if not touched:
        raise Failed("в таблице не нашлось: " + ", ".join(missed[:3]))
    try:
        book.save(out)
    finally:
        book.close()
    notes = [f"изменено ячеек: {len(set(touched))}" + _counted(out, touched)]
    if missed:
        notes.append("не нашлось дословно: " + ", ".join(f"«{m}»" for m in missed[:3]))
    if lost:
        notes.append("в исходнике были диаграммы или рисунки, в копию они могли не перейти. Исходник цел")
    return notes


def _counted(path, touched):
    """Что вышло в новых формулах: сам Excel посчитает при открытии, а человеку и модели видно сразу."""
    book, lines = gridio.load(path), []
    for title, row, col in dict.fromkeys(touched):
        sheet = book.sheet_named(title)
        if not str(sheet.raw(row - 1, col - 1)).startswith("="):
            continue
        value = book.value(sheet, row - 1, col - 1)
        lines.append(f"{gridcore.ref_name(row - 1, col - 1)} = "
                     f"{gridcore.shown(value, sheet.style(row - 1, col - 1).get('fmt', 'auto'))}")
    if not lines:
        return ""
    return ". Посчитано: " + ", ".join(lines if len(lines) <= 6 else [*lines[:3], "…", *lines[-2:]])
