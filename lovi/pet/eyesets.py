"""Ещё семь лиц поверх faces: глаза и рот рисуются по тем же Face и Eye, поэтому подходят всем персонажам."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QLinearGradient, QPainterPath

from .faces import _curve, _fill, _lines, _oval, _quad, _shut, _soft, _stroke, mix, tone

DEEP = "#1b0f1e"
def disc(x, y, a, b=None):
    s = QPainterPath(); s.addEllipse(QPointF(x, y), a, a if b is None else b); return s
def poly(*pts):
    s = QPainterPath(QPointF(*pts[0]))
    for q in pts[1:]: s.lineTo(*q)
    s.closeSubpath(); return s
def grad(y0, y1, *cols):
    g = QLinearGradient(0, y0, 0, y1)
    for i, c in enumerate(cols): g.setColorAt(i / (len(cols) - 1), tone(c))
    return g
def clip(p, shape):
    p.save()
    p.setClipPath(shape, Qt.IntersectClip)


def closed(f):
    return f.mood in ("shut", "pain") or f.blink < .5


def heart(x, y, r):
    s = QPainterPath(QPointF(x, y + r))
    s.cubicTo(x - r * 1.9, y - r * .1, x - r * .9, y - r * 1.5, x, y - r * .5)
    s.cubicTo(x + r * .9, y - r * 1.5, x + r * 1.9, y - r * .1, x, y + r); return s
def star4(x, y, r, k=.24):
    s = QPainterPath(QPointF(x, y - r))
    for c, q in (((1, -1), (r, 0)), ((1, 1), (0, r)), ((-1, 1), (-r, 0)), ((-1, -1), (0, -r))):
        s.quadTo(x + c[0] * r * k, y + c[1] * r * k, x + q[0], y + q[1])
    return s


# --- общий рот ---
def mouth(p, f, ink=None, wide=1.15):
    if not f.mouth or f.mood == "shut": return
    x, y, w, flat = f.mouth; ink = ink or f.ink
    if f.mood == "wow": return _fill(p, disc(x, y + .5, w * .55, w * .75), "#4e0f26")
    if f.mood == "happy":
        s = QPainterPath(QPointF(x - w * 1.1, y - .8)); s.quadTo(x, y, x + w * 1.1, y - .8); s.cubicTo(x + w * .8, y + 3.6, x - w * .8, y + 3.6, x - w * 1.1, y - .8)
        _fill(p, s, "#4e0f26"); clip(p, s); _oval(p, x, y + 2.6, w * .7, 1.3, "#ff7d8c"); p.restore(); return _stroke(p, s, ink, .5)
    bend = -1 if f.mood in ("angry", "pain") else .4 if flat else 1.7
    _quad(p, (x - w, y), (x, y + bend), (x + w, y), wide, ink)

def brows(p, f, e, lift=3.0, wide=1.3, col=None):
    by = e.y - e.b - lift
    if f.mood == "angry": _lines(p, ((e.x - e.side * e.a, by + 2), (e.x + e.side * e.a, by - .4)), wide + .3, col or f.brow)
    elif f.mood == "wow": _quad(p, (e.x - e.a, by - 1), (e.x, by - 3.2), (e.x + e.a, by - 1), wide, col or f.brow)

# --- 1. Карамель ---
def candy(p, f, e):
    a, b = e.a * 1.3, e.b * 1.2; x, y = e.x, e.y
    _fill(p, disc(x, y, a, b), grad(y - b, y + b, "#160a1c", mix(f.iris, "#1b0f1e", .45), mix(f.iris, "#ffffff", .5)))
    clip(p, disc(x, y, a, b)); _oval(p, x + f.dx * .25, y - .3 + f.dy * .2, a * .5, b * .5, "#120717")
    _soft(p, x, y + b * .72, a * .9, b * .34, "#ffffff", .75); p.restore()
    _oval(p, x + a * .3 * -e.side * -1, y - b * .42, a * .34, b * .3, "#ffffff")
    _oval(p, x - a * .34, y + b * .3, a * .16, a * .16, "#ffffff")
    p.save(); p.translate(x, y); _fill(p, star4(a * .45, b * .28, a * .26), "#ffffff"); p.restore()
    _curve(p, (x - e.side * a, y - b * .45), (x - e.side * a * .5, y - b * 1.25), (x + e.side * a * .5, y - b * 1.25), (x + e.side * a * 1.12, y - b * .5), 1.7, DEEP)
    for k, q in ((1.12, -.95), (1.28, -.6)): _lines(p, ((x + e.side * a * .92, y - b * .55), (x + e.side * a * k * 1.08, y + b * q)), .9, DEEP)

# --- 2. Пуговки ---
def button(p, f, e):
    r = e.a * 1.22; x, y = e.x, e.y
    _oval(p, x + .4, y + .8, r, r, tone("#2a1030", .28))
    _fill(p, disc(x, y, r), grad(y - r, y + r, "#5b4a63", "#241a2a"))
    _stroke(p, disc(x, y, r * .72), tone("#ffffff", .22), .7)
    for i in (-1, 1):
        for j in (-1, 1): _oval(p, x + i * r * .24, y + j * r * .24, r * .12, r * .12, "#0c0610")
    _lines(p, ((x - r * .24, y - r * .24), (x + r * .24, y + r * .24)), .8, "#f4d8a6"); _lines(p, ((x + r * .24, y - r * .24), (x - r * .24, y + r * .24)), .8, "#f4d8a6")
    _quad(p, (x - r * .55, y - r * .55), (x, y - r * .95), (x + r * .55, y - r * .55), .8, tone("#ffffff", .5))
def stitched(p, f):
    if not f.mouth or f.mood == "shut": return
    x, y, w, _ = f.mouth; up = -1.2 if f.mood in ("angry", "pain") else 2.6 if f.mood == "happy" else 1.6
    w *= 1.25
    _quad(p, (x - w, y), (x, y + up), (x + w, y), .9, f.ink)
    for t in (.14, .38, .62, .86):
        qx, qy = x - w + 2 * w * t, y + 2 * t * (1 - t) * up
        _lines(p, ((qx, qy - 1.2), (qx, qy + 1.2)), .7, f.ink)

# --- 3. Звездочёт ---
def stars(p, f, e):
    a, b = e.a * 1.22, e.b * 1.14; x, y = e.x, e.y
    _fill(p, disc(x, y, a, b), grad(y - b, y + b, "#0d0a2b", "#2b2a78", mix(f.iris, "#8fd8ff", .5)))
    k = 1.2 if f.mood in ("wow", "happy") else 1.0
    _fill(p, star4(x + f.dx * .3, y + f.dy * .25, a * .86 * k), "#fff3a6")
    _fill(p, star4(x + f.dx * .3, y + f.dy * .25, a * .4 * k), "#ffffff")
    _oval(p, x - a * .45, y - b * .5, .8, .8, "#ffffff"); _oval(p, x + a * .5, y + b * .42, .55, .55, "#ffffff")
    _stroke(p, disc(x, y, a, b), DEEP, .8); brows(p, f, e)

# --- 4. Сердечки ---
def hearts(p, f, e):
    r = e.a * 1.3 * (1.18 if f.mood in ("wow", "happy") else 1.0); x, y = e.x + f.dx * .3, e.y + f.dy * .25
    s = heart(x, y, r)
    _fill(p, s, grad(y - r, y + r, "#ff86ad", "#e8295f", "#8f1140"))
    _oval(p, x - r * .48, y - r * .38, r * .3, r * .24, "#ffffff"); _oval(p, x + r * .45, y - r * .2, r * .13, r * .13, tone("#ffffff", .9))
    _stroke(p, s, "#5a0f2c", .8); brows(p, f, e, 3.4)

# --- 6. Визор ---
def visor(p, f):
    mid = sum(e.x for e in f.eyes) / len(f.eyes); y = sum(e.y for e in f.eyes) / len(f.eyes); b = max(e.b for e in f.eyes)
    half = max(abs(e.x - mid) for e in f.eyes) + max(e.a for e in f.eyes) * 2.1
    s = QPainterPath(); s.addRoundedRect(QRectF(mid - half, y - b * 1.5, half * 2, b * 2.9), b * 1.2, b * 1.2)
    _fill(p, s, grad(y - b * 1.5, y + b * 1.4, "#263048", "#05070d")); _stroke(p, s, "#9fb4d8", 1)
    _quad(p, (mid - half + 2.6, y - b * .7), (mid - half + 3.4, y - b * 1.2), (mid - half * .4, y - b * 1.2), .9, tone("#ffffff", .5))
def led(p, col, rect, r):
    x, y, w, h = rect
    _soft(p, x + w / 2, y + h / 2, w * 1.3, h * .9, col, .45)
    s = QPainterPath(); s.addRoundedRect(QRectF(x, y, w, h), r, r); _fill(p, s, col)
def screen(p, f, small):
    visor(p, f)
    col = "#ff6b6b" if f.mood == "angry" else "#6dffd8"
    for e in f.eyes:
        x, y, a, b = e.x + f.dx * .4, e.y + f.dy * .3, e.a, e.b
        if f.mood == "happy": _quad(p, (x - a * 1.1, y + 1.4), (x, y - 3.4), (x + a * 1.1, y + 1.4), 2.2, col)
        elif f.mood == "pain": _lines(p, ((x + e.side * a, y - 2.4), (x - e.side * a * .6, y), (x + e.side * a, y + 2.4)), 1.8, col)
        elif closed(f) or f.mood == "sleepy": led(p, col, (x - a, y - .7, a * 2, 1.4), .7)
        elif f.mood == "wow": _stroke(p, disc(x, y, a * 1.05, b * .95), col, 1.8)
        elif f.mood == "angry": _fill(p, poly((x - a * e.side, y - .2), (x + a * e.side, y - b * .7), (x + a * e.side, y + b * .7), (x - a * e.side, y + b * .7)), col)
        else: led(p, col, (x - a * .85, y - b * .85, a * 1.7, b * 1.7), a * .6)
    mouth(p, f)

# --- 8. Ретро 30-х ---
def retro(p, f, e):
    a, b = e.a * 1.12, e.b * 1.45; x, y = e.x - e.side * e.a * .12, e.y - e.b * .2
    _fill(p, disc(x, y, a, b), "#fffdf4"); _stroke(p, disc(x, y, a, b), DEEP, 1)
    px, py, r, q = x + f.dx * .6 - e.side * a * .06, y + b * .28 + f.dy * .5, a * (.82 if f.mood == "wow" else .66), b * (.62 if f.mood == "wow" else .55)
    pie = QPainterPath(QPointF(px, py)); pie.arcTo(QRectF(px - r, py - q, r * 2, q * 2), 70, 312); pie.closeSubpath()
    _fill(p, pie, DEEP)
    if f.mood == "angry": _lines(p, ((x - e.side * a * 1.3, y - b * .5), (x + e.side * a * 1.3, y - b * 1.05)), 2.2, DEEP)
    if f.mood == "sleepy": _fill(p, poly((x - a - 1, y - b - 1), (x + a + 1, y - b - 1), (x + a + 1, y + b * .2), (x - a - 1, y + b * .2)), e.skin)

# --- 9. Вертушки ---
def googly(p, f, e):
    r = e.a * (1.5 if e.side < 0 else 1.28); x, y = e.x, e.y - (.8 if e.side < 0 else 0)
    _oval(p, x + .3, y + .7, r, r, tone("#2a1030", .25))
    _fill(p, disc(x, y, r), "#ffffff"); _stroke(p, disc(x, y, r), DEEP, .9)
    q = r * .5
    px = x + max(-1, min(1, f.dx / 2.4 - e.side * .3)) * (r - q - .5); py = y + max(-1, min(1, f.dy / 2 + (-.6 if f.mood in ("wow", "happy") else .75))) * (r - q - .5)
    _oval(p, px, py, q, q, DEEP); _oval(p, px - q * .34, py - q * .38, q * .3, q * .3, "#ffffff")
    _quad(p, (x - r * .7, y - r * .45), (x - r * .1, y - r * .95), (x + r * .55, y - r * .62), .7, tone("#9fb8ff", .7))
    brows(p, f, e, r - e.b + 2)

def blank(p, f, small):
    pass


def face_of(eye, mouth_fn=mouth, arcs=True, lids=True):
    """Слой лица: закрытые и радостные глаза дугами (arcs), сонные прикрывает веко (lids)."""
    def draw(p, f, small):
        for e in f.eyes:
            if closed(f) or arcs and f.mood == "happy":
                _shut(p, f, e.x, e.y, e.a * 1.15, e.side, 1.6)
                continue
            eye(p, f, e)
            if lids and f.mood == "sleepy":
                r = max(e.a, e.b) * 1.5
                _fill(p, poly((e.x - r, e.y - r * 1.4), (e.x + r, e.y - r * 1.4), (e.x + r, e.y - e.b * .05), (e.x - r, e.y - e.b * .05)), e.skin)
                _lines(p, ((e.x - e.a * 1.35, e.y), (e.x + e.a * 1.35, e.y)), 1.1, f.ink)
        mouth_fn(p, f)
    return draw


KINDS = (("candy", "Карамель"), ("button", "Пуговки"), ("stars", "Звездочёт"), ("hearts", "Сердечки"), ("visor", "Визор"), ("retro", "Ретро"), ("googly", "Вертушки"))
LAYERS = {
    "candy": (blank, face_of(candy)),
    "button": (blank, face_of(button, stitched, arcs=False)),
    "stars": (blank, face_of(stars)),
    "hearts": (blank, face_of(hearts, arcs=False)),
    "visor": (blank, screen),
    "retro": (blank, face_of(retro, lids=False)),                # у ретро и вертушек веко своё или его нет
    "googly": (blank, face_of(googly, arcs=False, lids=False)),
}
