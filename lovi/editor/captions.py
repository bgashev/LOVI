"""Субтитры по словам: текущее слово выделено. Одна и та же кисть рисует их в окне и в готовом ролике."""
import os

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPainterPath, QPen

from ..typeface import DISPLAY, TEXT

GROUP, HANG = 3, .6          # слов в строке; сколько секунд висит последнее
# ключ, название, шрифт, размер от высоты, цвета: обычное слово, текущее, обводка, плашка под текущим
STYLES = (("pop", "Контур", DISPLAY, .052, "#FFFFFF", "#FF6B4A", "#000000", ""), ("chip", "Плашка", DISPLAY, .048, "#FFFFFF", "#FFFFFF", "", "#FF5C39"),
          ("gold", "Золото", DISPLAY, .054, "#FFFFFF", "#FFD43B", "#000000", ""), ("calm", "Спокойный", TEXT, .040, "#FFFFFFB0", "#FFFFFF", "", ""), ("box", "Подложка", TEXT, .040, "#FFFFFF", "#FFD43B", "", ""))
USUAL = {"on": False, "style": "pop", "y": .30, "beat": True}


def state(project):
    kept = {**USUAL, **{k: v for k, v in project.captions.items() if k in USUAL}}
    if kept["style"] not in [s[0] for s in STYLES]:
        kept["style"] = "pop"
    try:
        kept["y"] = max(-.45, min(.45, float(kept["y"])))
    except (TypeError, ValueError):
        kept["y"] = .30
    return kept


def groups(words):
    """Строки субтитров: до трёх слов, конец фразы и долгая пауза рвут строку."""
    out = []
    for word in words:
        last = out[-1] if out else None
        if last and len(last) < GROUP and word[1] - last[-1][2] < .7 and last[-1][0][-1:] not in ".!?…" and sum(len(w[0]) for w in last) + len(word[0]) < 24:
            last.append(word)
        else:
            out.append([word])
    return out


def moments(project):
    """Что на экране и когда: [(начало, конец, слова строки, номер текущего)]."""
    out, rows = [], groups(project.words())
    for n, row in enumerate(rows):
        limit = rows[n + 1][0][1] if n + 1 < len(rows) else row[-1][2] + HANG
        for k, (_, a, b) in enumerate(row):
            end = row[k + 1][1] if k + 1 < len(row) else min(limit, b + HANG)
            if end - a > .01:
                out.append((a, end, [w[0] for w in row], k))
    return out


def draw(p, box, words, now, kept):
    """Нарисовать строку на кадре box."""
    _, _, family, share, plain, hot, line, chip = next(s for s in STYLES if s[0] == kept["style"])
    size = share * min(box.height(), box.width() * 1.6)
    face = QFont(family)
    face.setWeight(QFont.ExtraBold if family == DISPLAY else QFont.Bold)
    for _ in range(6):                                             # длинные слова ужимаем, а не режем
        face.setPixelSize(max(6, round(size)))
        metrics = QFontMetricsF(face)
        wides = [metrics.horizontalAdvance(w) for w in words]
        space = size * .3
        whole = sum(wides) + space * (len(words) - 1)
        if whole <= box.width() * .88:
            break
        size *= box.width() * .86 / whole
    y = box.center().y() + kept["y"] * box.height()
    x = box.center().x() - whole / 2
    p.save()
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.setPen(Qt.NoPen)
    if kept["style"] == "box":
        p.setBrush(QColor(0, 0, 0, 170))
        p.drawRoundedRect(QRectF(x - size * .5, y - size * .85, whole + size, size * 1.7), size * .35, size * .35)
    for n, (word, wide) in enumerate(zip(words, wides)):
        on = n == now
        if on and chip:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(chip))
            p.drawRoundedRect(QRectF(x - size * .18, y - size * .72, wide + size * .36, size * 1.44), size * .3, size * .3)
        path = QPainterPath()
        path.addText(x, y + (metrics.ascent() - metrics.descent()) / 2, face, word)
        if line:
            p.setPen(QPen(QColor(line), size * .16, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        elif not chip and kept["style"] != "box":
            p.fillPath(path.translated(0, size * .05), QColor(0, 0, 0, 120))
        colour = hot if on else plain
        p.fillPath(path, QColor("#" + colour[7:] + colour[1:7]) if len(colour) == 9 else QColor(colour))
        x += wide + space
    p.restore()


def paint(p, box, project, t):
    """Субтитр в момент t, если он есть."""
    kept = state(project)
    if not kept["on"]:
        return
    found = next((m for m in moments(project) if m[0] <= t < m[1]), None)
    if found:
        draw(p, box, found[2], found[3], kept)


def sheet(project, folder):
    """Для готового ролика: по картинке на каждый миг и список для FFmpeg. None — субтитров нет."""
    kept, rows = state(project), moments(project)
    if not kept["on"] or not rows:
        return None
    wide, high = project.size
    blank = os.path.join(folder, "cap-none.png")
    empty = QImage(wide, high, QImage.Format_ARGB32_Premultiplied)
    empty.fill(0)
    empty.save(blank)
    lines, now, made, total = ["ffconcat version 1.0"], 0.0, {}, project.duration()
    for a, b, words, k in rows:
        if a >= total:
            break
        a, b = max(a, now), min(b, total)
        if b <= a:
            continue
        if a - now > .001:
            lines += [f"file '{os.path.basename(blank)}'", f"duration {a - now:.6f}"]
        key = tuple(words), k
        if key not in made:
            image = empty.copy()
            p = QPainter(image)
            draw(p, QRectF(0, 0, wide, high), words, k, kept)
            p.end()
            made[key] = f"cap{len(made):05d}.png"
            image.save(os.path.join(folder, made[key]))
        lines += [f"file '{made[key]}'", f"duration {b - a:.6f}"]
        now = b
    lines += [f"file '{os.path.basename(blank)}'", f"duration {max(.1, total - now + .5):.6f}", f"file '{os.path.basename(blank)}'"]
    path = os.path.join(folder, "captions.txt")
    with open(path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")
    return path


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
