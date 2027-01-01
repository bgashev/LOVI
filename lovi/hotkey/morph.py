"""Живая починка слова прямо в чужом окне.

Рисуем не «похожее», а сами буквы с экрана: система говорит, где стоит слово, мы снимаем его, накрываем снимком, под ним
слово исправляется, снимаем исправленное и ведём одно в другое. Поэтому шрифт, размер и цвет всегда как в той программе.
Не вышло узнать место или под словом картинка — ничего не накрываем, остаётся обычная капля."""
import ctypes
import math
import threading
import time

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QGuiApplication, QImage, QLinearGradient, QPainter

from ..widgets import T, reduced_motion
from . import system
from .hud import Over, back, ease, tinted

KINDS = (("drum", "Барабан"), ("ray", "Луч"), ("swap", "Местами"), ("ink", "Чернила"), ("wave", "Волна"), ("spark", "Искра"), ("spring", "Пружина"), ("dust", "Пыльца"), ("whisper", "Шёпот"),
         ("drop", "Капля"), ("", "Без анимации"))
LONG = {"drum": 1.0, "ray": .9, "swap": .9, "ink": 1.05, "wave": 1.0, "spark": 1.1, "spring": .95, "dust": 1.25, "whisper": .9}


def soft(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


def between(a, b, t):
    a, b, t = QColor(a), QColor(b), max(0.0, min(1.0, t))
    return QColor(*(round(mix(x, y, t)) for x, y in ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def chance(n):
    v = math.sin(n * 127.1 + 11.7) * 43758.5453
    return v - math.floor(v)


# --- где слово: спрашиваем у программы через UI Automation ---
class Finder:
    """Место последних букв перед курсором. Своя на поток: COM не переносит чужих рук."""

    def __init__(self):
        self.maker, self.why = None, ""              # why — на чём остановились, для проверки

    def open(self):
        if self.maker is None:
            ole = ctypes.WinDLL("ole32")
            ole.CoInitializeEx(None, 0)
            maker = ctypes.c_void_p()
            if ole.CoCreateInstance(ctypes.byref(system.Guid("FF48DBA4-60EF-4201-AA87-54103EEF594E")), None, 1, ctypes.byref(system.Guid("30CBE57D-D9D0-452A-AB13-7AC5AC4825EE")), ctypes.byref(maker)):
                return None
            self.maker = maker
        return self.maker

    def word(self, words):
        """(x, y, ширина, высота) в точках экрана, если перед курсором стоит именно words. Иначе None."""
        if not system.WINDOWS or not words:
            return None
        bin_, void = [], ctypes.c_void_p

        def ask(thing, place, *args):
            """Вызвать метод, последним ответом которого будет новый объект."""
            out = void()
            kinds = [type(a) if not isinstance(a, int) else ctypes.c_int for a in args]
            if system.method(thing, place, *kinds, ctypes.POINTER(void))(*args, ctypes.byref(out)) or not out:
                raise LookupError
            bin_.append(out)
            return out
        try:
            maker = self.open()
            if maker is None:
                return None
            self.why = "поле"
            field = ask(maker, 8)
            self.why = "не текст"
            kind, pattern = system.Guid("32EBA289-3583-42C9-9C59-3B6D9A1E9B6A"), void()
            if system.method(field, 14, ctypes.c_int, void, ctypes.POINTER(void))(10014, ctypes.addressof(kind), ctypes.byref(pattern)) or not pattern:
                return self.old_field(words)
            bin_.append(pattern)
            self.why = "выделение"
            part = ask(ask(ask(pattern, 5), 4, 0), 3)                       # выделение, первый кусок, его копия
            moved = ctypes.c_int()
            move = system.method(part, 14, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_int))
            move(0, 0, -len(words), ctypes.byref(moved))
            line = ctypes.c_void_p()
            if system.method(part, 12, ctypes.c_int, ctypes.POINTER(void))(len(words) + 4, ctypes.byref(line)):
                return None
            oil = ctypes.WinDLL("oleaut32")
            oil.SysFreeString.argtypes = oil.SysStringLen.argtypes = [void]
            said = ctypes.wstring_at(line, oil.SysStringLen(line)) if line else ""
            oil.SysFreeString(line)
            self.why = f"слышу {said!r}"
            if said != words:
                return None
            self.why = "прямоугольник"
            pack = void()
            if system.method(part, 10, ctypes.POINTER(void))(ctypes.byref(pack)) or not pack:
                return None
            for name in ("SafeArrayGetUBound", "SafeArrayAccessData", "SafeArrayUnaccessData", "SafeArrayDestroy"):
                getattr(oil, name).argtypes = {"SafeArrayGetUBound": [void, ctypes.c_uint, ctypes.POINTER(ctypes.c_long)], "SafeArrayAccessData": [void, ctypes.POINTER(void)]}.get(name, [void])
            top, data = ctypes.c_long(-1), void()
            oil.SafeArrayGetUBound(pack, 1, ctypes.byref(top))
            box = None
            if top.value == 3 and not oil.SafeArrayAccessData(pack, ctypes.byref(data)):      # ровно одна строка: перенос по словам не трогаем
                box = tuple((ctypes.c_double * 4).from_address(data.value))
                oil.SafeArrayUnaccessData(pack)
            oil.SafeArrayDestroy(pack)
            return tuple(round(v) for v in box) if box and box[2] > 3 and box[3] > 5 else None
        except (OSError, LookupError, AttributeError, ValueError):
            return None
        finally:
            for one in reversed(bin_):
                system.method(one, 2)()


    def old_field(self, words):
        """Простые поля старых программ (Блокнот Windows 10): про буквы они отвечают сами, без UI Automation."""
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), *((n, wintypes.HWND) for n in ("active", "focus", "capture", "menu", "move", "caret")), ("rect", wintypes.RECT)]
        user, info, void = ctypes.WinDLL("user32"), Info(), ctypes.c_void_p
        info.size = ctypes.sizeof(info)
        if not user.GetGUIThreadInfo(user.GetWindowThreadProcessId(void(user.GetForegroundWindow()), None), ctypes.byref(info)) or not info.caret:
            return None
        name = ctypes.create_unicode_buffer(40)
        user.GetClassNameW(void(info.caret), name, 40)
        if name.value != "Edit":
            return None
        send, left = user.SendMessageTimeoutW, ctypes.c_size_t()
        send.argtypes = [void, wintypes.UINT, ctypes.c_size_t, void, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
        tell = lambda what, w=0, l=None: left.value if send(info.caret, what, w, l, 2, 60, ctypes.byref(left)) else None
        long, place = tell(0x000E), tell(0x00B0)
        if long is None or place is None or not 0 < long < 60000:                       # дальше 65 535 знаков ответ не помещается
            return None
        end = place >> 16 & 0xFFFF
        said = ctypes.create_unicode_buffer(long + 1)
        tell(0x000D, long + 1, ctypes.cast(said, void))
        if place & 0xFFFF != end or said[max(0, end - len(words)):end] != words:
            return None
        spot = tell(0x00D6, end - len(words))
        if spot is None or spot & 0xFFFFFFFF == 0xFFFFFFFF:
            return None
        x, y = ctypes.c_int16(spot & 0xFFFF).value, ctypes.c_int16(spot >> 16 & 0xFFFF).value
        if abs(info.rect.top - y) > 3:
            return None
        at = wintypes.POINT(x, info.rect.top)
        user.ClientToScreen(void(info.caret), ctypes.byref(at))
        box = at.x, at.y, info.rect.left - x, info.rect.bottom - info.rect.top
        return box if box[2] > 3 and box[3] > 5 else None


def snap(box):
    """Кусок экрана: массив высота × ширина × (B, G, R). Своя накладка в снимок не попадает."""
    x, y, w, h = box
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for one, args in ((user.GetDC, [ctypes.c_void_p]), (gdi.CreateCompatibleDC, [ctypes.c_void_p]), (gdi.CreateDIBSection, [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]),
                      (gdi.SelectObject, [ctypes.c_void_p] * 2)):
        one.restype, one.argtypes = ctypes.c_void_p, args
    gdi.BitBlt.argtypes = [ctypes.c_void_p, *[ctypes.c_int] * 4, ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    user.ReleaseDC.argtypes, gdi.DeleteObject.argtypes, gdi.DeleteDC.argtypes = [ctypes.c_void_p] * 2, [ctypes.c_void_p], [ctypes.c_void_p]

    class Head(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("w", ctypes.c_int32), ("h", ctypes.c_int32), ("planes", ctypes.c_uint16), ("bits", ctypes.c_uint16), ("rest", ctypes.c_uint32 * 7)]
    head, bits = Head(40, w, -h, 1, 32), ctypes.c_void_p()
    screen = user.GetDC(None)
    if not screen:
        return None
    memory = gdi.CreateCompatibleDC(screen)
    sheet = gdi.CreateDIBSection(memory, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
    try:
        if not sheet:
            return None
        old = gdi.SelectObject(memory, sheet)
        good = gdi.BitBlt(memory, 0, 0, w, h, screen, x, y, 0x40CC0020)          # вместе со слоистыми окнами
        gdi.GdiFlush()
        made = np.ctypeslib.as_array(ctypes.cast(bits, ctypes.POINTER(ctypes.c_uint8)), (h, w, 4))[..., :3].copy() if good else None
        gdi.SelectObject(memory, old)
        return made
    finally:
        if sheet:
            gdi.DeleteObject(sheet)
        gdi.DeleteDC(memory)
        user.ReleaseDC(None, screen)


# --- буквы из снимка ---
class Glyphs:
    """Слово по буквам: у каждой своя маска, место и ширина. ground — цвет фона, ink — цвет букв."""

    def __init__(self, words, masks, places, ink, ground, high):
        self.words, self.masks, self.places, self.ink, self.ground, self.high = words, masks, places, ink, ground, high
        self.wide = places[-1][0] + places[-1][1] if places else 0


def cut(pixels, words):
    """Снимок слова → Glyphs. None — под буквами не ровный фон, такое не разбираем."""
    h, w = pixels.shape[:2]
    data = pixels.astype(np.float32)
    flat = pixels.reshape(-1, 3)
    names, counts = np.unique(flat >> 2, axis=0, return_counts=True)
    ground = np.median(flat[(flat >> 2 == names[counts.argmax()]).all(1)], 0).astype(np.float32)
    far = np.abs(data - ground).max(2)
    if counts.max() / len(flat) < .22 or (far < 10).mean() < .30:
        return None
    strong = far > max(40.0, np.percentile(far, 99) * .82)
    if strong.sum() < 4:
        return None
    ink = np.median(data[strong], 0)
    way = ink - ground
    cover = np.clip((data - ground) @ way / float(way @ way), 0, 1)
    if (np.abs(data - ground - cover[..., None] * way).max(2) > 110).mean() > .10:          # слово разноцветное
        return None
    load = cover.sum(0)
    font = QFont("Segoe UI" if system.WINDOWS else "Inter")
    font.setPixelSize(40)
    size = QFontMetricsF(font)
    seen = np.flatnonzero(load > .25)
    if not len(seen):
        return None
    left, right = int(seen[0]), int(seen[-1]) + 1
    wides = np.cumsum([max(4.0, size.horizontalAdvance(c)) for c in words])
    cuts = [left]
    for n in range(len(words) - 1):                          # граница букв там, где меньше всего краски, рядом с ожидаемым местом
        goal = left + (right - left) * wides[n] / wides[-1]
        room = max(2, (right - left) / len(words) * .42)
        a, b = max(cuts[-1] + 1, int(goal - room)), min(right - 1, int(goal + room) + 1)
        if a >= b:
            cuts.append(min(right - 1, cuts[-1] + 1))
            continue
        spots = np.arange(a, b)
        cuts.append(int(spots[(load[a:b] + np.abs(spots - goal) * .06 * h / 20).argmin()]))
    cuts.append(right)
    masks, places = [], []
    for a, b in zip(cuts, cuts[1:]):
        b = max(b, a + 1)
        masks.append(sheet(cover[:, a:b]))
        places.append((a, b - a))
    tone = lambda c: QColor(int(c[2]), int(c[1]), int(c[0]))
    return Glyphs(words, masks, places, tone(ink), tone(ground), h)


def sheet(cover):
    """Маска 0…1 → белая картинка с прозрачностью."""
    h, w = cover.shape
    body = np.repeat((np.clip(cover, 0, 1) * 255).round().astype(np.uint8)[..., None], 4, 2)
    return QImage(body.tobytes(), w, h, w * 4, QImage.Format_ARGB32_Premultiplied).copy()


def typed(words, font, ink, k=2.0):
    """Те же буквы, нарисованные шрифтом: для образцов в настройках."""
    size = QFontMetricsF(font)
    high, x, masks, places = size.height(), 0.0, [], []
    for sign in words:
        wide = size.horizontalAdvance(sign)
        image = QImage(max(1, math.ceil((wide + 2) * k)), math.ceil(high * k), QImage.Format_ARGB32_Premultiplied)
        image.fill(0)
        p = QPainter(image)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.scale(k, k)
        p.setFont(font)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QPointF(1, size.ascent()), sign)
        p.end()
        masks.append(image)
        places.append((x * k, image.width()))
        x += wide
    return Glyphs(words, masks, places, QColor(ink), None, math.ceil(high * k))


class Show:
    """Переход одного слова в другое. Рисует в точках экрана: 0, 0 — левый верхний угол старого слова."""

    def __init__(self, kind, a, b, shift=(0, 0), tone=None):
        self.kind, self.a, self.b, self.shift = kind, a, b, shift
        self.tone, self.long, self.f = QColor(tone or T["ac"]), LONG[kind], a.high * .72
        self.wide = max(a.wide, b.wide)
        self.kept = {}
        self.pairs = self.travel() if kind == "swap" else None

    def travel(self):
        """Какая буква откуда приехала."""
        was, used, out = self.a.words, set(), []
        now = self.b.words
        for n, c in enumerate(now):
            j = n if n < len(was) and was[n] == c and n not in used else next((i for i, d in enumerate(was) if d == c and i not in used and (i >= len(now) or now[i] != d)), None)
            if j is not None:
                used.add(j)
            out.append(j)
        return out, [i for i in range(len(was)) if i not in used]

    def letter(self, p, side, n, x, y, alpha, colour, squeeze=0):
        """Буква n стороны side левым верхним углом в x, y. squeeze — насколько размыта, 0…1."""
        if alpha <= .01:
            return
        word = self.b if side else self.a
        mask = word.masks[n]
        if squeeze > .03:
            step = round(squeeze * 8)
            if step:
                name = side, n, step
                if name not in self.kept:
                    pad = round(self.f * .35)
                    big = QImage(mask.width() + 2 * pad, mask.height() + 2 * pad, QImage.Format_ARGB32_Premultiplied)
                    big.fill(0)
                    q = QPainter(big)
                    q.drawImage(pad, pad, mask)
                    q.end()
                    k = 1 + step * self.f * .035
                    small = big.scaled(max(2, round(big.width() / k)), max(2, round(big.height() / k)), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
                    self.kept[name] = small.scaled(big.size(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation), pad
                mask, pad = self.kept[name]
                x, y = x - pad, y - pad
        colour = QColor(colour)
        name = "dyed", mask.cacheKey(), colour.rgb()
        if name not in self.kept:
            if len(self.kept) > 400:
                self.kept.clear()
            made = QImage(mask)
            q = QPainter(made)
            q.setCompositionMode(QPainter.CompositionMode_SourceIn)
            q.fillRect(made.rect(), colour)
            q.end()
            self.kept[name] = made
        p.setOpacity(self.much * min(1.0, alpha))
        p.drawImage(QPointF(x, y), self.kept[name])
        p.setOpacity(self.much)

    def at(self, side, n):
        word = self.b if side else self.a
        return word.places[n][0] + (self.shift[0] if side else 0), (self.shift[1] if side else 0)

    def middle(self, side, n):
        x, _ = self.at(side, n)
        return x + (self.b if side else self.a).places[n][1] / 2

    def plain(self, p, side):
        word = self.b if side else self.a
        for n in range(len(word.masks)):
            self.letter(p, side, n, *self.at(side, n), 1, word.ink)

    def draw(self, p, t):
        self.much = p.opacity()
        if t <= 0:
            return self.plain(p, 0)
        if t >= self.long or reduced_motion():
            return self.plain(p, 1)
        getattr(self, self.kind)(p, t)
        p.setOpacity(self.much)

    def lit(self, t):
        """Новая буква приходит цветной и остывает до цвета текста."""
        return between(self.tone, self.b.ink, round(max(0.0, min(1.0, t)) * 12) / 12)

    def both(self):
        return range(max(len(self.a.masks), len(self.b.masks)))

    def drum(self, p, t):
        p.save()
        p.setClipRect(QRectF(-6, -self.f * .04, self.wide + 14, self.a.high + self.f * .08), Qt.IntersectClip)
        for n in self.both():
            q = ease((t - n * .05) / .45)
            if n < len(self.a.masks):
                x, y = self.at(0, n)
                self.letter(p, 0, n, x, y - q * self.f * 1.25, 1 - q, self.a.ink)
            if n < len(self.b.masks):
                x, y = self.at(1, n)
                self.letter(p, 1, n, x, y + (1 - q) * self.f * 1.25, q, self.lit((t - .55) / .4))
        p.restore()

    def ray(self, p, t):
        x = -8 + (self.wide + 16) * soft(t / .62)
        for side, box in ((0, QRectF(x, -self.f, self.wide + 60, self.a.high + 2 * self.f)), (1, QRectF(-40, -self.f, x + 40, self.a.high + 2 * self.f))):
            p.save()
            p.setClipRect(box, Qt.IntersectClip)
            for n in range(len((self.b if side else self.a).masks)):
                self.letter(p, side, n, *self.at(side, n), 1, self.lit((t - .5) / .4) if side else self.a.ink)
            p.restore()
        much = 1 - max(0.0, min(1.0, (t - .55) / .17))
        if much > 0:
            tail = min(self.f * 1.1, x + 8)
            fill = QLinearGradient(x - self.f * 1.1, 0, x, 0)
            fill.setColorAt(0, tinted(self.tone, 0))
            fill.setColorAt(1, tinted(self.tone, .42 * much))
            p.fillRect(QRectF(x - tail, 0, tail, self.a.high), fill)
            p.fillRect(QRectF(x - 1, -self.f * .1, max(1.6, self.f * .08), self.a.high + self.f * .2), tinted(self.tone, much))

    def swap(self, p, t):
        came, gone = self.pairs
        for n in gone:
            k = ease(t / .3)
            x, y = self.at(0, n)
            self.letter(p, 0, n, x, y + k * self.f * .5, 1 - k, self.a.ink)
        for n, j in enumerate(came):
            x, y = self.at(1, n)
            if j is None:
                e = back((t - .25 - n * .03) / .4) if t > .25 + n * .03 else 0
                self.letter(p, 1, n, x, y - (1 - e) * self.f * .5, e, self.lit((t - .55) / .3))
                continue
            k = soft((t - .05) / .6)
            from_, _ = self.at(0, j)
            lift = 0 if j == n else math.sin(k * math.pi) * self.f * (-.72 if j < n else .5)
            self.letter(p, 1, n, mix(from_, x, k), mix(0, y, k) + lift, 1, self.b.ink if j == n else self.lit((t - .55) / .3))

    def ink(self, p, t):
        q, r = soft(t / .5), soft((t - .25) / .6)
        for n in range(len(self.a.masks)):
            self.letter(p, 0, n, *self.at(0, n), 1 - q, self.a.ink, q)
        for n in range(len(self.b.masks)):
            self.letter(p, 1, n, *self.at(1, n), r, self.lit((t - .65) / .4), 1 - r)

    def wave(self, p, t):
        for n in self.both():
            u = (t - n * .055) / .42
            up = math.sin(u * math.pi) * self.f * .42 if 0 < u < 1 else 0
            side = u > .5
            if n < len((self.b if side else self.a).masks):
                x, y = self.at(side, n)
                self.letter(p, side, n, x, y - up, 1, self.lit((u - .8) / 1.1) if side else self.a.ink)

    def spark(self, p, t):
        run = soft(t / .68)
        k = run + max(0.0, min(1.0, (t - .6) / .3)) * .4
        x, y = self.wide * run, self.a.high + self.f * .04
        for n in self.both():
            here = self.middle(1, n) / self.wide if n < len(self.b.masks) else self.middle(0, n) / self.wide
            d = max(0.0, min(1.0, (k - here) * 5))
            e = ease(d)
            if n < len(self.a.masks):
                self.letter(p, 0, n, *self.at(0, n), 1 - e, self.a.ink)
            if n < len(self.b.masks):
                bx, by = self.at(1, n)
                self.letter(p, 1, n, bx, by - math.sin(d * math.pi) * self.f * .16, e, self.lit((k - here) * 3 - .4))
        much = 1 - max(0.0, min(1.0, (t - .68) / .25))
        if much <= 0:
            return
        fill = QLinearGradient(x - self.f * 2, 0, x, 0)
        fill.setColorAt(0, tinted(self.tone, 0))
        fill.setColorAt(1, tinted(self.tone, much))
        thick = max(1.5, self.f * .08)
        p.fillRect(QRectF(max(0, x - self.f * 2), y - thick / 2, min(x, self.f * 2), thick), fill)
        p.setPen(Qt.NoPen)
        p.setBrush(tinted(self.tone, much))
        p.drawEllipse(QPointF(x, y), thick * 1.6, thick * 1.6)
        for j in range(5):
            v = (t * 3 + j / 5) % 1
            p.setBrush(tinted(self.tone, much * (1 - v) * .8))
            r = thick * .8 * (1 - v)
            p.drawEllipse(QPointF(x - v * self.f * .8 - 3, y - v * self.f * .6 * (chance(j) - .2) + v * v * self.f * .3), r, r)

    def spring(self, p, t):
        mid = self.wide / 2
        if t < .24:
            k = soft(t / .24)
            for n in range(len(self.a.masks)):
                x, y = self.at(0, n)
                self.letter(p, 0, n, x + (mid - self.middle(0, n)) * k * .86, y, 1 - k * .35, self.a.ink)
            return
        u = (t - .24) / .6
        k = 1 - math.exp(-u * 6) * math.cos(u * 11)
        for n in range(len(self.b.masks)):
            x, y = self.at(1, n)
            self.letter(p, 1, n, x + (mid - self.middle(1, n)) * (1 - k), y, min(1, u * 6), self.lit((u - .35) / .6))

    def dust(self, p, t):
        q, r = soft(t / .3), soft((t - .55) / .4)
        for n in range(len(self.a.masks)):
            self.letter(p, 0, n, *self.at(0, n), 1 - q * 1.3, self.a.ink)
        for n in range(len(self.b.masks)):
            self.letter(p, 1, n, *self.at(1, n), r, self.lit((t - .9) / .3))
        k = min(1.0, t)
        much = math.sin(k * math.pi)
        p.setPen(Qt.NoPen)
        for j in range(70 if much > .01 else 0):
            x0, y0, x1 = chance(j) * self.wide, self.a.high * (.86 - chance(j + 90) * .66), chance(j + 40) * self.wide
            p.setBrush(tinted(self.tone, much * (.35 + chance(j + 7) * .65)))
            r = self.f * (.025 + chance(j + 5) * .045)
            p.drawEllipse(QPointF(mix(x0, x1, soft(k)) + math.sin(k * 5 + j) * self.f * .3 * much, y0 - much * self.f * (.15 + chance(j + 3) * .75)), r, r)

    def whisper(self, p, t):
        q = soft(t / .22)
        for n in range(len(self.a.masks)):
            self.letter(p, 0, n, *self.at(0, n), 1 - q, self.a.ink)
        for n in range(len(self.b.masks)):
            self.letter(p, 1, n, *self.at(1, n), q, self.b.ink)
        k, much, thick = ease(t / .4), 1 - soft((t - .45) / .4), max(1.6, self.f * .09)
        half, mid = self.b.wide / 2 * k, self.b.wide / 2 + self.shift[0]
        p.setPen(Qt.NoPen)
        p.setBrush(tinted(self.tone, much * .9))
        p.drawRoundedRect(QRectF(mid - half, self.a.high * .93, 2 * half, thick), thick / 2, thick / 2)


# --- накладка ---
class Veil(Over):
    """Окошко поверх слова. Работает на двух потоках: сторож снимает экран, окно рисует."""
    cover_, open_, drop_ = Signal(object, object), Signal(object, object, object), Signal()
    FILM = False                                    # проверка на настоящей Windows: разрешить снимать саму накладку

    def __init__(self, settings):
        super().__init__()
        self.settings, self.finder, self.up = settings, threading.local(), threading.Event()
        self.old = self.new = self.show_ = None
        self.unseen = True
        self.spot = None        # где стояло последнее слово: туда встанет капля, если накрыть его не вышло
        self.origin, self.k, self.began, self.looked, self.told = (0, 0), 1.0, None, 0.0, ""
        self.ready = False
        if system.WINDOWS:
            self.winId()                                # окно заранее: первое слово не должно его ждать
        self.cover_.connect(self.cover)
        self.open_.connect(self.reveal)
        self.drop_.connect(self.away)

    @property
    def kind(self):
        """Что выбрал человек. «Капля» и «Без анимации» обходятся без накладки."""
        kind = self.settings().get("layout_show", "wave")
        return kind if kind in LONG else ""

    def where(self, words):
        if not hasattr(self.finder, "one"):
            self.finder.one = Finder()
        return self.finder.one.word(words)

    def warm(self):
        """Слово только начали: разбудить доступ к тексту. Chrome включает его с первого вопроса, и тот ждёт дольше."""
        if self.kind:
            self.where("?")
            if not self.ready:                          # первый разбор снимка поднимает шрифты: пусть это будет не посреди печати
                self.ready = True
                blank = np.full((20, 40, 3), 255, np.uint8)
                blank[6:14, 5:33:7] = 0
                cut(blank, "абвг")

    # из потока сторожа
    def before(self, words, now):
        """Перед правкой: снять слово и накрыть его. Отдаёт, что снято, или None."""
        if self.settings().get("layout_show", "wave") == "drop" and " " not in words:
            self.spot = self.where(words)
        if not self.kind or not 2 <= len(words) <= 24 or len(now) > 24 or " " in words or reduced_motion():
            return None
        began = time.monotonic()
        box = self.spot = self.where(words)
        pixels = snap(box) if box else None
        glyphs = cut(pixels, words) if pixels is not None else None
        if glyphs is None:
            self.told = "нет места" if not box else "неровный фон"
            return None
        self.up.clear()
        self.cover_.emit(box, (pixels, glyphs))
        if self.up.wait(.05) and not self.unseen:       # эту Windows накладку от снимков не спрячешь: тогда капля
            return None
        self.told = f"{(time.monotonic() - began) * 1000:.0f} мс"
        return box, pixels

    def wait(self, words, limit=.09):
        """После правки: дождаться, пока программа покажет новое слово. Отдаёт его место."""
        end = time.monotonic() + limit
        while True:
            box = self.where(words)
            if box or time.monotonic() > end:
                return box
            time.sleep(.015)                            # не долбить чужую программу вопросами

    def after(self, shot, words, box):
        """Клавиши человека уже отпущены: снять новое слово и пустить анимацию."""
        (x, y, w, h), old = shot
        if box is None or abs(box[1] - y) > h * .3 or abs(box[0] - x) > h:           # слово переехало на другую строку
            self.drop_.emit()
            return False
        end, pixels = time.monotonic() + .16, None
        while time.monotonic() < end:
            time.sleep(.012)
            got = snap(box)
            if got is None:
                break
            same = got.shape == old.shape and np.abs(got.astype(np.int16) - old).max() < 24
            if not same and pixels is not None and got.shape == pixels.shape and np.abs(got.astype(np.int16) - pixels).max() < 24:
                break                                   # перерисовалось и устоялось
            pixels = None if same else got
        glyphs = cut(pixels, words) if pixels is not None else None
        if glyphs is None:
            self.drop_.emit()
            return False
        self.open_.emit(box, pixels, glyphs)
        return True

    # в потоке окна
    def cover(self, box, shot):
        x, y, w, h = box
        self.old, self.new, self.show_, self.began = (box, *shot), None, None, None
        screen = next((s for s in QGuiApplication.screens() if self.native(s).contains(round(x + w / 2), round(y + h / 2))), QGuiApplication.primaryScreen())
        self.k = k = screen.devicePixelRatio()
        area = screen.geometry()
        side, up = round(h * 1.2), round(h * 1.1)
        logical = lambda px, py: (area.left() + (px - area.left()) / k, area.top() + (py - area.top()) / k)
        a, b = logical(x - side, y - up)
        self.setGeometry(QRect(math.floor(a), math.floor(b), math.ceil((w * 2 + 2 * side + h * 4) / k), math.ceil((h + 2 * up) / k)))
        self.show()
        self.hide_from_camera(True)
        place = system.rect(int(self.winId()))
        self.origin = place[0], place[1]
        self.repaint()
        self.up.set()
        self.beat.start()
        self.since = time.monotonic()

    @staticmethod
    def native(screen):
        box, k = screen.geometry(), screen.devicePixelRatio()
        return QRect(box.left(), box.top(), round(box.width() * k), round(box.height() * k))

    def hide_from_camera(self, on):
        """Накладку не видят ни наши снимки, ни запись экрана."""
        try:
            system.user.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            self.unseen = bool(system.user.SetWindowDisplayAffinity(int(self.winId()), 0x11 if on else 0))
        except (OSError, AttributeError):
            self.unseen = False
        if on and not self.unseen:
            self.away()

    def reveal(self, box, pixels, glyphs):
        if self.old is None:
            return
        self.new = box, pixels, glyphs
        x, y = self.old[0][:2]
        self.show_ = Show(self.kind or "whisper", self.old[2], glyphs, (box[0] - x, box[1] - y), self.accent())
        self.began = self.looked = time.monotonic()
        if self.FILM:
            self.hide_from_camera(False)
        self.update()

    def accent(self):
        """Цвет программы, но так, чтобы он читался на чужом фоне."""
        tone, ground = QColor(T["ac"]), self.old[2].ground
        if abs(tone.lightnessF() - ground.lightnessF()) < .22:
            tone = QColor.fromHslF(max(0.0, tone.hslHueF()), tone.hslSaturationF(), .34 if ground.lightnessF() > .5 else .74)
        return tone

    def away(self):
        self.beat.stop()
        self.hide()
        self.old = self.new = self.show_ = self.began = None
        self.up.set()

    def step(self):
        now = time.monotonic()
        if self.old is None or self.began is None and now - self.since > .5:
            return self.away()                          # новое слово не пришло: не держим чужое окно накрытым
        if self.began is not None:
            if now - self.began > self.show_.long + .03:
                return self.away()
            if not self.FILM and now - self.looked > .07:       # строка уехала или слово стёрли: показываем как есть
                self.looked = now
                got = snap(self.new[0])
                if got is None or got.shape != self.new[1].shape or (np.abs(got.astype(np.int16) - self.new[1]).max(2) > 60).mean() > .04:
                    return self.away()
        self.update()

    def paintEvent(self, _):
        if self.old is None:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.scale(1 / self.k, 1 / self.k)
        x, y, w, h = self.old[0]
        p.translate(x - self.origin[0], y - self.origin[1])
        if self.show_ is None:                          # ещё печатаем: на месте слова его же снимок
            image = QImage(np.dstack([self.old[1], np.full(self.old[1].shape[:2], 255, np.uint8)]).tobytes(), w, h, w * 4, QImage.Format_RGB32)
            return p.drawImage(0, 0, image)
        box, t = self.new[0], time.monotonic() - self.began
        out = max(0.0, min(1.0, (t - self.show_.long + .05) / .05))          # в конце накладка растворяется в настоящем слове
        p.setOpacity(1 - out)
        p.fillRect(QRectF(box[0] - x, box[1] - y, box[2], box[3]), self.new[2].ground)
        self.show_.draw(p, t)
