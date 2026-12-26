"""Телефон без предупреждения: страница с «сайта», своё рукопожатие, прямая дорога и настоящая камера-заглушка."""
import asyncio
import functools
import http.server
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import unittest.mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LOVI_DATA", tempfile.mkdtemp())
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "") + " --use-fake-device-for-media-stream --use-fake-ui-for-media-stream --autoplay-policy=no-user-gesture-required"
if hasattr(os, "geteuid") and os.geteuid() == 0:
    os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"
from PySide6.QtCore import QCoreApplication, Qt, QUrl
QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
import tools_phone
from lovi import bridge
from lovi.phonecam import pipe, server


class Exchange:
    """Место встречи: как Realtime, только своё. Помнит всё, что через него прошло."""

    def __init__(self):
        import websockets
        self.said, self.rooms, self.loop = [], {}, asyncio.new_event_loop()

        async def talk(ws):
            topic = None
            try:
                async for text in ws:
                    self.said.append(text)
                    m = json.loads(text)
                    if m["event"] == "phx_join":
                        topic = m["topic"]
                        self.rooms.setdefault(topic, set()).add(ws)
                        await ws.send(json.dumps({"topic": topic, "event": "phx_reply", "ref": m["ref"], "payload": {"status": "ok"}}))
                    elif m["event"] == "broadcast":
                        for other in self.rooms[m["topic"]] - {ws}:
                            await other.send(json.dumps({"topic": m["topic"], "event": "broadcast", "payload": m["payload"]}))
            finally:
                self.rooms.get(topic, set()).discard(ws)

        async def up():
            self.server = await websockets.serve(talk, "127.0.0.1", 0)
            self.port = self.server.sockets[0].getsockname()[1]
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        asyncio.run_coroutine_threadsafe(up(), self.loop).result(5)


def spin(seconds, till=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not till():
        app.processEvents()
        time.sleep(.005)
    return till()


@unittest.skipUnless(bridge.addresses(), "нет сети")
class Road(unittest.TestCase):
    def setUp(self):
        try:
            self.exchange = Exchange()
        except ImportError:
            self.skipTest("нет websockets")
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)
        tools_phone.build(self.home, f"ws://127.0.0.1:{self.exchange.port}")
        quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *_: None})
        self.site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quiet, directory=self.home))
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.addCleanup(self.site.shutdown)

    def phone(self, url):
        profile = QWebEngineProfile(app)
        page = QWebEnginePage(profile, app)
        if hasattr(page, "permissionRequested"):
            page.permissionRequested.connect(lambda ask: ask.grant())
        self.words = []
        page.javaScriptConsoleMessage = lambda *a: self.words.append(a[1])
        view = QWebEngineView()
        view.setPage(page)
        view.resize(390, 780)
        view.show()
        self.loaded = []
        page.loadFinished.connect(self.loaded.append)
        page.load(QUrl(url))
        self.addCleanup(view.deleteLater)
        return page, view

    def js(self, page, code):
        got = []
        page.runJavaScript(code, got.append)
        spin(3, lambda: got)
        return got[0] if got else None

    def test_camera_and_sound_come_directly(self):
        frames, sound = [], []
        hub = server.Hub("127.0.0.1", {"mode": "both"}, frames.append, lambda pcm, rate: sound.append(len(pcm)))
        hub.accent = "#9391ff"
        self.addCleanup(hub.stop)
        road = pipe.Pipe(hub, bridge.addresses(), "cam", signal=f"ws://127.0.0.1:{self.exchange.port}", site=f"http://127.0.0.1:{self.site.server_address[1]}/phone/")
        self.assertTrue(spin(12, lambda: road.state == "ready"), road.state)
        page, view = self.phone(road.url)
        self.assertTrue(spin(10, lambda: self.loaded))
        self.assertEqual(self.js(page, "getComputedStyle(document.documentElement).getPropertyValue('--ac')"), "#9391ff")
        page.runJavaScript("document.getElementById('start').click()")
        self.assertTrue(spin(20, lambda: hub.asking), (self.words, road.state, self.js(page, "document.getElementById('state').textContent")))
        self.assertEqual(road.state, "live")
        hub.answer(True)
        self.assertTrue(spin(20, lambda: len(frames) > 20 and len(sound) > 20), (len(frames), len(sound), self.words))
        self.assertTrue(all(f[:2] == b"\xff\xd8" for f in frames))
        # через чужой сервер прошло только закрытое рукопожатие
        for text in self.exchange.said:
            self.assertNotIn("candidate", text)
            self.assertNotIn(road.secret, text)
        self.assertLess(len(self.exchange.said), 14)
        hub.kick()
        self.assertTrue(spin(5, lambda: "отключил" in (self.js(page, "document.getElementById('state').textContent") or "")))
        road.stop()

    def test_big_photo_and_other_key(self):
        photos = []
        from lovi.omr.session import PAGE, PHOTO
        hub = server.Hub("127.0.0.1", {"mode": "video"}, lambda _: None, photo=photos.append, page=PAGE, limit=PHOTO, heard=lambda _: None)
        self.addCleanup(hub.stop)
        road = pipe.Pipe(hub, bridge.addresses(), "notes", signal=f"ws://127.0.0.1:{self.exchange.port}", site=f"http://127.0.0.1:{self.site.server_address[1]}/phone/")
        self.assertTrue(spin(12, lambda: road.state == "ready"), road.state)
        page, view = self.phone(road.url)
        self.assertTrue(spin(10, lambda: self.loaded))
        page.runJavaScript("""window.sock = LOVI.socket('ws?id=abcdefgh'); sock.onopen = () => sock.send(JSON.stringify({t:'hello', id:'abcdefgh', touch:true}));
            setInterval(() => sock.send('{"t":"ping"}'), 200); sock.onmessage = e => { if (JSON.parse(e.data).t === 'ok') { const a = new Uint8Array(9000001); for (let k = 0; k < a.length; k += 997) a[k] = k % 251; a[0] = 3; a[1] = 255; a[2] = 216; window.t0 = performance.now(); sock.send(a); } }; 0""")
        self.assertTrue(spin(20, lambda: hub.asking), self.words)
        hub.answer(True)
        began = time.monotonic()
        self.assertTrue(spin(30, lambda: photos), self.words)
        print("снимок 9 МБ за", round(time.monotonic() - began, 2), "с")
        self.assertEqual(len(photos[0]), 9000000)
        self.assertTrue(all(photos[0][k - 1] == k % 251 for k in range(997, 9000001, 99700)))
        # чужой код: в комнату не попасть и ответа не получить
        page.runJavaScript("window.bad = LoviPipe.phone({url:'ws://127.0.0.1:%d', secret:'совсем другой ключ'}).socket('ws?id=zzzzzzzz'); bad.onclose = s => window.badwhy = s.why; 0" % self.exchange.port)
        spin(16, lambda: self.js(page, "window.badwhy"))
        self.assertEqual(self.js(page, "window.badwhy"), "far")
        road.stop()

    def test_no_internet_is_off(self):
        hub = server.Hub("127.0.0.1", {"mode": "video"})
        self.addCleanup(hub.stop)
        with unittest.mock.patch.object(pipe, "WAIT", 1500):
            road = pipe.Pipe(hub, bridge.addresses(), "scan", signal="ws://127.0.0.1:9", site="http://127.0.0.1:9/")
        self.assertTrue(spin(6, lambda: road.state == "off"))
        road.stop()


if __name__ == "__main__":
    unittest.main()
