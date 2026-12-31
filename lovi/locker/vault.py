"""Запертый файл или папка: один файл «имя.lovilock».

    LOVILOCK1 \n | длина | заголовок JSON | куски AES-256-GCM по мегабайту

Ключ кусков случайный и свой у каждого файла; в заголовке он завёрнут открытым ключом сейфа (X25519),
поэтому запереть обратно можно без PIN, а открыть без закрытого ключа нельзя. Там же лежит закрытый ключ,
зашифрованный кодом восстановления: файла и кода достаточно даже на чужом компьютере.

Правило, на котором всё держится: оригинал удаляется только после того, как новая копия записана на диск,
прочитана обратно и совпала с ним байт в байт."""
import base64
import hashlib
import json
import os
import shutil
import stat
import struct
import sys
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAGIC = b"LOVILOCK1\n"
EXT = ".lovilock"
PART = ".lovi-part"          # недописанное: после сбоя такое можно смело удалить, оригинал ещё цел
CHUNK = 1 << 20
LAST = 0x80000000
RAW = (serialization.Encoding.Raw, serialization.PublicFormat.Raw)


class Refused(Exception):
    """Понятная человеку причина, почему ничего не сделано."""


def b64(data):
    return base64.b64encode(data).decode("ascii")


def unb64(text):
    return base64.b64decode(text)


def public_bytes(private):
    return private.public_key().public_bytes(*RAW)


def _shared(secret, eph, pub):
    return HKDF(hashes.SHA256(), 32, None, b"lovi-locker-file" + eph + pub).derive(secret)


# --- что лежит на диске -------------------------------------------------------------
def is_link(path):
    """Ссылка или соединение NTFS: внутрь не ходим и чужое не трогаем.

    Точки повторной обработки есть и у обычных папок OneDrive, поэтому смотрим на их вид."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) in (0xA0000003, 0xA000000C)


def scan(source):
    """[(путь внутри через «/», полный путь, это папка, размер, время)] — для файла одна строка с пустым путём."""
    if is_link(source):
        raise Refused("Это ярлык-ссылка, а не сама папка")
    if os.path.isfile(source):
        info = os.stat(source)
        return [("", source, False, info.st_size, info.st_mtime_ns)]
    if not os.path.isdir(source):
        raise Refused("Здесь уже ничего нет")
    found = []

    def walk(folder, prefix):
        with os.scandir(folder) as entries:
            for entry in sorted(entries, key=lambda e: e.name):
                rel = prefix + entry.name
                if is_link(entry.path):
                    raise Refused(f"Внутри есть ссылка «{rel}»: убери её и повтори")
                if entry.is_dir(follow_symlinks=False):
                    found.append((rel, entry.path, True, 0, 0))
                    walk(entry.path, rel + "/")
                else:
                    info = os.stat(entry.path)
                    found.append((rel, entry.path, False, info.st_size, info.st_mtime_ns))

    walk(source, "")
    return found


def size_of(source):
    return sum(item[3] for item in scan(source))


def held(source):
    """Файлы, которые прямо сейчас держит другая программа (Windows): их нельзя ни удалить, ни заменить."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    def taken(path):
        handle = k.CreateFileW(path, 0x80000000, 0, None, 3, 0x80, None)    # читать, ни с кем не делить
        if handle == wintypes.HANDLE(-1).value:
            return ctypes.get_last_error() == 32                           # занят другой программой
        k.CloseHandle(handle)
        return False

    files = [(rel, path) for rel, path, folder, _size, _time in scan(source) if not folder]
    busy = [item for item in files if taken(item[1])]
    for _ in range(8):          # антивирус и значки Проводника держат файл лишь на миг: подождать
        if not busy:
            break
        time.sleep(.4)
        busy = [item for item in busy if taken(item[1])]
    return [rel or os.path.basename(path) for rel, path in busy]


def patiently(act, *paths):
    """Антивирус и поиск Windows на миг открывают новые файлы: несколько раз подождать."""
    for attempt in range(40):
        try:
            return act(*paths)
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(.25)


