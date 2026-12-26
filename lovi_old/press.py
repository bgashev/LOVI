"""«Фильтр»: ход сжатия и итог.

Слева файл как был, справа его вес тает на глазах. Крупные клетки проходят
узкое горло: лишнее отсеивается вниз, а дальше идёт плотный лёгкий поток.
Пока файл считается, вес справа примерный (≈), в конце — настоящий."""
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen

from .mosaic import (BAD, COLORS, HIGH, LEFT, MID, RIGHT, WIDE, ListStage, around, badge, box,
                     clamp, clock, color, frac, glow, mix, noise, out, smooth, text, tile,
                     weight)
from .widgets import button, restyle

TILES = 64


class Unit:
    """Один файл на экране."""

    def __init__(self, kind, ext, name, size, guess):
        self.kind, self.ext, self.name, self.size = kind, ext, name, max(size, 1)
        self.guess = min(max(guess, 1), self.size)  # примерный вес после сжатия
        self.state, self.progress = "wait", 0.0
        self.new_size, self.path, self.detail, self.error, self.new_name = 0, "", "", "", ""


class PressStage(ListStage):
    def __init__(self, parent):
        super().__init__(parent)
        self.open_btn = button("Открыть", "go")
        self.folder_btn = button("Показать в папке", "soft")
        self.new_btn = button("Новые файлы", "soft")
        self.again_btn.setText("Ещё раз")
        self.phone_btn = button("На телефон", "soft")
        for item in (self.open_btn, self.folder_btn, self.new_btn, self.phone_btn):
            item.setParent(self)
            item.hide()
        self.row = [(self.open_btn, 120), (self.folder_btn, 164), (self.phone_btn, 124), (self.again_btn, 104),
                    (self.new_btn, 124)]
        self.on_open = lambda unit: None
        self.where, self.failed = "", "Не сжалось"
        self.reset()
        self.hide()

    def start(self, units, where):
        self.where = where
        self.run(units)

    def show_buttons(self):
        good = any(u.state == "done" for u in self.units)
        self.open_btn.setVisible(good)
        self.folder_btn.setVisible(good)
        self.phone_btn.setVisible(good)
        self.new_btn.show()
        restyle(self.new_btn, "soft" if good else "go")

    # --- числа ---------------------------------------------------------------------
    def now(self, index):
        """Вес, который показываем прямо сейчас."""
        unit, card = self.units[index], self.cards[index]
        rough = unit.size - (unit.size - unit.guess) * card["ease"].show
        if not card["done"]:
            return rough
        return mix(unit.guess, unit.new_size or unit.size, out(clamp(card["since"] / .5)))

    def saved(self):
        return sum(u.size - self.now(i) for i, u in enumerate(self.units)
                   if u.state != "fail" and (self.cards[i]["done"] or i == self.index))

    # --- карточки ------------------------------------------------------------------
    def pair(self, p, index, y):
        unit, card = self.units[index], self.cards[index]
        done, show = card["done"], card["ease"].show
        top, mark = y - HIGH / 2, HIGH - 28
        p.save()
        p.setOpacity(p.opacity() * (1 - .6 * clamp(card["since"] / .5)))
        box(p, LEFT, top, WIDE, HIGH, 28, color("card"), color(COLORS[unit.kind][0], .6))
        badge(p, unit.kind, unit.ext, LEFT + 14, top + 14, mark)
        text(p, unit.name, LEFT + HIGH, y - 10, 14, color("fg"), align="left", room=WIDE - HIGH - 16)
        text(p, weight(unit.size), LEFT + HIGH, y + 12, 12, color("mu"), align="left")
        p.restore()
        if done and unit.state == "fail":
            box(p, RIGHT, top, WIDE, HIGH, 28, color("card"), QColor(BAD), 2)
            box(p, RIGHT + 14, top + 14, mark, mark, 15, color(BAD, .18))
            text(p, "✕", RIGHT + 14 + mark / 2, y, 18, QColor(BAD))
            text(p, unit.name, RIGHT + HIGH, y - 10, 14, color("fg"), align="left",
                 room=WIDE - HIGH - 14)
            text(p, unit.error or "не сжалось", RIGHT + HIGH, y + 12, 12, QColor(BAD),
                 align="left", room=WIDE - HIGH - 14)
            return
        filled = clamp(card["since"] / .45) if done else 0.0
        box(p, RIGHT, top, WIDE, HIGH, 28, color("card"), color("ac", .4))
        if filled:
            box(p, RIGHT, top, WIDE, HIGH, 28, color("ac", filled))
        ink = around(color("fg"), color("on"), filled)
        soft = color("on", .82) if filled > .5 else color("mu")
        if filled > .5:
            box(p, RIGHT + 14, top + 14, mark, mark, mark * .3, color("on"))
            text(p, unit.ext, RIGHT + 14 + mark / 2, y, 12, color("ac"), room=mark - 4)
        else:
            badge(p, unit.kind, unit.ext, RIGHT + 14, top + 14, mark, True)
        busy = done or unit.state != "wait"
        if not busy:
            text(p, "в очереди", RIGHT + HIGH, y - 10, 14, color("mu"), align="left")
            return
        value = ("" if done else "≈ ") + weight(self.now(index))
        text(p, value, RIGHT + HIGH, y - 10, 19, ink, align="left", room=WIDE - HIGH - 14, big=True)
        text(p, "готово" if done else f"было {weight(unit.size)}", RIGHT + HIGH, y + 14, 11, soft,
             align="left", room=WIDE - HIGH - 70)
        percent = round((1 - self.now(index) / unit.size) * 100)
        if percent > 0 and (done or show > .03):
            x = RIGHT + WIDE - 60
            box(p, x, y + 4, 46, 21, 10, color("on", .18) if filled > .5 else color("ok", .2))
            text(p, f"−{percent}%", x + 23, y + 14, 11, color("on" if filled > .5 else "ok"))

    def effect(self, p, index, y, strength, show):
        strength *= clamp(min(show * 12 + self.cards[index]["ease"].clock * 2, (1 - show) * 40))
        if strength <= .02:
            return
        unit = self.units[index]
        source, accent = color(COLORS[unit.kind][0]), color("ac")
        beat = .5 + .5 * math.sin(self.flow * 4)
        start, end = LEFT + WIDE - 6, RIGHT
        glow(p, MID, y, 140, around(source, accent, .5), .2 * strength)
        for s in (-1, 1):  # стенки горла
            path = QPainterPath(QPointF(start + 40, y + s * 84))
            path.cubicTo(420, y + s * 84, 430, y + s * (15 + 4 * beat), MID, y + s * (15 + 4 * beat))
            path.cubicTo(506, y + s * (15 + 4 * beat), 520, y + s * 46, end - 28, y + s * 46)
            light = QLinearGradient(start + 40, 0, end - 28, 0)
            light.setColorAt(0, color(source, 0))
            light.setColorAt(.5, color("fg", .75 * strength))
            light.setColorAt(1, color("ac", 0))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(light, 3))
            p.drawPath(path)
        keep = unit.guess / unit.size
        for i in range(TILES):
            u = frac(self.flow * (.4 + noise(i) * .12) + i / TILES)
            spread = noise(i + 11) - .5
            drop = i % 2 == 0 and noise(i + 23) > keep
            for lag, alpha in ((.045, .22), (0, 1.0)):
                q = u - lag
                if q < 0:
                    continue
                if q < .5:  # к горлу
                    e = smooth(q * 2)
                    x = mix(start, MID, q * 2)
                    yy = y + spread * mix(130, 14, e)
                    size, tone, turn = mix(17, 8, e), around(source, accent, smooth(q * 2 - .5)), q * 7 + i
                else:
                    e = (q - .5) * 2
                    turn = i * .2
                    if drop:  # лишнее отсеивается вниз
                        x = MID + e * (30 + spread * 130)
                        yy = y + spread * 14 + e * e * (110 + noise(i) * 40)
                        size, tone = 8 * (1 - e * .6), around(accent, color("mu"), e * 1.6)
                    else:
                        x = mix(MID, end + 6, e)
                        yy = y + spread * mix(14, 52, smooth(e))
                        size, tone = mix(8, 6.5, e), color("ac")
                fade = min(1.0, u * 8) * (1 - (u - .5) * 2 if drop and u > .5 else min(1.0, (1 - u) * 10))
                tone.setAlphaF(clamp(alpha * fade * strength))
                tile(p, x, yy, size, tone, turn)

    def head(self, p):
        super().head(p)
        if self.end is None and self.saved() > 1024:
            text(p, f"уже легче на {weight(self.saved())}", MID, 167, 12, color("ok"))

    # --- итог ------------------------------------------------------------------------
    def summary(self, p, since):
        ready = [u for u in self.units if u.state == "done"]
        bad = [u for u in self.units if u.state == "fail"]
        if not ready:
            for i, unit in enumerate(bad[:5]):
                self.rise(p, since, i * .08, lambda i=i, unit=unit: self.trouble(
                    p, 190 + i * 60, f"{unit.name}: {unit.error}"))
            self.rise(p, since, .5, lambda: text(p, "Оригиналы не тронуты", MID, 520, 13, color("mu")))
            return
        was = sum(u.size for u in ready)
        now = sum(u.new_size for u in ready)
        count = out(clamp((since - .15) / 1.1))
        lift = 0 if bad else 14
        self.tiles_row(p, since, 150 + lift, (
            ("Сжато файлов", f"{round(len(ready) * count)} из {len(self.units)}", "fg"),
            ("Заняло", clock(self.took * count or 1), "fg"),
            ("Освободилось", weight(max(was - now, 0) * count) if was > now else "0 КБ", "ok")))
        better = now <= was
        percent = abs(round((now / was - 1) * 100 * count))
        note = f"легче на {weight(was - now)}" if better else f"тяжелее на {weight(now - was)}"
        self.rise(p, since, .28, lambda: self.bars(
            p, 258 + lift, was, now, count, f"{'−' if better else '+'}{percent} %", note, better))
        top = sorted(ready, key=lambda u: u.new_size - u.size)[:3]
        wide = (600 - (len(top) - 1) * 10) / len(top)
        for i, unit in enumerate(top):
            sub = f"{weight(unit.size)} → {weight(unit.new_size)}"
            if len(ready) == 1 and unit.detail:
                sub += f" · {unit.detail}"
            title = unit.new_name or unit.name
            mark = title.rsplit(".", 1)[-1].upper()[:4] if "." in title else unit.ext
            self.rise(p, since, .4 + i * .07, lambda i=i, unit=unit, title=title, mark=mark, sub=sub:
                      self.chip(p, 168 + i * (wide + 10), 376 + lift, wide, unit.kind, mark,
                                title, sub, lambda unit=unit: self.on_open(unit)))
        y = 440 + lift
        if bad:
            more = f" и ещё {len(bad) - 1}" if len(bad) > 1 else ""
            self.rise(p, since, .65, lambda: self.trouble(
                p, 440, f"{bad[0].name}{more}: {bad[0].error}"))
            y = 502
        elif len(ready) > 3:
            self.rise(p, since, .65, lambda: text(
                p, "Показаны три файла, на которых выиграно больше всего", MID, y + 10, 12,
                color("mu")))
            y += 26
        self.rise(p, since, .8, lambda: text(p, f"{self.where} · оригиналы не тронуты", MID,
                                             y + 16, 13, color("mu"), room=600))

    def trouble(self, p, y, words):
        box(p, 168, y, 600, 50, 20, color(BAD, .1), QColor(BAD))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(BAD))
        p.drawEllipse(QPointF(194, y + 25), 12, 12)
        text(p, "!", 194, y + 25, 14, QColor("#FFFFFF"))
        text(p, words, 216, y + 25, 13, color("fg"), align="left", room=536)

    def title(self, good):
        return "Готово" if good else self.failed
