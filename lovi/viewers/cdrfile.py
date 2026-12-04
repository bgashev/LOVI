"""Чтение превью из файлов CorelDRAW (без Qt).

CorelDRAW сам кладёт в файл картинку листов: в X4 и новее это ZIP с папкой previews или
metadata/thumbnails, в старых (RIFF) — блок DISP с растром. Векторы мы не перерисовываем."""
import os
import re
import struct
import zipfile

LIMIT = 80 * 1024 * 1024
NAMES = {13: "X3", 14: "X4", 15: "X5", 16: "X6", 17: "X7", 18: "X8", 19: "2017", 20: "2018",
         21: "2019", 22: "2020", 23: "2021", 24: "2022"}


def version_of(head):
    """«CorelDRAW X7» по первым 12 байтам RIFF; "" если не понять."""
    if len(head) < 12 or head[:4] != b"RIFF" or head[8:11].upper() != b"CDR":
        return ""
    mark = chr(head[11])
    if mark.isdigit():
        number = int(mark)
    elif "A" <= mark <= "Z":
        number = ord(mark) - ord("A") + 10
    else:
        return ""
    if number > max(NAMES):
        return "CorelDRAW новее 2022"
    return f"CorelDRAW {NAMES.get(number, number)}" if number else ""


def _bmp(dib):
    """Растр из DISP (без заголовка файла) → обычный BMP."""
    if len(dib) < 40:
        return None
    header, width, height, _planes, bits = struct.unpack_from("<IiiHH", dib)
    if header < 40 or header > 200 or not 0 < width < 20000 or not 0 < abs(height) < 20000:
        return None
    used = struct.unpack_from("<I", dib, 32)[0]
    colours = used or (1 << bits if bits <= 8 else 0)
    masks = 12 if header == 40 and struct.unpack_from("<I", dib, 16)[0] == 3 else 0
    offset = 14 + header + colours * 4 + masks
    return b"BM" + struct.pack("<IHHI", 14 + len(dib), 0, 0, offset) + dib


def _disp(path):
    """Картинка из блока DISP старого RIFF-файла."""
    with open(path, "rb") as file:
        data = file.read(LIMIT)
    end, at = len(data), 12
    while at + 8 <= end:
        name, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
        if name == b"DISP" and 44 <= size <= end - at - 8:
            return _bmp(data[at + 12:at + 8 + size])
        if name == b"LIST":
            at += 12  # заглянуть внутрь списка
            continue
        at += 8 + size + (size & 1)
    return None


def _from_zip(path):
    pages, thumbs, version = [], [], ""
    with zipfile.ZipFile(path) as box:
        names = {n.lower(): n for n in box.namelist()}
        for low, name in names.items():
            if box.getinfo(name).file_size > LIMIT:
                continue
            page = re.fullmatch(r"(previews|metadata/thumbnails)/page(\d+)\.(png|bmp|jpg)", low)
            if page:
                pages.append((page.group(1) != "previews", int(page.group(2)), name))
            elif re.fullmatch(r"(previews|metadata/thumbnails)/thumbnail\.(png|bmp|jpg)", low):
                thumbs.append((not low.startswith("previews"), name))
        for inner in ("content/riffdata.cdr", "content/root.dat"):
            if inner in names:
                with box.open(names[inner]) as file:
                    version = version_of(file.read(12))
                if version:
                    break
        if pages:
            # одна папка на все листы: первая по приоритету
            best = min(p[0] for p in pages)
            chosen = [name for kind, _, name in sorted(pages) if kind == best]
        else:
            chosen = [name for _, name in sorted(thumbs)][:1]
        return [box.read(name) for name in chosen[:200]], version


def read(path):
    """{"images": [байты картинок], "version": "CorelDRAW X7", "size": байт}.

    ValueError, если это не файл CorelDRAW."""
    size = os.path.getsize(path)
    with open(path, "rb") as file:
        head = file.read(12)
    if head[:2] == b"PK":
        try:
            images, version = _from_zip(path)
        except (zipfile.BadZipFile, RuntimeError, OSError, NotImplementedError) as error:
            raise ValueError("архив повреждён") from error
    elif head[:4] == b"RIFF" and head[8:11].upper() in (b"CDR", b"CDT", b"CMX"):
        found = _disp(path)
        images, version = [found] if found else [], version_of(head)
    else:
        raise ValueError("это не файл CorelDRAW")
    return {"images": images, "version": version, "size": size}
