"""Нижняя строка панели: значки режимов по центру всей панели, настройки режима у правого края."""
from PySide6.QtCore import QEvent, QSize
from PySide6.QtWidgets import QWidget

GAP = 4


def size_of(item) -> QSize:
    """У кнопок ширина задана жёстко, а подсказки размера есть не у всех."""
    hint = item.sizeHint()
    wide = item.minimumWidth() if item.minimumWidth() == item.maximumWidth() else hint.width()
    high = item.minimumHeight() if item.minimumHeight() == item.maximumHeight() else hint.height()
    return QSize(wide, high)


class UnderRow(QWidget):
    def __init__(self, middle, side):
        super().__init__()
        self.middle, self.side = middle, list(side)
        self.reserve = None   # () -> сколько слева занято плашкой модели (в координатах строки)
        for item in (middle, *self.side):
            item.setParent(self)

    def shown(self):
        return [item for item in self.side if not item.isHidden()]

    def sizeHint(self):
        items = [self.middle, *self.shown()]
        wide = sum(size_of(item).width() + GAP for item in items) - GAP
        return QSize(wide, max(size_of(item).height() for item in items))

    def minimumSizeHint(self):
        return self.sizeHint()

    def arrange(self):
        right = self.width()
        for item in reversed(self.shown()):
            size = size_of(item)
            right -= size.width()
            item.setGeometry(right, (self.height() - size.height()) // 2,
                             size.width(), size.height())
            right -= GAP
        size = size_of(self.middle)
        # по центру; только если справа не хватает места, группа отступает влево
        free = self.reserve() if self.reserve else 0
        left = max(free, min((self.width() - size.width()) // 2, right - size.width()))
        self.middle.setGeometry(left, (self.height() - size.height()) // 2,
                                size.width(), size.height())

    def resizeEvent(self, _):
        self.arrange()

    def event(self, event):
        if event.type() == QEvent.LayoutRequest:
            self.updateGeometry()
            self.arrange()
        return super().event(event)

    def plate_room(self):
        """Сколько места слева остаётся плашке модели, чтобы не налезать на значки и кнопки."""
        need = size_of(self.middle).width() + sum(size_of(i).width() + GAP for i in self.shown())
        return self.width() - need - GAP
