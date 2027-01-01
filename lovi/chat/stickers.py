"""Стикеры «Messenger»: 13 персонажей из Widget, по 16 на каждого. Рисуются кодом на лету, по сети идёт только «cat:3»."""
import math
import random
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen

from ..pet import body, looks, mind

PACKS = ("ball", "cat", "ghost", "heart", "cube", "mushroom", "cactus", "chick", "eye", "cloud", "bear", "viking", "bolt")
# четыре особых сценки из пяти: номера действий персонажа
SPECIAL = {"ball": (1, 2, 3, 4), "cat": (0, 1, 2, 4), "ghost": (0, 2, 3, 4), "heart": (0, 2, 3, 4), "cube": (1, 2, 3, 4),
           "mushroom": (0, 2, 3, 4), "cactus": (1, 2, 3, 4), "chick": (0, 2, 3, 4), "eye": (0, 2, 3, 4),
           "cloud": (0, 1, 2, 4), "bear": (0, 1, 3, 4), "viking": (0, 2, 3, 4), "bolt": (0, 1, 3, 4)}
# название, состояние, секунд в круге, лицо, эффект, движение, подсказывающие эмодзи
COMMON = (
    ("Радость", "dance", 1.9, "joy", None, None, "😀😃😄😁😊🙂☺🥳👋"),
    ("Смех до слёз", "idle", 1.6, "laugh", "laughtears", "shake", "😂🤣😆😅😹"),
    ("Влюблён", "idle", 2.0, "love", "hearts", "sway", "😍🥰❤♥💕💖💘💞😻"),
    ("Поцелуй", "idle", 2.0, "kiss", "kiss", "sway", "😘😗😙😚💋😽"),
    ("Плачет", "idle", 1.6, "cry", "cry", "sob", "😭😢🥲😞😔💔😿🥺"),
    ("Злится", "idle", 1.6, "angry", "angry", "shake", "😠😡🤬👿💢😤"),
    ("Шок", "idle", 1.6, "shock", "shock", "jump", "😱😮😯😲😳🤯🙀⁉‼"),
    ("Смущение", "idle", 2.0, "shy", "shy", "shrink", "🙈😳☺🥹😬😅"),
    ("Раздумье", "idle", 2.4, "think", "think", "tilt", "🤔🧐❓❔🤨😐"),
    ("Крутой", "idle", 2.0, "cool", "shine", "nod", "😎🤙👍👌🔥💪✌"),
    ("Праздник", "idle", 2.0, "party", "party", "jump", "🥳🎉🎊🎂🎁🍾🏆👏"),
    ("Сон", "sleep", 2.8, None, None, None, "😴💤🥱😪🌙🛌"),
)
# эмодзи для особых сценок: по номеру действия
SIGNS = {
    "ball": ("⚽", "🎈", "🫧🍬", "🤹", "😛😜😝🤪"), "cat": ("🛁🧼", "🔴👀🎯", "😾🐾", "🙆", "🧶🎮"),
    "ghost": ("👻🎃", "🫥", "🪽🌀", "⛓", "🔦🕯"), "heart": ("🎁💝", "😍", "💌✉📩", "💔🩹", "💘🏹"),
    "cube": ("🤸", "🧱🏗", "📋✅☑", "🎲🍀", "🖊📌🆗"), "mushroom": ("🍄✨", "🫣🙈", "💡🌟", "🌱", "🐌🤝"),
    "cactus": ("🤗🫂", "🌧☔💧", "☀🏖😌", "🎯🌵", "🎈"), "chick": ("🌾🍽😋", "🕊🚀", "🐣🥚", "🎵🎶🎤", "🐛🔍"),
    "eye": ("🌀😵", "😉", "📖📚", "🌈👓", "🔎🕵👀"), "cloud": ("⚡🌩", "🌈", "❄⛄🥶", "⛈📢", "☀🌥"),
    "bear": ("🍯😋", "🎣🐟", "🐻😌", "🦋", "🦁🗯"), "viking": ("🪓⚔", "🚣⛵", "🍗🍺🍻", "🛡✋", "🥁🎶"),
    "bolt": ("🔧🛠", "🔋⚡", "🔍📡", "🤯", "🚁📦"),
}
COUNT = len(COMMON) + 4
FPS = 12
ROOM = 64 * 1024 * 1024          # больше кадры в памяти не занимают


def hero(pack):
    return next(i for i, h in enumerate(body.HEROES) if getattr(h, "key", "") == pack)


def title(pack):
    return body.HEROES[hero(pack)].name


