"""«Мост»: передача файлов между компьютером и другим устройством по одной сети Wi-Fi.

Маленький веб-сервер на самом компьютере. Доступ только по случайному адресу из QR-кода,
отдаются только те файлы, которые добавили в окне. Интернет не участвует.
"""
import html
import io
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

LIFE = 600                  # секунд без действий, потом код сгорает
LINKED = 6 * 3600           # телефон уже подключался: мост ждёт его долго
LIMIT = 8 * 1024 ** 3       # самый большой файл с телефона
SPARE = 200 * 1024 ** 2     # столько места на диске оставляем нетронутым
PIECE = 256 * 1024
FORBIDDEN = '<>:"/\\|?*'
RESERVED = {"con", "prn", "aux", "nul", *(f"{k}{n}" for k in ("com", "lpt") for n in range(1, 10))}
INLINE = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
          ".webp": "image/webp", ".mp4": "video/mp4", ".mov": "video/quicktime",
          ".m4v": "video/mp4", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav"}


class Names:
    """Адреса по имени компьютера. Windows иногда ищет их по пять секунд, поэтому спрашиваем в стороне и помним ответ:
    окно этого не ждёт, а главный адрес и так известен сразу."""
    FRESH = 60.0

    def __init__(self):
        self.known, self.asked, self.done, self.lock = [], -1e9, threading.Event(), threading.Lock()

    def ask(self):
        with self.lock:
            if time.monotonic() - self.asked < self.FRESH:
                return
            self.asked = time.monotonic()
        threading.Thread(target=self.look, daemon=True).start()

    def look(self):
        try:
            self.known = list(socket.gethostbyname_ex(socket.gethostname())[2])
        except OSError:
            self.known = []
        self.done.set()

    def get(self, patience):
        self.ask()
        self.done.wait(patience)
        return self.known


NAMES = Names()


def addresses():
    """Адреса компьютера в домашней сети, самый вероятный первым."""
    found = []
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:  # ничего не отправляется: система только выбирает, через какую сеть пошла бы
        probe.connect(("10.255.255.255", 1))
        found.append(probe.getsockname()[0])
    except OSError:
        pass
    finally:
        probe.close()
    found += NAMES.get(.06 if rank(found) else .8)              # главного адреса нет — подождём второго подольше
    return rank(found)


def rank(found):
    def order(ip):
        a, b = (int(x) for x in ip.split(".")[:2])
        if ip.startswith("192.168.56."):  # виртуальная сеть VirtualBox, телефона там нет
            return 4
        if a == 192 and b == 168:
            return 0
        if a == 10:
            return 1
        if a == 172 and 16 <= b <= 31:
            return 2
        return 3

    clean = [ip for ip in dict.fromkeys(found)
             if not ip.startswith(("127.", "0.", "169.254."))]
    return sorted(clean, key=order)  # сортировка устойчивая: выбор системы выше при равенстве


RULE = "LOVI Studio Bridge"


def firewall_command(program):
    """Команда для cmd: убрать запреты этой программе и впустить к ней домашнюю сеть."""
    rule = "netsh advfirewall firewall"
    return (f'{rule} delete rule name=all dir=in program="{program}" & '
            f'{rule} add rule name="{RULE}" dir=in action=allow program="{program}" '
            'protocol=TCP profile=any remoteip=localsubnet enable=yes & '
            f'{rule} add rule name="{RULE}" dir=in action=allow program="{program}" '
            'protocol=UDP profile=any remoteip=localsubnet enable=yes')


def allow_in_firewall(program=None, run=None):
    """Просит у Windows права и добавляет правило. False, если человек отказался."""
    if run is None:
        import ctypes
        run = ctypes.windll.shell32.ShellExecuteW
    command = "/c " + firewall_command(program or sys.executable)
    return int(run(None, "runas", "cmd.exe", command, None, 0)) > 32


