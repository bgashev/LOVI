"""Лица для стикеров: глаза и рот под эмоцию. Рисует тем же холстом, что и питомец."""
from math import sin

PINK, DARK_MOUTH, TONGUE = "#FF9FB0", "#5A1830", "#FF7F98"


def _arc(x, a, b, r, from_, to, ink, wide=2.4):
    x.begin()
    x.arc(a, b, r, from_, to)
    x.wide, x.cap, x.ink = wide, "round", ink
    x.stroke()


def _ball(x, a, b, rx, ry, paint):
    x.begin()
    x.oval(a, b, rx, ry, 0, 0, 7)
    x.paint = paint
    x.fill()


def eyes(x, mood, cx, ey, dx, ink, t, love="#F2386B", pupil=None):
    """pupil — цвет зрачка, если глаз цветной (у кота жёлтый): без него взгляд пустой."""
    if not dx:                                              # Глазик: один большой глаз
        x.save()
        x.shift(cx, ey)
        x.scale(1.7, 1.7)
        x.shift(-cx, -ey)
    for s in (-1, 1) if dx else (1,):
        a = cx + s * dx
        if mood == "kiss" and not dx:
            s = 1
        if mood in ("joy", "laugh"):
            _arc(x, a, ey + 1.8, 3.8, 3.4, 6.0, ink, 2.6)
        elif mood == "love":
            x.heart(a, ey - .3, 5 + max(0, sin(t * 7)) * 1.1, love)
        elif mood == "kiss" and s > 0:
            _arc(x, a, ey + 1.6, 3.5, 3.4, 6.0, ink, 2.5)
        elif mood == "cry":
            x.lines(((a - 3.6, ey - 1), (a, ey + 1), (a + 3.6, ey - 1)), 2.4, ink)
            x.lines(((a - s * 4, ey - 5), (a + s * 3, ey - 8.5)), 1.8, ink)        # брови домиком
        elif mood == "angry":
            _ball(x, a, ey + 1, 3.2, 3.6, ink)
            if pupil:
                _ball(x, a, ey + 1.2, 1.7, 2.9, pupil)
            x.dot(a + 1, ey - .2, 1, "#fff")
            x.lines(((a - s * 4.5, ey - 7), (a + s * 4, ey - 3)), 2.8, ink)
        elif mood == "shock":
            _ball(x, a, ey, 5, 6, "#fff")
            x.dot(a, ey + .3, 2.2 if pupil else 1.9, pupil or ink)
        elif mood == "shy":
            _ball(x, a, ey + .5, 3.6, 4.8, ink)
            if pupil:
                _ball(x, a, ey + .8, 2.7, 4, pupil)
            x.dot(a + 1.2, ey - 1.6, 1.8, "#fff")
            x.dot(a - 1.3, ey + 2.4, 1, "#fff")
        elif mood == "think":
            _ball(x, a, ey, 3.8, 5, ink)
            if pupil:
                _ball(x, a + .8, ey - .8, 2.3, 3.6, pupil)
            x.dot(a + 1.4, ey - 2.4, 1.7, "#fff")
            if s > 0:
                x.lines(((a - 4, ey - 9.5), (a + 4, ey - 10.5)), 2, ink)
        elif mood == "party":
            x.lines(((a - s * 3, ey - 3.2), (a + s * 2, ey), (a - s * 3, ey + 3.2)), 2.4, ink)
        elif mood != "cool":
            _ball(x, a, ey, 4, 5.6, ink)
            if pupil:
                _ball(x, a, ey + .3, 2.8, 4.5, pupil)
            x.dot(a + 1.2, ey - 2, 1.5, "#fff")
    if mood == "cool":
        for s in (-1, 1) if dx else (1,):
            x.slab(cx + s * dx - 5.8, ey - 4.2, 11.6, 8.6, 3.6, "#161313")
            x.lines(((cx + s * dx - 3.4, ey - 2), (cx + s * dx - .6, ey - 2.6)), 1.3, "#ffffff")
        if dx:
            x.lines(((cx - dx + 5, ey - 2.4), (cx + dx - 5, ey - 2.4)), 1.8, "#161313")
    if not dx:
        x.restore()


def mouth(x, mood, k, m, t, line="#FFF1E2"):
    """k, m — середина рта; line — цвет тонких линий (на тёмном светлый, на светлом тёмный)."""
    if mood in ("joy", "laugh", "party"):
        deep = 5.2 + (sin(t * 16) * 1.2 if mood == "laugh" else 0)
        x.begin()
        x.move(k - 5, m)
        x.quad(k, m + deep * 2, k + 5, m)
        x.close()
        x.paint = DARK_MOUTH
        x.fill()
        _ball(x, k, m + deep * .62, 2.6, deep * .28, TONGUE)
    elif mood == "kiss":
        _ball(x, k, m + 2, 2, 2.5, PINK)
    elif mood == "cry":
        x.begin()
        x.move(k - 4.5, m + 5)
        x.quad(k, m - 3.5 + sin(t * 18) * .8, k + 4.5, m + 5)
        x.close()
        x.paint = DARK_MOUTH
        x.fill()
    elif mood == "angry":
        x.slab(k - 4.5, m, 9, 4.6, 1.6, "#fff")
        x.lines(((k - 4.5, m + 2.3), (k + 4.5, m + 2.3)), .8, "#8a2a3a")
        x.lines(((k, m), (k, m + 4.6)), .8, "#8a2a3a")
    elif mood == "shock":
        _ball(x, k, m + 3.4, 3, 4.2, DARK_MOUTH)
    elif mood == "shy":
        x.lines(((k - 4, m + 2.4), (k - 2, m + 1), (k, m + 2.6), (k + 2, m + 1), (k + 4, m + 2.4)), 1.4, line)
    elif mood == "think":
        x.lines(((k - 1, m + 3), (k + 4.5, m + 1)), 1.6, line)
    else:                                                   # cool: ухмылка
        _arc(x, k + 1, m - 1, 3.6, .25, 2.2, line, 1.7)
