"""Карточка в разговоре: какую нейросеть взять или докачать прямо сейчас («C · Сравнение»)."""
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QWidget

from .. import voiceparts
from ..widgets import T
from . import catalog, lens, media, store
from .cards import kit
from .erasecard import Chip

CODE = r"(напиши|сделай|исправь|почини)\b.{0,40}\b(скрипт|код|программ|функци|макрос)|\bна (python|javascript|powershell)\b|\b(python|javascript|powershell)[- ]?скрипт"
FIT = {"ok": "пойдёт", "tight": "впритык", "no": "не потянет"}
CODE_RATES = ("Код", "Рассуждения", "Скорость")


def _size(gb):
    return f"{gb:.1f} ГБ".replace(".", ",")


def _rates(model):
    """Оценки 1–5 для сравнения: у картинок свои, у текстовых — из каталога."""
    if model.get("rate"):
        return [list(pair) for pair in model["rate"] if pair[0] != "Слабый ПК"][:3]
    marks = dict(zip(catalog.RATE_NAMES, catalog.RATES.get(model["key"], ())))
    return [[name, marks[name]] for name in CODE_RATES if name in marks]


def _option(model, about, have, ram, rec=False):
    return {"key": model["key"], "name": model["name"], "about": about,
            "size": "есть" if have else _size(model["gb"]), "gb": model["gb"], "have": have,
            "fit": store.fit(model["gb"], ram), "rates": _rates(model), "rec": rec}


def _memory(ram):
    return f" · {ram:g} ГБ памяти".replace(".", ",") if ram else ""


def pictures(kind, has, ram):
    """Нет модели картинок: что скачать, сначала те, что пойдут."""
    order = {"ok": 0, "tight": 1, "no": 2}
    found = sorted(media.KINDS[kind], key=lambda m: order[store.fit(m["gb"], ram)])[:3]
    options = [_option(m, m["about"], has(m["key"]), ram, i == 0 and len(found) > 2)
               for i, m in enumerate(found)]
    return {"title": "Чем рисовать?", "icon": "brush",
            "sub": "Подобрал под этот компьютер" + _memory(ram), "foot": "Скачается один раз",
            "options": options}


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
    return {"title": "Кому поручить код?", "icon": "models", "base": 0,
            "sub": f"Сейчас выбрана {mine['name']}", "foot": "Можно сменить в любой момент",
            "options": [_option(mine, "Уже на компьютере, быстрее", True, ram),
                        _option(best, "Сильнее в коде", has(best["key"]), ram, True)]}


def _wash(alpha):
    tone = QColor(T["ac"])
    tone.setAlphaF(alpha)
    return tone


def _tag(p, x, y, text="советую"):
    """Метка «советую»: лёгкая заливка акцента, акцентные буквы."""
    p.setFont(lens.font(10, True))
    wide = p.fontMetrics().horizontalAdvance(text) + 14
    box = QRectF(x, y, wide, 18)
    p.setPen(Qt.NoPen)
    p.setBrush(_wash(.14))
    p.drawRoundedRect(box, 9, 9)
    p.setPen(QColor(T["ac"]))
    p.drawText(box, Qt.AlignCenter, text)
    return wide


class Seg(QWidget):
    """Переключатель моделей на одной подложке, по размеру слов. Выбранная — тонкий контур."""

    picked = Signal(int)

    def __init__(self, names, limit):
        super().__init__()
        self.names, self.current, self.locked = names, 0, False
        self.setFixedHeight(36)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Нейросети на выбор")
        metrics = QFontMetrics(lens.font(12, True))
        self.widths = [metrics.horizontalAdvance(n) + 26 for n in names]
        room = limit - 8 - 3 * (len(names) - 1)
        if sum(self.widths) > room:      # длинные имена: делим поровну, лишнее в многоточие
            self.widths = [room / len(names)] * len(names)
        self.setFixedWidth(round(sum(self.widths) + 8 + 3 * (len(names) - 1)))

    def slot(self, number):
        x = 4 + sum(self.widths[:number]) + 3 * number
        return QRectF(x, 4, self.widths[number], 28)

    def set(self, number, tell=True):
        if self.locked or not 0 <= number < len(self.names) or number == self.current:
            return
        self.current = number
        self.update()
        if tell:
            self.picked.emit(number)

    def mousePressEvent(self, event):
        for i in range(len(self.names)):
            if self.slot(i).contains(event.position()):
                self.set(i)

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if step is None:
            return super().keyPressEvent(event)
        self.set(self.current + step)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        p.setFont(lens.font(12, True))
        for i, name in enumerate(self.names):
            box = self.slot(i)
            on = i == self.current
            if on:
                p.setBrush(_wash(.14))
                p.setPen(voiceparts.pick(1.5))
                p.drawRoundedRect(box.adjusted(.75, .75, -.75, -.75), 14, 14)
            p.setPen(QColor(T["ac"] if on else T["mu"] if self.locked else T["fg"]))
            words = p.fontMetrics().elidedText(name, Qt.ElideRight, int(box.width() - 20))
            p.drawText(box, Qt.AlignCenter, words)


