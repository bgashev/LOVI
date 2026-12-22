"""Насколько верить результату. Метка на карточке только там, где есть что сказать: без метки —
результат точный (обрезка, формат, листы PDF)."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QWidget

from .. import voiceparts
from ..widgets import T
from . import lens

ABOUT, MADE = "Примерно", "Придумано"
# действие → (метка, почему); для «Увеличить» смотря чем
WHY = {
    "piano_notes": (ABOUT, "ноты подобраны на слух, сверь сложные места"),
    "analyze_audio": (ABOUT, "темп и аккорды определены на слух"),
    "transcribe": (ABOUT, "проверь имена, числа и названия"),
    "pdf_ocr": (ABOUT, "проверь числа и фамилии"),
    "screen_text": (ABOUT, "проверь числа"),
    "remove_voice": (ABOUT, "могут остаться следы голоса"),
    "vectorize": (ABOUT, "кривые построены заново, сверь мелочи перед резкой"),
    "erase_object": (MADE, "фон под предметом дорисован"),
    "fill_photo": (MADE, "фон под предметом дорисован"),
}


def of(steps):
    """[метка, почему] самого сомнительного шага или None."""
    found = []
    for key, args in steps:
        if key == "upscale" and (args or {}).get("model") == "redraw":
            found.append((MADE, "детали дорисованы, для работы на заказ не бери"))
        elif key in WHY:
            found.append(WHY[key])
    found.sort(key=lambda item: item[0] != MADE)
    return list(found[0]) if found else None


class Badge(QWidget):
    """Капсула «Примерно» и пара слов рядом."""

    def __init__(self, mark, why):
        super().__init__()
        self.mark, self.why = mark, why
        self.setFixedHeight(26)
        self.setAccessibleName(f"{mark}: {why}")
        self.setToolTip(why)

    def pill(self):
        return QFontMetrics(lens.font(12, True)).horizontalAdvance(self.mark) + 22

    def sizeHint(self):
        return QSize(self.pill() + 10 + QFontMetrics(lens.font(12, False)).horizontalAdvance(self.why), 26)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        wide = self.pill()
        made = self.mark == MADE
        back = QColor(T["ac"])
        back.setAlphaF(.16)
        p.setPen(Qt.NoPen)
        p.setBrush(back if made else voiceparts.cool())
        p.drawRoundedRect(QRectF(0, 1, wide, 24), 12, 12)
        p.setFont(lens.font(12, True))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(0, 1, wide, 24), Qt.AlignCenter, self.mark)
        p.setFont(lens.font(12, False))
        p.setPen(QColor(T["mu"]))
        room = self.width() - wide - 10
        p.drawText(QRectF(wide + 10, 1, room, 24), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.why, Qt.ElideRight, int(room)))
