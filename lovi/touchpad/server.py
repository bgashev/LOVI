"""Маленький сервер тачпада: страница для телефона и WebSocket с жестами.

Доступ по случайному адресу из QR-кода, и каждое новое устройство надо разрешить на компьютере."""
import base64
import hashlib
import json
import math
import secrets
import socket
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ..bridge import device_of

MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
LIMIT = 64 * 1024  # самое большое сообщение телефона
PAGE = Path(__file__).with_name("page.html")
DEFAULTS = {"speed": 1.4, "accel": True, "scroll": 1.0, "natural": True,
            "haptic": True, "three": True, "pinch": True}


class Glide:
    """Телефон присылает движение порциями ~60 раз в секунду, да ещё неровно из-за Wi-Fi.
    Раздаём каждую порцию мелкими шагами 250 раз в секунду: курсор идёт плавно.
    Первый шаг — сразу, остаток расходится за несколько тактов (~12 мс)."""
    STEP = .004

    def __init__(self, move):
        self.move = move
        self.left = [0.0, 0.0]
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.closed = False
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def push(self, dx, dy):
        with self.lock:
            self.left[0] += dx
            self.left[1] += dy
            self._step()
        self.wake.set()

    def _step(self):
        x, y = self.left
        if abs(x) > 4 or abs(y) > 4:  # мелкое делить незачем
            x, y = x * .45, y * .45
        if x or y:
            self.left[0] -= x
            self.left[1] -= y
            self.move(x, y)

    def flush(self):
        """Перед нажатием: курсор должен уже стоять там, куда его вели."""
        with self.lock:
            x, y = self.left
            self.left = [0.0, 0.0]
            if x or y:
                self.move(x, y)

    def clear(self):
        with self.lock:
            self.left = [0.0, 0.0]

    def close(self):
        self.closed = True
        self.wake.set()
        self.thread.join(1)

    def run(self):
        while not self.closed:
            self.wake.wait()
            self.wake.clear()
            while not self.closed:
                time.sleep(self.STEP)
                with self.lock:
                    if not any(self.left):
                        break
                    self._step()


def clean_settings(value, base=DEFAULTS):
    """Только известные настройки и только в разумных пределах."""
    result = dict(base)
    for name, default in DEFAULTS.items():
        got = value.get(name) if isinstance(value, dict) else None
        if isinstance(default, bool):
            if isinstance(got, bool):
                result[name] = got
        elif isinstance(got, (int, float)) and not isinstance(got, bool) and math.isfinite(got):
            result[name] = min(4.0, max(.3, float(got)))
    return result


def number(value, limit=2000.0):
    if isinstance(value, (int, float)) and math.isfinite(value):
        return min(limit, max(-limit, float(value)))
    return 0.0


def frame(data: bytes, opcode=1) -> bytes:
    size = len(data)
    if size < 126:
        head = struct.pack("!BB", 0x80 | opcode, size)
    elif size < 65536:
        head = struct.pack("!BBH", 0x80 | opcode, 126, size)
    else:
        head = struct.pack("!BBQ", 0x80 | opcode, 127, size)
    return head + data


def read_frame(stream):
    """(код, данные) очередного кадра или None, если соединение кончилось."""
    def exact(count):
        data = stream.read(count)
        if data is None or len(data) < count:
            raise ConnectionError
        return data

    first, second = exact(2)
    size = second & 0x7F
    if size == 126:
        size = struct.unpack("!H", exact(2))[0]
    elif size == 127:
        size = struct.unpack("!Q", exact(8))[0]
    if size > LIMIT or not second & 0x80 or not first & 0x80:
        raise ConnectionError  # части сообщений телефону не нужны
    mask = exact(4)
    data = exact(size)
    return first & 0x0F, bytes(b ^ mask[i % 4] for i, b in enumerate(data))