# --- запись -------------------------------------------------------------------------
class Writer:
    def __init__(self, handle, key, head):
        self.out, self.aead, self.head = handle, AESGCM(key), head
        self.buffer, self.count = bytearray(), 0

    def write(self, data):
        self.buffer += data
        while len(self.buffer) > CHUNK:
            self.flush(bytes(self.buffer[:CHUNK]), False)
            del self.buffer[:CHUNK]

    def flush(self, block, last):
        sealed = self.aead.encrypt(self.count.to_bytes(12, "big"), block, self.head + bytes((last,)))
        self.out.write(struct.pack("!I", len(sealed) | (LAST if last else 0)))
        self.out.write(sealed)
        self.count += 1

    def close(self):
        self.flush(bytes(self.buffer), True)
        self.buffer.clear()


class Reader:
    def __init__(self, handle, key, head):
        self.src, self.aead, self.head = handle, AESGCM(key), head
        self.buffer, self.count, self.done = bytearray(), 0, False

    def chunk(self):
        raw = self.src.read(4)
        if len(raw) != 4:
            raise Refused("Запертый файл обрезан или повреждён")
        size = struct.unpack("!I", raw)[0]
        last, size = bool(size & LAST), size & ~LAST
        sealed = self.src.read(size) if size <= CHUNK + 16 else b""
        if len(sealed) != size or not size:
            raise Refused("Запертый файл обрезан или повреждён")
        try:
            block = self.aead.decrypt(self.count.to_bytes(12, "big"), sealed, self.head + bytes((last,)))
        except InvalidTag:
            raise Refused("Запертый файл повреждён или изменён") from None
        self.count += 1
        self.done = last
        self.buffer += block

    def read(self, size):
        while len(self.buffer) < size:
            if self.done:
                raise Refused("Запертый файл обрезан или повреждён")
            self.chunk()
        data = bytes(self.buffer[:size])
        del self.buffer[:size]
        return data


def pack(source, target, public, code_blob, ident, progress=None):
    """Зашифровать source в target. Возвращает опись: {путь: [размер, sha256, время] или None для папки}.

    Оригинал не трогает. target появляется целиком и проверенным или не появляется вовсе."""
    items = scan(source)
    total = sum(item[3] for item in items) or 1
    room = shutil.disk_usage(os.path.dirname(os.path.abspath(target))).free
    if room < total + 64 * CHUNK:
        raise Refused("Не хватает места на диске: на время замка нужно столько же, сколько занимают файлы")
    key = AESGCM.generate_key(256)
    eph = X25519PrivateKey.generate()
    wrap_key = _shared(eph.exchange(X25519PublicKey.from_public_bytes(public)), public_bytes(eph), public)
    nonce = os.urandom(12)
    header = json.dumps({
        "id": ident, "kind": "file" if os.path.isfile(source) else "dir", "name": os.path.basename(source),
        "made": int(time.time()), "pub": b64(public), "eph": b64(public_bytes(eph)),
        "wrap": b64(nonce + AESGCM(wrap_key).encrypt(nonce, key, ident.encode())), "code": code_blob},
        ensure_ascii=False).encode("utf-8")
    head = hashlib.sha256(header).digest()
    part, manifest, done = target + PART, {}, 0
    try:
        with open(part, "wb") as out:
            out.write(MAGIC + struct.pack("!I", len(header)) + header)
            writer = Writer(out, key, head)
            for rel, path, folder, size, mtime in items:
                entry = json.dumps({"p": rel, "d": folder, "s": size, "m": mtime}, ensure_ascii=False).encode("utf-8")
                writer.write(struct.pack("!I", len(entry)) + entry)
                if folder:
                    manifest[rel] = None
                    continue
                digest, left = hashlib.sha256(), size
                with open(path, "rb") as src:
                    while left:
                        block = src.read(min(CHUNK, left))
                        if not block:
                            raise Refused(f"Файл «{rel or os.path.basename(path)}» изменился, пока я его запирал")
                        digest.update(block)
                        writer.write(block)
                        left -= len(block)
                        done += len(block)
                        if progress:
                            progress(.6 * done / total)
                after = os.stat(path)
                if (after.st_size, after.st_mtime_ns) != (size, mtime):
                    raise Refused(f"Файл «{rel or os.path.basename(path)}» изменился, пока я его запирал")
                manifest[rel] = [size, digest.hexdigest(), mtime]
            writer.write(struct.pack("!I", 0))
            writer.close()
            out.flush()
            os.fsync(out.fileno())
        if _read(part, key, None, (lambda x: progress(.6 + .4 * x)) if progress else None) != manifest:
            raise Refused("Проверка копии не сошлась: оригинал не тронут")
        patiently(os.replace, part, target)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return manifest


