"""«Удалить голос»: песня ложится на стёкла, и пока идёт счёт, голос поднимается из неё наверх, а музыка остаётся под ним.

Свет идёт по волне слева направо ровно с той скоростью, с какой считает нейросеть."""
from PySide6.QtCore import QRectF, Signal
from PySide6.QtGui import QColor, QPainterPath
from PySide6.QtWidgets import QWidget

from .blade import VOICE, heights
from .layershow import Show, wave
from .toolparts import painter
from .toolparts import blend as mixed
from .widgets import T, button, corner, window_shape


class VoiceLayers(QWidget):
    cancel = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.scene = Show(self, caption=True)
        self.stop_btn = button("Отменить", "soft", self.cancel.emit)
        self.stop_btn.setParent(self)
        self.hide()

    def begin(self, peaks):
        whole, sung, music = zip(*heights(peaks))
        dark = QColor(T["bg"]).lightness() < 128
        self.show()
        self.raise_()
        self.arrange()
        self.stop_btn.raise_()
        song = wave(whole, T["fg"], T["card"])
        flat = QRectF(0, 0, self.scene.width() * .62, self.scene.width() * .62 * .56)
        flat.moveCenter(QRectF(self.scene.rect()).center())
        self.scene.loose = True
        self.playing = self.scene.start(song, flat, middle=wave([v * 1.35 for v in music], T["ac"]), top=wave([v * 1.35 for v in sung], VOICE[dark]),
                                        rows="along", base=wave(whole, mixed(T["mu"], T["card"], .55), T["card"]), words="Готовлюсь")
        self.report(0.0, "")

    def report(self, share, caption):
        early = caption.startswith(("Качаю", "Читаю"))          # пока качается нейросеть или читается файл, свет стоит в начале
        self.scene.push(0.0 if early else share, caption.split("·")[0].strip() if early else "Отделяю голос" if caption else "Готовлюсь")
        self.words = f"{caption.split('·')[0].strip()} {share * 100:.0f}%" if early else f"Отделяю голос {share * 100:.0f}%"
        self.update()

    def end(self):
        self.scene.drop()
        self.hide()

    def arrange(self):
        self.scene.setGeometry(40, 0, max(80, self.width() - 80), max(80, self.height() - 78))
        self.stop_btn.setFixedSize(130, 40)
        self.stop_btn.move(self.width() // 2 - 65, self.height() - 62)

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        radius = corner(self)           # сцена начинается ниже шапки: скругляются только нижние углы окна
        path = QPainterPath(window_shape(self.rect().adjusted(0, -radius, 0, 0), radius))
        p.setClipPath(path)
        p.fillRect(self.rect(), QColor(T["bg"]))
        if not getattr(self, "playing", False):         # анимации выключены: просто скажем, как идёт дело
            from .studio import text
            text(p, QRectF(self.rect()), getattr(self, "words", ""), 22, T["fg"], 800, True)
