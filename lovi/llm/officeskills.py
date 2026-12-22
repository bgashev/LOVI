"""Навыки чата для документов и PDF: перевод DOCX в другие форматы, правка документов и таблиц словами,
пароль на PDF и распознавание скана в текст."""
import os
import re

from .. import toolwork
from . import docs, tableedit

WORD_SOURCES = (".docx", ".md", ".markdown", ".txt", ".html", ".htm")
WORD_TARGETS = ("docx", "pdf", "txt", "md")


def _each(files, say, one):
    made = []
    for number, path in enumerate(files):
        made.extend(one(path, lambda share, caption, n=number: say((n + share) / len(files), caption)) or [])
    return made


# --- DOCX и текст в другие форматы ------------------------------------------------------------
def word_convert(path, target, folder):
    """Через движок docxio: оформление, таблицы и картинки доезжают до PDF."""
    from ..office import docxio
    doc = docxio.new_document()
    docxio.load(path, doc)
    out = docs._free(folder, toolwork._stem(path), target)
    docxio.save(out, doc)
    return out


# --- правка документа словами ------------------------------------------------------------------
def parse_changes(text):
    """«было => стало» по строке; годятся и «->», «→»."""
    pairs = []
    for line in str(text or "").splitlines():
        parts = re.split(r"\s*(?:=>|->|→)\s*", line.strip(), maxsplit=1)
        if len(parts) == 2 and parts[0]:
            pairs.append((parts[0].strip(" «»\"'"), parts[1].strip(" «»\"'")))
    return pairs


def _replace_in_paragraph(paragraph, old, new):
    """Замена внутри абзаца с сохранением оформления: сначала в одном куске, иначе абзац целиком."""
    if old not in paragraph.text:
        return 0
    count = 0
    for run in paragraph.runs:
        if old in run.text:
            count += run.text.count(old)
            run.text = run.text.replace(old, new)
    if count:
        return count
    runs = paragraph.runs
    if not runs:
        return 0
    whole = paragraph.text
    count = whole.count(old)
    runs[0].text = whole.replace(old, new)
    for run in runs[1:]:
        run.text = ""
    return count


def _paragraphs(document):
    yield from document.paragraphs
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                yield from cell.paragraphs


def edit_document(files, args, say, cancelled, ctx):
    changes = args.get("changes")
    pairs = parse_changes(changes)

    def one(path, part):
        ext = os.path.splitext(path)[1].lower()
        out = docs._free(str(ctx["folder"]), toolwork._stem(path) + " — исправлено", ext.lstrip("."))
        if ext in tableedit.KINDS:
            part(.2, "Правлю таблицу")
            ctx["notes"].extend(f"{os.path.basename(path)}: {line}" for line in tableedit.edit(path, out, changes))
            return [out]
        if not pairs:
            raise toolwork.Failed("не понял, что менять: нужны строки «было => стало»")
        total = 0
        part(.2, "Правлю документ")
        if ext == ".docx":
            from docx import Document
            document = Document(path)
            for old, new in pairs:
                for paragraph in _paragraphs(document):
                    total += _replace_in_paragraph(paragraph, old, new)
            document.save(out)
        else:
            with open(path, encoding="utf-8-sig", errors="replace") as source:
                text = source.read()
            for old, new in pairs:
                total += text.count(old)
                text = text.replace(old, new)
            with open(out, "w", encoding="utf-8") as target:
                target.write(text)
        ctx["notes"].append(f"{os.path.basename(path)}: исправлений {total} из {len(pairs)} предложенных"
                            + ("" if total else ". Ни одна фраза не нашлась дословно"))
        return [out]

    return _each(files, say, one)


# --- пароль на PDF -------------------------------------------------------------------------------
def pdf_password(files, args, say, cancelled, ctx):
    import pikepdf
    password = str(args.get("password") or "")
    action = str(args.get("action") or "set")
    if not password:
        raise toolwork.Failed("нужен пароль")

    def one(path, part):
        stem = toolwork._stem(path)
        part(.3, "Ставлю пароль" if action == "set" else "Снимаю пароль")
        try:
            pdf = pikepdf.open(path, password=password if action == "remove" else "")
        except pikepdf.PasswordError:
            raise toolwork.Failed("пароль не подошёл" if action == "remove" else "PDF уже под паролем") from None
        with pdf:
            if action == "remove":
                out = docs._free(str(ctx["folder"]), stem + " — без пароля", "pdf")
                pdf.save(out)
            else:
                out = docs._free(str(ctx["folder"]), stem + " — с паролем", "pdf")
                pdf.save(out, encryption=pikepdf.Encryption(owner=password, user=password, R=6))
        return [out]

    return _each(files, say, one)


# --- скан в текст ---------------------------------------------------------------------------------
def pdf_ocr(files, args, say, cancelled, ctx):
    """Распознать скан PDF или картинку и сложить текст в DOCX или TXT (движок «Текста с экрана»)."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImage
    from ..screentext import engine
    target = str(args.get("format") or "docx").lower().lstrip(".")
    target = target if target in ("docx", "txt", "pdf", "md") else "docx"
    settings = ctx.get("settings") or {}

    def pages(path):
        if not path.lower().endswith(".pdf"):
            yield QImage(path)
            return
        from PySide6.QtPdf import QPdfDocument
        document = QPdfDocument(None)
        if document.load(path) != QPdfDocument.Error.None_:
            raise toolwork.Failed("PDF не открылся")
        try:
            for number in range(document.pageCount()):
                size = document.pagePointSize(number)
                scale = 300 / 72            # 300 точек на дюйм: столько нужно для мелкого шрифта
                yield document.render(number, QSize(int(size.width() * scale), int(size.height() * scale)))
        finally:
            document.close()

    def one(path, part):
        langs = engine.chosen(settings)
        for number, lang in enumerate(engine.missing(langs)):
            part(number / 10, "Качаю языки")
            engine.fetch(lang)
        texts = []
        total = toolwork.page_count(path) if path.lower().endswith(".pdf") else 1
        for number, image in enumerate(pages(path)):
            if cancelled():
                raise toolwork.Cancelled()
            part(.1 + .8 * number / max(1, total), f"Читаю лист {number + 1} из {total}")
            texts.append(engine.read(engine.pillow(image), langs))
        text = "\n\n".join(t.strip() for t in texts if t.strip())
        if not text:
            raise toolwork.Failed("текста не нашлось: возможно, это не скан с буквами")
        ctx["notes"].append(f"{os.path.basename(path)}: распознано листов {len(texts)}")
        return [docs.write(text, target, str(ctx["folder"]), toolwork._stem(path) + " — текст")]

    return _each(files, say, one)
