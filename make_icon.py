from PySide6.QtWidgets import QApplication

from lovi.ui import make_icon

app = QApplication([])
if not make_icon().pixmap(256, 256).save("lovi.ico", "ICO"):
    raise SystemExit("icon was not saved")