class Spec(QWidget):
    """Колодец с выбранной моделью: чем хороша, оценки точками, вес и пойдёт ли здесь."""

    ROW = 24

    def __init__(self, options, base=None):
        super().__init__()
        self.options, self.base, self.pick, self.share = options, base, 0, None
        self.most = max([o.get("gb", 0) for o in options] + [1])
        self.setFixedWidth(kit.WIDE - 32)
        self.fit_height()

    def rows(self):
        item = self.options[self.pick]
        return len(item.get("rates") or ()) + 1 + bool(item.get("fit"))

    def compared(self):
        return self.base is not None and self.pick != self.base and \
            self.options[self.base].get("rates")

    def fit_height(self):
        self.setFixedHeight(12 + 42 + self.rows() * self.ROW + (20 if self.compared() else 0)
                            + (14 if self.share is not None else 0) + 8)

    def show_pick(self, number):
        self.pick = number
        self.fit_height()
        self.update()

    def progress(self, share):
        self.share = share
        self.fit_height()
        self.update()

    def words(self, p, box, text, size, bold=False, colour="fg", align=Qt.AlignLeft):
        p.setFont(lens.font(size, bold))
        p.setPen(QColor(T[colour]))
        p.drawText(box, align | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(text, Qt.ElideRight, int(box.width())))

    def pips(self, p, x, y, value, was=0):
        for k in range(1, 6):
            p.setBrush(QColor(T["ac"]) if k <= value else _wash(.3) if k <= was
                       else voiceparts.cool())
            p.drawRoundedRect(QRectF(x + (k - 1) * 26, y - 3, 22, 6), 3, 3)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        wide = self.width()
        p.setPen(Qt.NoPen)
        p.setBrush(kit.inner())
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        item = self.options[self.pick]
        p.setFont(lens.font(13, True))
        name = p.fontMetrics().elidedText(item["name"], Qt.ElideRight, wide - 110)
        self.words(p, QRectF(12, 12, wide - 24, 20), name, 13, True)
        rec = item.get("rec", self.pick == 0 and len(self.options) > 2)
        if rec:
            p.setFont(lens.font(13, True))
            _tag(p, 12 + p.fontMetrics().horizontalAdvance(name) + 8, 13)
        self.words(p, QRectF(12, 32, wide - 24, 18), item["about"], 11, colour="mu")
        y, left, right = 54, 12, wide - 12
        dots = left + 100
        base = self.options[self.base] if self.compared() else None
        was = dict(map(tuple, base.get("rates") or ())) if base else {}
        for label, value in item.get("rates") or ():
            middle = y + self.ROW / 2
            self.words(p, QRectF(left, y, 96, self.ROW), label, 11, colour="mu")
            p.setPen(Qt.NoPen)
            self.pips(p, dots, middle, value, was.get(label, 0))
            self.words(p, QRectF(dots + 134, y, right - dots - 134, self.ROW), f"{value} из 5", 11,
                       colour="mu", align=Qt.AlignRight)
            y += self.ROW
        middle = y + self.ROW / 2
        self.words(p, QRectF(left, y, 96, self.ROW), "Вес", 11, colour="mu")
        p.setPen(Qt.NoPen)
        p.setBrush(voiceparts.cool())
        p.drawRoundedRect(QRectF(dots, middle - 3, 126, 6), 3, 3)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(dots, middle - 3, max(6.0, 126 * item["gb"] / self.most), 6), 3, 3)
        self.words(p, QRectF(dots + 134, y, right - dots - 134, self.ROW), _size(item["gb"]), 11,
                   colour="mu", align=Qt.AlignRight)
        y += self.ROW
        if item.get("fit"):
            middle = y + self.ROW / 2
            self.words(p, QRectF(left, y, 96, self.ROW), "Этот компьютер", 11, colour="mu")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T[{"ok": "ok", "tight": "mu", "no": "bad"}[item["fit"]]]))
            p.drawEllipse(QPointF(dots + 4, middle), 4, 4)
            self.words(p, QRectF(dots + 14, y, 120, self.ROW), FIT[item["fit"]], 12, True)
            self.words(p, QRectF(dots + 134, y, right - dots - 134, self.ROW),
                       "скачана" if item["have"] else "нужно скачать", 11, colour="mu",
                       align=Qt.AlignRight)
            y += self.ROW
        if base:
            self.words(p, QRectF(left, y + 2, right - left, 18),
                       f"Бледным — сколько у {base['name']}, что выбрана сейчас", 11, colour="mu")
            y += 20
        if self.share is not None:   # ход загрузки: тонкая полоса без ручки
            p.setPen(Qt.NoPen)
            p.setBrush(voiceparts.cool())
            p.drawRoundedRect(QRectF(left, y + 6, right - left, 6), 3, 3)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(left, y + 6, max(6.0, (right - left) * self.share), 6), 3, 3)


