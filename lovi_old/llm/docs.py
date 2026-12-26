"""Документы из разговора: PDF, Word, Excel, TXT. Без сторонних библиотек: Word и Excel — это
zip с XML, PDF печатает сам Qt."""
import os
import re
import zipfile
from xml.sax.saxutils import escape

TITLES = {"pdf": "Документ PDF", "docx": "Документ Word", "xlsx": "Таблица Excel",
          "txt": "Текстовый файл"}
_FORMATS = (("xlsx", r"xlsx?|excel|эксел\w*|ексел\w*"), ("docx", r"docx?|word|ворд\w*"),
            ("pdf", r"pdf|пдф\w*"), ("txt", r"txt|тхт|текстов\w+ (?:файл\w*|документ\w*)"))
_MAKE = (r"\b(сделай|создай|составь|напиши|выдай|выдать|дай|подготовь|сформируй|оформи|сгенерируй|"
         r"сохрани|скинь|пришли|собери|выведи|экспортируй|хочу|нужен|нужна|нужно|нужны)")
# это работа с готовыми файлами: ей занимаются инструменты
_FILEWORK = (r"конверт|преобразуй|переделай|сожми|сжать|объедини|склей|раздели|разрежь|распознай|"
             r"поверни|страниц|лист(?:ы|ов) |из (?:этих )?(?:фото|картин|снимк|скан)|\bqr\b|скача")
_THIS = (r"^\W*(?:а )?(?:теперь )?(?:пожалуйста )?"
         r"(?:(?:сохрани|скинь|оформи|сделай|дай|выдай|переведи|экспортируй|пришли)\w*\s+)?(?:мне\s+)?"
         r"(?:(?:это|этот ответ|этот текст|е[гё]о|их|е[её]|вс[её] это|последний ответ|ответ|выше)\s+)?"
         r"(?:в|как|файлом в)\s+(?:формате?\s+)?(?:файл\s+)?\.?(?:%s)(?:\s+(?:файл\w*|документ\w*))?"
         r"(?:\s+пожалуйста)?\W*$")
_NEW = r"конспект|выжимк|резюм|перескаж|списо?к|таблиц|план|отч[её]т|напиши|составь|смет|график"


def wanted(question, attached=False):
    """(формат, это_про_прошлый_ответ) или None. «Выдай план в Word» → ("docx", False)."""
    text = question.lower().replace("ё", "е").strip()
    if re.match(r"(как|почему|зачем|что такое|можешь ли|умеешь|где)\b", text):
        return None
    for fmt, names in _FORMATS:
        asked = re.search(rf"(?:\bв\s+|формат\w*\s+|файл\w*\s+|документ\w*\s+|\.)(?:{names})\b|"
                          rf"\b(?:{names})(?:[- ](?:файл\w*|документ\w*|таблиц\w*)|ом\b|кой\b)", text)
        if not asked:
            continue
        if re.search(_FILEWORK, text) or (attached and not re.search(_NEW, text)):
            return None
        if not attached and re.search(_THIS % names, text):
            return fmt, True
        return (fmt, False) if re.search(_MAKE, text) else None
    return None


def instruction(fmt):
    table = (" Данные дай таблицей Markdown (| столбец | столбец |). Шапка таблицы — строка 1, столбцы A, B, C… "
             "Суммы и расчёты не считай сам, пиши формулой Excel прямо в ячейку: =B2*C2, =СУММ(D2:D9)."
             if fmt == "xlsx" else
             " Оформи в Markdown: заголовок, подзаголовки, списки, при необходимости таблицы.")
    return ("\n\nСейчас программа сама сохранит твой ответ в файл ." + fmt + ". Напиши только "
            "содержимое документа, без вступлений и без слов про файл." + table +
            " Первая строка — заголовок с #.")


# --- разбор ---------------------------------------------------------------------------
def plain(text):
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"(\*\*|__|`|(?<!\w)[*_](?=\S)|(?<=\S)[*_](?!\w))", "", text)


