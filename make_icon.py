import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from lovi.ui import make_icon

app = QApplication([])
if "--mac" in sys.argv:  # набор картинок для iconutil; у значков Mac есть поля по краям
    os.makedirs("lovi.iconset", exist_ok=True)
    source = make_icon().pixmap(256, 256)
    for size in (16, 32, 128, 256, 512):
        for scale in (1, 2):
            side = size * scale
            canvas = QPixmap(side, side)
            canvas.fill(Qt.transparent)
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            edge = round(side * .09)
            painter.drawPixmap(canvas.rect().adjusted(edge, edge, -edge, -edge), source,
                               source.rect())
            painter.end()
            name = f"icon_{size}x{size}{'@2x' if scale == 2 else ''}.png"
            if not canvas.save(f"lovi.iconset/{name}", "PNG"):
                raise SystemExit("icon was not saved")
elif not make_icon().pixmap(256, 256).save("lovi.ico", "ICO"):
    raise SystemExit("icon was not saved")
