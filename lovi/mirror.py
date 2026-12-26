"""Зеркало для ИИ: снимок того, что у него вышло на самом деле. Просьба написана прямо на картинке,
поэтому в чат достаточно вставить одно изображение."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .studio import face, text

LEFT = Qt.AlignLeft | Qt.AlignVCenter
WIDE, EDGE, GAP, CAP = 1500, 36, 16, 30
MARK = "HOW IT LOOKS IN THE APP"


def sheet(ask, rows):
    """ask: строки просьбы. rows: ряды, в каждом (подпись, картинка); картинки ряда одной высоты встают в строку."""
    k = min(1.0, *((WIDE - 2 * EDGE - GAP * (len(row) - 1)) / sum(im.width() for _, im in row) for row in rows))      # один масштаб на всех
    lines = [(row, max(im.height() for _, im in row) * k) for row in rows]
    head = EDGE + 44 + 27 * len(ask) + 14
    out = QImage(WIDE, round(head + sum(h + CAP + GAP for _, h in lines) + EDGE - GAP), QImage.Format_RGB32)
    out.fill(QColor("#FFFFFF"))
    p = QPainter(out)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    text(p, QRectF(EDGE, EDGE - 8, WIDE - 2 * EDGE, 40), MARK, 27, "#111111", 800, align=LEFT)
    for n, line in enumerate(ask):
        text(p, QRectF(EDGE, EDGE + 40 + 27 * n, WIDE - 2 * EDGE, 26), line, 17.5, "#333333", 500, align=LEFT)
    y = head
    for row, high in lines:
        x = EDGE
        for words, image in row:
            wide = image.width() * k
            text(p, QRectF(x, y, wide, CAP - 4), words, 16, "#111111", 700, align=LEFT, elide=True)
            p.drawImage(QRectF(x, y + CAP, wide, image.height() * k), image)
            x += wide + GAP
        y += high + CAP + GAP
    p.end()
    return out


def room(words):
    """Самая длинная строка просьбы должна влезать целиком."""
    from PySide6.QtGui import QFontMetricsF
    return QFontMetricsF(face(17.5, 500)).horizontalAdvance(words) <= WIDE - 2 * EDGE