def safe_name(name):
    name = str(name).replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(c for c in name if c.isprintable() and c not in FORBIDDEN).strip(" .")
    stem, ext = os.path.splitext(name)
    stem, ext = stem[:120].rstrip(" ."), ext[:16]
    if not stem:
        stem = "С телефона"
    if stem.split(".")[0].lower() in RESERVED:
        stem = "_" + stem
    return stem + ext


def free_path(folder, name):
    stem, ext = os.path.splitext(name)
    path, number = os.path.join(folder, name), 2
    while os.path.exists(path) or os.path.exists(path + ".part"):
        path = os.path.join(folder, f"{stem} ({number}){ext}")
        number += 1
    return path


PICTURES = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".heif", ".avif", ".bmp",
            ".tif", ".tiff")


def thumbnail(path, side=168):
    """Маленькое превью картинки в JPEG или None. Сам файл при этом не считается переданным."""
    try:
        from PIL import Image, ImageOps
        from . import pdfmaker  # noqa: F401  (учит Pillow открывать HEIC)
        with Image.open(path) as picture:
            picture.draft("RGB", (side, side))
            small = ImageOps.exif_transpose(picture)
            small.thumbnail((side, side))
            if small.mode != "RGB":
                flat = Image.new("RGB", small.size, "white")
                flat.paste(small, mask=small.convert("RGBA").getchannel("A"))
                small = flat
            out = io.BytesIO()
            small.save(out, "JPEG", quality=80)
        return out.getvalue()
    except Exception:  # битый или слишком большой файл: останется значок с расширением
        return None


def kind_of(agent, touch=False):
    """Как назвать того, кто подключился. touch: «Mac» с тачскрином, то есть iPad."""
    if touch and "Macintosh" in agent:
        return "iPad"
    for mark, title in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
                        ("Windows", "Windows-ПК"), ("Macintosh", "Mac"), ("CrOS", "Chromebook"),
                        ("Linux", "Linux-ПК")):
        if mark in agent:
            return title
    return "Устройство"


def type_of(agent, touch=False):
    """«phone», «tablet» или «computer»: какую картинку рисовать."""
    title = kind_of(agent, touch)
    if title == "iPad" or (title == "Android" and "Mobile" not in agent):
        return "tablet"
    return "computer" if title in ("Windows-ПК", "Mac", "Chromebook", "Linux-ПК") else "phone"


def device_of(agent, touch=False):
    """(название устройства, браузер): всё, что гость сам сообщает о себе."""
    title = kind_of(agent, touch)
    if title == "Android":
        found = re.search(r"Android [\d.]+; ([^;)]+?)(?: Build/[^;)]*)?[;)]", agent)
        model = found.group(1).strip() if found else ""
        if len(model) > 2 and model != "Mobile":  # новые Chrome вместо модели пишут «K»
            title = "Samsung " + model if model.startswith("SM-") else model
    for mark, name in (("SamsungBrowser", "Samsung Internet"), ("YaBrowser", "Яндекс Браузер"),
                       ("EdgiOS", "Edge"), ("EdgA", "Edge"), ("OPR", "Opera"),
                       ("FxiOS", "Firefox"), ("Firefox", "Firefox"), ("CriOS", "Chrome"),
                       ("Chrome", "Chrome"), ("Safari", "Safari")):
        if mark in agent:
            return title, name
    return title, ""