def blocks(markdown):
    """[("h", уровень, текст) | ("p", текст) | ("li", метка, текст) | ("table", строки) | ("code", текст)]"""
    lines, found, i = markdown.replace("\r", "").split("\n"), [], 0
    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("```"):
            code = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            if code:  # документ, целиком обёрнутый в ```, — это не код
                if line[3:].strip() in ("markdown", "md"):
                    found += blocks("\n".join(code))
                else:
                    found.append(("code", "\n".join(code)))
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip().replace("\\|", "|")
                         for c in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))]
                if not all(re.fullmatch(r":?-{2,}:?|-?", c) for c in cells):
                    rows.append(cells)
                i += 1
            if rows:
                found.append(("table", rows))
            continue
        elif head := re.match(r"(#{1,6})\s+(.*)", line):
            found.append(("h", min(3, len(head[1])), head[2].strip(" #")))
        elif item := re.match(r"([-*+•]|\d{1,3}[.)])\s+(.*)", line):
            mark = "•" if not item[1][0].isdigit() else item[1]
            found.append(("li", mark, item[2]))
        elif line and not re.fullmatch(r"([-*_]\s*){3,}", line):
            found.append(("p", line.lstrip("> ")))
        i += 1
    return found


def name_for(markdown, question):
    heads = [b[2] for b in blocks(markdown) if b[0] == "h"]
    text = plain(heads[0] if heads else question)
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", text)
    return " ".join(text.split())[:60].strip(" .") or "Документ"


def _free(folder, name, ext):
    path, number = os.path.join(folder, f"{name}.{ext}"), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{name} {number}.{ext}")
        number += 1
    return path


# --- запись ----------------------------------------------------------------------------
def write(markdown, fmt, folder, question=""):
    parsed = blocks(markdown)
    if not parsed:
        raise ValueError("в ответе нет текста для документа")
    os.makedirs(folder, exist_ok=True)
    path = _free(folder, name_for(markdown, question), fmt)
    {"txt": _txt, "docx": _docx, "xlsx": _xlsx, "pdf": _pdf}[fmt](parsed, path)
    return path


def _txt(parsed, path):
    out = []
    for block in parsed:
        if block[0] == "h":
            out += ["", plain(block[2]), ""]
        elif block[0] == "li":
            out.append(f"{block[1]} {plain(block[2])}")
        elif block[0] == "table":
            out += ["", *("\t".join(map(plain, row)) for row in block[1]), ""]
        else:
            out.append(plain(block[1]) if block[0] == "p" else block[1])
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    with open(path, "w", encoding="utf-8-sig", newline="\r\n") as file:  # чтобы Блокнот не гадал
        file.write(text + "\n")


def _html(text):
    parts = re.split(r"\*\*(.+?)\*\*", text)
    return "".join(f"<b>{escape(plain(p))}</b>" if i % 2 else escape(plain(p))
                   for i, p in enumerate(parts))


def html(parsed):
    out = []
    for block in parsed:
        if block[0] == "h":
            out.append(f"<h{block[1]}>{_html(block[2])}</h{block[1]}>")
        elif block[0] == "li":
            out.append(f"<p style='margin-left:18px;margin-top:2px;margin-bottom:2px'>"
                       f"{escape(block[1])} {_html(block[2])}</p>")
        elif block[0] == "table":
            rows = "".join("<tr>" + "".join(
                f"<td>{'<b>' + _html(c) + '</b>' if n == 0 else _html(c)}</td>" for c in row) + "</tr>"
                for n, row in enumerate(block[1]))
            out.append(f"<table border='1' cellspacing='0' cellpadding='5' width='100%'>{rows}</table>")
        elif block[0] == "code":
            out.append(f"<pre>{escape(block[1])}</pre>")
        else:
            out.append(f"<p>{_html(block[1])}</p>")
    return "".join(out)


def _pdf(parsed, path):
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument
    writer = QPdfWriter(path)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait,
                                     QMarginsF(18, 18, 18, 18), QPageLayout.Millimeter))
    document = QTextDocument()
    font = QFont()
    font.setPointSize(11)
    document.setDefaultFont(font)
    document.setHtml(html(parsed))
    document.print_(writer)
    if not os.path.isfile(path):
        raise OSError("не получилось записать PDF")


_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def _x(text):
    return escape(_BAD.sub("", text))


_NS = "http://schemas.openxmlformats.org/"
_TYPES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          f'<Types xmlns="{_NS}package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>{}</Types>')
_MAIN = "application/vnd.openxmlformats-officedocument."


def _part(name, kind):
    return f'<Override PartName="/{name}" ContentType="{_MAIN}{kind}+xml"/>'


def _rels(items):
    body = "".join(f'<Relationship Id="rId{i}" Type="{_NS}officeDocument/2006/relationships/{kind}" '
                   f'Target="{target}"/>' for i, (kind, target) in enumerate(items, 1))
    return f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{_NS}package/2006/relationships">{body}</Relationships>'


