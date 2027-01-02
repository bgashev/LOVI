"""Музыка из интернета в Cut: что можно брать, перевод запроса, отказ каталога, загрузка, подписи и сам поиск на экране."""
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
import wave
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QCoreApplication, QPoint, Qt

QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
from lovi.editor import tunes


def song(n, kind="by", **more):
    return {"id": f"id{n}", "title": f"Morning Light {n}", "creator": "Anna Bell", "url": f"https://prod-1.storage.jamendo.com/{n}.wav", "license": kind, "duration": 154000,
            "license_url": "https://creativecommons.org/licenses/by/3.0/", "foreign_landing_url": f"https://www.jamendo.com/track/{n}", **more}


def sound():
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\1" * 24000)
    return out.getvalue()


class Net:
    """Интернет понарошку."""

    def __init__(self, rows, code=0, pages=2):
        self.rows, self.code, self.pages, self.asked = rows, code, pages, []

    def __call__(self, request, timeout=0):
        self.asked.append(request.full_url)
        if self.code:
            raise urllib.error.HTTPError(request.full_url, self.code, "", {}, None)
        body = json.dumps({"results": self.rows, "page_count": self.pages}).encode() if "openverse" in request.full_url else sound()
        answer = io.BytesIO(body)
        answer.url, answer.headers = request.full_url, {"Content-Length": str(len(body)), "Content-Type": "audio/wav"}
        return answer


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        tunes._seen.clear()
        tunes._shelf.clear()
        tunes._failed[0] = 0.0
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": folder.name}),):
            patch.start()
            self.addCleanup(patch.stop)

    def net(self, *rows, **more):
        net = Net(list(rows), **more)
        patch = mock.patch("urllib.request.urlopen", net)
        patch.start()
        self.addCleanup(patch.stop)
        return net


class Catalogue(Base):
    def test_only_what_may_be_used(self):
        self.net(song(1), song(2, "cc0"), song(3, "by-sa"), song(4, "by-nc"), song(5, url="http://plain.example/a.mp3"), song(6, "pdm", title=None, creator=None))
        found, more = tunes.search("calm")
        self.assertEqual([one["id"] for one in found], ["id1", "id2", "id6"])
        self.assertTrue(more)
        self.assertEqual((found[0]["length"], found[2]["name"]), (154, "Без названия"))
        for part in ("Morning Light 1", "Anna Bell", "CC BY", "creativecommons.org/licenses/by/3.0", "jamendo.com/track/1"):
            self.assertIn(part, found[0]["credit"])

    def test_words(self):
        for was, now in {"Спокойное фортепиано": "calm piano", "весёлая музыка": "happy", "hans zimmer": "hans zimmer", "лоу-фай": "lofi", "новогодняя": "christmas"}.items():
            self.assertEqual(tunes.english(was), now)

    def test_asks_once(self):
        net = self.net(song(1))
        tunes.search("рок")
        tunes.search("рок")
        self.assertEqual(sum("openverse" in link for link in net.asked), 1)

    def test_library_joins_in(self):
        """Фонотека Маклауда ищется по настроению и инструментам и идёт вперемешку с каталогом."""
        tunes._shelf.extend([{"title": "Gentle Keys", "filename": "Gentle Keys.mp3", "length": "00:02:05", "feel": "Calming, Relaxed", "instruments": "Piano"},
                             {"title": "War Drums", "filename": "War Drums.mp3", "length": "00:01:00", "feel": "Aggressive", "instruments": "Drums"}])
        self.net(song(1), song(2))
        found, _ = tunes.search("спокойное фортепиано")
        self.assertEqual([one["name"] for one in found], ["Morning Light 1", "Gentle Keys", "Morning Light 2"])
        own = found[1]
        self.assertEqual((own["length"], own["kind"]), (125.0, "by"))
        self.assertEqual(own["link"], "https://incompetech.com/music/royalty-free/mp3-royaltyfree/Gentle%20Keys.mp3")
        self.assertIn("Kevin MacLeod", own["credit"])

    def test_library_alone_when_catalogue_is_silent(self):
        tunes._shelf.append({"title": "Gentle Keys", "filename": "Gentle Keys.mp3", "feel": "Calming", "instruments": "Piano"})
        self.net(code=429)
        self.assertEqual([one["name"] for one in tunes.search("piano")[0]], ["Gentle Keys"])

    def test_trouble_in_plain_words(self):
        self.net(code=429)
        with self.assertRaisesRegex(tunes.Trouble, "передышку"):
            tunes.search("рок")

    def test_fetch_and_credit(self):
        self.net(song(1), song(2, "cc0"))
        one, two = tunes.search("рок")[0]
        paths = [tunes.fetch(one), tunes.fetch(two)]
        self.assertTrue(all(os.path.getsize(p) > 1000 for p in paths))
        self.assertIn("Anna Bell - Morning Light 1", os.path.basename(paths[0]))
        self.assertEqual(tunes.credits([*paths, paths[0], "/чужое.mp3"]), [one["credit"]])
        self.assertFalse(list(tunes.folder().glob("*.part")))
        self.assertIsNone(tunes.fetch(dict(two, link="https://a.b/x.mp3"), stopped=lambda: True))
        self.assertFalse(list(tunes.folder().glob("*.part")))


class Screen(Base):
    def spin(self, seconds, until=lambda: False):
        end = time.monotonic() + seconds
        while time.monotonic() < end and not until():
            app.processEvents()
            time.sleep(.004)

    def test_find_and_put(self):
        from lovi import ui
        self.net(*(song(n, "by" if n % 2 else "cc0") for n in range(1, 9)))
        window = ui.Window()
        self.addCleanup(window.close)
        window.show()
        window.open_start()
        window.skip_intro()
        window.set_section(ui.TOOLS)
        window.tools.open("editor")
        window.resize(1280, 800)
        self.spin(.5)
        page = window.tools.page
        page.new("16:9")
        page.shelf_asked("music")
        self.spin(.4)
        finder = page.finder
        self.assertTrue(finder.isVisible())
        finder.feel("Фортепиано")
        self.spin(5, lambda: finder.found)
        self.assertEqual(len(finder.found), 8)
        self.spin(.3)
        if os.environ.get("SHOT"):
            finder.rows.hot = 1
            window.grab().save(os.environ["SHOT"] + "tunes.png")
        page.shelf_asked("fx")                                  # ушли в другой раздел и вернулись: найденное на месте
        self.spin(.2)
        page.shelf_asked("music")
        self.spin(.2)
        self.assertEqual((len(finder.found), finder.isVisible()), (8, True))
        rows = finder.rows
        with mock.patch.object(finder, "open") as heard, mock.patch.object(finder, "load") as loaded:
            finder.listen(finder.found[0])                      # слушать можно сразу: из сети, без скачивания
        self.assertEqual(heard.call_args[0][0].toString(), finder.found[0]["link"])
        loaded.assert_not_called()
        finder.stop()
        QTest.mouseClick(rows, Qt.LeftButton, pos=QPoint(rows.width() - 20, rows.TALL // 2))
        self.spin(20, lambda: page.project.clips)
        self.assertEqual([c.kind for c in page.project.clips], ["audio"])
        self.spin(.5)
        page.copy_credits()
        self.assertIn("Anna Bell", QApplication.clipboard().text())
        if os.environ.get("SHOT"):
            window.grab().save(os.environ["SHOT"] + "tunes2.png")


if __name__ == "__main__":
    unittest.main()
