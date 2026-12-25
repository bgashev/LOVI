"""«Что дальше»: под готовым результатом выкатываются просьбы по делу. Нажал — чат выполнил её с этим же файлом."""
import os

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

from ..parts import font
from ..widgets import T, reduced_motion
from . import lens, skills

VIDEO, AUDIO, PHOTO, PDF = skills.VIDEO, skills.AUDIO, skills.PHOTO, skills.PDF
# что делали, значок, надпись, просьба, для каких файлов. Каждую просьбу чат понимает без модели (проверяет тест)
WISHES = (
    (("remove_background",), "lens:upscale", "Увеличить", "увеличь фото", PHOTO),
    (("upscale", "photo_filter", "photo_adjust", "erase_object", "fill_photo"), "cut", "Убрать фон", "убери фон", PHOTO),
    (("remove_background", "photo_filter", "photo_adjust", "upscale", "scan_document"), "file", "В PDF", "переведи в pdf", PHOTO),
    (("download", "trim", "video_edit"), "size", "Сжать", "сожми", VIDEO),
    (("download", "video_edit", "trim", "compress"), "music", "Только звук", "вытащи звук", VIDEO),
    (("download", "trim", "convert"), "mic", "Убрать голос", "убери голос", AUDIO),
    (("download", "remove_voice", "analyze_audio", "convert"), "sheet", "Ноты", "сделай ноты", AUDIO),
    (("pdf_join", "pdf_pages", "convert", "pdf_split", "pdf_rotate", "scan_document"), "list", "Номера листов", "пронумеруй страницы", PDF),
    (("pdf_join", "pdf_marks", "scan_document", "pdf_ocr", "make_document"), "size", "Сжать", "сожми", PDF),
    (("pdf_join", "pdf_marks", "pdf_stamp", "make_document"), "lock", "Пароль", "поставь пароль", PDF),
)
ICONS = {"lens:upscale": "fit", "cut": "image", "size": "down", "lock": "panel"}
MOST = 3


def offer(made):
    """[(значок, надпись, просьба)] к готовой работе; пусто — предложить нечего."""
    files = [f for f in made.get("files") or [] if os.path.isfile(f)]
    if made.get("state") != "done" or not files:
        return []
    done = {made.get("key")} | {step.get("key") for step in made.get("chain") or []}
    ext, found = os.path.splitext(files[0])[1].lower(), []
    if "compress" in done and len(files) == 1:
        half = os.path.getsize(files[0]) / 1048576 / 2
        if half >= 1:
            found.append(("down", "Ещё меньше", f"сожми до {half:.0f} мб"))
    for keys, icon, name, wish, kinds in WISHES:
        if done & set(keys) and ext in kinds and all(name != row[1] for row in found):
            found.append((ICONS.get(icon, icon), name, wish))
    found = found[:MOST]
    if "to_phone" not in done:
        found.append(("phone", "На телефон", "отправь на телефон"))
    return found


class Next(QAbstractButton):
    """Кнопка, которая выкатывается из-под карточки слева направо."""

    def __init__(self, icon, text, parent):
        super().__init__(parent)
        self.icon_name, self.share = icon, 0.0
        self.setText(text)
        self.setAccessibleName(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedSize(self.sizeHint())

    def sizeHint(self):
        return QSize(QFontMetrics(font(12)).horizontalAdvance(self.text()) + 50, 38)

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        if self.share <= 0:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setOpacity(min(1.0, self.share * 1.5))
        k = QEasingCurve(QEasingCurve.OutBack).valueForProgress(self.share)
        p.translate(-26 * (1 - k), 0)
        hot = self.underMouse() or self.hasFocus()
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isDown():
            box = box.adjusted(1.5, 1.5, -1.5, -1.5)
        p.setBrush(QColor(T["ac"] if hot else T["soft"]))
        p.setPen(QPen(QColor(T["fg"]), 1.2) if self.hasFocus() else Qt.NoPen)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        ink = QColor(T["on"] if hot else T["fg"])
        lens.draw(p, self.icon_name, QPointF(box.x() + 21, box.center().y()), 17, ink)
        p.setPen(ink)
        p.setFont(font(12))
        p.drawText(box.adjusted(35, 0, -13, 0), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        p.end()


class After(QWidget):
    said = Signal(str)
    LAG = 90

    def __init__(self, rows, lively=True):
        super().__init__()
        line = QHBoxLayout(self)
        line.setContentsMargins(0, 8, 0, 2)
        line.setSpacing(7)
        self.buttons = []
        for icon, text, wish in rows:
            one = Next(icon, text, self)
            one.clicked.connect(lambda _=False, wish=wish: self.said.emit(wish))
            line.addWidget(one)
            self.buttons.append(one)
        line.addStretch()
        self.roll = QVariantAnimation(self)
        whole = 420 + self.LAG * (len(rows) - 1)
        self.roll.setDuration(whole)
        self.roll.setStartValue(0.0)
        self.roll.setEndValue(float(whole))
        self.roll.valueChanged.connect(self.step)
        if lively and not reduced_motion():
            self.roll.start()
        else:
            self.step(whole)

    def step(self, time):
        for n, one in enumerate(self.buttons):
            one.share = max(0.0, min(1.0, (float(time) - n * self.LAG) / 420))
            one.update()