def _runs(text, bold=False):
    out = []
    for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if part:
            mark = "<w:rPr><w:b/></w:rPr>" if bold or i % 2 else ""
            out.append(f'<w:r>{mark}<w:t xml:space="preserve">{_x(plain(part))}</w:t></w:r>')
    return "".join(out)


def _docx(parsed, path):
    w = f'xmlns:w="{_NS}wordprocessingml/2006/main"'
    body = []
    for block in parsed:
        if block[0] == "h":
            body.append(f'<w:p><w:pPr><w:pStyle w:val="Heading{block[1]}"/></w:pPr>{_runs(block[2])}</w:p>')
        elif block[0] == "li":
            body.append('<w:p><w:pPr><w:spacing w:after="40"/><w:ind w:left="567" w:hanging="283"/>'
                        f'</w:pPr>{_runs(block[1] + " " + block[2])}</w:p>')
        elif block[0] == "table":
            columns = max(map(len, block[1]))
            edges = "".join(f'<w:{side} w:val="single" w:sz="4" w:color="999999"/>' for side in
                            ("top", "left", "bottom", "right", "insideH", "insideV"))
            grid = "".join(f'<w:gridCol w:w="{9360 // columns}"/>' for _ in range(columns))
            rows = "".join("<w:tr>" + "".join(
                f"<w:tc><w:p>{_runs(cell, n == 0)}</w:p></w:tc>"
                for cell in row + [""] * (columns - len(row))) + "</w:tr>"
                for n, row in enumerate(block[1]))
            body.append(f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{edges}'
                        f'</w:tblBorders></w:tblPr><w:tblGrid>{grid}</w:tblGrid>{rows}</w:tbl><w:p/>')
        elif block[0] == "code":
            body += [f'<w:p><w:r><w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/></w:rPr>'
                     f'<w:t xml:space="preserve">{_x(line)}</w:t></w:r></w:p>'
                     for line in block[1].split("\n")]
        else:
            body.append(f"<w:p>{_runs(block[1])}</w:p>")
    page = ('<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" '
            'w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>')
    styles = "".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/>'
        f'<w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/>'
        f'<w:outlineLvl w:val="{n - 1}"/></w:pPr><w:rPr><w:b/><w:sz w:val="{size}"/></w:rPr></w:style>'
        for n, size in ((1, 32), (2, 28), (3, 24)))
    styles = (f'<w:styles {w}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" '
              'w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
              f'</w:style>{styles}</w:styles>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("[Content_Types].xml", _TYPES.format(
            _part("word/document.xml", "wordprocessingml.document.main")
            + _part("word/styles.xml", "wordprocessingml.styles")))
        file.writestr("_rels/.rels", _rels([("officeDocument", "word/document.xml")]))
        file.writestr("word/_rels/document.xml.rels", _rels([("styles", "styles.xml")]))
        file.writestr("word/styles.xml", styles)
        file.writestr("word/document.xml", f'<w:document {w}><w:body>{"".join(body)}{page}</w:body></w:document>')


def number(text):
    """«1 250,5» → 1250.5. Телефоны, коды с нулём впереди и длинные номера остаются текстом."""
    packed = re.sub(r"(?<=\d)[   ](?=\d{3}\b)", "", text.strip()).replace(",", ".")
    if re.fullmatch(r"-?(0|[1-9]\d{0,11})(\.\d+)?", packed):
        return float(packed) if "." in packed else int(packed)
    return None


def _column(index):
    name = ""
    index += 1
    while index:
        index, rest = divmod(index - 1, 26)
        name = chr(65 + rest) + name
    return name


def _formulas(rows):
    """{(строка, столбец): (формула, значение)} для ячеек, начинающихся с «=». Непонятные остаются текстом."""
    if not any(str(cell).strip(" `*").startswith("=") for row in rows for cell in row):
        return {}
    from ..office import gridcore
    from ..toolwork import Failed
    from . import tableedit
    book, made = gridcore.Book(), {}
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            text = str(cell).strip(" `*")
            if text.startswith("="):
                try:
                    made[r, c] = text = tableedit.formula(text)
                except Failed:
                    continue
            book.sheets[0].cells[r, c] = text if (r, c) in made else number(plain(text)) or plain(text)
    return {spot: (text, book.value(book.sheets[0], *spot)) for spot, text in made.items()}


