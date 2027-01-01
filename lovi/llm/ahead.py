"""«Понял на лету»: человек ещё пишет, а над полем уже видно, каким инструментом LOVI это сделает и что понял.

Чего не хватает (файла), показано пунктиром. Разбор — те же правила, что и при отправке, без модели."""
import os
import re

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..widgets import T, reduced_motion
from . import chain, lens, skills, toolbook

HIGH, PAD = 52, 14                  # высота плашки и поле под тень
FORMATS = ((".mp4", "видео", "video"), (".mp3", "звук", "music"), (".jpg", "фото", "image"), (".pdf", "PDF", "file"),
           (".docx", "документ", "file"), (".xlsx", "таблицу", "sheet"), (".zip", "архив", "pack"), (".cdr", "макет", "file"))
QUIET = ("card_control", "switch")


def read(question, files=()):
    """Что будет сделано: {"name", "glyph", "chips", "need", "icon", "steps"} или None."""
    said = question.strip()
    if not 3 <= len(said) <= 200 or said.startswith("/") or re.match(r"(как|почему|зачем|что такое)\b", said.lower()):
        return None
    steps, need, sign = skills.understand(said, list(files)), "", ""
    if not steps and not files:
        fits = []
        low = said.lower()
        for ext, name, icon in FORMATS:
            found = skills.understand(said, ["/нет/файл" + ext])
            if found and skills.SKILLS[found[0][0]].fits("a" + ext):
                fits.append((name[:4] in low, name, icon, found))
        if fits:
            fits.sort(key=lambda one: not one[0])       # «сожми видео»: первым стоит названное
            _, need, sign, steps = fits[0]
            if len(fits) > 1 and not fits[0][0]:
                need, sign = "файл", "file"
    if not steps:
        tool = "" if files else toolbook.named(said)
        if not tool:
            return None
        return {"name": skills.PLACES[tool], "glyph": "star", "chips": [], "need": "", "icon": "", "steps": []}
    if steps[0][0] in QUIET:
        return None
    key, args = steps[0]
    name, glyph, _ = chain.look(key)
    tip = chain.tip(key, args)
    plain = skills.SKILLS[key].say.split(" (")[0]
    chips = [] if tip == plain else [tip]
    if key == "make_qr" and (args or {}).get("text"):
        chips = [str(args["text"])]
    chips += ["потом " + chain.look(k)[0].lower() for k, _ in steps[1:4]]
    return {"name": name, "glyph": glyph, "chips": chips, "need": need, "icon": sign, "steps": steps}