# --- чтение -------------------------------------------------------------------------
def read_header(path):
    """(заголовок, его байты) или Refused, если это не наш файл."""
    try:
        with open(path, "rb") as src:
            if src.read(len(MAGIC)) != MAGIC:
                raise Refused("Это не файл Locker")
            size = struct.unpack("!I", src.read(4))[0]
            if size > 1 << 16:
                raise Refused("Это не файл Locker")
            raw = src.read(size)
        info = json.loads(raw)
        if info["kind"] not in ("file", "dir"):
            raise ValueError
        return info, raw
    except (OSError, ValueError, KeyError, struct.error):
        raise Refused("Не получилось прочитать запертый файл") from None


def content_key(info, private):
    eph, pub = unb64(info["eph"]), public_bytes(private)
    wrap_key = _shared(private.exchange(X25519PublicKey.from_public_bytes(eph)), eph, pub)
    wrapped = unb64(info["wrap"])
    try:
        return AESGCM(wrap_key).decrypt(wrapped[:12], wrapped[12:], info["id"].encode())
    except InvalidTag:
        raise Refused("Этот файл заперт другим ключом: нужен его код восстановления") from None


def safe_join(root, rel):
    """Путь из описи — только вниз от root: подделанный файл не должен писать куда попало."""
    parts = rel.split("/")
    for part in parts:
        if part in ("", ".", "..") or "\\" in part or "\0" in part or (sys.platform == "win32" and ":" in part):
            raise Refused("В запертом файле недопустимые имена")
    return os.path.join(root, *parts)


def _read(path, key, dest, progress=None):
    """Пройти по всем кускам. dest=None — только проверить, иначе развернуть в dest (его ещё нет)."""
    info, raw = read_header(path)
    total = os.path.getsize(path) or 1
    manifest, times = {}, []
    with open(path, "rb") as src:
        src.seek(len(MAGIC) + 4 + len(raw))
        reader = Reader(src, key, hashlib.sha256(raw).digest())
        while True:
            size = struct.unpack("!I", reader.read(4))[0]
            if not size:
                break
            if size > 1 << 16:
                raise Refused("Запертый файл повреждён")
            entry = json.loads(reader.read(size))
            rel, folder, left = entry["p"], entry["d"], entry["s"]
            if (rel == "") != (info["kind"] == "file"):
                raise Refused("Запертый файл повреждён")
            where = None if dest is None else dest if rel == "" else safe_join(dest, rel)
            if where and info["kind"] == "dir":
                os.makedirs(dest, exist_ok=True)
            if folder:
                manifest[rel] = None
                if where:
                    os.makedirs(where, exist_ok=True)
                continue
            digest, length = hashlib.sha256(), left
            out = open(where, "xb") if where else None
            try:
                while left:
                    block = reader.read(min(CHUNK, left))
                    digest.update(block)
                    if out:
                        out.write(block)
                    left -= len(block)
                    if progress:
                        progress(src.tell() / total)
                if out:
                    out.flush()
                    os.fsync(out.fileno())
            finally:
                if out:
                    out.close()
            if where:
                times.append((where, entry["m"]))
            manifest[rel] = [length, digest.hexdigest(), entry["m"]]
        if not reader.done:
            reader.chunk()
        if reader.buffer or not reader.done or src.read(1):
            raise Refused("Запертый файл повреждён")
    if dest is not None and info["kind"] == "dir":
        os.makedirs(dest, exist_ok=True)
    for where, mtime in times:
        os.utime(where, ns=(mtime, mtime))
    return manifest


def unpack(path, private, dest, progress=None):
    """Развернуть запертое в dest. Всё или ничего: сначала рядом в dest.lovi-part, потом переименование."""
    info, _ = read_header(path)
    key = content_key(info, private)
    if os.path.lexists(dest):
        raise Refused("Здесь уже есть файл с таким именем")
    part = dest + PART
    wipe(part)
    try:
        manifest = _read(path, key, part, progress)
        patiently(os.rename, part, dest)
    finally:
        wipe(part)
    return manifest


