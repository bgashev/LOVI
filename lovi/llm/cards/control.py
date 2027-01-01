"""Родные плашки управления в чате: тумблеры инструментов, Locker и сценарии.

Тот же вид, что у плашек выбора: стекло, значок-шар, плитки с точкой и кнопка «чернилами».
Карточка читает настоящее состояние программы; переключает только нажатие человека."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from ... import voiceparts
from ...studio import text
from ...widgets import T
from .. import ask, glasscard, switches

WIDE, PAD, HEAD, TILE, GAP, FOOT = ask.WIDE, 16, 66, 46, 6, 46


class Tiles(QWidget):
    """Шапка, плитки и подвал. Наследник даёт tiles(), pressed(i) и подписи."""
    title, glyph, cols, action = "", "dock", 3, ""

    def __init__(self, page):
        super().__init__()
        self.page, self.host, self.hover, self.at = page, page.box.host, None, 0
        self.items, self.sub, self.note = [], "", ""
        self.setFixedWidth(WIDE)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName(self.title)
        self.clock = QTimer(self)        # состояние могли поменять и мимо чата
        self.clock.timeout.connect(self.reload)
        self.clock.start(1500)
        self.reload()

    def reload(self):
        if self.items and not self.isVisible():
            return
        try:
            self.items, self.sub, self.note = self.read()
        except Exception:      # noqa: BLE001 — сломанный список не должен ронять разговор
            self.items, self.sub, self.note = [], "Не получилось прочитать", ""
        lines = -(-len(self.items) // self.cols)
        high = PAD + HEAD + lines * (TILE + GAP) - (GAP if lines else 0) + (FOOT if self.action or self.note else 0) + PAD
        if high != self.height():
            self.setFixedHeight(high)
        self.update()

    def rects(self):
        wide = (WIDE - 2 * PAD - GAP * (self.cols - 1)) / self.cols
        return [QRectF(PAD + (i % self.cols) * (wide + GAP), PAD + HEAD + (i // self.cols) * (TILE + GAP), wide, TILE)
                for i in range(len(self.items))]

    def button(self):
        if not self.action:
            return QRectF()
        from ..lens import QFontMetrics, font
        wide = QFontMetrics(font(13, True)).horizontalAdvance(self.action) + 36
        return QRectF(WIDE - PAD - wide, self.height() - PAD - 36, wide, 36)

    def spot(self, at):
        if self.button().contains(at):
            return -1
        return next((i for i, r in enumerate(self.rects()) if r.contains(at)), None)

    def mouseMoveEvent(self, event):
        self.hover = self.spot(event.position())
        self.setCursor(Qt.ArrowCursor if self.hover is None else Qt.PointingHandCursor)
        self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.press(self.spot(event.position()))

    def keyPressEvent(self, event):
        total = len(self.items) + bool(self.action)
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -self.cols, Qt.Key_Down: self.cols}.get(event.key())
        if step and total:
            self.at = (self.at + step) % total
            self.hover = self.at if self.at < len(self.items) else -1
            return self.update()
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter) and total:
            return self.press(self.at if self.at < len(self.items) else -1)
        super().keyPressEvent(event)

    def press(self, spot):
        if spot is None:
            return
        if spot < 0:
            self.main()
        else:
            self.pressed(spot)
        self.reload()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        glasscard.frame(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5))
        p.drawImage(QRectF(PAD - 4, PAD - 4, 48, 48), voiceparts.badge(self.glyph))
        text(p, QRectF(PAD + 52, PAD + 2, WIDE - 2 * PAD - 52, 20), self.title, 15, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(PAD + 52, PAD + 22, WIDE - 2 * PAD - 52, 17), self.sub, 12, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        for i, (rect, (name, hint, on)) in enumerate(zip(self.rects(), self.items)):
            ask.Card.paint_tile(self, p, rect, on, self.hover == i)
            wide = rect.width() - (26 if on else 20)
            text(p, QRectF(rect.left() + 10, rect.top() + 6, wide, 18), name, 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(rect.left() + 10, rect.top() + 23, wide, 16), hint, 11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        button = self.button()
        if self.note:
            from ..lens import QFontMetrics, font
            wide = min(WIDE - 2 * PAD - button.width() - 8, QFontMetrics(font(12, True)).horizontalAdvance(self.note) + 30)
            pill = QRectF(PAD, self.height() - PAD - 36, wide, 36)
            p.setPen(Qt.NoPen)
            p.setBrush(voiceparts.fill())
            p.drawRoundedRect(pill, 18, 18)
            text(p, pill.adjusted(12, 0, -12, 0), self.note, 12, T["mu"], 700, elide=True)
        if self.action:
            ink = QColor(T["fg"])
            if self.hover == -1:
                button = button.translated(0, -1)
            p.setPen(Qt.NoPen)
            p.setBrush(ink)
            p.drawRoundedRect(button, 18, 18)
            text(p, button, self.action, 13, T["bg"], 700)


class SwitchCard(Tiles):
    title, glyph, action = "Инструменты", "art:app", "Выключить всё"
    KEYS = ("qwerty", "visor", "clicker", "dock", "widget", "dictate")

    def __init__(self, made, page, fresh):
        self.said = ""
        super().__init__(page)

    def on(self, key):
        if key == "dictate":
            return bool(self.host.settings.get("dictate_on"))
        return bool(switches.state(self.host, key))

    def read(self):
        items = [(switches.TOOLS[k][0] if k != "dictate" else "Диктовка",
                  "работает" if self.on(k) else "выключено", self.on(k)) for k in self.KEYS]
        count = sum(on for *_, on in items)
        return items, f"Включено {count} из {len(items)}", self.said

    def flip(self, key, on):
        try:
            if key == "dictate":
                works = self.host.dictate.enable(on)
                return "" if works or not on else "Диктовка: клавиша не отвечает"
            said = switches.flip(self.host, key, on)
        except Exception:      # noqa: BLE001
            return "Не получилось переключить"
        return "" if self.on(key) == on else said     # пояснение — только когда не вышло

    def pressed(self, i):
        key = self.KEYS[i]
        self.said = self.flip(key, not self.on(key))

    def main(self):
        self.said = " ".join(filter(None, [self.flip(k, False) for k in self.KEYS if self.on(k)]))


class LockerCard(Tiles):
    title, glyph, cols, action = "Locker", "lock", 2, "Запереть всё"
    SHOWN = 6

    def __init__(self, made, page, fresh):
        self.vault = None
        super().__init__(page)

    def read(self):
        if self.vault is None:
            from ...locker import store
            self.vault = store.Vault()
        records = sorted(self.vault.items().values(), key=lambda r: r["state"] == "locked")
        opened = sum(r["state"] != "locked" for r in records)
        items = [(r["name"], "заперто" if r["state"] == "locked" else "открыто", r["state"] != "locked")
                 for r in records[:self.SHOWN]]
        if not records:
            return [("Пока пусто", "нажми, чтобы открыть Locker", False)], "Ничего не заперто", ""
        more = f" · показаны {self.SHOWN}" if len(records) > self.SHOWN else ""
        sub = (f"Открыто {opened} из {len(records)}" if opened else f"Всё заперто: {len(records)}") + more
        return items, sub, "Открыть: только с PIN"

    def pressed(self, i):
        self.host.open_target("locker")

    def main(self):
        self.host.tools.screen("locker").lock_all()


class ScriptsCard(Tiles):
    title, glyph, cols = "Сценарии", "art:play", 2
    SHOWN = 6

    def __init__(self, made, page, fresh):
        self.pick, self.said, self.ids = 0, "", []
        super().__init__(page)
        from ...hotkey import service
        self.service = service.shared(self.host)
        self.service.ended.connect(self.ended)
        self.reload()

    @property
    def action(self):
        if not getattr(self, "ids", None):
            return "Открыть HotKey"
        running = getattr(self, "service", None) and self.chosen() in self.service.running
        return "Идёт…" if running else "Запустить"

    def chosen(self):
        return self.ids[min(self.pick, len(self.ids) - 1)] if self.ids else None

    def read(self):
        from ...hotkey import ready
        service = getattr(self, "service", None)
        all_ = service.all if service else ready.load()
        shown = [one for one in all_ if one["steps"]][:self.SHOWN]
        self.ids = [one["id"] for one in shown]
        items = [(one["name"], ready.when_text(one["when"]), i == min(self.pick, len(shown) - 1))
                 for i, one in enumerate(shown)]
        return items, "HotKey" if items else "Пока ни одного сценария", self.said

    def pressed(self, i):
        self.pick, self.said = i, ""

    def main(self):
        one = self.service.find(self.chosen()) if self.ids else None
        if one is None:
            return self.host.open_target("hotkey")
        self.said = "" if self.service.go(one) else "Уже идёт или не запустился"

    def ended(self, ident, line, good):
        if ident in self.ids:
            self.said = line if not good else "Готово"
            self.reload()