def _counted(ref, formula, value):
    """Ячейка с формулой и уже посчитанным значением: его видно и в предпросмотре, без Excel."""
    from ..office import gridcore
    if isinstance(value, bool):
        kind, shown = ' t="b"', int(value)
    elif isinstance(value, (int, float)):
        kind, shown = "", value
    else:
        kind, shown = ' t="str"', "" if value in gridcore.ERRORS else gridcore.shown(value)
    shown = f"<v>{_x(str(shown))}</v>" if shown != "" else ""
    return f'<c r="{ref}"{kind if shown else ""}><f>{_x(formula[1:])}</f>{shown}</c>'


def _sheet(rows, header):
    wide = [max((len(plain(row[i])) for row in rows if i < len(row)), default=0)
            for i in range(max(map(len, rows)))]
    columns = "".join(f'<col min="{i}" max="{i}" width="{min(60, max(10, n + 3))}" customWidth="1"/>'
                      for i, n in enumerate(wide, 1))
    data, formulas = [], _formulas(rows)
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in enumerate(row):
            ref, text = f"{_column(c)}{r}", plain(value)
            if (r - 1, c) in formulas:
                cells.append(_counted(ref, *formulas[r - 1, c]))
                continue
            style = ' s="1"' if header and r == 1 else ""
            amount = None if style else number(text)
            if amount is None:  # строка внутри ячейки: формулой Excel её не посчитает
                cells.append(f'<c r="{ref}" t="inlineStr"{style}><is><t xml:space="preserve">'
                             f'{_x(text[:32000])}</t></is></c>')
            else:
                cells.append(f'<c r="{ref}"><v>{amount}</v></c>')
        data.append(f'<row r="{r}">{"".join(cells)}</row>')
    return (f'<worksheet xmlns="{_NS}spreadsheetml/2006/main"><cols>{columns}</cols>'
            f'<sheetData>{"".join(data)}</sheetData></worksheet>')


def sheets(parsed):
    """[(имя листа, строки, есть_шапка)]: каждая таблица — свой лист; без таблиц — строки в столбец."""
    found, head = [], ""
    for block in parsed:
        if block[0] == "h":
            head = plain(block[2])
        elif block[0] == "table":
            name = re.sub(r"[\[\]:*?/\\']", " ", head)[:28].strip() or "Лист"
            taken = {n.lower() for n, *_ in found}
            base, count = name, 2
            while name.lower() in taken:
                name, count = f"{base} {count}", count + 1
            found.append((name, block[1], True))
    if not found:
        rows = [[b[2] if b[0] in ("h", "li") else b[1]] for b in parsed]
        found.append(("Лист", rows, False))
    return found


def _xlsx(parsed, path):
    main = f"{_NS}spreadsheetml/2006/main"
    pages = sheets(parsed)
    styles = (f'<styleSheet xmlns="{main}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
              '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill>'
              '<patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
              '</fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
              '<cellXfs count="2"><xf xfId="0"/><xf fontId="1" xfId="0" applyFont="1"/></cellXfs></styleSheet>')
    listed = "".join(f'<sheet name="{escape(name, {chr(34): "&quot;"})}" sheetId="{i}" r:id="rId{i}"/>'
                     for i, (name, *_) in enumerate(pages, 1))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as file:
        parts = _part("xl/workbook.xml", "spreadsheetml.sheet.main") + _part("xl/styles.xml", "spreadsheetml.styles")
        for i, (_, rows, header) in enumerate(pages, 1):
            parts += _part(f"xl/worksheets/sheet{i}.xml", "spreadsheetml.worksheet")
            file.writestr(f"xl/worksheets/sheet{i}.xml", _sheet(rows, header))
        file.writestr("[Content_Types].xml", _TYPES.format(parts))
        file.writestr("_rels/.rels", _rels([("officeDocument", "xl/workbook.xml")]))
        file.writestr("xl/_rels/workbook.xml.rels", _rels(
            [("worksheet", f"worksheets/sheet{i}.xml") for i in range(1, len(pages) + 1)]
            + [("styles", "styles.xml")]))
        file.writestr("xl/styles.xml", styles)
        file.writestr("xl/workbook.xml", f'<workbook xmlns="{main}" xmlns:r="{_NS}officeDocument/2006/relationships">'
                      f"<sheets>{listed}</sheets></workbook>")
