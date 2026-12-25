"""Записка с другого моего компьютера: карточка в углу экрана, закрывается щелчком."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFontMetricsF, QGuiApplication, QPainter

from ..hotkey import art
from ..hotkey.hud import PAD, Over, pill
from ..studio import face
from ..widgets import T

WIDE, MOST = 340, 320


class Note(Over):
    def __init__(self, said, host=None):
        super().__init__(touch=True)
        self.said = said.strip()[:1500]
        self.setAccessibleName("Записка с другого компьютера")
        size = QFontMetricsF(face(14, 600)).boundingRect(QRectF(0, 0, WIDE - 78, 4000), Qt.TextWordWrap, self.said)
        self.setFixedSize(WIDE + 2 * PAD, int(min(MOST, max(24, size.height())) + 40) + 2 * PAD)

    def appear(self):
        room = QGuiApplication.primaryScreen().availableGeometry()
        self.move(room.right() - self.width() - 4, room.bottom() - self.height() - 4)
        self.show()

    def mouseReleaseEvent(self, _):
        self.close()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(PAD, PAD, -PAD, -PAD)
        pill(p, box, 24)
        art.sign(p, "ask", QRectF(box.x() + 18, box.y() + 19, 22, 22), T["ac"], 2)
        p.setPen(art.QColor(T["fg"]))
        p.setFont(face(14, 600))
        p.drawText(box.adjusted(54, 20, -24, -18), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.said)