# --- удаление открытого -------------------------------------------------------------
def digest_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as src:
        for block in iter(lambda: src.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def same(source, manifest):
    """Открытое совпадает с тем, что уже лежит в запертом файле: пересобирать его не нужно."""
    items = scan(source)
    if {item[0] for item in items} != set(manifest):
        return False
    for rel, path, folder, size, _ in items:
        known = manifest[rel]
        if folder != (known is None) or (not folder and (size != known[0] or digest_of(path) != known[1])):
            return False
    return True


def _unprotect(path):
    """Снять «только чтение»: с ним Windows не даёт удалить ни файл, ни папку."""
    try:
        os.chmod(path, stat.S_IMODE(os.stat(path).st_mode) | stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass


def _drop_folder(path):
    for attempt in range(6):
        try:
            os.rmdir(path)
            return
        except PermissionError:
            _unprotect(path)
            if attempt > 1:
                time.sleep(.3)
        except OSError:
            return          # не пуста или уже нет


def remove(source, manifest):
    """Убрать открытые оригиналы — только те, что в точности есть в описи. Возвращает, что осталось
    (если осталась лишь сама папка — её имя).

    Файл, изменённый или появившийся после шифрования, не удаляется никогда."""
    if not os.path.lexists(source):
        return []
    items = scan(source)
    left = []
    for rel, path, folder, size, mtime in items:
        if folder:
            continue
        known = manifest.get(rel)
        if not known or size != known[0] or (mtime != known[2] and digest_of(path) != known[1]):
            left.append(rel or os.path.basename(path))
            continue
        try:
            os.remove(path)
        except PermissionError:
            _unprotect(path)
            try:
                os.remove(path)
            except OSError:
                left.append(rel or os.path.basename(path))
        except OSError:
            left.append(rel or os.path.basename(path))
    if os.path.isdir(source):
        for rel, path, folder, _size, _time in reversed(items):
            if folder:
                _drop_folder(path)
        _drop_folder(source)
    if not left and os.path.lexists(source):
        left.append(os.path.basename(source))      # «заперто» без уборки не бывает
    return left


def wipe(path):
    """Убрать недописанное, что мы сами создали: имя обязано кончаться на .lovi-part."""
    if not path.endswith(PART) or not os.path.lexists(path) or is_link(path):
        return
    if os.path.isdir(path):
        shutil.rmtree(path, ignore_errors=True)
    else:
        _unprotect(path)
        os.remove(path)


# --- найти переименованное и перенесённое -------------------------------------------
def file_id(path):
    """Номер файла на диске: не меняется при переименовании и переносе внутри того же диска."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return [info.st_dev, info.st_ino] if info.st_ino else None


def find_by_id(ident, near):
    """Где теперь лежит файл или папка с этим номером. near — прежний путь."""
    if not ident:
        return None
    found = _by_id_windows(ident, near) if sys.platform == "win32" else None
    if found:
        return found
    folder = os.path.dirname(near)
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if file_id(entry.path) == ident:
                    return entry.path
    except OSError:
        pass
    return None


def _by_id_windows(ident, near):
    import ctypes
    from ctypes import wintypes

    class Descriptor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("type", ctypes.c_int), ("id", ctypes.c_longlong), ("pad", ctypes.c_longlong)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateFileW.restype = k.OpenFileById.restype = wintypes.HANDLE
    k.CreateFileW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    k.OpenFileById.argtypes = (wintypes.HANDLE, ctypes.POINTER(Descriptor), wintypes.DWORD, wintypes.DWORD,
                               ctypes.c_void_p, wintypes.DWORD)
    k.GetFinalPathNameByHandleW.argtypes = (wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    bad = wintypes.HANDLE(-1).value
    drive = os.path.splitdrive(os.path.abspath(near))[0]
    hint = k.CreateFileW(drive + "\\", 0, 7, None, 3, 0x02000000, None)
    if hint == bad:
        return None
    try:
        number = ident[1] & 0xFFFFFFFFFFFFFFFF
        asked = Descriptor(ctypes.sizeof(Descriptor), 0, ctypes.c_longlong(number).value, 0)
        handle = k.OpenFileById(hint, ctypes.byref(asked), 0, 7, None, 0x02000000)
        if handle == bad:
            return None
        try:
            name = ctypes.create_unicode_buffer(32768)
            if not k.GetFinalPathNameByHandleW(handle, name, len(name), 0):
                return None
            path = name.value.removeprefix("\\\\?\\")
            return None if "$recycle.bin" in path.lower() else path
        finally:
            k.CloseHandle(handle)
    finally:
        k.CloseHandle(hint)
