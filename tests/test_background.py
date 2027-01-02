"""Без LOVI: что остаётся, передача туда и обратно двумя настоящими процессами, панель задач, просьбы."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from unittest import mock

home = os.environ.get("LOVI_BG_HOME") or tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, LOVI_DATA=os.path.join(home, "data"), TMPDIR=home, QT_QPA_PLATFORM="offscreen")
tempfile.tempdir = None
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import alone, background, clip, store, terms, widgets
from lovi.dock import keeper, service as dock, shelf as dockshelf
from lovi.widget import desk, shelf as deskshelf

widgets._still = True


def settings(**more):
    found = store.load_settings()
    found.update({"terms": terms.VERSION, background.KEY: list(background.PARTS), background.BOOT: False,
                  "hotkey_layout": False, "hotkey_share": False, **more})
    store.save_settings(found)
    return found


def table(dock_on=False, widgets_on=False, pet_on=False):
    state = dockshelf.load()
    state.update(on=dock_on, bar=False)
    dockshelf.save(state)
    state = deskshelf.load()
    state["on"], state["pet"]["on"] = widgets_on, pet_on
    state["all"] = [deskshelf.new("clock", "M", None) | {"screen": "", "x": 0, "y": 0}] if widgets_on else []
    deskshelf.save(state)


def spin(seconds, until=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        QTest.qWait(30)
    return until()


class Base(unittest.TestCase):
    def setUp(self):
        name = "lovitest-" + uuid.uuid4().hex[:8]
        for target in ((background, "server_name"), (clip, "server_name")):
            patch = mock.patch.object(*target, lambda name=name: name)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.dict(os.environ, LOVI_ACCOUNT="0")
        patch.start()
        self.addCleanup(patch.stop)
        self.name = name
        table()
        store.save_settings({})


@unittest.skipIf(sys.platform == "darwin", "на Mac работы без окна пока нет")
class Choice(Base):
    def test_old_settings_keep_nothing(self):
        table(dock_on=True, pet_on=True)
        kept = settings()
        del kept[background.KEY]
        self.assertEqual(background.wanted(kept), [])
        self.assertEqual(background.boot_args(kept), ("--tray",))

    def test_only_what_is_on_and_picked(self):
        table(dock_on=True, pet_on=True)
        self.assertEqual(background.wanted(settings()), ["dock", "pet"])
        self.assertEqual(background.wanted(settings(**{background.KEY: ["pet", "junk"]})), ["pet"])
        table(widgets_on=True)
        self.assertEqual(background.wanted(settings()), ["widgets"])
        self.assertEqual(background.wanted(settings(hotkey_layout=True)), ["widgets", "hotkey"])

    def test_no_terms_no_background(self):
        table(dock_on=True)
        self.assertEqual(background.wanted(settings(terms="")), [])

    def test_boot(self):
        self.assertEqual(background.boot_args(settings(**{background.BOOT: True})), ("--light", "--boot"))

    def test_same_name_as_the_program(self):
        mock.patch.stopall()
        self.assertEqual(background.server_name(), clip.server_name())

    def test_update_and_restart_leave_nothing(self):
        table(dock_on=True)
        window = mock.Mock(settings=settings(), no_light=True)
        with mock.patch.object(background, "spawn") as spawn:
            self.assertEqual(background.leave(window), [])
            window.no_light = False
            self.assertEqual(background.leave(window), ["dock"])
        spawn.assert_called_once_with(True)

    def test_spawn_failed_means_normal_exit(self):
        table(dock_on=True)
        with mock.patch.object(background, "spawn", return_value=False):
            self.assertEqual(background.leave(mock.Mock(settings=settings(), no_light=False)), [])


class Desk(Base):
    def test_only_picked_part_of_the_desk(self):
        table(widgets_on=True, pet_on=True)
        host = background.Host(settings(), ["pet"], start=lambda ask: True)
        one = desk.Desk(host)
        self.assertEqual((len(one.tiles), one.pet is not None), (0, True))
        one.shutdown()
        host = background.Host(settings(), ["widgets"], start=lambda ask: True)
        one = desk.Desk(host)
        self.assertEqual((len(one.tiles), one.pet is None), (1, True))
        one.shutdown()
        self.assertTrue(deskshelf.load()["on"] and deskshelf.load()["pet"]["on"])     # выбор человека не тронут


class Asks(Base):
    def test_tool_from_dock_opens_the_program_once(self):
        sent = []
        host = background.Host(settings(), ["dock"], start=lambda ask: sent.append(ask) or True)
        table(dock_on=True)
        one = dock.shared(host)
        one.launch({"k": "tool", "path": "qr", "name": "QR", "args": "", "target": ""})
        spin(1, lambda: sent)
        self.assertEqual(sent, [{"tool": "qr"}])
        one.do(("Сжать", "", "compress"), "/tmp/a.png")
        spin(1, lambda: len(sent) > 1)
        self.assertEqual(sent[1], {"paths": ["/tmp/a.png"], "where": "compress"})
        one.shutdown()

    def test_shutdown_timer_moves_to_the_program(self):
        from lovi.timer import engine
        engine._shared = None
        clock = engine.shared()
        clock.set_minutes(30)
        clock.start("off", "in")
        kept = {}
        background.keep_timer(kept)
        engine._shared = None
        host = mock.Mock(settings=kept)
        with mock.patch.object(store, "save_settings"):
            background.resume_timer(host)
        moved = engine._shared
        self.assertTrue(moved.running)
        self.assertEqual(moved.act, "off")
        self.assertAlmostEqual(moved.left(), 1800, delta=5)
        self.assertEqual(moved.minutes, 45)            # своё «сколько минут» человека не меняем
        self.assertNotIn(background.TIMER, host.settings)
        moved.cancel()
        engine._shared = None

    def test_request_survives_the_command_line(self):
        self.assertIsNone(background.asked(["LOVI.exe", "--tray"]))
        self.assertEqual(background.asked(["LOVI.exe", background.ASKED, json.dumps({"tool": "qr"})]), {"tool": "qr"})
        self.assertEqual(background.asked(["LOVI.exe", background.ASKED, "мусор"]), {})

    def test_apply(self):
        window = mock.Mock(gate=None)
        background.apply(window, {"tool": "disk", "section": "disk", "chat": True, "wish": "сожми"})
        window.tools.open.assert_called_once_with("disk")
        window.tools.page.go.assert_called_once_with("disk")
        window.tools.open_chat.return_value.wish.assert_called_once_with("сожми")
        window = mock.Mock(gate=object())
        background.apply(window, {"tool": "qr"})
        window.tools.open.assert_not_called()


@unittest.skipIf(sys.platform == "darwin", "на Mac работы без окна пока нет")
class Moves(Base):
    """Настоящий лёгкий процесс: тот же код, что запускает программа."""

    def child(self):
        code = ("import sys, tempfile\n"
                "from lovi import background, clip\n"
                f"background.server_name = clip.server_name = lambda: {self.name!r}\n"
                "sys.exit(background.main(['x', '--light']))\n")
        env = {**os.environ, "PYTHONPATH": ROOT, "LOVI_ACCOUNT": "0"}
        one = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.addCleanup(lambda: one.poll() is None and one.kill())
        self.addCleanup(one.stdout.close)
        self.addCleanup(one.stderr.close)
        return one

    def up(self, child):
        spin(20, lambda: background.held(background.light_name()) or child.poll() is not None)
        self.assertTrue(background.held(background.light_name()), f"лёгкий процесс не поднялся, код {child.poll()}: {child.stderr.read()[-1500:] if child.poll() is not None else None}")
        time.sleep(1.5)
        self.assertIsNone(child.poll(), child.stderr.read() if child.poll() is not None else "")

    def test_takeover_brings_everything_back(self):
        table(dock_on=True, pet_on=True)
        settings()
        child = self.child()
        self.up(child)
        host = mock.Mock(takes_over=True, settings={"terms": "old", "dock_taskbar": 1})
        began = time.monotonic()
        self.assertTrue(background.takeover(host))
        took = time.monotonic() - began
        self.assertFalse(background.held(background.light_name()))
        self.assertEqual(child.wait(10), 0)
        self.assertNotIn("dock_taskbar", host.settings)
        self.assertLess(took, 3.0)
        self.assertFalse(background.takeover(host))              # второй раз забирать нечего

    def test_waits_for_the_program_to_close(self):
        table(dock_on=True)
        settings()
        main = background.lock_for(self.name)
        self.assertTrue(main.tryLock(0))
        child = self.child()
        self.assertTrue(spin(20, lambda: background.held(background.light_name())))
        time.sleep(1)
        self.assertIsNone(child.poll())
        self.assertTrue(background.retire())                     # главная передумала: лёгкий уходит, не начав
        self.assertEqual(child.wait(10), 0)
        main.unlock()

    def test_nothing_to_keep_no_process(self):
        settings()
        self.assertEqual(self.child().wait(20), 0)

    def test_stop(self):
        table(pet_on=True)
        settings()
        child = self.child()
        self.up(child)
        self.assertTrue(background.retire(b"stop"))
        self.assertEqual(child.wait(10), 0)

    def test_leaves_when_the_last_thing_is_switched_off(self):
        table(pet_on=True)
        settings()
        child = self.child()
        self.up(child)
        table()
        self.assertEqual(child.wait(20), 0)

    def test_hung_process_is_removed(self):
        code = (f"from lovi import background\nimport time\n"
                f"lock = background.lock_for({self.name + '-light'!r})\nassert lock.tryLock(2000)\ntime.sleep(60)\n")
        one = subprocess.Popen([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "PYTHONPATH": ROOT})
        self.addCleanup(lambda: one.poll() is None and one.kill())
        self.assertTrue(spin(20, lambda: background.held(background.light_name())))
        self.assertTrue(background.retire(timeout=1.0))
        self.assertIsNotNone(one.wait(10))


class Tray(Base):
    def test_parts_from_the_menu_by_the_clock(self):
        table(dock_on=True, widgets_on=True, pet_on=True)
        ended = []
        lock = background.lock_for(background.light_name())
        life = background.Life(lock, done=lambda: ended.append(1))
        life.wait.stop()
        life.host = host = background.Host(settings(**{background.KEY: ["pet"]}), ["pet"], start=lambda ask: True)
        desk.wake(host)
        self.assertEqual(len(host.desk.tiles), 0)
        life.keep_part("widgets", True)
        self.assertEqual((len(host.desk.tiles), host.desk.pet is not None), (1, True))
        life.keep_part("dock", True)
        self.assertIsNotNone(host.dock)
        life.keep_part("dock", False)
        self.assertIsNone(host.dock)
        life.keep_part("pet", False)
        self.assertEqual(host.settings[background.KEY], ["widgets"])
        self.assertEqual(ended, [])
        life.keep_part("widgets", False)                 # убрали последнее: процесс уходит
        self.assertEqual(ended, [1])


@unittest.skipIf(sys.platform == "darwin", "на Mac нашего Dock нет")
class Toggle(Base):
    """Капсула в шапке и настройки за ней."""

    def host(self, **more):
        host = mock.Mock(dock=None, desk=None, settings=settings(**{background.KEY: [], **more}))
        host.set_option.side_effect = lambda name, value: host.settings.__setitem__(name, value)
        host.set_autostart.side_effect = lambda on: host.settings.__setitem__("autostart", on)
        return host

    def test_keep_and_drop(self):
        host = self.host()
        alone.set_kept("pet", host, True)
        alone.set_kept("dock", host, True)
        self.assertEqual(host.settings[background.KEY], ["dock", "pet"])
        alone.set_kept("pet", host, False)
        self.assertEqual(host.settings[background.KEY], ["dock"])

    def test_boot_returns_autostart_as_it_was(self):
        host = self.host(autostart=False)
        alone.set_kept("dock", host, True)
        alone.set_boot(host, True)
        self.assertTrue(alone.booting(host) and host.settings["autostart"])
        alone.set_kept("dock", host, False)              # оставлять нечего: запуск с системой как был
        self.assertFalse(host.settings["autostart"] or host.settings[background.BOOT])

    def test_one_tap_switches_the_thing_on(self):
        page = mock.Mock()
        page.dock.state = {"on": False}
        chip = mock.Mock(part="dock", page=page)
        alone.Chip.rouse(chip)
        page.power.click.assert_called_once_with()
        page.desk.state = {"pet": {"on": False}}
        chip.part = "pet"
        alone.Chip.rouse(chip)
        page.desk.pet_set.assert_called_once_with(on=True)


@unittest.skipIf(sys.platform == "darwin", "на Mac нашего Dock нет")
class TrayMenu(Base):
    def test_every_row_has_a_sign_and_switches(self):
        life = background.Life.__new__(background.Life)
        life.host = mock.Mock(settings={background.KEY: ["pet"]})
        life.keep_part = mock.Mock()
        menu = life.tray_menu()
        rows = {action.text(): action for action in menu.actions() if not action.isSeparator()}
        self.assertEqual(list(rows), ["Открыть LOVI", "Dock", "Виджеты", "Персонаж  ·  вкл", "HotKey", "Закрыть всё"])
        self.assertFalse(any(action.icon().isNull() for action in rows.values()))
        self.assertTrue(menu.testAttribute(Qt.WA_TranslucentBackground))      # углы скруглены
        rows["Персонаж  ·  вкл"].trigger()
        life.keep_part.assert_called_with("pet", False)
        rows["Dock"].trigger()
        life.keep_part.assert_called_with("dock", True)


class Light(unittest.TestCase):
    def test_no_tools_are_loaded(self):
        """Ради этого и затевалось: в лёгком процессе нет инструментов."""
        code = ("import sys\n"
                "import lovi.background, lovi.dock.service, lovi.dock.bar, lovi.widget.desk, lovi.pet.roam, lovi.trayicon\n"
                "print([m for m in ('lovi.toolbox', 'lovi.engine', 'lovi.fullpage', 'lovi.prefs', 'lovi.clip') if m in sys.modules])\n"
                "from lovi.studio import TOP, FullPage\nfrom lovi import toolbox\nassert TOP == toolbox.TOP and issubclass(FullPage, toolbox.Page)\n")
        found = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True, timeout=60)
        self.assertEqual(found.returncode, 0, found.stderr)
        self.assertEqual(found.stdout.strip(), "[]")


class Taskbar(Base):
    """Сторож: при переезде панель не мигает, а если преемника нет — возвращается."""

    def test_handover_with_successor(self):
        keeper.hand(123)
        lock = background.lock_for(background.light_name())
        self.assertTrue(lock.tryLock(0))
        with mock.patch.object(background, "held", return_value=True):
            self.assertTrue(keeper.passed(123, patience=1))
        self.assertFalse(keeper.mark().exists())
        lock.unlock()

    def test_handover_without_successor(self):
        keeper.hand(123)
        self.assertFalse(keeper.passed(123, patience=.5))

    def test_crash_is_not_a_handover(self):
        self.assertFalse(keeper.passed(123, patience=.5))
        keeper.hand(999)
        self.assertFalse(keeper.passed(123, patience=.5))
        keeper.mark().unlink()

    def test_dock_handover_keeps_the_taskbar(self):
        table(dock_on=True)
        host = background.Host(settings(), ["dock"], start=lambda ask: True)
        one = dock.shared(host)
        one.watcher = mock.Mock()
        watcher = one.watcher
        with mock.patch.object(one, "taskbar") as taskbar:
            one.handover()
        taskbar.assert_not_called()
        watcher.terminate.assert_not_called()
        self.assertEqual(keeper.mark().read_text(encoding="utf-8"), str(os.getpid()))
        self.assertIsNone(one.bar)
        keeper.mark().unlink()


if __name__ == "__main__":
    unittest.main()
