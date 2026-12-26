"""Метроном в разговоре: та же панель, что в инструменте, только компактная."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..metro import player as sound
from ..metro.view import MetroView


class MetroCard(QWidget):
    def __init__(self, host):
        super().__init__()
        self.host = host
        sound.restore(host.settings)
        self.view = MetroView(True)
        self.view.edited.connect(lambda: sound.remember(self.host.settings))
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.view)
