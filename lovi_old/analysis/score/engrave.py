"""Гравировка: MusicXML → страницы A4 через Verovio, рисование любым QPainter (экран и PDF).

QtSvg не понимает вложенные <svg> и <use> на группы, а тексты Verovio ставит по-своему,
поэтому SVG перед рисованием разворачиваем, а тексты рисуем сами."""
import os
import shutil
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath
from PySide6.QtSvg import QSvgRenderer

NS = "{http://www.w3.org/2000/svg}"
HREF = "{http://www.w3.org/1999/xlink}href"
SIZES = {"small": 80, "normal": 94, "large": 110}   # масштаб нот: 94 — стан около 7 мм
WIDTH, HEIGHT = 2100, 2970                          # A4 в десятых долях миллиметра
LOCK = threading.Lock()                             # verovio зовём по одному
SIDE, TOP, FIRST, BOTTOM = 110, 120, 340, 130


@dataclass
class Options:
    title: str = ""
    subtitle: str = ""
    size: str = "normal"
    landscape: bool = False
    chords: bool = True
    sections: bool = True
    numbers: bool = True


@dataclass
class Page:
    svg: bytes
    width: float             # пиксельная ширина листа в единицах SVG
    height: float
    top: float               # где начинаются ноты (сверху оставлено место заголовку)
    inner: float             # во сколько раз крупнее внутренние координаты
    texts: list              # (x, y, якорь, кегль, строка, вид)
    measures: list           # [(номер такта по порядку, QRectF)]
    notes: dict = None       # имя ноты → QRectF головки