class Ahead(QWidget):
    """Плашка над полем: выплывает из него, новые слова встают капельками."""
    go = Signal()           # нажали на плашку: отправить
    file = Signal()         # нажали на пунктир: приложить файл

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedHeight(HIGH + PAD * 2)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.found, self.goal = None, 0.0
        self.share, self.wide = 0.0, 0.0
        self.births = {}                    # капелька → сколько уже выросла
        self.anchor = QPointF()
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.step)
        self.hide()

    def parts(self):
        """[(вид, текст, значок, ширина)] слева направо после значка инструмента."""
        if not self.found:
            return []
        bold, small = QFontMetricsF(font(14)), QFontMetricsF(font(12))
        rows = [("name", self.found["name"], "", bold.horizontalAdvance(self.found["name"]) + 12)]
        for chip in self.found["chips"]:
            chip = small.elidedText(chip, Qt.ElideRight, 190)
            rows.append(("chip", chip, "", small.horizontalAdvance(chip) + 26))
        if self.found["need"]:
            text = "добавь " + self.found["need"]
            rows.append(("need", text, self.found["icon"], small.horizontalAdvance(text) + 46))
        elif self.found.get("file"):
            text = small.elidedText(self.found["file"], Qt.ElideMiddle, 190)
            rows.append(("file", text, "file", small.horizontalAdvance(text) + 46))
        return rows

    def length(self):
        return 54 + sum(row[3] + 6 for row in self.parts()) + 6

    def show_for(self, found, left, bottom):
        """left, bottom — угол над полем ввода в координатах родителя."""
        self.anchor = QPointF(left, bottom)
        if found:
            fresh = self.goal == 0.0
            self.found = found
            keys = {row[:2] for row in self.parts()}
            self.births = {k: self.births.get(k, 0.0) if not fresh else 0.0 for k in keys}
            if fresh and self.share < .05:
                self.wide = self.length()
            self.setAccessibleName(" ".join([found["name"], *found["chips"]]))
        self.goal = 1.0 if found else 0.0
        if reduced_motion():
            self.share, self.wide = self.goal, self.length()
            self.births = dict.fromkeys(self.births, 1.0)
        self.place()
        if self.goal and not self.isVisible():
            self.show()
        self.raise_()
        self.clock.start()

    def drop(self):
        """Сразу убрать: просьба ушла, дальше летит реплика."""
        self.goal = self.share = 0.0
        self.clock.stop()
        self.hide()

    def place(self):
        self.setGeometry(round(self.anchor.x()) - PAD, round(self.anchor.y()) - HIGH - 10 - PAD,
                         round(max(self.wide, self.length())) + PAD * 2 + 30, HIGH + PAD * 2)

    def step(self):
        def near(value, goal, pace):
            value += (goal - value) * pace
            return goal if abs(goal - value) < .004 * max(1.0, abs(goal)) else value
        self.share = near(self.share, self.goal, .2)
        self.wide = near(self.wide, self.length(), .24)
        for key in self.births:
            self.births[key] = min(1.0, self.births[key] + .06)
        if self.share == self.goal and self.wide == self.length() and all(v >= 1 for v in self.births.values()):
            self.clock.stop()
            if not self.goal:
                self.hide()
        self.update()

    def spots(self):
        x = PAD + 54.0
        for row in self.parts():
            yield row, QRectF(x, PAD + 10, row[3], 32)
            x += row[3] + 6

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton or not self.goal:
            return
        for row, box in self.spots():
            if row[0] == "need" and box.adjusted(0, -10, 0, 10).contains(event.position()):
                return self.file.emit()
        self.file.emit() if self.found and self.found["need"] else self.go.emit()

    def paintEvent(self, _):
        if self.share <= 0:
            return
        from .. import voiceparts
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.setOpacity(min(1.0, self.share * 1.2))
        p.translate(0, (1 - self.share) * 26)
        box = QRectF(PAD, PAD, self.wide, HIGH)
        for grow, alpha in ((9, 7), (5, 10), (2, 14)):              # мягкая тень
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 4, grow, grow + 4), 26 + grow, 26 + grow)
        p.setBrush(QColor(T["card"]))
        p.setPen(QPen(QColor(T["line"]), 1.2))
        p.drawRoundedRect(box, 26, 26)
        p.setClipRect(box)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        ball = QRectF(PAD + 9, PAD + 9, 34, 34)
        p.drawEllipse(ball)
        glyph = self.found["glyph"]
        (voiceparts.EXTRA.get(glyph) or voiceparts.sign)(p, glyph, QRectF(ball.center().x() - 9, ball.center().y() - 9, 18, 18), QColor(T["on"]))
        back = QEasingCurve(QEasingCurve.OutBack)
        for (kind, text, icon, _w), spot in self.spots():
            born = self.births.get((kind, text), 1.0)
            if born <= 0:
                continue
            k = back.valueForProgress(born)
            p.save()
            p.setOpacity(p.opacity() * min(1.0, born * 1.6))
            if kind != "name":
                p.translate(spot.center())
                p.scale(k, k)
                p.translate(-spot.center())
            if kind == "name":
                p.setFont(font(14))
                p.setPen(QColor(T["fg"]))
                p.drawText(spot, Qt.AlignLeft | Qt.AlignVCenter, text)
            else:
                need = kind == "need"
                p.setBrush(Qt.NoBrush if need else QColor(T["soft"]))
                p.setPen(QPen(QColor(T["mu"]), 1.3, Qt.DashLine) if need else Qt.NoPen)
                p.drawRoundedRect(spot.adjusted(.7, .7, -.7, -.7), 15.5, 15.5)
                ink = QColor(T["mu" if need else "fg"])
                words = spot
                if icon:
                    lens.draw(p, icon, QPointF(spot.x() + 20, spot.center().y()), 16, ink)
                    words = spot.adjusted(20, 0, 0, 0)
                p.setFont(font(12))
                p.setPen(ink)
                p.drawText(words, Qt.AlignCenter, text)
            p.restore()
        p.end()


def named_file(files):
    """Подпись приложенного: имя одного файла или сколько их."""
    if not files:
        return ""
    return os.path.basename(files[0]) if len(files) == 1 else f"{len(files)} файла" if len(files) < 5 else f"{len(files)} файлов"
