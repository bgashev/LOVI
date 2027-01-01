"""Точки на фото в переписке: булавки на снимке и плашки под ним, которые раскрываются с лупой."""
import os

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QImageReader, QPainterPath, QPen, QPixmap

from ..studio import face, text
from ..widgets import T
from .draw import icon, mix, square

WIDE, SHOWN, CROP = 264.0, 3, 66
MINE, THEIRS = "#FF6B4A", "#8B6CF0"
# тёмные «рабочие» окна: разбор видео и правки на фото
PANEL, RAISE, HAIR, INK, DIM = "#141210", "#1F1C19", "#2C2824", "#EDE8E3", "#8C847D"
_cache = {}


def load(path):
    """Снимок целиком (с поворотом из EXIF), не крупнее 1600 по длинной стороне; None — не читается."""
    try:
        key = path, os.path.getmtime(path), os.path.getsize(path)
    except OSError:
        return None
    if key not in _cache:
        while len(_cache) >= 8:
            del _cache[next(iter(_cache))]
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        size, shot = reader.size(), None
        if size.isValid() and key[2] < 60 * 1024 * 1024:
            if max(size.width(), size.height()) > 1600:
                reader.setScaledSize(size.scaled(QSize(1600, 1600), Qt.KeepAspectRatio))
            image = reader.read()
            shot = None if image.isNull() else QPixmap.fromImage(image)
        _cache[key] = shot
    return _cache[key]


def fit(area, shot):
    """Прямоугольник снимка внутри area, без обрезки: точки должны лежать там же, где их ставили."""
    ratio = min(area.width() / shot.width(), area.height() / shot.height())
    w, h = shot.width() * ratio, shot.height() * ratio
    return QRectF(area.center().x() - w / 2, area.center().y() - h / 2, w, h)


def colour(mark, me):
    """Свои точки коралловые, чужие — сиреневые. me — это моё сообщение."""
    return MINE if bool(mark.get("mine")) == me else THEIRS


def pin(p, at, number, tone, size=22, lift=0.0):
    """Метка с номером: плоский квадратик с тонкой светлой кромкой."""
    side = round(size * .86)
    box = square(at.x(), at.y() - lift * .2, side)
    p.setPen(QPen(QColor(255, 255, 255, 215), 1))
    p.setBrush(QColor(tone))
    p.drawRoundedRect(box, side * .26, side * .26)
    text(p, box, str(number), max(9, int(side * .52)), "#FFFFFF", 800)
    p.setPen(Qt.NoPen)


def lines_of(words, wide):
    from .view import lines
    return lines(words, face(12, 600), wide)


def measure(talk, item, message):
    """Разложить карточку: (ширина, высота) и всё нужное для краски."""
    mid = message["id"]
    shot = load(message["path"]) if message.get("path") else None
    if shot:
        head = 8 + min(220.0, max(110.0, 248 * shot.height() / shot.width()))
    else:
        head = 78.0 + (36 if not message["me"] and message.get("progress") is None else 0)
    every = (mid, "all") in talk.unfolded
    rows = []
    for n, mark in enumerate(message["marks"] if every else message["marks"][:SHOWN]):
        share = talk.opening.get((mid, n), 1.0 if (mid, n) in talk.unfolded else 0.0)
        body = lines_of(mark["t"], WIDE - 56 - (CROP + 10 if shot else 0))
        big = max(CROP + 16.0 if shot else 0.0, body[2] + 34)
        rows.append((34 + (big - 34) * share, share, body))
    more = len(message["marks"]) - SHOWN
    tail = 28 if more > 0 else 0
    item["marked"] = shot, head, rows, more
    return WIDE, head + 8 + sum(r[0] + 4 for r in rows) + tail + 22


