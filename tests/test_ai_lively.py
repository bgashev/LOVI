"""LOVI AI: понял на лету, что дальше, перелёт сферы, полка чатов у края, имя в приветствии."""
import os
import tempfile
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

app = QApplication.instance() or QApplication([])
from lovi.llm import after, ahead, greeting, history, skills, swarm, voyage  # noqa: E402


class Understand(unittest.TestCase):
    def test_tool_what_is_known_and_what_is_missing(self):
        for said, name, chips, need in (("Сожми видео до 25 МБ", "Сжать", ["до 25 МБ"], "видео"), ("сожми", "Сжать", [], "файл"),
                                        ("сделай qr на voob.kz", "QR-код", ["voob.kz"], ""), ("убери фон", "Убрать фон", [], "фото"),
                                        ("пронумеруй страницы", "Оформить PDF", [], "PDF")):
            got = ahead.read(said)
            self.assertEqual((got["name"], got["need"]), (name, need), said)
            if chips:
                self.assertEqual(got["chips"], chips)

    def test_talk_is_left_alone(self):
        for said in ("", "пр", "привет, как дела", "как сжать видео?", "/сожми", "расскажи про Павлодар"):
            self.assertIsNone(ahead.read(said), said)

    def test_attached_file_is_not_asked_again(self):
        self.assertEqual(ahead.read("сожми до 10 мб", ["/a/b.mp4"])["need"], "")
        self.assertIsNone(ahead.read("убери фон", ["/a/b.mp3"]))

    def test_plaque_appears_and_leaves(self):
        host = QWidget()
        host.resize(900, 400)
        host.show()
        self.addCleanup(host.close)
        plaque, asked, sent = ahead.Ahead(host), [], []
        plaque.file.connect(lambda: asked.append(1))
        plaque.go.connect(lambda: sent.append(1))
        plaque.show_for(ahead.read("Сожми видео до 25 МБ"), 40, 300)
        QTest.qWait(700)
        self.assertFalse(plaque.clock.isActive())           # встала и больше не тратит процессор
        plaque.grab()
        QTest.mouseClick(plaque, Qt.LeftButton, pos=plaque.rect().center())
        plaque.show_for(ahead.read("сделай qr на voob.kz"), 40, 300)
        QTest.mouseClick(plaque, Qt.LeftButton, pos=plaque.rect().center())
        self.assertEqual((asked, sent), ([1], [1]))
        plaque.show_for(None, 40, 300)
        QTest.qWait(600)
        self.assertTrue(plaque.isHidden())


class What(unittest.TestCase):
    def test_every_wish_is_understood_without_the_model(self):
        for keys, _, name, wish, kinds in after.WISHES:
            for ext in {kinds[0], kinds[1] if len(kinds) > 1 else kinds[0]}:
                self.assertTrue(skills.understand(wish, ["/a/b" + ext]), (name, ext))
            self.assertTrue(set(keys) <= set(skills.SKILLS), keys)

    def test_offer(self):
        folder = tempfile.mkdtemp()
        film = os.path.join(folder, "a.mp4")
        with open(film, "wb") as file:
            file.write(b"0" * 20 * 1048576)
        rows = after.offer({"state": "done", "key": "compress", "files": [film]})
        self.assertEqual([r[1] for r in rows], ["Ещё меньше", "Только звук", "На телефон"])
        self.assertEqual(skills.understand(rows[0][2], [film]), [("compress", {"target_mb": 10.0})])
        self.assertEqual(after.offer({"state": "fail", "key": "compress", "files": [film]}), [])
        self.assertEqual(after.offer({"state": "done", "key": "compress", "files": []}), [])
        said = []
        row = after.After(rows)
        row.said.connect(said.append)
        row.show()
        QTest.qWait(800)
        row.grab()
        row.buttons[2].click()
        self.assertEqual(said, ["отправь на телефон"])
        row.close()


class Name(unittest.TestCase):
    def setUp(self):
        self.g, self.names = greeting.Greeting("Добрый день", "Влад"), []
        self.g.renamed.connect(self.names.append)
        self.g.show()
        self.addCleanup(self.g.close)

    def edit(self, text):
        self.g.open_name()
        QTest.qWait(520)
        self.g.grab()
        self.g.edit.setText(text)

    def test_mouse_saves_and_cancels(self):
        self.edit("Владислав")
        QTest.mouseClick(self.g.no, Qt.LeftButton)
        self.assertEqual((self.g.name, self.names), ("Влад", []))
        QTest.qWait(450)
        self.edit("  Владислав ")
        QTest.mouseClick(self.g.yes, Qt.LeftButton)
        self.assertEqual((self.g.name, self.names), ("Владислав", ["Владислав"]))
        QTest.qWait(450)
        self.assertFalse(self.g.yes.isVisible() or self.g.edit.isVisible())

    def test_keys(self):
        self.edit("Ы")
        QTest.keyClick(self.g.edit, Qt.Key_Escape)
        self.assertEqual(self.g.name, "Влад")
        QTest.qWait(450)
        self.edit("Ян")
        QTest.keyClick(self.g.edit, Qt.Key_Return)
        self.assertEqual(self.names, ["Ян"])


class Fly(unittest.TestCase):
    def test_sphere_lands_and_never_hangs(self):
        page = QWidget()
        page.resize(900, 600)
        page.show()
        self.addCleanup(page.close)
        big, small = swarm.Swarm(zoom=1.0), swarm.Swarm(zoom=.36)
        for one, x in ((big, 300), (small, 40)):
            one.setParent(page)
            one.move(x, 120)
            one.show()
        cloud = big.cloud
        trip = voyage.Voyage(page, big, lambda: small)
        self.assertTrue(any(small.ghost or QTest.qWait(20) for _ in range(40)))      # на загруженном сервере сфера вылетает не сразу
        QTest.qWait(950)
        self.assertTrue(trip.over and not small.ghost and small.cloud is cloud)
        lost = voyage.Voyage(page, small, lambda: None)      # ответа нет: сфера всё равно уходит
        QTest.qWait(1400)
        self.assertTrue(lost.over)


class Shelf(unittest.TestCase):
    def test_melts_at_the_edge(self):
        host = QWidget()
        slide = history.Slide(host)
        slide.resize(history.WIDE + history.GAP, 200)
        page = history.QPixmap(history.WIDE, 200)
        page.fill(Qt.red)
        slide.shot = page
        slide.step(.5)
        shot = history.QPixmap(slide.size())
        shot.fill(Qt.transparent)
        slide.render(shot, history.QPoint(), history.QRegion(), QWidget.RenderFlag.DrawChildren)
        image = shot.toImage()
        edge, inside = image.pixelColor(2, 100).alpha(), image.pixelColor(125, 100).alpha()
        self.assertLess(edge, 20)
        self.assertGreater(inside, 200)


if __name__ == "__main__":
    unittest.main()
