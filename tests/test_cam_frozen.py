"""Телефон перестал передавать картинку: кадр размывается с плашкой, поток вернулся — так же плавно проясняется."""
import os
import sys
import tempfile
import time

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=home, QT_QPA_PLATFORM="offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import widgets
from lovi.phonecam import parts
from lovi.phonecam.parts import View


def frame():
    image = QImage(640, 360, QImage.Format_RGB32)
    image.fill(QColor("#2E6E5A"))
    p = QPainter(image)
    for x in range(0, 640, 40):
        p.fillRect(x, 0, 20, 360, QColor("#E8E0D0"))
    p.end()
    return image


def test_blur_comes_and_goes():
    widgets._still = False
    parts.reduced_motion = lambda: False
    view = View(None, lambda yes: None, lambda: None, lambda: None)
    view.resize(800, 500)
    view.live, view.image = True, frame()
    view.waiting.hide()
    sharp = view.grab().toImage()
    steps = []
    for _ in range(80):
        view.fade(True)
        steps.append(view.veil)
        time.sleep(.012)
    assert steps[0] < .2 and view.veil == 1.0 and steps == sorted(steps), "размытие должно нарастать плавно"
    assert view.grab().toImage() != sharp
    for _ in range(80):
        view.fade(False)
        time.sleep(.012)
    assert view.veil == 0.0 and view.grab().toImage() == sharp
    for _ in range(80):
        view.fade(True, gone=True)
        time.sleep(.012)
    assert not view.back.isHidden(), "телефон ушёл совсем: есть кнопка «Показать QR-код»"
    view.grab().save(os.environ.get("SHOT", os.path.join(home, "frozen.png")))


if __name__ == "__main__":
    test_blur_comes_and_goes()
    print("OK")
