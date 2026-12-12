"""Стили и настройки QR-кода для чата. Модули всегда тёмные на светлом: так читают все камеры."""
import segno
from PySide6.QtCore import QMarginsF, QPointF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPageSize, QPainter,
                           QPainterPath, QPdfWriter, QRadialGradient)

STYLES = (("strict", "Строгий", "для печати"), ("brand", "Фирменный", "цвет и точки"),
          ("creative", "Креативный", "рамка и градиент"))
QUIET = 4  # пустое поле вокруг, в модулях


def readable(name):
    """Светлый цвет притемняем: камере нужен контраст."""
    ink = QColor(name)
    while 0.299 * ink.redF() + 0.587 * ink.greenF() + 0.114 * ink.blueF() > .45:
        ink = ink.darker(115)
    return ink


def _device(out, wide, tall):
    """Куда рисовать: картинка в памяти, SVG или PDF (по расширению out)."""
    if not out:
        return QImage(wide, tall, QImage.Format_ARGB32_Premultiplied)
    if str(out).lower().endswith(".svg"):
        from PySide6.QtSvg import QSvgGenerator
        svg = QSvgGenerator()
        svg.setFileName(str(out))
        svg.setSize(QSize(wide, tall))
        svg.setViewBox(QRectF(0, 0, wide, tall))
        return svg
    pdf = QPdfWriter(str(out))
    pdf.setResolution(72)
    pdf.setPageSize(QPageSize(QSizeF(wide, tall), QPageSize.Point, "", QPageSize.ExactMatch))
    pdf.setPageMargins(QMarginsF(0, 0, 0, 0))
    return pdf