def _flatten(source, rests=False, staves=None):
    root = ET.fromstring(source)
    defs = {g.get("id"): g for d in root.findall(NS + "defs") for g in d}
    inner = root.find(NS + "svg")
    texts, measures, heads = [], [], {}

    def collect(el, kind):
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        parts, size = [], 0.0
        for node in el.iter():
            own = float(str(node.get("font-size", "0")).rstrip("px") or 0)
            if own and not size and node.get("font-family") != "Leipzig":
                size = own
            if node.text and node.text.strip("\n "):
                parts.append(node.text)
        line = "".join(parts).replace("\xa0", " ")
        line = "".join("♩" if kind == "tempo" and 0xE000 <= ord(c) <= 0xF8FF else c for c in line)
        # в шрифтах LOVI нет бемоля и диеза: пишем, как в самом разборе, буквой и решёткой
        for sign, plain in ((0xE260, "b"), (0xE262, "#"), (0xED60, "b"), (0xED62, "#"), (0x266D, "b"),
                            (0x266F, "#"), (0xE261, ""), (0xED61, ""), (0x266E, ""), (0xEA64, "b"),
                            (0xEA66, "#"), (0xEA65, ""), (0xEA63, "bb"), (0xEA67, "##")):
            line = line.replace(chr(sign), plain)
        line = line.strip()
        if line:
            texts.append((x, y, el.get("text-anchor", "start"), size or 405, line, kind))

    def walk(el, kind):
        for i, child in reversed(list(enumerate(el))):
            tag = child.tag.replace(NS, "")
            name = child.get("class", "")
            if tag in ("style", "desc", "title") or "Milestone" in name and not any(
                    "voltaBracket" in g.get("class", "") for g in child.iter(NS + "g")) or "placeholder" in name:
                el.remove(child)
                continue
            if tag == "text":
                collect(child, kind)
                el.remove(child)
                continue
            if tag == "use":
                group = ET.Element(NS + "g", {"transform": child.get("transform", "")})
                shape = defs.get(child.get(HREF, "")[1:])
                if shape is not None:   # до Verovio 6.5 контур лежал внутри группы, теперь сам по себе
                    group.extend(list(shape) if len(shape) else [shape])
                el[i] = group
                continue
            if tag in ("path", "polygon", "polyline", "rect", "ellipse") and child.get("stroke-width"):
                child.set("stroke", "#000")
            walk(child, name.split()[0] if name else kind)

    def boxes(el):
        for child in el.iter(NS + "g"):
            if child.get("class", "").split()[:1] != ["measure"]:
                continue
            xs, ys = [], []
            for staff in child.findall(NS + "g"):
                if not staff.get("class", "").startswith("staff"):
                    continue
                before = len(ys)
                for line in staff.findall(NS + "path"):
                    values = line.get("d", "").replace("M", " ").replace("L", " ").split()
                    xs += [float(v) for v in values[0::2]]
                    ys += [float(v) for v in values[1::2]]
                if staves is not None and not measures and len(ys) > before:
                    staves.append((min(ys[before:]), max(ys[before:])))
            if xs:
                measures.append((min(xs), min(ys), max(xs), max(ys)))

    def notes(el):
        """Головки: у каждой своё имя из MusicXML, по нему нота подсвечивается и правится."""
        for child in el.iter(NS + "g"):
            pause = rests and child.get("class") in ("rest", "mRest") and child.get("id", "").startswith("r")
            if not pause and (child.get("class") != "note" or not child.get("id", "").startswith("n")):
                continue
            use = next(child.iter(NS + "use"), None) if pause else \
                next((u for g in child.findall(NS + "g") if g.get("class") == "notehead"
                      for u in g.iter(NS + "use")), None)
            if use is not None:
                move, _, size = use.get("transform", "").partition(")")
                x, y = (float(v) for v in move.split("(")[1].split(","))
                k = float(size.split("(")[1].split(",")[0])
                heads[child.get("id")] = (x, y - 128 * k, 300 * k, 256 * k)

    def signs(el):
        """Оттенки, вилочки, надписи: где лежат, чтобы их можно было выбрать."""
        for child in el.iter(NS + "g"):
            name = child.get("id", "")
            if not name.startswith("m-") or name in heads:
                continue
            xs, ys = [], []
            for node in child.iter():
                tag = node.tag.replace(NS, "")
                if tag == "use":
                    move, _, _ = node.get("transform", "").partition(")")
                    x, y = (float(v) for v in move.split("(")[1].split(","))
                    xs += [x, x + 260]
                    ys += [y - 200, y + 60]
                elif tag == "text":
                    line = " ".join("".join(node.itertext()).split())
                    size = max([float(str(n.get("font-size", "0")).rstrip("px") or 0) for n in node.iter()] + [300])
                    x, y = float(node.get("x", 0)), float(node.get("y", 0))
                    wide = len(line) * size * .66
                    x -= wide / 2 if node.get("text-anchor") == "middle" else 0
                    xs += [x, x + wide]
                    ys += [y - size * .8, y + size * .25]
                elif tag in ("path", "polyline", "polygon", "rect"):
                    if tag == "rect":
                        x, y = float(node.get("x", 0)), float(node.get("y", 0))
                        xs += [x, x + float(node.get("width", 0))]
                        ys += [y, y + float(node.get("height", 0))]
                        continue
                    raw = node.get("d") or node.get("points") or ""
                    for c in "MLCQZHV,":
                        raw = raw.replace(c, " ")
                    values = [float(v) for v in raw.split()]
                    xs += values[0::2]
                    ys += values[1::2]
            if xs and max(xs) > min(xs):
                heads[name] = (min(xs), min(ys), max(xs) - min(xs), max(max(ys) - min(ys), 120))

    boxes(inner)
    notes(inner)
    if rests:
        signs(inner)
    walk(inner, "")
    width, height = (float(v) for v in root.get("viewBox").split()[2:])
    scale = width / float(inner.get("viewBox").split()[2])
    margin = inner.find(NS + "g")
    dx = dy = 0.0
    if margin is not None and margin.get("transform", "").startswith("translate"):
        dx, dy = (float(v) for v in margin.get("transform").split("(")[1].split(")")[0].split(","))
    group = ET.Element(NS + "g", {"transform": f"scale({scale})"})
    group.extend(list(inner))
    out = ET.Element(NS + "svg", {"viewBox": root.get("viewBox"), "width": str(width),
                                  "height": str(height)})
    out.append(group)
    texts = [((x + dx) * scale, (y + dy) * scale, anchor, size * scale, line, kind)
             for x, y, anchor, size, line, kind in texts]
    rects = [QRectF((a + dx) * scale, (b + dy) * scale, (c - a) * scale, (d - b) * scale)
             for a, b, c, d in measures]
    if staves is not None:              # верх и низ каждого стана строки
        staves[:] = [((a + dy) * scale, (b + dy) * scale) for a, b in staves]
    heads = {key: QRectF((x + dx) * scale, (y + dy) * scale, w * scale, h * scale)
             for key, (x, y, w, h) in heads.items()}
    return ET.tostring(out), width, height, texts, rects, heads


