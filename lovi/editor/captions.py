"""Субтитры по словам. Одна и та же кисть рисует их в окне и в готовом ролике.

Всё, что настраивается, лежит плоским словарём в project.captions; стиль из STYLES просто
записывает туда свой набор значений."""
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen, QTransform

from ..typeface import DISPLAY, TEXT

HANG = .6                    # сколько секунд висит последняя строка
LEAD, LEAST = .05, .7        # на сколько слово выходит раньше звука; меньше этого строка не мелькает
SHARE = .05                  # кегль при размере 100% — доля меньшей стороны кадра
SHORT_WORDS = {"в", "во", "и", "а", "но", "на", "с", "со", "к", "ко", "по", "у", "о", "об", "за", "из", "от", "до", "не", "ни", "для", "без", "что", "как"}
TAIL_WORDS = {"же", "бы", "ли", "б", "ж"}      # эти держатся за слово перед собой
HIDDEN = {"э", "эм", "ээ", "эээ", "ммм", "мм", "эмм"}     # мычание в субтитрах ни к чему

FONTS = (("head", "Geologica", DISPLAY), ("text", "Onest", TEXT), ("golos", "Golos", "LOVI Golos"), ("book", "Literata", "LOVI Book"), ("round", "Nunito", "LOVI Round"))
EFFECTS = (("color", "Цветом"), ("plate", "Плашкой"), ("grow", "Увеличением"), ("karaoke", "Караоке"), ("underline", "Чертой"), ("appear", "По одному слову"), ("none", "Не выделять"))
INS = (("none", "Без анимации"), ("fade", "Проявление"), ("pop", "Выскок"), ("rise", "Снизу"), ("drop", "Сверху"), ("slide", "Сбоку"), ("zoom", "Наезд"))
OUTS = (("none", "Без анимации"), ("fade", "Растворение"), ("sink", "Вниз"), ("rise", "Вверх"), ("shrink", "Сжатие"))
PLATES = (("none", "Нет"), ("block", "Общая"), ("line", "По строкам"))
TITLES = (("off", "Не замечать"), ("top", "Уходить наверх"), ("hide", "Прятаться"))
# поля кадра в процентах: бока, верх, низ
ZONES = (("auto", "Авто", None), ("reels", "Reels, TikTok", (9, 12, 22)), ("shorts", "Shorts", (9, 10, 18)), ("youtube", "YouTube", (8, 7, 10)), ("center", "С запасом", (14, 15, 15)), ("own", "Свои поля", None))

LOOK = {"font": "head", "weight": 800, "size": 100, "caps": False, "punct": False, "spacing": 0, "leading": 118, "align": "center",
        "color": "#FFFFFF", "hot": "#FF6B4A", "dim": 0, "outline": 16, "outline_color": "#000000",
        "shadow": 35, "shadow_dist": 6, "shadow_blur": 30, "shadow_color": "#000000",
        "plate": "none", "plate_color": "#000000", "plate_alpha": 66, "round": 35,
        "effect": "color", "in": "pop", "out": "none", "time": 160, "words": 3, "lines": 3}
STYLES = (("pop", "Контур", {}),
          ("chip", "Плашка", {"effect": "plate", "hot": "#FF5C39", "outline": 0, "shadow": 45}),
          ("gold", "Золото", {"hot": "#FFD43B", "size": 104, "effect": "grow"}),
          ("calm", "Спокойный", {"font": "text", "weight": 700, "size": 80, "hot": "#FFFFFF", "dim": 35, "outline": 0, "shadow": 65, "in": "fade", "out": "fade"}),
          ("box", "Подложка", {"font": "text", "weight": 700, "size": 80, "hot": "#FFD43B", "outline": 0, "shadow": 0, "plate": "block", "in": "rise"}),
          ("karaoke", "Караоке", {"hot": "#54E38E", "effect": "karaoke", "in": "fade", "out": "fade", "words": 4}),
          ("neon", "Неон", {"hot": "#B9BCFF", "outline": 0, "shadow": 90, "shadow_dist": 0, "shadow_blur": 75, "shadow_color": "#7A6CFF", "in": "zoom", "out": "fade"}),
          ("big", "Крупно", {"size": 140, "caps": True, "words": 2, "effect": "grow", "hot": "#FFE14A", "outline": 20}),
          ("type", "Печать", {"font": "golos", "weight": 700, "size": 88, "effect": "appear", "hot": "#FFFFFF", "in": "none", "outline": 10, "words": 5}),
          ("clean", "Чистый", {"font": "golos", "weight": 700, "size": 82, "effect": "none", "outline": 0, "shadow": 70, "in": "fade", "out": "fade", "words": 6}))