def render(text, style="strict", size=1024, look=None, out=None):
    """look: dots square|rounded|dots|lines, eyes square|rounded|circle, color, color2,
    frame, caption, logo (путь к картинке) — поверх выбранного стиля."""
    look = look or {}
    base = {"strict": ("square", "square"), "brand": ("dots", "rounded"),
            "creative": ("lines", "circle")}[style]
    dots, eyes = look.get("dots") or base[0], look.get("eyes") or base[1]
    caption = str(look.get("caption") or "")
    framed = bool(look.get("frame") or caption) or (style == "creative" and "frame" not in look)
    logo = QImage(str(look["logo"])) if look.get("logo") else QImage()
    if look.get("logo") and logo.isNull():
        raise ValueError("не открылся логотип")
    code = segno.make(text, error="h" if style == "creative" or not logo.isNull() else "q", micro=False)
    rows = [list(row) for row in code.matrix]
    n = len(rows)
    frame = 2 if framed else 0  # тёмная рамка снаружи светлого поля
    cell = size / (n + 2 * (QUIET + frame))
    first = (QUIET + frame) * cell
    tall = size + (int(size * .13) if caption else 0)
    colour = look.get("color") or ("#b8351a" if style == "brand" else "")
    back = QColor("#1d1b18" if frame else "#fff3ec" if style == "brand" and not look.get("color")
                      else "#ffffff")
    device = _device(out, size, tall)
    p = QPainter(device)
    p.fillRect(QRectF(0, 0, size, tall), back)
    p.setRenderHint(QPainter.Antialiasing, not (dots == "square" and eyes == "square"))
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setPen(Qt.NoPen)
    if frame:
        p.setBrush(QColor("#fff8f3"))
        inner = QRectF(frame * cell, frame * cell, size - 2 * frame * cell, size - 2 * frame * cell)
        p.drawRoundedRect(inner, cell * 3, cell * 3)
    ink = readable(colour) if colour else QColor("#111111")
    stops = ()
    if look.get("color2"):
        stops = ((0, readable(colour or "#c4401f")), (1, readable(look["color2"])))
    elif style == "creative" and not look.get("color"):
        stops = ((0, QColor("#c4401f")), (.5, QColor("#9c2d55")), (1, QColor("#3b1c52")))
    if stops:
        ink = QLinearGradient(first, first, size - first, size - first)
        for at, tone in stops:
            ink.setColorAt(at, tone)
    p.setBrush(ink)

    def eye(x, y):
        return (x < 7 and y < 7) or (x >= n - 7 and y < 7) or (x < 7 and y >= n - 7)

    middle = n / 2
    hole = n * .11 if not logo.isNull() or (style == "creative" and "color" not in look) else 0

    def on(x, y):
        return (0 <= x < n and 0 <= y < n and bool(rows[y][x]) and not eye(x, y)
                and not (hole and abs(x + .5 - middle) < hole and abs(y + .5 - middle) < hole))

    for y in range(n):
        for x in range(n):
            if not on(x, y):
                continue
            left, top = first + x * cell, first + y * cell
            if dots == "square":
                p.drawRect(QRectF(int(left), int(top), int(left + cell) - int(left),
                                  int(top + cell) - int(top)))
                continue
            if dots == "rounded":
                p.drawRoundedRect(QRectF(left + cell * .03, top + cell * .03, cell * .94, cell * .94),
                                  cell * .3, cell * .3)
                continue
            radius = cell * (.45 if dots == "dots" else .48)
            p.drawEllipse(QPointF(left + cell / 2, top + cell / 2), radius, radius)
            if dots == "lines":  # соседние точки сливаются в линии
                if on(x + 1, y):
                    p.drawRect(QRectF(left + cell / 2, top + cell * .06, cell, cell * .88))
                if on(x, y + 1):
                    p.drawRect(QRectF(left + cell * .06, top + cell / 2, cell * .88, cell))
    round_by = {"square": 0.0, "rounded": 1.8, "circle": 2.6}[eyes] * cell
    for ex, ey in ((0, 0), (n - 7, 0), (0, n - 7)):
        left, top = first + ex * cell, first + ey * cell
        ring = QPainterPath()
        ring.setFillRule(Qt.OddEvenFill)
        ring.addRoundedRect(QRectF(left, top, 7 * cell, 7 * cell), round_by, round_by)
        ring.addRoundedRect(QRectF(left + cell, top + cell, 5 * cell, 5 * cell),
                            round_by * .65, round_by * .65)
        p.drawPath(ring)
        p.drawRoundedRect(QRectF(left + 2 * cell, top + 2 * cell, 3 * cell, 3 * cell),
                          round_by * .55, round_by * .55)
    centre, radius = QPointF(size / 2, size / 2), hole * cell * .82
    if not logo.isNull():
        plate = QRectF(centre.x() - radius * 1.15, centre.y() - radius * 1.15, radius * 2.3, radius * 2.3)
        p.setBrush(QColor("#ffffff"))
        p.drawRoundedRect(plate, cell * 1.5, cell * 1.5)
        fit = logo.size().scaled(int(radius * 2), int(radius * 2), Qt.KeepAspectRatio)
        p.drawImage(QRectF(centre.x() - fit.width() / 2, centre.y() - fit.height() / 2,
                           fit.width(), fit.height()), logo)
    elif hole:  # маленькая сфера LOVI в центре
        orb = QRadialGradient(centre - QPointF(radius * .35, radius * .4), radius * 1.7)
        for at, name in ((0, "#ffd0bb"), (.5, "#ff5c39"), (1, "#8d2a52")):
            orb.setColorAt(at, QColor(name))
        p.setBrush(orb)
        p.drawEllipse(centre, radius, radius)
    if caption:
        p.setPen(QColor("#fff8f3"))
        written = QFont()
        written.setBold(True)
        written.setPixelSize(int(size * .06))
        width = QFontMetricsF(written).horizontalAdvance(caption)
        if width > size * .92:
            written.setPixelSize(max(8, int(size * .06 * size * .92 / width)))
        p.setFont(written)
        p.drawText(QRectF(0, size - frame * cell / 2, size, tall - size), Qt.AlignHCenter | Qt.AlignVCenter,
                   caption)
    p.end()
    return device
