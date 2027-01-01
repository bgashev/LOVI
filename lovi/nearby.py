"""«Мост» между компьютерами: LOVI в одной сети находят друг друга и передают файлы напрямую.

Поиск — короткие широковещательные UDP-сигналы, передача — маленький HTTP на самом компьютере.
Ничего не принимается, пока человек не нажал «Принять». Интернет не участвует; шифрования нет,
поэтому это для своей сети.
"""
import http.client
import ipaddress
import json
import os
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler

from . import __version__, bridge

PORT = 47654          # сюда слушаем сигналы соседей
BEAT = 2.0            # как часто подаём свой
FORGET = 7.0          # молчит столько — ушёл
ANSWER = 60.0         # сколько ждём «Принять»
IDLE = 600.0          # разрешение на приём гаснет без передачи
MAX_FILES, MAX_BODY, CHUNK = 500, 256 * 1024, 256 * 1024


class Refused(Exception):
    """Получатель отказался, занят или пропал."""


def local(ip):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return address.is_private or address.is_loopback or address.is_link_local


def system():
    return "macOS" if sys.platform == "darwin" else "Windows" if os.name == "nt" else "Linux"


class Service:
    """Виден соседям, пока запущен. ask(offer) зовётся из рабочего потока и ждёт ответа."""

    def __init__(self, name, ident, folder, ask, arrived=lambda paths, name: None, port=PORT):
        self.name, self.ident, self.folder = name[:60] or "Компьютер", ident, folder
        self.ask, self.arrived, self.port = ask, arrived, port
        self.lock = threading.Lock()
        self.seen = {}      # id → {name, os, ip, port, at}
        self.grants = {}    # токен → {files, name, left, made, at}
        self.asking = False
        self.server = self.radio = None
        self.stop_flag = threading.Event()

    # --- включение ---
    @property
    def running(self):
        return self.server is not None

    def start(self):
        if self.running:
            return
        self.stop_flag = threading.Event()
        self.server = bridge._Server(("0.0.0.0", 0), _Handler)
        self.server.service = self
        radio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        radio.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        radio.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            radio.bind(("0.0.0.0", self.port))
        except OSError:  # порт занят: нас увидят, а мы соседей — нет
            pass
        radio.settimeout(.5)
        self.radio = radio
        for job in (self.server.serve_forever, self.beacon, self.listen):
            threading.Thread(target=job, daemon=True).start()

    def stop(self):
        if not self.running:
            return
        self.stop_flag.set()
        server, self.server = self.server, None
        server.cut()
        server.shutdown()
        server.server_close()
        self.radio.close()
        with self.lock:
            self.seen.clear()
            self.grants.clear()

    # --- поиск ---
    def hello(self):
        return json.dumps({"app": "lovi", "v": 1, "id": self.ident, "name": self.name,
                           "os": system(), "port": self.server.server_address[1], "ver": __version__}).encode()

    def beacon(self):
        radio, flag = self.radio, self.stop_flag
        while not flag.is_set():
            targets = {"255.255.255.255"}
            targets |= {ip.rsplit(".", 1)[0] + ".255" for ip in bridge.addresses()}
            for target in targets:
                try:
                    radio.sendto(self.hello(), (target, self.port))
                except (OSError, AttributeError):
                    pass
            flag.wait(BEAT)

    def listen(self):
        radio, flag = self.radio, self.stop_flag
        while not flag.is_set():
            try:
                data, (ip, _) = radio.recvfrom(2048)
            except socket.timeout:
                continue
            except OSError:
                if flag.is_set():
                    return
                flag.wait(.5)
                continue
            self.heard(data, ip)

    def heard(self, data, ip):
        try:
            said = json.loads(data)
            ident, port = str(said["id"])[:40], int(said["port"])
            if said.get("app") != "lovi" or ident == self.ident or not local(ip) or not 0 < port < 65536:
                return
        except (ValueError, KeyError, TypeError):
            return
        with self.lock:
            if ident in self.seen or len(self.seen) < 32:
                self.seen[ident] = {"id": ident, "name": str(said.get("name", ""))[:60] or ip,
                                    "os": str(said.get("os", ""))[:12], "ip": ip, "port": port, "ver": str(said.get("ver", ""))[:16],
                                    "at": time.monotonic()}

    def peers(self):
        now = time.monotonic()
        with self.lock:
            self.seen = {k: v for k, v in self.seen.items() if now - v["at"] < FORGET}
            return sorted(self.seen.values(), key=lambda p: p["name"].lower())

    # --- приём ---
    def offer(self, body, ip):
        """Спросить человека. Возвращает токен или None."""
        files = [{"name": bridge.safe_name(f["name"]), "size": int(f["size"])} for f in body["files"]]
        if not files or len(files) > MAX_FILES or any(f["size"] < 0 for f in files):
            raise ValueError("файлы")
        os.makedirs(self.folder, exist_ok=True)
        if sum(f["size"] for f in files) > _free(self.folder):
            raise Refused("у получателя не хватает места")
        with self.lock:
            if self.asking:
                raise Refused("получатель занят другим запросом")
            self.asking = True
        try:
            name = str(body.get("name", ""))[:60] or ip
            if not self.ask({"name": name, "ip": ip, "files": files}):
                return None
        finally:
            self.asking = False
        token = secrets.token_urlsafe(24)
        with self.lock:
            self.grants[token] = {"files": files, "name": name, "left": set(range(len(files))),
                                  "made": [], "at": time.monotonic()}
        return token

    def grant(self, token, index):
        now = time.monotonic()
        with self.lock:
            self.grants = {k: v for k, v in self.grants.items() if now - v["at"] < IDLE}
            found = self.grants.get(token)
            if not found or index not in found["left"]:
                return None
            found["left"].discard(index)  # каждый файл принимается один раз
            found["at"] = now
            return found

    def receive(self, grant, index, stream, length):
        item = grant["files"][index]
        if length != item["size"]:
            raise ValueError("размер")
        draft = os.path.join(self.folder, f".{secrets.token_hex(6)}.part")
        try:
            with open(draft, "wb") as out:
                left = length
                while left:
                    piece = stream.read(min(CHUNK, left))
                    if not piece or self.stop_flag.is_set():
                        raise OSError("оборвалось")
                    out.write(piece)
                    left -= len(piece)
                    grant["at"] = time.monotonic()
            target = bridge.free_path(self.folder, item["name"])
            os.replace(draft, target)
        finally:
            if os.path.exists(draft):
                os.remove(draft)  # только свой недописанный черновик
        grant["made"].append(str(target))
        if len(grant["made"]) == len(grant["files"]):
            self.arrived(list(grant["made"]), grant["name"])


