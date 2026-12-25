"""Придуманные снимки листов на столе с точной разметкой углов."""
import glob, math, subprocess
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont
cv2.setNumThreads(1)
W, H, IW, IH = 192, 256, 168, 224            # вход сети и место кадра в нём
PX, PY = (W - IW) // 2, (H - IH) // 2
SW, SH = 336, 448                            # холст, на котором рисуем

def noise(r, w, h, cell):
    a = r.normal(0, 1, (max(2, int(h / cell) + 2), max(2, int(w / cell) + 2))).astype(np.float32)
    return cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC)

def textures(r, n=140):
    out = []
    import skimage
    try:
        from skimage import data as d
        for name in ("astronaut", "chelsea", "coffee", "rocket", "brick", "grass", "gravel", "camera", "page", "coins"):
            try: im = getattr(d, name)()
            except Exception: continue
            if im.ndim == 2: im = np.stack([im] * 3, -1)
            out.append(cv2.resize(im[..., :3], (560, 560)))
    except Exception: pass
    real = len(out)
    while len(out) < n:
        kind, s = r.integers(0, 7), 560
        base = np.ones((s, s, 1), np.float32)
        if kind == 0:                         # дерево
            y = np.linspace(0, 1, s)[:, None] * np.ones((1, s)); x = y.T
            v = np.sin((x * r.uniform(8, 40) + noise(r, s, s, 160) * r.uniform(.3, 2)) * 6.28) * .5 + noise(r, s, s, 3) * .15
            v = cv2.blur(v.astype(np.float32), (1, 25)) * r.uniform(.05, .3)
            if r.random() < .5:
                for k in r.integers(0, s, r.integers(2, 6)): v[:, k:k + 2] -= .35
        elif kind == 1: v = noise(r, s, s, r.uniform(1.5, 5)) * r.uniform(.01, .06)
        elif kind == 2:                       # мрамор
            v = -np.abs(noise(r, s, s, 90) + .5 * noise(r, s, s, 30)); v = np.exp(v * 9) * -r.uniform(.1, .4)
        elif kind == 3:                       # ткань и клетка
            t = np.arange(s); p = r.uniform(4, 60)
            v = (np.sin(t / p * 6.28)[:, None] * .5 + np.sin(t / p * 6.28)[None] * .5) * r.uniform(.03, .3)
            if r.random() < .5: v = np.sign(v) * r.uniform(.05, .3)
        elif kind == 4: v = noise(r, s, s, 60) * .05 + noise(r, s, s, 8) * .04
        elif kind == 5:                       # плитка
            v = noise(r, s, s, 40) * .03; p = int(r.integers(70, 260)); o = r.integers(0, p)
            for k in range(o, s, p): v[k:k + 3] -= .25; v[:, k:k + 3] -= .25
        else: v = np.zeros((s, s))
        out.append(np.clip(200 * (1 + np.asarray(v, np.float32)[..., None] * base) * r.uniform(.9, 1.1, 3), 0, 255).astype(np.uint8))
    return out, real

def fonts():
    a = subprocess.run(["fc-list", ":lang=ru", "file"], capture_output=True, text=True).stdout.splitlines()
    return [x.split(":")[0].strip() for x in a if x.split(":")[0].strip().endswith((".ttf", ".otf"))]