class Client:
    def __init__(self, handler, name, key):
        self.handler, self.name, self.key = handler, name, key
        self.lock = threading.Lock()
        self.state = "wait"  # wait → ok

    def send(self, value, opcode=1):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        try:
            with self.lock:
                self.handler.connection.sendall(frame(data, opcode))
        except OSError:
            pass

    def drop(self):
        try:
            self.handler.connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class Hub:
    def __init__(self, mouse, host="127.0.0.1", settings=None, port=0):
        self.mouse = mouse
        self.host = host
        self.settings = clean_settings(settings or {})
        self.token = secrets.token_urlsafe(9)
        self.accent = "#ff5c39"  # цвет программы: страницу телефона красим им же
        self.lock = threading.RLock()
        self.approved = set()
        self.active = None
        self.asking = None
        self.used = time.monotonic()
        self.changed = 0  # растёт, когда телефон поменял настройки
        self.glide = Glide(lambda x, y: self.mouse.move(x, y))
        self.server = _Server((host, port), _Handler)
        self.server.hub = self
        self.port = self.server.server_address[1]
        self.url = f"http://{host}:{self.port}/{self.token}/"
        threading.Thread(target=self.server.serve_forever, args=(.2,), daemon=True).start()

    # --- из окна программы ------------------------------------------------------------
    def answer(self, yes):
        with self.lock:
            client, self.asking = self.asking, None
            if not client:
                return
            if not yes:
                client.send({"t": "no"})
                client.drop()
                return
            self.approved.add(client.key)
            self._take(client)

    def apply(self, settings):
        with self.lock:
            self.settings = clean_settings(settings, self.settings)
            if self.active:
                self.active.send({"t": "settings", "settings": self.settings})

    def kick(self):
        with self.lock:
            if self.active:
                self.approved.discard(self.active.key)
                self.active.send({"t": "no"})
                self.active.drop()

    def stop(self):
        with self.lock:
            for client in (self.active, self.asking):
                if client:
                    client.send({"t": "off"})
                    client.drop()
            self.active = self.asking = None
        self.glide.close()
        self.mouse.release()
        self.server.shutdown()
        self.server.server_close()

    # --- из соединения ----------------------------------------------------------------
    def _take(self, client):
        if self.active and self.active is not client:
            self.glide.clear()
            self.mouse.release()
            self.active.send({"t": "busy"})
            self.active.drop()
        self.active = client
        client.state = "ok"
        self.used = time.monotonic()
        client.send({"t": "ok", "settings": self.settings})

    def hello(self, client):
        with self.lock:
            if client.key in self.approved:
                return self._take(client)
            if self.asking and self.asking is not client:
                self.asking.drop()
            self.asking = client
            client.send({"t": "wait"})

    def gone(self, client):
        with self.lock:
            if client is self.active:
                self.active = None
                self.glide.clear()
                self.mouse.release()
            if client is self.asking:
                self.asking = None

    def handle(self, client, message):
        kind = message.get("t")
        if client is not self.active or client.state != "ok":
            return
        self.used = time.monotonic()
        mouse = self.mouse
        if kind == "m":
            self.glide.push(number(message.get("x")), number(message.get("y")))
            return
        self.glide.flush()
        if kind == "s":
            mouse.scroll(number(message.get("x")), number(message.get("y")))
        elif kind == "c":
            if message.get("b") in ("left", "right", "middle"):
                mouse.click(message["b"], int(number(message.get("n"), 3) or 1))
        elif kind == "b":
            mouse.button(message.get("b"), message.get("d") is True)
        elif kind == "a":
            mouse.action(str(message.get("a")))
        elif kind == "k":
            mouse.key(str(message.get("k")))
        elif kind == "media":
            mouse.media(str(message.get("a")))
        elif kind == "text":
            mouse.text(str(message.get("v", ""))[:2000])
        elif kind == "set":
            self.settings = clean_settings(message.get("settings"), self.settings)
            self.changed += 1


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def handle_error(self, request, client_address):
        pass


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 40  # телефон шлёт «я тут» каждые несколько секунд

    def log_message(self, *_):
        pass

    def reply(self, code, data=b"", kind="text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True

    def do_GET(self):
        hub = self.server.hub
        parts = self.path.split("?")[0].split("/")
        if len(parts) < 2 or not secrets.compare_digest(parts[1].encode(), hub.token.encode()):
            return self.reply(404)
        rest = "/".join(parts[2:])
        if rest == "" and self.path.split("?")[0].endswith("/"):
            page = PAGE.read_bytes().replace(b"__AC__", hub.accent.encode())
            return self.reply(200, page, "text/html")
        if rest != "ws" or self.headers.get("Upgrade", "").lower() != "websocket":
            return self.reply(404)
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{self.headers.get('Host')}":
            return self.reply(403)  # чужая страница в браузере управлять не сможет
        accept = base64.b64encode(hashlib.sha1(
            (self.headers.get("Sec-WebSocket-Key", "") + MAGIC).encode()).digest()).decode()
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", accept)
        self.end_headers()
        self.close_connection = True
        self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.talk(hub)

    def talk(self, hub):
        client = None
        try:
            while True:
                code, data = read_frame(self.rfile)
                if code == 8:
                    break
                if code == 9:
                    if client:
                        client.send(data, 10)
                    continue
                if code != 1:
                    continue
                message = json.loads(data)
                if not isinstance(message, dict):
                    break
                if message.get("t") == "hello" and client is None:
                    title, _ = device_of(self.headers.get("User-Agent", ""),
                                         message.get("touch") is True)
                    client = Client(self, title, str(message.get("id", ""))[:64])
                    if not client.key:
                        break
                    hub.hello(client)
                elif message.get("t") == "ping":
                    if client:
                        client.send({"t": "pong"})
                elif client:
                    hub.handle(client, message)
        except (OSError, ValueError, ConnectionError):
            pass
        finally:
            if client:
                hub.gone(client)
