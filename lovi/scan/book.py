"""Страницы → готовый файл: PDF с текстом, который ищется и копируется, или картинки.

Ч/Б хранится настоящими двумя цветами (факсовое сжатие G4): буквы острые при любом приближении, а лист
весит десятки килобайт. Цветные листы — JPEG. Поверх лежит невидимый распознанный текст."""
import base64
import io
import os
import re
import time
import zlib

from PIL import Image

from .. import pdfmaker, toolwork
from . import ink

QUALITY = {"light": (2200, 68), "normal": (3000, 84), "best": (3600, 94)}   # длинная сторона и качество JPEG
A4 = 595.28, 841.89
KINDS = {"pdf": ".pdf", "jpg": ".jpg", "png": ".png"}
# шрифт без рисунка: невидимому тексту нужны только ширины
BLANK = (b"c-muNWME+6VrXDsW>D}C);Dq#cZ^_QVAKGLCM4%37BKKI6a)DafP9nmoXRu?Fkn0bA~I4FQ*?Kom;+?50b;WZpa8QHqaKj`1c+5K"
         b"a!V>0zkt<u01397{NzNa{v#lMZem3N&|W4Wp99EO$V<#k)t1xU3glk^@}mm!i%Wp=K)|E}l4k(96^PR_v}VQg+k9nUW_|&ZeIDd|"
         b"51EDnu*neXfE<PY7C^=qga`^?1dA}i`AiJxfSK_NFcerBSQrQc6w~d20PK1Noaz;jTn4cl<ZBTi$q1%dz<ODL5X4vb{~tpBe~94^"
         b"2CzCas5m3gy)f4>F|Y%9KoeOwfg)VMc!jW;82A{(oN^NLvV&67OLG#77@Qb#7!n!s7_u3H7*ZM18A`$YBB-nI002g2J(>")
UNICODE = b"""/CIDInit /ProcSet findresource begin 12 dict begin begincmap
/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def /CMapName /Same def /CMapType 2 def
1 begincodespacerange <0000> <FFFF> endcodespacerange
1 beginbfrange <0000> <FFFF> <0000> endbfrange
endcmap CMapName currentdict /CMap defineresource pop end end"""


# --- картинка страницы ------------------------------------------------------------------
def drawn(flat, look, quality="normal"):
    """Готовая страница: режим «1» для Ч/Б, иначе серая или цветная."""
    side, _ = QUALITY[quality]
    k = side / max(flat.size)
    if k < 1:
        flat = flat.resize((round(flat.width * k), round(flat.height * k)), Image.LANCZOS)
    sheet = ink.prepare(flat)
    if look.view not in ("bw", "bold"):
        return ink.finish(sheet, look)
    soft = ink.finish(sheet, look)
    grow = {"light": 1.3, "normal": 1.6, "best": 2}[quality]       # лесенка на краях букв уходит за пределы глаза
    big = soft.resize((round(soft.width * grow), round(soft.height * grow)), Image.BICUBIC)
    made = big.point(lambda v: 255 if v > 127 else 0)
    part = ink.step(sheet.picture, .35, .65)
    if part.max() > .5:             # картинку на листе передаём точками, как в газете
        where = Image.fromarray((part * 255).astype("uint8")).resize(big.size, Image.BILINEAR)
        made.paste(big.convert("1").convert("L"), mask=where.point(lambda v: 255 if v > 127 else 0))
    return made.convert("1", dither=Image.Dither.NONE)


def coded(image, quality):
    """(фильтр и цвет для PDF, байты)."""
    out = io.BytesIO()
    if image.mode == "1":
        image.save(out, "TIFF", compression="group4", strip_size=1 << 30)
        saved = Image.open(io.BytesIO(out.getvalue()))
        start, size = saved.tag_v2[273][0], saved.tag_v2[279][0]
        return (f"/ColorSpace /DeviceGray /BitsPerComponent 1 /Filter /CCITTFaxDecode /DecodeParms "
                f"<< /K -1 /Columns {image.width} /Rows {image.height} /BlackIs1 true >>"), out.getvalue()[start:start + size]
    image.save(out, "JPEG", quality=QUALITY[quality][1], optimize=True, subsampling=0 if quality == "best" else 2)
    space = "/DeviceGray" if image.mode == "L" else "/DeviceRGB"
    return f"/ColorSpace {space} /BitsPerComponent 8 /Filter /DCTDecode", out.getvalue()


# --- текст --------------------------------------------------------------------------------
def languages(settings, progress=lambda *_: None):
    """Языки, которые есть или докачались. Нет сети — читаем тем, что есть."""
    from ..screentext import engine
    langs = engine.chosen(settings)
    for lang in engine.missing(langs):
        try:
            engine.fetch(lang, lambda share, lang=lang: progress(share, f"Качаю язык {engine.MODELS[lang][0]}"))
        except Exception:
            continue
    gone = engine.missing(langs)
    return [k for k in langs if k not in gone]


