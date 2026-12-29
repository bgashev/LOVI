"""Живые плашки чата: фразы, проводка в разговор и сами действия на настоящих файлах."""
import os
import subprocess
import tempfile
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from lovi import convert, photo  # noqa: E402
from lovi.llm import cards, skills  # noqa: E402
from lovi.llm.cards import track, trim  # noqa: E402

app = QApplication.instance() or QApplication([])


def ffmpeg(*args):
    subprocess.run([convert.tool(), "-y", "-v", "error", *args], check=True, timeout=120)


def wait(done, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if done():
            return True
        time.sleep(.03)
    return False


class Page:
    def __init__(self, folder):
        self.folder, self.saved = folder, 0

    def out_folder(self):
        return self.folder

    def save_chats(self):
        self.saved += 1


class Phrases(unittest.TestCase):
    def test_phrases(self):
        cases = [
            ("включи музыку", (), [("play_music", {})]),
            ("включи музыку из загрузок", (), [("play_music", {"where": "downloads"})]),
            ("проиграй это", ("a.mp3",), [("play_music", {})]),
            ("что там качается?", (), [("torrent_status", {})]),
            ("как там мои торренты", (), [("torrent_status", {})]),
            ("что там качается?", ("a.mp3",), [("torrent_status", {})]),     # после файла в разговоре
            ("запиши экран", ("a.mp3",), [("record_screen", {})]),
            ("какая тональность у трека", ("a.mp3",), [("track_card", {})]),
            ("паспорт трека", ("a.wav",), [("track_card", {})]),
            ("обрежь это видео", ("a.mp4",), [("trim_card", {})]),
            ("magnet:?xt=urn:btih:abc", (), [("torrent_status", {"source": "magnet:?xt=urn:btih:abc"})]),
            ("скачай magnet:?xt=urn:btih:abc", ("a.mp3",), [("torrent_status", {"source": "magnet:?xt=urn:btih:abc"})]),
            ("добавь торрент", ("/x/a.torrent",), [("torrent_status", {"source": "/x/a.torrent"})]),
            ("добавь торрент", (), [("torrent_status", {"panel": "add"})]),
            ("удали торрент", (), [("torrent_status", {"panel": "remove"})]),
            ("убери эту раздачу из списка", (), [("torrent_status", {"panel": "remove"})]),
            ("ограничь скорость торрента до 2 МБ", (), [("torrent_status", {"limit": 2048, "up": False})]),
            ("ограничь скорость раздачи 500 кб", (), [("torrent_status", {"limit": 500, "up": True})]),
            ("сними лимит скорости торрента", (), [("torrent_status", {"limit": 0})]),
            ("сколько осталось торренту", (), [("torrent_status", {})]),
            ("сделай торрент из этого", ("/x/a.mp4",), [("torrent_status", {"make": "/x/a.mp4"})]),
        ]
        for text, files, want in cases:
            with self.subTest(text=text):
                self.assertEqual(skills.understand(text, list(files)), want)

    def test_control_and_device_phrases(self):
        cases = [
            ("пауза", ("", "pause")), ("Поставь на паузу.", ("", "pause")),
            ("следующий трек", ("player", "next")), ("стоп запись", ("record", "stop")),
            ("останови запись экрана", ("record", "stop")), ("останови торрент", ("torrent", "pause")),
            ("выключи музыку", ("player", "pause")),
        ]
        for text, (card, action) in cases:
            with self.subTest(text=text):
                self.assertEqual(skills.understand(text, ["a.mp3"]),
                                 [("card_control", {"card": card, "action": action})])
        for text in ("продолжи", "стоп", "пауза в переговорах — это приём?", "следующий пункт"):
            self.assertNotIn("card_control", [k for k, _ in skills.understand(text, [])], text)
        for text in ("включи вебкамеру", "сделай телефон вебкой"):
            self.assertEqual(skills.understand(text, ["a.mp3"]), [("open_tool", {"tool": "webcam"})], text)
        self.assertEqual(skills.understand("подключи тачпад", []), [("open_tool", {"tool": "touchpad"})])
        self.assertEqual(skills.understand("запиши это окно", []), [("record_screen", {"what": "window"})])
        self.assertEqual(skills.understand("вырежи середину", ["a.mp3"]), [("trim_card", {})])

    def test_old_requests_stay(self):
        self.assertEqual(skills.understand("обрежь с 0:10 по 0:20", ["a.mp4"])[0][0], "trim")
        self.assertNotIn(("play_music", {}), skills.understand("убери голос из этого трека", ["a.mp3"]))
        self.assertEqual(skills.understand("как включить музыку?", []), [])


class Torrent(unittest.TestCase):
    """Плашка на настоящем движке: свой торрент из временных файлов, без сети."""

    def test_whole_life(self):
        try:
            from lovi.torrent import engine, service
        except ImportError:
            self.skipTest("нет libtorrent")
        root = tempfile.mkdtemp()
        source = os.path.join(root, "Набор роликов")
        os.makedirs(source)
        for name, size in (("один.bin", 300_000), ("два.bin", 200_000)):
            with open(os.path.join(source, name), "wb") as file:
                file.write(os.urandom(size))
        torrent = engine.create(source, os.path.join(root, "набор.torrent"))
        home, service.home = service.home, lambda: os.path.join(root, "home")
        os.makedirs(os.path.join(root, "home"))
        try:
            live = service.Service()
        finally:
            service.home = home
        live.engine.set("save_path", root)
        page = Page(root)
        shown = []
        page.box = type("Box", (), {"host": type("Host", (), {
            "start_torrents": lambda _: live, "reveal_path": lambda _, p: shown.append(p)})()})()
        try:
            card = cards.build("torrent", {"source": torrent, "fresh": True}, page)
            self.assertIsNotNone(card.chooser)
            self.assertEqual(len(card.chooser.rows), 2)
            self.assertIn("Выбрано 2 из 2", card.chooser.summary.full)
            card.chooser.add()
            self.assertIsNone(card.chooser)
            self.assertTrue(card.key)
            self.assertTrue(wait(lambda: card.item() and card.item().finished, 30))
            live.tick()
            self.assertEqual(card.percent.full, "100%")
            self.assertEqual(card.go_key.text(), "Открыть")
            card.toggle("files")
            self.assertEqual(len(card.file_rows), 2)
            self.assertTrue(all(row.can_open for row in card.file_rows))
            card.file_rows[0].setChecked(False)
            self.assertTrue(wait(lambda: [f[3] for f in live.engine.files(card.key)].count(False) == 1, 5))

            card.pause()
            self.assertTrue(wait(lambda: card.item().paused, 5))
            card.pause()
            self.assertTrue(wait(lambda: not card.item().paused, 5))

            card.toggle("speed")
            slider = card.limit_values["down_limit"][1]
            card.limit("down_limit", 2048)
            self.assertEqual(live.engine.config["down_limit"], 2048)
            self.assertIsNotNone(slider)

            again = cards.build("torrent", {"source": torrent, "fresh": True}, page)
            self.assertIn("уже в списке", again.chooser.summary.full)
            again.chooser.cancel()

            card.ask_remove()
            self.assertEqual(card.open_panel, "remove")
            self.assertTrue(live.engine.handles, "спросили — ещё ничего не убрано")
            card.remove(False)
            self.assertFalse(live.engine.handles)
            self.assertTrue(os.path.isfile(os.path.join(source, "один.bin")))
            self.assertEqual(card.open_panel, "")

            card.begin(torrent)
            card.chooser.add(hold=False)
            self.assertTrue(wait(lambda: card.item() and card.item().finished, 30))
            card.ask_remove()
            card.remove(True)
            self.assertTrue(wait(lambda: not os.path.isfile(os.path.join(source, "один.bin")), 10))

            # magnet без участников: заглядываем и по отмене не оставляем следов
            link = "magnet:?xt=urn:btih:" + "a1" * 20
            card.begin(link)
            self.assertTrue(card.chooser.spare)
            self.assertFalse(card.chooser.go_key.isEnabled())
            folder = card.chooser.spare[0][1]
            card.chooser.cancel()
            self.assertFalse(os.path.isdir(folder))
            self.assertFalse(live.engine.handles)

            # «Без списка»: встаёт в очередь и ждёт выбора
            card.begin(link)
            card.chooser.add(hold=True)
            self.assertTrue(card.item().held)
            card.ask_remove()
            card.remove(False)

            card.make(os.path.join(root, "набор.torrent"))
            self.assertTrue(wait(lambda: shown, 20))
            self.assertTrue(str(shown[-1]).endswith(".torrent") and os.path.isfile(shown[-1]))
        finally:
            live.stop()


class Actions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.video = os.path.join(cls.dir, "clip.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=8", "-f", "lavfi",
               "-i", "sine=frequency=330:duration=8", "-pix_fmt", "yuv420p", "-shortest", cls.video)
        cls.silent = os.path.join(cls.dir, "mute.mp4")
        ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=6", "-pix_fmt", "yuv420p", cls.silent)
        cls.photo = os.path.join(cls.dir, "photo.jpg")
        image = QImage(640, 420, QImage.Format_RGB32)
        p = QPainter(image)
        shade = QLinearGradient(0, 0, 640, 420)
        shade.setColorAt(0, QColor("#1b3a5c"))
        shade.setColorAt(1, QColor("#e8a15a"))
        p.fillRect(image.rect(), shade)
        p.end()
        image.save(cls.photo)

    def test_cut_joined_and_separate(self):
        parts = [(1.0, 2.5), (4.0, 6.0)]
        for name, path in (("with sound", self.video), ("silent", self.silent)):
            with self.subTest(name=name):
                info = convert.probe(path)
                folder = tempfile.mkdtemp()
                one = trim.cut(path, parts, True, folder, info, lambda v: None, lambda: False)
                self.assertEqual(len(one), 1)
                self.assertAlmostEqual(convert.probe(one[0])["duration"], 3.5, delta=.3)
                many = trim.cut(path, parts, False, folder, info, lambda v: None, lambda: False)
                self.assertEqual(len(set(many)), 2)

    def test_pressing_again_makes_no_copies(self):
        page = Page(tempfile.mkdtemp())
        made = {"files": [self.video]}
        card = cards.build("trim", made, page)
        card.show()
        self.assertTrue(wait(lambda: card.info is not None))
        card.cut()
        card.cut()                                              # пока режет, второй раз не начинает
        self.assertTrue(wait(lambda: not card.cutting))
        for _ in range(10):
            card.cut_key.click()
        wait(lambda: False, .3)
        self.assertEqual(len(os.listdir(page.folder)), 1)
        self.assertEqual(card.cut_key.text(), "Сохранено")
        self.assertFalse(card.saved.isHidden())
        self.assertEqual(card.saved.head, "Готово, сохранено")
        self.assertTrue(page.saved)                             # переживёт перезапуск

        again = cards.build("trim", made, page)                 # разговор открыли заново
        self.assertTrue(wait(lambda: again.info is not None))
        self.assertEqual(again.cut_key.text(), "Сохранено")

        card.strip.parts[0][1] -= 1                             # другой отрезок — можно сохранить
        card.marks()
        self.assertEqual(card.cut_key.text(), "Обрезать")
        self.assertTrue(card.saved.isHidden())
        card.cut_key.click()
        self.assertTrue(wait(lambda: not card.cutting))
        self.assertEqual(len(os.listdir(page.folder)), 2)

        photos = Page(tempfile.mkdtemp())
        developed = cards.build("develop", {"files": [self.photo]}, photos)
        self.assertTrue(wait(lambda: developed.compare.after is not None))
        developed.turn()
        developed.save()
        self.assertTrue(wait(lambda: developed.save_key.isEnabled()))
        developed.save()
        wait(lambda: False, .3)
        self.assertEqual(len(os.listdir(photos.folder)), 1)
        self.assertEqual(developed.save_key.text(), "Сохранено")
        developed.turn()
        self.assertEqual(developed.save_key.text(), "Сохранить копию")

    def test_key_helpers(self):
        self.assertEqual(track.camelot("Am"), "8A")
        self.assertEqual(track.camelot("C"), "8B")
        self.assertEqual(track.moved("Am", 2), "Bm")
        self.assertEqual(track.moved("C/E", -1), "B/D#" if "D#" in track.harmony.NAMES else "B/Eb")
        self.assertEqual(track.main_key([[0, 10, "Am", "sure"], [10, 14, "C", "sure"]]), "Am")

    def test_every_card_opens(self):
        page = Page(tempfile.mkdtemp())
        trimmed = cards.build("trim", {"files": [self.video]}, page)
        self.assertTrue(wait(lambda: trimmed.strip.shots and trimmed.strip.levels))
        trimmed.add()
        trimmed.cut()
        self.assertTrue(wait(lambda: trimmed.cut_key.isEnabled()))
        self.assertTrue(os.path.isfile(trimmed.made["out"]))

        developed = cards.build("develop", {"files": [self.photo]}, page)
        self.assertTrue(wait(lambda: developed.compare.after is not None))
        developed.auto()
        developed.turn()
        developed.square()
        self.assertTrue(wait(lambda: not developed.busy))
        developed.save()
        self.assertTrue(wait(lambda: developed.save_key.isEnabled()))
        self.assertEqual(len([n for n in os.listdir(page.folder) if n.startswith("photo")]), 1)
        self.assertEqual(photo.neutral()["ex"], 0)

        for name, made in (("player", {"files": []}), ("trim", {"files": ["нет.mp4"]}),
                           ("develop", {"files": []}), ("track", {"files": []})):
            with self.subTest(empty=name):
                self.assertIsNotNone(cards.build(name, made, page))


if __name__ == "__main__":
    unittest.main()
