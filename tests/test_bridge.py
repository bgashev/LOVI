import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from lovi import bridge


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.song = os.path.join(self.folder, "Припев (минус).mp3")
        self.data = os.urandom(700_000)
        with open(self.song, "wb") as f:
            f.write(self.data)
        self.hub = bridge.Hub(os.path.join(self.folder, "С телефона"))
        self.addCleanup(self.hub.close)
        self.assertEqual(self.hub.add([self.song, self.song, "нет такого"]), 1)
        self.key = self.hub.shared[0]["id"]
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def get(self, path, headers=None, data=None, url=None):
        request = urllib.request.Request((url or self.hub.url) + path, data, headers or {})
        try:
            with self.opener.open(request, timeout=10) as answer:
                return answer.status, answer.headers, answer.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers, error.read()

    def settle(self, ready):
        end = time.time() + 5
        while not ready() and time.time() < end:
            time.sleep(.02)
        self.assertTrue(ready())

    def test_page_and_list(self):
        status, _, body = self.get("", {"User-Agent": "Mozilla/5.0 (iPhone)"})
        self.assertEqual(status, 200)
        self.assertIn("LOVI", body.decode())
        files = json.loads(self.get("list")[2])["files"]
        self.assertEqual([f["name"] for f in files], ["Припев (минус).mp3"])
        self.assertNotIn("path", files[0])

    def test_only_the_secret_address_works(self):
        wrong = self.hub.url.replace(self.hub.token, "x" * len(self.hub.token))
        self.assertEqual(self.get("list", url=wrong)[0], 404)
        self.assertEqual(self.get("list", {"Host": "evil.example"})[0], 404)
        self.assertEqual(self.get("file/../../etc/passwd")[0], 404)
        self.assertEqual(self.get("file/abc")[0], 404)
        self.assertEqual(self.hub.snapshot()["phone"] and 1, 1)

    def test_download_whole_and_pieces(self):
        status, headers, body = self.get("file/" + self.key, {"Range": "bytes=0-1"})
        self.assertEqual((status, body), (206, self.data[:2]))
        self.assertFalse(self.hub.shared[0]["done"])
        self.assertEqual(self.get("file/" + self.key, {"Range": "bytes=-2"})[2], self.data[-2:])
        self.assertFalse(self.hub.shared[0]["done"])
        status, headers, body = self.get("file/" + self.key)
        self.assertEqual((status, body), (200, self.data))
        self.assertIn("attachment", headers["Content-Disposition"])
        self.settle(lambda: self.hub.shared[0]["done"] and not self.hub.busy)

    def test_archive(self):
        body = self.get("all.zip")[2]
        with zipfile.ZipFile(io.BytesIO(body)) as box:
            self.assertIsNone(box.testzip())
            self.assertEqual(box.read("Припев (минус).mp3"), self.data)

    def test_upload_never_overwrites_or_escapes(self):
        for _ in range(2):
            status = self.get("upload?name=..%2F..%2F" + urllib.parse.quote("секрет") + "%3F.jpg", data=b"photo")[0]
            self.assertEqual(status, 200)
        names = sorted(os.listdir(self.hub.folder))
        self.assertEqual(names, ["секрет (2).jpg", "секрет.jpg"])
        self.assertTrue(all(i["done"] for i in self.hub.received))

    def test_names(self):
        self.assertEqual(bridge.safe_name("C:\\a\\con.txt"), "_con.txt")
        self.assertEqual(bridge.safe_name("..."), "С телефона")
        self.assertLessEqual(len(bridge.safe_name("а" * 500 + ".mp4")), 124)

    def test_no_space(self):
        old = bridge.SPARE
        bridge.SPARE = 10 ** 18
        self.addCleanup(setattr, bridge, "SPARE", old)
        self.assertEqual(self.get("upload?name=a.jpg", data=b"1")[0], 507)

    def test_code_burns(self):
        self.hub.deadline = time.monotonic() - 1
        self.assertEqual(self.get("list")[0], 404)

    def test_addresses_order(self):
        self.assertEqual(bridge.rank(["127.0.0.1", "100.64.0.2", "10.1.1.1", "192.168.0.7",
                                      "169.254.1.1", "10.1.1.1"]),
                         ["192.168.0.7", "10.1.1.1", "100.64.0.2"])


class Firewall(unittest.TestCase):
    def test_rule_is_narrow_and_asks_rights(self):
        seen = []
        program = r"C:\Users\Влад\LOVI\LOVI.exe"
        self.assertTrue(bridge.allow_in_firewall(program, lambda *a: seen.append(a) or 42))
        command = seen[0][3]
        self.assertEqual(seen[0][1], "runas")
        self.assertIn(f'program="{program}"', command)
        self.assertIn("remoteip=localsubnet", command)
        self.assertLess(command.index("delete rule"), command.index("add rule"))
        self.assertFalse(bridge.allow_in_firewall(program, lambda *a: 5))

    def test_virtualbox_goes_last(self):
        self.assertEqual(bridge.rank(["192.168.56.1", "10.0.0.2"])[0], "10.0.0.2")


class Thumb(unittest.TestCase):
    def test_small_jpeg_or_nothing(self):
        import io
        import tempfile
        from PIL import Image
        with tempfile.TemporaryDirectory() as folder:
            good, bad = os.path.join(folder, "a.png"), os.path.join(folder, "b.jpg")
            Image.new("RGBA", (900, 600), (255, 0, 0, 128)).save(good)
            with open(bad, "wb") as f:
                f.write(b"not a picture")
            small = Image.open(io.BytesIO(bridge.thumbnail(good)))
            self.assertEqual((small.format, small.size), ("JPEG", (168, 112)))
            self.assertIsNone(bridge.thumbnail(bad))


class Device(unittest.TestCase):
    def test_names_from_agent(self):
        iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) Version/18.5 Safari/604.1"
        self.assertEqual(bridge.device_of(iphone), ("iPhone", "Safari"))
        samsung = "Mozilla/5.0 (Linux; Android 13; SM-G991B) SamsungBrowser/25 Chrome/121 Safari"
        self.assertEqual(bridge.device_of(samsung), ("Samsung SM-G991B", "Samsung Internet"))
        short = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit Chrome/140 Mobile Safari"
        self.assertEqual(bridge.device_of(short), ("Android", "Chrome"))
        mac = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/18.5 Safari/605.1"
        win = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140 Safari/537.36"
        tab = "Mozilla/5.0 (Linux; Android 14; SM-X700) Chrome/140 Safari"
        self.assertEqual(bridge.device_of(mac), ("Mac", "Safari"))
        self.assertEqual(bridge.device_of(mac, True), ("iPad", "Safari"))
        self.assertEqual([bridge.type_of(a) for a in (iphone, short, tab, mac, win)],
                         ["phone", "phone", "tablet", "computer", "computer"])
        self.assertEqual(bridge.type_of(mac, True), "tablet")


if __name__ == "__main__":
    unittest.main()
