"""«Капля-приёмник»: вход в «Улов». Маленькая кнопка в верхней строке с живым кольцом
загрузки; по нажатию разрастается в панель (переливом занимается feed и spill)."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton

from .parts import font
from .widgets import T, animate, reduced_motion

SIZE = 34


def count_word(count):
    if count % 10 == 1 and count % 100 != 11:
        return "файл"
    return "файла" if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else "файлов"


class Catcher(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(SIZE, SIZE)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName("Улов")
        self.share, self.title, self.note, self.fresh = None, "", "", False
        # смена значка: прежний тает и сжимается, новый вырастает на его месте
        self.kind, self.was, self.mix, self.swap, self.ring = "idle", "idle", 1.0, None, 0.0
        self.hide()

    def turn(self, kind):
        if kind == self.kind:
            return
        self.was, self.kind, self.mix = self.kind, kind, 0.0
        if self.swap:
            try:
                self.swap.stop()
            except RuntimeError:
                pass
        if self.isHidden() or reduced_motion():
            self.mix = 1.0
        else:
            self.swap = animate(self, 0.0, 1.0, 320, self.mixed)

    def mixed(self, value):
        self.mix = value
        self.update()

    def sync(self, tasks, fresh=False):
        """Что писать в подсказке и сколько залить в кольце; fresh — только что докачали."""
        running = [t for t in tasks if t.status == "run"]
        total = f"Улов · {len(tasks)} {count_word(len(tasks))}"
        if running:
            share = sum(t.progress or 0.0 for t in running) / len(running)
            share = min(max(share, 0.0), 1.0)
            title = running[0].title
            note = (f"Качаю {len(running)} · " if len(running) > 1 else "Качаю · ") + total
        else:
            share = None
            title = ("Поймано!" if fresh else tasks[0].title) if tasks else "Улов пока пуст"
            note = total
        fresh = fresh and not running
        state = (None if share is None else int(share * 100), title, note, fresh)
        if state != (None if self.share is None else int(self.share * 100),
                     self.title, self.note, self.fresh):
            self.share, self.title, self.note, self.fresh = share, title, note, fresh
            short = title if len(title) <= 48 else title[:47].rstrip() + "…"
            self.ring = self.ring if share is None else share
            self.turn("run" if share is not None else "fresh" if fresh else "idle")
            progress = "" if share is None else f" · {int(share * 100)}%"
            self.setToolTip(f"{short}\n{note}{progress}")
            self.setAccessibleName(f"Открыть улов. {title}. {note}")
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        centre = QPointF(SIZE / 2, SIZE / 2)
        if (self.underMouse() or self.hasFocus()) and self.kind != "fresh":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawEllipse(self.rect())
        for kind, share in ((self.was, 1 - self.mix), (self.kind, self.mix)):
            if share <= 0:
                continue
            p.save()
            p.setOpacity(share)
            p.translate(centre)
            p.scale(.6 + .4 * share, .6 + .4 * share)
            p.translate(-centre)
            self.glyph(p, kind, centre)
            p.restore()

    def glyph(self, p, kind, c):
        if kind == "run":
            ring = QRectF(3, 3, SIZE - 6, SIZE - 6)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["line"]), 2.6))
            p.drawEllipse(ring)
            p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(ring, 90 * 16, -int(360 * 16 * self.ring))
            p.setFont(font(9))
            p.setPen(QColor(T["fg"]))
            p.drawText(self.rect(), Qt.AlignCenter, str(int(self.ring * 100)))
            return
        fresh = kind == "fresh"
        if fresh:  # только что поймали: кнопка загорается
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(c, 15, 15)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["on" if fresh else "fg"]), 1.6, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        p.drawLine(c + QPointF(0, -7), c + QPointF(0, 2))
        p.drawPolyline([c + QPointF(-4, -2), c + QPointF(0, 2), c + QPointF(4, -2)])
        p.drawPolyline([c + QPointF(-8, 3), c + QPointF(-8, 7), c + QPointF(8, 7),
                        c + QPointF(8, 3)])