USUAL = {"on": False, "style": "pop", "y": .30, "x": 0.0, "beat": True, "zone": "auto", "mx": 9, "mtop": 10, "mbottom": 18,
         "sync": 0, "titles": "off", **LOOK}
RANGES = {"y": (-.45, .45), "x": (-.4, .4), "size": (40, 220), "weight": (300, 900), "spacing": (-6, 30), "leading": (90, 200), "dim": (0, 80),
          "outline": (0, 36), "shadow": (0, 100), "shadow_dist": (0, 30), "shadow_blur": (0, 100), "plate_alpha": (0, 100), "round": (0, 100),
          "time": (60, 700), "words": (1, 7), "lines": (1, 3), "mx": (3, 30), "mtop": (2, 40), "mbottom": (2, 45), "sync": (-800, 800)}
CHOICES = {"font": FONTS, "effect": EFFECTS, "in": INS, "out": OUTS, "plate": PLATES, "titles": TITLES, "zone": ZONES,
           "align": (("left",), ("center",), ("right",))}


def preset(key):
    """Все значения вида для стиля."""
    row = next((s for s in STYLES if s[0] == key), STYLES[0])
    return {**LOOK, **row[2], "style": row[0]}


def state(project):
    kept = {**USUAL, **preset(project.captions.get("style", "pop")), **{k: v for k, v in project.captions.items() if k in USUAL}}
    if kept["style"] not in [s[0] for s in STYLES]:
        kept["style"] = "pop"
    for key, (low, high) in RANGES.items():
        try:
            kept[key] = type(USUAL[key])(max(low, min(high, float(kept[key]))))
        except (TypeError, ValueError):
            kept[key] = USUAL[key]
    for key, rows in CHOICES.items():
        if kept[key] not in [r[0] for r in rows]:
            kept[key] = USUAL[key]
    return kept


def groups(words, limit=3):
    """Строки субтитров: до limit слов. Конец фразы, пауза и запятая рвут строку, а предлог или союз
    в конце не остаётся: он уходит к своему слову в следующую."""
    out = []
    for word in words:
        last = out[-1] if out else None
        if last and word[0].lower().strip(".,!?…") in TAIL_WORDS and word[1] - last[-1][2] < .7:
            last.append(word)
            continue
        if last and len(last) < limit and word[1] - last[-1][2] < .7 and last[-1][0][-1:] not in ".!?…" \
                and not (len(last) > 1 and last[-1][0][-1:] in ",;:") and sum(len(w[0]) for w in last) + len(word[0]) < 8 * limit:
            last.append(word)
        else:
            carry = []
            while limit > 1 and last and len(last) > 1 and last[-1][0].lower() in SHORT_WORDS and word[1] - last[-1][2] < .7:
                carry.insert(0, last.pop())
            out.append([*carry, word])
    return out


def shown(word, kept):
    """Как слово выглядит на экране."""
    if not kept["punct"]:
        word = word.rstrip(".,;:—–-").strip("«»\"") or word
    return word.upper() if kept["caps"] else word


def rows(project, kept=None):
    """Строки на ленте: [(начало, конец, [слова], [начала слов], [концы слов])] — с учётом сдвига синхронности."""
    kept = kept or state(project)
    shift = kept["sync"] / 1000 - LEAD
    words = [w for w in project.words() if w[0].lower().strip(".,!?…-–—") not in HIDDEN]
    made = groups(words, kept["words"])
    out = []
    for n, row in enumerate(made):
        start = max(0.0, row[0][1] + shift)
        end = max(row[-1][2] + HANG, row[0][1] + LEAST) + shift
        if n + 1 < len(made):
            end = min(end, made[n + 1][0][1] + shift)
        if end - start > .01:
            out.append((start, end, [shown(w[0], kept) for w in row], [max(start, w[1] + shift) for w in row], [w[2] + shift for w in row]))
    return out


def moments(project):
    """Что на экране и когда: [(начало, конец, слова строки, номер текущего)]."""
    out = []
    for start, end, words, begins, _ in rows(project):
        for k, a in enumerate(begins):
            b = begins[k + 1] if k + 1 < len(begins) else end
            if b - a > .01:
                out.append((a, b, words, k))
    return out