class Hint(kit.Card):
    """Сверху переключатель моделей, ниже колодец выбранной, внизу подпись и главная кнопка."""

    chosen = Signal(dict)
    stop = Signal()       # нажали «Отменить» во время скачивания

    def __init__(self, made):
        self.data = made["hint"]
        self.options = self.data["options"]
        self.pick, self.share = 0, None
        super().__init__(self.data.get("icon", "models"), self.data["title"], self.data["sub"])
        self.setAccessibleName("Выбор нейросети")
        self.setFocusPolicy(Qt.StrongFocus)
        self.seg = Seg([o["name"] for o in self.options], kit.WIDE - 32)
        self.seg.picked.connect(self.choose)
        self.row(self.seg, None)
        self.spec = Spec(self.options, self.data.get("base"))
        self.body.addWidget(self.spec)
        self.note = Chip(self.data["foot"])
        self.go_button = lens.Capsule("", self.go, "ink", "down", height=34)
        self.row(self.note, None, self.go_button)
        self.caption()

    def choose(self, number):
        if self.share is not None or not 0 <= number < len(self.options):
            return
        self.pick = number
        self.seg.set(number, False)
        self.spec.show_pick(number)
        self.caption()

    def caption(self):
        if self.share is not None:
            self.go_button.kind, self.go_button.icon_name = "", "stop"
            return self.go_button.setText(f"Отменить · {int(self.share * 100)} %")
        item = self.options[self.pick]
        self.go_button.kind = "ink"
        self.go_button.icon_name = "check" if item["have"] else "down"
        self.go_button.setText("Выбрать" if item["have"] else f"Докачать {item['size']}")

    def downloading(self, share, stage):
        first = self.share is None
        self.share = share
        self.seg.locked = True
        self.seg.update()
        self.spec.progress(share)
        self.note.put(stage or f"Качаю {self.options[self.pick]['name']}")
        if first:
            self.sub.put(f"Качаю {self.options[self.pick]['name']} · можно писать дальше")
        self.caption()

    def stopped(self):
        self.share = None
        self.seg.locked = False
        self.seg.update()
        self.spec.progress(None)
        self.note.put(self.data["foot"])
        self.sub.put(self.data["sub"])
        self.caption()

    def go(self):
        if self.share is not None:
            return self.stop.emit()
        self.chosen.emit({"key": self.options[self.pick]["key"]})

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -1, Qt.Key_Down: 1}.get(event.key())
        if step:
            return self.choose(self.pick + step)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.go()
        super().keyPressEvent(event)
