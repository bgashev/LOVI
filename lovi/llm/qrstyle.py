"""Три стиля QR-кода для выбора в чате. Модули всегда тёмные на светлом: так читают все камеры."""
import segno
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QRadialGradient

STYLES = (("strict", "Строгий", "для печати"), ("brand", "Фирменный", "цвет и точки"),
          ("creative", "Креативный", "рамка и градиент"))
QUIET = 4  # пустое поле вокруг, в модулях


def render(text, style="strict", size=1024):
    code = segno.make(text, error="h" if style == "creative" else "q", micro=False)
    rows = [list(row) for row in code.matrix]
    n = len(rows)
    frame = 2 if style == "creative" else 0  # тёмная рамка снаружи светлого поля
    cell = size / (n + 2 * (QUIET + frame))
    first = (QUIET + frame) * cell
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(QColor("#1d1b18" if frame else "#fff3ec" if style == "brand" else "#ffffff"))
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing, style != "strict")
    p.setPen(Qt.NoPen)
    if frame:
        p.setBrush(QColor("#fff8f3"))
        inner = QRectF(frame * cell, frame * cell, size - 2 * frame * cell, size - 2 * frame * cell)
        p.drawRoundedRect(inner, cell * 3, cell * 3)
    ink = QColor("#111111")
    if style == "brand":
        ink = QColor("#b8351a")
    elif style == "creative":
        ink = QLinearGradient(first, first, size - first, size - first)
        for at, name in ((0, "#c4401f"), (.5, "#9c2d55"), (1, "#3b1c52")):
            ink.setColorAt(at, QColor(name))
    p.setBrush(ink)

    def eye(x, y):
        return (x < 7 and y < 7) or (x >= n - 7 and y < 7) or (x < 7 and y >= n - 7)

    middle, hole = n / 2, n * .11 if style == "creative" else 0

    def on(x, y):
        return (0 <= x < n and 0 <= y < n and bool(rows[y][x]) and not eye(x, y)
                and not (hole and abs(x + .5 - middle) < hole and abs(y + .5 - middle) < hole))

    for y in range(n):
        for x in range(n):
            if not on(x, y):
                continue
            left, top = first + x * cell, first + y * cell
            if style == "strict":
                p.drawRect(QRectF(int(left), int(top), int(left + cell) - int(left),
                                  int(top + cell) - int(top)))
                continue
            radius = cell * (.45 if style == "brand" else .48)
            p.drawEllipse(QPointF(left + cell / 2, top + cell / 2), radius, radius)
            if style == "creative":  # соседние точки сливаются в линии
                if on(x + 1, y):
                    p.drawRect(QRectF(left + cell / 2, top + cell * .06, cell, cell * .88))
                if on(x, y + 1):
                    p.drawRect(QRectF(left + cell * .06, top + cell / 2, cell * .88, cell))
    round_by = {"strict": 0.0, "brand": 1.8, "creative": 2.5}[style] * cell
    for ex, ey in ((0, 0), (n - 7, 0), (0, n - 7)):
        left, top = first + ex * cell, first + ey * cell
        ring = QPainterPath()
        ring.setFillRule(Qt.OddEvenFill)
        ring.addRoundedRect(QRectF(left, top, 7 * cell, 7 * cell), round_by, round_by)
        ring.addRoundedRect(QRectF(left + cell, top + cell, 5 * cell, 5 * cell),
                            round_by * .65, round_by * .65)
        p.drawPath(ring)
        p.drawRoundedRect(QRectF(left + 2 * cell, top + 2 * cell, 3 * cell, 3 * cell),
                          round_by * .45, round_by * .45)
    if hole:  # маленькая сфера LOVI в центре
        centre, radius = QPointF(size / 2, size / 2), hole * cell * .82
        orb = QRadialGradient(centre - QPointF(radius * .35, radius * .4), radius * 1.7)
        for at, name in ((0, "#ffd0bb"), (.5, "#ff5c39"), (1, "#8d2a52")):
            orb.setColorAt(at, QColor(name))
        p.setBrush(orb)
        p.drawEllipse(centre, radius, radius)
    p.end()
    return image
