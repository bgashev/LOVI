"""Торрент: очередь, тихие часы, «Вернуть», важность файлов, просмотр во время загрузки и окно."""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

try:
    from lovi.torrent import engine, service
except ImportError:
    engine = None

LOCAL = {"listen_interfaces": "127.0.0.1:0", "enable_dht": False, "enable_lsd": False, "enable_upnp": False, "enable_natpmp": False,
         "dht_bootstrap_nodes": "", "allow_multiple_connections_per_ip": True}


@unittest.skipIf(engine is None, "нет libtorrent")
class Tools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        for patch in (mock.patch.dict(os.environ, {"LOVI_DATA": os.path.join(self.root, "data")}), mock.patch.object(service, "Engine", lambda folder: engine.Engine(folder, LOCAL))):
            patch.start()
            self.addCleanup(patch.stop)
        os.makedirs(os.path.join(self.root, "data"))

    def pack(self, name, **files):
        home = os.path.join(self.root, "src", name)
        os.makedirs(home)
        for file, size in files.items():
            with open(os.path.join(home, file.replace("_", ".")), "wb") as out:
                out.write(os.urandom(size))
        return engine.create(home, os.path.join(self.root, name + ".torrent"))

    def until(self, ready, seconds=25):
        end = time.time() + seconds
        while time.time() < end and not ready():
            self.app.processEvents()
            time.sleep(.03)
        return ready()

    def test_order_survives_restart(self):
        folder = os.path.join(self.root, "e")
        mine = engine.Engine(folder, LOCAL)
        keys = [mine.add(engine.parse(self.pack(n, a_bin=40_000)), os.path.join(self.root, "out")) for n in "абвг"]
        self.assertEqual(mine.queue(), keys)
        mine.first([keys[2]])
        mine.reorder([keys[2], keys[3], keys[0], keys[1]])
        want = [keys[2], keys[3], keys[0], keys[1]]
        self.assertEqual(mine.queue(), want)
        mine.shutdown()
        again = engine.Engine(folder, LOCAL)
        self.addCleanup(again.shutdown, 1)
        self.assertEqual(again.queue(), want)

    def test_quiet_hours(self):
        mine = engine.Engine(os.path.join(self.root, "e"), LOCAL)
        self.addCleanup(mine.shutdown, 1)
        at = lambda hour, minute=0: time.struct_time((2026, 12, 25, hour, minute, 0, 4, 359, 0))
        mine.config.update(quiet=True, quiet_from=18, quiet_to=36)              # с 9:00 до 18:00
        self.assertEqual([mine.quiet_now(at(h)) for h in (8, 9, 17, 18)], [False, True, True, False])
        mine.config.update(quiet_from=45, quiet_to=14)                          # через полночь: 22:30–7:00
        self.assertEqual([mine.quiet_now(at(*t)) for t in ((22, 0), (22, 30), (3, 0), (7, 0))], [False, True, True, False])
        with mock.patch.object(mine, "quiet_now", lambda: True):
            mine.config.update(down_limit=2048, quiet_down=512)
            self.assertEqual(mine.down_limit(), 512)
            mine.apply_limits()
            self.assertEqual(mine.session.get_settings()["download_rate_limit"], 512 * 1024)

    def start(self):
        mine = service.Service()
        self.addCleanup(mine.stop)
        return mine

    def test_take_back(self):
        mine, out = self.start(), os.path.join(self.root, "out")
        a = mine.engine.add(engine.parse(self.pack("а", a_bin=40_000)), out)
        b = mine.engine.add(engine.parse(self.pack("б", a_bin=40_000)), out, paused=True)
        mine.put_away([a, b])
        self.assertEqual(mine.items, [])
        mine.bring_back()
        self.assertEqual({i.key: i.paused for i in mine.items}, {a: False, b: True})
        mine.put_away([a])
        self.assertEqual(mine.engine.add(engine.parse(os.path.join(self.root, "а.torrent")), out), a)      # передумал и добавил снова
        self.assertIn(a, mine.engine.handles)

    def test_files_go_to_bin_only_when_asked(self):
        mine = self.start()
        file = self.pack("в", a_bin=40_000)
        key = mine.engine.add(engine.parse(file), os.path.join(self.root, "src"))
        self.assertTrue(self.until(lambda: mine.engine.snapshot()[0].finished))
        gone = []
        with mock.patch.object(service.QFile, "moveToTrash", lambda path: (gone.append(path), os.rename(path, path + ".bin"))[1] is None):
            mine.put_away([key])
            mine.let_go()
            self.until(lambda: False, .7)
            self.assertEqual(gone, [])                                         # просто убрали: файлы целы
            self.assertTrue(os.path.isfile(os.path.join(self.root, "src", "в", "a.bin")))
            key = mine.engine.add(engine.parse(file), os.path.join(self.root, "src"))
            self.until(lambda: mine.engine.snapshot()[0].finished)
            mine.put_away([key])
            mine.with_files()
            mine.let_go()
            self.assertTrue(self.until(lambda: gone, 3))
        self.assertEqual(gone, [os.path.join(self.root, "src", "в")])

    def test_watch_while_loading(self):
        file = self.pack("кино", film_mp4=12_000_000, other_bin=6_000_000)
        seeder = engine.Engine(os.path.join(self.root, "s"), LOCAL)
        self.addCleanup(seeder.shutdown, 1)
        seeder.add(engine.parse(file), os.path.join(self.root, "src"))
        mine = engine.Engine(os.path.join(self.root, "l"), LOCAL)
        self.addCleanup(mine.shutdown, 1)
        key = mine.add(engine.parse(file), os.path.join(self.root, "out"))
        for one in (seeder, mine):      # соседа по этому же компьютеру движок не ограничивает: считаем его дальним
            far = engine.lt.ip_filter()
            far.add_rule("0.0.0.0", "255.255.255.255", 1)
            one.session.set_peer_class_filter(far)
        mine.set("down_limit", 3000)
        film = next(f for f in mine.files(key) if f[0].endswith(".mp4"))
        mine.watch(key, film[4])
        self.assertLess(mine.readiness(key, film[4]), 1)

        def ready():
            seeder.tick(), mine.tick()
            mine.handles[key].connect_peer(("127.0.0.1", seeder.session.listen_port()))
            return mine.readiness(key, film[4]) >= 1
        self.assertTrue(self.until(ready, 40))
        done = {f[0][-3:]: f[2] / f[1] for f in mine.files(key)}
        self.assertLess(done["mp4"], 1)                 # смотреть можно, а файл ещё не весь
        self.assertGreater(done["mp4"], done["bin"])    # соседний файл подождал
        self.assertTrue(0 < sum(mine.pieces(key)) < len(mine.pieces(key)))

    def test_window(self):
        from lovi.viewers import torrent
        view = torrent.Viewer(None)
        self.addCleanup(view.service.stop)
        view.show()
        core, out = view.service.engine, os.path.join(self.root, "out")
        keys = [core.add(engine.parse(self.pack(n, a_bin=40_000)), out) for n in ("альфа", "бета", "вега", "дельта")]
        view.refresh()
        rows = view.rows
        self.assertEqual([i.key for i in rows.items], keys)
        QTest.mouseClick(rows, Qt.LeftButton, Qt.NoModifier, QPoint(200, 30))
        QTest.mouseClick(rows, Qt.LeftButton, Qt.ShiftModifier, QPoint(200, 190))
        self.assertEqual(rows.chosen, set(keys[:3]))
        view.pause()
        self.assertEqual([i.paused for i in view.service.items], [True, True, True, False])
        view.search.setText("бет")
        self.assertEqual([i.key for i in rows.items], [keys[1]])
        self.assertFalse(rows.movable)                  # в найденном порядок не меняем
        view.search.clear()
        rows.current = keys[1]
        for tab in ("peers", "info", "files"):
            view.details.turn(tab)
            view.pick(keys[1])
            view.grab()
        view.rank(0, 7)
        self.assertEqual(core.files(keys[1])[0][3], 7)
        view.remove()
        self.assertEqual(len(rows.items), 3)
        view.bring_back()
        self.assertEqual(len(rows.items), 4)
        QApplication.clipboard().setText("magnet:?xt=urn:btih:" + "b" * 40 + "&dn=Ubuntu")
        view.look_clipboard()
        self.assertTrue(view.offered)
        self.assertEqual(len(view.service.items), 4)    # сами ничего не добавляем
        view.drop_offer()
        view.look_clipboard()
        self.assertFalse(view.offered)                  # отказался — больше не предлагаем
        view.limits()
        view.popup.quiet.setChecked(True)
        view.grab()
        view.toggle_all()
        self.assertTrue(view.service.all_paused())


if __name__ == "__main__":
    unittest.main()
