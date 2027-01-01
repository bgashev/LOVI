"""Рисунок первых десяти персонажей: тело, лицо, семь общих занятий и по пять личных. Остальные описаны деталями, см. kin.py.

Перенесён из утверждённого предпросмотра один в один. Опора в точке (x, y) под ногами, рост около 45 единиц.
Личное занятие узнаётся по номеру act: первые два — номер × 2 + n, следующие три — 100 + номер × 3 + n."""
from math import cos, floor, sin, sqrt
from types import SimpleNamespace as Hero

from . import faces, moods

AC = "#FF6B4A"
HEROES = [
    Hero(key="ball", name="Комок", note="Главный оптимист", c="#FF6B4A", d="#B23A20", e=(-1, -20, 6.5, 1), eye="", g="step", lid=0,
         acts=("Катается", "Надувается", "Дует жвачку", "Жонглирует", "Дразнится")),
    Hero(key="cat", name="Кот", note="Мурчит без повода", c="#2E2A2D", d="#2E2A2D", e=(1, -23, 7.6, 1.3), eye="#FFD25E", g="step", lid=0,
         acts=("Умывается", "Ловит лазер", "Точит когти", "Потягивается", "Гоняет клубок")),
    Hero(key="ghost", name="Призрак", note="Пугает сам себя", c="#FFFFFF", d="#fff", e=(0, -25, 5.5, 1.15), eye="", g="glide", lid=0,
         acts=("Говорит «Бу!»", "Невидимка", "Летает восьмёркой", "Гремит цепью", "Бродит с фонарём")),
    Hero(key="heart", name="Сердечко", note="Любит всех подряд", c="#F2386B", d="#A81E48", e=(0, -20, 6.5, 1), eye="", g="hop", lid=0,
         acts=("Раздаёт любовь", "Влюбилось", "Шлёт письма", "Разбилось и склеилось", "Поймало стрелу")),
    Hero(key="cube", name="Кубик", note="Всё по регламенту", c="#8E7BEF", d="#5b49b8", e=(0, -22, 7, 1), eye="", g="step", lid=.42,
         acts=("Кувыркается", "Строит башню", "Сверяет список", "Играет в кости", "Ставит печать")),
    Hero(key="mushroom", name="Гриб", note="Тихий, но всё видит", c="#FBEBD3", d="#DDBE95", e=(0, -11.5, 6.6, 1.2), eye="", g="waddle", lid=0,
         acts=("Сыплет спорами", "Прячется", "Светится", "Растит грибочки", "Дружит с улиткой")),
    Hero(key="cactus", name="Кактус", note="Обнимется с каждым", c="#58B368", d="#357a44", e=(0, -24, 5, .95), eye="", g="waddle", lid=0,
         acts=("Обнимается", "Пьёт дождик", "Загорает", "Мечет колючки", "Лопает шарики")),
    Hero(key="chick", name="Птенец", note="Очень торопится", c="#FFD84F", d="#F59331", e=(0, -20, 7.6, 1.25), eye="", g="hop", lid=0,
         acts=("Клюёт зёрна", "Пробует взлететь", "Вылупляется", "Поёт", "Ищет червячка")),
    Hero(key="eye", name="Глазик", note="Смотрит в душу", c="#F79AC0", d="#c4608b", e=(0, -27, 0, 1), eye="", g="step", lid=0,
         acts=("Гипнотизирует", "Подмигивает", "Читает", "Меняет линзы", "Смотрит в лупу")),
    Hero(key="cloud", name="Туча", note="Лёгкая на подъём", c="#CBD9EE", d="#CBD9EE", e=(0, -18, 8, 1.25), eye="", g="glide", lid=0,
         acts=("Мечет молнии", "Показывает радугу", "Пускает снег", "Гремит громом", "Прячет солнце")),
]
for _one in HEROES:
    _one.data = None


def clamp(v, a, b):
    return max(a, min(b, v))


def ease(v):
    return v * v * (3 - 2 * v)


def sign(v):
    return (v > 0) - (v < 0)


