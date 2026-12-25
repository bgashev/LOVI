"""Шапка в толпе: все сочетания плашек, экранов и ширин. Никто ни на кого не заезжает, и в движении тоже."""
import itertools
import os
import random
import tempfile
import time
import unittest
from types import SimpleNamespace as Fake
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QApplication

from lovi import headrow, taskdock, ui

app = QApplication.instance() or QApplication([])
WIDTHS = (720, 760, 820, 900, 1000, 1100, 1300, 1700)
TOOLS = ["timer", "metro", "disk", "audio", "hotkey", "clicker", "widget", "qr", "notes", "tuner", "voice", "vector"]


def crowd():
    """Окно, у которого состав шапки решает проверка, а не сама программа."""
    window = ui.Window()
    window.poll_quiet = [window.taskdock.poll_timer.stop()]
    window.show()
    window.open_start()
    window.skip_intro()
    for name in ("sync_catcher", "sync_strip", "sync_logins"):
        setattr(window, name, lambda *a, **k: None)
    window.after.place = lambda *a, **k: None
    window.taskdock.sources = lambda: []
    window.taskdock.kept.look = lambda: None
    window.taskdock.kept.state = lambda key: taskdock.Opened.state(window.taskdock.kept, key) if key in window.tools.pages else Fake(note="Открыт", busy=key == "metro", share=.4 if key == "metro" else None, unsaved=False, draft=key == "audio")
    machines = [Fake(id=str(n), name=name, me=not n, on=True, kind="pc", os="win") for n, name in enumerate(("Компьютер", "MacBook", "Ноутбук"))]
    window.strip.service = Fake(order=lambda: machines, gate=True, control=True)
    window.strip.current = "1"
    window.strip.sync()
    window.update_line.show_state("ready", "Обновить до 3.147", "", 0)
    window.after.moon.show_key("off")
    return window


def put(window, shown, count):
    head = window.head
    for name, item in (("update", window.update_line), ("moon", window.after.moon), ("strip", window.strip), ("catcher", window.catcher), ("login", window.login_pill)):
        head.want(item, name in shown)
    window.taskdock.kept.keys = TOOLS[:count]
    window.taskdock.refresh(time.monotonic())
    window.raise_chrome()


def calm(window):
    """Доиграть всё, что ещё едет."""
    window.head.settle()
    for _ in range(3):
        window.taskdock.strip.step(1.0)
        window.taskdock.adapt()


def boxes(window):
    """Всё, что видно в верхней строке: имя → место."""
    head, found = window.head, {}

    def add(name, item, wide=None):
        if item is not None and item.isVisible():
            spot = item.mapTo(window, QPoint(0, 0))
            found[name] = QRect(spot, item.size())
    add("настройки", window.gear_btn)
    add("логотип", window.caption)
    add("открытые", window.taskdock.strip)
    add("чат", window.taskdock.rail())
    add("переключатель", window.switch)
    for name, item in (("телефон", window.phone_btn), ("компьютеры", window.strip), ("улов", window.catcher), ("обновление", window.update_line),
                       ("входы", window.login_pill), ("луна", window.after.moon)):
        if head.slots[item].w > 1:
            add(name, item)
    add("кнопки окна", window.drops)
    return found


def crash(window, gap):
    """gap — ближе этого соседи не стоят; в пути новичок раздвигает их из щёлки, поэтому там 0."""
    seen = boxes(window)
    for (a, one), (b, two) in itertools.combinations(seen.items(), 2):
        # у кнопок настроек и окна есть прозрачные поля
        if one.adjusted(-gap, 0, gap - (not gap), 0).intersects(two) and {a, b} not in ({"телефон", "кнопки окна"}, {"входы", "улов"}):
            return f"{a} {one.getRect()} × {b} {two.getRect()}"
    for name, box in seen.items():
        if box.left() < 0 or box.right() > window.width():
            return f"{name} за краем: {box.getRect()}"
    return ""


