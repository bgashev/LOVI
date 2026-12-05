"""Magnet: сначала список файлов, потом выбор. Две раздачи на localhost, без интернета."""
import os
import shutil
import tempfile
import time
import unittest

try:
    import libtorrent as lt

    from lovi.torrent import engine
except ImportError:
    engine = None

LOCAL = {"listen_interfaces": "127.0.0.1:0", "enable_dht": False, "enable_lsd": False,
         "enable_upnp": False, "enable_natpmp": False, "dht_bootstrap_nodes": "",
         "allow_multiple_connections_per_ip": True}


@unittest.skipIf(engine is None, "нет libtorrent")
class Peek(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        source = os.path.join(self.root, "seed", "pack")
        os.makedirs(os.path.join(source, "inner"))
        for name, size in (("a.bin", 300_000), (os.path.join("inner", "b.bin"), 200_000)):
            with open(os.path.join(source, name), "wb") as file:
                file.write(os.urandom(size))
        file = engine.create(source, os.path.join(self.root, "pack.torrent"))
        params = engine.parse(file)
        self.magnet = lt.make_magnet_uri(params.ti)
        self.seeder = engine.Engine(os.path.join(self.root, "e1"), LOCAL)
        self.key = self.seeder.add(params, os.path.join(self.root, "seed"))
        self.leecher = engine.Engine(os.path.join(self.root, "e2"), LOCAL)
        self.out = os.path.join(self.root, "out")

    def tearDown(self):
        self.seeder.shutdown(1)
        self.leecher.shutdown(1)
        shutil.rmtree(self.root, ignore_errors=True)

    def wait(self, ready, handle=None):
        end = time.time() + 30
        while time.time() < end:
            if handle is not None:
                handle.connect_peer(("127.0.0.1", self.seeder.session.listen_port()))
            self.leecher.tick()
            if ready():
                return True
            time.sleep(.2)
        return False

    def got(self, name):
        path = os.path.join(self.out, "pack", name)
        return os.path.getsize(path) if os.path.isfile(path) else 0

    def test_list_first_then_chosen_file_only(self):
        handle, spare = self.leecher.peek(self.magnet)
        self.assertTrue(self.wait(lambda: handle.torrent_file() is not None, handle))
        ti, _, files, _ = self.leecher.peeked(handle)
        self.assertEqual(self.leecher.handles, {})
        self.leecher.unpeek(handle, spare)
        params = engine.parse(self.magnet)
        params.ti = ti
        priorities = [4 if path.endswith("a.bin") else 0 for path, _ in files]
        key = self.leecher.add(params, self.out, priorities)
        added = self.leecher.handles[key]
        self.assertTrue(self.wait(lambda: added.status().is_finished, added))
        # «готово» приходит раньше, чем Windows допишет последний кусок на диск
        self.wait(lambda: self.got("a.bin") == 300_000)
        self.assertEqual(self.got("a.bin"), 300_000)
        self.assertEqual(self.got(os.path.join("inner", "b.bin")), 0)

    def test_without_list_waits_for_choice(self):
        key = self.leecher.add(engine.parse(self.magnet), self.out, hold=True)
        handle = self.leecher.handles[key]
        self.assertTrue(self.wait(lambda: handle.torrent_file() is not None, handle))
        time.sleep(1)
        item = self.leecher.snapshot()[0]
        self.assertTrue(item.held)
        self.assertEqual(handle.status().total_payload_download, 0)
        _, _, files, _ = self.leecher.peeked(handle)
        self.leecher.release(key, [4] * len(files), self.out)
        self.assertTrue(self.wait(lambda: handle.status().is_seeding, handle))
        self.assertFalse(self.leecher.snapshot()[0].held)


if __name__ == "__main__":
    unittest.main()
