"""HotKey: работа с текстом, понимание просьб, цепочка шагов, запуск по папке, сторож раскладки и экран."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from lovi.hotkey import formats, guard, page, qwerty, ready, service, steps, system, textwork, words
from lovi.llm import skills


class Text(unittest.TestCase):
    def test_letters(self):
        self.assertEqual(textwork.swap_layout("ghbdtn"), "привет")
        self.assertEqual(textwork.swap_layout("руддщ"), "hello")
        self.assertEqual(textwork.accent("о"), ("add", ""))
        self.assertEqual(textwork.accent("дом"), ("put", "до\u0301м"))
        self.assertEqual(textwork.accent("замок")[0], "no")             # две гласные: не гадаем
        self.assertEqual(textwork.accent("о\u0301"), ("take", "о"))
        self.assertEqual(textwork.wrap(" 20 ", "", "°"), " 20° ")
        self.assertEqual(textwork.wrap("«а»", "«", "»"), "а")

    def test_numbers(self):
        self.assertEqual(textwork.count("1200*3+15%"), "4 140")
        self.assertIsNone(textwork.count("__import__('os')"))
        for was, now in {"Итого 1 122 001 тг": "Итого один миллион сто двадцать две тысячи один тг", "125000": "сто двадцать пять тысяч", "0": "ноль", "-12,50": "минус двенадцать целых пять десятых",
                         "21,02": "двадцать одна целая две сотых", "нет цифр": ""}.items():
            self.assertEqual(textwork.money(was), now)
        self.assertEqual(textwork.phones("8 (705) 123-45-67, +7 705 123 45 67"), "+7 705 123-45-67")

    def test_every_tool_survives_any_text(self):
        for name, (_, _, work) in textwork.TOOLS.items():
            for sample in ("", "а", "Привет, мир!\n\n- раз\n- два 12 000", "\u0301", "😀 <b>х</b>"):
                self.assertIsInstance(work(sample), str, name)

    def test_strike_is_different_everywhere(self):
        self.assertEqual(formats.way("strike", "telegram", ""), ("keys", "ctrl+shift+x"))
        self.assertEqual(formats.way("strike", "whatsapp.root", ""), ("wrap", "~"))
        self.assertEqual(formats.way("strike", "chrome", "Instagram"), ("signs", ""))
        self.assertEqual(formats.signs("super", "120 м2"), "120 м²")
        self.assertIsNone(formats.signs("bold", "Скидка"))
        for table in [t for _, t in formats.APPS + formats.SITES]:
            for way in table.values():
                if not way.endswith("_"):
                    [system.code_of(key) for key in way.split("+")]


class Words(unittest.TestCase):
    def test_requests(self):
        for asked, combo, want in (("Создай сценарий: скачай песню и сделай минус", "", ["download", "minus", "reveal"]),
                                   ("по ctrl+alt+D ставь знак тенге после выделенного", "custom:ctrl+alt:D", ["wrap"]),
                                   ("на ctrl+Lalt+Space на выделенную букву ставилось ударение", "custom:ctrl+alt:SPACE", ["accent"]),
                                   ("сделай хоткей: спрячь все окна и выключи звук, вторым нажатием верни всё обратно", "", ["hide", "mute", "second", "show"])):
            self.assertEqual(words.wants(asked), "make", asked)
            made = words.build(asked)
            self.assertEqual([s["do"] for s in made["steps"]], want, asked)
            self.assertEqual(made["when"]["combo"], combo)
        made = words.build("сделай сочетание чтобы вставлять «ИП Бгашев, г. Павлодар»")
        self.assertEqual(made["steps"], [{"do": "type", "text": "ИП Бгашев, г. Павлодар"}])
        made = words.build("когда в загрузках появится pdf, сожми его автоматически")
        self.assertEqual((made["when"]["kind"], made["when"]["mask"], made["steps"][0]["do"]), ("file", "*.pdf", "press"))
        for asked in ("как сделать сценарий?", "какая сегодня погода", "сделай видео по центру", "убери фон"):
            self.assertIsNone(words.wants(asked), asked)

    def test_chat_understands(self):
        self.assertEqual(skills.understand("создай сценарий рабочее место")[0][0], "hotkey")
        self.assertEqual(skills.understand("запусти сценарий рабочее место")[0][1]["act"], "run")
        self.assertNotEqual((skills.understand("запусти таймер на час") or [("",)])[0][0], "hotkey")

    def test_model_cannot_add_commands(self):
        made = words.from_answer('Вот: {"name": "Х", "steps": [{"do": "command", "line": "format c:"}, {"do": "kill", "app": "a"}, {"do": "volume", "level": 30}, {"do": "нет"}]}', "тише")
        self.assertEqual([s["do"] for s in made["steps"]], ["volume"])
        self.assertIsNone(words.from_answer("не знаю", "х"))

    def test_templates(self):
        combos = [ready.template(r[1])["when"].get("combo") for r in ready.READY]
        self.assertEqual(len([c for c in combos if c]), len({c for c in combos if c}))
        for row in ready.READY:
            self.assertEqual(len(ready.template(row[1])["steps"]), len(row[6]), row[1])

    def test_keys_do_not_meet(self):
        """Готовые сценарии не делят клавиши ни между собой, ни с диктовкой; старое «Ударение» уступает ей место."""
        from lovi.dictate import keys
        combos = [ready.key(row[5]) for row in ready.READY if "+" in row[5]]
        self.assertEqual(len(combos), len(set(combos)))
        for name in keys.COMBOS:
            self.assertNotIn(ready.spoken({"dictate_on": True, "dictate_key": name}), combos)
        self.assertTrue(all(keys.custom(c) for c in combos))
        old = ready.template("accent")
        old["when"] = ready.by_keys("ctrl+alt+SPACE")
        busy = {"dictate_on": True, "dictate_key": "ctrl_alt_space"}
        self.assertFalse(ready.part([old], {}))                          # диктовки нет: человек привык, не трогаем
        self.assertTrue(ready.part([old], busy))
        self.assertEqual(old["when"]["combo"], "custom:ctrl+alt:A")
        self.assertFalse(ready.part([old], busy))

    def test_broken_file_does_not_break(self):
        self.assertEqual(ready.tidy({"steps": [{"do": "нет"}, {"do": "wait", "seconds": "много"}], "when": {"kind": "time", "at": "99:99"}})["steps"], [{"do": "wait", "seconds": 1}])


class Guard(unittest.TestCase):
    def test_judge(self):
        good = "привет как дела завтра спасибо пожалуйста макет визитки клиенту нужно хорошо сегодня вечером объявление".split()
        self.assertGreaterEqual(sum(guard.judge(textwork.swap_layout(w)) == w for w in good), len(good) - 1)
        good += ("hello design ok wifi url pdf css nginx bgashev lovi voob iphone gmail whatsapp rgb cmyk ctrl хз спс вк ооо тоо қазақша рахмет ghz xml brrr rhythm "
                 "Павлодар Иртыш coreldraw github photoshop.com test@mail.ru user_name iPhone").split()
        self.assertEqual([w for w in good if guard.judge(w)], [])
        short_ = {"blb": "иди", "yf": "на", "yt": "не", "jy": "он", "vs": "мы", "nj": "то", "еру": "the", "ащк": "for"}
        self.assertEqual({w: guard.judge(w) for w in short_}, short_)
        for w in "ok vk pdf psd cdr jpg ai tg css ui the and but not тз тоо ип он вы их".split():
            self.assertIsNone(guard.judge(w), w)
        self.assertEqual(guard.look_back(["hello", "blb"], "yf"), [("blb", "иди")])       # оглянулись на одно слово назад
        self.assertEqual(guard.look_back(["blb"], "yf", {"blb"}), [])                       # белый список сильнее
        self.assertEqual(guard.look_back(["pdf"], "yf"), [])
        self.assertEqual((guard.judge("ghbdtn!"), guard.judge("Ghbdtn")), ("привет!", "Привет"))


class Host(QWidget):
    def __init__(self):
        super().__init__()
        self.settings, self.sent = {}, []

    def to_phone(self, files):
        self.sent += files


class Chain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.home = tempfile.mkdtemp()
        patch = mock.patch.dict(os.environ, {"LOVI_DATA": self.home})
        patch.start()
        self.addCleanup(patch.stop)
        self.host = Host()
        self.mine = service.shared(self.host)
        self.addCleanup(self.mine.shutdown)
        for name in ("Ears", "MacEars"):                # настоящие клавиши тестам не нужны
            patch = mock.patch.object(service, name, mock.Mock(return_value=mock.Mock(taken=set())))
            patch.start()
            self.addCleanup(patch.stop)

    def until(self, done, seconds=8):
        end = time.time() + seconds
        while time.time() < end and not done():
            self.app.processEvents()
            time.sleep(.01)
        return done()

    def go(self, *chain, **start):
        one = ready.tidy({"name": "проверка", "steps": list(chain)})
        self.mine.all.append(one)
        said, lines = [], []
        self.mine.ended.connect(lambda name, line, good: said.append((line, good)) if name == one["id"] else None)
        self.mine.said.connect(lambda name, line: lines.append(line) if name == one["id"] else None)
        with mock.patch.object(service.Context, "ask", lambda *_: "Мия"), mock.patch.object(self.mine, "show_hud"):
            self.assertTrue(self.mine.go(one, **start))
            self.assertTrue(self.until(lambda: said))
        return said[0], lines

    def test_new_order(self):
        made, _ = self.go({"do": "ask"}, {"do": "folders", "tree": "{ответ}\n{ответ}/Макет: 1", "folder": self.home})
        self.assertTrue(made[1], made)
        self.assertTrue(os.path.isdir(os.path.join(self.home, "Мия", "Макет  1")))

    def test_files_are_never_overwritten(self):
        a, b = os.path.join(self.home, "а.txt"), os.path.join(self.home, "б.txt")
        for path in (a, b):
            open(path, "w", encoding="utf-8").write(path)
        made, _ = self.go({"do": "rename", "name": "итог"}, files=[a, b])
        self.assertTrue(made[1], made)
        self.assertEqual(sorted(n for n in os.listdir(self.home) if n.startswith("итог")), ["итог (2).txt", "итог.txt"])

    def test_trouble_stops_and_explains(self):
        made, lines = self.go({"do": "trash"}, {"do": "say", "text": "сюда не дойдёт"})
        self.assertEqual((made[1], lines), (False, []))
        self.assertIn("файл", made[0])

    def test_condition_is_not_a_mistake(self):
        self.assertTrue(self.go({"do": "if", "what": "file"}, {"do": "trash"})[0][1])

    def test_second_press_goes_on(self):
        one = ready.tidy({"name": "пара", "steps": [{"do": "second"}, {"do": "say", "text": "вернул"}]})
        self.mine.all.append(one)
        lines, waits = [], []
        self.mine.said.connect(lambda _, line: lines.append(line))
        self.mine.waits.connect(waits.append)
        with mock.patch.object(self.mine, "show_hud"):
            self.mine.pressed(one["id"])
            self.assertTrue(self.until(lambda: waits))
            self.mine.pressed(one["id"])
            self.assertTrue(self.until(lambda: lines == ["вернул"]))

    def test_file_in_folder_starts_it_once(self):
        folder = os.path.join(self.home, "вход")
        os.makedirs(folder)
        open(os.path.join(folder, "старый.pdf"), "w").write("1")
        one = ready.tidy({"name": "папка", "on": True, "when": {"kind": "file", "folder": folder, "mask": "*.pdf"}, "steps": [{"do": "say", "text": "{имя}"}]})
        lines = []
        self.mine.said.connect(lambda _, line: lines.append(line))
        with mock.patch.object(self.mine, "show_hud"):
            self.mine.put(one)
            self.until(lambda: False, 2.6)
            open(os.path.join(folder, "новый.pdf"), "w").write("2")
            open(os.path.join(folder, "новый.pdf.crdownload"), "w").write("2")
            self.assertTrue(self.until(lambda: lines, 9))
            self.until(lambda: False, 2.4)
        self.assertEqual(lines, ["новый"])

    def test_screen(self):
        box = QWidget(self.host)
        box.host, box.back = self.host, lambda: None
        view = page.HotKeyPage(box)
        view.resize(1240, 780)
        view.adopt("minus")
        self.assertEqual(len(view.now["steps"]), 3)
        view.append("volume")
        view.panel.one["steps"][3]["level"] = 15
        view.keep()
        self.assertEqual(ready.load()[0]["steps"][3]["level"], 15)
        view.move_step(3, 0)
        view.keep()
        self.assertEqual([s["do"] for s in ready.load()[0]["steps"]], ["volume", "download", "minus", "reveal"])
        view.remove(0)
        view.scenario_act("copy")
        self.assertEqual(len(self.mine.all), 2)
        self.assertEqual(view.now["when"]["combo"], "")          # у копии своих клавиш ещё нет
        view.adopt("send")
        for key in steps.STEPS:                                  # настройки каждого узла рисуются
            view.now["steps"] = [steps.STEPS[key].start()]
            view.pick(0)
        for kind in ("keys", "time", "file", "app", "words"):
            view.now["when"] = ready.when_of({"kind": kind, "at": "9:00", "folder": "", "app": ""})
            view.pick(-1)
        view.turn("keyboard")
        board = view.keyboard
        self.until(lambda: False, .4)
        if os.environ.get("SHOT"):
            view.grab().save(os.environ["SHOT"] + "keys.png")
        boxes = dict(board.boxes())
        self.assertTrue(all(b.right() < board.side().left() for b in boxes.values()))
        move = lambda at: board.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, at, at, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        one, row = board.rows()[0]
        move(row.center())                                       # навёл на строку: клавиатура сама показала его сочетание
        self.assertEqual((board.row, len(board.taken())), (one["id"], 1))
        self.assertIn(one["name"], board.talk()[1])
        move(boxes["J"].center())
        self.assertIn("свободно", board.talk()[1])
        self.assertEqual(board.talk()[0], "Control+Option+J" if sys.platform == "darwin" else "Ctrl+Alt+J")
        name = next(n for n, _ in view.keyboard.boxes() if n == "J")
        at = dict(view.keyboard.boxes())[name].center()
        QTest.mouseClick(view.keyboard, Qt.LeftButton, Qt.NoModifier, at.toPoint())
        self.assertEqual(view.now["when"]["combo"], "custom:ctrl+alt:J")
        view.grab()
        self.assertFalse(self.mine.guarding)                     # клавиатуру без спроса никто не слушает

    def test_plus_comes_to_hand(self):
        """Плюс появляется у того края плашки, к которому подвели мышь, и новый шаг встаёт туда."""
        from PySide6.QtCore import QPointF
        self.host.set_option = self.host.settings.__setitem__
        box = QWidget(self.host)
        box.host, box.back = self.host, lambda: None
        view = page.HotKeyPage(box)
        view.resize(1240, 780)
        box.resize(1240, 780)
        self.host.resize(1240, 780)
        self.host.show()
        box.show()
        view.show()
        view.adopt("minus")                                      # запуск и три шага
        board = view.board
        self.until(lambda: False, .8)

        def near(n, side, far=22):
            b = board.box(n)
            at = {"r": QPointF(b.right() + far, b.center().y()), "l": QPointF(b.left() - far, b.center().y()), "b": QPointF(b.center().x(), b.bottom() + far), "t": QPointF(b.center().x(), b.top() - far), "in": b.center()}[side]
            board.plus = None
            board.lure(at)
            return board.plus and board.plus[0]
        self.assertIsNone(near(1, "in"))                         # над самой плашкой не мешает
        self.assertIsNone(near(1, "b", 90))
        self.assertEqual([near(0, "r"), near(1, "l"), near(1, "r")], [0, 0, 1])       # между плашками вклинивается в нить
        self.assertEqual(near(3, "b"), 3)
        near(1, "r")
        self.until(lambda: False, .5)
        if os.environ.get("SHOT"):
            view.grab().save(os.environ["SHOT"] + "plus_mid.png")
        was = [s["do"] for s in view.now["steps"]]
        what = board.hit(board.spot)
        self.assertEqual(what, ("plus", 1))
        QTest.mouseClick(board, Qt.LeftButton, Qt.NoModifier, board.spot.toPoint())
        self.assertTrue(view.store.isVisible())
        view.append("volume")
        self.assertEqual([s["do"] for s in view.now["steps"]], [was[0], "volume", *was[1:]])
        view.store.hide()
        near(4, "b")
        self.until(lambda: False, .6)
        if os.environ.get("SHOT"):
            view.grab().save(os.environ["SHOT"] + "plus_end.png")
        view.append("volume")                                    # без плюса — в конец
        self.assertEqual(view.now["steps"][-1]["do"], "volume")
        view.close()

    def test_layout_page(self):
        """QWERTY: проба правит вместе с прошлым словом, белый список живёт и сильнее всего."""
        self.host.set_option = self.host.settings.__setitem__
        self.host.settings["hotkey_layout"] = True
        box = QWidget(self.host)
        box.host, box.back = self.host, lambda: None
        view = qwerty.QwertyPage(box)
        view.resize(1160, 760)
        box.resize(1240, 780)
        self.host.resize(1240, 780)
        self.host.show()
        view.show()
        fix = view.fix
        shot = lambda name: view.grab().save(os.environ["SHOT"] + name) if os.environ.get("SHOT") else None

        def type_(words):
            for sign in words:
                fix.try_.insertPlainText(sign)
        type_("blb yf ghbdtn ")
        self.assertEqual(fix.try_.text(), "иди на привет ")
        fix.word.setText("Коворк, ghbdtn")
        fix.add()
        self.assertEqual(self.mine.white, ["Коворк", "ghbdtn"])
        fix.try_.setText("")
        type_("ghbdtn ")
        self.assertEqual(fix.try_.text(), "ghbdtn ")
        self.mine.count(3)
        self.mine.spare("ntrcn")
        self.mine.count(-1)
        self.assertEqual((self.mine.counted(), self.mine.white[0]), ((2, 2), "ntrcn"))
        self.until(lambda: False, 1.9)
        shot("fix_1.png")
        fix.lists.select("apps")
        fix.swap("apps")
        self.mine.keep_apps({"photoshop": {"title": "Photoshop", "path": "C:/photoshop.exe", "mode": "off"}, "code": {"title": "Code", "path": "C:/code.exe", "mode": "calm"}})
        self.until(lambda: False, .6)
        shot("fix_apps.png")
        QTest.mouseClick(fix.apps, Qt.LeftButton, Qt.NoModifier, fix.apps.boxes[0].center().toPoint())
        self.assertEqual(self.mine.apps["photoshop"]["mode"], "calm")
        QTest.mouseClick(fix.apps, Qt.LeftButton, Qt.NoModifier, fix.apps.cross(fix.apps.boxes[1]).center().toPoint())
        self.assertEqual(list(self.mine.apps), ["photoshop"])
        fix.lists.select("show")
        fix.swap("show")
        self.assertEqual(self.mine.smart("show"), "wave")
        self.until(lambda: False, 1.1)
        shot("fix_show.png")
        spot = fix.kinds.cell(5).center()
        fix.kinds.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, spot, spot, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        QTest.mouseClick(fix.kinds, Qt.LeftButton, Qt.NoModifier, spot.toPoint())
        self.assertEqual(self.mine.smart("show"), "spark")
        fix.lists.select("words")
        fix.swap("words")
        fix.try_.setText("")
        type_("првиет ")
        self.assertEqual(fix.try_.text(), "привет ")            # опечатки чинит сразу
        fix.typos.click()                                        # выключили — слово остаётся как набрано
        fix.try_.setText("")
        type_("првиет ")
        self.assertEqual(fix.try_.text(), "првиет ")
        fix.typos.click()
        self.assertIsNone(self.mine.smart("learn"))
        fix.flip(False)
        fix.flip(True)                                           # первое включение: предложил, но сам не включил
        self.until(lambda: False, .6)
        shot("fix_offer.png")
        self.assertTrue(fix.offer.isVisible())
        self.assertIsNone(self.mine.smart("learn"))
        fix.offer.leave(True)
        self.assertTrue(self.mine.smart("learn") and fix.learn.isChecked())
        self.until(lambda: not fix.offer.isVisible(), 2)
        fix.flip(False)
        fix.flip(True)
        self.assertFalse(fix.offer.isVisible())
        fix.keys.select("pause")
        self.mine.set_smart("flip", "pause")
        drop = next(b for w, b in zip(fix.white.words, fix.white.boxes) if w == "ghbdtn")
        QTest.mouseClick(fix.white, Qt.LeftButton, Qt.NoModifier, fix.white.cross(drop).center().toPoint())
        self.assertEqual(self.mine.white, ["ntrcn", "Коворк"])
        self.mine.keep_white([*self.mine.white, "выглдит", "оченбь", "фыва", "lovi"])          # мусор из прошлых версий
        self.until(lambda: False, .5)
        self.assertEqual(sorted(fix.white.odd), ["выглдит", "оченбь", "фыва"])
        self.assertTrue(fix.sweep.isVisible())
        shot("fix_junk.png")
        QTest.mouseClick(fix.sweep, Qt.LeftButton)
        self.assertEqual(self.mine.white, ["ntrcn", "Коворк", "lovi"])
        self.assertFalse(fix.sweep.isVisible())
        self.mine.keep_white([*self.mine.white, "прни"])
        QTest.mouseClick(fix.stay, Qt.LeftButton)
        self.assertEqual((self.mine.white[-1], fix.white.odd, fix.stay.isVisible()), ("прни", {}, False))
        view.resize(1020, 660)
        self.until(lambda: False, .2)
        for one in (fix.try_, fix.word, fix.plus, fix.area, fix.switch, fix.typos, fix.learn, fix.keys, fix.lists):
            self.assertTrue(fix.rect().contains(one.geometry()), one)
        self.assertGreaterEqual(fix.area.height(), 60)
        self.assertFalse(fix.word.geometry().intersects(fix.plus.geometry()))
        shot("fix_2.png")
        fix.flip(False)
        self.assertFalse(self.mine.guarding)
        self.assertEqual(self.mine.trying, False)
        self.host.hide()

    def test_false_alarms(self):
        """Нарочная латиница, единицы, ключи команд и имена остаются как есть; рядом с английским словом сомнения толкуются в пользу человека."""
        from lovi.hotkey import spell
        for word in ("deps", "fps", "-v", "--help", "HTTPX", "kB", "шт", "шт.", "ITK", "dtype", ',"wdth"'):
            self.assertIsNone(spell.correct(word), word)
        self.assertIsNone(spell.correct("vs", before="Photoshop"))
        for was, now in (("yt", "не"), ("vs", "мы"), ("ghbdtn", "привет"), ("руддщ", "hello"), ("rfr", "как"), ("цщкв", "word"), ("Ghbdtn!", "Привет!")):
            self.assertEqual((spell.correct(was) or [None])[0], now, was)

    def test_shut_is_polite(self):
        """Закрыть совсем: спрятавшихся в трей снимаем, тех, кто спрашивает о сохранении, не трогаем, пока не велели."""
        from lovi.hotkey import system
        alive, shown, killed = {"telegram", "photoshop", "steam", "explorer"}, {"telegram", "photoshop"}, []

        def close(window):
            shown.discard("telegram")                       # ушёл в трей, Photoshop показал вопрос

        def kill(name):
            killed.append(name)
            alive.discard(name)
        with mock.patch.multiple(system, WINDOWS=True, processes=lambda: set(alive), windows=lambda: [(1, "", n) for n in shown], close=close, kill=kill):
            made = system.shut(["Telegram.exe", "photoshop", "steam", "explorer", "нет"], sleep=lambda s: None, patience=0)
            self.assertEqual(dict(made), {"telegram": True, "photoshop": False, "steam": True, "нет": True})
            self.assertEqual(sorted(killed), ["steam", "telegram"])
            self.assertEqual(system.shut(["photoshop"], True, lambda s: None, 0), [("photoshop", True)])

    def test_before_a_game(self):
        """Готовый «Перед игрой»: саму игру из списка не закрывает, а полки готовых закрыты, пока не нажмёшь."""
        from lovi.hotkey import programs, system
        items = [{"title": t, "path": f"C:/{t}.exe", "target": f"C:/{t}.exe", "who": t.lower(), "open": n < 3} for n, t in enumerate(("Discord", "Steam", "Telegram", "Adobe Photoshop", "Blender", "CorelDRAW", "FL Studio", "Figma", "OBS"))]
        box = QWidget(self.host)
        box.host, box.back = self.host, lambda: None
        self.host.set_option = self.host.settings.__setitem__
        self.host.resize(1240, 780)
        self.host.show()
        view = page.HotKeyPage(box)
        box.resize(1240, 780)
        view.resize(1240, 780)
        box.show()
        view.show()
        shot = lambda name: view.grab().save(os.environ["SHOT"] + name) if os.environ.get("SHOT") else None
        self.until(lambda: False, .4)
        shelf = view.shelf
        self.assertFalse([1 for kind, *_ in shelf.rows if kind == "ready"])
        shot("fold0.png")
        shelf.fold("system")
        self.until(lambda: shelf.folds.get("system") == 1.0, 2)
        shot("fold1.png")
        self.assertIn("game", [key for kind, key, *_ in shelf.rows if kind == "ready"])
        shelf.fold("text")
        self.until(lambda: shelf.folds.get("text") == 1.0, 2)
        self.assertFalse(any(key == "game" for _, key, *_ in shelf.rows))                       # открыта всегда одна
        view.adopt("game")
        self.assertEqual([one["do"] for one in view.now["steps"]], ["shut", "waitapp", "reopen"])
        self.assertEqual((view.now["when"], view.panel.what), ({"kind": "app", "app": ""}, -1))
        shot("game0.png")
        with mock.patch.object(programs, "running", lambda: items[:3]), mock.patch.object(programs, "installed", lambda: items), mock.patch.object(programs, "_found", items):
            row = view.panel.findChild(programs.AppRow)
            row.click()
            pick = view.findChildren(programs.Picker)[-1]
            self.until(lambda: pick.t == 1.0 and pick.rows.rows, 2)
            shot("pick1.png")
            pick.find.setText("ste")
            QTest.keyClick(pick.find, Qt.Key_Return)
            self.until(lambda: view.now["when"]["app"], 1)
            self.assertEqual(view.now["when"]["app"], "C:/Steam.exe")
            self.until(lambda: view.findChild(programs.Picker) is None, 1)
            view.pick(0)
            button = next(b for b in view.panel.findChildren(QAbstractButton) if b.text() == "Выбрать программы и игры")
            button.click()
            pick = view.findChildren(programs.Picker)[-1]
            self.until(lambda: pick.t == 1.0, 1)
            for n, (one, _) in enumerate(pick.rows.rows):
                if isinstance(one, dict) and one["title"] in ("Discord", "Telegram", "Steam"):
                    pick.rows.take(n)
            shot("pick2.png")
            pick.finish()
            self.until(lambda: view.findChild(programs.Picker) is None, 1)
            shot("game1.png")
        self.assertEqual(sorted(view.now["steps"][0]["apps"]), ["discord", "steam", "telegram"])
        asked, woken, alive, quick = [], [], {"steam"}, steps.until_closed
        roads = {"discord": "C:/Discord.exe", "telegram": "C:/Telegram.exe", "steam": "C:/Steam.exe"}
        view.pick(0)
        shot("game2.png")
        name = view.now["id"]
        with mock.patch.multiple(system, shut=lambda names, hard, sleep: asked.extend(names) or [(n, True) for n in names], roads=lambda: roads, processes=lambda: set(alive), wake=lambda road: woken.append(road) or True), \
                mock.patch.object(steps, "until_closed", lambda app, sleep: quick(app, lambda _: sleep(.02))):
            self.mine.go(self.mine.find(name))
            self.until(lambda: name in steps.sleeping(), 3)
            self.until(lambda: False, .4)
            self.assertEqual(sorted(asked), ["discord", "telegram"])                            # игру не трогаем
            self.assertTrue(name in self.mine.running and not woken)                             # игра идёт: ждём, сколько бы ни шла
            self.assertEqual(self.mine.hud.state, "wait")
            alive.clear()
            self.until(lambda: not self.mine.running, 5)
            self.assertEqual(sorted(woken), ["C:/Discord.exe", "C:/Telegram.exe"])               # закрылась: будим
            self.assertEqual(steps.sleeping(), {})
            woken.clear()                                                                        # LOVI перезапустили посреди игры: список пережил
            steps.sleeping({name: {"app": "steam", "roads": [__file__]}})
            steps.resume(lambda _: None)
            self.assertEqual((woken, steps.sleeping()), ([__file__], {}))
        view.scenario_act("sleep")
        self.assertEqual([one["do"] for one in view.now["steps"]], ["shut"])
        view.scenario_act("wake")
        self.assertEqual([one["do"] for one in view.now["steps"]], ["shut", "waitapp", "reopen"])
        view.open_store(0)
        shot("store.png")
        view.store.back.click()
        self.assertFalse(view.store.isVisible())
        words_ = [view.board.word(n) for n in range(view.board.count())]
        self.assertEqual(words_, ["Если", "То", "Когда", "То"])
        view.fresh()                                                                            # пустой: «То» зовёт выбрать действие
        view.store.hide()
        self.until(lambda: False, .6)
        shot("ghost.png")
        QTest.mouseClick(view.board, Qt.LeftButton, Qt.NoModifier, view.board.ghost().center().toPoint())
        self.assertTrue(view.store.isVisible())
        view.append("if")
        view.append("mute")
        view.append("say")
        self.assertIsNone(view.board.ghost())
        self.assertEqual([view.board.word(n) for n in range(4)], ["Если", "Если", "То", "Потом"])
        self.until(lambda: False, .8)
        shot("chain.png")
        self.host.hide()

    def test_list_drops_and_stretches(self):
        """Корзинка в строке с вопросом, список тянется вбок и помнит ширину, плитка не липнет к ползунку."""
        box = QWidget(self.host)
        box.host, box.back = self.host, lambda: None
        self.host.set_option = self.host.settings.__setitem__
        view = page.HotKeyPage(box)
        view.resize(1240, 780)
        view.show()
        view.adopt("minus")
        view.adopt("send")
        shelf, was = view.shelf, view.now["id"]
        other = next(one["id"] for one in self.mine.all if one["id"] != was)
        view.arrange()
        spot = lambda name: shelf.place(next(b for k, key, b, _ in shelf.rows if key == name))
        shot = lambda name: view.grab().save(os.environ["SHOT"] + name) if os.environ.get("SHOT") else None
        tap = lambda at: QTest.mouseClick(shelf, Qt.LeftButton, Qt.NoModifier, at.toPoint())
        self.until(lambda: False, .1)
        move = lambda at: shelf.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, at, at, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
        move(shelf.parts(spot(other))["bin"].center())
        self.until(lambda: False, .4)
        shot("hk_bin.png")
        parts = shelf.parts(spot(other))
        self.assertFalse(parts["bin"].intersects(parts["flip"]))
        tap(parts["bin"].center())                                              # корзинка только спрашивает
        self.until(lambda: False, .4)
        self.assertEqual((shelf.asks, len(self.mine.all)), (other, 2))
        shot("hk_ask.png")
        tap(shelf.answers(spot(other))["no"].center())
        self.until(lambda: shelf.asks is None, 1)
        self.assertEqual(len(self.mine.all), 2)
        tap(parts["bin"].center())
        self.until(lambda: False, .4)
        tap(shelf.answers(spot(other))["yes"].center())
        self.assertEqual([one["id"] for one in self.mine.all], [was])
        self.assertEqual(view.now["id"], was)                                   # открытый сценарий на месте
        for want, got in ((900, 440), (10, 236), (330, 330)):
            view.grip.take(want)
            self.assertEqual(shelf.width(), got)
            bar = view.list.width() - page.BAR
            self.assertGreaterEqual(bar - spot(was).right(), 8)
            self.assertGreaterEqual(view.board.width(), 400)
            self.assertEqual(view.grip.geometry().left(), view.list.geometry().right() + 1)
            shot(f"hk_{got}.png")
        view.grip.settled.emit(view.grip.value)
        self.assertEqual(self.host.settings["hotkey_list"], 330)
        view.resize(1020, 660)
        self.assertGreaterEqual(view.board.width(), 380)
        view.hide()

    @unittest.skipUnless(sys.platform == "win32", "только Windows")
    def test_windows_answers(self):
        self.assertTrue(system.screens())
        self.assertIsInstance(system.windows(), list)
        self.assertIn("python", " ".join(system.processes()))
        self.assertIn(system.registry(system.LOOK, "AppsUseLightTheme"), (None, 0, 1))
        self.assertIsInstance(guard.secret(), bool)
if __name__ == "__main__":
    unittest.main()