def spec(sid):
    """«cat:3» → (пак, номер, описание) или None, если такого нет."""
    pack, _, number = str(sid).partition(":")
    if pack not in PACKS or not number.isdigit() or not 0 <= int(number) < COUNT:
        return None
    number = int(number)
    if number < len(COMMON):
        return pack, number, COMMON[number]
    act = SPECIAL[pack][number - len(COMMON)]
    h = body.HEROES[hero(pack)]
    names = [a.get("name", "") for a in h.data["acts"]] if h.data else h.acts
    seconds = min(4.0, h.data["acts"][act]["loop"]) if h.data else 3.0
    return pack, number, (names[act], f"own{act}", seconds, None, None, None, SIGNS[pack][act])


def name(sid):
    found = spec(sid)
    return found[2][0] if found else "Стикер"


def every():
    return [f"{pack}:{i}" for pack in PACKS for i in range(COUNT)]


def plain(emoji):
    return emoji.replace("\ufe0f", "").strip()


def suggest(words, recent=(), most=12):
    """Стикеры под эмодзи в конце набранного: сначала из недавних паков, по одному с каждого пака по кругу."""
    words = "".join(c for c in plain(words) if not 0x1F3FB <= ord(c) <= 0x1F3FF)     # оттенок кожи не важен
    if len(words) != 1:                                    # только когда в поле один эмодзи, как в Telegram
        return []
    last = words[-1]
    found = {}
    for pack in PACKS:
        for i in range(COUNT):
            sid = f"{pack}:{i}"
            if last in plain(spec(sid)[2][6]):
                found.setdefault(pack, []).append(sid)
    order = [p for p in dict.fromkeys(r.partition(":")[0] for r in recent) if p in found]
    order += [p for p in PACKS if p in found and p not in order]
    out = [found[p][n] for n in range(COUNT) for p in order if n < len(found[p])]
    return out[:most]


def frames(sid):
    found = spec(sid)
    return max(1, int(round(found[2][2] * FPS))) if found else 1


_made = OrderedDict()
_used = 0
_tops = {}


def frame(sid, index, side):
    """Кадр стикера: квадрат side×side точек с белой вырубкой."""
    global _used
    key = sid, index % frames(sid), side
    image = _made.get(key)
    if image is None:
        image = _made[key] = _cut(_draw(sid, key[1], side), side)
        _used += image.sizeInBytes()
        while _used > ROOM and len(_made) > 1:
            _used -= _made.popitem(last=False)[1].sizeInBytes()
    else:
        _made.move_to_end(key)
    return image


def _figure(p, who, state, t, mood, k):
    o = mind.Mind(who, "usual", random.Random(1))
    o.x = o.y = 0.0
    o.st, o.t, o.age, o.blink, o.dir, o.gz, o.vx, o.mood = state, 9.0, t, 2.0, 1, (0, 0), 0.0, mood
    p.save()
    p.translate(118, 192)
    p.scale(k, k)
    looks.draw(p, who, o, t, "comic", max(1.0, k * p.device().width() / 240))
    p.restore()


