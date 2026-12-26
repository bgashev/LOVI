"""«Покажу, как»: четыре живые сценки о том, как сделать свой виджет. Рисуются на месте будущего виджета."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen

from ..hotkey import art
from ..hotkey.panel import LEFT
from ..studio import text
from ..widgets import T

LONG = 3.4                       # секунд на сценку
SCENES = (("text", "Опиши своими словами", "Что показывать и что нажимать. Чем живее опишешь, тем интереснее выйдет"),
          ("paste", "Вставь задание в чат с ИИ", "Оно уже скопировано: щёлкни в поле чата, нажми Ctrl+V и отправь"),
          ("copy", "Скопируй ответ целиком", "В углу кода есть кнопка «Копировать». Нажми её и вернись сюда"),
          ("grid", "Виджет уже на столе", "Ответ подхвачу сам, примерю и покажу. Останется нажать одну кнопку"))
W, H = 440, 250


def soft(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def part(t, a, b):
    return soft((t - a) / (b - a))


def pointer(p, x, y, press=0.0):
    """Стрелка мыши; press — нажатие с кругом."""
    if press > 0:
        ring = QColor(T["ac"])
        ring.setAlphaF(max(0.0, .7 * (1 - press)))
        p.setPen(QPen(ring, 2.4))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(x, y), 6 + 20 * press, 6 + 20 * press)
    path = QPainterPath(QPointF(x, y))
    for a, b in ((0, 19), (4.6, 14.9), (7.600, 21.2), (10.800, 19.8), (7.900, 13.6), (13.9, 13.3)):
        path.lineTo(x + a, y + b)
    path.closeSubpath()
    p.setPen(QPen(QColor(18, 16, 20, 210), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(QColor("#FFFFFF"))
    p.drawPath(path)


def cap(p, x, y, words, down=0.0):
    """Клавиша."""
    wide = 24 + 8 * (len(words) - 1)
    box = QRectF(x, y + 3 * down, wide, 26)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 90))
    p.drawRoundedRect(QRectF(x, y + 4, wide, 26), 7, 7)
    p.setBrush(QColor("#FFFFFF"))
    p.drawRoundedRect(box, 7, 7)
    text(p, box, words, 12, "#26211C", 800)
    return wide


def board(p, box, title=""):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 50))
    p.drawRoundedRect(box.adjusted(-3, 2, 3, 9), 21, 21)
    p.setBrush(QColor("#1D1A20"))
    p.drawRoundedRect(box, 18, 18)
    if title:
        p.setBrush(QColor(255, 255, 255, 60))
        for n in range(3):
            p.drawEllipse(QPointF(box.left() + 18 + n * 12, box.top() + 17), 3.4, 3.4)
        text(p, QRectF(box.left(), box.top() + 6, box.width(), 22), title, 11.5, QColor(255, 255, 255, 130), 700)


def draw(p, box, scene, t):
    """scene 0…3, t — доля сценки 0…1."""
    k = min(1.25, (box.width() - 40) / W, (box.height() - 30) / H)
    p.save()
    p.translate(box.center().x() - W * k / 2, box.center().y() - H * k / 2)
    p.scale(k, k)
    near = part(t, 0, .10) * (1 - part(t, .93, 1))
    p.setOpacity(p.opacity() * near)
    p.translate(0, 14 * (1 - part(t, 0, .12)))
    (describe, hand, answer, stand)[scene](p, t)
    p.restore()


def describe(p, t):
    board(p, QRectF(30, 40, 380, 168))
    field = QRectF(50, 62, 340, 56)
    p.setBrush(QColor(255, 255, 255, 22))
    p.setPen(QPen(QColor(T["ac"]), 1.8))
    p.drawRoundedRect(field, 14, 14)
    words = "сколько дней до моря, с волной"
    seen = words[:round(len(words) * min(1.0, max(0.0, (t - .12) / .46)))]
    text(p, field.adjusted(16, 0, -10, 0), seen, 15, "#FFFFFF", 600, align=LEFT)
    if t < .62 and int(t * 22) % 2 == 0:
        from PySide6.QtGui import QFontMetricsF

        from ..studio import face
        x = field.left() + 17 + QFontMetricsF(face(15, 600)).horizontalAdvance(seen)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.drawLine(QPointF(x, field.center().y() - 10), QPointF(x, field.center().y() + 10))
    push = part(t, .76, .80) * (1 - part(t, .84, .90))
    key = QRectF(50, 134, 340, 48).adjusted(5 * push, 2 * push, -5 * push, -2 * push)
    tone = QColor(T["ac"])
    tone.setAlphaF(.35 + .65 * part(t, .5, .64))
    p.setPen(Qt.NoPen)
    p.setBrush(tone)
    p.drawRoundedRect(key, 24, 24)
    art.sign(p, "ai", QRectF(key.center().x() - 86, key.center().y() - 9, 18, 18), T["on"])
    text(p, key.adjusted(26, 0, 0, 0), "Создать через ИИ", 14, T["on"], 700)
    go = part(t, .58, .76)
    pointer(p, 330 - 60 * go, 236 - 74 * go, (t - .79) / .12 if .79 < t < .91 else 0)


def chat(p):
    box = QRectF(40, 4, 360, 242)
    board(p, box, "Любой чат с ИИ")
    return box


def bubble(p, box, alpha, rows=3):
    tone = QColor(T["ac"])
    tone.setAlphaF(alpha)
    p.setPen(Qt.NoPen)
    p.setBrush(tone)
    p.drawRoundedRect(box, 14, 14)
    p.setBrush(QColor(255, 255, 255, round(190 * alpha)))
    for n in range(rows):
        p.drawRoundedRect(QRectF(box.left() + 14, box.top() + 13 + n * 12, (box.width() - 28) * (.96, .78, .52)[n % 3], 5), 2.5, 2.5)


def hand(p, t):
    chat(p)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 22))
    p.drawRoundedRect(QRectF(58, 194, 324, 38), 19, 19)
    down, fly = part(t, .24, .30) * (1 - part(t, .36, .42)), part(t, .56, .74)
    if t > .30:                                              # задание падает в поле, потом улетает наверх сообщением
        drop = part(t, .30, .40)
        y = 196 - 26 * (1 - drop) - fly * 146
        bubble(p, QRectF(72 + 116 * fly, y, 190, 34 + 14 * fly), drop, 2)
    else:
        text(p, QRectF(78, 194, 260, 38), "Спроси что-нибудь", 13, QColor(255, 255, 255, 110), 600, align=LEFT)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["ac"]) if t > .4 else QColor(255, 255, 255, 60))
    p.drawEllipse(QPointF(361, 213), 14, 14)
    art.sign(p, "up", QRectF(353, 205, 16, 16), T["on"] if t > .4 else "#FFFFFF", 2.4)
    keys = part(t, .12, .2) * (1 - part(t, .46, .54))
    if keys > 0:
        p.save()
        p.setOpacity(p.opacity() * keys)
        wide = cap(p, 178, 146, "Ctrl", down)
        text(p, QRectF(178 + wide, 146, 18, 26), "+", 14, "#FFFFFF", 800)
        cap(p, 178 + wide + 18, 146, "V", down)
        p.restore()
    if t > .42:
        go = part(t, .42, .54)
        pointer(p, 300 + 60 * go, 150 + 62 * go, (t - .55) / .12 if .55 < t < .67 else 0)


def answer(p, t):
    chat(p)
    bubble(p, QRectF(196, 38, 186, 34), 1, 2)
    box = QRectF(58, 84, 288, 148)
    p.setPen(QPen(QColor(255, 255, 255, 34), 1.2))
    p.setBrush(QColor("#121015"))
    p.drawRoundedRect(box, 14, 14)
    text(p, QRectF(box.left() + 14, box.top() + 4, 100, 24), "html", 11.5, QColor(255, 255, 255, 120), 700, align=LEFT)
    rows = ((0, 90, "#7FB4FF"), (12, 150, "#C9A2FF"), (24, 118, "#8EE0B0"), (24, 176, "#FFC58A"), (12, 86, "#C9A2FF"), (12, 140, "#8EE0B0"), (0, 64, "#7FB4FF"))
    p.setPen(Qt.NoPen)
    for n, (x, wide, tone) in enumerate(rows):
        come = part(t, .06 + n * .055, .14 + n * .055)
        p.setBrush(QColor(tone))
        p.drawRoundedRect(QRectF(box.left() + 16 + x, box.top() + 36 + n * 15, wide * come, 6), 3, 3)
    done = part(t, .74, .80)
    key = QRectF(box.right() - 116, box.top() + 7, 106, 26)
    glow = QColor(T["ac"])
    glow.setAlphaF(.25 + .75 * max(done, .5 + .5 * math.sin(t * 26) if .46 < t < .72 else 0))
    p.setBrush(glow)
    p.drawRoundedRect(key, 13, 13)
    art.sign(p, "ok" if done > .5 else "copy", QRectF(key.left() + 9, key.top() + 6, 14, 14), "#FFFFFF", 2.2)
    text(p, key.adjusted(22, 0, 0, 0), "Готово" if done > .5 else "Копировать", 11, "#FFFFFF", 700)
    go = part(t, .48, .70)
    pointer(p, 380 - 84 * go, 236 - 128 * go, (t - .73) / .12 if .73 < t < .85 else 0)


def stand(p, t):
    grow = part(t, .04, .30)
    pop = 1 + .06 * math.sin(min(1.0, max(0.0, (t - .24) / .2)) * math.pi)
    w, h = (330 * (.3 + .7 * grow)) * pop, (160 * (.3 + .7 * grow)) * pop
    box = QRectF(W / 2 - w / 2, H / 2 - h / 2, w, h)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 46))
    p.drawRoundedRect(box.adjusted(-3, 3, 3, 10), 30, 30)
    p.setBrush(QColor("#1D1A20"))
    p.drawRoundedRect(box, 26, 26)
    path = QPainterPath()
    path.addRoundedRect(box, 26, 26)
    p.save()
    p.setClipPath(path, Qt.IntersectClip)
    for n, alpha in enumerate((.35, .55, .95)):               # волна, как просили в первой сценке
        wave = QPainterPath(QPointF(box.left(), box.bottom()))
        for i in range(41):
            x = box.left() + box.width() * i / 40
            wave.lineTo(x, box.bottom() - box.height() * (.34 - n * .07) - math.sin(i / 40 * 7 + t * (9 + n * 2) + n * 1.7) * 7 * grow)
        wave.lineTo(box.right(), box.bottom())
        tone = QColor(T["ac"])
        tone.setAlphaF(alpha * .8)
        p.fillPath(wave, tone)
    p.restore()
    if grow > .6:
        p.save()
        p.setOpacity(p.opacity() * part(t, .22, .36))
        text(p, QRectF(box.left() + 24, box.top() + 18, 160, 20), "до моря", 13, QColor(255, 255, 255, 170), 700, align=LEFT)
        text(p, QRectF(box.left() + 24, box.top() + 36, 220, 56), f"{12 + round(30 * (1 - part(t, .24, .5)))} дней", 38, "#FFFFFF", 800, True, LEFT)
        p.restore()
    ok = part(t, .5, .58)
    if ok:
        c, r = QPointF(box.right() - 34, box.top() + 34), 15 * ok * (1 + .18 * math.sin(part(t, .5, .7) * math.pi))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(c, r, r)
        art.sign(p, "ok", QRectF(c.x() - 9 * ok, c.y() - 9 * ok, 18 * ok, 18 * ok), T["on"], 2.6)