def layout(xml, options):
    """Разложить MusicXML по листам A4."""
    with LOCK:
        return _layout(xml, options)


def _short(path):
    """Короткое имя Windows (8.3): в нём нет кириллицы."""
    import ctypes
    buffer = ctypes.create_unicode_buffer(600)
    return buffer.value if ctypes.windll.kernel32.GetShortPathNameW(path, buffer, 600) else ""


def _places(data):
    """Где verovio сможет прочитать свои файлы. На Windows он не открывает путь с кириллицей
    (русское имя пользователя), поэтому есть запасные: короткое имя и копия в общей папке."""
    yield data
    if sys.platform != "win32":
        return
    short = _short(data)
    if short and short.isascii():
        yield short
    import verovio
    for root in (os.environ.get("ProgramData"), os.environ.get("PUBLIC"), tempfile.gettempdir()):
        if not root or not root.isascii():
            continue
        copy = os.path.join(root, "LOVI", "verovio-" + verovio.toolkit(False).getVersion().split("-")[0])
        try:
            shutil.copytree(data, copy, dirs_exist_ok=True)
        except OSError:
            continue
        yield copy


found = []  # проверенный путь к файлам verovio


def _toolkit(data=None):
    """Путь к своим шрифтам verovio помнит только в потоке, где его впервые подключили,
    а раскладываем мы и в фоне (партитура), и в главном (PDF): задаём каждый раз."""
    import verovio
    verovio.enableLog(verovio.LOG_OFF)
    kit = verovio.toolkit(False)
    if data is None and found and kit.setResourcePath(found[0]):
        return kit
    for place in _places(data or os.path.join(os.path.dirname(verovio.__file__), "data")):
        if kit.setResourcePath(place):
            if data is None:
                found[:] = [place]
            return kit
    raise RuntimeError("не нашлись шрифты нотного движка")


def _layout(xml, options):
    kit = _toolkit()
    wide, tall = (HEIGHT, WIDTH) if options.landscape else (WIDTH, HEIGHT)
    # verovio считает размеры листа до масштабирования: делим, чтобы вышли настоящие миллиметры
    staves = xml.count("<score-part ") + 1        # партитура для ансамбля гравируется мельче
    size = round(SIZES[options.size] * (1 if staves == 2 else .82 if staves < 5 else .64))
    scale = size / 100
    kit.setOptions({"pageWidth": int(wide / scale), "pageHeight": int((tall - FIRST - BOTTOM) / scale),
                    "pageMarginLeft": int(SIDE / scale), "pageMarginRight": int(SIDE / scale),
                    "pageMarginTop": 60, "pageMarginBottom": 20, "scale": size,
                    "footer": "none", "header": "none", "breaks": "line", "svgViewBox": True,
                    "adjustPageHeight": False, "systemDivider": "none",
                    "spacingStaff": 12 if staves == 2 else 8, "spacingSystem": 14 if staves == 2 else 9})
    if not kit.loadData(xml):
        raise RuntimeError("ноты не разложились по листам")
    pages, count = [], 0
    for number in range(1, kit.getPageCount() + 1):
        svg, width, height, texts, rects, heads = _flatten(kit.renderToSVG(number))
        unit = width / wide                       # единиц SVG на десятую миллиметра
        top = (FIRST if number == 1 else TOP) * unit
        measures = [(count + i, rect.translated(0, top)) for i, rect in enumerate(rects)]
        count += len(rects)
        pages.append(Page(svg, width, tall * unit, top, unit, texts, measures,
                          {key: box.translated(0, top) for key, box in heads.items()}))
    return pages


def _font(size, bold=False, italic=False, display=False):
    font = QFont("LOVI Head" if display else "LOVI Text")
    font.setPixelSize(max(1, int(round(size * 10))))   # крупно и уменьшаем: точные дроби кегля
    font.setBold(bold)
    font.setItalic(italic)
    font.setHintingPreference(QFont.PreferNoHinting)
    return font