class Hub:
    """Состояние моста. Окно читает его снимком, потоки сервера меняют под замком."""

    def __init__(self, folder, host=None, life=LIFE):
        self.folder = folder
        self.life = life
        self.token = secrets.token_urlsafe(9)
        self.lock = threading.RLock()
        self.shared, self.received = [], []
        self.phone, self.seen = "", 0.0
        self.device = ("", "")
        self.kind = "phone"
        self.touching = set()  # agent-строки «Маков» с тачскрином: это iPad
        self.deadline = time.monotonic() + life
        self.closed = threading.Event()
        self.busy = 0
        self.server = _Server((host or "127.0.0.1", 0), _Handler)
        self.server.hub = self
        self.host = host or "127.0.0.1"
        self.port = self.server.server_address[1]
        self.url = f"http://{self.host}:{self.port}/{self.token}/"
        threading.Thread(target=self.server.serve_forever, args=(.2,), daemon=True).start()

    def add(self, paths):
        """Добавить файлы, которые телефон сможет забрать."""
        added = 0
        with self.lock:
            known = {item["path"] for item in self.shared}
            for path in paths:
                path = os.path.abspath(str(path))
                if path in known or not os.path.isfile(path):
                    continue
                known.add(path)
                self.shared.append({"id": secrets.token_hex(6), "path": path,
                                    "name": os.path.basename(path),
                                    "size": os.path.getsize(path), "sent": 0, "active": 0,
                                    "done": False})
                added += 1
            if added:
                self.touch()
        return added

    def remove(self, key):
        with self.lock:
            self.shared = [item for item in self.shared if item["id"] != key]

    def item(self, key):
        with self.lock:
            return next((item for item in self.shared if item["id"] == key), None)

    def touch(self):
        self.deadline = time.monotonic() + self.life

    def left(self):
        """Сколько секунд код ещё живёт."""
        if self.busy:
            self.touch()
        return max(0.0, self.deadline - time.monotonic())

    def snapshot(self):
        with self.lock:
            return {"shared": [dict(i) for i in self.shared],
                    "received": [dict(i) for i in self.received],
                    "phone": self.phone,
                    "device": self.device,
                    "kind": self.kind,
                    "online": bool(self.phone) and (time.monotonic() - self.seen < 6
                                                    or self.busy > 0)}

    def close(self):
        if self.closed.is_set():
            return
        self.closed.set()
        self.server.cut()

        def stop():
            self.server.shutdown()
            self.server.server_close()

        threading.Thread(target=stop, daemon=True).start()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, *args):
        self.open = set()
        super().__init__(*args)

    def server_bind(self):
        # HTTPServer здесь спрашивает у DNS своё имя; на Mac это до 35 секунд, и окно замирает
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address):
        self.open.add(request)
        super().process_request(request, client_address)

    def shutdown_request(self, request):
        self.open.discard(request)
        super().shutdown_request(request)

    def cut(self):
        """Оборвать идущие передачи: окно закрыли."""
        for request in list(self.open):
            try:
                request.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def handle_error(self, request, client_address):
        pass  # телефон оборвал соединение: это обычное дело