def font_of(kept, size):
    face = QFont(next(f[2] for f in FONTS if f[0] == kept["font"]))
    face.setWeight(QFont.Weight(int(round(kept["weight"] / 100) * 100)))
    face.setPixelSize(max(6, round(size)))
    face.setHintingPreference(QFont.PreferNoHinting)
    if kept["spacing"]:
        face.setLetterSpacing(QFont.AbsoluteSpacing, size * kept["spacing"] / 100)
    return face


def margins(box, kept):
    """Безопасная область кадра: внутрь неё текст не выходит никогда."""
    if kept["zone"] == "auto":
        tall = box.height() > box.width() * 1.2                      # вертикальный ролик: снизу кнопки соцсетей
        sides, top, bottom = (9, 10, 18) if tall else (9, 7, 8)
    else:
        sides, top, bottom = kept["mx"], kept["mtop"], kept["mbottom"]
    return box.adjusted(box.width() * sides / 100, box.height() * top / 100, -box.width() * sides / 100, -box.height() * bottom / 100)


def layout(box, words, kept):
    """Кегль и строки: [(номера слов, ширина)], ширины слов, кегль, пробел, шрифт, метрики.

    Кегль один на весь ролик: длинную фразу переносим, а мельче делаем только то,
    что иначе не влезает в поля."""
    safe = margins(box, kept)
    size = SHARE * min(box.height(), box.width() * 1.35) * kept["size"] / 100
    limit = kept["lines"]
    for _ in range(14):
        face = font_of(kept, size)
        metrics = QFontMetricsF(face)
        wides = [metrics.horizontalAdvance(w) for w in words]
        space = size * (.46 if kept["effect"] == "grow" else .32)      # растущему слову нужен запас
        pad = size * (.5 if kept["plate"] != "none" or kept["effect"] == "plate" else .24)
        room = safe.width() - pad * 2

        def span(a, b):
            return sum(wides[a:b]) + space * (b - a - 1)
        lines = balance(len(words), span, room)
        if max(wides, default=0) <= room and len(lines) <= max(limit, 1) \
                and size * kept["leading"] / 100 * len(lines) + pad * 2 <= safe.height():
            break
        widest = max(wides, default=0)
        size *= min(.92, room * .98 / widest) if widest > room else .92
    return [(range(a, b), span(a, b)) for a, b in lines], wides, size, space, face, metrics


def balance(count, span, room):
    """Разбить слова на как можно меньше строк, и чтобы строки были ровными."""
    if count == 0:
        return []
    for parts in range(1, count + 1):
        best = None

        def walk(at, left, made, widest):
            nonlocal best
            if best and widest >= best[0]:
                return
            if left == 1:
                wide = span(at, count)
                if wide <= room or count - at == 1:
                    total = max(widest, wide)
                    if best is None or total < best[0]:
                        best = total, [*made, (at, count)]
                return
            for cut in range(at + 1, count - left + 2):
                wide = span(at, cut)
                if wide > room and cut - at > 1:
                    break
                walk(cut, left - 1, [*made, (at, cut)], max(widest, wide))
        walk(0, parts, [], 0.0)
        if best:
            return best[1]
    return [(n, n + 1) for n in range(count)]


def block(box, words, kept):
    """Прямоугольник, который займёт строка, и всё для рисования. Он всегда внутри безопасных полей."""
    lines, wides, size, space, face, metrics = layout(box, words, kept)
    safe = margins(box, kept)
    pad = size * (.5 if kept["plate"] != "none" or kept["effect"] == "plate" else .24)
    step = size * kept["leading"] / 100
    wide, high = max((w for _, w in lines), default=0), step * len(lines)
    middle = box.center().y() + kept["y"] * box.height()
    middle = min(max(middle, safe.top() + pad + high / 2), max(safe.top() + pad + high / 2, safe.bottom() - pad - high / 2))
    left = box.center().x() + kept["x"] * box.width() - wide / 2
    left = min(max(left, safe.left() + pad), max(safe.left() + pad, safe.right() - pad - wide))
    return QRectF(left, middle - high / 2, wide, high), (lines, wides, size, space, face, metrics, step)


def _colour(value, alpha=1.0):
    colour = QColor(value)
    colour.setAlphaF(max(0.0, min(1.0, colour.alphaF() * alpha)))
    return colour


def _ease(k):
    k = max(0.0, min(1.0, k))
    return 1 - (1 - k) ** 3


