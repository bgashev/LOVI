"""Тюнер в разговоре: та же панель, что в инструменте, только компактная."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..tuner import view as tuner


class TunerCard(QWidget):
    def __init__(self, host, listen=False):
        super().__init__()
        self.host = host
        tuner.restore(host.settings)
        self.view = tuner.TunerView(True)
        self.view.want = listen          # из старого чата микрофон сам не включается
        self.view.edited.connect(lambda: tuner.remember(self.host.settings))
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.view)
