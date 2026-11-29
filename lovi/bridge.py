"""«Мост»: передача файлов между компьютером и телефоном по одной сети Wi-Fi.

Маленький веб-сервер на самом компьютере. Доступ только по случайному адресу из QR-кода,
отдаются только те файлы, которые добавили в окне. Интернет не участвует.
"""
import html
import json
import os
import re
import secrets
import shutil
import socket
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
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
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
            'protocol=TCP profile=any remoteip=localsubnet enable=yes')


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


def kind_of(agent):
    for mark, title in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android")):
        if mark in agent:
            return title
    return "Телефон"


def device_of(agent):
    """(название устройства, браузер): всё, что телефон сам сообщает о себе."""
    title = kind_of(agent)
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
            hub.phone = kind_of(agent)
            hub.device = device_of(agent)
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
            self.reply({"files": [{k: i[k] for k in ("id", "name", "size", "done")}
                                  for i in state["shared"]]})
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
:root{--bg:#171412;--card:#221e1b;--ln:#38312c;--tx:#f5f0ea;--mu:#968d84;--ac:#ff7262;--on:#1b1715}
@media(prefers-color-scheme:light){:root{--bg:#f4f0e9;--card:#fffdf9;--ln:#e4ddd3;--tx:#1d1b18;--mu:#77716a;--ac:#ff5c39;--on:#fff}}
*{box-sizing:border-box;margin:0;padding:0}body{background:var(--bg);color:var(--tx);font:16px/1.4 -apple-system,system-ui,sans-serif;padding:24px 16px 40px;max-width:520px;margin:0 auto;display:flex;flex-direction:column;gap:12px}
h1{font-size:22px;font-weight:900;letter-spacing:.02em}h1 b{font-size:12px;background:var(--ac);color:var(--on);border-radius:20px;padding:3px 10px;vertical-align:4px}
.mu{color:var(--mu);font-size:13px}#state i{display:inline-block;width:8px;height:8px;border-radius:8px;background:#2fc57e;margin-right:7px}#state.off i{background:#fb7185}
.file{position:relative;overflow:hidden;display:flex;flex-wrap:wrap;align-items:center;gap:9px 11px;padding:11px;border-radius:18px;background:var(--card);border:1px solid var(--ln)}
.file s{flex:none;width:42px;height:42px;border-radius:12px;background:var(--ac);color:var(--on);text-decoration:none;display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:900}
.file div{min-width:0;flex:1 1 calc(100% - 55px)}.file span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;font-weight:600;font-size:14px}.file small{color:var(--mu)}
.file a{flex:1;text-align:center;color:var(--tx);text-decoration:none;font-size:13px;font-weight:700;padding:8px 12px;border-radius:20px;background:var(--ln)}
.file em{position:absolute;left:0;bottom:0;height:4px;width:0;background:var(--ac)}.file.ok{border-color:#2fc57e}.file.ok em{background:#2fc57e}.file.bad{border-color:#fb7185}
.big,.pick{display:block;text-align:center;border-radius:28px;font-weight:800;text-decoration:none}.big{background:var(--ac);color:var(--on);padding:16px}
.pick{border:2px dashed var(--ln);padding:22px;cursor:pointer}input{position:absolute;width:1px;height:1px;opacity:0}#head1,#head2{margin-top:8px}[hidden]{display:none!important}
</style></head><body>
<h1>LOVI <b>Studio</b></h1><div id="state" class="mu"><i></i><span>Компьютер на связи</span></div>
<div id="head1" class="mu">С компьютера</div><div id="down" style="display:flex;flex-direction:column;gap:10px"></div>
<a id="all" class="big" href="all.zip" hidden>Скачать всё архивом</a>
<div id="tip" class="mu" hidden>Фото и видео в «Фото»: нажми «Открыть», затем «Поделиться» или удерживай картинку. «Скачать» кладёт файл в «Файлы» или «Загрузки».</div>
<div id="head2" class="mu">На компьютер</div><div id="up" style="display:flex;flex-direction:column;gap:10px"></div>
<label class="pick">＋ Отправить на компьютер<input id="in" type="file" multiple></label>
<div class="mu" style="text-align:center">Не закрывай страницу, пока идёт отправка. Из галереи iPhone может пережать видео: оригинал надёжнее выбирать через «Файлы».</div>
<script>
const $=s=>document.querySelector(s);
const size=n=>n<1024?n+' Б':n<1048576?(n/1024).toFixed(0)+' КБ':n<1073741824?(n/1048576).toFixed(1).replace('.',',')+' МБ':(n/1073741824).toFixed(2).replace('.',',')+' ГБ';
function card(name,note){const d=document.createElement('div');d.className='file';d.innerHTML='<s></s><div><span></span><small></small></div><em></em>';
 d.querySelector('s').textContent=(name.includes('.')?name.split('.').pop():'').slice(0,4).toUpperCase();d.querySelector('span').textContent=name;d.querySelector('small').textContent=note;return d}
function link(text,href,save){const a=document.createElement('a');a.textContent=text;a.href=href;if(save)a.setAttribute('download','');return a}
let last='';
async function refresh(){try{const r=await fetch('list',{cache:'no-store'});if(!r.ok)throw 0;const {files}=await r.json();
 $('#state').className='mu';$('#state span').textContent='Компьютер на связи';
 const key=JSON.stringify(files);if(key!==last){last=key;const box=$('#down');box.textContent='';let media=false;
  for(const f of files){const c=card(f.name,size(f.size)+(f.done?' · передано':''));if(f.done)c.classList.add('ok');
   if(/\\.(jpe?g|png|gif|webp|mp4|mov|m4v|mp3|m4a|wav)$/i.test(f.name)){media=true;c.insertBefore(link('Открыть','file/'+f.id+'?view=1'),c.lastChild)}
   c.insertBefore(link('Скачать','file/'+f.id,true),c.lastChild);box.append(c)}
  if(!files.length){const n=document.createElement('div');n.className='mu';n.textContent='Пока пусто. Добавь файлы в окне на компьютере.';box.append(n)}
  $('#all').hidden=files.length<2;$('#tip').hidden=!media}}
 catch(e){$('#state').className='mu off';$('#state span').textContent='Нет связи: открой новый код на компьютере'}}
setInterval(refresh,1500);refresh();
const queue=[];let working=false;
function next(){if(working||!queue.length)return;working=true;const [file,c]=queue.shift(),x=new XMLHttpRequest(),note=c.querySelector('small'),bar=c.querySelector('em');
 x.open('POST','upload?name='+encodeURIComponent(file.name));
 x.upload.onprogress=e=>{if(e.lengthComputable){bar.style.width=e.loaded/e.total*100+'%';note.textContent=size(e.loaded)+' из '+size(e.total)}};
 const end=(ok,text)=>{c.classList.add(ok?'ok':'bad');bar.style.width=ok?'100%':'0';note.textContent=text;working=false;next()};
 x.onload=()=>{let d={};try{d=JSON.parse(x.responseText)}catch(e){}end(x.status===200,x.status===200?'На компьютере':(d.error||'Не отправилось'))};
 x.onerror=()=>end(false,'Нет связи с компьютером');x.send(file)}
$('#in').onchange=e=>{for(const f of e.target.files){const c=card(f.name,'В очереди');$('#up').append(c);queue.push([f,c])}e.target.value='';next()};
addEventListener('beforeunload',e=>{if(working||queue.length)e.preventDefault()});
</script></body></html>"""
