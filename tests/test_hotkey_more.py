"""HotKey: откат, сокращения и один набор сценариев на компьютерах с Windows и Mac."""
import os
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication, QWidget

from lovi.account import later, session
from lovi.devices.wire import Seal
from lovi.hotkey import page, ready, service, share, short, system, undo
from lovi.hotkey.guard import Guard


class Host(QWidget):
    def __init__(self):
        super().__init__()
        self.settings, self.devices = {}, None


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.home = tempfile.mkdtemp()
        patches = [mock.patch.dict(os.environ, {"LOVI_DATA": self.home}), mock.patch.object(service, "Ears", mock.Mock(return_value=mock.Mock(taken=set()))),
                   mock.patch.object(service, "MacEars", mock.Mock(return_value=mock.Mock(taken=set()))), mock.patch.object(Guard, "start"),
                   mock.patch.object(service.Service, "show_hud")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

    def until(self, done, seconds=6):
        end = time.time() + seconds
        while time.time() < end and not done():
            self.app.processEvents()
            time.sleep(.01)
        return done()


class Undo(Base):
    def setUp(self):
        super().setUp()
        self.host = Host()
        self.mine = service.shared(self.host)
        self.addCleanup(self.mine.shutdown)
        self.box = os.path.join(self.home, "папка")
        os.makedirs(self.box)

    def file(self, name, age=0):
        path = os.path.join(self.box, name)
        with open(path, "w", encoding="utf-8") as out:
            out.write(name)
        os.utime(path, (time.time() - age,) * 2)
        return path

    def go(self, *steps, files=(), good=True):
        one = ready.tidy({"name": "Уборка", "steps": list(steps)})
        ends = []
        self.mine.ended.connect(lambda name, line, ok: ends.append((line, ok)) if name == one["id"] else None)
        with mock.patch.object(service.Context, "ask", lambda *_: "Мия"):
            self.mine.go(one, files=files)
            self.assertTrue(self.until(lambda: ends))
        self.assertEqual(ends[0][1], good, ends)

    def tree(self):
        return sorted(os.path.relpath(os.path.join(at, n), self.box) for at, dirs, names in os.walk(self.box) for n in dirs + names)

    def test_sort_comes_back_even_after_restart(self):
        for name in ("a.pdf", "b.jpg", "c.xyz"):
            self.file(name, 500)
        before = self.tree()
        self.go({"do": "sort", "folder": self.box})
        self.assertIn(os.path.join("Документы", "a.pdf"), self.tree())
        self.mine.journal = undo.Journal()              # как после перезапуска
        self.assertIn("файлы: 2", self.mine.undo_last())
        self.assertEqual(self.tree(), before)
        self.assertIn("нечего", self.mine.undo_last())

    def test_names_order_and_copies(self):
        a, b = self.file("а.txt"), self.file("б.txt")
        before = self.tree()
        self.go({"do": "folders", "tree": "Новый/Макет", "folder": self.box}, {"do": "rename", "name": "итог {номер}"},
                {"do": "carry", "how": "copy", "folder": os.path.join(self.box, "Новый")}, {"do": "say"}, files=[a, b])
        self.assertIn(os.path.join("Новый", "итог 01.txt"), self.tree())
        with open(os.path.join(self.box, "Новый", "итог 02.txt"), "w", encoding="utf-8") as out:
            out.write("человек успел поправить копию")
        self.mine.undo_last()
        left = self.tree()
        self.assertEqual([n for n in left if not n.startswith("Новый")], before)
        self.assertEqual([n for n in left if n.startswith("Новый")], ["Новый", os.path.join("Новый", "итог 02.txt")])     # чужую работу не выбрасываем

    def test_taken_name_is_not_overwritten(self):
        a = self.file("а.txt")
        self.go({"do": "rename", "name": "б"}, files=[a])
        self.file("а.txt")
        self.mine.undo_last()
        self.assertEqual(self.tree(), ["а (2).txt", "а.txt"])

    def test_trash_and_broken_scenario(self):
        a = self.file("а.txt")
        with mock.patch.object(system, "to_bin", lambda path: (os.rename(path, path + ".bin"), path + ".bin")[1]):
            self.go({"do": "trash"}, {"do": "press"}, files=[a], good=False)     # упал на втором шаге, первый всё равно вернём
        self.assertEqual(self.tree(), ["а.txt.bin"])
        self.mine.undo_last()
        self.assertEqual(self.tree(), ["а.txt"])

    def test_settings_come_back(self):
        now = {"volume": 70}
        with mock.patch.object(system, "get_volume", lambda: now["volume"]), mock.patch.object(system, "set_volume", lambda v: now.update(volume=v)):
            self.go({"do": "volume", "level": 10})
            self.assertEqual(now["volume"], 10)
            self.go({"do": "undo"})                     # тем же сценарием «Откат»
            self.assertEqual(now["volume"], 70)
        self.assertIsNone(self.mine.journal.last())


class Short(Base):
    def test_when_it_opens(self):
        live = [short.tidy({"key": k, "text": "т"}) for k in ("=адрес", "=а", "спсб", "/ok")]
        key = lambda word, done=False: (short.match(word, live, done) or {}).get("key")
        self.assertEqual(key("=адрес"), "=адрес")
        self.assertEqual(key("=flhtc"), "=адрес")       # забыл переключить раскладку
        self.assertEqual(key("(=Адрес"), "=адрес")
        self.assertIsNone(key("=а"))                    # может оказаться началом «=адрес»
        self.assertEqual(key("=а", True), "=а")
        self.assertIsNone(key("спсб"))
        self.assertEqual(key("спсб", True), "спсб")
        self.assertEqual(key("cgc,", True), "спсб")
        self.assertIsNone(key("x=адрес"))
        self.assertIsNone(key("адрес", True))
        self.assertTrue(short.why_not(short.tidy({"key": "да", "text": "х"}), live))
        self.assertTrue(short.why_not(short.tidy({"key": "=АДРЕС", "text": "х"}), live))

    def test_nobody_listens_without_need(self):
        host = Host()
        mine = service.shared(host)
        self.addCleanup(mine.shutdown)
        mine.sync_layout()
        self.assertIsNone(mine.layout)
        one = mine.put_short({"key": "=адрес", "text": "Привет, {ответ}!\nЖду {курсор}ответа"})
        self.assertIsNotNone(mine.layout)
        self.assertFalse(mine.layout.layout)            # раскладку чинить не просили
        done = []
        with mock.patch.object(service.Context, "ask", lambda *_: "Мадина"), mock.patch.object(service.Context, "paste", lambda _, t: done.append(t)), \
                mock.patch.object(system, "press", done.append):
            mine.expand(one, " ")
        self.assertEqual(done, ["Привет, Мадина!\nЖду ответа ", *["left"] * 7])

    def test_screen(self):
        host = Host()
        mine = service.shared(host)
        self.addCleanup(mine.shutdown)
        box = QWidget(host)
        box.host, box.back = host, lambda: None
        view = page.HotKeyPage(box)
        view.resize(1240, 780)
        view.turn("shorts")
        view.shorts.adopt(0)
        view.shorts.body.setPlainText("Павлодар")
        view.shorts.body.moveCursor(QTextCursor.End)
        view.shorts.insert("{дата}")
        view.shorts.keep()
        self.assertEqual(short.load()[0]["text"], "Павлодар{дата}")
        view.grab()
        view.shorts.remove()
        self.assertEqual(short.load(), [])
        view.grab()


class Server:
    """Одна строка в базе, как lovi_keys."""

    def __init__(self):
        self.rev, self.body, self.calls, self.bytes = 0, None, 0, 0

    def call(self, method, path, body=None, token="", **_):
        self.calls += 1
        self.bytes += len(body["p_body"] or "")
        if body["p_body"] is not None and body["p_rev"] == self.rev:
            self.rev, self.body = self.rev + 1, body["p_body"]
            return {"rev": self.rev, "ok": True}
        return {"rev": self.rev} if self.rev == body["p_rev"] else {"rev": self.rev, "body": self.body}


class Links:
    def __init__(self, ident):
        self.ident, self.seal, self.said = ident, Seal("общий"), []

    def order(self):
        return [SimpleNamespace(id=i, me=i == self.ident, os=o, name=i) for i, o in (("win", "Windows"), ("mac", "macOS"))]

    def say(self, said):
        self.said.append(said)


class Together(Base):
    """Windows и Mac одного человека."""

    def setUp(self):
        super().setUp()
        self.server = Server()

        def run(_, work, done):
            done(work(), None)
        for patch in (mock.patch.object(later, "run", run), mock.patch.object(share.api, "call", self.server.call), mock.patch.object(session, "signed_in", lambda: True),
                      mock.patch.object(session, "token", lambda: "т"), mock.patch.object(session, "who", lambda: {"id": "влад"})):
            patch.start()
            self.addCleanup(patch.stop)
        self.win = self.computer("win", "Windows", [("CorelDRAW 2024", "C:\\Пуск\\CorelDRAW 2024.lnk"), ("Google Chrome", "C:\\Пуск\\Google Chrome.lnk")])
        self.mac = self.computer("mac", "macOS", [("Google Chrome", "/Applications/Google Chrome.app"), ("CorelDRAW", "/Applications/CorelDRAW.app")])

    def computer(self, ident, os_, apps):
        home = os.path.join(self.home, ident)
        os.makedirs(home)
        with mock.patch.dict(os.environ, {"LOVI_DATA": home}):
            host = Host()
            host.devices = Links(ident)
            mine = service.shared(host)
        self.addCleanup(mine.shutdown)
        mine.together.listed = apps
        mine.where, mine.os_ = home, os_
        return mine

    def at(self, mine):
        """Мы «за этим компьютером»."""
        stack = unittest.mock.patch.multiple(share.nearby, system=lambda: mine.os_)
        env = mock.patch.dict(os.environ, {"LOVI_DATA": mine.where})

        class Both:
            def __enter__(self):
                stack.start(), env.start()

            def __exit__(self, *_):
                env.stop(), stack.stop()
        return Both()

    def sync(self, *many):
        for mine in many:
            with self.at(mine):
                mine.together.push()
                mine.together.pull()

    def start(self):
        for mine in (self.win, self.mac):
            with self.at(mine):
                self.assertTrue(mine.together.turn(True))

    def test_windows_to_mac(self):
        self.start()
        with self.at(self.win):
            one = self.win.put({"name": "Работа", "when": ready.by_keys("ctrl+alt+W"), "steps": [
                {"do": "app", "app": "C:\\Пуск\\CorelDRAW 2024.lnk"}, {"do": "notices", "mode": "off"}, {"do": "reveal", "folder": "D:\\Заказы"},
                {"do": "newest", "folder": os.path.expanduser("~") + "\\Downloads", "mask": "*.pdf"}]})
            self.win.put_short({"key": "=адрес", "text": "Павлодар"})
        self.sync(self.win, self.mac)
        there = self.mac.find(one["id"])
        self.assertEqual(there["when"]["combo"], "custom:ctrl+alt:W")
        self.assertEqual(there["steps"][0]["app"], "/Applications/CorelDRAW.app")
        self.assertEqual(there["steps"][2]["folder"], "")           # диска D на Mac нет: не выдумываем
        self.assertEqual(there["steps"][3]["folder"], "~/Downloads")
        self.assertFalse(there["on"])                                # сначала пусть выберет папку
        self.assertEqual(self.mac.short[0]["text"], "Павлодар")
        with self.at(self.mac):
            rows = self.mac.together.places(there)
            self.assertEqual([r[2] for r in rows], ["Всё работает", "Выбери папку"])
            self.mac.put({**there, "on": True, "steps": [{**s, "folder": "/Volumes/Заказы"} if s["do"] == "reveal" else s for s in there["steps"]]})
            self.assertEqual(self.mac.together.places(self.mac.find(one["id"]))[1][2], "Пропустит: уведомления")
        self.sync(self.mac, self.win)
        back = self.win.find(one["id"])
        self.assertEqual((back["steps"][2]["folder"], back["steps"][0]["app"], back["on"]), ("D:\\Заказы", "C:\\Пуск\\CorelDRAW 2024.lnk", True))
        with self.at(self.win):
            item = self.win.together.state["items"][one["id"]]["v"]["steps"][2]["folder"]
            self.assertEqual(item, {"by": {"win": "D:\\Заказы", "mac": "/Volumes/Заказы"}})

    def test_both_edit_at_once(self):
        self.start()
        with self.at(self.win):
            a = self.win.put({"name": "Первый", "steps": [{"do": "say"}]})
            b = self.win.put({"name": "Второй", "steps": [{"do": "say"}]})
        self.sync(self.win, self.mac)
        with mock.patch.object(share.time, "time", lambda: time.monotonic() + 4e9):
            with self.at(self.win):
                self.win.put({**self.win.find(a["id"]), "name": "Первый с Windows"})
            with self.at(self.mac):
                self.mac.put({**self.mac.find(b["id"]), "name": "Второй с Mac"})
            self.sync(self.win, self.mac, self.win)
        for mine in (self.win, self.mac):
            self.assertEqual({o["name"] for o in mine.all}, {"Первый с Windows", "Второй с Mac"})
        with mock.patch.object(share.time, "time", lambda: time.monotonic() + 5e9):
            with self.at(self.mac):
                self.mac.drop(a["id"])
            self.sync(self.mac, self.win)
        self.assertEqual([o["name"] for o in self.win.all], ["Второй с Mac"])

    def test_same_template_is_not_doubled(self):
        with self.at(self.win):
            self.win.put(ready.template("accent"))
        with self.at(self.mac):
            self.mac.put(ready.template("accent"))
        self.start()
        self.sync(self.win, self.mac, self.win)
        self.assertEqual((len(self.win.all), len(self.mac.all)), (1, 1))
        self.assertEqual(self.win.all[0]["id"], self.mac.all[0]["id"])
        self.assertTrue(self.mac.all[0]["on"])

    def test_dangerous_arrives_switched_off(self):
        self.start()
        with self.at(self.win):
            shell = self.win.put({"name": "Команда", "when": ready.by_keys("ctrl+alt+Q"), "steps": [{"do": "command", "line": "dir"}]})
            night = self.win.put({"name": "Ночь", "when": {"kind": "time", "at": "23:00"}, "steps": [{"do": "say"}]})
            calm = self.win.put({"name": "Тихо", "when": ready.by_keys("ctrl+alt+T"), "steps": [{"do": "volume", "level": 10}]})
        self.sync(self.win, self.mac)
        self.assertEqual([self.mac.find(o["id"])["on"] for o in (shell, night, calm)], [False, False, True])
        self.assertEqual(self.mac.find(shell["id"])["steps"][0]["line"], "")       # команда Windows на Mac не нужна
        with mock.patch.object(share.time, "time", lambda: time.monotonic() + 4e9):
            with self.at(self.win):
                self.win.put({**self.win.find(calm["id"]), "steps": [{"do": "keys", "combo": "win+r"}]})
            self.sync(self.win, self.mac)
        self.assertFalse(self.mac.find(calm["id"])["on"])            # стал опаснее, чем тот, который включали

    def test_only_here_or_cloud(self):
        """Рабочий сценарий остаётся на рабочем, а домой не попадает; передумать можно в обе стороны."""
        self.start()
        with self.at(self.win):
            work = self.win.put({"name": "Рабочее", "local": True, "steps": [{"do": "say"}]})
            both = self.win.put({"name": "Общее", "steps": [{"do": "say"}]})
        self.sync(self.win, self.mac)
        self.assertEqual([o["name"] for o in self.mac.all], ["Общее"])
        self.assertNotIn(work["id"], self.win.together.state["items"])
        self.sync(self.mac, self.win)
        self.assertEqual({o["name"] for o in self.win.all}, {"Рабочее", "Общее"})       # чужой набор местный не стёр
        with self.at(self.win):
            self.assertTrue(self.win.together.place(work["id"], True))
            self.assertTrue(self.win.together.place(both["id"], False))
        self.sync(self.win, self.mac)
        self.assertEqual([o["name"] for o in self.mac.all], ["Рабочее"])
        self.assertEqual({o["name"] for o in self.win.all}, {"Рабочее", "Общее"})
        with self.at(self.win):
            self.win.together.place(both["id"], True)                                    # и сразу обратно, в ту же секунду
        self.sync(self.win, self.mac)
        self.assertEqual({o["name"] for o in self.mac.all}, {"Рабочее", "Общее"})

    def test_first_one_to_cloud_leaves_the_rest_home(self):
        with self.at(self.win):
            a = self.win.put({"name": "Первый", "steps": [{"do": "say"}]})
            self.win.put({"name": "Второй", "steps": [{"do": "say"}]})
            with mock.patch.object(session, "signed_in", lambda: False):
                self.assertFalse(self.win.together.place(a["id"], True))
            self.assertFalse(any(o["local"] for o in self.win.all))
            self.assertTrue(self.win.together.place(a["id"], True))
        with self.at(self.mac):
            self.mac.together.turn(True)
        self.sync(self.win, self.mac)
        self.assertEqual([o["name"] for o in self.mac.all], ["Первый"])

    def test_hidden_on_one_computer_lives_on_the_other(self):
        self.start()
        with self.at(self.win):
            one = self.win.put({"name": "Макет", "steps": [{"do": "say"}]})
        self.sync(self.win, self.mac)
        with self.at(self.mac):
            self.mac.together.hide(one["id"])
            self.assertEqual(self.mac.all, [])
        self.sync(self.mac, self.win, self.mac)
        self.assertEqual([o["name"] for o in self.win.all], ["Макет"])
        self.assertEqual(self.mac.all, [])
        with self.at(self.mac):
            self.assertEqual([n for n, _ in self.mac.together.hidden()], [one["id"]])
            self.mac.together.bring(one["id"])
            self.assertEqual([o["name"] for o in self.mac.all], ["Макет"])
            self.assertEqual(self.mac.together.hidden(), [])
        with self.at(self.win):
            self.win.drop(one["id"])
        with self.at(self.mac):
            self.mac.together.hide(one["id"])
        self.sync(self.win, self.mac)
        with self.at(self.mac):
            self.assertEqual(self.mac.together.hidden(), [])                             # удалили везде: и прятать нечего

    def test_no_such_program_here(self):
        """Программы на этом компьютере нет: сценарий не падает, а лежит выключенным и говорит почему."""
        self.mac.together.listed = [("Google Chrome", "/Applications/Google Chrome.app")]
        self.start()
        with self.at(self.win):
            one = self.win.put({"name": "Работа", "when": ready.by_keys("ctrl+alt+W"), "steps": [{"do": "app", "app": "C:\\Пуск\\Google Chrome.lnk"}]})
        self.sync(self.win, self.mac)
        self.assertTrue(self.mac.find(one["id"])["on"])
        with mock.patch.object(share.time, "time", lambda: time.monotonic() + 4e9):
            with self.at(self.win):
                self.win.put({**self.win.find(one["id"]), "steps": [{"do": "app", "app": "C:\\Пуск\\CorelDRAW 2024.lnk"}]})
            self.sync(self.win, self.mac)
        there = self.mac.find(one["id"])
        self.assertFalse(there["on"])
        with self.at(self.mac):
            self.assertEqual(self.mac.together.places(there)[1][2], "Нет программы CorelDRAW 2024")

    def test_economy(self):
        self.start()
        with self.at(self.win):
            for row in ready.READY:
                self.win.put(ready.template(row[1]))
        self.sync(self.win, self.mac)
        self.assertLess(len(self.server.body), 12_000)
        before = self.server.calls
        with self.at(self.win):
            one = self.win.all[0]
            self.win.put({**one, "on": not one["on"]})              # включение своё у каждого: сервер не трогаем
            self.assertFalse(self.win.together.state["dirty"])
            for _ in range(20):
                self.win.together.news(self.server.rev)
        self.assertEqual(self.server.calls, before)

    def test_other_person_does_not_get_it(self):
        self.start()
        with self.at(self.win):
            with mock.patch.object(session, "who", lambda: {"id": "другой"}):
                self.win.put({"name": "Личное", "steps": [{"do": "say"}]})
                self.assertFalse(self.win.together.on)
        self.assertNotIn("Личное", str(self.server.body))


if __name__ == "__main__":
    unittest.main()