class _Handler(BaseHTTPRequestHandler):
    server_version = "LOVI"
    sys_version = ""
    timeout = 60

    def log_message(self, *args):
        pass

    def route(self):
        """Путь после секретной части или None, если стучатся не туда."""
        hub = self.server.hub
        parts = urlsplit(self.path)
        pieces = parts.path.split("/")
        if (hub.closed.is_set() or hub.left() <= 0 or len(pieces) < 3
                or self.headers.get("Host") != f"{hub.host}:{hub.port}"
                or not secrets.compare_digest(pieces[1].encode(), hub.token.encode())):
            self.answer(404, "text/plain; charset=utf-8",
                        "Код сгорел. Открой новый в LOVI Studio.".encode())
            return None
        with hub.lock:
            agent = self.headers.get("User-Agent", "")
            if hub.life >= LIFE:  # подключился: пока он заглядывает, мост не сгорит
                hub.life = LINKED
                hub.touch()
            if "touch=1" in parts.query:
                hub.touching.add(agent)
            touch = agent in hub.touching
            hub.phone = kind_of(agent, touch)
            hub.device = device_of(agent, touch)
            hub.kind = type_of(agent, touch)
            hub.seen = time.monotonic()
        return "/".join(pieces[2:]), parse_qs(parts.query)

    def answer(self, code, kind, body):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.guard()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def guard(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")

    def reply(self, data, code=200):
        self.answer(code, "application/json; charset=utf-8",
                    json.dumps(data, ensure_ascii=False).encode())

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        found = self.route()
        if not found:
            return
        path, query = found
        hub = self.server.hub
        if path == "":
            self.answer(200, "text/html; charset=utf-8", PAGE.encode())
        elif path == "list":
            state = hub.snapshot()
            self.reply({"files": [dict({k: i[k] for k in ("id", "name", "size", "done", "sent")},
                                       thumb=i["name"].lower().endswith(PICTURES))
                                  for i in state["shared"]]})
        elif path.startswith("thumb/") and hub.item(path[6:]):
            small = thumbnail(hub.item(path[6:])["path"])
            if small:
                self.answer(200, "image/jpeg", small)
            else:
                self.answer(404, "text/plain; charset=utf-8", b"")
        elif path.startswith("file/") and hub.item(path[5:]):
            self.send_file(hub.item(path[5:]), "view" in query)
        elif path == "all.zip":
            self.send_zip()
        else:
            self.answer(404, "text/plain; charset=utf-8", "Файла нет".encode())

    # --- с компьютера на телефон ---
    def span(self, size):
        """Кусок из заголовка Range: (начало, конец) или None, если нужен файл целиком."""
        text = self.headers.get("Range", "")
        if not text.startswith("bytes=") or "," in text or not size:
            return None
        first, _, last = text[6:].partition("-")
        try:
            if not first:
                start, end = max(size - int(last), 0), size - 1
            else:
                start, end = int(first), min(int(last), size - 1) if last else size - 1
        except ValueError:
            return None
        return (start, end) if 0 <= start <= end else None

    def send_file(self, item, view):
        hub = self.server.hub
        try:
            source = open(item["path"], "rb")
        except OSError:
            return self.answer(404, "text/plain; charset=utf-8", "Файл переместили".encode())
        with source:
            size = os.fstat(source.fileno()).st_size
            span = self.span(size)
            start, end = span or (0, size - 1)
            ext = os.path.splitext(item["name"])[1].lower()
            inline = view and ext in INLINE
            self.send_response(206 if span else 200)
            self.send_header("Content-Type",
                             INLINE.get(ext, "application/octet-stream") if inline
                             else "application/octet-stream")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Accept-Ranges", "bytes")
            if span:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Content-Disposition",
                             f"{'inline' if inline else 'attachment'}; "
                             f"filename*=UTF-8''{quote(item['name'])}")
            self.guard()
            self.end_headers()
            if self.command == "HEAD":
                return
            source.seek(start)
            with hub.lock:
                hub.busy += 1
                item["active"] += 1
            try:
                at = start
                while at <= end and not hub.closed.is_set():
                    piece = source.read(min(PIECE, end - at + 1))
                    if not piece:
                        break
                    self.wfile.write(piece)
                    at += len(piece)
                    with hub.lock:
                        item["sent"] = max(item["sent"], at)
                        # пробный запрос пары байтов с конца файла передачей не считается
                        if at >= size and (start == 0 or end - start > size // 2
                                           or item["sent"] - start >= size // 2):
                            item["done"] = True
            finally:
                with hub.lock:
                    hub.busy -= 1
                    item["active"] -= 1
                    hub.touch()

    def send_zip(self):
        hub = self.server.hub
        with hub.lock:
            items = [item for item in hub.shared if os.path.isfile(item["path"])]
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition", 'attachment; filename="LOVI.zip"')
        self.send_header("Connection", "close")  # длина заранее неизвестна
        self.guard()
        self.end_headers()
        self.close_connection = True
        if self.command == "HEAD":
            return
        with hub.lock:
            hub.busy += 1
        try:
            used = set()
            with zipfile.ZipFile(_Stream(self.wfile), "w", zipfile.ZIP_STORED) as box:
                for item in items:
                    name, number = item["name"], 2
                    while name.lower() in used:
                        stem, ext = os.path.splitext(item["name"])
                        name, number = f"{stem} ({number}){ext}", number + 1
                    used.add(name.lower())
                    info = zipfile.ZipInfo.from_file(item["path"], name,
                                                     strict_timestamps=False)
                    with open(item["path"], "rb") as source, \
                            box.open(info, "w", force_zip64=True) as target:
                        with hub.lock:
                            item["active"] += 1
                            item["sent"] = 0
                        try:
                            while not hub.closed.is_set():
                                piece = source.read(PIECE)
                                if not piece:
                                    with hub.lock:
                                        item["done"] = True
                                    break
                                target.write(piece)
                                with hub.lock:
                                    item["sent"] += len(piece)
                        finally:
                            with hub.lock:
                                item["active"] -= 1
                    if hub.closed.is_set():
                        break
        finally:
            with hub.lock:
                hub.busy -= 1
                hub.touch()

    # --- с телефона на компьютер ---
    def do_POST(self):
        found = self.route()
        if not found:
            return
        path, query = found
        hub = self.server.hub
        if path != "upload":
            return self.reply({"error": "Не туда"}, 404)
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 <= size <= LIMIT:
            return self.refuse("Слишком большой файл", 413)
        try:
            os.makedirs(hub.folder, exist_ok=True)
            if shutil.disk_usage(hub.folder).free < size + SPARE:
                return self.refuse("На компьютере не хватает места", 507)
            with hub.lock:
                target = free_path(hub.folder, safe_name(query.get("name", [""])[0]))
                sink = open(target + ".part", "xb")
        except OSError:
            return self.refuse("Компьютер не смог записать файл", 500)
        item = {"id": secrets.token_hex(6), "path": target, "name": os.path.basename(target),
                "size": size, "got": 0, "done": False, "failed": False}
        with hub.lock:
            hub.received.append(item)
            hub.busy += 1
        try:
            with sink:
                while item["got"] < size and not hub.closed.is_set():
                    piece = self.rfile.read(min(PIECE, size - item["got"]))
                    if not piece:
                        break
                    sink.write(piece)
                    with hub.lock:
                        item["got"] += len(piece)
            if item["got"] != size:
                raise OSError("оборвалось")
            os.replace(target + ".part", target)
            item["done"] = True
        except OSError:
            item["failed"] = True
            try:
                os.remove(target + ".part")
            except OSError:
                pass
        finally:
            with hub.lock:
                hub.busy -= 1
                hub.touch()
        if item["failed"]:
            return self.refuse("Передача прервалась", 500)
        self.reply({"ok": True, "name": item["name"]})

    def refuse(self, text, code):
        self.close_connection = True
        self.reply({"error": html.escape(text)}, code)


class _Stream:
    """Только запись: zipfile понимает, что назад перематывать нельзя."""

    def __init__(self, sink):
        self.sink = sink

    def write(self, data):
        self.sink.write(data)
        return len(data)

    def flush(self):
        self.sink.flush()


PAGE = """<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>LOVI Studio</title><style>
:root{--bg:#171412;--card:#221e1b;--ln:#38312c;--tx:#f5f0ea;--mu:#968d84;--ac:#ff7262;--on:#1b1715;--ok:#2fc57e}
@media(prefers-color-scheme:light){:root{--bg:#f4f0e9;--card:#fffdf9;--ln:#e4ddd3;--tx:#1d1b18;--mu:#77716a;--ac:#ff5c39;--on:#fff}}
@property --p{syntax:'<number>';inherits:false;initial-value:0}
*{box-sizing:border-box;margin:0;padding:0;-webkit-tap-highlight-color:transparent}body{background:var(--bg);color:var(--tx);font:15px/1.4 -apple-system,system-ui,sans-serif;padding:20px 16px 40px;max-width:520px;margin:0 auto;display:flex;flex-direction:column;gap:12px}
[hidden]{display:none!important}.mu{color:var(--mu);font-size:13px}.center{text-align:center}
.top{display:flex;justify-content:space-between;align-items:center;gap:8px}h1{font-size:21px;font-weight:900;white-space:nowrap}h1 b{font-size:11px;background:var(--ac);color:var(--on);border-radius:20px;padding:3px 9px;vertical-align:3px}
#state{font-size:12px;color:var(--mu);background:var(--card);padding:6px 11px;border-radius:20px}#state i{display:inline-block;width:7px;height:7px;border-radius:7px;background:var(--ok);margin-right:6px;animation:pulse 1.6s infinite}#state.off i{background:#fb7185;animation:none}@keyframes pulse{50%{opacity:.3}}
.pair{display:flex;align-items:center;justify-content:center;gap:14px;font-size:11px;text-align:center}.pair figure{width:118px}.pair svg{display:block;margin:0 auto;width:74px;height:55px;fill:none;stroke:var(--ac);stroke-width:2.4;stroke-linecap:round;stroke-linejoin:round}.pair p{display:flex;gap:7px;margin-bottom:14px}.pair p i{width:6px;height:6px;border-radius:6px;background:var(--ac);animation:hop 1.4s infinite ease-in-out}.pair p i:nth-child(2){animation-delay:.18s}.pair p i:nth-child(3){animation-delay:.36s}@keyframes hop{0%,70%,100%{opacity:.3}35%{opacity:1;transform:translateY(-6px)}}
.seg{display:grid;grid-template-columns:1fr 1fr;background:var(--card);border-radius:30px;padding:4px;position:sticky;top:8px;z-index:2;box-shadow:0 6px 18px #0002}.seg button{position:relative;font:800 15px -apple-system,system-ui,sans-serif;border:0;background:none;color:var(--tx);padding:11px;transition:color .3s;cursor:pointer}.seg s{position:absolute;top:4px;bottom:4px;left:4px;width:calc(50% - 4px);background:var(--tx);border-radius:30px;transition:transform .45s cubic-bezier(.3,1.3,.4,1)}.seg.r s{transform:translateX(100%)}.seg button.on{color:var(--bg)}
.list{display:flex;flex-direction:column;gap:9px}
.row{display:flex;gap:12px;align-items:center;background:var(--card);border:1px solid var(--ln);border-radius:20px;padding:10px;animation:in .45s both cubic-bezier(.2,.9,.3,1.25);transition:border-color .3s}@keyframes in{from{opacity:0;transform:translateY(14px) scale(.95)}}
.row.ok{border-color:var(--ok)}.row.bad{border-color:#fb7185}
.main{flex:1;min-width:0;display:flex;gap:12px;align-items:center;color:inherit;text-decoration:none}.main div{min-width:0}
.pic{flex:none;width:56px;height:56px;border-radius:14px;background:var(--ac);color:var(--on);display:flex;align-items:center;justify-content:center;font-size:11px;font-weight:900;position:relative;overflow:hidden}.pic img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.main span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:700;font-size:14px}.main small{color:var(--mu)}
.ring{flex:none;width:46px;height:46px;border-radius:50%;background:conic-gradient(var(--ac) calc(var(--p)*1%),var(--ln) 0);display:flex;align-items:center;justify-content:center;text-decoration:none;color:var(--tx);transition:--p .6s linear,transform .2s}.ring:active{transform:scale(.9)}
.ring:before{content:'↓';width:38px;height:38px;border-radius:50%;background:var(--card);display:flex;align-items:center;justify-content:center;font-weight:900;font-size:18px}.up .ring:before{content:'↑'}
.ok .ring{background:var(--ok)}.ok .ring:before{content:'✓';color:var(--ok)}.bad .ring:before{content:'!';color:#fb7185}
.big{display:block;text-align:center;border-radius:28px;font-weight:800;text-decoration:none;background:var(--ac);color:var(--on);padding:16px}
#in,#media,#any{position:absolute;width:1px;height:1px;opacity:0}
.orb{margin:30px auto 34px;width:200px;height:200px;border-radius:50%;background:var(--ac);color:var(--on);display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:900;font-size:18px;position:relative;cursor:pointer;transition:transform .2s}.orb:active{transform:scale(.95)}.orb em{font-size:46px;font-style:normal;line-height:1}.orb:before,.orb:after{content:'';position:absolute;inset:0;border-radius:50%;border:2px solid var(--ac);animation:wave 2.4s infinite;pointer-events:none}.orb:after{animation-delay:1.2s}@keyframes wave{to{transform:scale(1.4);opacity:0}}
.chips{display:flex;gap:8px;justify-content:center;margin-bottom:6px}.chips label{background:var(--card);border:1px solid var(--ln);padding:11px 18px;border-radius:24px;font-weight:700;font-size:14px;cursor:pointer}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style></head><body>
<div class="top"><h1>LOVI <b>Studio</b></h1><div id="state"><i></i><span>Компьютер на связи</span></div></div>
<div class="pair mu"><figure><svg id="from" viewBox="0 0 110 82"></svg>Компьютер с LOVI</figure><p><i></i><i></i><i></i></p><figure><svg id="to" viewBox="0 0 110 82"></svg><span id="me"></span></figure></div>
<div class="seg" id="seg"><s></s><button class="on" id="t0">Забрать</button><button id="t1">Отправить</button></div>
<section id="take" class="list">
<div id="down" class="list"></div>
<a id="all" class="big" href="all.zip" hidden>Забрать всё архивом</a>
<div id="tip" class="mu center" hidden>Фото и видео в «Фото»: нажми на файл, затем «Поделиться» или удерживай картинку. Кольцо справа кладёт файл в «Файлы» или «Загрузки».</div>
</section>
<section id="give" class="list" hidden>
<label class="orb" for="in"><em>＋</em>Отправить<input id="in" type="file" multiple></label>
<div class="chips"><label for="media">Фото и видео</label><label for="any">Файлы</label></div>
<input id="media" type="file" accept="image/*,video/*" multiple><input id="any" type="file" multiple>
<div id="up" class="list"></div>
<div class="mu center">Не закрывай страницу, пока идёт отправка.<span id="gallery" hidden> Из галереи iPhone или iPad может пережать видео: оригинал надёжнее выбирать через «Файлы».</span></div>
</section>
<script>
const $=s=>document.querySelector(s);
const ua=navigator.userAgent,touchMac=/Macintosh/.test(ua)&&navigator.maxTouchPoints>1;
const mine=/iPad/.test(ua)||touchMac||(/Android/.test(ua)&&!/Mobile/.test(ua))?'tablet':/iPhone|Android|Mobile/.test(ua)?'phone':'computer';
const ART={phone:'<rect x="35" y="6" width="40" height="70" rx="10"/><path d="M48 13h14M46 69h18"/>',tablet:'<rect x="24" y="8" width="62" height="68" rx="9"/><path d="M46 68h18"/>',computer:'<rect x="20" y="14" width="70" height="48" rx="6"/><path d="M8 68h94l-5 7H13zM47 68h16"/>'};
for(const[id,kind]of[['from','computer'],['to',mine]])$('#'+id).innerHTML=ART[kind];
$('#me').textContent={phone:'Этот телефон',tablet:'Этот планшет',computer:'Этот компьютер'}[mine];
const apple=/iPhone|iPad/.test(ua)||touchMac;$('#gallery').hidden=!apple;
function tab(n){$('#seg').classList.toggle('r',n===1);$('#t0').classList.toggle('on',n===0);$('#t1').classList.toggle('on',n===1);$('#take').hidden=n!==0;$('#give').hidden=n!==1}
$('#t0').onclick=()=>tab(0);$('#t1').onclick=()=>tab(1);
const size=n=>n<1024?n+' Б':n<1048576?(n/1024).toFixed(0)+' КБ':n<1073741824?(n/1048576).toFixed(1).replace('.',',')+' МБ':(n/1073741824).toFixed(2).replace('.',',')+' ГБ';
const ext=name=>(name.includes('.')?name.split('.').pop():'').slice(0,4).toUpperCase();
function row(name,note,href){const d=document.createElement('div');d.className='row';
 const m=document.createElement(href?'a':'div');m.className='main';if(href)m.href=href;
 m.innerHTML='<i class="pic" style="font-style:normal"></i><div><span></span><small></small></div>';
 m.querySelector('.pic').textContent=ext(name);m.querySelector('span').textContent=name;m.querySelector('small').textContent=note;d.append(m);return d}
function picture(d,src){const i=new Image();i.alt='';i.onload=()=>d.querySelector('.pic').append(i);i.src=src}
function ring(d,href){const a=document.createElement(href?'a':'span');a.className='ring';if(href){a.href=href;a.setAttribute('download','');a.setAttribute('aria-label','Скачать')}d.append(a);return a}
const rows=new Map();let last=null;
async function refresh(){try{const r=await fetch(touchMac?'list?touch=1':'list',{cache:'no-store'});if(!r.ok)throw 0;const {files}=await r.json();
 $('#state').className='';$('#state span').textContent='Компьютер на связи';
 const key=files.map(f=>f.id).join();
 if(key!==last){last=key;const box=$('#down');box.textContent='';rows.clear();let media=false;
  for(const f of files){const see=/\\.(jpe?g|png|gif|webp|mp4|mov|m4v|mp3|m4a|wav)$/i.test(f.name);media=media||see;
   const d=row(f.name,size(f.size),see?'file/'+f.id+'?view=1':null);d.style.animationDelay=Math.min(rows.size,8)*50+'ms';
   if(f.thumb)picture(d,'thumb/'+f.id);ring(d,'file/'+f.id);rows.set(f.id,d);box.append(d)}
  if(!files.length){const n=document.createElement('div');n.className='mu center';n.textContent='Пока пусто. Добавь файлы в окне на компьютере.';box.append(n)}
  $('#t0').textContent=files.length?'Забрать · '+files.length:'Забрать';
  $('#all').hidden=files.length<2;$('#tip').hidden=!media||mine==='computer'}
 for(const f of files){const d=rows.get(f.id);d.classList.toggle('ok',f.done);d.querySelector('.ring').style.setProperty('--p',f.done?100:f.size?Math.min(100,f.sent/f.size*100):0);
  d.querySelector('small').textContent=size(f.size)+(f.done?' · передано':'')}}
 catch(e){$('#state').className='off';$('#state span').textContent='Нет связи: открой новый код'}}
setInterval(refresh,1000);refresh();
const queue=[];let working=false;
function next(){if(working||!queue.length)return;working=true;const [file,d]=queue.shift(),x=new XMLHttpRequest(),note=d.querySelector('small'),bar=d.querySelector('.ring');
 x.open('POST','upload?name='+encodeURIComponent(file.name));
 x.upload.onprogress=e=>{if(e.lengthComputable){bar.style.setProperty('--p',e.loaded/e.total*100);note.textContent=size(e.loaded)+' из '+size(e.total)}};
 const end=(ok,text)=>{d.classList.add(ok?'ok':'bad');note.textContent=text;working=false;next()};
 x.onload=()=>{let r={};try{r=JSON.parse(x.responseText)}catch(e){}end(x.status===200,x.status===200?'На компьютере':(r.error||'Не отправилось'))};
 x.onerror=()=>end(false,'Нет связи с компьютером');x.send(file)}
for(const input of ['#in','#media','#any'])$(input).onchange=e=>{for(const f of e.target.files){const d=row(f.name,'В очереди');d.classList.add('up');ring(d);
 if(/^image\\//.test(f.type))picture(d,URL.createObjectURL(f));$('#up').prepend(d);queue.push([f,d])}e.target.value='';next()};
addEventListener('beforeunload',e=>{if(working||queue.length)e.preventDefault()});
</script></body></html>"""
