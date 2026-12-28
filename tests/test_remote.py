"""Удалённое управление: два компьютера одного LOVI ID, PIN, поручения, история, экономия и экран."""
import hashlib
import json
import os
import secrets
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace as Fake
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QObject, QPointF, Qt, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from lovi import store
from lovi.account import api, later, session
from lovi.devices import catalog, page, pin, service, strip


class Server:
    """Ведёт себя как наши функции в базе и считает, сколько его беспокоили."""

    def __init__(self):
        self.rows, self.errands, self.pin, self.key, self.fails, self.asked = {}, [], "", "", 0, []
        self.lines = []

    def call(self, method, path, body=None, token="", **_):
        self.asked.append(path.split("?")[0].rsplit("/", 1)[-1])
        if path.endswith("lovi_hello"):
            self.rows[body["p_id"]] = {"id": body["p_id"], "name": body["p_name"], "kind": body["p_kind"], "os": "", "control": body["p_control"], "off": False, "ago": 0}
            mine = [e for e in self.errands if e["device"] == body["p_id"]]
            self.errands = [e for e in self.errands if e not in mine]
            return {"secret": "общий", "gate": hashlib.sha256(self.key.encode()).hexdigest() if self.key else None, "errands": mine, "devices": list(self.rows.values())}
        if path.endswith("lovi_pin_set"):
            assert token == "свежий"
            self.pin, self.key, self.fails = body["p_pin"], secrets.token_hex(16), 0
            return {"ok": True, "key": self.key}
        if path.endswith("lovi_pin_open"):
            if body["p_pin"] == self.pin:
                return {"ok": True, "key": self.key}
            self.fails += 1
            return {"ok": False, "left": 5 - self.fails} if self.fails < 5 else {"ok": False, "wait": 900}
        if path.endswith("lovi_errands"):
            self.errands.append(body)
        if path.endswith("lovi_bye"):
            self.rows[body["p_id"]]["off"] = True
        if method == "DELETE":
            self.rows.pop(path.split("eq.")[1], None)
        return {}


class Line(QObject):
    """Канал без интернета."""
    up, got = Signal(bool), Signal(str)

    def __init__(self, server):
        super().__init__()
        self.server, self.live, self.wanted, self.room, self.socket, self.sent = server, False, False, "", None, []

    def open(self, room):
        if not self.wanted:
            self.wanted = self.live = True
            self.room = room
            self.server.lines.append(self)
            self.up.emit(True)

    def close(self):
        if self.wanted:
            self.wanted = self.live = False
            self.server.lines.remove(self)
            self.up.emit(False)

    def send(self, token):
        if self.live:
            self.sent.append(token)
            for other in list(self.server.lines):
                if other is not self and other.room == self.room:
                    other.got.emit(token)
        return self.live


class Radar:
    service = None

    def __init__(self, name):
        self.title = name

    def name(self):
        return self.title


class Host(QWidget):
    def __init__(self, name):
        super().__init__()
        self.settings, self.radar, self.release, self.stage, self.told = {"device_name": name}, Radar(name), None, "", []
        self.resize(1180, 780)

    def set_option(self, key, value):
        self.settings[key] = value

    def notice(self, line):
        self.told.append(line)