def _top(who):
    """Где макушка у персонажа: от неё считаются шляпа, мысли и прочее над головой."""
    if who not in _tops:
        image = QImage(240, 240, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        _figure(p, who, "idle", 0.0, None, 2.75)
        p.end()
        _tops[who] = next((y for y in range(240) if any(image.pixelColor(x, y).alpha() > 120 for x in range(40, 200, 3))), 60)
    return _tops[who]


def _draw(sid, index, side):
    pack, _, (_, state, seconds, mood, effect, move, _) = spec(sid)
    who = hero(pack)
    h = body.HEROES[who]
    n = frames(sid)
    t, u = index / FPS, index / n
    eyes = h.data["eyes"]["y"] if h.data else h.e[1]
    low = (eyes + 23) * 2.75                                  # насколько лицо ниже, чем у кота
    head = _top(who) - _top(hero("cat"))
    dx = dy = rot = 0.0
    sx = sy = 1.0
    w = math.sin(u * 2 * math.pi)
    if move == "shake":
        dx = math.sin(u * 16 * math.pi) * 2.5
    elif move == "sway":
        rot = w * 5
    elif move == "sob":
        dx, sy = math.sin(u * 12 * math.pi) * 1.5, 1 - abs(math.sin(u * 4 * math.pi)) * .04
    elif move == "jump":
        j = abs(w)
        dy, sy = -j * 16, 1 + j * .05 - (1 - j) ** 6 * .1
        sx = 2 - sy
    elif move == "shrink":
        sy, sx, rot = .93 + w * .015, 1.03, w * 2.5
    elif move == "tilt":
        rot = -7 + w * 2
    elif move == "nod":
        dy, rot = abs(w) * 3, w * 3
    image = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.scale(side / 240, side / 240)
    zoom = .88 if index < 0 or int(sid.partition(":")[2]) < len(COMMON) else .66 if sid == "ghost:13" else .77
    p.translate(120, 128)
    p.scale(zoom, zoom)
    p.translate(-120, -128)
    p.translate(120 + dx, 192 + dy)
    p.rotate(rot)
    p.scale(sx, sy)
    p.translate(-120, -192)
    _figure(p, who, state, t, mood, 2.75)
    if effect:
        _effect(p, effect, u, low, head)
    p.end()
    return image


def _cut(art, side):
    """Белая вырубка по контуру, как у настоящей наклейки."""
    mask = art.createAlphaMask(Qt.ThresholdDither | Qt.ThresholdAlphaDither)   # мягкое свечение вырубку не расширяет
    mask.setColorTable([0, 0xFFFFFBF3])
    shape = mask.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    out = QImage(art.size(), QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    r = side * .027
    shade = QImage(shape)                                   # тонкая тень: на светлой переписке белый край не теряется
    s = QPainter(shade)
    s.setCompositionMode(QPainter.CompositionMode_SourceIn)
    s.fillRect(shade.rect(), QColor(40, 24, 10, 14))
    s.end()
    for i in range(12):
        a = i * math.pi / 6
        p.drawImage(QPointF(math.cos(a) * (r + side * .008), math.sin(a) * (r + side * .008) + side * .012), shade)
    for reach, steps in ((r, 24), (r * .5, 12)):
        for i in range(steps):
            a = i * 2 * math.pi / steps
            p.drawImage(QPointF(math.cos(a) * reach, math.sin(a) * reach), shape)
    p.drawImage(0, 0, art)
    p.end()
    return out


def _blob(p, path, fill, edge="#FFF9EF", wide=5):
    p.setPen(QPen(QColor(edge), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(fill))
    p.drawPath(path)


def _heart(p, x, y, s, a=1.0):
    path = QPainterPath(QPointF(x, y + s))
    path.cubicTo(x - s * 1.6, y - s * .2, x - s * .6, y - s * 1.3, x, y - s * .35)
    path.cubicTo(x + s * .6, y - s * 1.3, x + s * 1.6, y - s * .2, x, y + s)
    p.setOpacity(max(0.0, min(1.0, a)))
    _blob(p, path, "#F2386B")
    p.setOpacity(1)


def _drop(p, x, y, s, a=1.0):
    d = QPainterPath(QPointF(x, y - s * 1.6))
    d.cubicTo(x + s * .4, y - s * .6, x + s, y - s * .4, x + s, y + s * .1)
    d.arcTo(x - s, y - s * .9, s * 2, s * 2, 0, -180)
    d.cubicTo(x - s, y - s * .4, x - s * .4, y - s * .6, x, y - s * 1.6)
    p.setOpacity(max(0.0, min(1.0, a)))
    _blob(p, d, "#58B7F5", wide=3)
    p.setOpacity(1)


def _stroke(p, a, b, colour, wide):
    p.setPen(QPen(QColor(colour), wide, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(*a), QPointF(*b))


def _star(p, x, y, r, colour):
    s = QPainterPath()
    for i in range(8):
        a, q = i * math.pi / 4, r if i % 2 == 0 else r * .36
        point = QPointF(x + math.cos(a) * q, y + math.sin(a) * q)
        s.lineTo(point) if i else s.moveTo(point)
    s.closeSubpath()
    _blob(p, s, colour, wide=3)


def _dot(p, x, y, rx, ry, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(colour if isinstance(colour, QColor) else QColor(colour))
    p.drawEllipse(QPointF(x, y), rx, ry)


def _effect(p, kind, u, low, head):
    """Слёзы, сердечки и прочее. low — сдвиг до лица, head — до макушки (относительно кота)."""
    pi, sin, cos = math.pi, math.sin, math.cos
    p.save()
    if kind in ("laughtears", "cry", "kiss", "shy", "shine"):
        p.translate(0, low)
    elif kind in ("angry", "shock", "think", "party"):
        p.translate(0, max(-12, head))
    if kind == "laughtears":
        for s in (-1, 1):
            for n in range(2):
                v = (u * 2 + n / 2) % 1
                _drop(p, 121 + s * (44 + v * 36), 124 - sin(v * pi) * 22 + v * 20, 6.5, 1 - v * .6)
    elif kind == "cry":
        for s in (-1, 1):
            x = 121 + s * 21
            stream = QPainterPath(QPointF(x - 5, 134))
            stream.cubicTo(x + s * 10, 152, x + s * 14, 166, x + s * 15, 182)
            stream.lineTo(x + s * 27, 182)
            stream.cubicTo(x + s * 25, 160, x + s * 18, 142, x + 5, 134)
            stream.closeSubpath()
            p.setOpacity(.92)
            _blob(p, stream, "#6CC4F8", wide=2)
            p.setOpacity(1)
            for n in range(2):
                v = (u * 2 + n / 2) % 1
                _drop(p, x + s * (24 + v * 28), 178 - sin(v * pi) * 26 + v * 16, 5.5, 1 - v)
    elif kind == "hearts":
        for n in range(4):
            v = (u + n / 4) % 1
            _heart(p, 38 + n * 55 + sin(v * 6.28) * 6, 112 - v * 84, 10 + n % 2 * 3, sin(v * pi))
    elif kind == "kiss":
        for n in range(2):
            v = (u + n / 2) % 1
            _heart(p, 140 + v * 68, 146 - v * 92 + sin(v * 9) * 7, 6 + v * 12, (1 - v) * 2.5)
    elif kind == "angry":
        j = sin(u * 37.7) * 2
        for a in range(4):
            d = cos(a * pi / 2 + pi / 4), sin(a * pi / 2 + pi / 4)
            for wide, colour in ((9, "#FFF9EF"), (5, "#E5484D")):
                _stroke(p, (190 + j + d[0] * 6, 58 + d[1] * 6), (190 + j + d[0] * 17, 58 + d[1] * 17), colour, wide)
        for n in range(2):
            v = (u * 2 + n / 2) % 1
            for s in (-1, 1):
                p.setOpacity(1 - v)
                _dot(p, 121 + s * (56 + v * 30), 70 - v * 30, 5 + v * 9, 5 + v * 9, "#D9D4CD")
                p.setOpacity(1)
    elif kind == "shock":
        g = 1 + max(0, sin(u * 4 * pi)) * .15
        for x, y, ax, ay in ((46, 66, -12, -13), (32, 100, -19, -3), (196, 66, 12, -13), (210, 100, 19, -3)):
            for wide, colour in ((10, "#FFF9EF"), (5.5, "#FFB020")):
                _stroke(p, (x, y), (x + ax * g, y + ay * g), colour, wide)
    elif kind == "shy":
        for s in (-1, 1):
            _dot(p, 121 + s * 40, 143, 13, 7, QColor(255, 80, 120, 150))
            for n in (-1, 0, 1):
                _stroke(p, (121 + s * 40 + n * 7 + 2, 139), (121 + s * 40 + n * 7 - 2, 147), "#D92D5E", 2.2)
        _drop(p, 188, 82 + u * 14, 8, 1 - max(0, u - .7) * 3)
    elif kind == "think":
        for n, (x, y, r) in enumerate(((180, 84, 5), (193, 66, 8))):
            if u > .12 * n + .05:
                p.setPen(QPen(QColor("#2B1B22"), 2.5))
                p.setBrush(QColor("#FFF9EF"))
                p.drawEllipse(QPointF(x, y), r, r)
        if u > .3:
            p.setPen(QPen(QColor("#2B1B22"), 3))
            p.setBrush(QColor("#FFF9EF"))
            p.drawEllipse(QPointF(192, 36), 24, 21)
            for n in range(3):
                _dot(p, 180 + n * 12, 36 - max(0, sin(u * 4 * pi - n)) * 6, 4, 4, "#2B1B22")
    elif kind == "shine":
        for x, y, off in ((188, 104, 0), (52, 76, .5)):
            r = max(0, sin((u + off) * 2 * pi)) * 17
            if r > 3:
                _star(p, x, y, r, "#FFD23F")
    elif kind == "party":
        hat = QPainterPath(QPointF(96, 86))
        hat.lineTo(132, 30)
        hat.lineTo(150, 90)
        hat.quadTo(122, 78, 96, 86)
        _blob(p, hat, "#7C6CF2", wide=4)
        _stroke(p, (108, 70), (140, 60), "#FFD23F", 5)
        _star(p, 132, 28, 11 + sin(u * 4 * pi) * 2, "#FF6B4A")
        rnd = random.Random(4)
        for n in range(16):
            x0 = rnd.uniform(18, 222)
            v = (u + rnd.random()) % 1
            p.save()
            p.translate(x0 + sin(v * 9 + n) * 8, 18 + v * 185)
            p.rotate(v * 540 + n * 40)
            p.setOpacity(min(1.0, (1 - v) * 3))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(("#FF6B4A", "#FFD23F", "#4FC3B0", "#F2386B", "#58B7F5")[n % 5]))
            p.drawRoundedRect(QRectF(-5, -3, 10, 6), 2, 2)
            p.restore()
    p.restore()
