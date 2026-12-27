"""Свой персонаж: разбор ответа ИИ, мусор, хранение, мастерская."""
import copy
import json
import os
import tempfile
import time
import unittest
from unittest import mock

home = tempfile.mkdtemp()
os.environ.update(HOME=home, XDG_DATA_HOME=home, APPDATA=home, QT_QPA_PLATFORM="offscreen")
from PySide6.QtCore import QCoreApplication, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi import mirror
from lovi.widget import steps
from lovi.pet import builds, dream, figure, body, five, kin, looks, own, roam, tell


def sample():
    one = copy.deepcopy(tell.SAMPLE)
    acts = [copy.deepcopy(a) for _, d in five.ALL for a in d["acts"][:2]]
    for act in acts:                                    # чужие занятия двигают чужие детали: оставим только предметы и самого героя
        act["parts"] = {"hero": {"y": [[0, 0], [.5, -6], [1, 0]]}}
        act["props"] = []
    one["acts"] += acts[:4]
    return one


def draw(hero, st="sit", look="flat", t=1.7, **more):
    body.HEROES.append(hero)
    image = QImage(360, 360, QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    try:
        p.translate(180, 300)
        p.scale(1.3, 1.3)
        o = body.Hero(**{**dict(st=st, t=1.0, sq=1.0, dir=1, ph=3.0, blink=1, vx=0, look=True, gz=(1, 0), flip=0.0, par=0.0, x=0, y=0), **more})
        looks.draw(p, len(body.HEROES) - 1, o, t, look, 1.3)
    finally:
        p.end()
        body.HEROES.pop()
    return image


class Reading(unittest.TestCase):
    def test_ready_figure_is_sweet_and_reads_back(self):
        """Готовая фигура: любой набор ушей, хвоста и мордочки без огрехов, а щёки и глаза на лице."""
        act = {**tell.SAMPLE["acts"][0], "props": [], "parts": {"hero": {"y": [[0, 0], [.5, -8], [1, 0]]}, "tail": {}}}
        for ears in figure.EARS:
            for tail, face, marks in (("fluffy", "mask", ["belly", "socks"]), ("long", "muzzle", ["stripes"]), ("none", "beak", []), ("dragon", "patches", ["spots", "brow"]), ("puff", "plain", ["чушь"])):
                raw = {**tell.FIGURE, "figure": {"ears": ears, "tail": tail, "face": face, "marks": marks}, "acts": [{**act, "parts": {"hero": act["parts"]["hero"]}}] * 5}
                got = kin.check(raw)
                self.assertEqual(kin.flaws(got), [], (ears, tail, face))
                self.assertEqual(own.read(tell.pack(got)), got)
                self.assertNotIn('"earL"', tell.pack(got))               # ИИ видит только то, что добавил сам
                self.assertIn("scarf", [q["id"] for q in got["parts"]])

    def test_hat_does_not_hide_ears(self):
        """Зайчик с широкой шляпой остаётся зайчиком: она садится между ушами, уши видны почти целиком."""
        act = {**tell.SAMPLE["acts"][0], "props": [], "parts": {"hero": {"y": [[0, 0], [.5, -8], [1, 0]]}}}
        hat = {"id": "hat", "in": "head", "at": [0, -40], "draw": [{"path": "M-15-40C-15-60 15-60 15-40Z", "fill": "accent"}, {"oval": [0, -39.5, 22, 2.6], "fill": "dark"}]}
        glasses = {"id": "glasses", "in": "head", "at": [0, -29], "draw": [{"oval": [-7.6, -29, 5, 5], "line": "dark", "wide": 1.4}]}
        for ears in figure.EARS:
            got = kin.check({**tell.FIGURE, "figure": {"ears": ears, "tail": "puff", "face": "muzzle"}, "parts": copy.deepcopy([hat, glasses]), "acts": [act] * 5})
            parts = {q["id"]: q for q in got["parts"]}
            wide = kin.outline(parts["hat"]["draw"][1]).boundingRect().width()
            self.assertLessEqual(wide, figure.ROOM.get(ears, 44) + .3, ears)
            self.assertEqual(parts["glasses"]["draw"], kin.check({**tell.FIGURE, "parts": [glasses], "acts": [act] * 5})["parts"][-1]["draw"])
            self.assertEqual(own.read(tell.pack(got)), got)              # второй раз шляпа не усыхает
        for broken in ([{"id": "hat", "in": "head", "draw": [{"path": "M", "fill": "accent"}]}], [{"id": "hat", "draw": 5}], [7]):
            got = kin.check({**tell.FIGURE, "figure": {"ears": "bunny"}, "parts": broken, "acts": [act] * 5})      # кривая шляпа не губит зайца
            self.assertFalse([f for q in got["parts"] if q["id"] == "hat" for f in q["draw"]])

    def test_dream(self):
        """Подряд идут разные миры, а внутри мира никто не повторяется, пока не выйдут все."""
        for seed in range(30):
            one = dream.Dream(seed)
            got = [one.next() for _ in range(27)]
            who = [g.split(". ")[0] for g in got]
            home = [next(w for w, rows in dream.WORLDS.items() if q in rows) for q in who]
            self.assertEqual(len(set(who)), 27)
            self.assertTrue(all(a != b for a, b in zip(home, home[1:])))
            self.assertLess(max(map(len, got)), 92)

    def test_side_face_is_noticed(self):
        got = kin.check({**tell.SAMPLE, "acts": tell.SAMPLE["acts"] * 5, "eyes": {"x": [8, 17], "y": -26, "r": [4, 5], "ink": "ink", "in": "body"}})
        self.assertIn("глаза вылезают за край головы", kin.flaws(got))

    def test_wrapped_answer(self):
        words = "Держи персонажа!\n```json\n" + json.dumps(sample(), ensure_ascii=False, indent=1)[:-2] + ",\n}\n```\nНравится?"
        got = own.read(words)
        self.assertEqual((got["name"], len(got["acts"])), ("Гриша", 5))
        self.assertEqual(kin.flaws(got), [])
        self.assertTrue(own.looks_like(words))
        self.assertFalse(own.looks_like("просто текст" * 100))
        self.assertEqual(own.read(tell.pack(got)), got)               # чистое описание читается обратно тем же

    def test_nothing_to_draw_has_words(self):
        """Отказ — только когда рисовать нечего: понятные слова, а не падение."""
        def cut(change):
            one = sample()
            change(one)
            return json.dumps(one)
        bad = ["", "привет", "{", "{}", "[1,2]", "{привет}", "{" * 5000 + "}" * 5000, "[" * 5000, cut(lambda o: o.update(parts=5)), cut(lambda o: o.update(parts=[{"id": "a", "draw": [{"path": "M<script>"}]}]))]
        for words in bad:
            with self.assertRaises(kin.Bad, msg=words[:60]) as caught:
                own.read(words)
            self.assertRegex(str(caught.exception), "[а-яё]")

    def test_small_slips_are_mended(self):
        """Обычные ошибки ИИ: персонаж всё равно получается и рисуется."""
        def cut(change):
            one = sample()
            change(one)
            return json.dumps(one, ensure_ascii=False)
        whole = json.dumps(sample(), ensure_ascii=False)
        slips = [cut(lambda o: o.pop("name")), cut(lambda o: o["acts"].pop()), cut(lambda o: o["acts"].extend(o["acts"][:2])), cut(lambda o: o.pop("acts")),
                 cut(lambda o: o.update(colors={"a": "red"})), cut(lambda o: o.pop("colors")),
                 cut(lambda o: o["parts"][0]["draw"][0].update(path="M1")), cut(lambda o: o["parts"][0]["draw"][0].update(path="5 5")), cut(lambda o: o["parts"][0]["draw"][0].update(path="M0 0z5 5")),
                 cut(lambda o: o["parts"][1].update(**{"in": "wing"})), cut(lambda o: o["parts"][1].update(**{"in": o["parts"][-1]["id"]})), cut(lambda o: o["parts"][1].update(id="tail")),
                 cut(lambda o: o["acts"][0]["parts"].update(wing={"turn": [[0, 1]]})), cut(lambda o: o["acts"][1].update(parts={}, props=[])),
                 cut(lambda o: o.update(eyes={"x": "left"})), cut(lambda o: o["parts"][1]["draw"][0].update(oval=[0, None, 3, 4])),
                 cut(lambda o: o["parts"][1]["draw"][0].pop("fill")), cut(lambda o: o["parts"][1]["draw"][0].update(fill="skinny")),
                 cut(lambda o: o.update(parts={q["id"]: q for q in o["parts"]})), json.dumps({"character": sample()}),
                 "Вот твой персонаж { готово }:\n```json\n" + whole + "\n```\n```json\n{\"tip\": 1}\n```",
                 whole.replace('"', "“", 1), whole.replace('", "', '" "', 3), whole.replace("}, {", "} {"), whole.replace('"gait"', "// походка\n\"gait\""),
                 whole.replace('[0, -', '[.0, -'), whole.replace('"parts"', "parts", 1)]
        for words in slips:
            got = own.read(words)
            self.assertEqual(len(got["acts"]), 5, words[:80])
            draw(kin.hero("own-x", got), "own4")
            self.assertEqual(own.read(tell.pack(got))["parts"], got["parts"])      # сохранённый читается так же

    def test_role_instead_of_id(self):
        """Как у ChatGPT: голова названа «face» с ролью head, а занятия двигают «head»."""
        one = sample()
        one["parts"][1].update(id="face", role="head")
        for act in one["acts"]:
            act["parts"]["head"] = {"turn": [[0, 0], [.5, 8], [1, 0]]}
        one["eyes"]["in"] = "Head"
        got = own.read(json.dumps(one))
        self.assertEqual(got["eyes"]["in"], "face")
        self.assertTrue(all("face" in a["parts"] for a in got["acts"]))
        self.assertEqual(kin.flaws(got), [])

    def test_cut_answer_is_told(self):
        got = own.read(json.dumps(sample(), ensure_ascii=False)[:-300])
        self.assertIn("обрезанным", " ".join(kin.flaws(got)))
        self.assertNotIn("_gaps", tell.pack(got))

    def test_wild_numbers(self):
        """Огромные числа зажимаются и рисуются без ошибки."""
        one = sample()
        one["parts"][1]["draw"][0]["oval"] = [10 ** 400, -1e300, 1e9, 5]
        one["acts"][0]["loop"] = 10 ** 60
        one["acts"][0]["parts"]["hero"] = {"turn": [[-5, 1e30], [9, -1e30]], "grow": [[0, 0], [1, -1e9]]}
        got = own.read(json.dumps(one))
        for st in ("sit", "own0", "sleep"):
            draw(kin.hero("own-x", got), st)
        self.assertEqual(own.read(json.dumps(sample()).replace('"loop": 1.6', '"loop": NaN'))["acts"][0]["loop"], 2.0)

    def test_flaws(self):
        one = own.read(json.dumps(sample()))
        for part in one["parts"]:
            for f in part["draw"]:
                if "oval" in f:
                    f["oval"] = [v * 4 for v in f["oval"]]
        self.assertTrue(kin.flaws(one))

    def test_random_damage(self):
        """Тысяча случайных порч: либо Bad, либо рисуется."""
        import random
        rnd, base = random.Random(4), json.dumps(sample(), ensure_ascii=False)
        good = 0
        for n in range(1000):
            words = list(base)
            for _ in range(rnd.randrange(1, 5)):
                at = rnd.randrange(len(words))
                words[at] = rnd.choice(('', '9', '-', '"', '[', '}', ',', 'M', 'null', ' '))
            try:
                got = own.read("".join(words))
            except kin.Bad:
                continue
            good += 1
            if n % 6 == 0:
                draw(kin.hero("own-x", got), f"own{n % 5}")
        self.assertGreater(good, 50)


class Drawing(unittest.TestCase):
    def test_all_states(self):
        hero = kin.hero("own-x", own.read(json.dumps(sample())))
        for look, _ in looks.LOOKS:
            for st in ("idle", "walk", "air", "push", "sleep", "dance", "ball", "held", "squish", "crouch", "own0", "own1", "own4"):
                image = draw(hero, st, look, par=.8 if st == "air" else 0.0)
                self.assertTrue(any(image.pixelColor(x, y).alpha() for x in range(120, 240, 6) for y in range(210, 306, 6)), (look, st))

    def test_birth(self):
        hero = kin.hero("own-x", own.read(json.dumps(sample())))
        full = sum(draw(hero, born=1.0).pixelColor(x, y).alpha() > 0 for x in range(100, 260, 4) for y in range(180, 310, 4))
        start = sum(draw(hero, born=0.0).pixelColor(x, y).alpha() > 0 for x in range(100, 260, 4) for y in range(180, 310, 4))
        self.assertGreater(full, 100)
        self.assertEqual(start, 0)
        for n in range(20):
            draw(hero, born=n / 20)

    def test_loops_close(self):
        """У пяти новых ни одно движение не прыгает на стыке круга."""
        for key, data in five.ALL:
            for act in kin.check(data)["acts"]:
                moves = [(name, m) for name, m in act["parts"].items()] + [("предмет", q["move"]) for q in act["props"] if q["move"]]
                for name, m in moves:
                    for channel in kin.CHANNELS:
                        rows = m.get(channel)
                        if not rows or channel == "front" or act["name"] == "Гребёт" and channel == "x":      # волна сдвигается ровно на свой период
                            continue
                        jump = abs(kin.value(rows, 0, True) - kin.value(rows, 1, True))
                        if channel == "turn":
                            jump = min(jump % 360, 360 - jump % 360)
                        hidden = m.get("show") and min(kin.value(m["show"], 0, True), kin.value(m["show"], 1, True)) < .05
                        self.assertTrue(jump < .01 or hidden, (key, act["name"], name, channel, jump))


class Keeping(unittest.TestCase):
    def tearDown(self):
        for one in list(own.mine()):
            own.drop(one.key)

    def test_store(self):
        data = own.read(json.dumps(sample()))
        key = own.put(data)
        self.assertEqual(body.HEROES[roam.index(key)].name, "Гриша")
        kin.top(data)                                                # служебное поле на диск не попадает
        own.save()
        self.assertNotIn("_top", own.path().read_text(encoding="utf-8"))
        own.load()
        self.assertEqual([h.key for h in own.mine()], [key])
        own.put({**data, "name": "Боря"}, key)
        self.assertEqual([h.name for h in own.mine()], ["Боря"])
        rows = json.loads(own.path().read_text(encoding="utf-8"))
        own.path().write_text(json.dumps([{"key": "own-bad", "data": {"name": 1}}, 7, None, *rows]), encoding="utf-8")
        own.load()
        self.assertEqual([h.name for h in own.mine()], ["Боря"])      # битый сосед не мешает
        own.path().write_text("{обрыв", encoding="utf-8")
        own.load()
        self.assertEqual(own.mine(), [])
        self.assertEqual(len(body.HEROES), body.READY)

    def test_example_act_is_real(self):
        """Пример занятия из задания сам читается программой и чист."""
        one = {**copy.deepcopy(tell.FIGURE), "acts": [copy.deepcopy(tell.ACT) for _ in range(5)]}
        self.assertEqual(kin.flaws(own.read(json.dumps(one))), [])

    def test_prompt(self):
        words = tell.rules("сова, которая не выспалась")
        self.assertIn("сова, которая не выспалась", words)
        self.assertTrue(tell.ours(words) and tell.ours(tell.mend("{}", "висит")) and tell.ours(tell.tweak(own.read(json.dumps(sample())), "шляпу")))


class Workshop(unittest.TestCase):
    def wait(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(.004)

    def shot(self, name):
        if os.environ.get("SHOT"):
            self.page.grab().save(os.environ["SHOT"] + name + ".png")

    def test_free_art_keeps_the_drawing(self):
        """«Полная свобода ИИ»: задание без стиля LOVI, а стиль, лицо и сложение на такого не действуют."""
        free = tell.rules("моя кружка", True)
        self.assertNotIn("READY FIGURE", free)
        self.assertNotIn("CUTENESS", free)
        self.assertIn('"free": true', free)
        self.assertIn("READY FIGURE", tell.rules("кот"))
        data = own.read(json.dumps(dict(sample(), free=True), ensure_ascii=False))
        self.assertTrue(data["free"])
        builds.use("athlete")
        self.addCleanup(builds.use, "puffy")
        self.assertIs(builds.of(data), data)
        self.assertNotIn("READY FIGURE", tell.tweak(data, "крупнее"))

    def test_whole_way(self):
        from test_widget import Host
        from PySide6.QtWidgets import QWidget
        from lovi.widget.page import WidgetPage
        host, box = Host(), QWidget()
        host.resize(1180, 780)
        box.host = host
        box.setParent(host)
        box.resize(1180, 780)
        self.page = page = WidgetPage(box)
        page.setGeometry(0, 0, 1180, 780)
        host.show()
        page.show()
        page.tabs.select("pet")
        page.turn("pet")
        chats = mock.patch.object(steps.QDesktopServices, "openUrl")   # настоящий браузер в проверке не открываем
        loaded = chats.start()
        self.addCleanup(chats.stop)
        self.wait(.5)
        self.shot("cast")
        room = page.room
        room.create()
        self.wait(.4)
        forge = room.forge
        self.shot("forge0")
        with mock.patch.object(forge.scene, "ground") as under:    # под пустой сценой нет обоев: их края проступали по бокам
            forge.scene.grab()
        under.assert_not_called()
        self.assertFalse(forge.make.isEnabled())
        for words in ("", "сова " * 80, ""):                      # кость внутри рамки при любой высоте поля
            forge.idea.setText(words)
            self.wait(.1)
            self.assertTrue(forge.idea.geometry().adjusted(2, 2, -2, -2).contains(forge.muse.geometry()), (forge.idea.geometry(), forge.muse.geometry()))
        forge.muse.click()                                        # «Придумать»: пишется по буквам, правка руками дописывает сразу
        self.wait(.25)
        half, whole = forge.idea.text(), forge.writing
        self.assertTrue(0 < len(half) < len(whole) and whole.startswith(half))
        QTest.mouseClick(forge.idea.viewport(), Qt.LeftButton)
        self.assertEqual((forge.idea.text(), forge.writing), (whole, None))
        forge.muse.click()
        self.wait(1.4)
        self.assertNotEqual(forge.idea.text(), whole)
        self.assertTrue(forge.make.isEnabled())
        self.shot("forge_muse")
        forge.idea.setText("сова, которая вечно не выспалась")
        forge.weigh()
        QTest.mouseClick(forge, Qt.LeftButton, pos=forge.chat_chips()["Claude"].center().toPoint())
        self.assertEqual((forge.ai, forge.step), ("Claude", 0))    # на первом шаге только выбираем
        forge.copy_task()
        self.assertTrue(tell.ours(QGuiApplication.clipboard().text()))
        self.assertFalse(forge.fresh)
        self.wait(.7)
        self.assertEqual(forge.step, 1)
        self.assertIn("claude.ai", loaded.call_args[0][0].toString())   # чат открыт в браузере, рядом спутник
        self.assertTrue(forge.scene.isVisible() and forge.chat_chips() == {})
        self.shot("forge_where")
        QGuiApplication.clipboard().setText("{ это не персонаж }" * 5)
        forge.paste_code()
        self.wait(.6)
        self.assertTrue(forge.bad and not forge.fix.isHidden() and forge.go.isHidden())
        self.shot("forge_bad")
        QGuiApplication.clipboard().setText(json.dumps(sample(), ensure_ascii=False))
        forge.sniff()
        self.assertTrue(forge.fresh)                               # ответ скопирован: подхватится сам
        self.wait(1.2)
        self.assertEqual(forge.step, 2)
        for n in range(6):
            self.wait(.45)
            self.shot(f"birth{n}")
        self.wait(.6)
        self.assertTrue(forge.data and forge.scene.birth is None and not forge.go.isHidden())
        forge.copy_shot()                                          # снимок для ИИ: позы и все занятия по три кадра
        sheet = QGuiApplication.clipboard().image()
        self.assertTrue(sheet.width() == 1500 and sheet.height() > 1000 and forge.waiting and all(mirror.room(line) for line in tell.LOOK))
        forge.waiting = False
        forge.pose = "own0"
        self.wait(.3)
        self.shot("forge1")
        page.resize(960, 660)
        self.wait(.3)
        self.shot("forge_small")
        page.resize(1180, 780)
        forge.finish()
        self.wait(.5)
        self.assertEqual(len(own.mine()), 1)
        key = own.mine()[0].key
        self.assertEqual((page.desk.state["pet"]["who"], page.desk.state["pet"]["on"]), (key, True))
        self.shot("cast_own")
        room.change(key)
        self.wait(.3)
        self.assertEqual(forge.edits, key)
        forge.wish.setText("шляпу побольше")
        forge.asked = "Claude"
        loaded.reset_mock()
        forge.copy_wish()                                          # правку несём сразу в тот же чат
        self.assertIn("claude", loaded.call_args[0][0].toString())
        self.assertIn("шляпу побольше", QGuiApplication.clipboard().text())
        self.shot("forge_wish")
        again = sample()
        again["note"] = "Теперь в большой шляпе"
        QGuiApplication.clipboard().setText(json.dumps(again, ensure_ascii=False))
        self.wait(1.4)
        self.assertEqual((forge.data["note"], forge.edits), ("Теперь в большой шляпе", key))
        forge.finish()
        self.assertEqual([h.key for h in own.mine()], [key])
        self.wait(.3)
        room.gone(key)
        self.wait(.2)
        self.assertEqual((own.mine(), page.desk.state["pet"]["who"]), ([], "ball"))
        page.desk.pet_set(on=False)
        self.wait(.3)
        page.close()
        page.desk.shutdown()


if __name__ == "__main__":
    unittest.main()
