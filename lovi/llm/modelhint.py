"""Плашка в разговоре: какую нейросеть лучше выбрать или докачать прямо сейчас."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QPainterPath, QColor, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T
from . import catalog, lens, media, store

WIDE, PAD, HEAD, ROW, FOOT = 430, 14, 48, 52, 48
CODE = r"(напиши|сделай|исправь|почини)\b.{0,40}\b(скрипт|код|программ|функци|макрос)|\bна (python|javascript|powershell)\b|\b(python|javascript|powershell)[- ]?скрипт"


def _size(gb):
    return f"{gb:.1f} ГБ".replace(".", ",")


def _option(model, about, have):
    return {"key": model["key"], "name": model["name"], "about": about,
            "size": "есть" if have else _size(model["gb"]), "gb": model["gb"], "have": have}


def pictures(kind, has, ram):
    """Нет модели картинок или видео: до трёх вариантов, сначала те, что пойдут."""
    order = {"ok": 0, "tight": 1, "no": 2}
    found = sorted(media.KINDS[kind], key=lambda m: order[store.fit(m["gb"], ram)])[:3]
    options = [_option(m, m["about"], has(m["key"])) for m in found]
    return {"title": "Чем рисовать?" if kind == "image" else "Чем снимать видео?",
            "sub": "Подобрал под этот компьютер", "foot": "Скачается один раз", "options": options}


def kazakh(has):
    model = media.find("issai")
    return {"title": "Казахский голос", "sub": "Другие голоса прочитают его с ошибками",
            "foot": "Скачается один раз",
            "options": [_option(model, "Единственный казахский голос в программе",
                                has(model["key"]))]}


def code(current, has, ram):
    """Код поручен лёгкой модели, а компьютер тянет посильнее. None — советовать нечего."""
    mine = catalog.find(current)
    if not mine or mine["gb"] >= 4:
        return None
    better = [m for m in catalog.models() if m["gb"] >= 4.5 and m["key"].startswith("qwen")
              and (has(m["key"]) or store.fit(m["gb"], ram) == "ok")]
    if not better:
        return None
    best = min(better, key=lambda m: (not has(m["key"]), m["gb"]))
    return {"title": "Кому поручить код?", "sub": f"Сейчас выбрана {mine['name']}",
            "foot": "Можно сменить в любой момент",
            "options": [_option(mine, "Уже на компьютере, быстрее", True),
                        _option(best, "Сильнее в коде", has(best["key"]))]}


class Hint(QWidget):
    chosen = Signal(dict)
    stop = Signal()       # нажали «Отменить» во время скачивания

    def __init__(self, made):
        super().__init__()
        self.data = made["hint"]
        self.options = self.data["options"]
        self.pick, self.spot, self.share, self.stage = 0, 0.0, None, ""
        self.setFixedSize(WIDE, PAD * 2 + HEAD + ROW * len(self.options) + 8 + FOOT)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Выбор нейросети")
        self.glide = QVariantAnimation(self)
        self.glide.setDuration(380)
        self.glide.setEasingCurve(QEasingCurve.InOutCubic)
        self.glide.valueChanged.connect(self.move_spot)

    def move_spot(self, value):
        self.spot = value
        self.update()

    def choose(self, number):
        if self.share is not None or not 0 <= number < len(self.options):
            return
        self.pick = number
        self.glide.stop()
        self.glide.setStartValue(float(self.spot))
        self.glide.setEndValue(float(number))
        self.glide.start()

    def caption(self):
        item = self.options[self.pick]
        return "Выбрать" if item["have"] else f"Докачать {item['size']}"

    def row(self, number):
        return QRectF(PAD + 4, PAD + HEAD + 4 + number * ROW, WIDE - PAD * 2 - 8, ROW - 4)

    def button(self):
        return QRectF(WIDE - PAD - 150, self.height() - PAD - 34, 150, 34)

    def downloading(self, share, stage):
        self.share, self.stage = share, stage
        self.update()

    def stopped(self):
        self.share, self.stage = None, ""
        self.update()

    def go(self):
        if self.share is not None:
            return self.stop.emit()
        if self.share is None:
            self.chosen.emit({"key": self.options[self.pick]["key"]})

    def mouseMoveEvent(self, event):
        spot = event.position()
        hot = self.button().contains(spot) or any(self.row(i).contains(spot)
                                                 for i in range(len(self.options)))
        self.setCursor(Qt.PointingHandCursor if hot and (self.share is None or self.button().contains(spot))
                       else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        spot = event.position()
        if self.button().contains(spot):
            return self.go()
        for i in range(len(self.options)):
            if self.share is None and self.row(i).contains(spot):
                self.choose(i)

    def keyPressEvent(self, event):
        step = {Qt.Key_Up: -1, Qt.Key_Down: 1}.get(event.key())
        if step:
            return self.choose(self.pick + step)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.go()
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        lens.slab(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 20)
        glow = QRadialGradient(QPointF(PAD + 13, PAD + 12), 26)
        glow.setColorAt(0, QColor("#FFFFFF"))
        glow.setColorAt(.75, QColor(T["ac"]))
        glow.setColorAt(1, QColor(T["ac"]))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawRoundedRect(QRectF(PAD, PAD, 34, 34), 12, 12)
        left = PAD + 45
        self.words(p, QRectF(left, PAD, WIDE - left - PAD, 18), self.data["title"], 14, True, "fg")
        self.words(p, QRectF(left, PAD + 18, WIDE - left - PAD, 16), self.data["sub"], 12, False,
                   "mu")
        plate = QRectF(PAD, PAD + HEAD, WIDE - PAD * 2, ROW * len(self.options) + 4)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor("#FFFFFF") if not lens.dark() else QColor(T["card"]))
        p.drawRoundedRect(plate, 16, 16)
        ink = self.row(0).translated(0, self.spot * ROW)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(29, 27, 24, 34))
        p.drawRoundedRect(ink.translated(0, 3), 12, 12)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(ink, 12, 12)
        for i, item in enumerate(self.options):
            box = self.row(i)
            color = "bg" if ink.contains(box.center()) else "fg"
            name = item["name"] + ("  · советую" if i == 0 and len(self.options) > 2 else "")
            self.words(p, box.adjusted(12, 6, -80, -22), name, 13, True, color)
            self.words(p, box.adjusted(12, 25, -80, -4), item["about"], 11, False, color, .7)
            self.words(p, box.adjusted(0, 0, -12, 0), item["size"], 12, True, color,
                       align=Qt.AlignRight)
        under = self.button()
        note = QRectF(PAD, under.top(), under.left() - PAD - 8, under.height())
        self.words(p, note, self.stage or self.data["foot"], 11, False, "mu")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"] if self.share is None else T["line"]))
        p.drawRoundedRect(under, 17, 17)
        if self.share is not None:   # полоса хода прямо на кнопке
            p.save()
            clip = QPainterPath()
            clip.addRoundedRect(under, 17, 17)
            p.setClipPath(clip)
            fill = QColor(T["ac"])
            fill.setAlphaF(.28)
            p.setBrush(fill)
            p.drawRect(QRectF(under.left(), under.top(), under.width() * self.share, under.height()))
            p.restore()
        p.setFont(font(13, True))
        p.setPen(QColor("#FFFFFF" if self.share is None else T["fg"]))
        p.drawText(under, Qt.AlignCenter, self.caption() if self.share is None
                   else f"Отменить · {int(self.share * 100)} %")
        p.end()

    def words(self, p, box, value, size, bold, color, alpha=1.0, align=Qt.AlignLeft):
        ink = QColor(T[color])
        ink.setAlphaF(alpha)
        p.setPen(ink)
        p.setFont(font(size, bold))
        value = p.fontMetrics().elidedText(value, Qt.ElideRight, int(box.width()))
        p.drawText(box, align | Qt.AlignVCenter, value)