def pet(x, i, o, t, shade):
    """x — кисть, i — номер персонажа, o — поза, t — часы в секундах. shade(x) зовём между телом и лицом."""
    h = HEROES[i]
    if h.data:                                  # описан деталями, а не кодом: новые и свои
        from . import kin
        return kin.pet(x, h, o, t, shade)
    w = o.st == 'walk'
    ps = o.st == 'push'
    sl = o.st == 'sleep'
    air = o.st == 'air'
    hd = o.st == 'held'
    sq = o.st == 'squish'
    da = o.st == 'dance'
    bl = o.st == 'ball'
    bu = t * 1.45 % 1
    gl = h.g == 'glide'
    mv = w or ps
    S = o.sq
    X = 1
    al = 1
    rot = 0
    up = 0
    if o.st == 'poof':
        q = clamp(1 - o.t / .2, 0, 1)
        X = 1 - clamp(q, 0, 1)
        S = X
        al = S
    if o.st == 'pop':
        q = clamp(1 - o.t / .35, 0, 1)
        S = 1 + sin(q * 3.14) * .25 - (1 - q) * .9
        X = S
    if al <= .02:
        return
    nth = int(o.st[3]) if o.st.startswith('own') else -1
    act = -1 if nth < 0 else i * 2 + nth if nth < 2 else 100 + i * 3 + nth - 2
    ox = 0
    pv = 0
    leg = True
    joyF = False
    wideF = False
    cap = 0
    gzF = None
    eyA = 0
    flap = 0
    lp = lambda k: t * k % 1
    if act == 0:
        ox = sin(t * 1.7) * 30
        pv = ox / 18
        leg = False
    if act == 1:
        v = lp(.38)
        e = ease(v / .7) if v < .7 else 1 - ease((v - .7) / .3)
        X = 1 + .42 * e
        S = X
        if v > .7:
            ox = sin(t * 50) * 1.6
        wideF = v > .7
    if act == 2:
        joyF = True
    if act == 3:
        v = lp(.45)
        gzF = (2.2 * sin(t * 2.6), 1.8)
        S = 1 if v > .75 else .86
        rot = 0 if v > .75 else sin(t * 16) * .035
        up = sin((v - .75) * 4 * 3.1416) * 12 if v > .75 else 0
        wideF = True
    if act == 4:
        v = lp(.42)
        al *= max(.1, 1 - v * 4) if v < .5 else 1
        if v >= .5 and v < .85:
            e = sin((v - .5) / .35 * 3.1416)
            X = 1 + .28 * e
            S = X
            wideF = True
    if act == 5:
        eyA = 1
    if act == 6:
        joyF = True
    if act == 7:
        rot = sin(t * 2) * .08
    if act == 8:
        n = floor(t * 1.2)
        v = ease(min(1, lp(1.2) * 1.6))
        pv = (n % 4 + v) * 1.5708
        up = sin(v * 3.1416) * 7 - 5
        leg = False
    if act == 9:
        gzF = (2.4, 1.6 - 3 * lp(.3))
    if act == 10:
        joyF = True
        S *= 1 + sin(t * 9) * .05
    if act == 11:
        v = lp(.36)
        cap = 13 * ease(v / .15) if v < .15 else 13 if v < .62 else 13 - 7 * ease((v - .62) / .08) if v < .7 else 6 if v < .85 else 6 * (1 - ease((v - .85) / .15))
    if act == 12:
        joyF = True
        rot = sin(t * 2.6) * .09
    if act == 13:
        joyF = True
        S = 1 + .16 * ease(min(1, lp(.25) * 1.4))
    if act == 14:
        v = lp(1.6)
        rot = .75 * sin(v * 6.283) if v < .5 else 0
    if act == 15:
        v = lp(.4)
        up = ease(v / .75) * 17 + sin(t * 30) * 1.2 if v < .75 else 17 * (1 - ((v - .75) / .12) ** 2)
        up = max(0, up)
        flap = sin(t * 38) * 11 if v < .75 else -8
        wideF = v > .7
    if act == 16:
        rot = sin(t * 1.8) * .1
    if act == 18:
        up = 6 + sin(t * 3) * 2
    if act == 19:
        up = 4
        joyF = True
    tongue = 0
    crack = 0
    closed = False
    iris = 0
    big = 1
    noMouth = False
    if act == 100:
        noMouth = True
        gzF = (1.5, 1)
    if act == 101:
        gzF = (1.8 * cos(t * 4), -2.4)
        S *= 1 - abs(sin(t * 6)) ** 10 * .06
    if act == 102:
        tongue = 1
        rot = sin(t * 9) * .09
        joyF = lp(.5) > .5
    if act == 103:
        rot = .14
        ox = -6
        gzF = (2, -1.5)
    if act == 104:
        v = ease(sin(lp(.3) * 3.1416))
        S = 1 - .28 * v
        X = 1 + .3 * v
        closed = v > .35
        wideF = v > .6
    if act == 105:
        gzF = (2.4 * sin(t * 2), 1.8)
    if act == 106:
        ox = sin(t * 1.7) * 32
        up = 14 + sin(t * 3.4) * 11
        rot = cos(t * 1.7) * .22
        joyF = True
    if act == 107:
        rot = sin(t * 5) * .1
        wideF = True
    if act == 108:
        gzF = (2.4, 0)
    if act == 109:
        joyF = lp(.4) > .45
    if act == 110:
        v = lp(.3)
        crack = 0 if v < .2 else min(1, (v - .2) * 9) if v < .55 else 1 - ease((v - .55) / .2) if v < .75 else 0
        closed = v > .25 and v < .6
        joyF = v >= .72
        if v > .2 and v < .26:
            ox = sin(t * 70) * 2
    if act == 111:
        v = lp(.35)
        if v > .3 and v < .4:
            rot = .18 * (1 - (v - .3) * 10)
        joyF = v > .36
        wideF = v > .24 and v <= .36
    if act == 112:
        gzF = (2.4, 1.5 * sin(t * 3))
    if act == 113:
        v = lp(.7)
        X = max(.06, abs(cos(v / .35 * 3.1416 if v < .35 else 0)))
        up = sin(v / .35 * 3.1416) * 10 if v < .35 else 0
        leg = v > .35
    if act == 114:
        v = lp(.6)
        up = sin(v / .3 * 3.1416) * 13 if v < .3 else 0
        if v > .3 and v < .42:
            S *= .84
        gzF = (0, 2.4)
    if act == 115:
        joyF = True
    if act == 116:
        gzF = (sin(t * 1.4) * 2.4, 1.6)
    if act == 117:
        gzF = (clamp((lp(.13) * 2 - 1) * 3, -2.4, 2.4), 1.8)
    if act == 118:
        rot = sin(t * 1.6) * .05
    if act == 119:
        v = lp(.45)
        S = 1 - .16 * ease(v / .4) if v < .4 else 1.14 if v < .5 else 1
        wideF = v > .4 and v < .6
        closed = v > .15 and v < .4
    if act == 120:
        v = lp(.35)
        gzF = (2.2, -1 + v)
        wideF = v > .62 and v < .8
        joyF = v > .8
    if act == 121:
        v = lp(.25)
        cap = 0
        up = 0 if v < .2 else ease((v - .2) / .15) * 9 if v < .35 else 9 + sin(t * 8) if v < .8 else 9 * (1 - ease((v - .8) / .2))
        leg = False
        joyF = v > .45 and v < .8
    if act == 122:
        rot = -.16 + sin(t * 5) * .05
        closed = True
    if act == 123:
        v = lp(.4)
        gzF = (2.4, 2)
        rot = .7 * sin((v - .62) / .12 * 3.1416) if v > .62 and v < .74 else 0
    if act == 124:
        gzF = (2.2 * sin(t * 2.2), 2.2)
    if act == 125:
        iris = 1 + floor(t * .9) % 5
    if act == 126:
        big = 1.45
        gzF = (1.6 * sin(t * 1.5), 1.2 * cos(t * 1.1))
    if act == 127:
        joyF = True
        up = 8 + sin(t * 2) * 2
    if act == 128:
        v = lp(.6)
        up = 6
        if v < .35:
            ox = sin(t * 60) * 2.2
        X = 1.12 if v < .2 else 1
        S = X
    if act == 129:
        up = 4
        gzF = (1.8, -2.4)
    x.save()
    x.shift(o.x, o.y)
    x.scale(o.dir, 1)
    x.alpha = al
    if act == 19:
        v = ease(min(1, lp(.3) * 2))
        for k, q in enumerate(('#FF6B6B', '#FFB04A', '#FFE066', '#6BD08A', '#5BA8F5')):
            x.begin()
            x.arc(0, -6, 40 - k * 3.6, 3.1416, 3.1416 + 3.1416 * v)
            x.wide = 3.8
            x.cap = 'butt'
            x.ink = q
            x.stroke()
    if act == 129:
        v = ease(min(1, sin(lp(.22) * 3.1416) * 1.6))
        b = -22 - v * 20
        for q in range(8):
            e = q * .7854 + t * .7
            x.lines(((16 + cos(e) * 13, b + sin(e) * 13), (16 + cos(e) * 17, b + sin(e) * 17)), 2.6, '#FFD25E')
        x.dot(16, b, 10, '#FFD25E')
    x.shift(ox, 0)
    if o.flip:
        x.shift(0, -20)
        x.turn(o.flip)
        x.shift(0, 20)
    if sq:
        S *= 1.32
        X = .42 + .04 * sin(t * 60)
    p = o.ph
    if mv and h.g == 'hop':
        up = abs(sin(p * .7)) * 7
    if mv and h.g == 'waddle':
        rot = sin(p) * .12
    if mv and h.g == 'step':
        up = abs(sin(p)) * 2.5
    if gl and not sl:
        up = 5 + sin(t * 3) * 2.5
    if da:
        up += abs(sin(t * 6.5)) * 6
        rot = sin(t * 6.5) * .2
        S *= 1 - max(0, -cos(t * 13)) ** 3 * .12
    if bl:
        S *= 1 - abs(cos(bu * 3.1416)) ** 14 * .16
    if ps:
        rot += .2 + sin(t * 18) * .015
    if air:
        rot += clamp((o.vx or 0) / 1500 * o.dir, -.2, .2)
    if hd:
        rot = sin(t * 7) * .16
    if o.par and air:
        rot = rot * (1 - o.par) + sin(t * 2.2) * .12 * o.par
    br = sin(t * 2) * .03 if sl else sin(t * 3) * .012
    sw = 1 + .07 * max(0, sin(t * (2.2 if sl else 5))) ** 6 if i == 3 else 1
    if not gl and not sl and leg and i == 1:
        for L, q in ((-9.5, 0), (9.5, 3.1416), (-3.3, 3.1416), (3.3, 0)):
            a = sin(p + q) * 5 if mv else max(0, sin(t * 6.5 + q)) * 6 * sign(L) if da else (4 if L > 0 else -4) if air else sin(t * 9 + q) * 3 if hd else 0
            l = max(0, cos(p + q)) * 4 if mv else max(0, sin(t * 6.5 + q)) * 4 if da else -2 if air else 0
            x.lines(((L * X, -8 - up), (L * X + a, -1.5 - l + (2 if air else 0) - (up if act == 3 else 0))), 4.6, h.d)
            x.dot(L * X + a, -2 - l + (2 if air else 0) - (up if act == 3 else 0), 2.5, '#FFF1E2')
    elif not gl and not sl and leg:
        L = 5 if i == 8 else 5 if i == 5 else 7
        ln_ = 9 if i == 8 else 6 if i == 7 else 7
        for q in (0, 3.1416):
            s = 1 if q else -1
            a = sin(p + q) * 3.4 if mv else max(0, sin(t * 6.5 + q)) * 7 * s if da else -4 if air else sin(t * 9 + q) * 3 if hd else 0
            l = max(0, cos(p + q)) * 4.6 if mv else max(0, sin(t * 6.5 + q)) * 5 if da else -2 if air else 0
            x.lines(((s * L * X, -ln_ - up), (s * L * X + a, -1.5 - l + (2 if air else 0) - (max(0, up - 2) if act == 15 else 0))), 2.6 if i == 7 else 4.6, h.d)
    x.shift(0, -(0 if gl or sl else 5) - up)
    x.turn(rot)
    if pv:
        cy = -17 if i == 4 else -18
        x.shift(0, cy)
        x.turn(pv)
        x.shift(0, -cy)
    if eyA:
        x.alpha = al * (.05 + .05 * sin(t * 2))
    x.scale(X * (1 if act == 1 or act == 4 else 1.6 if 2 - S > 1.6 else 1 / sqrt(S)) * (1.08 + br if sl else 1 - br) * sw, S * (.86 - br * 2 if sl else 1 + br) * sw)
    C = h.c
    if i == 0:
        x.dot(0, -18, 18, C)
    if i == 1:
        u = sin(t * 2.2) * 5
        ear = sin(t * 30) * .14 if sin(t * 1.3) > .94 else 0
        x.begin()
        x.move(-9, -5)
        x.curve(-25, -2, -30, -16 + u, -22, -25 + u)
        x.wide = 6
        x.cap = 'round'
        x.ink = C
        x.stroke()
        x.dot(-22, -25 + u, 2.9, '#FFF1E2')
        x.slab(-13, -17, 26, 17, 9, C)
        for s in (-1, 1):
            x.save()
            x.shift(s * 11.5, -32)
            x.turn(s * (.3 + ear))
            x.begin()
            x.move(-7, 5)
            x.quad(-3.5, -9, 0, -9)
            x.quad(3.5, -9, 7, 5)
            x.close()
            x.paint = C
            x.fill()
            x.begin()
            x.move(-3.5, 3)
            x.quad(-1.5, -5, 0, -5)
            x.quad(1.5, -5, 3.5, 3)
            x.close()
            x.paint = '#FF9FB0'
            x.fill()
            x.restore()
        x.begin()
        x.oval(0, -23, 20.5, 15.5, 0, 0, 7)
        x.paint = C
        x.fill()
        x.begin()
        x.oval(1, -3.5, 5.5, 4.6, 0, 0, 7)
        x.paint = '#FFF1E2'
        x.fill()
    if i == 2:
        x.alpha = al * (.45 + .2 * sin(t * 2) if sl else .07 + .05 * sin(t * 2) if eyA else .94)
        x.begin()
        x.move(-16, -20)
        x.curve(-16, -46, 16, -46, 16, -20)
        x.line(16, 0)
        for q in range(4):
            a = 16 - q * 8
            x.quad(a - 2, -6 - sin(t * 6 + q) * 1.5, a - 4, -3)
            x.quad(a - 6, 1 + sin(t * 6 + q) * 1.5, a - 8, 0)
        x.close()
        x.paint = C
        x.fill()
    if i == 3:
        x.begin()
        x.move(0, -1)
        x.curve(-9, -7, -21, -14, -21, -25)
        x.curve(-21, -39, -5, -41, 0, -29)
        x.curve(5, -41, 21, -39, 21, -25)
        x.curve(21, -14, 9, -7, 0, -1)
        x.paint = C
        x.fill()
    if i == 4:
        x.slab(-17, -34, 34, 34, 7, C)
    if i == 5:
        x.slab(-14.5, -24, 29, 24, 12.5, C)
        q = 5 if sl else cap
        x.begin()
        x.move(-23, -20 + q)
        x.curve(-26, -50 + q, 26, -50 + q, 23, -20 + q)
        x.quad(22, -16 + q, 16, -17.5 + q)
        x.quad(0, -21 + q, -16, -17.5 + q)
        x.quad(-22, -16 + q, -23, -20 + q)
        x.paint = '#EE5F4B'
        x.fill()
        for a, b, v in ((-11, -30, 4.6), (4, -35, 3.6), (14, -26, 3.3), (-2, -25, 1.9)):
            x.dot(a, b + q, v, '#FFF6EA')
    if i == 6:
        u = -4 if ps else 4 if sl else sin(t * 3) * 1.5
        if act != 12:
            for s in (-1, 1):
                x.begin()
                x.move(s * 9, -15)
                x.quad(s * 20, -14, s * 19, -24 + u * s)
                x.wide = 7
                x.cap = 'round'
                x.ink = h.c
                x.stroke()
        x.slab(-11, -42, 22, 42, 11, C)
        for a, b in ((-6, -34), (6, -36), (-5, -11), (5, -8)):
            x.lines(((a, b), (a, b + 3)), 1.6, '#357a44')
    if i == 7:
        for a, b in ((-5, -40), (0, -43), (5, -40)):
            x.begin()
            x.move(0, -33)
            x.quad(a * .4, -39, a, b)
            x.wide = 3.2
            x.cap = 'round'
            x.ink = C
            x.stroke()
        x.begin()
        x.oval(0, -17.5, 19, 17.5, 0, 0, 7)
        x.paint = C
        x.fill()
        x.begin()
        x.oval(0, -8, 10.5, 7.5, 0, 0, 7)
        x.paint = '#FFEFA8'
        x.fill()
        u = flap if act == 15 else -9 if air or hd else sin(p * 2) * 4 if mv else sin(t * 2) * 1
        for s in (-1, 1):
            x.begin()
            x.move(s * 15, -20)
            x.quad(s * 26, -15 + u, s * 17, -9 + u * .5)
            x.quad(s * 11, -11, s * 15, -20)
            x.paint = '#F7BE2E'
            x.fill()
    if i == 8:
        x.slab(-13, -42, 26, 42, 13, C)
    if i == 9:
        for a, b, v in ((-14, -13, 11), (14, -13, 12), (-6, -24, 13.5), (8, -24, 11.5)):
            x.dot(a, b, v, C)
        x.slab(-24, -17, 50, 16, 8, C)
        x.dot(-8, -28, 5.5, '#E3ECF9')
        x.dot(9, -28, 3.6, '#E3ECF9')
        if sl:
            for q in range(4):
                v = (t * .9 + q * .27) % 1
                x.lines(((-12 + q * 8, 2 + v * 14), (-12 + q * 8, 5 + v * 14)), 2.2, f'rgba(120,190,240,{1 - v})')
    ex, ey0, dx, sz = h.e
    ey = ey0 + (3 if i == 5 and sl else 0)
    cx = ex + (0 if o.look else 2.5)
    g = gzF or ((.6, -2.6) if bl else o.gz or (0, 0))
    ink = h.eye or '#1c1817'
    wide = 1.25 if air or hd or wideF else 1
    joy = joyF or da and sin(t * 1.6) > -.3
    shut_ = sl or closed or joy or o.blink < 0
    pain = sq or ps
    styled = None                                        # «Объём» и «Искры»: только обычная пара глаз, трюки остаются как есть
    if faces.chosen != 'usual' and i != 8 and act not in (7, 16) and not (act == 11 and cap > 9) and not (act == 17 and lp(.7) > .55):
        iris_ = h.eye or faces.mix(h.d if faces.colour(h.d).lightnessF() < .62 else '#6a7fb5', '#2a2350', .15)
        mood = 'pain' if pain else 'happy' if joy and not sl and not closed else 'shut' if sl or closed else 'wow' if wide > 1 else 'calm'
        eyes = [faces.Eye(cx + s * dx + g[0] * .8, ey + g[1] * .8, s, 3.1 * sz, 4.3 * sz, C) for s in (-1, 1)]
        styled = faces.Face(eyes, ink, iris_, ink if h.eye else faces.mix(h.d if faces.colour(h.d).lightnessF() < .62 else C, ink, .5), mood,
                            0.0 if o.blink < 0 else 1.0, g[0], g[1], lid=0.0 if air or hd else h.lid)
        faces.skin(x, styled)
    shade(x)
    if eyA:
        x.alpha = al
    if act == 11 and cap > 9:
        pass
    elif act == 7:
        for s in (-1, 1):
            x.heart(cx + s * (dx + 1), ey - .5, 4 + max(0, sin(t * 5)) * 1.2, '#fff')
    elif act == 16:
        x.dot(cx * .5, ey, 10, '#fff')
        x.begin()
        for q in range(60):
            e = q * .32 - t * 6
            d = q * .155
            x.line(cx * .5 + cos(e) * d, ey + sin(e) * d)
        x.wide = 1.9
        x.ink = ink
        x.stroke()
    elif act == 17 and lp(.7) > .55:
        x.begin()
        x.arc(cx * .5, ey + 3, 7, 3.6, 5.82)
        x.wide = 2.6
        x.cap = 'round'
        x.ink = ink
        x.stroke()
    elif mood_ := getattr(o, 'mood', None):
        moods.eyes(x, mood_, cx, ey, dx, ink, t, '#FFF6EA' if i == 3 else '#F2386B', '#1c1817' if h.eye else None)
    elif styled:
        faces.face(x, styled)
    elif i == 8:
        if shut_ or pain:
            x.begin()
            x.arc(cx * .5, ey - (0 if pain else 3), 7, 3.5 if pain else .3, 5.9 if pain else 2.84)
            x.wide = 2.6
            x.cap = 'round'
            x.ink = ink
            x.stroke()
        else:
            x.dot(cx * .5, ey, 9 * (1.12 if wide > 1 else 1) * big, '#fff')
            if iris:
                x.dot(cx * .5 + g[0] * 1.5, ey + g[1] * 1.5, 6.4, ('#4FB3E8', '#58B368', '#F0A030', '#A06AE8', '#E8506A')[iris - 1])
            x.dot(cx * .5 + g[0] * 1.5, ey + g[1] * 1.5, (3.4 if iris else 4.6) * big, ink)
            x.dot(cx * .5 + g[0] * 1.5 + 1.5, ey + g[1] * 1.5 - 1.7, 1.4, '#fff')
    else:
        for s in (-1, 1):
            a = cx + s * dx + g[0] * .8
            b = ey + g[1] * .8
            if pain:
                x.lines(((a - s * -2.6, b - 2.6), (a - s * 1.6, b), (a + s * 2.6, b + 2.6)), 2.2, ink)
            elif shut_:
                x.begin()
                if joy and not sl and not closed:
                    x.arc(a, b + 1.5, 3.2, 3.5, 5.9)
                else:
                    x.arc(a, b - 1.5, 3.2, .35, 2.8)
                x.wide = 2.2
                x.cap = 'round'
                x.ink = ink
                x.stroke()
            else:
                x.save()
                x.begin()
                x.oval(a, b, 3.1 * sz, 4.3 * sz * wide, 0, 0, 7)
                x.paint = ink
                x.fill()
                if not h.eye:
                    x.dot(a + 1, b - 1.6 * sz, 1.15 * sz, '#fff')
                    if sz > 1.15:
                        x.dot(a - 1.1, b + 1.9, .75, '#fff')
                else:
                    x.begin()
                    x.oval(a + g[0] * .45, b + g[1] * .3, 2.9, 4.2 * wide, 0, 0, 7)
                    x.paint = '#1c1817'
                    x.fill()
                    x.dot(a + g[0] * .45 + 1, b + g[1] * .3 - 1.7, 1.35, '#fff')
                    x.dot(a + g[0] * .45 - 1, b + g[1] * .3 + 1.8, .7, '#fff')
                if h.lid and not air and not hd:
                    x.begin()
                    x.oval(a, b, 3.7 * sz, 5 * sz, 0, 0, 7)
                    x.clip()
                    x.shift(a, b)
                    x.turn(s * (0 if i == 1 else .32))
                    x.paint = C
                    x.block(-7, -12, 14, 12 - 5 + h.lid * 7)
                x.restore()
    if i == 7:
        m = ey + 5.5
        k = cx * .8 + g[0] * .4
        w2 = 3.2 if air or hd or wideF or pain or getattr(o, 'mood', None) in ('joy', 'laugh', 'shock', 'cry', 'party', 'angry') else 1.5 + abs(sin(t * 9)) * 2.6 if act == 122 else .6 if sl else 1.3
        if w2 > 1.4:
            x.begin()
            x.oval(k, m + 1.2, 2.6, w2, 0, 0, 7)
            x.paint = '#C2452E'
            x.fill()
        x.begin()
        x.move(k - 4.6, m)
        x.quad(k, m - 4.6, k + 4.6, m)
        x.quad(k, m + 2.6, k - 4.6, m)
        x.paint = h.d
        x.fill()
        x.begin()
        x.move(k - 3, m + w2)
        x.quad(k, m + w2 + 3.4, k + 3, m + w2)
        x.quad(k, m + w2 + 1, k - 3, m + w2)
        x.paint = '#DE7A1E'
        x.fill()
    if i == 1:
        m = ey + 6.8
        k = cx * .8
        for s in (-1, 1):
            for q in (0, 1):
                x.lines(((cx + s * 13, m - 1.5 + q * 2.8), (cx + s * 21, m - 3 + q * 4.6)), 1, 'rgba(255,241,226,.75)')
            x.alpha = al * .65
            x.dot(cx + s * 12.3, m - .5, 2.5, '#FF8FA3')
            x.alpha = al
        x.begin()
        x.move(k - 2, m - 1.8)
        x.quad(k, m - 2.6, k + 2, m - 1.8)
        x.quad(k + 1, m + .5, k, m + .5)
        x.quad(k - 1, m + .5, k - 2, m - 1.8)
        x.paint = '#FF9FB0'
        x.fill()
        if getattr(o, 'mood', None):
            moods.mouth(x, o.mood, k, m, t)
        elif air or hd or wideF or pain:
            x.begin()
            x.oval(k, m + 3.2, 1.8, 1.1 if pain else 2.3, 0, 0, 7)
            x.paint = '#FF9FB0'
            x.fill()
        else:
            for s in (-1, 1):
                x.begin()
                x.arc(k + s * 1.9, m + .7, 1.9, .1, 3.04)
                x.wide = 1.5
                x.cap = 'round'
                x.ink = '#FFF1E2'
                x.stroke()
    mood_ = getattr(o, 'mood', None)
    if mood_ and i not in (1, 7):
        moods.mouth(x, mood_, cx * .8, ey + (14 if i == 8 else 8), t, ink)
    if not mood_ and i != 7 and i != 1 and not sl and not (act == 11 and cap > 5) and act != 5 and not noMouth and act != 126:
        my = ey + (14 if i == 8 else 8)
        mx = cx * .8
        x.begin()
        if air or hd:
            x.oval(mx, my, 2.2, 2.9, 0, 0, 7)
        elif pain:
            x.oval(mx, my + 1, 3, 1.4, 0, 0, 7)
        elif wideF:
            x.oval(mx, my, 2.2, 2.9, 0, 0, 7)
        elif i == 4:
            x.move(mx - 3, my)
            x.line(mx + 3, my)
        else:
            x.arc(mx, my - 1.5, 2.8, .35, 2.8)
        x.wide = 1.9
        x.cap = 'round'
        x.ink = ink
        if air or hd or pain:
            x.paint = ink
            x.fill()
        else:
            x.stroke()
    if (i == 2 or i == 0 or i == 5 or i == 3 or i == 9 or i == 7) and not eyA and not (act == 11 and cap > 5):
        for s in (-1, 1):
            x.alpha = al * .5
            x.dot(cx + s * (dx + 4.5), ey + 5.5, 2.2, '#FFB39E' if i == 0 else '#FF9DB6' if i == 3 else '#FFA9C0' if i == 9 else '#FF9E6B' if i == 7 else '#FFA8A0')
    if tongue:
        m = ey + 9
        x.slab(cx - 3.4, m - 1, 6.8, 7 + sin(t * 9) * 1.5, 3.4, '#FF9DAE')
    if crack > 0:
        x.save()
        x.alpha = al * min(1, crack * 2)
        x.lines(((0, -31), (-4 * crack - 1, -25), (4 * crack, -18), (-4 * crack, -11), (1, -3)), 2 + 2.5 * crack, '#7a1233')
        x.restore()
    if act == 118:
        for s in (-1, 1):
            x.slab(cx + s * 5.5 - 5, ey - 4, 10, 7.5, 3.2, '#1c1817')
        x.lines(((cx - 3, ey - 2), (cx + 3, ey - 2)), 1.6, '#1c1817')
        x.lines(((cx - 8, ey - 2), (cx - 6, ey + 1)), 1.2, '#ffffff90')
    if act == 113 and lp(.7) >= .18:
        n = 1 + floor(t * .7 + .82) % 6
        x.paint = '#8E7BEF'
        x.slab(-14, -31, 28, 28, 5, '#A99AF5')
        P = {1: ((0, 0),), 2: ((-1, -1), (1, 1)), 3: ((-1, -1), (0, 0), (1, 1)), 4: ((-1, -1), (1, -1), (-1, 1), (1, 1)), 5: ((-1, -1), (1, -1), (0, 0), (-1, 1), (1, 1)), 6: ((-1, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (1, 1))}[n]
        for q, w2 in P:
            x.dot(q * 7.5, -17 + w2 * 7.5, 2.9, '#fff')
    if act == 121:
        x.begin()
        x.move(-19, -13 + up)
        for q in range(6 + 1):
            x.line(-19 + q * 6.33, (-19 if q % 2 else -13) + up)
        x.curve(19, 8 + up, -19, 8 + up, -19, -13 + up)
        x.paint = '#FFF6EA'
        x.fill()
        v = lp(.25)
        if v < .36 or v > .86:
            b = 0 if v < .2 or v > .94 else ease((v - .2) / .16) if v < .36 else 1 - (v - .86) / .08
            x.save()
            x.alpha = al * (1 - b * .9)
            x.shift(0, up - b * 26)
            x.turn(b * .5)
            x.begin()
            x.move(-19, -13)
            for q in range(6 + 1):
                x.line(-19 + q * 6.33, -19 if q % 2 else -13)
            x.curve(17, -46, -17, -46, -19, -13)
            x.paint = '#FFF6EA'
            x.fill()
            x.restore()
    if act == 12:
        for s in (-1, 1):
            x.begin()
            x.move(s * 11, -13)
            x.quad(s * 22, -22, s * 3, -16 + s * 2)
            x.wide = 6.5
            x.cap = 'round'
            x.ink = '#4a9f5a'
            x.stroke()
    if act == 2:
        a = sin(t * 7) * 4
        x.lines(((11, -6), (19, -10), (14, -19 + a)), 5.4, '#3b363a')
        x.dot(14, -19 + a, 3.3, '#FFF1E2')
    x.restore()
    x.save()
    x.shift(o.x, o.y)
    x.scale(o.dir, 1)
    fd = lambda v: sin(v * 3.1416)
    if o.par:
        k = o.par
        top = (40, 43, 44, 41, 38, 47, 47, 43, 46, 41)[i]
        base = -top - 20
        sway = sin(t * 2.2) * .12
        x.save()
        x.shift(0, -18)
        x.turn(sway + (0 if air else (1 - k) * 1.2))
        x.shift(0, 18)
        x.scale(.3 + .7 * k, 1)
        x.shift(0, (1 - k) * 18)
        rim = (-34, -27.45, -10.5, 10.5, 27.45, 34)
        for e in rim:
            x.lines(((e * (1, 1, 1, .78, 1, .88, .94, .94, 1, 1)[i], base + (0, 0, 0, -11, -1, -8 if e > 0 else 1, -1, -3, 0, 0)[i] * abs(e) / 34 * k), (e * .1, -top + 3)), 1, '#FFF6EA')
        x.dot(0, -top + 2.5, 2, '#C9432C')
        H2 = 27 * k
        tp = base - H2
        if i == 0:
            for q in range(5):
                l = rim[q]
                m = rim[q + 1]
                x.begin()
                x.move(l, base)
                for e in range(8 + 1):
                    x.line(l * cos(e * .19635), base - H2 * sin(e * .19635))
                for e in range(8 + 1):
                    x.line(m * sin(e * .19635), base - H2 * cos(e * .19635))
                x.quad((l + m) / 2, base - 4.5, l, base)
                x.paint = (AC, '#FFF6EA', '#FFD25E', '#FFF6EA', '#5BB8E8')[q]
                x.fill()
                x.dot(0, tp, 2.6, '#FFF6EA')
        if i == 1:
            for e in (-1, 1):
                x.begin()
                x.move(e * 28, base - H2 * .42)
                x.line(e * 27, tp - 7)
                x.line(e * 9, tp + 1)
                x.close()
                x.paint = '#FFF1E2'
                x.fill()
                x.begin()
                x.move(e * 25, base - H2 * .62)
                x.line(e * 24.5, tp - 2)
                x.line(e * 15, tp + 2.5)
                x.close()
                x.paint = '#FF9FB0'
                x.fill()
            x.begin()
            x.move(-34, base)
            x.curve(-34, tp - 9, 34, tp - 9, 34, base)
            x.quad(22, base - 5, 11, base)
            x.quad(0, base - 5, -11, base)
            x.quad(-22, base - 5, -34, base)
            x.paint = '#FFF1E2'
            x.fill()
            x.begin()
            x.oval(0, base - H2 * .36, 7.5, 5.6, 0, 0, 7)
            x.paint = '#FF8FA3'
            x.fill()
            for e, u in ((-10, .62), (-3.7, .8), (3.7, .8), (10, .62)):
                x.dot(e, base - H2 * u, 2.7, '#FF8FA3')
        if i == 2:
            for e in (-1, 1):
                x.begin()
                x.move(e * 15, tp + 7)
                x.line(e * 13, tp - 8)
                x.line(e * 3, tp + 2)
                x.close()
                x.paint = '#4A3A78'
                x.fill()
            x.begin()
            x.move(-36, base + 3)
            x.curve(-32, tp - 8, 32, tp - 8, 36, base + 3)
            x.quad(26, base - 8, 18, base + 1)
            x.quad(9, base - 8, 0, base + 1)
            x.quad(-9, base - 8, -18, base + 1)
            x.quad(-26, base - 8, -36, base + 3)
            x.paint = '#5B4891'
            x.fill()
            for e in (-1, 1):
                x.dot(e * 6, base - H2 * .55, 2.7, '#FFE066')
                x.dot(e * 6, base - H2 * .55, 1.1, '#2A1F4A')
            x.lines(((-3, base - H2 * .3), (-1.5, base - H2 * .22), (0, base - H2 * .3), (1.5, base - H2 * .22), (3, base - H2 * .3)), 1.3, '#FFF6EA')
        if i == 3:
            x.begin()
            x.move(0, base + 3)
            x.curve(-14, base - 3, -36, base - 8, -35, base - H2 * .75)
            x.curve(-34, tp - 14, -7, tp - 13, 0, tp + 4)
            x.curve(7, tp - 13, 34, tp - 14, 35, base - H2 * .75)
            x.curve(36, base - 8, 14, base - 3, 0, base + 3)
            x.paint = '#FF6F96'
            x.fill()
            x.begin()
            x.move(-26, base - H2 * .75)
            x.quad(-25, tp - 3, -15, tp - 3)
            x.wide = 3.4
            x.cap = 'round'
            x.ink = '#FFC9D7'
            x.stroke()
        if i == 4:
            for q in range(6):
                l = -36 + q * 12
                u = -7 * cos(l * .04) * k
                v = -7 * cos((l + 12) * .04) * k
                for e in range(2):
                    d1 = base - H2 * .62 * (1 - e * .5)
                    x.begin()
                    x.move(l, d1 + u)
                    x.line(l + 12, d1 + v)
                    x.line(l + 12, d1 + v + H2 * .33)
                    x.line(l, d1 + u + H2 * .33)
                    x.close()
                    x.paint = '#FFF6EA' if (q + e) % 2 else '#8E7BEF'
                    x.fill()
        if i == 5:
            x.begin()
            x.move(-37, base + 2)
            x.curve(-30, tp - 4, 8, tp - 14, 38, tp + 5)
            x.curve(37, base - 6, 22, base + 6, -37, base + 2)
            x.paint = '#6CC070'
            x.fill()
            x.begin()
            x.move(-34, base + .5)
            x.quad(-4, base - 12, 30, tp + 8)
            x.wide = 1.8
            x.cap = 'round'
            x.ink = '#3F8F4C'
            x.stroke()
            for e, u, v, w3 in ((-16, -5.5, -11, -16), (-2, -9.5, 4, -20.5), (-10, -7.5, -2, -.5), (7, -12.5, 16, -3)):
                x.lines(((e, base + u), (v, base + w3)), 1.3, '#3F8F4C')
        if i == 6:
            for q in range(7):
                e = 3.1416 + q * .5236
                x.save()
                x.shift(cos(e) * 19, base - 3 + sin(e) * H2 * .62)
                x.turn(e)
                x.begin()
                x.oval(0, 0, 15.5, 8.5 * max(.4, k), 0, 0, 7)
                x.paint = '#FF8FB8' if q % 2 else '#FFB0CE'
                x.fill()
                x.restore()
            x.begin()
            x.move(-12, base + 1)
            x.curve(-12, base - 15, 12, base - 15, 12, base + 1)
            x.quad(0, base - 2, -12, base + 1)
            x.paint = '#FFD84F'
            x.fill()
            for e, u in ((-5, -4), (0, -7), (5, -4)):
                x.dot(e, base + u, 1.2, '#E8A32E')
        if i == 7:
            x.begin()
            x.move(-33, base - 5)
            x.curve(-32, tp - 15, 32, tp - 15, 33, base - 5)
            for q in range(10 + 1):
                x.line(33 - q * 6.6, base + 3 if q % 2 else base - 5)
            x.close()
            x.paint = '#FFF8EC'
            x.fill()
            for e, u, v in ((-17, .55, 2.2), (-4, .95, 1.7), (8, .5, 2.5), (19, .75, 1.7), (-9, .35, 1.4)):
                x.dot(e, base - H2 * u, v, '#E9CFA6')
        if i == 8:
            for e, u, v, w3 in ((-26, -15, -32, -22), (-14, -25, -18, -33), (0, -28.5, 0, -37), (14, -25, 18, -33), (26, -15, 32, -22)):
                x.lines(((e, base + u * k), (v, base + w3 * k)), 2.6, '#C4608B')
            x.begin()
            x.move(-35, base)
            x.curve(-32, tp - 10, 32, tp - 10, 35, base)
            x.quad(0, base - 7, -35, base)
            x.paint = '#F79AC0'
            x.fill()
            x.begin()
            x.move(-29, base - 2.5)
            x.curve(-22, tp + 1, 22, tp + 1, 29, base - 2.5)
            x.quad(0, base - 8, -29, base - 2.5)
            x.paint = '#FFFFFF'
            x.fill()
            e = sin(t * 1.8) * 6
            x.dot(e, base - H2 * .42, 6.6, '#4FB3E8')
            x.dot(e, base - H2 * .42, 3.4, '#1c1817')
            x.dot(e + 1.7, base - H2 * .42 - 2, 1.3, '#fff')
        if i == 9:
            for e, u in ((1, '#FF7B7B'), (.84, '#FFB35A'), (.68, '#FFE372'), (.52, '#7FD99A'), (.36, '#74B9F5'), (.2, '#FFFFFF')):
                x.begin()
                x.move(-34 * e, base)
                x.curve(-34 * e, base - H2 * 1.34 * e, 34 * e, base - H2 * 1.34 * e, 34 * e, base)
                x.quad(0, base - 5 * e, -34 * e, base)
                x.paint = u
                x.fill()
        x.restore()
    if act == 100:
        v = lp(.4)
        if v < .78:
            k = 2 + ease(v / .78) * 11
            x.dot(15 + k, -13, k, '#FF9ED0')
            x.alpha = .7
            x.dot(15 + k * .7, -13 - k * .4, k * .18, '#fff')
            x.alpha = 1
        elif v < .93:
            q = (v - .78) / .15
            x.alpha = 1 - q
            for e in range(8):
                x.dot(27 + cos(e * .785) * (9 + q * 13), -13 + sin(e * .785) * (9 + q * 13), 2.6, '#FF9ED0')
            x.alpha = 1
    if act == 101:
        for q in range(3):
            e = t * 4 + q * 2.094
            x.dot(cos(e) * 21, -50 + sin(e) * (13 if sin(e) < 0 else 5), 4.6, ('#FFD25E', '#7ED6A5', '#A99AF5')[q])
    if act == 103:
        x.slab(17, -48, 11, 48, 4, '#B98A5E')
        x.slab(12, -3, 21, 4, 2, '#8b6440')
        for q in range(4):
            x.lines(((18.5, -40 + q * 7), (26.5, -37 + q * 7)), 1.5, '#7d5836')
        u = sin(t * 16) * 6
        x.lines(((5, -18), (17, -25 + u)), 5, '#23201F')
        x.lines(((5, -14), (17, -21 - u)), 5, '#34302e')
    if act == 105:
        a = 30 + 13 * sin(t * 2)
        x.begin()
        x.move(a, -2)
        x.quad(a - 14, 3, 8, -1)
        x.wide = 1.6
        x.ink = '#FF8FB0'
        x.stroke()
        x.save()
        x.shift(a, -8)
        x.turn(a * .13)
        x.dot(0, 0, 8, '#F2608C')
        for e in (-3.5, 0, 3.5):
            x.begin()
            x.oval(0, 0, 7.2, abs(e) + 1.5, e * .3, 0, 7)
            x.wide = 1.2
            x.ink = '#FFB3C9'
            x.stroke()
        x.restore()
    if act == 107:
        for q in range(5):
            a = 14 + q * 5.5
            b = -14 + q * 3 + sin(t * 10 - q * .9) * (1 + q * 1.3)
            x.save()
            x.shift(a, b)
            x.turn(1.2 if q % 2 else .2)
            x.begin()
            x.oval(0, 0, 4.6, 2.9, 0, 0, 7)
            x.wide = 2
            x.ink = '#C9CCD6'
            x.stroke()
            x.restore()
        v = lp(1.6)
        x.alpha = 1 - v
        for e in (-.5, 0, .5):
            x.lines(((44 + v * 5, -4 + e * 10), (49 + v * 7, -4 + e * 18)), 1.8, '#fff')
        x.alpha = 1
    if act == 108:
        w3 = sin(t * 2.4) * .16
        x.save()
        x.shift(21, -24)
        x.turn(w3)
        x.lines(((-9, 0), (0, 0), (0, 7)), 2, '#5a4a3a')
        x.slab(-6, 8, 12, 15, 4, '#FFE08A')
        x.slab(-7, 6, 14, 4, 2, '#5a4a3a')
        x.slab(-7, 21, 14, 4, 2, '#5a4a3a')
        x.restore()
    if act == 109:
        v = lp(.4)
        a = 16 + ease(max(0, (v - .4) / .6)) * 34
        b = -16 - sin(max(0, (v - .4) / .6) * 3.1416) * 24
        x.alpha = v * 10 if v < .1 else (1 - v) / .15 if v > .85 else 1
        x.save()
        x.shift(a, b)
        x.turn(-.25 + v * .5 if v > .4 else 0)
        x.slab(-9, -6.5, 18, 13, 2.5, '#FFF6EA')
        x.lines(((-8, -5.5), (0, 1), (8, -5.5)), 1.4, '#D9B9A0')
        x.heart(0, .5, 2.4, '#F2386B')
        x.restore()
        x.alpha = 1
    if act == 110:
        v = lp(.3)
        if v > .6 and v < .95:
            for q in range(3):
                x.star((q - 1) * 20, -44 + q % 2 * 8, 3 + 3 * fd((v - .6) / .35), '#FFE066')
    if act == 111:
        v = lp(.35)
        a = -70 + v / .3 * 70 if v < .3 else 0
        x.alpha = (1 - v) * 10 if v > .9 else 1
        x.lines(((a - 27, -26), (a - 15, -24.5)), 2.2, '#FFE9D0')
        if v >= .3:
            x.lines(((17, -20.5), (27, -19)), 2.2, '#FFE9D0')
        else:
            x.lines(((a - 15, -24.5), (a + 5, -22)), 2.2, '#FFE9D0')
        h2 = 28 if v >= .3 else a + 6
        x.heart(h2, -19.5, 3.4, '#FF9DB6')
        for e in (-3, 3):
            x.lines(((a - 27, -26), (a - 31, -26.5 + e)), 2, '#FF9DB6')
        x.alpha = 1
    if act == 112:
        n = lp(.3) * 5
        x.save()
        x.shift(31, -20)
        x.turn(.08)
        x.slab(-10, -14, 20, 27, 3, '#C48A5A')
        x.slab(-8, -11, 16, 22, 1.5, '#FFFDF6')
        x.slab(-4, -16, 8, 4, 2, '#8d8d99')
        for q in range(4):
            x.lines(((-1, -7 + q * 5.2), (5.5, -7 + q * 5.2)), 1.4, '#C9C1B4')
            if n > q + .6:
                x.lines(((-6, -7.5 + q * 5.2), (-4.8, -6 + q * 5.2), (-2.8, -9 + q * 5.2)), 1.5, '#3F9A68')
        x.restore()
    if act == 114:
        v = lp(.6)
        x.alpha = 0 if v < .3 else 1 - (v - .3) / .7
        for e in (-1, 1):
            for q in range(3):
                x.lines(((e * (21 + q * 3 + v * 7), -2 - q * 3), (e * (26 + q * 3 + v * 9), -3 - q * 4)), 1.8, '#fff')
        x.save()
        x.shift(33, -10)
        x.scale(o.dir, 1)
        x.turn(-.18)
        x.begin()
        x.box(-14, -8, 28, 16, 4)
        x.wide = 2
        x.ink = '#FF6B4A'
        x.stroke()
        x.word('ОК', 0, .5, 11, '#FF6B4A', 'center', 800, 'H')
        x.restore()
        x.alpha = 1
    if act == 116:
        for a, k, f, d2 in ((-33, .9, '#E0A23E', 0), (31, 1.05, '#8E7BEF', .18), (43, .65, '#58B368', .36)):
            v = lp(.25)
            e = 0 if v < d2 else ease((v - d2) / .14) * 1.12 if v < d2 + .14 else 1 if v < .9 else 1 - (v - .9) * 10
            if e > 0:
                x.save()
                x.shift(a, 0)
                x.scale(k * e, k * e)
                x.slab(-2.6, -9, 5.2, 9, 2, '#F6E3C5')
                x.begin()
                x.move(-8, -8)
                x.curve(-8, -19, 8, -19, 8, -8)
                x.close()
                x.paint = f
                x.fill()
                x.dot(-2.5, -12, 1.4, '#fff')
                x.dot(3, -11, 1.1, '#fff')
                x.restore()
    if act == 117:
        v = lp(.13)
        a = -44 + v * 88
        b = sin(t * 5) * .8
        x.alpha = min(1, fd(v) * 5)
        x.slab(a - 10, -4, 23 + b, 4, 2, '#E9C9A0')
        x.lines(((a + 10 + b, -3), (a + 13 + b, -9)), 2.6, '#E9C9A0')
        x.lines(((a + 13 + b, -9), (a + 16 + b, -13)), 1.2, '#E9C9A0')
        x.lines(((a + 12 + b, -9), (a + 12 + b, -13)), 1.2, '#E9C9A0')
        x.dot(a - 1, -9, 7, '#C48A5A')
        x.begin()
        for q in range(26):
            e = q * .42
            x.line(a - 1 + cos(e) * q * .21, -9 + sin(e) * q * .21)
        x.wide = 1.5
        x.ink = '#8b5a32'
        x.stroke()
        x.alpha = 1
    if act == 118:
        for q in range(8):
            e = q * .7854 + t * .6
            x.lines(((33 + cos(e) * 10, -52 + sin(e) * 10), (33 + cos(e) * 13.5, -52 + sin(e) * 13.5)), 2.2, '#FFD25E')
        x.dot(33, -52, 7.5, '#FFD25E')
    if act == 119:
        v = lp(.45)
        if v > .4 and v < .8:
            q = (v - .4) / .4
            x.alpha = 1 - q
            for e in range(10):
                k = e / 9 * 3.1416 + 3.1416
                d1 = 17 + q * 30
                x.lines(((cos(k) * d1, -20 + sin(k) * d1), (cos(k) * (d1 + 6), -20 + sin(k) * (d1 + 6))), 1.9, '#DFF5C8')
            x.alpha = 1
    if act == 120:
        v = lp(.35)
        if v < .64:
            a = 50 - ease(v / .64) * 25
            b = -40 + sin(t * 3) * 2
            x.begin()
            x.move(a, b + 11)
            x.quad(a + 4, b + 20, a, b + 27)
            x.wide = 1.2
            x.ink = '#fff'
            x.stroke()
            x.begin()
            x.oval(a, b, 8.5, 10.5, 0, 0, 7)
            x.paint = '#5BA8F5'
            x.fill()
            x.begin()
            x.move(a - 2.5, b + 13)
            x.line(a + 2.5, b + 13)
            x.line(a, b + 9)
            x.close()
            x.paint = '#5BA8F5'
            x.fill()
            x.alpha = .6
            x.dot(a - 3, b - 4, 2, '#fff')
            x.alpha = 1
        elif v < .8:
            q = (v - .64) / .16
            x.alpha = 1 - q
            for e in range(9):
                x.lines(((25 + cos(e * .7) * (6 + q * 14), -40 + sin(e * .7) * (6 + q * 14)), (25 + cos(e * .7) * (10 + q * 16), -40 + sin(e * .7) * (10 + q * 16))), 2.2, '#5BA8F5')
            x.alpha = 1
    if act == 122:
        for q in range(3):
            v = (t * .55 + q / 3) % 1
            a = 26 + v * 16
            b = -24 - v * 20 + sin(v * 9) * 3
            x.alpha = fd(v)
            x.dot(a, b, 2.8, '#fff')
            x.lines(((a + 2.4, b), (a + 2.4, b - 9), *(((a + 6.5, b - 6.5),) if q % 2 else ())), 1.7, '#fff')
    if act == 123:
        v = lp(.4)
        e = v / .15 if v < .15 else 1 if v < .6 else 1 - (v - .6) / .08 if v < .68 else 0
        b = -13 * e
        x.slab(24, -2.5, 17, 4, 2, '#5a3a2c')
        if e > 0:
            x.begin()
            x.move(32, -1)
            x.quad(29 + sin(t * 5) * 3, b * .5, 32 + sin(t * 5) * 2, b)
            x.wide = 4.6
            x.cap = 'round'
            x.ink = '#FF8FA8'
            x.stroke()
            x.dot(33 + sin(t * 5) * 2, b - .5, .9, '#1c1817')
    if act == 124:
        x.save()
        x.shift(4, -9)
        for e in (-1, 1):
            x.save()
            x.bend(1, e * -.14, 0, 1, 0, 0)
            x.slab(0 if e > 0 else -15, -6, 15, 12, 1.5, '#FFFDF6')
            for q in range(3):
                x.lines(((3 if e > 0 else -12, -3 + q * 3), (12 if e > 0 else -3, -3 + q * 3)), 1, '#C9C1B4')
            x.restore()
        v = lp(.5)
        if v < .25:
            x.save()
            x.scale(cos(v / .25 * 3.1416), 1)
            x.slab(0, -6, 14, 12, 1.5, '#fff')
            x.restore()
        x.restore()
    if act == 125:
        v = t * .9 % 1
        if v < .4:
            x.alpha = 1 - v / .4
            x.star(17, -40, 5, '#fff')
            x.star(-15, -20, 3.5, '#fff')
            x.alpha = 1
    if act == 126:
        x.lines(((11, -17), (21, -4)), 4.2, '#6b4a34')
        x.begin()
        x.arc(1.2, -27, 14.5, 0, 7)
        x.wide = 3.4
        x.ink = '#F0C04A'
        x.stroke()
        x.alpha = .18
        x.dot(1.2, -27, 13, '#BFE6FF')
        x.alpha = 1
    if act == 127:
        for q in range(9):
            v = (t * .45 + q / 9) % 1
            x.alpha = 1 - v * .7
            x.dot(-17 + q * 17 % 37 + sin(t * 2 + q) * 2.5, -7 + v * 22 - 6, 1.7 + q % 2 * .7, '#fff')
    if act == 128:
        v = lp(.6)
        if v < .5:
            x.alpha = 1 - v * 2
            for e in (-1, 1):
                for q in range(3):
                    x.begin()
                    x.arc(e * 8, -22, 22 + q * 6 + v * 10, -.5 if e > 0 else 2.64, .5 if e > 0 else 3.64)
                    x.wide = 2.4
                    x.ink = '#fff'
                    x.stroke()
            x.alpha = 1
    if act == 1 and lp(.38) > .7:
        for q in range(3):
            v = (t * 3 + q / 3) % 1
            x.alpha = 1 - v
            x.lines(((20 + v * 14, -26 + q * 6), (25 + v * 16, -27 + q * 6)), 2, '#fff')
    if act == 3:
        a = 24 + 14 * sin(t * 2.6)
        x.alpha = .35
        x.dot(a, -3, 5.5, '#FF3B3B')
        x.alpha = 1
        x.dot(a, -3, 2.4, '#FF5B5B')
    if act == 4:
        v = lp(.42)
        if v > .52 and v < .9:
            x.alpha = 1 - max(0, (v - .75) / .15)
            x.save()
            x.shift(30, -44)
            x.scale(o.dir, 1)
            x.turn(-.12)
            x.word('Бу!', 0, 0, 15, '#fff', 'center', 800, 'H')
            x.restore()
    if act == 6:
        for q in range(6):
            v = (t * .55 + q / 6) % 1
            e = 1 if q % 2 else -1
            x.alpha = fd(v)
            x.heart(e * (14 + v * (18 + q * 3)), -26 - v * 22 + q, 2.6 + q % 3, '#FF7C9E' if q % 3 else '#FFC2D1')
    if act == 7:
        v = lp(.8)
        x.alpha = 1 - v
        x.begin()
        x.arc(0, -22, 22 + v * 14, 0, 7)
        x.wide = 2
        x.ink = '#FF9DB6'
        x.stroke()
    if act == 9:
        T = lp(.3) * 5
        for q in range(4):
            v = clamp(T - q, 0, 1)
            if v <= 0:
                continue
            b = -6 - q * 11 - (1 - v * v) * 30
            x.alpha = max(0, 1 - (T - 4.5) * 2) if T > 4.5 else min(1, v * 2)
            x.save()
            x.shift(31 + (1.5 if q % 2 else 0), b)
            if T > 4.3:
                x.turn((1 if q % 2 else -1) * (T - 4.3) * .7)
            x.slab(-6, -5.5, 12, 11, 2.5, ('#C9BEFF', '#FFD25E', '#FF8A6B', '#7ED6A5')[q])
            x.restore()
    if act == 10:
        for q in range(9):
            v = (t * .4 + q / 9) % 1
            x.alpha = fd(v) * .9
            x.dot(sin(q * 2.3 + t) * 9 + (q - 4) * 5 * (.4 + v), -36 - v * 26, 1.7 + q % 3 * .6, '#E9F7A1')
    if act == 12:
        x.heart(0, -54 - sin(t * 3) * 2, 4.5 + max(0, sin(t * 5)), '#FF7C9E')
    if act == 13:
        for a, b, v in ((-7, -71, 6), (6, -71, 7), (0, -76, 7)):
            x.dot(a, b, v, '#fff')
        x.slab(-13, -73, 27, 9, 4.5, '#fff')
        for q in range(5):
            v = (t * 1.3 + q * .23) % 1
            x.alpha = 1 - v * .5
            x.lines(((-9 + q * 4.5, -63 + v * 14), (-9 + q * 4.5, -59 + v * 14)), 2, '#8FD0F5')
    if act == 14:
        for q in range(4):
            if lp(.4) * 4 < q + 1:
                x.dot(23 + q * 5, -1.5, 1.7, '#FFE9B0')
    if act == 15 and lp(.4) < .75:
        for e in (-1, 1):
            x.alpha = .6
            x.lines(((e * 20, -2), (e * 26, -2 + sin(t * 30) * 1.5)), 1.8, '#fff')
    if act == 16:
        for q in range(2):
            v = (t * .6 + q * .5) % 1
            x.alpha = (1 - v) * .6
            x.begin()
            x.arc(0, -32, 14 + v * 22, 0, 7)
            x.wide = 2
            x.ink = '#fff'
            x.stroke()
    if act == 17:
        v = lp(.7)
        if v > .55:
            x.alpha = 1 - (v - .55) / .45
            x.star(17 + (v - .55) * 22, -40 - (v - .55) * 20, 6, '#FFE066')
    if act == 18:
        v = lp(.8)
        if v < .55:
            x.alpha = 1 if v < .08 or v > .14 else .3
            x.begin()
            x.move(3, -9)
            x.line(-7, 3)
            x.line(-1, 3)
            x.line(-5, 13)
            x.line(8, -1)
            x.line(2, -1)
            x.line(6, -9)
            x.close()
            x.paint = '#FFE066'
            x.fill()
    x.restore()
    x.alpha = 1
    after(x, o, t, (41, 38, 45, 44, 39, 42, 49, 40, 48, 42)[i], i == 3, i)


def after(x, o, t, high, hearts=False, i=-1):
    """Поверх любого персонажа: мяч, ноты и буквы сна."""
    bu = t * 1.45 % 1
    if o.st == 'ball':
        b = o.y - high - 7 - 120 * bu * (1 - bu)
        x.dot(o.x, b, 6.5, '#FFF6EA')
        x.save()
        x.shift(o.x, b)
        x.turn(t * 5)
        x.begin()
        x.arc(0, 0, 6.5, -.9, .9)
        x.close()
        x.paint = AC
        x.fill()
        x.begin()
        x.arc(0, 0, 6.5, 2.24, 4.04)
        x.close()
        x.fill()
        x.restore()
    if o.st == 'dance':
        for q in range(2):
            v = (t * .7 + q * .5) % 1
            a = o.x + (-24 if q else 22) + sin(v * 6 + q) * 4
            b = o.y - 26 - v * 24
            x.alpha = sin(v * 3.1416)
            x.dot(a, b, 3, '#fff')
            x.lines(((a + 2.6, b), (a + 2.6, b - 10), (a + 7, b - 7) if q else (a + 2.6, b - 10)), 1.8, '#fff')
    x.alpha = 1
    if o.st == 'sleep' and i != 9:
        for q in range(3):
            v = (t * .5 + q / 3) % 1
            x.alpha = sin(v * 3.14)
            if hearts:
                a = o.x + 20 + v * 12
                b = o.y - 30 - v * 26
                k = 3 + v * 2.5
                x.begin()
                x.move(a, b + k)
                x.curve(a - k * 2, b - k * .4, a - k * .8, b - k * 1.8, a, b - k * .5)
                x.curve(a + k * .8, b - k * 1.8, a + k * 2, b - k * .4, a, b + k)
                x.paint = '#FF7C9E'
                x.fill()
            else:
                x.word('z', o.x + 16 + v * 13, o.y - 32 - v * 26, 9 + v * 6, '#fff', 'left', 800, 'H')
    x.alpha = 1


def fresh():
    """Добавить к десяти тех, кто описан деталями."""
    from . import five, kin, penguin, quintet
    del HEROES[FIRST:]
    HEROES.extend(kin.hero(key, kin.check(data)) for key, data in (*five.ALL, ("penguin", penguin.PENGUIN), *quintet.data()))


FIRST = len(HEROES)
fresh()
READY = len(HEROES)                             # дальше в списке стоят свои, см. own.py
