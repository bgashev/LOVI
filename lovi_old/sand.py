"""«Мозаика»: ход конвертации и итог на одном экране.

Слева файлы как были, справа они же в новом формате. Клетки перелетают от
карточки к карточке, по пути переворачиваются и меняют цвет, а правая карточка
наполняется. Дальние строки тают в размытии; в конце выезжает итог.
Движение плавное и не зависит от того, как редко приходит настоящий ход."""
import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen

from .mosaic import (BAD, COLORS, HIGH, KIND_NAMES, LEFT, MID, RIGHT, WIDE, ListStage, badge,
                     blend, box, clamp, clock, color, ease, frac, glow, mix, noise, out,
                     plural, shape, smooth, text, tile, weight)
from .widgets import button, restyle

TILES, SPEED = 46, .46  # клеток в полёте и полётов в секунду

__all__ = ["COLORS", "KIND_NAMES", "Stage", "Unit"]


class Unit:
    """Одна задача на экране: файл или пачка фото в один PDF."""

    def __init__(self, kind, old, name, new, new_name, note, count=1, size=0):
        self.kind, self.old, self.name = kind, old, name
        self.new, self.new_name, self.note, self.count = new, new_name, note, count
        self.size, self.new_size = size, 0
        self.state, self.progress = "wait", 0.0  # wait, run, done, fail
        self.seconds, self.error, self.outputs, self.lost = 0.0, "", [], 0