class Reader:
    """Слова страницы с их местом. Одна сессия на все листы: язык открывается раз."""

    def __init__(self, langs):
        import tesserocr

        from ..screentext import engine
        self.level = tesserocr.RIL
        self.walk = tesserocr.iterate_level
        self.api = tesserocr.PyTessBaseAPI(path=str(engine.folder()) + os.sep, lang="+".join(langs),
                                           psm=tesserocr.PSM.AUTO)

    def words(self, image):
        """[(текст, x0, y0, x1, y1 в долях листа, номер строки)]"""
        grey = image.convert("L")
        grey.thumbnail((2600, 2600), Image.LANCZOS)
        self.api.SetImage(grey)
        self.api.Recognize()
        found, out, line = self.api.GetIterator(), [], 0
        if found is None:
            return out
        for one in self.walk(found, self.level.WORD):
            try:
                if one.IsAtBeginningOf(self.level.TEXTLINE):
                    line += 1
                box = one.BoundingBox(self.level.WORD)
                said, sure = one.GetUTF8Text(self.level.WORD), one.Confidence(self.level.WORD)
            except RuntimeError:
                continue
            if box and said and sure >= 40 and re.search(r"[\w№₸$€%]", said):
                out.append((said.strip(), box[0] / grey.width, box[1] / grey.height, box[2] / grey.width,
                            box[3] / grey.height, line))
        return out

    def close(self):
        self.api.End()


def lines_of(words):
    rows = {}
    for word in words:
        rows.setdefault(word[5], []).append(word)
    return [(" ".join(w[0] for w in row), min(w[2] for w in row), sum(w[4] - w[2] for w in row) / len(row))
            for row in rows.values()]


