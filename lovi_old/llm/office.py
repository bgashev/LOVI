"""Текст из Excel и PowerPoint без лишних библиотек. Файлы чужие: читаем только XML,
каждую часть — не больше LIMIT байт, ничего из них не запускаем."""
import datetime
import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree as ET

LIMIT = 8_000_000       # байт одной части: защита от «архивных бомб»
STRINGS = 200_000       # общих строк Excel держим не больше
DATES = {14, 15, 16, 17, 18, 19, 20, 21, 22, 45, 46, 47}


def _part(box, name):
    try:
        with box.open(name) as part:
            return part.read(LIMIT)
    except KeyError:
        return b""


def _walk(data):
    """Законченные элементы по порядку; обрезанный хвост просто пропускаем."""
    try:
        for _, node in ET.iterparse(io.BytesIO(data)):
            node.tag = node.tag.rsplit("}", 1)[-1]
            yield node
    except ET.ParseError:
        return


def _links(box, name):
    """{Id: путь внутри архива} из файла связей части name."""
    folder, file = posixpath.split(name)
    found = {}
    for node in _walk(_part(box, f"{folder}/_rels/{file}.rels")):
        if node.tag == "Relationship":
            target = node.get("Target", "")
            found[node.get("Id")] = target.lstrip("/") if target.startswith("/") \
                else posixpath.normpath(posixpath.join(folder, target))
    return found


def _rid(node):
    return next((value for key, value in node.attrib.items() if key.endswith("}id")), "")


# --- Excel -----------------------------------------------------------------------------
def _column(ref):
    number = 0
    for letter in re.match(r"[A-Z]*", ref).group():
        number = number * 26 + ord(letter) - 64
    return number - 1


def _date_styles(box):
    """Номера стилей ячеек, в которых число — это дата."""
    custom, styles, inside = set(), [], []
    for node in _walk(_part(box, "xl/styles.xml")):
        if node.tag == "numFmt":
            code = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", node.get("formatCode", "").lower())
            if re.search(r"[ydhs]|m{1,4}(?![#0])", code) and "general" not in code:
                custom.add(int(node.get("numFmtId", 0)))
        elif node.tag == "xf":
            inside.append(int(node.get("numFmtId", 0)))
        elif node.tag == "cellXfs":
            styles = inside[-len(node):] if len(node) else []
    return {n for n, fmt in enumerate(styles) if fmt in DATES | custom}


def _number(raw, date):
    try:
        value = float(raw)
    except ValueError:
        return raw
    if date and 0 <= value < 2_958_466:
        moment = datetime.datetime(1899, 12, 30) + datetime.timedelta(days=value)
        if value < 1:
            return moment.strftime("%H:%M")
        return moment.strftime("%d.%m.%Y" if value == int(value) else "%d.%m.%Y %H:%M")
    return str(int(value)) if value == int(value) and abs(value) < 1e15 else f"{value:.10g}"


def _computed(path):
    """Книга с нашим расчётом: нужна, когда в файле формула есть, а посчитанного значения нет."""
    from ..office import gridio
    try:
        return gridio.load(path) if posixpath.splitext(path.lower())[1] in (".xlsx", ".xlsm") else None
    except Exception:
        return None


def read_excel(path, limit):
    """Листы текстом: сверху буквы столбцов, слева номер строки — по ним модель правит ячейки."""
    with zipfile.ZipFile(path) as box:
        shared = []
        for node in _walk(_part(box, "xl/sharedStrings.xml")):
            if node.tag == "si":  # фонетические подсказки (rPh) не берём
                shared.append("".join(
                    t.text or "" for child in node if child.tag in ("t", "r")
                    for t in child.iter("t")))
                node.clear()
                if len(shared) >= STRINGS:
                    break
        dates = _date_styles(box)
        links = _links(box, "xl/workbook.xml")
        sheets = [(n.get("name", "Лист"), links.get(_rid(n)))
                  for n in _walk(_part(box, "xl/workbook.xml")) if n.tag == "sheet"]
        out, size, book, formulas = [], 0, None, 0
        for title, part in sheets:
            if size > limit or not part:
                break
            rows, wide = [], 0
            for node in _walk(_part(box, part)):
                if node.tag != "row":
                    continue
                cells = []
                for cell in node.findall("c"):
                    kind = cell.get("t", "n")
                    raw = cell.findtext("v") or ""
                    if kind == "s":
                        value = shared[int(raw)] if raw.isdigit() and int(raw) < len(shared) else ""
                    elif kind == "inlineStr":
                        value = "".join(t.text or "" for t in cell.iter("t"))
                    elif kind == "b":
                        value = "да" if raw == "1" else "нет"
                    elif kind == "n" and raw:
                        value = _number(raw, int(cell.get("s", 0)) in dates)
                    else:
                        value = raw
                    formula = cell.findtext("f") or ""
                    if formula and not raw and cell.get("r"):
                        from ..office import gridcore
                        book = book or _computed(path)
                        sheet, spot = book and book.sheet_named(title), gridcore.parse_ref(cell.get("r"))
                        if sheet and spot:
                            value = gridcore.shown(book.value(sheet, *spot), sheet.style(*spot).get("fmt", "auto"))
                    if formula and formulas < 40:   # дальше формулы обычно те же, а место в памяти модели дорогое
                        formulas += 1
                        value += f" [={formula}]"
                    at = _column(cell.get("r", "")) if cell.get("r") else len(cells)
                    cells += [""] * (min(at, 200) - len(cells))
                    cells.append(re.sub(r"\s+", " ", value).strip())
                node.clear()
                line = "\t".join(cells).rstrip()
                if line:
                    wide = max(wide, len(cells))
                    rows.append(f"{node.get('r') or len(rows) + 1}\t{line}")
                    size += len(line)
                if size > limit:
                    break
            if rows:
                from ..office.gridcore import col_name
                head = "№\t" + "\t".join(map(col_name, range(wide)))
                out.append(f"Лист «{title}»:\n" + "\n".join([head, *rows]))
    return "\n\n".join(out)


# --- PowerPoint ------------------------------------------------------------------------
def _paragraphs(data):
    out = []
    for node in _walk(data):
        if node.tag == "p":
            line = "".join(t.text or "" for t in node.iter("t")).strip()
            if line:
                out.append(line)
    return out


def read_slides(path, limit):
    with zipfile.ZipFile(path) as box:
        links = _links(box, "ppt/presentation.xml")
        slides = [links.get(_rid(n)) for n in _walk(_part(box, "ppt/presentation.xml"))
                  if n.tag == "sldId"]
        out, size = [], 0
        for number, part in enumerate(filter(None, slides), 1):
            lines = _paragraphs(_part(box, part))
            for target in _links(box, part).values():
                if "notesSlide" in target:
                    notes = [x for x in _paragraphs(_part(box, target)) if not x.isdigit()]
                    if notes:
                        lines.append("Заметки докладчика: " + " ".join(notes))
            if lines:
                out.append(f"Слайд {number}:\n" + "\n".join(lines))
                size += len(out[-1])
            if size > limit:
                break
    return "\n\n".join(out)


KINDS = {".xlsx": (read_excel, "таблица Excel"), ".xlsm": (read_excel, "таблица Excel"),
         ".pptx": (read_slides, "презентация")}


def read(path, limit):
    reader, what = KINDS[posixpath.splitext(path.lower())[1]]
    try:
        return reader(path, limit)
    except Exception as error:  # битый или зашифрованный файл
        raise ValueError(f"{what} не открылась") from error