class Remote(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.server = Server()
        self.jobs = {}
        for target, name, new in ((api, "call", self.server.call), (session, "signed_in", lambda: True), (session, "token", lambda: "т"),
                                  (session, "who", lambda: {"email": "a@b.kz"}), (api, "logout", lambda token: None),
                                  (api, "login", self.login), (later, "run", self.run_now),
                                  (service.Service, "tasks", lambda s: self.jobs.get(s.name(), [])), (service, "hardware", lambda: "")):
            patch = mock.patch.object(target, name, new)
            patch.start()
            self.addCleanup(patch.stop)
        self.home, self.home_host = self.computer("Дом")
        self.work, self.work_host = self.computer("Работа")
        self.home.hello()

    @staticmethod
    def login(_, password):
        if password != "верный":
            raise api.Failure("invalid_credentials")
        return {"access_token": "свежий"}

    @staticmethod
    def run_now(owner, work, done):
        try:
            value, error = work(), None
        except api.Failure as failure:
            value, error = None, failure
        done(value, error)

    def computer(self, name):
        folder = tempfile.mkdtemp()
        with mock.patch.object(store, "data_dir", lambda: __import__("pathlib").Path(folder)):
            host = Host(name)
            mine = service.Service(host, Line(self.server))
        mine.store_past = lambda: None
        mine.hello()
        host.devices = mine
        self.addCleanup(host.deleteLater)
        self.addCleanup(lambda: setattr(mine, "over", True))
        return mine, host

    def set_pin(self):
        said = []
        self.home.pin_set("верный", "1234", lambda *a: said.append(a))
        self.work.hello()
        self.assertEqual(said, [(True, "")])
        self.home.watch(self.work.ident)

    def wait(self, seconds):
        QTest.qWait(int(seconds * 1000))

    def test_sleep_and_shutdown_are_told_at_once(self):
        self.work.hello()                                     # «Работа» уже знает о «Доме»
        power = service.Power(self.work)
        power.heard(0x218, 4)                                 # сон
        self.assertTrue(self.server.rows[self.work.ident]["off"])
        power.heard(0x218, 0x12)                              # проснулись
        self.assertFalse(self.work.dozing)
        self.work.hello()
        power.heard(0x16, 1)                                  # выключают компьютер
        self.assertTrue(self.server.rows[self.work.ident]["off"])
        self.home.hello()
        self.assertFalse(self.home.devices[self.work.ident].mail_on)

    # --- PIN ---
    def test_nothing_without_pin(self):
        self.assertEqual((self.home.line.live, self.work.line.live), (False, False))       # ни одного соединения
        look = strip.Strip(self.home_host)
        look.attach(self.home)
        self.assertEqual([d.name for d in look.items()], ["Работа"])                      # виден только второй, и всё
        with self.assertRaises(catalog.Locked):
            self.home.give(self.work.ident, "msg", "привет")

    def test_pin_needs_password_and_opens(self):
        said = []
        told = lambda *a: said.append(a)
        self.home.pin_set("не тот", "1234", told)
        self.assertEqual(said[-1], (False, "Пароль не подходит"))
        self.set_pin()
        self.assertTrue(self.home.unlocked())
        self.assertFalse(self.work.unlocked())            # на другом компьютере PIN надо ввести самому
        self.work.pin_open("0000", told)
        self.assertEqual(said[-1], (False, "Не тот PIN. Осталось попыток: 4"))
        for _ in range(4):
            self.work.pin_open("0000", told)
        self.assertIn("15 мин", said[-1][1])
        self.work.pin_open("1234", told)
        self.assertTrue(self.work.unlocked())
        self.home.settings = None
        self.home_host.settings["remote_ask"] = "15"
        self.home.key_at -= 16 * 60
        self.assertFalse(self.home.unlocked())            # 15 минут прошло

    def test_wrong_key_is_refused_by_the_other_side(self):
        self.set_pin()
        said = []
        self.home.told.connect(said.append)
        self.home.gate = hashlib.sha256(b"x").hexdigest()       # свой экран обманули
        self.home.key = "x"
        with mock.patch.object(service.Service, "note") as note:
            self.home.give(self.work.ident, "msg", "взлом")
        note.assert_not_called()
        self.assertEqual(said, ["PIN сменили, введи новый"])

    def test_not_allowed_here(self):
        self.set_pin()
        self.work.allow(False)
        with self.assertRaises(catalog.Wrong):
            self.home.give(self.work.ident, "off")

    # --- поручения и история ---
    def test_errand_and_history(self):
        self.set_pin()
        with mock.patch.object(service.Service, "note") as note:
            self.home.give(self.work.ident, "msg", "не выключай")
        note.assert_called_once_with("не выключай")
        d = self.home.devices[self.work.ident]
        self.assertEqual([(r["k"], r["f"], r["ok"]) for r in d.past], [("msg", "не выключай", True)])
        self.assertEqual(len(self.home.fresh_past(d)), 1)
        self.home.dismiss([d.past[0]["id"]])
        self.assertEqual(self.home.fresh_past(d), [])

    def test_errand_waits_for_switched_off(self):
        self.set_pin()
        self.work.line.close()
        self.home.devices[self.work.ident].on = False
        self.home.give(self.work.ident, "msg", "потом")
        self.assertEqual(len(self.server.errands), 1)
        self.assertNotIn("потом", json.dumps(self.server.errands, ensure_ascii=False))     # сервер содержимого не видит
        with mock.patch.object(service.Service, "note") as note:
            self.work.hello()
            self.work.hello()
        note.assert_called_once_with("потом")
        with self.assertRaises(catalog.Wrong):          # а выключать «на потом» нельзя: включился бы и погас
            self.home.devices[self.work.ident].on = False
            self.home.give(self.work.ident, "off")

    def test_power(self):
        self.set_pin()
        from lovi.timer import engine as timer
        self.home.give(self.work.ident, "set", 30)
        clock = timer.shared()
        self.addCleanup(clock.cancel)
        self.assertTrue(clock.running)
        self.wait(.7)
        self.assertGreater(self.home.devices[self.work.ident].left(), 1700)
        self.home.give(self.work.ident, "stop")
        self.assertFalse(clock.running)

    # --- экономия ---
    def test_quiet_when_nobody_looks(self):
        self.set_pin()
        self.home.watch("")
        self.work.line.sent.clear()
        self.jobs["Работа"] = [["а", "tor", "Кино", .1, 100, None]]
        for _ in range(30):
            self.work.tick()
        self.assertEqual(self.work.line.sent, [])

    def test_only_corrections_while_looking(self):
        self.set_pin()
        self.wait(.1)
        self.jobs["Работа"] = [["а", "tor", "Кино", .1, 900, None]]
        self.work.tell(full=True)
        self.work.line.sent.clear()
        clock, start = [time.monotonic()], time.monotonic()
        self.work.watched = start + 10_000
        with mock.patch.object(service.time, "monotonic", lambda: clock[0]):
            for second in range(300):                    # пять минут ровной загрузки
                clock[0] = start + second
                self.jobs["Работа"][0][3] = .1 + .9 * second / 900
                self.jobs["Работа"][0][4] = 900 - second
                self.work.tick()
        self.assertLessEqual(len(self.work.line.sent), 6)
        self.assertLess(sum(map(len, self.work.line.sent)), 5000)

    def test_message_is_small_and_sealed(self):
        self.set_pin()
        self.assertTrue(all(len(token) < 1600 for token in self.home.line.sent + self.work.line.sent))
        self.assertIsNone(service.Seal("другой").open(self.home.line.sent[0]))
        token = self.home.seal.close({"t": "who"})
        other = service.Seal("общий")
        self.assertIsNotNone(other.open(token))
        self.assertIsNone(other.open(token))             # второй раз ту же строку не принять

    def test_minimised_window_stops_it(self):
        self.set_pin()
        self.assertGreater(self.work.watched, time.monotonic())
        self.home.watch("")
        self.assertEqual(self.work.watched, 0.0)

    # --- слова и торрент ---
    def test_guess(self):
        for text, want in (("magnet:?xt=urn:btih:aa", ("give", "tor")), ("https://youtu.be/x", ("give", "vid")), ("https://youtu.be/x сделай минус", ("give", "min")),
                           ("выключись через час", ("act", "set")), ("выключись, когда доделаешь", ("act", "after")), ("усни", ("act", "sleep")),
                           ("не выключайся", ("act", "stop")), ("обнови LOVI", ("act", "update")), ("я скоро буду", ("give", "msg"))):
            self.assertEqual(catalog.guess(text)[:2], want, text)
        self.assertEqual(catalog.guess("выключи через 2 часа")[2], 120)
        with self.assertRaises(catalog.Wrong):
            catalog.check("web", "file:///etc/passwd")

    def test_torrent_becomes_magnet(self):
        try:
            import libtorrent as lt
        except ImportError:
            self.skipTest("нет libtorrent")
        folder = tempfile.mkdtemp()
        name = os.path.join(folder, "Кино.bin")
        open(name, "wb").write(b"1" * 40000)
        for private in (False, True):
            files = lt.file_storage()
            lt.add_files(files, name)
            made = lt.create_torrent(files)
            made.add_tracker("udp://tracker.example:80")
            made.set_priv(private)
            lt.set_piece_hashes(made, folder)
            path = os.path.join(folder, "a.torrent")
            open(path, "wb").write(lt.bencode(made.generate()))
            if private:
                with self.assertRaises(catalog.Wrong):
                    catalog.magnet(path)
            else:
                line = catalog.magnet(path)
                self.assertEqual(catalog.check("tor", line), line)
                self.assertEqual(catalog.title("tor", line), "Кино.bin")

    # --- экран ---
    def test_screen(self):
        self.set_pin()
        self.home_host.show()
        self.jobs["Работа"] = [["а", "tor", "Ubuntu", .4, 0, None], ["б", "min", "Припев", .1, 0, None]]
        self.work.past = [{"id": "в", "k": "vid", "f": "Ролик", "at": time.time() - 9000, "ok": False, "why": "закрыт автором"}]
        self.work.tell(full=True)
        view = page.DevicesPage(self.home_host, self.home)
        view.open(self.work.ident)
        self.wait(.8)
        self.assertEqual(sorted(view.rows), ["а", "б", "в"])
        self.jobs["Работа"].pop(0)
        self.work.record("а", "tor", "Ubuntu")
        self.work.tell(full=True)
        self.wait(.7)
        self.assertEqual(view.rows["а"]["past"]["f"], "Ubuntu")               # дело осталось той же строкой, уже готовой
        view.act("seen", "а")
        self.wait(.8)
        self.assertNotIn("а", view.rows)
        view.act("hist")
        self.wait(.8)
        self.assertEqual(sorted(view.rows), ["а", "в"])
        view.act("hist")
        self.home.key = ""                                                    # снова под замком
        view.act("mode", "vid")
        self.assertIsInstance(view.card_, pin.PinCard)
        for digit in "1234":
            QTest.keyClick(view.card_, digit)
        self.wait(1.1)
        self.assertTrue(self.home.unlocked())
        self.assertEqual(view.mode, "vid")                                    # сделал то, за чем пришли
        for size in ((720, 620), (1180, 780), (1920, 1080)):
            self.home_host.resize(*size)
            view.resize(*size)
            view.grab()
            for box, key, *_ in view.hits:
                if key != "back":
                    spot = view.real(box)
                    self.assertTrue(view.rect().adjusted(-1, -1, 1, 1).contains(spot), (size, key, spot))
        view.tuck()

    def test_nobody_sees_the_owners_name(self):
        """Без своего названия компьютер зовётся просто устройством: ни имени человека, ни сетевого имени."""
        host = Host("")
        host.settings["user_name"], host.radar = "Влад", Radar("Влад")
        for kind, system, want in (("lap", "macOS", "MacBook"), ("pc", "macOS", "Mac"), ("lap", "Windows 11", "Ноутбук"), ("pc", "Windows 11", "Компьютер")):
            with mock.patch.object(service.nearby, "system", lambda: system):
                self.assertEqual(service.Service.name(Fake(host=host, kind=lambda: kind)), want)
        two = [service.Device(ident, "Ноутбук", "lap") for ident in "бав"]
        service.tell_apart(two)
        self.assertEqual({d.id: d.name for d in two}, {"а": "Ноутбук", "б": "Ноутбук 2", "в": "Ноутбук 3"})


if __name__ == "__main__":
    unittest.main()