def heading(words):
    """Как назвать файл: самая крупная строка из верхней трети листа."""
    rows = [(text, top, high) for text, top, high in lines_of(words) if top < .4 and sum(c.isalpha() for c in text) >= 4]
    if not rows:
        return ""
    usual = sorted(high for *_, high in rows)[len(rows) // 2]
    text, _, high = max(rows, key=lambda row: row[2])
    if high < 1.15 * usual and len(rows) > 3:
        return ""
    text = " ".join(re.sub(r"[^\w\s№.,()«»\-–]", " ", text).split()).strip(" .,-–")
    return text[:60].rsplit(" ", 1)[0] if len(text) > 60 else text


def hidden(words, wide, high, left, bottom):
    """Команды невидимого текста поверх листа."""
    out = [b"BT 3 Tr"]
    for said, x0, y0, x1, y1, _ in words:
        size = max(1.0, (y1 - y0) * high)
        run = max(.5, (x1 - x0) * wide)
        stretch = 100 * run / (len(said) * .5 * size)
        code = (said + " ").encode("utf-16-be", "replace").hex()
        out.append(f"/F {size:.2f} Tf {stretch:.2f} Tz 1 0 0 1 {left + x0 * wide:.2f} "
                   f"{bottom + (1 - y1) * high + .18 * size:.2f} Tm <{code}> Tj".encode())
    return b"\n".join([*out, b"ET"])


# --- PDF ----------------------------------------------------------------------------------
class Book(pdfmaker.Writer):
    font = None

    def letters(self):
        if self.font is None:
            data = zlib.decompress(base64.b85decode(BLANK))
            file = self.add(f"/Length1 {len(data)} /Filter /FlateDecode", zlib.compress(data))
            about = self.add("/Type /FontDescriptor /FontName /Blank /Flags 4 /FontBBox [0 -200 500 800] /ItalicAngle 0 "
                             f"/Ascent 800 /Descent -200 /CapHeight 700 /StemV 80 /FontFile2 {file} 0 R")
            table = self.add("/Filter /FlateDecode", zlib.compress(b"\x00\x01" * 65536))
            kid = self.add("/Type /Font /Subtype /CIDFontType2 /BaseFont /Blank /CIDSystemInfo << /Registry (Adobe) "
                           f"/Ordering (Identity) /Supplement 0 >> /FontDescriptor {about} 0 R /DW 500 /CIDToGIDMap {table} 0 R")
            back = self.add("", UNICODE)
            self.font = self.add("/Type /Font /Subtype /Type0 /BaseFont /Blank /Encoding /Identity-H "
                                 f"/DescendantFonts [{kid} 0 R] /ToUnicode {back} 0 R")
        return self.font

    def leaf(self, image, quality, size, words=()):
        """size: a4 — лист А4, own — по форме снятой бумаги."""
        body, data = coded(image, quality)
        picture = self.add(f"/Type /XObject /Subtype /Image /Width {image.width} /Height {image.height} {body}", data)
        ratio = image.width / image.height
        if size == "a4":
            sheet = A4 if ratio <= 1 else A4[::-1]
            wide = min(sheet[0], sheet[1] * ratio)
            high = wide / ratio
            if abs(high - sheet[1]) < 6 and abs(wide - sheet[0]) < 6:      # пара точек разницы: белую щель не оставляем
                wide, high = sheet
        else:
            long_ = A4[1]
            wide, high = (long_ * ratio, long_) if ratio <= 1 else (long_, long_ / ratio)
            sheet = wide, high
        left, bottom = (sheet[0] - wide) / 2, (sheet[1] - high) / 2
        content = f"q {wide:.3f} 0 0 {high:.3f} {left:.3f} {bottom:.3f} cm /Im Do Q".encode()
        fonts = ""
        if words:
            content += b"\n" + hidden(words, wide, high, left, bottom)
            fonts = f" /Font << /F {self.letters()} 0 R >>"
        ref = self.add("/Filter /FlateDecode", zlib.compress(content))
        self.pages.append(self.add(f"/Type /Page /Parent 2 0 R /MediaBox [0 0 {sheet[0]:.3f} {sheet[1]:.3f}] "
                                   f"/Resources << /XObject << /Im {picture} 0 R >>{fonts} >> /Contents {ref} 0 R"))


def free(folder, name, ext):
    path, n = os.path.join(folder, name + ext), 2
    while os.path.exists(path):
        path = os.path.join(folder, f"{name} ({n}){ext}")
        n += 1
    return path


def make(ask, progress=lambda *_: None, cancelled=lambda: False):
    """ask: pages [{flat, look}], folder, name, kind, quality, size, text, settings.
    Возвращает {files, pages, bytes, words, name, notes}."""
    pages, kind, quality = ask["pages"], ask.get("kind", "pdf"), ask.get("quality", "normal")
    if not pages:
        raise toolwork.Failed("нет ни одной страницы")
    os.makedirs(ask["folder"], exist_ok=True)
    notes, reader, name = [], None, pdfmaker.clean_name(ask["name"]) if ask.get("name") else ""
    if ask.get("text") and kind == "pdf":
        try:
            langs = languages(ask.get("settings") or {}, lambda s, c="": progress(.12 * s, c))
            reader = Reader(langs) if langs else None
        except Exception:
            reader = None
        if reader is None:
            notes.append("Текст не распознан: языки не скачались")
    usual = name or time.strftime("Скан %d.%m.%Y %H-%M")
    start, step = (.12, .86 / len(pages)) if reader else (0, .98 / len(pages))
    part = os.path.join(ask["folder"], f".{os.getpid()}-{int(time.time() * 1000)}.part")
    count, files = 0, []

    def tell(share, line):
        if cancelled():
            raise toolwork.Cancelled()
        progress(start + share * step, line)

    try:
        with open(part, "wb") as file:
            book = Book(file) if kind == "pdf" else None
            for n, one in enumerate(pages):
                line = f"Страница {n + 1} из {len(pages)}"
                tell(n, line)
                with Image.open(one["flat"]) as source:
                    image = drawn(source.convert("RGB"), ink.look_of(one["look"]), quality)
                words = []
                if reader:
                    tell(n + .35, f"Читаю текст · {n + 1} из {len(pages)}")
                    words = reader.words(image)
                    count += len(words)
                    if not name and n == 0 and heading(words):
                        usual = pdfmaker.clean_name(heading(words))
                tell(n + .85, line)
                if book:
                    book.leaf(image, quality, ask.get("size", "a4"), words)
                    continue
                path = free(ask["folder"], usual + ("" if len(pages) == 1 else f" {n + 1}"), KINDS[kind])
                files.append(path)
                if kind == "png":
                    image.save(path, "PNG", dpi=(300, 300))
                else:
                    image.convert("L" if image.mode == "1" else image.mode).save(
                        path, "JPEG", quality=QUALITY[quality][1], subsampling=0, dpi=(300, 300))
            if book:
                book.finish(usual)
        if book:
            tell(len(pages), "Сохраняю")
            files = [free(ask["folder"], usual, ".pdf")]
            os.replace(part, files[0])
    except BaseException:
        for path in files:
            if os.path.exists(path):
                os.remove(path)
        raise
    finally:
        if reader:
            reader.close()
        if os.path.exists(part):
            os.remove(part)
    progress(1, "Готово")
    return {"files": files, "pages": len(pages), "bytes": sum(os.path.getsize(f) for f in files), "words": count,
            "name": usual, "notes": notes}