class Crowd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.patch = mock.patch.dict(os.environ, {"LOVI_DATA": cls.folder.name})
        cls.patch.start()
        cls.window = crowd()

    @classmethod
    def tearDownClass(cls):
        cls.window.close()
        cls.patch.stop()
        cls.folder.cleanup()

    SCREENS = ("tools", "tool", "chat", "talk", "loader", "convert")

    def go(self, screen):
        window = self.window
        if screen in ("loader", "convert"):
            window.set_section(ui.LOADER if screen == "loader" else ui.CONVERTER)
        else:
            window.set_section(ui.TOOLS)
            window.tools.back(False)
            if screen == "tool":
                window.tools.open("timer")
            elif screen in ("chat", "talk"):
                page = window.tools.open_chat(True)
                page.chat["messages"] = [{"role": "user", "content": "привет"}] if screen == "talk" else []
                page.rail.setFixedSize(100 if screen == "talk" else 68, 36)
                page.rail.show()
        window.sync_switch()
        app.processEvents()

    def test_every_mix_at_every_width(self):
        window, bad, tried = self.window, [], 0
        with mock.patch.object(headrow, "reduced_motion", lambda: True), mock.patch.object(taskdock, "reduced_motion", lambda: True):
            for screen in self.SCREENS:
                window.resize(1100, 740)
                self.go(screen)
                extra = ("catcher", "login") if screen == "loader" else ()
                for wide in WIDTHS:
                    window.setMinimumSize(720, 620)
                    window.resize(wide, 700)
                    app.processEvents()
                    for size in range(4):
                        for some in itertools.combinations(("update", "moon", "strip"), size):
                            for count in (0, 1, 4, 12):
                                put(window, (*some, *extra), count)
                                window.head.settle()
                                tried += 1
                                why = crash(window, 3)
                                if why:
                                    bad.append(f"{screen} {wide} {some} {count}: {why}")
        print(f"\nсочетаний: {tried}")
        self.assertFalse(bad, "\n" + "\n".join(bad[:25]))

    def test_nobody_touches_while_moving(self):
        window, bad, frames, dice = self.window, [], 0, random.Random(7)
        with mock.patch.object(headrow, "reduced_motion", lambda: False), mock.patch.object(taskdock, "reduced_motion", lambda: False):
            for turn in range(70):
                step = dice.random()
                if step < .25:
                    self.go(dice.choice(self.SCREENS))
                elif step < .55:
                    window.setMinimumSize(720, 620)
                    window.resize(dice.choice(WIDTHS), 700)
                put(window, [n for n in ("update", "moon", "strip") if dice.random() < .5] + (["catcher", "login"] if window.section == ui.LOADER else []), dice.choice((0, 1, 2, 3, 5, 9, 12)))
                if dice.random() < .3:
                    window.taskdock.say("Готово: Интервью с Асель", time.monotonic())
                    window.taskdock.refresh(time.monotonic())
                end = time.monotonic() + dice.choice((.06, .2, .6))
                while time.monotonic() < end:
                    app.processEvents()
                    frames += 1
                    why = crash(window, 0)
                    if why:
                        bad.append(f"{turn} {window.width()}: {why}")
                        break
                    time.sleep(.004)
        print(f"\nкадров: {frames}")
        self.assertFalse(bad, "\n" + "\n".join(bad[:25]))

    def test_message_from_afar_pushes_nobody_over(self):
        """«Свет»: слова занимают место переключателя, соседи расступаются и возвращаются как были."""
        from lovi.devices.edge import Edge
        window, bad, frames = self.window, [], 0
        light = Edge(window)
        light.rest.setInterval(600)
        with mock.patch.object(headrow, "reduced_motion", lambda: False), mock.patch.object(taskdock, "reduced_motion", lambda: False):
            for screen in ("tools", "talk", "loader"):
                window.resize(1100, 740)
                self.go(screen)
                for wide in (720, 900, 1100):
                    window.setMinimumSize(720, 620)
                    window.resize(wide, 700)
                    app.processEvents()
                    for some, count in (((), 0), (("update", "moon", "strip"), 12)):
                        for line in ("выключусь через 1 ч", "запустил «Рабочее место и музыка для вечера»"):
                            put(window, (*some, *(("catcher", "login") if screen == "loader" else ())), count)
                            calm(window)
                            before = {n: b.getRect() for n, b in boxes(window).items()}
                            light.tell("MacBook", line, "moon")
                            end, said = time.monotonic() + 1.5, False
                            while time.monotonic() < end:
                                app.processEvents()
                                frames += 1
                                said = said or window.switch.speaking and window.switch.talk == 1 and window.switch.width() >= light.words.wide(True) - 1
                                why = crash(window, 0)
                                if why:
                                    bad.append(f"{screen} {window.width()} {count} {line[:9]}: {why}")
                                    break
                                time.sleep(.004)
                            if not said:
                                bad.append(f"{screen} {window.width()} {count}: слова не поместились")
                            calm(window)
                            after = {n: b.getRect() for n, b in boxes(window).items()}
                            if not why and (set(after) != set(before) or window.switch.speaking or window.switch.talk):
                                bad.append(f"{screen} {window.width()} {count}: не вернулось {set(before) ^ set(after)}")
        print(f"\nкадров с сообщением: {frames}")
        self.assertFalse(bad, "\n" + "\n".join(bad[:25]))


if __name__ == "__main__":
    unittest.main()