def paint(talk, p, item, box):
    message, mid, me = item["m"], item["m"]["id"], item["m"]["me"]
    shot, head, rows, more = item["marked"]
    if shot:
        area = QRectF(box.x() + 8, box.y() + 8, box.width() - 16, head - 8)
        clip = QPainterPath()
        clip.addRoundedRect(area, 14, 14)
        p.save()
        p.setClipPath(clip, Qt.IntersectClip)
        p.fillRect(area, mix(T["card"], "#000000", .08))
        at = fit(area, shot)
        p.drawPixmap(at, shot, QRectF(shot.rect()))
        p.restore()
        talk.hits.append((area, "board", mid, ""))
        for n, mark in enumerate(message["marks"]):
            point = QPointF(at.x() + mark["x"] * at.width(), at.y() + mark["y"] * at.height())
            hot = (mid, n) in talk.unfolded
            pin(p, point, n + 1, colour(mark, me), 22 if hot else 18)
            talk.hits.append((square(point.x(), point.y(), 24), "pin", mid, str(n)))
        badge = QRectF(area.right() - 30, area.y() + 6, 24, 24)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 130))
        p.drawEllipse(badge)
        icon(p, "pin", square(badge.center().x(), badge.center().y(), 13), "#FFFFFF", 2.2)
    else:
        talk.file(p, message, QRectF(box.x(), box.y(), box.width(), head))
    y = box.y() + head + 8
    for n, (high, share, body) in enumerate(rows):
        mark = message["marks"][n]
        tone = colour(mark, me)
        plate = QRectF(box.x() + 8, y, box.width() - 16, high)
        p.setPen(QPen(QColor(tone), 1.4) if share > .5 else Qt.NoPen)
        p.setBrush(mix(T["card"], tone, .05 * share))
        p.drawRoundedRect(plate, 13, 13)
        pin(p, QPointF(plate.x() + 18, plate.y() + 17), n + 1, tone, 18)
        left = plate.x() + 34
        p.save()
        p.setClipRect(plate, Qt.IntersectClip)
        if share < .5:                                     # свёрнуто: одна строка
            p.setOpacity(1 - share * 2)
            text(p, QRectF(left, plate.y(), plate.width() - 58, 34), mark["t"].replace("\n", " "), 12, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        else:                                              # раскрыто: кто, текст целиком и лупа
            p.setOpacity(share * 2 - 1)
            who = "Ты" if bool(mark.get("mine")) == me else talk.peer_name or "Собеседник"
            text(p, QRectF(left, plate.y() + 8, 140, 16), who, 11, tone, 800, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            p.setPen(QColor(T["fg"]))
            for layout, top in body[0]:
                layout.draw(p, QPointF(left, plate.y() + 27 + top))
            if shot:
                loupe = QRectF(plate.right() - CROP - 8, plate.y() + 8, CROP, CROP)
                ring = QPainterPath()
                ring.addRoundedRect(loupe, 16, 16)
                p.save()
                p.setClipPath(ring, Qt.IntersectClip)
                p.fillRect(loupe, QColor(T["soft"]))
                side = max(shot.width(), shot.height()) * .16
                cut = square(mark["x"] * shot.width(), mark["y"] * shot.height(), side)
                p.drawPixmap(loupe, shot, cut)
                p.restore()
                p.setPen(QPen(QColor(tone), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(loupe, 16, 16)
                p.drawEllipse(square(loupe.center().x(), loupe.center().y(), 14))
        p.restore()
        if share < .5:
            p.setPen(QPen(QColor(T["mu"]), 1.8, Qt.SolidLine, Qt.RoundCap))
            x, c = plate.right() - 16, plate.y() + 17
            p.drawLine(QPointF(x - 4, c - 2), QPointF(x, c + 2))
            p.drawLine(QPointF(x, c + 2), QPointF(x + 4, c - 2))
        talk.hits.append((plate, "pin", mid, str(n)))
        y += high + 4
    if more > 0:
        line = QRectF(box.x() + 8, y, box.width() - 16, 24)
        every = (mid, "all") in talk.unfolded
        text(p, line, "Свернуть" if every else f"Ещё правки: {more}", 11, T["ac"], 800)
        talk.hits.append((line, "marks_all", mid, ""))


def toggle(talk, mid, n):
    """Раскрыть или свернуть плашку, плавно."""
    key = (mid, n)
    opening = key not in talk.unfolded
    talk.unfolded.symmetric_difference_update({key})
    old = talk.anims.pop(key, None)
    if old:
        old.stop()
    move = talk.anims[key] = QVariantAnimation(talk)
    move.setDuration(220)
    move.setStartValue(float(talk.opening.get(key, 0.0 if opening else 1.0)))
    move.setEndValue(1.0 if opening else 0.0)

    def step(value):
        talk.opening[key] = float(value)
        talk.relayout()

    def done():
        talk.opening.pop(key, None)
        talk.anims.pop(key, None)
        talk.relayout()

    talk.opening[key] = move.startValue()
    move.valueChanged.connect(step)
    move.finished.connect(done)
    talk.relayout()
    move.start()