class Stage(ListStage):
    def __init__(self, parent):
        super().__init__(parent)
        self.open_btn = button("Открыть папку", "go")
        self.pack_btn = button("Сжать PDF", "soft")
        self.phone_btn = button("На телефон", "soft", self.to_phone)
        for item in (self.open_btn, self.pack_btn, self.phone_btn):
            item.setParent(self)
            item.hide()
        self.row = [(self.open_btn, 200), (self.pack_btn, 140), (self.phone_btn, 140)]
        self.on_open = lambda unit: None
        self.where = ""
        self.reset()
        self.hide()

    def start(self, units, where):
        self.where = where
        self.run(units)

    def show_buttons(self):
        good = [u for u in self.units if u.state == "done"]
        self.open_btn.setVisible(bool(good))
        self.pack_btn.setVisible(any(u.new == "PDF" for u in good))
        self.phone_btn.setVisible(bool(good))
        restyle(self.again_btn, "soft" if good else "go")

    def to_phone(self):
        self.window().to_phone([path for u in self.units if u.state == "done" for path in u.outputs])

    # --- карточки ----------------------------------------------------------------
    def pair(self, p, index, y):
        unit, card = self.units[index], self.cards[index]
        done, show = card["done"], card["ease"].show
        top, mark = y - HIGH / 2, HIGH - 28
        # слева файл как был: всегда целый, с лёгким контуром своего цвета
        p.save()
        p.setOpacity(p.opacity() * (1 - .62 * clamp(card["since"] / .5)))
        box(p, LEFT, top, WIDE, HIGH, 28, color("card"), color(COLORS[unit.kind][0], .55))
        badge(p, unit.kind, unit.old, LEFT + 14, top + 14, mark)
        text(p, unit.name, LEFT + HIGH, y - 10, 14, color("fg"), align="left", room=WIDE - HIGH - 16)
        about = KIND_NAMES[unit.kind]
        if unit.size:
            about += f" · {weight(unit.size)}"
        text(p, about, LEFT + HIGH, y + 12, 12, color("mu"), align="left", room=WIDE - HIGH - 16)
        p.restore()
        if done and unit.state == "fail":
            box(p, RIGHT, top, WIDE, HIGH, 28, color("card"), QColor(BAD), 2)
            box(p, RIGHT + 14, top + 14, mark, mark, 15, color(BAD, .18))
            text(p, "✕", RIGHT + 14 + mark / 2, y, 18, QColor(BAD))
            text(p, unit.name, RIGHT + HIGH, y - 10, 14, color("fg"), align="left",
                 room=WIDE - HIGH - 14)
            text(p, unit.error or "не получилось", RIGHT + HIGH, y + 12, 12, QColor(BAD),
                 align="left", room=WIDE - HIGH - 14)
            return
        box(p, RIGHT, top, WIDE, HIGH, 28, None, color("ac", 0 if done else .4))
        wave = None
        if show > 0:  # заливка с волной по переднему краю
            front = RIGHT + WIDE * show
            wave = QPainterPath()
            wave.moveTo(RIGHT - 2, top)
            for j in range(21):
                swing = 30 if done else math.sin(j * .42 + self.flow * 3.2) * 6
                wave.lineTo(front + swing, top + HIGH * j / 20)
            wave.lineTo(RIGHT - 2, top + HIGH)
            wave.closeSubpath()
            wave = wave.intersected(shape(RIGHT, top, WIDE, HIGH, 28))
            p.fillPath(wave, color("ac"))

        def words(ink, soft, full):
            if full:
                box(p, RIGHT + 14, top + 14, mark, mark, mark * .3, color("on"))
                text(p, unit.new, RIGHT + 14 + mark / 2, y, 12, color("ac"), room=mark - 4)
            else:
                badge(p, unit.kind, unit.new, RIGHT + 14, top + 14, mark, True)
            text(p, unit.new_name, RIGHT + HIGH, y - 10, 14, ink, align="left", room=WIDE - HIGH - 14)
            state = "готово" if done else "в очереди" if unit.state == "wait" else f"{int(show * 100)}%"
            text(p, state, RIGHT + HIGH, y + 12, 12, soft, align="left")

        words(color("mu"), color("mu"), False)
        if wave is not None:
            p.save()
            p.setClipPath(wave, Qt.IntersectClip)
            words(color("on"), color("on", .8), True)
            p.restore()
        if done and card["since"] < .7:  # вспышка по прибытии
            k = card["since"] / .7
            box(p, RIGHT - k * 20, top - k * 14, WIDE + k * 40, HIGH + k * 28, 28 + k * 12, None,
                color("ac", 1 - k), 2.5)
            p.setPen(Qt.NoPen)
            p.setBrush(color("ac", 1 - k))
            for i in range(18):
                a = i / 18 * 7 + index
                d = 30 + out(k) * (70 + noise(i) * 60)
                p.drawEllipse(QRectF(RIGHT + WIDE / 2 + math.cos(a) * d * 2 - 3.5 * (1 - k),
                                     y + math.sin(a) * d * .8 - 3.5 * (1 - k),
                                     7 * (1 - k), 7 * (1 - k)))

    def effect(self, p, index, y, strength, show):
        """Клетки летят от файла к новому файлу, переворачиваясь и меняя цвет."""
        strength *= clamp((1 - show) * 14)
        if strength <= .02:
            return
        first, second = COLORS[self.units[index].kind]
        glow(p, 412, y, 140, first, .13 * strength)
        glow(p, 524, y, 140, "ac", .13 * strength)
        for i in range(TILES):
            phase = self.flow * SPEED + i / TILES
            u, turn_no = frac(phase), math.floor(phase)

            def rnd(j, i=i, turn_no=turn_no):
                return noise(i * 13 + turn_no * 7 + j)

            start = (LEFT + WIDE + 4 - rnd(1) * 18, y + (rnd(2) - .5) * 58)
            end = (RIGHT + 2 + rnd(3) * 9, y + (rnd(4) - .5) * 58)
            lift = (rnd(5) - .5) * 210 * strength
            for lag, alpha in ((.07, .16), (.035, .34), (0, 1.0)):
                q = u - lag
                if q < 0:
                    continue
                e, arc = ease(q), math.sin(q * math.pi)
                x = mix(start[0], end[0], e)
                yy = mix(start[1], end[1], e) + arc * lift
                size = (9 + arc * (7 + rnd(6) * 9)) * clamp((1 - q) * 9, .25, 1)
                flip = math.cos(e * math.pi * 3)
                tone = blend(first if i % 4 else second, "ac", smooth((q - .22) / .56))
                tone.setAlphaF(clamp(alpha * min(1, q * 9) * strength))
                tile(p, x, yy, size, tone, (rnd(7) - .5) * 2.4 * arc, max(.08, abs(flip)))
                if alpha >= 1 and abs(flip) < .4:  # блик на ребре
                    tile(p, x, yy, size, color("#FFFFFF", (.4 - abs(flip)) * 1.6 * strength),
                         (rnd(7) - .5) * 2.4 * arc, max(.08, abs(flip)))
            if u > .9:
                w = (u - .9) * 10
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(color("ac", (1 - w) * .7 * strength), 2))
                p.drawEllipse(QRectF(end[0] - 4 - w * 16, end[1] - 4 - w * 16,
                                     8 + w * 32, 8 + w * 32))

    # --- итог ----------------------------------------------------------------------
    def totals(self):
        """(получилось файлов, всего файлов, пары «что → во что»)."""
        good = total = 0
        pairs = {}
        for unit in self.units:
            total += unit.count
            if unit.state == "done":
                good += unit.count - unit.lost
                key = (unit.old, unit.new, unit.kind)
                pairs[key] = pairs.get(key, 0) + unit.count - unit.lost
        return good, total, pairs

    def summary(self, p, since):
        good, total, pairs = self.totals()
        ready = [u for u in self.units if u.state == "done"]
        bad = [u for u in self.units if u.state == "fail"]
        was = sum(u.size for u in ready)
        now = sum(u.new_size for u in ready)
        count = out(clamp((since - .15) / 1.1))
        lift = 0 if bad else 20
        self.tiles_row(p, since, 158 + lift, (
            ("Готово файлов", f"{round(good * count)} из {total}", "fg"),
            ("Заняло", clock(self.took * count or 1), "fg"),
            ("Новый вес", weight(now * count) if now else "—", "ac")))
        if was and now:
            better = now <= was
            percent = abs(round((now / was - 1) * 100 * count))
            note = f"легче на {weight(was - now)}" if better else f"тяжелее на {weight(now - was)}"
            self.rise(p, since, .28, lambda: self.bars(
                p, 266 + lift, was, now, count, f"{'−' if better else '+'}{percent} %", note, better))
        # немного файлов — каждый своей плашкой, много — по превращениям
        chips = []
        if len(self.units) <= 3:
            for u in ready:
                title = f"{u.count} фото → PDF" if u.count > 1 else f"{u.old} → {u.new}"
                chips.append((u.kind, u.new, title, u.new_name, u))
        else:
            for (old, new, kind), number in list(pairs.items())[:4]:
                first = next(u for u in ready if (u.old, u.new, u.kind) == (old, new, kind))
                sub = first.new_name if new == "PDF" else \
                    f"{number} {plural(number, 'файл', 'файла', 'файлов')}"
                chips.append((kind, new, f"{old} → {new}", sub, first))
        if chips:
            wide = (600 - (len(chips) - 1) * 10) / len(chips)
            for i, (kind, mark, title, sub, unit) in enumerate(chips):
                self.rise(p, since, .4 + i * .07,
                          lambda i=i, kind=kind, mark=mark, title=title, sub=sub, unit=unit:
                          self.chip(p, 168 + i * (wide + 10), 384 + lift, wide, kind, mark, title,
                                    sub, lambda: self.on_open(unit)))
        if bad:
            def trouble():
                box(p, 168, 448, 600, 50, 20, color(BAD, .1), QColor(BAD))
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(BAD))
                p.drawEllipse(QRectF(182, 461, 24, 24))
                text(p, "!", 194, 473, 14, QColor("#FFFFFF"))
                more = f" и ещё {len(bad) - 1}" if len(bad) > 1 else ""
                text(p, f"{bad[0].name}{more}: {bad[0].error or 'не получилось'}", 216, 473, 13,
                     color("fg"), align="left", room=536)

            self.rise(p, since, .7, trouble)
        self.rise(p, since, .8, lambda: text(
            p, f"{self.where} · оригиналы не тронуты", MID, 526 if bad else 476 + lift, 13,
            color("mu"), room=600))