def _free(folder):
    import shutil
    try:
        return shutil.disk_usage(folder).free
    except OSError:
        return float("inf")


class _Handler(BaseHTTPRequestHandler):
    server_version = "LOVI"
    sys_version = ""
    timeout = 90

    def log_message(self, *args):
        pass

    def reply(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        service = self.server.service
        ip = self.client_address[0]
        # свой заголовок не пускает сюда страницы из браузера
        if not local(ip) or self.headers.get("X-LOVI") != "1":
            return self.reply(403, {"error": "нельзя"})
        try:
            length = int(self.headers.get("Content-Length", -1))
            pieces = self.path.strip("/").split("/")
            if pieces == ["offer"] and 0 < length <= MAX_BODY:
                token = service.offer(json.loads(self.rfile.read(length)), ip)
                if not token:
                    return self.reply(403, {"error": "получатель отказался"})
                return self.reply(200, {"token": token})
            if pieces == ["own"] and 0 < length <= 64 * 1024:   # строка от моего же компьютера, см. devices
                own = getattr(service, "own", None)
                good = bool(own and own(self.rfile.read(length).decode("ascii", "ignore")))
                return self.reply(200 if good else 403, {"ok": good})
            if len(pieces) == 3 and pieces[0] == "file":
                index = int(pieces[2])
                grant = service.grant(pieces[1], index)
                if not grant:
                    return self.reply(403, {"error": "нет разрешения"})
                service.receive(grant, index, self.rfile, length)
                return self.reply(200, {"ok": True})
            self.reply(404, {"error": "не сюда"})
        except Refused as problem:
            self.reply(409, {"error": str(problem)})
        except (ValueError, KeyError, TypeError):
            self.reply(400, {"error": "непонятный запрос"})
        except OSError:
            self.close_connection = True


def _answer(connection):
    response = connection.getresponse()
    try:
        data = json.loads(response.read() or b"{}")
    except ValueError:
        data = {}
    if response.status != 200:
        raise Refused(data.get("error") or "получатель не принял")
    return data


def send(peer, paths, name, progress=lambda share: None, cancelled=lambda: False):
    """Предложить файлы соседу и, если он согласен, передать."""
    files = [{"name": os.path.basename(p), "size": os.path.getsize(p)} for p in paths]
    total = sum(f["size"] for f in files) or 1
    sent = 0
    connection = http.client.HTTPConnection(peer["ip"], peer["port"], timeout=ANSWER + 15)
    try:
        body = json.dumps({"name": name, "files": files}).encode()
        connection.request("POST", "/offer", body, {"X-LOVI": "1"})
        token = _answer(connection)["token"]
        for index, (path, item) in enumerate(zip(paths, files)):
            connection.close()
            connection.putrequest("POST", f"/file/{token}/{index}")
            connection.putheader("X-LOVI", "1")
            connection.putheader("Content-Length", str(item["size"]))
            connection.endheaders()
            with open(path, "rb") as source:
                left = item["size"]
                while left:
                    if cancelled():
                        raise Refused("отменено")
                    piece = source.read(min(CHUNK, left))
                    if not piece:
                        raise Refused("файл изменился во время отправки")
                    connection.send(piece)
                    left -= len(piece)
                    sent += len(piece)
                    progress(sent / total)
            _answer(connection)
        progress(1.0)
    except (OSError, http.client.HTTPException):
        raise Refused("связь прервалась")
    finally:
        connection.close()