def pages(r, tex, n=220):
    out, F = [], fonts(); L = "оеаинтсрвлкмдпуяыьгзбчйхжшюцщ"
    for _ in range(n):
        w, h = 420, 594
        im = Image.new("RGB", (w, h), "white"); p = ImageDraw.Draw(im); m = int(r.uniform(.05, .14) * w)
        kind = r.random(); y = m
        if kind < .06: out.append(np.asarray(im)); continue
        ink = tuple(int(v) for v in r.integers(0, 90, 3)) if r.random() < .3 else (int(r.integers(10, 70)),) * 3
        while y < h - m:
            k = r.random()
            if kind < .22:                    # ноты
                for s in range(2):
                    for i in range(5): p.line((m, y + i * 4, w - m, y + i * 4), fill=ink)
                    for x in range(m + 12, w - m, int(r.integers(9, 22))):
                        q = y + int(r.integers(-3, 18)); p.ellipse((x, q, x + 5, q + 4), fill=ink); p.line((x + 5, q + 2, x + 5, q - 12), fill=ink)
                    y += 34
                y += int(r.integers(8, 26)); continue
            if k < .72:
                f = ImageFont.truetype(F[r.integers(len(F))], int(r.choice([7, 8, 9, 10, 12, 18, 26], p=[.2, .22, .2, .16, .12, .07, .03])))
                for _ in range(int(r.integers(1, 9))):
                    t = " ".join("".join(L[r.integers(len(L))] for _ in range(r.integers(1, 11))) for _ in range(16))
                    while f.getlength(t) > w - 2 * m: t = t[:-3]
                    if r.random() < .25: t = t[:int(len(t) * r.random())]
                    p.text((m, y), t, font=f, fill=ink); y += int(f.size * 1.35)
                    if y > h - m: break
                y += int(r.integers(2, 26))
            elif k < .86:                     # таблица
                rows, cols, rh = int(r.integers(2, 10)), int(r.integers(2, 6)), int(r.integers(10, 30))
                for i in range(rows):
                    if y > h - m: break
                    for c in range(cols):
                        a, b = m + (w - 2 * m) * c // cols, m + (w - 2 * m) * (c + 1) // cols
                        p.rectangle((a, y, b, y + rh), outline=ink, fill=(215, 215, 220) if i == 0 and r.random() < .3 else None)
                        p.line((a + 4, y + rh // 2, a + 4 + int((b - a - 8) * r.random()), y + rh // 2), fill=ink, width=2)
                    y += rh
                y += 12
            elif k < .96:                     # картинка или цветная плашка
                ph = int(r.integers(40, 230)); a = m if r.random() < .7 else 0; b = w - a
                ph = min(ph, h - y - 8)
                if ph > 20:
                    t = tex[r.integers(len(tex))]; bit = cv2.resize(t[:300, :400], (b - a, ph)).astype(np.float32) * r.uniform(.2, 1.1, 3)
                    im.paste(Image.fromarray(np.clip(bit, 0, 255).astype(np.uint8)), (a, y))
                y += ph + 10
            else: y += int(r.integers(30, 160))
        out.append(np.asarray(im))
    return out

def order(q):
    c = q.mean(0); q = q[np.argsort(np.arctan2(q[:, 1] - c[1], q[:, 0] - c[0]))]
    return np.roll(q, -int(np.argmin(q.sum(1))), 0)

def pose(r, fill, tame=False):
    """Лист в пространстве → четыре угла на холсте."""
    asp = r.choice([.707, .707, .707, .773, .65, 1.0, .45, 1.414, .63])
    a = np.array([[-asp, -1], [asp, -1], [asp, 1], [-asp, 1]]) / math.sqrt(asp)
    rz = r.normal(0, 7) if r.random() < .75 else r.uniform(-40, 40)
    rx, ry = np.clip(r.normal(0, 14), -42, 42), np.clip(r.normal(0, 8), -30, 30)
    rz, rx, ry = np.radians([rz, rx, ry])
    c, s = math.cos(rz), math.sin(rz); p = a @ np.array([[c, s], [-s, c]])
    z = p[:, 1] * math.sin(rx) + p[:, 0] * math.sin(ry); p = p * [math.cos(ry), math.cos(rx)]
    p = p / (1 + z / r.uniform(3.2, 7))[:, None]
    lo, hi = p.min(0), p.max(0); k = min(SW / (hi[0] - lo[0]), SH / (hi[1] - lo[1])) * fill
    p = (p - (lo + hi) / 2) * k; room = np.maximum(6, (np.array([SW, SH]) - (hi - lo) * k) / 2)
    return p + [SW / 2, SH / 2] + room * np.clip(r.normal(0, .42, 2), -1.15, 1.15)

def poly(q, soft=0):
    m = np.zeros((SH, SW), np.uint8); cv2.fillPoly(m, [np.round(q * 16).astype(np.int32)], 255, cv2.LINE_AA, 4)
    return cv2.GaussianBlur(m, (0, 0), soft) if soft else m

def lay(img, r, page, q, tint, shade):
    """Положить лист: тень, бумага, волна бумаги."""
    if shade > .01:
        d = r.normal(0, 3.5, 2); far = poly(q + d, r.uniform(1, 6)).astype(np.float32)[..., None] / 255
        img *= 1 - shade * far
        if r.random() < .6: img *= 1 - .5 * shade * (poly(q + d * .2, 1.0).astype(np.float32)[..., None] / 255)
    h, w = page.shape[:2]
    side = q if r.random() < .93 else np.roll(q, 1, 0)
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(side))
    top = cv2.warpPerspective(page, M, (SW, SH), flags=cv2.INTER_AREA if False else cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32) / 255 * tint
    if r.random() < .5: top *= (1 + noise(r, SW, SH, r.uniform(60, 200)) * r.uniform(0, .05))[..., None]
    if r.random() < .15:                    # сгиб поперёк листа
        t = r.uniform(.2, .8); m = poly(np.array([q[0], q[1], q[1] + (q[2] - q[1]) * t, q[0] + (q[3] - q[0]) * t]), .8).astype(np.float32)[..., None] / 255
        top *= 1 + (m - .5) * r.uniform(-.14, .14)
    m = poly(q).astype(np.float32)[..., None] / 255
    img *= 1 - m; img += top * m
    return m

class Maker:
    def __init__(self, seed):
        self.r = r = np.random.default_rng(seed)
        self.tex, self.real = textures(r); self.pages = pages(r, self.tex)
    def ground(self):
        r = self.r; t = self.tex[r.integers(self.real if r.random() < .14 else len(self.tex))]
        k, a = r.uniform(.7, 1.7), r.uniform(0, 360)
        M = cv2.getRotationMatrix2D((280, 280), a if r.random() < .5 else r.choice([0, 90]), k); M[:, 2] += [SW / 2 - 280, SH / 2 - 280]
        g = cv2.warpAffine(t, M, (SW, SH), borderMode=cv2.BORDER_REFLECT).astype(np.float32) / 200
        u = r.random()
        if u < .5: c = r.uniform(190, 245) * r.uniform([.95, .93, .8], [1.02, 1.0, 1.02])        # светлый стол
        elif u < .75: c = r.uniform(110, 210) * np.array([1.05, r.uniform(.75, .95), r.uniform(.45, .8)])
        elif u < .9: c = np.full(3, r.uniform(15, 110)) * r.uniform(.8, 1.2, 3)
        else: c = r.uniform(30, 240, 3)
        return g * c, c
    def clutter(self, img, keep):
        r = self.r
        for _ in range(r.integers(0, 6)):
            if r.random() < .5: at = np.array([r.uniform(-.05, 1.05) * SW, r.choice([r.uniform(-.05, .15), r.uniform(.85, 1.05)]) * SH])
            else: at = np.array([r.choice([r.uniform(-.05, .15), r.uniform(.85, 1.05)]) * SW, r.uniform(-.05, 1.05) * SH])
            size = r.uniform(12, 110); a = r.uniform(0, 3.14); b = size * r.uniform(.15, 1)
            q = np.array([[-size, -b], [size, -b], [size, b], [-size, b]]) @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]) + at
            col = r.uniform(5, 70, 3) if r.random() < .5 else r.uniform(20, 250, 3)
            if r.random() < .25:
                m = np.zeros((SH, SW), np.uint8); cv2.ellipse(m, tuple(int(v) for v in at), (int(size * .7), int(max(6, b * .7))), math.degrees(a), 0, 360, 255, -1, cv2.LINE_AA)
            else: m = poly(q)
            sh = cv2.GaussianBlur(m, (0, 0), 4).astype(np.float32)[..., None] / 255
            img *= 1 - .3 * sh * r.random()
            m = m.astype(np.float32)[..., None] / 255; img *= 1 - m; img += m * col
        for _ in range(r.integers(0, 3)):    # провод, ручка, край стола
            p = r.uniform([0, 0], [SW, SH], (2, 2)); cv2.line(img, tuple(int(v) for v in p[0]), tuple(int(v) for v in p[1]), tuple(float(v) for v in r.uniform(10, 240, 3)), int(r.integers(1, 7)), cv2.LINE_AA)
    def one(self):
        r = self.r; img, c = self.ground(); there = r.random() > .1
        if r.random() < .55: self.clutter(img, None)
        shade = r.uniform(0, .5) ** 1.3 if r.random() < .85 else 0
        paper = r.uniform(205, 250) * r.uniform([.95, .96, .9], [1.0, 1.01, 1.05])
        if r.random() < .4 and c.min() > 120: paper = c * r.uniform(.94, 1.12) * r.uniform(.97, 1.03, 3)      # почти сливается
        if r.random() < .08: paper = r.uniform(90, 250, 3)
        paper = np.minimum(paper, 253)
        whole, near = True, None
        q = pose(r, r.uniform(.5, 1.02) if r.random() < .8 else r.uniform(.35, 1.2))
        if not there: q = None
        if r.random() < .22:                   # соседние листы: видны куском и не главные
            for _ in range(r.integers(1, 3)):
                o = pose(r, r.uniform(.5, .95)); push = r.choice([-1, 1]) * r.uniform(.72, 1.0)
                o = o + ([push * SW, r.normal(0, 40)] if r.random() < .6 else [r.normal(0, 40), push * SH])
                lay(img, r, self.pages[r.integers(len(self.pages))], o, paper * r.uniform(.9, 1.03), shade)
        if q is not None:
            if r.random() < .3:                # стопка под листом
                for _ in range(r.integers(1, 5)):
                    a = np.radians(r.normal(0, 1.6)); m = q.mean(0); size = np.linalg.norm(q[2] - q[0])
                    o = (q - m) @ np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]]) + m + r.normal(0, .017, 2) * size
                    lay(img, r, self.pages[r.integers(len(self.pages))], o, paper * r.uniform(.9, 1.03), shade * r.uniform(.2, 1))
            m = lay(img, r, self.pages[r.integers(len(self.pages))], q, paper, shade)
            if r.random() < .35:               # тонкий блик или тень по кромке
                cv2.polylines(img, [np.round(q * 16).astype(np.int32)], True, tuple(float(v) for v in paper * r.uniform(.72, 1.06)), 1, cv2.LINE_AA, 4)
            if r.random() < .13:               # пальцы
                i = r.integers(4); t = r.uniform(.1, .9); at = q[i] + (q[(i + 1) % 4] - q[i]) * t; out = at - q.mean(0); a = math.degrees(math.atan2(out[1], out[0])) + r.normal(0, 25)
                skin = np.array([r.uniform(150, 230), r.uniform(110, 180), r.uniform(85, 150)])
                for f in range(r.integers(1, 4)):
                    b = at + r.normal(0, 14, 2) + out / np.linalg.norm(out) * 34; mm = np.zeros((SH, SW), np.uint8)
                    cv2.ellipse(mm, tuple(int(v) for v in b), (int(r.uniform(38, 60)), int(r.uniform(9, 16))), a, 0, 360, 255, -1, cv2.LINE_AA)
                    mm = mm.astype(np.float32)[..., None] / 255; img *= 1 - mm; img += mm * skin
            mask = m[..., 0]
        else: mask = np.zeros((SH, SW), np.float32)
        yy, xx = np.mgrid[:SH, :SW].astype(np.float32)
        light = np.ones((SH, SW), np.float32)
        if r.random() < .5:                    # фонарик пятном
            x, y, s = r.normal(SW / 2, 60), r.normal(SH / 2, 80), r.uniform(110, 320)
            spot = np.exp(-((xx - x) ** 2 + (yy - y) ** 2) / (2 * s * s)); light = light * (r.uniform(.25, .7) + spot * r.uniform(.4, 1.0))
        if r.random() < .6:
            a = r.uniform(0, 6.28); light = light * (1 + r.uniform(0, .45) * ((xx / SW - .5) * math.cos(a) + (yy / SH - .5) * math.sin(a)) * 2)
        if r.random() < .3:                    # тень руки или телефона
            m = poly(pose(r, r.uniform(.4, 1.1)) + r.normal(0, 130, 2), r.uniform(2, 28)).astype(np.float32) / 255; light = light * (1 - m * r.uniform(.1, .5))
        if r.random() < .3: light = light * (1 + noise(r, SW, SH, 150) * .08)
        img = img * light[..., None] * r.uniform(.92, 1.08, 3) * (r.uniform(.75, 1.12) if r.random() < .8 else r.uniform(.35, .7))
        if r.random() < .3: img = 255 * (np.clip(img, 0, 255) / 255) ** r.uniform(.7, 1.4)
        if q is not None and r.random() < .4:  # бумага гнётся: кадр чуть ведёт
            k = r.uniform(.5, 2.2); dx, dy = noise(r, SW, SH, 150) * k, noise(r, SW, SH, 150) * k
            img = cv2.remap(img.astype(np.float32), xx + dx, yy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT); mask = cv2.remap(mask, xx + dx, yy + dy, cv2.INTER_LINEAR)
            for i in range(4):
                x, y = int(np.clip(q[i, 0], 0, SW - 1)), int(np.clip(q[i, 1], 0, SH - 1)); q[i] -= [dx[y, x], dy[y, x]]
        if r.random() < .3:
            n = int(r.integers(3, 10)); K = np.zeros((n, n), np.float32); a = r.uniform(0, 3.14); d = np.array([math.cos(a), math.sin(a)]) * n / 2
            cv2.line(K, tuple(int(v) for v in n / 2 - d), tuple(int(v) for v in n / 2 + d), 1, 1); img = cv2.filter2D(img.astype(np.float32), -1, K / max(1, K.sum()))
        elif r.random() < .4: img = cv2.GaussianBlur(img.astype(np.float32), (0, 0), r.uniform(.5, 2.4))
        small = cv2.resize(img.astype(np.float32), (IW, IH), interpolation=cv2.INTER_AREA)
        small = np.clip(small + r.normal(0, r.uniform(.3, 5), small.shape), 0, 255).astype(np.uint8)
        if r.random() < .3: small = cv2.imdecode(cv2.imencode(".jpg", small, [1, int(r.integers(45, 92))])[1], 1)
        x = np.full((H, W, 3), 114, np.uint8); x[PY:PY + IH, PX:PX + IW] = small
        mm = np.zeros((H, W), np.uint8); mm[PY:PY + IH, PX:PX + IW] = cv2.resize(mask, (IW, IH), interpolation=cv2.INTER_AREA) * 255
        mm = cv2.resize(mm, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
        if q is None: return x, np.zeros((4, 2), np.float32), 0, mm
        p = order(q) * .5 + [PX, PY]
        inside = (p[:, 0] > 1) & (p[:, 0] < W - 2) & (p[:, 1] > 1) & (p[:, 1] < H - 2)
        return x, p.astype(np.float32), 1 if inside.all() else 2, mm

if __name__ == "__main__":
    import time
    g = Maker(5); t = time.time(); a = [g.one() for _ in range(48)]; print("мс на снимок", (time.time() - t) / 48 * 1000)
    rows = []
    for x, p, s, m in a:
        y = x.copy()
        if s: cv2.polylines(y, [np.round(p).astype(np.int32)], True, (255, 60, 40) if s == 1 else (60, 60, 255), 1, cv2.LINE_AA)
        rows.append(y)
    cv2.imwrite("gen.png", np.vstack([np.hstack(rows[i:i + 12]) for i in range(0, 48, 12)])[..., ::-1])
