"""Analyzer: чтение и переключение автозагрузки (на поддельном реестре) и сама страница."""
import os
import tempfile
import time
import unittest
from contextlib import nullcontext
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi.analyzer import startup  # noqa: E402

app = QApplication.instance() or QApplication([])


class Reg:
    HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE, KEY_READ, KEY_WOW64_64KEY, KEY_SET_VALUE, REG_BINARY = "cu", "lm", 1, 2, 4, 3

    def __init__(self, tree):
        self.tree = tree

    class Key(str):
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def OpenKey(self, hive, path, *_):
        full = hive + "|" + path
        if full not in self.tree and not any(k.startswith(full + "\\") for k in self.tree):
            raise OSError
        return self.Key(full)

    def CreateKeyEx(self, hive, path, *_):
        self.tree.setdefault(hive + "|" + path, {})
        return self.Key(hive + "|" + path)

    def EnumValue(self, key, i):
        items = list(self.tree.get(key, {}).items())
        if i >= len(items):
            raise OSError
        return (*items[i], 1)

    def EnumKey(self, key, i):
        names = sorted({k[len(key) + 1:].split("\\")[0] for k in self.tree if k.startswith(key + "\\")})
        if i >= len(names):
            raise OSError
        return names[i]

    def QueryValueEx(self, key, name):
        if name not in self.tree.get(key, {}):
            raise OSError
        return self.tree[key][name], 1

    def SetValueEx(self, key, name, _z, _kind, data):
        self.tree[key][name] = data


def fake():
    svc = "lm|" + startup.SERVICES + "\\"
    return Reg({
        "cu|" + startup.RUN: {"Telegram": '"C:\\T\\Telegram.exe" -autostart', "Old": "C:\\O\\old.exe /x"},
        "cu|" + startup.APPROVED + "\\Run": {"Old": bytes([3]) + bytes(11)},
        "lm|" + startup.RUN: {"Sound": "C:\\S\\snd.exe"},
        svc + "Upd": {"Start": 2, "Type": 16, "ImagePath": '"C:\\Program Files\\U\\u.exe"', "DisplayName": "Updater"},
        svc + "Audiosrv": {"Start": 2, "Type": 32, "ImagePath": "%SystemRoot%\\System32\\svchost.exe", "DisplayName": "@audio.dll,-200"},
        svc + "Mine": {"Start": 3, "Type": 16, "ImagePath": "C:\\M\\m.exe"},
        svc + "Driver": {"Start": 2, "Type": 1, "ImagePath": "x.sys"},
    })


class Tabs(unittest.TestCase):
    """«Все / Программы / Службы / Задачи» и поиск в «Автозагрузке»: щелчком, как человек."""

    def test_tabs_and_search_filter_the_list(self):
        from lovi.analyzer import view
        screen = view.Startup(None, mock.Mock(settings={}))
        screen.resize(900, 600)
        screen.show()
        screen.fill([startup.Item(startup.APP, "Telegram", "a", "C:\\T", True, "hkcu"),
                     startup.Item(startup.SERVICE, "Updater", "b", "C:\\U", True, "service"),
                     startup.Item(startup.TASK, "Backup", "c", "C:\\B", True, "task")])
        shown = lambda: [line.item.name for line in screen.lines if line.isVisibleTo(screen)]
        every = ["Telegram", "Updater", "Backup"]
        for number, expected in ((1, ["Telegram"]), (2, ["Updater"]), (3, ["Backup"]), (0, every)):
            screen.tabs.buttons[number].click()
            self.assertEqual(shown(), expected)
        screen.find.setText("tele")
        self.assertEqual(shown(), ["Telegram"])
        screen.tabs.buttons[2].click()                  # поиск и вкладка вместе
        self.assertEqual(shown(), [])
        screen.find.setText("")
        self.assertEqual(shown(), ["Updater"])
        screen.close()


