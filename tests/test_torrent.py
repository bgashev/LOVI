import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from lovi.torrent import engine
except ImportError:
    engine = None

QUIET = {"enable_dht": False, "enable_lsd": False, "enable_upnp": False, "enable_natpmp": False,
         "listen_interfaces": "127.0.0.1:0", "allow_multiple_connections_per_ip": True}


@unittest.skipIf(engine is None, "нет libtorrent")
class Torrent(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = folder.name

    def test_junk_is_refused(self):
        path = os.path.join(self.root, "x.torrent")
        Path(path).write_bytes(b"not a torrent")
        for bad in (path, "magnet:?xt=nothing", os.path.join(self.root, "none")):
            with self.assertRaises(ValueError):
                engine.parse(bad)

    def test_real_transfer_between_two_clients_survives_restart(self):
        source = os.path.join(self.root, "раздача", "Папка")
        os.makedirs(source)
        data = {"a.bin": os.urandom(900000), "б.txt": "привет".encode() * 100}
        for name, body in data.items():
            Path(source, name).write_bytes(body)
        file = engine.create(source, os.path.join(self.root, "x.torrent"))
        name, files = engine.contents(engine.parse(file))
        self.assertEqual((name, len([f for f in files if ".pad" not in f[0]])), ("Папка", 2))
        seeder = engine.Engine(os.path.join(self.root, "s"), QUIET)
        leecher = engine.Engine(os.path.join(self.root, "l"), QUIET)
        seeder.add(engine.parse(file), os.path.dirname(source))
        out = os.path.join(self.root, "получено")
        key = leecher.add(engine.parse(file), out)
        self.assertEqual(leecher.add(engine.parse(file), out), key)  # без дублей
        done, until = [], time.monotonic() + 40
        while time.monotonic() < until:
            seeder.tick()
            done += leecher.tick()
            leecher.handles[key].connect_peer(("127.0.0.1", seeder.session.listen_port()))
            if leecher.snapshot()[0].finished and done:
                break
            time.sleep(.2)
        item = leecher.snapshot()[0]
        self.assertTrue(item.finished, (item.state, item.progress, item.error))
        # «Готово» приходит раньше, чем всё легло на диск: просим движок дописать и ждём (на CI Windows это долго)
        leecher.handles[key].flush_cache()

        def got(name):
            path = Path(out, "Папка", name)
            return path.read_bytes() if path.is_file() else b""

        until = time.monotonic() + 120
        while time.monotonic() < until and any(got(name) != body for name, body in data.items()):
            seeder.tick()
            leecher.tick()
            time.sleep(.2)
        for name, body in data.items():
            have = got(name)
            wrong = sum(x != y for x, y in zip(have, body))
            self.assertTrue(have == body, f"{name}: на диске {len(have)} из {len(body)} байт, не совпало {wrong}")
        self.assertEqual(done, ["Папка"])
        self.assertEqual(len(leecher.files(key)), 2)
        leecher.pause(key)
        time.sleep(.3)
        self.assertEqual(leecher.snapshot()[0].state, "Пауза")
        leecher.set("down_limit", 500)
        leecher.shutdown()
        again = engine.Engine(os.path.join(self.root, "l"), QUIET)
        self.assertEqual(again.config["down_limit"], 500)
        self.assertEqual(list(again.handles), [key])
        time.sleep(.5)
        self.assertTrue(again.snapshot()[0].paused)
        again.remove(key, with_files=True)
        until = time.monotonic() + 10
        while os.path.exists(os.path.join(out, "Папка", "a.bin")) and time.monotonic() < until:
            time.sleep(.1)
        self.assertFalse(os.path.exists(os.path.join(out, "Папка", "a.bin")))
        self.assertFalse([f for f in os.listdir(os.path.join(self.root, "l"))
                          if f.endswith(".resume")])
        again.shutdown()
        seeder.shutdown()


if __name__ == "__main__":
    unittest.main()
