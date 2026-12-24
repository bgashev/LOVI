"""«Точно выйти?» — если LOVI ещё что-то делает. Отдельное окошко посреди экрана: главное окно в этот
момент обычно спрятано в трей."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget

from . import taskdock
from .parts import font
from .toolparts import heading, painter
from .widgets import T, animate, button

WIDE, PAD, ROW, HEAD, FOOT, MOST = 440, 26, 58, 92, 80, 4


def plural(n):
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} дело"
    return f"{n} дела" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else f"{n} дел"


class Leaving(QWidget):
    def __init__(self, jobs, leave):
        super().__init__(None, Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("Точно выйти?")
        self.jobs, self.leave = jobs, leave         # jobs() — что идёт сейчас; leave() — выйти
        self.list, self.shown, self.rise, self.anim, self.drag = [], {}, 0.0, None, None
        self.stay = button("Остаться", "go", self.close)
        self.go = button("Всё равно выйти", "soft", self.out)
        for item in (self.stay, self.go):
            item.setParent(self)
            item.setFixedHeight(44)
        self.dress()
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.poll)

    def dress(self):
        """Обе кнопки — одинаковые капсулы: отличается только цвет."""
        for item, back, ink in ((self.stay, T["ac"], T["on"]), (self.go, T["soft"], T["fg"])):
            item.setFont(font(14))
            over = QColor(back).lighter(112).name()
            item.setStyleSheet(f"QPushButton {{ background: {back}; color: {ink}; border: none; border-radius: 22px;"
                               f" padding: 0; font-size: 14px; font-weight: 700; }} QPushButton:hover {{ background: {over}; }}")

    def ask(self):
        self.poll()
        self.place()
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self.activateWindow()
        self.stay.setFocus()
        self.anim = animate(self, 0.0, 1.0, 260, self.step, QEasingCurve.OutCubic)
        self.timer.start()

    def step(self, value):
        self.setWindowOpacity(max(0.0, min(1.0, value)))

    def poll(self):
        """Ход живой, пока человек думает; всё доделалось — так и говорим."""
        found = [job for job, _ in self.jobs()]
        if len(found[:MOST]) != len(self.list[:MOST]) or (len(found) > MOST) != (len(self.list) > MOST):
            self.list = found
            self.place()
        self.list = found
        for job in found:
            was = self.shown.get(job.key, job.share)
            self.shown[job.key] = was + (job.share - was) * .4
        self.go.setText("Всё равно выйти" if found else "Выйти")
        self.setAccessibleName(self.head() + ". " + ", ".join(job.name for job in found))
        self.update()

    def head(self):
        return "Точно выйти?" if self.list else "Всё доделано"

    def note(self):
        n = len(self.list)
        return f"Сейчас в процессе {plural(n)}. Если выйти, {'оно прервётся' if n == 1 else 'они прервутся'}." if n \
            else "Ничего не прервётся, можно выходить."

    def place(self):
        rows = min(MOST, len(self.list))
        high = HEAD + rows * ROW + (24 if len(self.list) > MOST else 0) + FOOT
        middle = self.geometry().center() if self.isVisible() else (
            QApplication.screenAt(self.cursor().pos()) or QApplication.primaryScreen()).availableGeometry().center()
        self.setFixedSize(WIDE, high)
        self.move(middle.x() - WIDE // 2, middle.y() - high // 2)
        half = (WIDE - PAD * 2 - 12) // 2
        self.go.setGeometry(PAD, high - 66, half, 44)
        self.stay.setGeometry(PAD + half + 12, high - 66, half, 44)

    def out(self):
        self.timer.stop()
        self.hide()
        self.leave()

    def closeEvent(self, event):
        self.timer.stop()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.windowHandle():
            self.windowHandle().startSystemMove()

    def paintEvent(self, _):
        p = painter(self)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 26, 26)
        p.fillPath(shape, QColor(T["bg"]))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.drawPath(shape)
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(20))
        p.drawText(QPointF(PAD, 44), self.head())
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(PAD, 68), self.note())
        y = float(HEAD)
        for job in self.list[:MOST]:
            box = QRectF(PAD, y, WIDE - PAD * 2, ROW - 8)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(box, 16, 16)
            share = min(1.0, max(0.0, self.shown.get(job.key, job.share)))
            path = QPainterPath()
            path.addRoundedRect(box, 16, 16)
            p.save()
            p.setClipPath(path)
            tint = QColor(T["ac"])
            tint.setAlpha(52)
            clear = QColor(tint)
            clear.setAlpha(0)
            edge = box.x() + box.width() * share            # край хода тает, а не обрублен
            melt = QLinearGradient(max(box.x(), edge - 70), 0, edge + 1, 0)
            melt.setColorAt(0, tint)
            melt.setColorAt(1, tint if share > .995 else clear)
            p.fillRect(QRectF(box.x(), box.y(), edge - box.x() + 1, box.height()), melt)
            p.restore()
            p.drawImage(QRectF(box.x() + 6, box.y() + 5, 40, 40), taskdock.art(job.icon))
            p.setFont(font(13))
            p.setPen(QColor(T["fg"]))
            room = box.width() - 52 - 64
            p.drawText(QPointF(box.x() + 52, box.y() + 22),
                       QFontMetricsF(p.font()).elidedText(job.name, Qt.ElideRight, room))
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QPointF(box.x() + 52, box.y() + 39),
                       QFontMetricsF(p.font()).elidedText(job.info or "Идёт", Qt.ElideRight, room))
            p.setFont(font(13))
            p.setPen(QColor(T["fg"]))
            p.drawText(box.adjusted(0, 0, -14, 0), Qt.AlignRight | Qt.AlignVCenter, f"{job.share * 100:.0f}%")
            y += ROW
        if len(self.list) > MOST:
            p.setFont(font(12, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QPointF(PAD + 4, y + 12), f"и ещё {len(self.list) - MOST}")