class Data(unittest.TestCase):
    def test_apps_read_and_switch_like_task_manager(self):
        reg = fake()
        found = {i.name: i for i in startup.apps(reg, folders=())}
        self.assertEqual((found["Telegram"].on, found["Old"].on, found["Telegram"].note), (True, False, "C:\\T\\Telegram.exe"))
        startup.switch(found["Telegram"], False, reg=reg)
        self.assertFalse({i.name: i for i in startup.apps(reg, folders=())}["Telegram"].on)
        self.assertIn("Telegram", reg.tree["cu|" + startup.RUN])         # запись не удалена
        asked = []
        startup.switch(found["Sound"], False, raise_=lambda *a: asked.append(a))
        self.assertEqual(asked[0][0], "reg.exe")

    def test_services(self):
        found = {i.key: i for i in startup.services(fake(), windir="C:\\Windows", off=["Mine"])}
        self.assertEqual(sorted(found), ["Audiosrv", "Mine", "Upd"])
        self.assertTrue(found["Audiosrv"].locked)
        self.assertEqual(found["Audiosrv"].name, "Audiosrv")
        self.assertFalse(found["Mine"].on)
        self.assertRaises(startup.Refused, startup.switch, found["Audiosrv"], False)
        self.assertEqual(startup.command(found["Upd"], False), ("sc.exe", ["config", "Upd", "start=", "demand"]))

    def test_tasks_and_quotes(self):
        one = startup.read_tasks('{"name":"A\'; calc","path":"\\\\X\\\\","on":true,"run":"a.exe"}')[0]
        self.assertEqual(startup.quoted(one.key), "'A''; calc'")
        self.assertEqual(startup.quoted("a\u2019b"), "'a\u2019\u2019b'")
        self.assertEqual(startup.read_tasks("мусор"), [])


class Page(unittest.TestCase):
    def setUp(self):
        from lovi import ui
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        items = [startup.Item(0, "Telegram", "Telegram", "C:\\t.exe", True, "hkcu"), startup.Item(1, "Звук Windows", "Audiosrv", "svchost.exe", True, "service", True)]
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": folder.name}), mock.patch.object(startup, "scan", lambda off=(): items),
                      mock.patch("lovi.analyzer.page.AnalyzerPage.has_startup", lambda self: True)):
            patch.start()
            self.addCleanup(patch.stop)
        self.window = ui.Window()
        self.addCleanup(self.window.close)
        self.window.resize(1100, 760)
        self.window.show()
        self.window.open_start()
        self.window.skip_intro()
        self.window.set_section(ui.TOOLS)
        self.box = self.window.tools
        self.box.back(False)
        self.box.open("disk")
        self.spin(1.0)
        self.page = self.box.page

    def spin(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(.004)

    def shot(self, name):
        if os.environ.get("SHOTS"):
            self.spin(.5)
            self.window.grab().save(os.path.join(os.environ["SHOTS"], name + ".png"))

    def test_sections(self):
        page = self.page
        self.assertEqual(page.title, "Analyzer")
        self.assertTrue(page.startup.isVisible())
        self.assertEqual(len(page.startup.lines), 2)
        self.assertFalse(page.views.isVisible() or page.stack.isVisible())
        self.shot("startup")
        page.nav.open_group(2)
        self.spin(.5)
        page.nav.pick("Процессы")
        self.spin(1.6)
        self.assertTrue(page.building.isVisible())
        self.assertFalse(page.startup.isVisible())
        self.assertLess(max(box.bottom() for *_, box, seen in page.nav.rows() if seen > .5), page.nav.height())
        self.shot("soon")
        for group in range(5):
            page.nav.group = None
            page.nav.open_group(group)
            self.spin(.45)
            self.assertLess(max(box.bottom() for *_, box, seen in page.nav.rows() if seen > .5), page.nav.height(), group)
        page.nav.pick("disk")
        self.spin(.5)
        self.assertTrue(page.stack.isVisible())
        self.assertFalse(page.building.isVisible() or page.startup.isVisible())
        self.shot("disk")


if __name__ == "__main__":
    unittest.main()
