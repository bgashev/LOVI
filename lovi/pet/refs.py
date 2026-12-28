"""Референсы персонажа: принять файл, перетаскивание или буфер и собрать до трёх в одну картинку для чата ИИ.

Одна картинка — потому что в чат её кладут одним Ctrl+V."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter

from .. import toolwork
from ..studio import text

MOST = 3
KINDS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".heic", ".heif")
SIDE, TALL, WIDE, CAP, GAP = 1536, 1024, 2400, 44, 24


def paths(mime):
    return [u.toLocalFile() for u in mime.urls() if u.isLocalFile() and u.toLocalFile().lower().endswith(KINDS)]


def has(mime):
    """Картинка ли это: файл или картинка из буфера без текста (иначе вставляют текст)."""
    return mime is not None and bool(paths(mime) or mime.hasImage() and not mime.text().strip())


def fit(image):
    if max(image.width(), image.height()) <= SIDE:
        return image
    return image.scaled(SIDE, SIDE, Qt.KeepAspectRatio, Qt.SmoothTransformation)


def read(path):
    """Файл → QImage, с поворотом камеры. Не читается — toolwork.Failed."""
    image = toolwork.load_picture(path, SIDE)[0]
    return QImage(image.tobytes("raw", "RGBA"), image.width, image.height, image.width * 4, QImage.Format_RGBA8888).copy()


def taken(mime):
    """Всё, что можно взять: пути файлов или одна картинка из буфера."""
    found = paths(mime)
    if found:
        return found
    image = mime.imageData()
    if not isinstance(image, QImage):
        image = image.toImage() if hasattr(image, "toImage") else QImage()
    return [image] if not image.isNull() else []


def sheet(images):
    """Один референс — как есть, несколько — в ряд с подписями."""
    if len(images) == 1:
        return images[0]
    high = min(TALL, max(i.height() for i in images))
    wides = [i.width() * high / i.height() for i in images]
    k = min(1.0, (WIDE - GAP * (len(images) + 1)) / sum(wides))
    out = QImage(round(sum(wides) * k) + GAP * (len(images) + 1), round(high * k) + CAP + GAP * 2, QImage.Format_RGB32)
    out.fill(QColor("#FFFFFF"))
    p = QPainter(out)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    x = float(GAP)
    for n, (image, wide) in enumerate(zip(images, wides), 1):
        text(p, QRectF(x, GAP / 2, wide * k, CAP), f"REFERENCE {n}", 24, "#111111", 800, elide=True)
        p.drawImage(QRectF(x, GAP / 2 + CAP, wide * k, high * k), image)
        x += wide * k + GAP
    p.end()
    return out
