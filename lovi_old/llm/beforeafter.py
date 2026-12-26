"""Окно «до / после» для улучшенного фото: шторка, зум, открыть файл и папку."""
import os

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage, QImageReader
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout

from ..compare import CompareView
from ..widgets import T
from . import lens


def load(path):
    """Картинка с учётом поворота из EXIF; None, если файл не читается."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    image = reader.read()
    return None if image.isNull() else image


def megapixels(image):
    return f"{image.width()}×{image.height()}"


class BeforeAfter(QDialog):
    def __init__(self, before, after, parent=None):
        super().__init__(parent)
        self.before_path, self.after_path = before, after
        self.setWindowTitle("До и после")
        self.setModal(False)
        self.resize(QSize(1040, 720))
        self.setStyleSheet(f"QDialog {{ background: {T['bg']}; }} QLabel {{ color: {T['fg']}; }}")
        column = QVBoxLayout(self)
        column.setContentsMargins(22, 18, 22, 18)
        column.setSpacing(12)
        head = QHBoxLayout()
        self.title = QLabel(os.path.basename(after))
        self.title.setStyleSheet("font-size: 15px; font-weight: 800;")
        self.sizes = QLabel("")
        self.sizes.setObjectName("muted")
        head.addWidget(self.title)
        head.addStretch()
        head.addWidget(self.sizes)
        column.addLayout(head)
        self.view = CompareView()
        self.view.setMinimumHeight(420)
        column.addWidget(self.view, 1)
        tip = QLabel("Тяни шторку · колесо — зум · двойной щелчок — вписать")
        tip.setObjectName("muted")
        foot = QHBoxLayout()
        foot.setSpacing(8)
        foot.addWidget(tip)
        foot.addStretch()
        foot.addWidget(lens.Round("folder", "Показать в папке", self.folder, 34, "glass"))
        foot.addWidget(lens.Capsule("Открыть результат", self.open_after, "ink", "open"))
        foot.addWidget(lens.Capsule("Закрыть", self.close, ""))
        column.addLayout(foot)
        self.fill()

    def fill(self):
        old = load(self.before_path)
        if self.after_path.lower().endswith(".svg"):   # вектор: справа настоящий SVG, не растр
            from PySide6.QtSvg import QSvgRenderer
            drawing = QSvgRenderer(self.after_path)
            if old is None or not drawing.isValid():
                self.view.message = "Не получилось открыть картинки"
                return
            self.keep = drawing
            self.view.set_images(old, None, svg=drawing)
            box = drawing.defaultSize()
            self.sizes.setText(f"{megapixels(old)}  →  вектор {box.width()}×{box.height()}")
            return
        new = load(self.after_path)
        if old is None or new is None:
            self.view.message = "Не получилось открыть картинки"
            return
        self.view.set_images(old, new)
        self.sizes.setText(f"{megapixels(old)}  →  {megapixels(new)}")

    def open_after(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.after_path))

    def folder(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.after_path)))
