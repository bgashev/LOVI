"""Анимации появления и исчезания. Один и тот же код рисует предпросмотр и готовый файл.

p: насколько клип «уже здесь»: 0 нет совсем, 1 стоит как обычно. Исчезание это то же
движение, прокрученное назад."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPolygonF, QRadialGradient

from . import fx, motion

# ключ, название появления, название исчезания
KINDS = (
    ("fade", "Проявление", "Растворение"),
    ("flash", "Вспышка", "В белое"),
    ("left", "Слева", "Влево"),
    ("right", "Справа", "Вправо"),
    ("up", "Снизу", "Вниз"),
    ("down", "Сверху", "Вверх"),
    ("grow", "Приближение", "Сжатие"),
    ("shrink", "Отдаление", "Наплыв"),
    ("pop", "Пружина", "Хлопок"),
    ("spin", "Вращение", "Улёт"),
    ("blur", "Из размытия", "В размытие"),
    ("pixel", "Из пикселей", "В пиксели"),
    ("wipe", "Шторка", "Стирание"),
    ("circle", "Круг", "В точку"),
    ("glitch", "Глитч", "Сбой"),
    ("soft", "Мягко снизу", "Мягко вниз"),
    ("bounce", "Отскок", "Подскок"),
    ("elastic", "Эластик", "Резинка"),
    ("stripes", "Полосами", "Разлёт"),
    ("shake", "Дрожь", "Встряска"),
    ("flip", "3D-поворот", "3D-уход"),
    ("glow", "Из света", "В свет"),
    ("drop", "Падение", "Обвал"),
    ("swing", "Маятник", "Качнуться прочь"),
    ("stamp", "Печать", "Отрыв"),
    ("skew", "Рывок", "Рывком прочь"),
    ("flicker", "Мерцание", "Затухание лампы"),
    ("typing", "Набор", "Стирание"),
)
PLAIN = KINDS                                    # рисует процессор; остальные — видеокарта (fx.py)
KINDS = (*fx.kinds(), *PLAIN)
KEYS = tuple(k for k, _, _ in KINDS)


def clamp(value):
    return max(0.0, min(1.0, value))


def progress(clip, t):
    """(p появления, p исчезания) клипа в момент t."""
    came = clamp((t - clip.start) / min(clip.anim_in_dur, clip.dur)) if clip.anim_in else 1.0
    stays = clamp((clip.end - t) / min(clip.anim_out_dur, clip.dur)) if clip.anim_out else 1.0
    return came, stays


# переходы между клипами главной дорожки: то же движение, но под новым клипом ещё виден прошлый
JOINS = (("", "Без перехода"), ("fade", "Растворение"), ("right", "Сдвиг"), ("up", "Снизу"), ("shrink", "Наезд"), ("blur", "Размытие"), ("wipe", "Шторка"), ("circle", "Круг"), ("flash", "Вспышка"), ("glitch", "Глитч"),
         ("spin", "Вихрь"), ("pixel", "Пиксели"),
         ("zoomhit", "Зум-удар"), ("whip", "Смаз"), ("split", "Разрез"), ("doors", "Двери"), ("stripes", "Полосы"), ("blinds", "Жалюзи"), ("flip", "Переворот"), ("diag", "Диагональ"),
         ("clock", "Часы"), ("diamond", "Ромб"), ("tiles", "Плитки"), ("leak", "Засвет"), ("film", "Плёнка"), ("ink", "Капли"), ("zigzag", "Расчёска"))
SIMPLE = JOINS
JOINS = (*SIMPLE, *(row for group, _ in fx.GROUPS for row in fx.joins(group)))


def joined(clip, t):
    """Насколько прошёл переход в клип: 1 — закончился."""
    return clamp((t - clip.start) / min(clip.join_dur, clip.dur)) if clip.join and clip.track == "main" else 1.0


def enter(painter, canvas, box, image, clip, came, stays, passed, t=None, before=None):
    """Клип на кадре: его движение и эффект, потом переход или своё появление и исчезание.

    before: прошлый кадр картинкой во весь canvas, нужен переходам видеокарты. Там движутся оба клипа."""
    if passed < 1 and fx.has(clip.join):
        key, p, rest = clip.join, passed, (1.0, stays, 1.0)
    elif passed >= 1 and came < 1 and fx.has(clip.anim_in):
        key, p, rest = clip.anim_in, came, (1.0, stays, 1.0)
    elif stays < 1 and fx.has(clip.anim_out):
        key, p, rest = clip.anim_out, stays, (came, 1.0, passed)
    else:
        key = ""
    if key:
        if fx.alone(key):
            plain = lambda q: _still(q, canvas, box, image, clip, *rest, t)
        else:
            strength = painter.opacity()

            def plain(q):
                if before is not None:
                    q.drawImage(canvas, before)
                q.setOpacity(strength)
                _still(q, canvas, box, image, clip, *rest, t)
        if (fx.alone(key) or before is not None) and fx.draw(painter, canvas, key, p, plain, before):
            return None
    return _still(painter, canvas, box, image, clip, came, stays, passed, t)


def _still(painter, canvas, box, image, clip, came, stays, passed, t):
    """Клип без видеокарточных появлений и переходов."""
    painter.save()
    if clip.motion or clip.fx:
        seconds = (clip.start if t is None else t) - clip.start
        u = seconds / clip.dur if clip.dur else 0.0
        if clip.motion and clip.fx:              # рамка и кинополосы стоят на месте, движется картинка под ними
            image = motion.dress(motion.inside(image, clip.motion, u, seconds), clip.fx, seconds, clip.fx_power)
        else:
            image = motion.dress(image, clip.fx, seconds, clip.fx_power)
            box = motion.move(painter, box, clip.motion, u, seconds)
    _enter(painter, canvas, box, image, clip, came, stays, passed)
    painter.restore()


def _enter(painter, canvas, box, image, clip, came, stays, passed):
    if passed < 1:
        return draw(painter, canvas, box, image, clip.join, passed, clip.anim_out, stays)
    draw(painter, canvas, box, image, clip.anim_in, came, clip.anim_out, stays)


def _soften(image, p, mode):
    """Размытие и пиксели: уменьшаем картинку и растягиваем обратно."""
    full = max(1, image.width())
    low = min(full, 14 if mode == Qt.FastTransformation else 18)
    wide = max(1, int(full * (low / full) ** (1 - p)))
    if wide >= full:
        return image
    small = image.scaledToWidth(wide, Qt.SmoothTransformation)
    return small.scaled(image.size(), Qt.IgnoreAspectRatio, mode)


def _white(image, amount):
    """Залить белым только то, что в картинке непрозрачно."""
    out = motion.work(image)
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    colour = QColor(255, 255, 255)
    colour.setAlphaF(clamp(amount))
    p.fillRect(out.rect(), colour)
    p.end()
    return out


def _smooth(p):
    return p * p * (3 - 2 * p)


def _bounce(p):
    """Долетел и два раза отскочил, каждый раз ниже."""
    if p < .6:
        return (p / .6) ** 2
    if p < .85:
        return 1 - .16 * (1 - ((p - .725) / .125) ** 2)
    return 1 - .04 * (1 - ((p - .925) / .075) ** 2)


def _mask(kind, seen, p):
    """Окно, через которое видно картинку: переходы, открывающие кадр по форме."""
    e, path = _smooth(p), QPainterPath()
    path.setFillRule(Qt.WindingFill)
    x, y, w, h, mid = seen.left(), seen.top(), seen.width(), seen.height(), seen.center()
    if kind == "doors":
        path.addRect(QRectF(mid.x() - w / 2 * e, y, w * e, h))
    elif kind == "blinds":
        for i in range(9):
            path.addRect(QRectF(x + w * i / 9, y, w / 9 * e + (.6 if e > 0 else 0), h))
    elif kind == "zigzag":
        for i in range(10):
            wide = w * e
            path.addRect(QRectF(x if i % 2 else x + w - wide, y + h * i / 10, wide, h / 10 + .6))
    elif kind == "diag":
        front = (w + h) * e
        path.addPolygon(QPolygonF([QPointF(x, y), QPointF(x + front, y), QPointF(x + front - h, y + h), QPointF(x, y + h)]))
    elif kind == "diamond":
        rx, ry = (w + 4) * e, (h + 4) * e
        path.addPolygon(QPolygonF([QPointF(mid.x(), mid.y() - ry), QPointF(mid.x() + rx, mid.y()), QPointF(mid.x(), mid.y() + ry), QPointF(mid.x() - rx, mid.y())]))
    elif kind == "clock":
        reach = math.hypot(w, h)
        path.moveTo(mid)
        path.arcTo(QRectF(mid.x() - reach, mid.y() - reach, reach * 2, reach * 2), 90, -360 * e)
        path.closeSubpath()
    elif kind == "tiles":
        cols = 10
        side = w / cols
        rows = max(1, math.ceil(h / side))
        chance = random.Random(7)
        for row in range(rows):
            for col in range(cols):
                when = chance.random() * .6
                grow = clamp((p - when) / .4)
                if grow:
                    size = (side + 1) * grow
                    path.addRect(QRectF(x + side * (col + .5) - size / 2, y + side * (row + .5) - size / 2, size, size))
    elif kind == "ink":
        chance, reach = random.Random(11), math.hypot(w, h)
        for i in range(14):
            at = QPointF(x + chance.random() * w, y + chance.random() * h)
            grow = clamp((p - i * .025) / .65)
            if grow:
                path.addEllipse(at, reach * .45 * _smooth(grow), reach * .45 * _smooth(grow))
        if p > .9:
            path.addRect(seen.adjusted(w, h, -w, -h).united(QRectF(mid.x() - w * (p - .9) * 5, mid.y() - h * (p - .9) * 5, w * (p - .9) * 10, h * (p - .9) * 10)))
    return path


def draw(painter, canvas, box, image, kind_in="", p_in=1.0, kind_out="", p_out=1.0, before=None):
    """Нарисовать image в прямоугольнике box на кадре canvas с учётом обеих анимаций."""
    for key, p, rest in ((kind_in, p_in, ("", 1.0, kind_out, p_out)), (kind_out, p_out, (kind_in, p_in, "", 1.0))):
        if p < 1 and fx.has(key) and (fx.alone(key) or before is not None) \
                and fx.draw(painter, canvas, key, p, lambda q, rest=rest: draw(q, canvas, box, image, *rest), before):
            return
    # видеокарта не взяла эффект: простое растворение вместо пустого места
    active = [("fade" if fx.has(k) else k, p) for k, p in ((kind_in, p_in), (kind_out, p_out)) if k and p < 1.0]
    painter.save()
    painter.setClipRect(canvas, Qt.IntersectClip)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.Antialiasing)
    opacity, dx, dy, sx, sy, angle = painter.opacity(), 0.0, 0.0, 1.0, 1.0, 0.0
    glitch = None
    pieces, streak, leak, caret = None, 0.0, None, None
    for kind, p in active:
        p = clamp(p)
        away = (1 - p) ** 3          # движение тормозит у цели
        soon = clamp(p * 3)          # прозрачность набирается быстро
        if kind == "fade":
            opacity *= p
        elif kind == "flash":
            image = _white(image, 1 - p)
            opacity *= clamp(p * 4)
        elif kind == "left":
            dx -= away * (box.right() - canvas.left())
        elif kind == "right":
            dx += away * (canvas.right() - box.left())
        elif kind == "up":
            dy += away * (canvas.bottom() - box.top())
        elif kind == "down":
            dy -= away * (box.bottom() - canvas.top())
        elif kind == "grow":
            sx = sy = sx * (1 - .65 * away)
            opacity *= soon
        elif kind == "shrink":
            sx = sy = sx * (1 + .7 * away)
            opacity *= soon
        elif kind == "pop":
            s = p - 1
            size = max(.001, 1 + 2.7 * s ** 3 + 1.7 * s ** 2)  # перелёт и возврат
            sx, sy = sx * size, sy * size
            opacity *= soon
        elif kind == "spin":
            angle -= away * 270
            sx = sy = sx * max(.001, 1 - away)
            opacity *= soon
        elif kind == "blur":
            image = _soften(image, p, Qt.SmoothTransformation)
            opacity *= clamp(p * 1.6)
        elif kind == "pixel":
            image = _soften(image, p, Qt.FastTransformation)
            opacity *= soon
        elif kind == "wipe":
            e = p * p * (3 - 2 * p)
            painter.setClipRect(QRectF(box.left(), box.top(), box.width() * e, box.height()),
                                Qt.IntersectClip)
        elif kind == "circle":
            e = p * p * (3 - 2 * p)
            reach = math.hypot(min(box.width(), canvas.width()),
                               min(box.height(), canvas.height())) / 2 + 2
            seen = box.intersected(canvas)
            hole = QPainterPath()
            hole.addEllipse(seen.center(), reach * e, reach * e)
            painter.setClipPath(hole, Qt.IntersectClip)
        elif kind == "glitch":
            glitch = p
            opacity *= clamp(p * 2.5)
        elif kind in ("doors", "blinds", "zigzag", "diag", "diamond", "clock", "tiles", "ink"):
            painter.setClipPath(_mask(kind, box.intersected(canvas), p), Qt.IntersectClip)
        elif kind == "soft":
            dy += (1 - _smooth(p)) * canvas.height() * .08
            opacity *= _smooth(p)
        elif kind == "bounce":
            dy -= (1 - _bounce(p)) * (box.bottom() - canvas.top())
        elif kind == "elastic":
            size = max(.001, 1 - (1 - p) ** 2 * math.cos(p * math.pi * 4.5)) if p > 0 else .001
            sx, sy = sx * size, sy * (2 - size if .5 < size < 1.5 else size)
            opacity *= soon
        elif kind in ("stripes", "split"):
            count = 8 if kind == "stripes" else 2
            pieces = []
            for i in range(count):
                way = -1 if i % 2 == 0 else 1
                if kind == "stripes":
                    part = QRectF(box.left() + way * away * canvas.width(), box.top() + box.height() * i / count, box.width(), box.height() / count + .6)
                    source = QRectF(0, image.height() * i / count, image.width(), image.height() / count)
                else:
                    part = QRectF(box.left() + box.width() * i / 2, box.top() + way * away * canvas.height(), box.width() / 2 + .6, box.height())
                    source = QRectF(image.width() * i / 2, 0, image.width() / 2, image.height())
                pieces.append((part, source))
            opacity *= soon
        elif kind == "shake":
            dx += math.sin(p * 38) * (1 - p) ** 2 * canvas.width() * .09
            angle += math.sin(p * 29) * (1 - p) ** 2 * 5
            opacity *= soon
        elif kind == "flip":
            sx *= max(.001, math.sin(_smooth(p) * math.pi / 2))
            sy *= 1 + (1 - p) * .12
            opacity *= soon
        elif kind == "glow":
            image = _white(image, (1 - p) ** .7)
            sx = sy = sx * (1 + .12 * away)
            opacity *= _smooth(p)
        elif kind == "drop":
            dy -= (1 - p ** 2) * (box.bottom() - canvas.top())
            angle += (1 - p) * -18
        elif kind == "swing":
            angle += math.cos(p * math.pi * 3.5) * (1 - p) ** 1.5 * 24
            opacity *= soon
        elif kind == "stamp":
            size = 1 + 1.6 * (1 - min(1.0, p / .7)) ** 2 - (math.sin((p - .7) / .3 * math.pi) * .06 if p > .7 else 0)
            sx, sy = sx * size, sy * size
            opacity *= clamp(p * 2)
        elif kind == "skew":
            dx -= away * canvas.width() * .7
            sx *= 1 + away * .6
            sy *= 1 - away * .35
            opacity *= soon
        elif kind == "flicker":
            lit = random.Random(int(p * 18)).random() < p * 1.15
            opacity *= (1.0 if lit else .12) * clamp(p * 4)
        elif kind == "typing":              # открывается шагами, как будто набирают; за текстом курсор
            typed = math.floor(p * 24) / 24
            painter.setClipRect(QRectF(box.left(), box.top(), box.width() * typed, box.height()), Qt.IntersectClip)
            caret = typed if int(p * 30) % 2 == 0 else None
        elif kind == "zoomhit":
            sx = sy = sx * (1 + 1.3 * away)
            image = _white(image, (1 - p) ** 2 * .9)
            opacity *= clamp(p * 5)
        elif kind == "whip":
            streak = away
            dx += away * canvas.width()
        elif kind == "leak":
            leak = math.sin(p * math.pi)
            opacity *= _smooth(p)
        elif kind == "film":
            dy += away * canvas.height()
            dx += math.sin(p * 55) * (1 - p) * canvas.width() * .012
            image = _white(image, (1 - p) * .25 * (int(p * 16) % 2))
    middle = box.center()
    painter.translate(middle + QPointF(dx, dy))
    painter.rotate(angle)
    painter.scale(sx, sy)
    painter.translate(-middle)
    painter.setOpacity(clamp(opacity))
    if pieces is not None:
        for part, source in pieces:
            painter.drawImage(part, image, source)
    elif glitch is None:
        if streak > .01:                     # смаз: несколько бледных копий следом
            painter.setOpacity(clamp(opacity) * .28)
            for i in range(1, 6):
                painter.drawImage(box.translated(streak * box.width() * .09 * i, 0), image)
            painter.setOpacity(clamp(opacity))
        painter.drawImage(box, image)
    else:  # полосы разъезжаются вбок; случайность привязана к кадру, а не к запуску
        chance = random.Random(int(glitch * 14))
        bands = 14
        for i in range(bands):
            shift = (chance.random() - .5) * box.width() * .35 * (1 - glitch)
            if chance.random() < .35:
                shift = 0
            part = QRectF(box.left() + shift, box.top() + box.height() * i / bands,
                          box.width(), box.height() / bands + .6)
            source = QRectF(0, image.height() * i / bands, image.width(), image.height() / bands)
            painter.drawImage(part, image, source)
    if caret:
        painter.setOpacity(1)
        painter.fillRect(QRectF(box.left() + box.width() * caret - 3, box.top() + box.height() * .22, 3, box.height() * .56), QColor(255, 255, 255, 220))
    if leak:                                 # тёплый засвет, как от плёнки
        glare = QRadialGradient(QPointF(box.left() + box.width() * (1.1 - leak * .7), box.top() + box.height() * .3), box.width() * .9)
        glare.setColorAt(0, QColor(255, 214, 150, int(240 * leak)))
        glare.setColorAt(.5, QColor(255, 120, 60, int(150 * leak)))
        glare.setColorAt(1, QColor(255, 60, 40, 0))
        painter.setOpacity(1)
        painter.setCompositionMode(QPainter.CompositionMode_Screen)
        painter.fillRect(box, glare)
    painter.restore()
