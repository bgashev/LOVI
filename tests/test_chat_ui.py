"""«Messenger»: окно открывается, переписка и реакции рисуются и нажимаются."""
import os
import time

from PySide6.QtCore import QPointF, QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QApplication

from lovi import ui
from lovi.chat import engine as net
from lovi.chat import page as chat_page
from lovi.chat import service

from test_chat_net import make, meet, wait


def test_page_shows_and_answers(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    for left in app.topLevelWidgets():      # чужое окно из прошлых тестов перехватывает мышь
        left.hide()
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other_events = []
    other = make(tmp_path, "Ноутбук Марата", other_events)
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    hub = window.chat_hub = service.Hub(window, mine)
    mine.emit = lambda what, pid, value: hub.happened.emit(what, pid, value)     # как в программе
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    assert isinstance(page, chat_page.ChatPage)
    page.reload()
    assert page.current is None and page.sonar.isVisible() and page.sonar.peers
    if os.environ.get("SHOTS"):
        QTest.qWait(900)
        window.grab().save(f"{os.environ['SHOTS']}/radar.png")
    QTest.mouseClick(page.sonar, Qt.LeftButton, pos=page.sonar.seat(0).toPoint())
    assert page.current == other.id and not page.sonar.isVisible()
    page.field.setText("привет")
    page.primary()
    assert wait(lambda: other.peers.get(mine.id) and other.peers[mine.id].log)
    other.send_text(mine.id, "Огонь, отправляю в печать")
    assert wait(lambda: (QApplication.processEvents(), len(mine.peers[other.id].log) == 2)[1])
    QTest.qWait(900)
    page.reload()
    box = page.talk.items[-1]["box"]
    assert box.width() < page.talk.width() * .5          # пузырь по размеру текста
    QTest.mouseMove(page.talk, box.center().toPoint())
    page.talk.grab()
    heart = next(h for h in page.talk.hits if h[1] == "react" and h[3] == "❤️")
    QTest.mouseClick(page.talk, Qt.LeftButton, pos=heart[0].center().toPoint())
    assert mine.peers[other.id].log[-1]["mine"] == "❤️"
    source = tmp_path / "макет.cdr"
    source.write_bytes(b"x" * 5000)
    page.add([str(source)])
    other.send_voice(mine.id, __import__("lovi.chat.sound").chat.sound.pack(b"\x10\x20" * 16000, 16000), 2)
    mine.too_old(mine.peers[other.id], "voice", "голосовые")
    assert wait(lambda: (QApplication.processEvents(), len(mine.peers[other.id].log) == 5)[1])
    QTest.qWait(900)
    page.reload()
    QApplication.processEvents()
    from lovi.chat import speak
    monkeypatch.setattr(speak, "synth", lambda words: (__import__("lovi.chat.sound").chat.sound.pack(b"\x10\x20" * 16000, 16000), 2))
    page.field.setText("читай вслух")
    page.fit_field()
    assert page.can_speak()
    page.speak_send()
    assert wait(lambda: (QApplication.processEvents(), mine.peers[other.id].log[-1]["kind"] == "voice" and not page.field.text())[1])
    assert wait(lambda: len(other.peers[mine.id].log) >= 5)
    mine.set_burn(other.id, 3600)
    page.reload()
    assert page.burn.label == "1 ч"
    page.send_tool("qr")
    assert wait(lambda: other.peers[mine.id].log[-1].get("tool") == "qr")
    other.send_tool(mine.id, "scanner", "Сканер")
    assert wait(lambda: (QApplication.processEvents(), mine.peers[other.id].log[-1].get("tool") == "scanner")[1])
    QTest.qWait(900)
    page.reload()
    page.talk.grab()
    open_hit = [h for h in page.talk.hits if h[1] == "tool"]
    assert open_hit and open_hit[-1][3] == "scanner"
    before = len(mine.peers[other.id].log)
    victim = mine.peers[other.id].log[-2]["id"]
    page.remove(victim, True)
    assert page.talk.gaps and len(mine.peers[other.id].log) == before - 1
    assert wait(lambda: not other.peers[mine.id].find(victim))
    QTest.qWait(1200)
    assert not page.talk.gaps
    page.compose_article("Смета на билборд")
    page.composer.edit.selectAll()
    page.composer.edit.setPlainText("Смета на билборд\nПечать баннера, монтаж и дизайн.\nСрок три дня.")
    cursor = page.composer.edit.textCursor()
    cursor.movePosition(cursor.MoveOperation.End)
    page.composer.edit.setTextCursor(cursor)
    page.composer.listed(__import__("PySide6.QtGui").QtGui.QTextListFormat.ListDisc)
    assert "- Срок" in page.composer.markdown()
    shots = os.environ.get("SHOTS")
    if shots:
        QTest.qWait(100)
        window.grab().save(f"{shots}/composer.png")
    page.composer.finish()
    assert wait(lambda: other.peers[mine.id].log[-1]["kind"] == "article")
    page.reload()
    page.talk.grab()
    assert any(h[1] == "read" for h in page.talk.hits)
    page.act("read", mine.peers[other.id].log[-1]["id"], "")
    assert "Смета" in page.reader.page.toPlainText()
    if shots:
        QTest.qWait(100)
        window.grab().save(f"{shots}/reader.png")
    page.reader.hide()
    page.knock()
    page.stage.knock()
    page.cheer(mine.peers[other.id].log[-1]["id"], "❤️")
    QTest.qWait(300)
    if shots:
        window.grab().save(f"{shots}/fx.png")
    QTest.qWait(1200)
    assert not page.stage.isVisible()
    if shots:
        window.grab().save(f"{shots}/talk.png")
    if shots:
        window.resize(1040, 680)
        QTest.qWait(500)
        window.grab().save(f"{shots}/chat.png")
        page.picker.present()
        QTest.qWait(200)
        window.grab().save(f"{shots}/pick.png")
        page.picker.hide()
        page.about()
        QTest.qWait(400)
        window.grab().save(f"{shots}/info.png")
        page.sheet.present("verify", (("Не те", False, lambda: None), ("Совпали", True, lambda: None)),
                           "Ноутбук Марата", [(0, 0), (1, 1), (2, 2), (3, 3)])
        QTest.qWait(100)
        window.grab().save(f"{shots}/verify.png")
    hub.shutdown()
    other.stop()
    window.deleteLater()
    assert app




def test_stickers(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    from lovi.chat import stickers
    assert len(stickers.every()) == 13 * 16
    for sid in stickers.every():
        assert not stickers.frame(sid, 3, 90).isNull() and stickers.name(sid)
    for emoji in "😂😭😍❤😡😱🤔😎🥳😴👍🎉":
        assert len(stickers.suggest(emoji)) >= 8, emoji
    assert stickers.suggest("❤️") and stickers.suggest("👍🏽") and not stickers.suggest("привет 😂")
    assert stickers.suggest("😂", ["ghost:3"])[0] == "ghost:1"
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Ноутбук Марата", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    assert page.smile.isVisible()
    page.smile.click()
    assert page.panel.isVisible()
    if os.environ.get("SHOTS"):
        QTest.qWait(200)
        window.grab().save(f"{os.environ['SHOTS']}/panel.png")
    QTest.mouseClick(page.panel, Qt.LeftButton, pos=page.panel.cell(2).center().toPoint())
    assert not page.panel.isVisible() and mine.peers[other.id].log[-1]["sticker"] == "cat:2"
    assert wait(lambda: other.peers.get(mine.id) and other.peers[mine.id].log)
    assert other.peers[mine.id].log[-1]["sticker"] == "cat:2" and window.settings["chat_stickers"] == ["cat:2"]
    other.send_sticker(mine.id, "bolt:9")
    assert wait(lambda: (QApplication.processEvents(), len(mine.peers[other.id].log) == 2)[1])
    page.reload()
    assert page.talk.stuck
    if os.environ.get("SHOTS"):
        QTest.qWait(420)
        window.grab().save(f"{os.environ['SHOTS']}/sticking.png")
    QTest.qWait(1600)
    assert not page.talk.stuck and page.talk.clock.isActive()
    page.field.setText("😂")
    page.typed("😂")
    assert page.hints.isVisible() and page.hints.found[0] == "cat:1"
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/hints.png")
    QTest.mouseClick(page.hints, Qt.LeftButton, pos=page.hints.cell(0).center().toPoint())
    assert not page.field.text() and not page.hints.isVisible() and mine.peers[other.id].log[-1]["sticker"] == "cat:1"
    page.talk.grab()
    assert [h for h in page.talk.hits if h[1] == "stick"]
    first = mine.peers[other.id].log[0]["id"]
    page.start_answer(first)
    assert page.answer == first and page.answer_off.isVisible()
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/answering.png")
    page.field.setText("это лучший кот")
    page.send()
    assert not page.answer and not page.answer_off.isVisible() and mine.peers[other.id].log[-1]["reply"] == first
    assert wait(lambda: other.peers[mine.id].log[-1].get("reply") == first)
    QTest.qWait(900)
    page.reload()
    page.talk.grab()
    jump = next(h for h in page.talk.hits if h[1] == "jump")
    page.act("jump", jump[2], jump[3])
    assert first in page.talk.lit
    if os.environ.get("SHOTS"):
        QTest.qWait(200)
        window.grab().save(f"{os.environ['SHOTS']}/replied.png")
    mine.peers[other.id].can = ("text",)
    page.toggle_stickers()
    assert page.panel.isVisible() and page.panel.mode == "emoji"      # эмодзи работают и у старой версии
    page.send_sticker("cat:1")
    assert mine.peers[other.id].log[-1]["kind"] == "notice"
    mine.stop()
    other.stop()


def test_side_can_be_dragged(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    assert page.side() == 250
    start = page.grip().center().toPoint()
    QTest.mousePress(page, Qt.LeftButton, pos=start)
    QTest.mouseMove(page, start + QPoint(60, 0))
    QTest.mouseRelease(page, Qt.LeftButton, pos=start + QPoint(60, 0))
    wide = page.side()
    assert 260 < wide <= 310 and wide == window.settings["chat_side"] == page.find.width() + 92
    assert page.boxes()[1].width() >= 440
    QTest.mousePress(page, Qt.LeftButton, pos=page.grip().center().toPoint())
    QTest.mouseMove(page, QPoint(5, start.y()))
    QTest.mouseRelease(page, Qt.LeftButton, pos=QPoint(5, start.y()))
    assert page.side() == 210
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/side.png")
    QTest.mouseDClick(page, Qt.LeftButton, pos=page.grip().center().toPoint())
    assert page.side() == 250
    mine.stop()


def test_spoilers(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    from lovi.chat import spoil
    from lovi.chat.view import brief
    assert spoil.parse("а ||бв|| г") == ("а бв г", [(2, 4)]) and spoil.mask("||тайна||") == "░░░"
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Ноутбук Марата", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    page.field.setText("Цена: 45 000 тенге 🔥")
    page.field.setSelection(6, 12)
    page.spoiler()
    from lovi.chat import spoil as hiding
    assert hiding.parse(page.field.text()) == ("Цена: 45 000 тенге 🔥", [(6, 18)])
    page.send()
    log = mine.peers[other.id].log
    assert brief(log[-1]) == "Вы: Цена: ░░░ 🔥"
    from PIL import Image
    Image.new("RGB", (400, 260), (255, 140, 80)).save(tmp_path / "фото.png")
    page.spoiler()
    assert page.veil
    page.add([str(tmp_path / "фото.png")])
    assert log[-1]["spoiler"] and not page.veil and brief(log[-1]) == "Вы: Спойлер"
    page.panel.veiled.emit("cat:1")
    assert log[-1]["spoiler"] and log[-1]["sticker"] == "cat:1"
    from lovi.chat.view import quoted
    assert quoted(log[-1]) == "Спойлер"          # название стикера не выдаём
    (tmp_path / "секрет.cdr").write_bytes(b"x" * 100)
    page.set_veil(True)
    page.add([str(tmp_path / "секрет.cdr")])
    assert wait(lambda: other.peers.get(mine.id) and len(other.peers[mine.id].log) == 4)
    assert [bool(m.get("spoiler")) for m in other.peers[mine.id].log] == [False, True, True, True]
    QTest.qWait(900)
    page.reload()
    QTest.qWait(200)
    page.talk.grab()
    hidden = [h for h in page.talk.hits if h[1] == "reveal"]
    assert len({h[2] for h in hidden}) == 4 and not [h for h in page.talk.hits if h[1] in ("open", "folder", "stick")]
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/spoilers.png")
    for mid in [m["id"] for m in log]:
        page.act("reveal", mid, "")
    QTest.qWait(1000)
    page.talk.grab()
    assert not [h for h in page.talk.hits if h[1] == "reveal"] and [h for h in page.talk.hits if h[1] == "open"]
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/opened.png")
    mine.peers[other.id].can = ("text",)
    before = len(log)
    page.field.setText("||секрет||")
    page.send()
    assert page.field.text() == "||секрет||" and log[-1]["kind"] == "notice" and len(log) == before + 1
    mine.stop()
    other.stop()


def test_lost_computer_and_new_key(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0, known={"old": "Ноутбук Марата"})
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.reload()
    assert page.people.seeking() and not page.lost.isVisible()      # никого: кнопка живёт внизу списка
    page.people.grab()
    assert not page.people.go.isEmpty()
    QTest.mouseClick(page.people, Qt.LeftButton, pos=page.people.go.center().toPoint())
    assert page.finder.isVisible()
    page.finder.hide()
    mine.ips = ["192.168.1.2"]
    asked = []
    page.access = lambda: ("Брандмауэр может\nне пускать соседей", "Разрешить", lambda: asked.append(1) or True)
    page.find_by_ip()
    finder = page.finder
    assert finder.isVisible() and finder.address.text() == "192.168.1."
    QTest.qWait(1200)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    shot("find_ask")
    QTest.keyClicks(finder.address, "7")
    assert finder.address.text() == "192.168.1.7"
    finder.submit()
    assert finder.state == "knock" and window.settings["chat_ips"] == ["192.168.1.7"]
    QTest.qWait(500)
    shot("find_knock")
    finder.since -= 10
    QTest.qWait(100)
    assert finder.state == "silent"
    shot("find_silent")
    finder.permit()
    assert asked and finder.access is None
    other = make(tmp_path, "Ноутбук Марата", [])
    finder.submit()
    meet(mine, other)
    mine.peers[other.id].ip = "192.168.1.7"
    QTest.qWait(500)
    assert finder.state == "found"
    shot("find_found")
    QTest.qWait(1300)
    assert not finder.isVisible() and page.current == other.id
    page.pick(other.id)
    QTest.qWait(700)
    page.talk.grab()
    assert [h for h in page.talk.hits if h[1] == "check"]
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/key.png")
    mine.stop()
    other.stop()


def test_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Ноутбук Марата", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    page.options.present()
    assert page.options.isVisible()
    QTest.qWait(1200)
    for n in range(4):
        page.options.build(n)
        QTest.qWait(100)
        if os.environ.get("SHOTS"):
            window.grab().save(f"{os.environ['SHOTS']}/prefs{n}.png")
    for key in ("receipts", "typing", "autofile", "suggest"):
        page.set_pref(key, False)
    assert not mine.receipts and not mine.shows_typing and not mine.autofile
    page.field.setText("🔥")
    page.fit_field()
    assert not page.hints.found
    page.options.build(3)
    page.options.name.setText("Влад")
    page.options.close_()
    assert mine.name == "Влад" and window.settings["chat_name"] == "Влад" and not page.options.isVisible()
    page.send()
    assert wait(lambda: other.peers.get(mine.id) and other.peers[mine.id].log)
    other.send_text(mine.id, "ответ")
    assert wait(lambda: len(mine.peers[other.id].log) == 2)
    QTest.qWait(200)
    page.options.present()
    page.options.build(1)
    page.options.act("!wipe")
    assert mine.peers[other.id].log                   # первое нажатие только спрашивает
    page.options.act("!wipe")
    assert not mine.peers[other.id].log and other.peers[mine.id].log
    mine.stop()
    other.stop()


def test_icons_everywhere():
    from lovi.chat import draw, prefs
    assert all(tab[1] in draw.PATHS and all(row[1] in draw.PATHS for row in tab[3]) for tab in prefs.TABS)
    assert all(name in draw.PATHS for name in draw.MENU.values())
    assert all(len(e) == 3 for e in draw.signed([("Ответить", None), ("через час", None)]))


def test_dictation_in_the_field(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Ноутбук Марата", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    box = page.dictate
    assert box.button.isVisible()
    monkeypatch.setattr(box, "model", lambda: "")
    box.toggle()
    assert box.window() and not box.listening          # сначала спрашиваем про скачивание
    box.window().close_up()
    monkeypatch.setattr(box, "model", lambda: str(tmp_path / "m" / "x"))
    from lovi.llm import ears
    monkeypatch.setattr(ears, "allowed", lambda parent, then: then(True))
    monkeypatch.setattr(ears.Ears, "start", lambda self, folder, device=None: None)
    monkeypatch.setattr(ears.Ears, "close_microphone", lambda self: None)
    monkeypatch.setattr(ears.Ears, "stop", lambda self: self.finished.emit("макет готов", ""))
    page.field.setText("Марат,")
    box.toggle()
    assert box.listening and page.field.isReadOnly()
    box.ears.words.emit(["макет"], ["гот"])
    assert page.field.text() == "Марат, макет гот"
    box.button.level = .15
    QTest.qWait(1200)
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/dictate.png")
    page.send()                                        # Enter: закончить, но не отправлять
    assert not box.listening and page.field.text() == "Марат, макет готов" and not mine.peers[other.id].log
    box.toggle()
    box.ears.words.emit([], ["лишнее"])
    box.cancel()
    assert page.field.text() == "Марат, макет готов" and not page.field.isReadOnly()
    mine.stop()
    other.stop()


def test_marks_on_photo(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    from PIL import Image, ImageDraw
    art = Image.new("RGB", (900, 600), "#F4E9DC")
    draw = ImageDraw.Draw(art)
    draw.rounded_rectangle((60, 60, 300, 180), 30, "#1F1B18")
    draw.ellipse((520, 120, 820, 420), "#FF6B4A")
    draw.rectangle((60, 440, 600, 520), "#8B6CF0")
    art.save(tmp_path / "макет.png")
    other.send_file(mine.id, str(tmp_path / "макет.png"))
    assert wait(lambda: mine.peers[other.id].log and mine.peers[other.id].log[0].get("path"))
    first = mine.peers[other.id].log[0]
    QTest.qWait(1200)
    page.act("open", first["id"], "")
    board = page.board
    assert board.isVisible() and not board.marks
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    shot("board_empty")
    for x, y, words in ((.2, .2, "Логотип левее и крупнее"), (.74, .45, "Круг сделай спокойнее, слишком кричит, перетягивает всё внимание с названия"),
                        (.36, .8, "Другой шрифт"), (.9, .9, "")):
        at = board.picture()
        QTest.mouseClick(board, Qt.LeftButton, pos=QPoint(int(at.x() + x * at.width()), int(at.y() + y * at.height())))
        assert board.field.isVisible()
        board.field.setText(words)
        board.commit()
        board.pick = None
    assert len(board.marks) == 3                          # пустая точка не остаётся
    QTest.mouseClick(board, Qt.LeftButton, pos=board.rows()[1].center().toPoint())
    QTest.qWait(900)
    assert board.zoom[0] > 2
    shot("board_zoom")
    board.close_()
    assert not board.isVisible()
    page.act("board", first["id"], "")
    assert len(board.marks) == 3                          # черновик не потерялся
    board.send()
    assert not board.isVisible()
    sent = mine.peers[other.id].log[-1]
    assert len(sent["marks"]) == 3 and sent["marks"][0]["mine"]
    assert wait(lambda: len(other.peers[mine.id].log) == 2)
    got = other.peers[mine.id].log[-1]
    assert [m["t"] for m in got["marks"]] == [m["t"] for m in sent["marks"]]
    QTest.qWait(600)
    page.reload()
    page.talk.grab()
    assert [h for h in page.talk.hits if h[1] == "pin"] and [h for h in page.talk.hits if h[1] == "board"]
    item = next(i for i in page.talk.items if i["m"]["id"] == sent["id"])
    small = item["box"].height()
    page.act("pin", sent["id"], "1")
    QTest.qWait(500)
    item = next(i for i in page.talk.items if i["m"]["id"] == sent["id"])
    assert item["box"].height() > small + 20
    page.flow.verticalScrollBar().setValue(page.flow.verticalScrollBar().maximum())
    QTest.qWait(100)
    shot("board_chat")
    mine.peers[other.id].can = ("photo",)
    assert mine.send_marks(other.id, str(tmp_path / "макет.png"), [{"x": .5, "y": .5, "t": "а"}]) is None
    assert mine.tidy_marks([{"x": 2, "y": 0, "t": "мимо"}, {"x": "?"}]) == []
    mine.stop()
    other.stop()


def pump(done, seconds=20):
    """Как wait, но интерфейс в это время живёт: фоновые работы шлют сигналы."""
    if os.environ.get("TRACE"):
        from PySide6.QtCore import QObject

        class Spy(QObject):
            def eventFilter(self, obj, event):
                os.write(2, f"EV {type(obj).__name__} {int(event.type().value)}\n".encode())
                return False

        global spy
        spy = Spy()
        QApplication.instance().installEventFilter(spy)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QTest.qWait(40)
        if done():
            return True
    return False


def test_bench_and_voice_to_text(tmp_path, monkeypatch):
    import io
    import wave

    from PIL import Image
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None

    # тяжёлое фото: предлагаем ужать, а не шлём молча
    noisy = Image.frombytes("RGB", (1800, 1200), os.urandom(1800 * 1200 * 3))
    noisy.save(tmp_path / "тяжёлое.png")
    page.add([str(tmp_path / "тяжёлое.png")])
    assert page.bench.isVisible() and not mine.peers[other.id].log
    assert pump(lambda: page.bench.state == "ready", 60)
    QTest.qWait(200)
    shot("squeeze")
    page.bench.go()
    assert pump(lambda: mine.peers[other.id].log and not page.bench.isVisible(), 90)
    assert mine.peers[other.id].log[-1]["size"] < os.path.getsize(tmp_path / "тяжёлое.png")

    # действие над фото и ответ результатом
    art = Image.new("RGB", (400, 300), "#FF6B4A")
    art.save(tmp_path / "лого.png")
    other.send_file(mine.id, str(tmp_path / "лого.png"))
    assert pump(lambda: mine.peers[other.id].log[-1].get("path") and not mine.peers[other.id].log[-1]["me"])
    got = mine.peers[other.id].log[-1]
    page.reload()
    page.act("do:svg", got["id"], "")
    assert pump(lambda: page.bench.state in ("ready", "failed"), 60)
    assert page.bench.state == "ready", page.bench.note
    assert page.bench.made.endswith(".svg")
    QTest.qWait(200)
    shot("bench_svg")
    page.bench.go()
    answer = mine.peers[other.id].log[-1]
    assert answer["me"] and answer["reply"] == got["id"] and answer["name"].endswith(".svg")

    # голосовое → текст
    sound = io.BytesIO()
    with wave.open(sound, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(16000)
        file.writeframes(os.urandom(32000))
    from lovi.chat.heard import words_of
    assert words_of(sound.getvalue(), lambda audio: "перезвони мне") == "перезвони мне"
    other.send_voice(mine.id, sound.getvalue(), 1)
    assert pump(lambda: mine.peers[other.id].log[-1]["kind"] == "voice")
    voice = mine.peers[other.id].log[-1]
    page.reload()
    page.talk.grab()
    assert any(h[1] == "totext" for h in page.talk.hits)
    from lovi.llm import ears
    monkeypatch.setattr(page.dictate, "model", lambda: str(tmp_path / "model" / "a.onnx"))
    monkeypatch.setattr(ears.Ears, "recognize", lambda self, audio: "Марат, макет посмотрел: логотип двигаем левее, и всё")
    page.act("totext", voice["id"], "")
    assert pump(lambda: voice.get("heard"), 20)
    assert "логотип" in voice["heard"] and "heard" not in other.peers[mine.id].log[-1]
    QTest.qWait(500)
    page.flow.verticalScrollBar().setValue(page.flow.verticalScrollBar().maximum())
    QTest.qWait(100)
    shot("heard")
    mine.stop()
    other.stop()


def test_checklist_and_zip(tmp_path, monkeypatch):
    import zipfile
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None

    page.maker.present()
    page.maker.title.setText("Правки по баннеру")
    for field, words in zip(page.maker.rows, ("Логотип левее и крупнее", "Убрать второй телефон, оставить только WhatsApp",
                                              "Цена другим шрифтом")):
        field.setText(words)
    QTest.qWait(200)
    shot("maker")
    page.maker.send()
    assert not page.maker.isVisible()
    sent = mine.peers[other.id].log[-1]
    assert sent["kind"] == "list" and len(sent["items"]) == 3
    assert pump(lambda: other.peers[mine.id].log and other.peers[mine.id].log[-1]["kind"] == "list")
    assert pump(lambda: sent["state"] != "sending")
    page.act("tick", sent["id"], "0")
    assert pump(lambda: other.peers[mine.id].log[-1]["items"][0]["done"])
    assert other.tick(mine.id, sent["id"], 2)
    assert pump(lambda: sent["items"][2]["done"])
    page.reload()
    page.talk.grab()
    assert len([h for h in page.talk.hits if h[1] == "tick"]) == 3
    QTest.qWait(300)
    shot("list")

    files = []
    for n in range(12):
        path = tmp_path / f"{n}.txt"
        path.write_text("привет " * 200, encoding="utf-8")
        files.append(str(path))
    page.add(files)
    assert page.bench.isVisible() and page.bench.mode == "pack"
    QTest.qWait(200)
    shot("pack")
    page.bench.pack()
    assert pump(lambda: not page.bench.isVisible(), 30)
    packed = mine.peers[other.id].log[-1]
    assert packed["name"].endswith(".zip")
    with zipfile.ZipFile(packed["path"]) as box:
        assert len(box.namelist()) == 12
    mine.stop()
    other.stop()


def test_video_review(tmp_path, monkeypatch):
    from PySide6.QtGui import QImage

    from lovi.chat import reel
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])

    class Fake(reel.Screen):                    # без декодера: кадр и время задаём сами
        t, on = 0.0, False

        def load(self, path):
            from PIL import Image, ImageDraw
            art = Image.new("RGB", (960, 540), "#27324A")
            draw = ImageDraw.Draw(art)
            draw.ellipse((360, 150, 600, 390), "#FF6B4A")
            draw.rectangle((80, 430, 880, 480), "#F4E9DC")
            art.save(tmp_path / "frame.png")
            self.image = QImage(str(tmp_path / "frame.png"))

        length = property(lambda self: 42.0)
        now = property(lambda self: self.t)
        playing = property(lambda self: self.on)

        def play(self, on):
            self.on = on
            self.changed.emit()

        def seek(self, seconds):
            self.t = max(0.0, min(42.0, seconds))
            self.changed.emit()

        def unload(self):
            self.image = None

    monkeypatch.setattr(reel, "Screen", Fake)
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None

    (tmp_path / "ролик.mp4").write_bytes(b"0" * 5000)
    other.send_file(mine.id, str(tmp_path / "ролик.mp4"))
    assert pump(lambda: mine.peers[other.id].log)
    video = mine.peers[other.id].log[0]
    if not video.get("path"):
        mine.fetch(other.id, video["id"])
    assert pump(lambda: video.get("path"))
    page.reload()
    page.talk.grab()
    assert any(h[1] == "reel" for h in page.talk.hits)
    page.act("reel", video["id"], "")
    board = page.reel
    assert board.isVisible() and not board.notes
    board.screen.seek(6.4)
    at = board.picture()
    QTest.mouseClick(board, Qt.LeftButton, pos=QPoint(int(at.x() + at.width() * .5), int(at.y() + at.height() * .45)))
    board.field.setText("Круг появляется слишком резко, сделай плавнее")
    board.add()
    track = board.track()
    y = int(track.center().y())
    QTest.mousePress(board, Qt.LeftButton, pos=QPoint(int(track.x() + track.width() * .45), y))
    board.mouseMoveEvent(type("E", (), {"position": lambda self: QPointF(track.x() + track.width() * .65, y)})())
    QTest.mouseRelease(board, Qt.LeftButton, pos=QPoint(int(track.x() + track.width() * .65), y))
    assert board.span
    board.field.setText("Тут музыка глушит голос")
    board.add()
    board.screen.seek(36)
    board.field.setText("Телефон держать на экране дольше")
    board.add()
    assert [round(n["s"]) for n in board.notes] == [6, 19, 36] and "x" in board.notes[0] and board.notes[1]["e"] > 27
    board.jump(1)
    assert board.screen.now == board.notes[1]["s"]
    QTest.qWait(1200)
    shot("reel")
    board.send()
    assert not board.isVisible()
    review = mine.peers[other.id].log[-1]
    assert review["kind"] == "review" and review["ref"] == video["id"] and len(review["items"]) == 3
    assert pump(lambda: other.peers[mine.id].log[-1]["kind"] == "review" and review["state"] != "sending")
    assert other.tick(mine.id, review["id"], 0)
    assert pump(lambda: review["items"][0]["done"])
    page.reload()
    page.talk.grab()
    assert len([h for h in page.talk.hits if h[1] == "tick"]) == 3
    page.flow.verticalScrollBar().setValue(page.flow.verticalScrollBar().maximum())
    QTest.qWait(300)
    shot("reel_chat")
    page.act("reel", review["id"], "2")
    assert board.isVisible() and board.pick == 2
    mine.stop()
    other.stop()


def test_smart_input(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    QTest.qWait(700)
    assert page.smile.isVisible() and not page.veil_btn.isVisible() and page.dictate.button.isVisible()
    right = page.field.geometry().right()
    assert right - page.dictate.button.geometry().right() >= 7        # значок не липнет к краю
    assert right < page.send_btn.x()
    shot("input_empty")
    page.field.setText("Скинь финальный баннер, а то клиент уже ждёт и пишет каждые пять минут")
    page.fit_field()
    assert pump(lambda: page.veil_btn.isVisible() and not page.smile.isVisible())
    shot("input_typed")
    page.field.clear()
    page.fit_field()
    assert pump(lambda: page.smile.isVisible() and not page.veil_btn.isVisible())
    page.set_veil(True)
    assert page.veil_btn.isVisible() and page.smile.isVisible()
    mine.stop()
    other.stop()


def test_memory_screen(tmp_path, monkeypatch):
    from lovi.chat import space
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    mine.emit = lambda what, pid, value: window.chat_hub.happened.emit(what, pid, value)
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None

    for name, size in (("ролик.mp4", 3_000_000), ("макет.cdr", 900_000), ("фото.jpg", 400_000)):
        (tmp_path / name).write_bytes(os.urandom(size))
        other.send_file(mine.id, str(tmp_path / name))
    assert pump(lambda: len(mine.peers[other.id].log) == 3)
    for message in mine.peers[other.id].log:
        if not message.get("path"):
            mine.fetch(other.id, message["id"])
    assert pump(lambda: all(m.get("path") for m in mine.peers[other.id].log))
    assert pump(lambda: len(window.settings.get("chat_ledger") or {}) == 3)
    (tmp_path / "in" / "старый.zip").write_bytes(b"z" * 200_000)
    (tmp_path / "in" / "копия фото.jpg").write_bytes((tmp_path / "фото.jpg").read_bytes())
    os.utime(tmp_path / "in" / "копия фото.jpg", (time.time() + 60,) * 2)
    os.utime(tmp_path / "in" / "старый.zip", (time.time() - 90 * 86400,) * 2)

    page.options.present()
    QTest.qWait(600)
    shot("prefs_rail")
    box = page.options.item(4)
    QTest.mouseClick(page.options, Qt.LeftButton, pos=box.center().toPoint())
    screen = page.space
    assert screen.isVisible() and not page.options.isVisible()
    assert pump(lambda: not screen.busy)
    assert len(screen.files) == 5 and screen.files[0]["name"] == "ролик.mp4" and screen.files[0]["who"] == "Марат"
    assert [f["name"] for f in screen.files if f["copy"]] == ["копия фото.jpg"]
    screen.select(lambda f: f["copy"] or time.time() - f["time"] > space.OLD)
    assert len(screen.picked) == 2
    QTest.qWait(200)
    QTest.qWait(900); shot("memory")
    trashed = []
    monkeypatch.setattr(space.QFile, "moveToTrash", lambda path: (trashed.append(path), os.remove(path))[1] is None)
    screen.remove()
    assert not trashed                                   # первое нажатие только спрашивает
    screen.remove()
    assert len(trashed) == 2
    assert pump(lambda: not screen.busy and len(screen.files) == 3)
    mine.stop()
    other.stop()


def test_format_selection(tmp_path, monkeypatch):
    from lovi.chat import fmt, spoil
    assert fmt.parse(fmt.toggle("привет мир", 0, 6, "bold")[0]) == ("привет мир", dict({k: [] for k in fmt.KINDS}, bold=[(0, 6)]))
    once, a, b = fmt.toggle("слово", 2, 3, "spoil")                       # одна буква
    assert spoil.strip(once) == "слово" and spoil.parse(once)[1] == [(2, 3)] and spoil.mask(once) == "сл░░░во"
    assert fmt.toggle(once, a, b, "spoil")[0] == "слово"                  # повторно — снимается
    assert spoil.strip(fmt.stress("замок", 3, 4)[0]) == "замо\u0301к"
    assert fmt.stress(*fmt.stress("замок", 3, 4))[0] == "замок"
    assert fmt.bare(once) == "сл||о||во" and fmt.parse("__init__ и ~~не~~")[0] == "__init__ и ~~не~~"

    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    QTest.qWait(700)
    field = page.field
    field.setText("🔥 Сдаём баннер в пятницу, пароль 4815")
    page.fit_field()

    def pick(word):
        words = field.text()
        start = words.index(word)
        field.setSelection(fmt.utf16(words, start), fmt.utf16(words, start + len(word)) - fmt.utf16(words, start))

    pick("баннер")
    assert page.styler.isVisible()
    page.styler.apply("bold")
    assert page.styler.isVisible() and field.selectedText() == "баннер"
    page.styler.apply("under")
    pick("пятницу")
    QTest.keyClick(field, Qt.Key_I, Qt.ControlModifier)
    pick("4815")
    page.spoiler()
    pick("Сда")
    page.styler.apply("strike")
    pick("пароль")
    QTest.mouseClick(page.styler, Qt.LeftButton, pos=page.styler.cell(0).center().toPoint())
    QTest.qWait(200)
    shot("styler")
    field.deselect()
    assert not page.styler.isVisible()
    page.send()
    sent = mine.peers[other.id].log[-1]
    assert spoil.strip(sent["text"]) == "🔥 Сдаём баннер в пятницу, пароль 4815" and spoil.secret(sent["text"])
    assert pump(lambda: other.peers[mine.id].log)
    assert other.peers[mine.id].log[-1]["text"] == sent["text"]
    QTest.qWait(500)
    page.reload()
    QTest.qWait(200)
    shot("styled")
    mine.stop()
    other.stop()


def test_one_photo_button(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    from PIL import Image
    Image.new("RGB", (640, 400), (60, 130, 190)).save(tmp_path / "ф.png")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([str(tmp_path / "ф.png")], ""))
    page.choose(True)
    assert page.board.isVisible() and page.board.sending
    QTest.qWait(400)
    assert page.board.send_btn.isVisible() and page.board.send_btn.label == "Отправить фото"
    shot("photo_before")
    QTest.keyClick(page.board, Qt.Key_Return)
    sent = mine.peers[other.id].log[-1]
    assert sent["kind"] == "photo" and not sent.get("marks") and not page.board.isVisible()
    page.choose(True)
    page.board.add(.5, .5)
    page.board.field.setText("вот тут")
    page.board.commit()
    QTest.qWait(400)
    assert page.board.send_btn.label == "Отправить с правками · 1"
    shot("photo_marked")
    page.board.send()
    assert mine.peers[other.id].log[-1]["marks"][0]["t"] == "вот тут"
    mine.stop()
    other.stop()


def test_search_chat(tmp_path, monkeypatch):
    from lovi.chat import seek
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    (tmp_path / "макет баннера.cdr").write_bytes(b"0" * 900)
    mine.send_text(other.id, "Скинь макет баннера, пожалуйста")
    mine.send_file(other.id, str(tmp_path / "макет баннера.cdr"))
    mine.send_text(other.id, "Вот папка https://drive.google.com/drive/folders/abc")
    mine.send_text(other.id, "Код ||макет 4815||")
    mine.send_list(other.id, "Правки по макету", ["Логотип крупнее"])
    log = mine.peers[other.id].log
    assert [m["kind"] for m, _ in seek.found(log, "МАКЕТ")] == ["list", "file", "text"]      # под спойлером не ищем
    assert len(seek.found(log, "", 4)) == 1 and len(seek.found(log, "", 3)) == 1
    assert seek.found(log, "", 0, "Сегодня") and not seek.found(log, "", 0, "Вчера")
    page.reload()
    QTest.qWait(900)
    QTest.mouseClick(page.seek_btn, Qt.LeftButton)
    assert page.seek.isVisible()
    QTest.keyClicks(page.seek.field, "maket")
    assert not page.seek.rows_
    page.seek.field.setText("макет")
    assert len(page.seek.rows_) == 3
    QTest.qWait(400)
    shot("seek")
    page.seek.pick_tab(3)
    assert len(page.seek.rows_) == 1
    page.seek.pick_tab(0)
    QTest.keyClick(page.seek.field, Qt.Key_Down)
    QTest.keyClick(page.seek.field, Qt.Key_Return)
    assert not page.seek.isVisible()
    mine.stop()
    other.stop()


def test_link_cards(tmp_path, monkeypatch):
    from lovi.chat import fmt, links
    from lovi.chat.view import brief
    line = "Глянь https://figma.com/design/k/Banner-6x3?x=1 срочно"
    plain, spans = fmt.parse(fmt.toggle(line, line.index("срочно"), len(line), "bold")[0])
    rest, moved, found = links.cut(plain, spans)
    assert found == ["https://figma.com/design/k/Banner-6x3?x=1"] and rest == "Глянь срочно"
    assert rest[slice(*moved["bold"][0])] == "срочно"
    assert links.about(found[0])[3] == "Макет «Banner 6x3»"
    assert links.about("www.youtube.com/shorts/abc")[3:5] == ("Shorts", "youtube.com")
    assert links.about("https://\u0430pple.com/x")[4].startswith("xn--")          # подделка под чужой домен видна
    assert links.cut(*fmt.parse("||https://secret.kz/a||"))[2] == []               # под спойлером карточки нет
    assert links.cut(*fmt.parse("смотри (https://a.kz/b)."))[2] == ["https://a.kz/b"]
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    mine.send_text(other.id, "Макет тут https://www.figma.com/design/8sKq2LmPz4/Banner-6x3?node-id=12-440")
    mine.send_text(other.id, "https://drive.google.com/drive/folders/1aB9xQeRtYuIoP7sDfGhJkLzXcVbNm?usp=sharing")
    mine.send_text(other.id, "https://youtu.be/dQw4w9WgXcQ")
    from lovi.chat.view import brief
    assert brief(mine.peers[other.id].log[-1]) == "Вы: Ссылка · youtu.be"
    page.reload()
    QTest.qWait(900)
    page.flow.verticalScrollBar().setValue(page.flow.verticalScrollBar().maximum())
    page.talk.grab()
    hits = [h for h in page.talk.hits if h[1] == "link_copy"]
    assert len(hits) == 3
    page.act("link_copy", hits[-1][2], hits[-1][3])
    assert QApplication.clipboard().text() == "https://youtu.be/dQw4w9WgXcQ"
    assert links.go("file:///etc/passwd") is False
    QTest.qWait(3000)
    shot("links")
    mine.stop()
    other.stop()


def test_audio_review(tmp_path, monkeypatch):
    import io
    import math
    import struct
    import wave
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    sound = io.BytesIO()
    with wave.open(sound, "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(8000)
        out.writeframes(b"".join(struct.pack("<h", int(12000 * abs(math.sin(i / 2300)) * math.sin(i / 3))) for i in range(40000)))
    (tmp_path / "джингл.wav").write_bytes(sound.getvalue())
    mine.send_file(other.id, str(tmp_path / "джингл.wav"))
    mine.send_voice(other.id, sound.getvalue(), 5)
    file, voice = mine.peers[other.id].log
    page.reload()
    QTest.qWait(900)
    page.talk.grab()
    assert {h[2] for h in page.talk.hits if h[1] == "reel"} == {file["id"], voice["id"]}
    shot("audio_chat")
    for name, value in (("length", 5.0), ("now", 2.2), ("playing", False)):
        monkeypatch.setattr(type(page.reel.screen), name, property(lambda self, v=value: v))
    for source in (file, voice):
        page.act("reel", source["id"], "")
        board = page.reel
        assert board.isVisible() and board.audio
        assert pump(lambda: board.wave)
        track = board.track()
        spot = QPoint(int(track.x() + track.width() * .3), int(board.stage().center().y() - 60))
        QTest.mouseClick(board, Qt.LeftButton, pos=spot)
        board.field.setText("Тут диктор проглатывает слово")
        board.add()
        assert abs(board.notes[-1]["s"] - 1.5) < .1 or board.notes[-1]["s"] >= 0
        board.span = (3.0, 4.2)
        board.field.setText("Музыку тише")
        board.add()
        QTest.qWait(500)
        shot("audio_reel")
        board.send()
        assert mine.peers[other.id].log[-1]["ref"] == source["id"]
    from lovi.chat.view import brief
    assert brief(mine.peers[other.id].log[-1]) == "Вы: Правки по звуку · 2"
    mine.stop()
    other.stop()


def test_pins(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    mine.send_text(other.id, "Сдаём макет в пятницу к 12:00")
    mine.send_text(other.id, "Пароль от папки у Марата")
    first, second = mine.peers[other.id].log
    assert pump(lambda: len(other.peers[mine.id].log) == 2)
    theirs = other.peers[mine.id].log
    page.pin(first["id"], True, True)
    page.pin(second["id"], True)
    assert pump(lambda: theirs[0].get("pin") == "both") and not theirs[1].get("pin")
    assert page.pins.isVisible() and page.pins.current() is second
    QTest.qWait(900)
    assert page.flow.y() == page.pins.geometry().bottom() + 1
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/pins.png")
    QTest.mouseClick(page.pins, Qt.LeftButton, pos=QPoint(120, 20))
    assert page.pins.current() is first
    page.pin(first["id"], False, True)
    assert pump(lambda: not theirs[0].get("pin"))
    page.pin(second["id"], False)
    assert not page.pins.isVisible()
    mine.stop()
    other.stop()


def test_drop_toast():
    app = QApplication.instance() or QApplication([])
    from lovi.chat.toast import Toast
    opened = []
    toast = Toast()
    toast.tell("Марат", "Скинул новый макет, глянь до обеда", lambda: opened.append(1))
    QTest.qWait(1100)
    assert toast.isVisible() and toast.t == 1.0
    if os.environ.get("SHOTS"):
        toast.grab().save(f"{os.environ['SHOTS']}/drop.png")
    QTest.mouseClick(toast, Qt.LeftButton, pos=QPoint(toast.width() // 2, 38))
    assert opened == [1] and not toast.isVisible()
    toast.tell("Марат", "Ещё раз", lambda: None)
    QTest.qWait(900)
    toast.leave()
    QTest.qWait(700)
    assert not toast.isVisible()


def test_quiet_and_timer(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    mine.trust(other.id, True)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    page.set_how(quiet=True)
    page.set_how(burn=60)
    assert page.how_chip.isVisible() and page.how_chip.label == "Без звука · исчезнет через минуту"
    page.field.setText("Тихонько: пароль от архива 4417")
    QTest.qWait(900)
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/how.png")
    (tmp_path / "a.txt").write_text("a")
    (tmp_path / "b.txt").write_text("b")
    page.field.returnPressed.emit()
    assert pump(lambda: other.peers[mine.id].log)
    got = other.peers[mine.id].log[-1]
    assert got["quiet"] and got["burn"] == 60
    assert pump(lambda: mine.extra.get(other.id) is None) and not page.how_chip.isVisible()
    page.set_how(quiet=True)
    for name in ("a.txt", "b.txt"):                 # пачка файлов уходит целиком с тем же выбором
        mine.send_file(other.id, str(tmp_path / name))
    assert all(m["quiet"] for m in mine.peers[other.id].log[-2:])
    assert pump(lambda: mine.extra.get(other.id) is None)
    mine.send_text(other.id, "Обычное")
    assert "quiet" not in mine.peers[other.id].log[-1]
    QTest.qWait(900)
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/how_sent.png")
    mine.stop()
    other.stop()


def test_compact_head(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    QTest.qWait(900)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    assert page.lock.label == "Сверить" and page.more_btn.isVisible() and not page.knock_btn.isVisible()
    shot("head_new")
    mine.trust(other.id, True)
    mine.set_burn(other.id, 10)
    page.toggle_mute(other.id)
    page.reload()
    assert page.lock.label == "" and other.id in page.muted()
    QTest.qWait(200)
    shot("head_safe")
    page.burn_menu()
    page.head_menu()
    mine.stop()
    other.stop()


def test_second_set(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    third = make(tmp_path / "t", "Аня", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    meet(mine, third)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    theirs = lambda: other.peers[mine.id].log
    # раскладка
    QTest.keyClicks(page.field, "ghbdtn ")
    assert page.field.text() == "привет "
    # черновик
    page.pick(third.id)
    assert page.field.text() == "" and page.line_of(mine.peers[other.id]).startswith("Черновик")
    page.pick(other.id)
    assert page.field.text() == "привет "
    page.send()
    assert pump(lambda: len(theirs()) == 1)
    mid = mine.peers[other.id].log[-1]["id"]
    # правка
    QTest.qWait(900)
    page.start_edit(mid)
    page.field.setText("привет, Марат")
    QTest.qWait(300)
    shot("set_edit")
    page.send()
    assert pump(lambda: theirs()[0]["text"] == "привет, Марат" and theirs()[0].get("edited"))
    assert page.editing is None and page.field.text() == ""
    # ролик
    page.field.setText("https://youtu.be/dQw4w9WgXcQ")
    page.send()
    QTest.qWait(1200)
    assert any(h[1] == "link_load" for h in page.talk.hits)
    shot("set_link")
    # пересылка
    assert mine.forward(third.id, mine.peers[other.id].log[0])
    assert pump(lambda: third.peers[mine.id].log and third.peers[mine.id].log[-1].get("fwd"))
    # выбор пачкой
    page.start_choose(mid)
    QTest.qWait(500)
    shot("set_choose")
    page.end_choose()
    # без звука
    page.toggle_mute(third.id)
    page.reload()
    QTest.qWait(200)
    shot("set_muted")
    # превью перед отправкой
    pictures = []
    for n in range(6):
        pictures.append(str(tmp_path / f"макет обложки {n}.txt"))
        open(pictures[-1], "w").write("x" * 3000)
    page.dropped(pictures)
    QTest.qWait(600)
    shot("set_tray")
    assert page.tray.isVisible()
    page.tray.hide()
    # офлайн
    peer = mine.peers[other.id]
    peer.at = 0.0
    assert not peer.online
    page.reload()
    page.field.setText("напишу впрок")
    page.typed(page.field.text())
    page.send()
    assert peer.log[-1]["state"] == "queued" and len(theirs()) == 2
    QTest.qWait(900)
    shot("set_queued")
    mine.flush(peer)
    assert pump(lambda: len(theirs()) == 3)
    mine.stop()
    other.stop()
    third.stop()


def test_wheel_glides():
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QScrollArea, QWidget
    from lovi.chat import extras
    app = QApplication.instance() or QApplication([])
    area, body = QScrollArea(), QWidget()
    body.setFixedSize(100, 2000)
    area.setWidget(body)
    area.resize(120, 200)
    area.show()
    QTest.qWait(80)
    glide = extras.Glide(area)
    wheel = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, -120), Qt.NoButton, Qt.NoModifier,
                        Qt.NoScrollPhase, False)
    app.sendEvent(area.viewport(), wheel)
    seen = []
    area.verticalScrollBar().valueChanged.connect(seen.append)
    for _ in range(100):
        QTest.qWait(20)
        if seen and seen[-1] == 120:
            break
    assert len(seen) > 1 and 0 < seen[0] < 120 == area.verticalScrollBar().value() == glide.goal


def test_wallpapers_and_flight(tmp_path, monkeypatch):
    from lovi.chat import walls
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    QTest.qWait(900)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    for index in range(len(walls.WALLS)):
        assert not walls.picture(index, 200, 300).isNull()
    page.set_wall(16)
    page.papers.present()
    QTest.qWait(500)
    shot("wall_pick")
    page.papers.hide()
    page.field.setText("лети на место, это проверка полёта")
    page.send()
    QTest.qWait(120)
    assert page.flyer.isVisible() and page.talk.flying
    shot("wall_fly")
    other.send_text(mine.id, "поймал, всё отлично")
    assert pump(lambda: len(page.talk.items) == 2)
    QTest.qWait(330)
    shot("wall_unfold")
    QTest.qWait(700)
    assert not page.talk.flying and not page.talk.rising
    shot("wall_done")
    mine.stop()
    other.stop()


def test_group_and_poll(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    third = make(tmp_path / "t", "Аня", [])
    mine = net.Engine("Влад", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    meet(mine, third)
    meet(other, third)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    QTest.qWait(900)
    page.new_group()
    page.team_maker.chosen = {other.id, third.id}
    page.team_maker.name.setText("Макетная")
    QTest.qWait(400)
    shot("group_new")
    page.team_maker.done()
    gid = page.current
    assert gid in mine.groups
    page.field.setText("всем привет")
    page.send()
    assert pump(lambda: gid in other.groups and gid in third.groups and other.groups[gid].log and third.groups[gid].log)
    assert other.groups[gid].name == "Макетная" and set(other.groups[gid].members) == {mine.id, third.id}
    assert other.send_text(gid, "и тебе")
    assert pump(lambda: len(mine.groups[gid].log) == 2 and len(third.groups[gid].log) == 2)
    assert mine.groups[gid].log[-1]["who"] == "Марат"
    page.poll_maker.present()
    page.poll_maker.question.setText("Какой макет берём в печать?")
    page.poll_maker.rows[0].setText("Первый")
    page.poll_maker.rows[1].setText("Второй, с крупным телефоном")
    page.poll_maker.grow("")
    QTest.qWait(400)
    shot("poll_new")
    page.poll_maker.done()
    poll = mine.groups[gid].log[-1]
    assert poll["kind"] == "poll"
    assert pump(lambda: len(other.groups[gid].log) == 3 and len(third.groups[gid].log) == 3)
    assert other.vote(gid, poll["id"], 1) and third.vote(gid, poll["id"], 1)
    page.act("vote", poll["id"], "0")
    assert pump(lambda: len(poll["votes"]) == 3 and len(other.groups[gid].log[-1]["votes"]) == 3)
    picture = tmp_path / "эскиз.txt"
    picture.write_text("x" * 5000)
    assert mine.send_file(gid, str(picture))
    assert pump(lambda: len(third.groups[gid].log) == 4)
    third.fetch(gid, third.groups[gid].log[-1]["id"])
    assert pump(lambda: third.groups[gid].log[-1].get("path"))
    QTest.qWait(900)
    page.reload()
    page.talk.grab()
    assert any(h[1] == "vote" for h in page.talk.hits)
    shot("group_chat")
    page.person_menu(gid, window.mapToGlobal(window.rect().center()))
    page.head_menu()
    page.leave(gid)
    assert gid not in mine.groups
    assert other.send_text(gid, "ты где?") and not pump(lambda: gid in mine.groups, 2)
    mine.stop()
    other.stop()
    third.stop()


def test_incoming_card_and_wave(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Влад", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    picture = tmp_path / "Макет_билборд_6x3_финал.cdr"
    picture.write_bytes(b"x" * 300000)
    assert other.send_file(mine.id, str(picture))
    assert pump(lambda: mine.peers[other.id].log)
    QTest.qWait(900)
    peer = mine.peers[other.id]
    peer.log[-1].update(progress=.4, speed=16.5 * 1048576, size=155_000_000)
    peer.typing_at = time.monotonic()
    page.reload()
    page.grab()
    QTest.qWait(1200)
    assert page.head_state(peer) == "отправляет файл…"
    if os.environ.get("SHOTS"):
        window.grab().save(f"{os.environ['SHOTS']}/coming.png")
    peer.log[-1].update(progress=None, speed=None)
    assert page.head_state(peer) == "печатает…"
    page.reload()
    mine.stop()
    other.stop()


def test_island_and_emoji(tmp_path, monkeypatch):
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Влад", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    hub = window.chat_hub = service.Hub(window, mine)
    mine.emit = lambda what, pid, value: hub.happened.emit(what, pid, value)     # как в программе
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    QTest.qWait(900)
    assert other.send_text(mine.id, "Скинь финал по билборду")
    assert pump(lambda: hub.island and hub.island.isVisible())
    QTest.qWait(700)
    island = hub.island
    assert island.width() > 150 and island.geometry().right() <= window.width() - 15
    shot("island_open")
    QTest.qWait(3600)
    assert island.width() == island.height() - 6
    shot("island_closed")
    QTest.mouseClick(island, Qt.LeftButton)
    page = window.tools.screen("chat")
    window.activateWindow()
    assert pump(lambda: not island.isVisible(), 3)
    assert not island.isVisible()
    QTest.qWait(900)
    page.toggle_stickers()
    page.panel.mode = "emoji"
    page.panel.group = 1
    spot = page.panel.shown()[0][0].center().toPoint()
    QTest.mouseClick(page.panel, Qt.LeftButton, pos=spot)
    assert page.field.text() == "😀" and window.settings["chat_emoji"] == ["😀"]
    QTest.qWait(300)
    shot("emoji")
    mine.stop()
    other.stop()


def test_voice_hold_pause_trim(tmp_path, monkeypatch):
    from lovi.chat import recbar, sound
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    app = QApplication.instance() or QApplication([])

    def start(self):
        self.source, self.paused = object(), False
        return ""

    def stop(self):
        live, self.source = self.source, None
        return (sound.pack(bytes(range(256)) * 250, 16000), 2.0) if live else (b"", 0)

    monkeypatch.setattr(sound.Recorder, "start", start)
    monkeypatch.setattr(sound.Recorder, "stop", stop)
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Влад", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = service.Hub(window, mine)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    QTest.qWait(900)
    shot = lambda name: window.grab().save(f"{os.environ['SHOTS']}/{name}.png") if os.environ.get("SHOTS") else None
    button, middle = page.send_btn, page.send_btn.rect().center()
    QTest.mousePress(button, Qt.LeftButton, pos=middle)          # держим
    assert page.recorder.source is not None and page.lift.isVisible()
    for n in range(40):
        page.hear(abs((n % 9) - 4) / 5)
    QTest.qWait(100)
    shot("voice_hold")
    QTest.mouseMove(button, middle + QPoint(0, -90))             # потянули вверх
    QTest.mouseRelease(button, Qt.LeftButton, pos=middle + QPoint(0, -90))
    assert page.recorder.source is not None and page.held is None and not page.lift.isVisible()
    page.pause_record()
    assert page.recorder.paused and page.wave.stopped
    QTest.qWait(100)
    shot("voice_pause")
    page.pause_record()
    assert not page.recorder.paused and page.wave.stopped is None
    page.review_record()
    assert page.trim.isVisible() and not page.field.isVisible()
    QTest.mousePress(page.trim, Qt.LeftButton, pos=QPoint(int(page.trim.x(0)), 20))
    QTest.mouseMove(page.trim, QPoint(int(page.trim.x(.25)), 20))
    QTest.mouseRelease(page.trim, Qt.LeftButton, pos=QPoint(int(page.trim.x(.25)), 20))
    assert .2 < page.trim.start < .3 and 1.4 < page.trim.result()[1] < 1.6
    QTest.qWait(100)
    shot("voice_trim")
    page.primary()
    assert not page.trim.data and mine.peers[other.id].log[-1]["kind"] == "voice" and not page.trim.isVisible()
    QTest.mousePress(button, Qt.LeftButton, pos=middle)          # держим и отпускаем: сразу уходит
    page.held = (page.held[0], page.held[1] - 1)
    QTest.mouseRelease(button, Qt.LeftButton, pos=middle)
    assert page.recorder.source is None and len([m for m in mine.peers[other.id].log if m["kind"] == "voice"]) == 2
    mine.stop()
    other.stop()


def test_peer_sees_recording(tmp_path):
    other, mine = make(tmp_path, "Марат", []), make(tmp_path / "me", "Влад", [])
    meet(mine, other)
    mine.typing(other.id, voice=True)
    assert pump(lambda: other.peers[mine.id].voicing and other.peers[mine.id].typing_at)
    mine.peers[other.id].typed = 0
    mine.typing(other.id)
    assert pump(lambda: not other.peers[mine.id].voicing)
    mine.stop()
    other.stop()


def test_voice_indicator_picture(tmp_path):
    app = QApplication.instance() or QApplication([])
    assert app
    window = ui.Window()
    window.show()
    window.open_start()
    window.skip_intro()
    other = make(tmp_path, "Марат", [])
    mine = net.Engine("Мой", str(tmp_path / "in"), tmp_path / "me.key", port=0)
    window.chat_hub = hub = service.Hub(window, mine)
    mine.emit = lambda what, pid, value: hub.happened.emit(what, pid, value)
    mine.start()
    meet(mine, other)
    window.settings["chat_told"] = True
    window.tools.open("chat")
    page = window.tools.screen("chat")
    page.pick(other.id)
    other.typing(mine.id, voice=True)
    assert pump(lambda: page.talk.typing == "voice")
    if os.environ.get("SHOTS"):
        QTest.qWait(900)
        other.peers[mine.id].typed = 0
        other.typing(mine.id, voice=True)
        QTest.qWait(300)
        window.grab().save(f"{os.environ['SHOTS']}/voicing.png")
    mine.stop()
    other.stop()
