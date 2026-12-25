"""«Живая рамка»: действия с другого устройства видны на экране, а имя хозяина не пишем."""
import os
import tempfile
import time
import unittest

home = tempfile.mkdtemp()
os.environ.update(QT_QPA_PLATFORM="offscreen", HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_ACCOUNT="0")
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

app = QApplication.instance() or QApplication([])
from lovi.devices import catalog, edge, service


def spin(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(.005)


class Fake(QObject):
    """Служба без сети: только разбор поручения."""
    touched = Signal(str, str, str, str)
    obey, show_touch = service.Service.obey, service.Service.show_touch

    def __init__(self):
        super().__init__()
        mac = service.Device("a", "MacBook Влада", "lap")
        mac.os = "macOS"
        pc = service.Device("b", "Рабочий Влада", "pc")
        pc.os = "Windows"
        self.devices, self.control, self.gate, self.done_ids = {"a": mac, "b": pc}, True, "g", []
        self.host = type("H", (), {"set_option": lambda *_: None})()
        self.after = self.muted = False
        self.fail = False

    def name(self):
        return "Студия"

    def print_of(self, _):
        return "g"

    def do(self, ident, key, value, owner=None):
        if self.fail:
            raise catalog.Wrong("нельзя")
        if key == "mute":
            self.muted = not self.muted


class Told(unittest.TestCase):
    def setUp(self):
        self.s, self.seen = Fake(), []
        self.s.touched.connect(lambda *a: self.seen.append(a))

    def test_words(self):
        for n, (who, key, value) in enumerate((("a", "set", 60), ("b", "vid", "https://a.kz/1"), ("a", "mute", None), ("a", "mute", None), ("a", "lock", None), ("нет", "off", None))):
            self.assertTrue(self.s.obey({"id": str(n), "do": key, "with": value, "from": who})[0])
        self.assertEqual([a[:2] for a in self.seen], [("MacBook", "выключусь через 1 ч"), ("Компьютер", "качаю видео"), ("MacBook", "выключил звук"),
                                                      ("MacBook", "вернул звук"), ("Другое устройство", "выключусь через минуту")])
        self.assertFalse(any("Влад" in " ".join(a) for a in self.seen))

    def test_every_order_has_words(self):
        self.s.hotkeys = lambda: type("K", (), {"find": lambda *_: None})()
        for key in (*catalog.GIVE, *catalog.ACTS, "hk"):
            if key not in ("sleep", "lock"):
                self.assertEqual(len(edge.told(self.s, key, 5)), 3, key)

    def test_refused_is_silent(self):
        self.s.fail = True
        self.assertFalse(self.s.obey({"id": "1", "do": "off", "from": "a"})[0])
        self.s.control = False
        self.s.obey({"id": "2", "do": "off", "from": "a"})
        self.assertEqual(self.seen, [])


class Look(unittest.TestCase):
    def test_lights_and_goes_out(self):
        host = QWidget()
        host.resize(900, 600)
        button = QPushButton("x", host)
        button.setGeometry(700, 10, 60, 36)
        host.show()
        frame = edge.Edge(host)
        frame.rest.setInterval(900)
        frame.tell("MacBook", "выключусь через 1 ч", "moon", button)
        spin(.7)
        self.assertEqual((frame.line, frame.t, frame.size()), ("MacBook: выключусь через 1 ч", 1.0, host.size()))
        host.resize(1000, 640)
        spin(.05)
        self.assertEqual(frame.size(), host.size())
        spin(2.0)
        self.assertTrue(frame.isHidden())
        host.hide()
        frame.tell("MacBook", "качаю видео", "down")
        self.assertTrue(frame.isHidden())
        self.assertTrue(frame.corner.isVisible())


if __name__ == "__main__":
    unittest.main()