def _write(p, x, y, text, size, anchor="start", **style):
    """Строка контурами: в PDF остаётся вектором и одинакова на любом компьютере."""
    font = _font(size, **style)
    path = QPainterPath()
    path.addText(QPointF(0, 0), font, text)
    wide = QFontMetricsF(font).horizontalAdvance(text) / 10
    left = x - (wide / 2 if anchor == "middle" else wide if anchor == "end" else 0)
    p.save()
    p.translate(left, y)
    p.scale(.1, .1)
    p.fillPath(path, p.pen().color())
    p.restore()
    return wide


def headline(p, x, y, text, size, room):
    """Название целиком: длинное становится мельче, совсем длинное — в две ровные строки."""
    style = {"display": True, "bold": True}
    measure = lambda line: QFontMetricsF(_font(size, **style)).horizontalAdvance(line) / 10
    wide = measure(text)
    if wide <= room:
        return _write(p, x, y, text, size, "middle", **style)
    if wide * .62 <= room or " " not in text:
        return _write(p, x, y, text, size * room / wide, "middle", **style)
    words = text.split()
    cut = min(range(1, len(words)), key=lambda n: abs(measure(" ".join(words[:n])) - measure(" ".join(words[n:]))))
    pair = " ".join(words[:cut]), " ".join(words[cut:])
    size *= min(.62, room / max(map(measure, pair)))
    for n, line in enumerate(pair):
        _write(p, x, y - size * (.95 - 1.12 * n), line, size, "middle", **style)


def paint(p, page, number, total, options, target, ink="#16130f"):
    """Нарисовать лист page в прямоугольник target."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(target.topLeft())
    p.scale(target.width() / page.width, target.height() / page.height)
    p.setPen(QColor(ink))
    unit = page.inner
    if number == 0:
        headline(p, page.width / 2, 175 * unit, options.title, 76 * unit, page.width - 2 * SIDE * unit)
        if options.subtitle:
            _write(p, page.width / 2, 250 * unit, options.subtitle, 38 * unit, "middle")
    else:
        _write(p, SIDE * unit, 75 * unit, options.title, 30 * unit)
    if options.numbers and total > 1:
        _write(p, page.width / 2, page.height - 55 * unit, f"{number + 1} / {total}", 30 * unit, "middle")
    p.translate(0, page.top)
    renderer = QSvgRenderer(QByteArray(page.svg))
    renderer.render(p, QRectF(0, 0, page.width, renderer.viewBoxF().height()))
    p.setPen(QColor(ink))
    for x, y, anchor, size, line, kind in page.texts:
        if kind == "reh":
            size = size * .88
        style = {"bold": kind in ("harm", "tempo", "dir"), "italic": False,
                 "display": kind == "harm"}
        if kind == "dir" and (len(line) <= 3 or line.startswith("педаль")):
            style.update(italic=True, bold=len(line) <= 3)
        if kind == "mNum":
            size, style = size * .8, {"italic": True}
        if kind == "harm":
            size = size * .92
        _write(p, x, y, line, size, anchor, **style)
    p.restore()


def pdf(target, parts):
    """Сохранить в PDF формата A4 (вектор). parts — [(листы, Options)] подряд."""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QPageLayout, QPageSize, QPdfWriter
    options = parts[0][1]
    writer = QPdfWriter(target)
    writer.setResolution(600)
    writer.setPageSize(QPageSize(QPageSize.A4))
    writer.setPageOrientation(QPageLayout.Landscape if options.landscape else QPageLayout.Portrait)
    writer.setPageMargins(QMarginsF(0, 0, 0, 0))
    writer.setTitle(options.title)
    writer.setCreator("LOVI Studio")
    p = QPainter()
    if not p.begin(writer):
        raise OSError("файл занят или папка недоступна")
    try:
        first = True
        for pages, own in parts:
            for number, page in enumerate(pages):
                if not first:
                    writer.newPage()
                first = False
                paint(p, page, number, len(pages), own, QRectF(0, 0, writer.width(), writer.height()))
    finally:
        p.end()