def _back(k):
    k = max(0.0, min(1.0, k)) - 1
    return 1 + k * k * (2.7 * k + 1.7)


def places(area, data, words, kept):
    """Где какое слово: [(номер, x, середина строки, ширина, путь букв)]."""
    lines, wides, size, space, face, metrics, step = data
    out = []
    for number, (indexes, whole) in enumerate(lines):
        x = area.left() + {"left": 0.0, "right": area.width() - whole}.get(kept["align"], (area.width() - whole) / 2)
        y = area.top() + step * (number + .5)
        for n in indexes:
            path = QPainterPath()
            path.setFillRule(Qt.WindingFill)                      # контуры букв шрифта налезают друг на друга: без дырок
            path.addText(x, y + (metrics.ascent() - metrics.descent()) / 2, face, words[n])
            out.append((n, x, y, wides[n], path))
            x += wides[n] + space
    return out


def _shadow(p, shapes, size, kept, extent):
    """Тень или свечение: силуэт букв, размытый уменьшением и растяжением."""
    if not kept["shadow"]:
        return
    blur = kept["shadow_blur"] / 100
    dist = size * kept["shadow_dist"] / 100
    pad = size * (.4 + blur)
    area = extent.adjusted(-pad, -pad, pad, pad + dist)
    small = max(1.0, 1 + blur * size * .22)
    image = QImage(max(1, round(area.width() / small)), max(1, round(area.height() / small)), QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    q = QPainter(image)
    q.setRenderHint(QPainter.Antialiasing)
    q.scale(image.width() / area.width(), image.height() / area.height())
    q.translate(-area.topLeft())
    colour = QColor(kept["shadow_color"])
    thick = size * (kept["outline"] / 100 + blur * .18)
    for path, _ in shapes:
        if thick:
            q.strokePath(path, QPen(colour, thick, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        q.fillPath(path, colour)
    q.end()
    if small > 1.4:
        half = image.scaled(max(1, image.width() // 2), max(1, image.height() // 2), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        image = half.scaled(image.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.setOpacity(p.opacity() * min(1.0, kept["shadow"] / 70))
    p.drawImage(area.translated(0, dist), image)
    if blur > .5:                                                   # свечению нужна плотность
        p.drawImage(area.translated(0, dist), image)
    p.restore()


def _words(p, box, words, now, kept, since, through):
    """Сама строка без анимации появления. since — секунд с начала слова, through — какая его часть прозвучала."""
    area, data = block(box, words, kept)
    lines, wides, size, space, face, metrics, step = data
    effect = kept["effect"]
    p.setPen(Qt.NoPen)
    radius = size * .7 * kept["round"] / 100
    if kept["plate"] == "block":
        p.setBrush(_colour(kept["plate_color"], kept["plate_alpha"] / 100))
        p.drawRoundedRect(area.adjusted(-size * .45, -size * .16, size * .45, size * .16), radius, radius)
    elif kept["plate"] == "line":
        p.setBrush(_colour(kept["plate_color"], kept["plate_alpha"] / 100))
        for number, (indexes, whole) in enumerate(lines):
            x = area.left() + {"left": 0.0, "right": area.width() - whole}.get(kept["align"], (area.width() - whole) / 2)
            p.drawRoundedRect(QRectF(x - size * .35, area.top() + step * number + step * .04, whole + size * .7, step * .92), radius, radius)
    shapes = []
    for n, x, y, wide, path in places(area, data, words, kept):
        if effect == "appear" and n > now:
            continue
        if effect == "grow" and n == now:                           # слово подпрыгивает, когда звучит
            k = 1 + .14 * _back(since / .14)
            middle = QPointF(x + wide / 2, y)
            path = QTransform().translate(middle.x(), middle.y()).scale(k, k).translate(-middle.x(), -middle.y()).map(path)
        elif effect == "appear" and n == now:
            path = path.translated(0, size * .18 * (1 - _ease(since / .12)))
        shapes.append((path, (n, x, y, wide)))
    _shadow(p, shapes, size, kept, area)
    for path, (n, x, y, wide) in shapes:
        on = n == now and effect != "none"
        if on and effect == "plate":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(kept["hot"]))
            p.drawRoundedRect(QRectF(x - size * .18, y - size * .68, wide + size * .36, size * 1.36), radius * .85, radius * .85)
        if kept["outline"] and not (on and effect == "plate"):
            p.strokePath(path, QPen(QColor(kept["outline_color"]), size * kept["outline"] / 100, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        colour = _colour(kept["color"], 1 - (kept["dim"] / 100 if n != now and effect not in ("none", "appear") else 0))
        if on and effect in ("color", "grow", "appear"):
            colour = QColor(kept["hot"])
        elif effect == "karaoke" and n < now:
            colour = QColor(kept["hot"])
        p.fillPath(path, colour)
        if on and effect == "karaoke":
            p.save()
            p.setClipRect(QRectF(x - size, y - size * 2, size + wide * max(0.0, min(1.0, through)), size * 4))
            p.fillPath(path, QColor(kept["hot"]))
            p.restore()
        if on and effect == "underline":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(kept["hot"]))
            grown = wide * _ease(since / .14)
            p.drawRoundedRect(QRectF(x + (wide - grown) / 2, y + size * .52, grown, size * .11), size * .05, size * .05)


def motion(kept, came, left):
    """Анимация строки: (прозрачность, сдвиг x и y в кеглях, масштаб). came — секунд с появления, left — до исчезновения."""
    long = kept["time"] / 1000
    alpha, dx, dy, k = 1.0, 0.0, 0.0, 1.0
    if kept["in"] != "none" and came < long:
        t = came / long
        alpha = _ease(t * 1.4)
        if kept["in"] == "pop":
            k = .72 + .28 * _back(t)
        elif kept["in"] == "rise":
            dy = (1 - _ease(t)) * .9
        elif kept["in"] == "drop":
            dy = -(1 - _ease(t)) * .9
        elif kept["in"] == "slide":
            dx = -(1 - _ease(t)) * 1.6
        elif kept["in"] == "zoom":
            k = 1.35 - .35 * _ease(t)
    if kept["out"] != "none" and left < long:
        t = 1 - max(0.0, left) / long
        alpha *= 1 - t * t
        if kept["out"] == "sink":
            dy += t * t * .9
        elif kept["out"] == "rise":
            dy -= t * t * .9
        elif kept["out"] == "shrink":
            k *= 1 - .35 * t * t
    return alpha, dx, dy, k


def draw(p, box, words, now, kept, came=9.0, left=9.0, since=9.0, through=1.0):
    """Нарисовать строку на кадре box. came, left, since, through — где мы внутри анимаций."""
    kept = {**USUAL, **kept}
    if not words:
        return
    alpha, dx, dy, k = motion(kept, came, left)
    if alpha <= .003:
        return
    p.save()
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    if alpha >= .999 and k == 1 and not dx and not dy:
        _words(p, box, words, now, kept, since, through)
    else:                                                           # целиком на отдельный слой: прозрачность без швов
        area, data = block(box, words, kept)
        size, middle = data[2], area.center()
        crop = QRectF(area.adjusted(-size * 2.6, -size * 2.2, size * 2.6, size * 2.2).toAlignedRect())
        layer = QImage(max(1, round(crop.width())), max(1, round(crop.height())), QImage.Format_ARGB32_Premultiplied)
        layer.fill(0)
        q = QPainter(layer)
        q.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        q.translate(-crop.topLeft())
        _words(q, box, words, now, kept, since, through)
        q.end()
        p.setOpacity(alpha)
        p.translate(middle.x() + dx * size, middle.y() + dy * size)
        p.scale(k, k)
        p.translate(-middle)
        p.drawImage(crop.topLeft(), layer)
    p.restore()


def avoid(project, t, kept):
    """Что делать с субтитрами, пока на экране титр: None — прятать, иначе настройки для рисования."""
    if kept["titles"] == "off" or not any(c.kind == "text" and c.start <= t < c.end for c in project.clips):
        return kept
    return None if kept["titles"] == "hide" else {**kept, "y": -.45}


def frame(row, t, kept):
    """Как рисовать строку в миг t: (номер слова, came, left, since, through)."""
    start, end, _, begins, ends = row
    k = max((n for n, a in enumerate(begins) if a <= t + 1e-6), default=0)
    until = begins[k + 1] if k + 1 < len(begins) else min(end, max(ends[k], begins[k] + .1))
    return k, t - start, end - t, t - begins[k], (t - begins[k]) / max(.05, min(until, ends[k]) - begins[k])


def paint(p, box, project, t):
    """Субтитр в момент t, если он есть."""
    kept = state(project)
    if not kept["on"]:
        return
    row = next((r for r in rows(project, kept) if r[0] <= t < r[1]), None)
    kept = row and avoid(project, t, kept)
    if kept:
        k, came, left, since, through = frame(row, t, kept)
        draw(p, box, row[2], k, kept, came, left, since, through)


def _moving(kept, came, left, since, through):
    """Меняется ли картинка прямо сейчас. Ключ кадра: одинаковые ключи — одна картинка."""
    long = kept["time"] / 1000
    key = []
    key.append(round(came, 3) if kept["in"] != "none" and came < long else None)
    key.append(round(left, 3) if kept["out"] != "none" and left < long else None)
    key.append(round(since, 3) if kept["effect"] in ("grow", "appear", "underline") and since < .16 else None)
    key.append(round(max(0.0, min(1.0, through)) * 30) if kept["effect"] == "karaoke" else None)
    return tuple(key)


def band(size, made_rows, kept):
    """Часть кадра, в которой вообще бывают субтитры: только её и сохраняем."""
    wide, high = size
    box = QRectF(0, 0, wide, high)
    looks = [kept, {**kept, "y": -.45}] if kept["titles"] == "top" else [kept]
    union = QRectF()
    for look in looks:
        for words in {tuple(r[2]) for r in made_rows}:
            area, data = block(box, list(words), look)
            size_ = data[2]
            union = union.united(area.adjusted(-size_ * 2.6, -size_ * 2.2, size_ * 2.6, size_ * 2.2))
    union = union.intersected(box).toAlignedRect()
    left, top = union.left() // 2 * 2, union.top() // 2 * 2
    return left, top, min(wide - left, (union.right() - left + 3) // 2 * 2), min(high - top, (union.bottom() - top + 3) // 2 * 2)


def sheet(project, folder):
    """Для готового ролика: (список картинок для FFmpeg, x, y их полосы в кадре). None — субтитров нет."""
    kept, lines_ = state(project), None
    made_rows = rows(project, kept) if kept["on"] else []
    if not made_rows:
        return None
    wide, high = project.size
    fps = max(1, project.fps)
    left_, top, across, down = band((wide, high), made_rows, kept)
    empty = QImage(across, down, QImage.Format_ARGB32_Premultiplied)
    empty.fill(0)
    empty.save(os.path.join(folder, "cap-none.png"))
    spans, made, total = [], {}, project.duration()                  # [(картинка, длительность)]
    now = 0.0

    def put(name, long):
        if spans and spans[-1][0] == name:
            spans[-1][1] += long
        else:
            spans.append([name, long])
    for row in made_rows:
        start, end = max(row[0], now), min(row[1], total)
        if end <= start:
            continue
        if start - now > .001:
            put("cap-none.png", start - now)
        t = start
        while t < end - 1e-6:
            step = min(1 / fps, end - t)
            look = avoid(project, t, kept)
            if look is None:
                put("cap-none.png", step)
            else:
                k, came, left, since, through = frame(row, t, look)
                key = (tuple(row[2]), k, look["y"], _moving(look, came, left, since, through))
                if key not in made:
                    image = empty.copy()
                    p = QPainter(image)
                    draw(p, QRectF(-left_, -top, wide, high), row[2], k, look, came, left, since, through)
                    p.end()
                    made[key] = f"cap{len(made):06d}.png"
                    image.save(os.path.join(folder, made[key]), "PNG", 80)
                put(made[key], step)
            t += step
        now = end
    put("cap-none.png", max(.1, total - now + .5))
    lines_ = ["ffconcat version 1.0"]
    for name, long in spans:
        lines_ += [f"file '{name}'", f"duration {long:.6f}"]
    lines_.append("file 'cap-none.png'")
    path = os.path.join(folder, "captions.txt")
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines_) + "\n")
    return path, left_, top


def clock(t, comma=","):
    ms = round(t * 1000)
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{comma}{ms % 1000:03d}"


def srt(project):
    """Субтитры отдельным файлом: строки подлиннее, как их ждут YouTube и плееры."""
    rows = []
    for word in project.words():
        last = rows[-1] if rows else None
        if last and word[1] - last[2] < .8 and len(last[0]) + len(word[0]) < 42 and last[0][-1:] not in ".!?…":
            last[0] += " " + word[0]
            last[2] = word[2]
        else:
            rows.append([word[0], word[1], word[2]])
    return "\n".join(f"{n}\n{clock(a)} --> {clock(max(b, a + .4))}\n{text}\n" for n, (text, a, b) in enumerate(rows, 1))
