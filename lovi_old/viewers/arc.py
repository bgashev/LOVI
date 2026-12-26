"""Архивы без Qt: посмотреть, распаковать, проверить и создать.

ZIP (в том числе с паролем), 7z, TAR и сжатые одиночные файлы читаем сами; RAR, ISO и CAB —
системным bsdtar (есть в Windows 10+ и macOS). Распаковка всегда идёт во временную папку
рядом с целью: чужие файлы не перетираются, пути наружу не выходят, ссылки не создаются."""
import contextlib
import bz2
import gzip
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

CHUNK = 1 << 20
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TAR_ENDS = (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")
SINGLE = {".gz": gzip.open, ".bz2": bz2.open, ".xz": lzma.open}
SYSTEM = (".rar", ".cbr", ".iso", ".cab")
FORMATS = {"zip": ".zip", "7z": ".7z", "targz": ".tar.gz"}


class ArcError(Exception):
    pass


class NeedPassword(ArcError):
    pass


class Cancelled(ArcError):
    pass


class Entry:
    def __init__(self, name, size=0, packed=None, folder=False, when="", raw=None, locked=False):
        self.name, self.size, self.packed = name, size, packed
        self.folder, self.when, self.raw, self.locked = folder, when, raw or name, locked


def kind(path):
    low = path.lower()
    if low.endswith(TAR_ENDS):
        return "tar"
    ext = os.path.splitext(low)[1]
    if ext in (".zip", ".cbz"):
        return "zip"
    if ext == ".7z":
        return "7z"
    if ext in SYSTEM:
        return "system"
    if ext in SINGLE:
        return "single"
    with open(path, "rb") as file:
        head = file.read(8)
    if head.startswith(b"PK"):
        return "zip"
    if head.startswith(b"7z\xbc\xaf"):
        return "7z"
    if head.startswith(b"Rar!"):
        return "system"
    raise ArcError("это не архив, который я знаю")


def stem(path):
    name = os.path.basename(path)
    for end in sorted(TAR_ENDS, key=len, reverse=True):
        if name.lower().endswith(end):
            return name[:-len(end)] or "архив"
    return os.path.splitext(name)[0] or "архив"


def safe(name):
    """Путь внутри архива → безопасный относительный, None если лезет наружу."""
    parts = []
    for part in name.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == ".." or (not parts and re.fullmatch(r"[A-Za-z]:", part)):
            return None
        part = re.sub(r'[<>:"|?*\x00-\x1f]', "_", part)
        if os.name == "nt":
            part = part.rstrip(" .") or "_"
            if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", part):
                part = "_" + part
        parts.append(part)
    return "/".join(parts) or None


def free_name(path):
    """«имя (2).ext», если имя занято."""
    if not os.path.lexists(path):
        return path
    folder, name = os.path.split(path)
    base, ext = (name, "") if os.path.isdir(path) else os.path.splitext(name)
    if base.lower().endswith(".tar"):
        base, ext = base[:-4], base[-4:] + ext
    number = 2
    while os.path.lexists(os.path.join(folder, f"{base} ({number}){ext}")):
        number += 1
    return os.path.join(folder, f"{base} ({number}){ext}")


def _russian(info):
    """Старые архиваторы Windows пишут русские имена в cp866 без пометки: чиним кракозябры."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        fixed = info.filename.encode("cp437").decode("cp866")
    except (UnicodeError, ValueError):
        return info.filename
    return fixed if re.search("[а-яА-ЯёЁ]{2}", fixed) else info.filename


def _zip(path, password=""):
    try:
        import pyzipper
        box = pyzipper.AESZipFile(path)
    except ImportError:
        box = zipfile.ZipFile(path)
    if password:
        box.setpassword(password.encode("utf-8"))
    return box


def system_tar():
    if sys.platform == "win32":
        own = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "tar.exe")
        return own if os.path.isfile(own) else None
    return shutil.which("bsdtar")


@contextlib.contextmanager
def _plain(path, where=None):
    """tar.exe в Windows портит имена не из кодовой страницы системы, поэтому архив ему
    даётся под латинским именем и коротким путём от рабочей папки: (папка, имя)."""
    holder = tempfile.mkdtemp(prefix="lovi-in-", dir=where)
    try:
        name = "a" + os.path.splitext(path)[1].lower().encode("ascii", "ignore").decode()
        link = os.path.join(holder, name)
        try:
            os.link(path, link)
        except OSError:  # другой диск: придётся копией
            shutil.copy2(path, link)
        yield holder, name
    finally:
        shutil.rmtree(holder, ignore_errors=True)


def _bsdtar(args, timeout=3600, cwd=None):
    tool = system_tar()
    if not tool:
        raise ArcError("в этой системе нечем открыть такой архив")
    env = dict(os.environ, LC_ALL="C.UTF-8" if sys.platform != "darwin" else "en_US.UTF-8")
    ran = subprocess.run([tool, *args], capture_output=True, creationflags=NO_WINDOW, env=env,
                         timeout=timeout, stdin=subprocess.DEVNULL, cwd=cwd)
    if ran.returncode:
        text = ran.stderr.decode("utf-8", "replace")
        if re.search("(?i)passphrase|password|encrypt", text):
            raise ArcError("RAR с паролем эта версия открыть не умеет")
        raise ArcError("архив не читается: " + (text.strip().splitlines() or ["?"])[-1][:100])
    out = ran.stdout
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        return out.decode("mbcs" if os.name == "nt" else "utf-8", "replace")


def _needs_7z(path, password):
    import py7zr
    try:
        with py7zr.SevenZipFile(path, password=password or None) as box:
            if box.needs_password() and not password:
                raise NeedPassword("нужен пароль")
            return [Entry(i.filename, i.uncompressed or 0, i.compressed, i.is_directory,
                          i.creationtime.strftime("%d.%m.%Y %H:%M") if i.creationtime else "",
                          locked=box.needs_password()) for i in box.list()]
    except NeedPassword:
        raise
    except py7zr.exceptions.PasswordRequired as error:
        raise NeedPassword("нужен пароль") from error
    except Exception as error:
        if password:
            raise NeedPassword("пароль не подошёл") from error
        raise ArcError("архив повреждён") from error


def entries(path, password=""):
    what = kind(path)
    try:
        if what == "zip":
            with _zip(path) as box:
                return [Entry(_russian(i), i.file_size, i.compress_size, i.is_dir(),
                              f"{i.date_time[2]:02d}.{i.date_time[1]:02d}."
                              f"{i.date_time[0]} {i.date_time[3]:02d}:{i.date_time[4]:02d}",
                              i.filename, bool(i.flag_bits & 1)) for i in box.infolist()]
        if what == "7z":
            return _needs_7z(path, password)
        if what == "tar":
            with tarfile.open(path) as box:
                return [Entry(m.name, m.size, None, m.isdir(),
                              time.strftime("%d.%m.%Y %H:%M", time.localtime(m.mtime)))
                        for m in box.getmembers() if m.isfile() or m.isdir()]
        if what == "single":
            name = os.path.splitext(os.path.basename(path))[0]
            return [Entry(name, 0, os.path.getsize(path))]
        found = []
        with _plain(path) as (holder, name):
            listing = _bsdtar(["-tvf", name], 600, holder)
        for line in listing.splitlines():
            # -rw-r--r--  0 user group  123 Jan  1 12:00 имя
            match = re.match(r"([-dlh])\S+\s+\d+\s+\S+\s+\S+\s+(\d+)\s+(\w{3}\s+\d+\s+[\d:]+)\s(.*)",
                             line)
            if match and match.group(1) in "-d":
                found.append(Entry(match.group(4).rstrip("/"), int(match.group(2)), None,
                                   match.group(1) == "d", match.group(3)))
        return found
    except ArcError:
        raise
    except Exception as error:  # у каждого формата свои ошибки повреждения
        raise ArcError("архив повреждён или не читается") from error


def _chosen(found, names):
    """Выбранные записи; папка берётся вместе со всем внутри."""
    if names is None:
        return found
    wanted = [n.rstrip("/") for n in names]
    return [e for e in found if any(e.name.rstrip("/") == n or e.name.startswith(n + "/")
                                    for n in wanted)]


class _Meter:
    def __init__(self, total, progress, cancel):
        self.total, self.done, self.report, self.cancel = max(1, total), 0, progress, cancel

    def add(self, size):
        if self.cancel is not None and self.cancel.is_set():
            raise Cancelled("остановлено")
        self.done += size
        if self.report:
            self.report(min(1.0, self.done / self.total))

    def pour(self, source, target):
        while True:
            block = source.read(CHUNK)
            if not block:
                return
            target.write(block)
            self.add(len(block))


def _unpack_into(path, folder, found, password, meter, everything):
    """Распаковать записи found в пустую папку folder."""
    what = kind(path)

    def place(entry):
        name = safe(entry.name)
        if name is None:
            return None
        target = os.path.join(folder, *name.split("/"))
        if entry.folder:
            os.makedirs(target, exist_ok=True)
            return None
        os.makedirs(os.path.dirname(target), exist_ok=True)
        return free_name(target)

    if what == "zip":
        with _zip(path, password) as box:
            for entry in found:
                target = place(entry)
                if target is None:
                    continue
                if entry.locked and not password:
                    raise NeedPassword("нужен пароль")
                try:
                    with box.open(entry.raw) as source, open(target, "wb") as out:
                        meter.pour(source, out)
                except RuntimeError as error:  # неверный пароль ZIP
                    raise NeedPassword("пароль не подошёл") from error
                except zipfile.BadZipFile as error:
                    if entry.locked:
                        raise NeedPassword("пароль не подошёл") from error
                    raise
    elif what == "7z":
        import py7zr
        bad = [e for e in found if safe(e.name) is None]
        targets = [e.name for e in found if e not in bad]
        try:
            with py7zr.SevenZipFile(path, password=password or None) as box:
                if box.needs_password() and not password:
                    raise NeedPassword("нужен пароль")
                if everything and not bad:
                    box.extractall(folder)
                else:
                    box.extract(folder, targets=targets)
        except ArcError:
            raise
        except Exception as error:
            if password:
                raise NeedPassword("пароль не подошёл") from error
            raise ArcError("архив повреждён") from error
        meter.add(meter.total)
    elif what == "tar":
        wanted = {e.name for e in found}
        with tarfile.open(path) as box:
            for member in box:
                if member.name not in wanted or not (member.isfile() or member.isdir()):
                    continue
                target = place(Entry(member.name, folder=member.isdir()))
                if target:
                    with box.extractfile(member) as source, open(target, "wb") as out:
                        meter.pour(source, out)
    elif what == "single":
        target = place(found[0])
        with SINGLE[os.path.splitext(path.lower())[1]](path, "rb") as source, \
                open(target, "wb") as out:
            meter.pour(source, out)
    else:
        picked = [e.name for e in found if not e.folder]
        # имена не латиницей до tar.exe не доедут: достаём всё и убираем лишнее
        whole = everything or (os.name == "nt" and not all(n.isascii() for n in picked))
        with _plain(path, folder) as (holder, name):
            args = ["-xf", os.path.basename(holder) + "/" + name]
            if not whole:
                args += [re.sub(r"([\[\]*?\\])", r"\\\1", n) for n in picked]
            _bsdtar(args, cwd=folder)
        if whole and not everything:
            keep = {os.path.normpath(os.path.join(folder, n)) for n in picked}
            for root, _, files in os.walk(folder, topdown=False):
                for item in files:
                    if os.path.join(root, item) not in keep:
                        os.remove(os.path.join(root, item))
                if root != folder and not os.listdir(root):
                    os.rmdir(root)
        meter.add(meter.total)
    for root, folders, files in os.walk(folder):  # ссылки наружу не оставляем
        for name in [*folders, *files]:
            item = os.path.join(root, name)
            if os.path.islink(item):
                os.remove(item)
            else:  # с диска (ISO) всё приходит «только для чтения»: иначе не переместить
                with contextlib.suppress(OSError):
                    os.chmod(item, os.stat(item).st_mode | (0o700 if name in folders else 0o600))


def extract(path, destination, names=None, password="", progress=None, cancel=None):
    """Распаковать в папку destination. Возвращает, что показать человеку (файл или папку).

    Одна вещь внутри кладётся прямо в destination, несколько — в папку с именем архива."""
    found = entries(path, password)
    chosen = _chosen(found, names)
    if not chosen:
        raise ArcError("распаковывать нечего")
    total = sum(e.size for e in chosen)
    os.makedirs(destination, exist_ok=True)
    if total > shutil.disk_usage(destination).free:
        raise ArcError("на диске не хватит места")
    staging = tempfile.mkdtemp(prefix=".lovi-unpack-", dir=destination)
    try:
        meter = _Meter(total or os.path.getsize(path), progress, cancel)
        try:
            _unpack_into(path, staging, chosen, password, meter, names is None)
        except ArcError:
            raise
        except OSError as error:
            raise ArcError(f"не получилось записать: {error.strerror or error}") from error
        except Exception as error:
            raise ArcError("архив повреждён") from error
        meter.add(0)
        top = os.listdir(staging)
        if not top:
            raise ArcError("внутри не оказалось файлов, которые можно распаковать")
        if len(top) == 1:
            target = free_name(os.path.join(destination, top[0]))
            os.replace(os.path.join(staging, top[0]), target)
        else:
            target = free_name(os.path.join(destination, stem(path)))
            os.replace(staging, target)
        return target
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def unpack_all(path, folder, password="", progress=None, cancel=None):
    """Весь архив с папками в пустую папку folder (для запуска программы из архива, как Bandizip:
    рядом с ней должны лежать её библиотеки и данные)."""
    found = entries(path, password)
    total = sum(e.size for e in found)
    if total > shutil.disk_usage(folder).free:
        raise ArcError("на диске не хватит места")
    try:
        meter = _Meter(total or os.path.getsize(path), progress, cancel)
        _unpack_into(path, folder, found, password, meter, True)
    except ArcError:
        raise
    except Exception as error:
        raise ArcError("не получилось достать из архива") from error
    return folder


def pull(path, names, folder, password="", progress=None, cancel=None):
    """Достать выбранное в пустую папку folder — для перетаскивания наружу.

    Возвращает пути ровно того, что выбрано (без обёртки с именем архива)."""
    chosen = _chosen(entries(path, password), names)
    total = sum(e.size for e in chosen)
    if total > shutil.disk_usage(folder).free:
        raise ArcError("на диске не хватит места")
    try:
        meter = _Meter(total or os.path.getsize(path), progress, cancel)
        _unpack_into(path, folder, chosen, password, meter, False)
    except ArcError:
        raise
    except Exception as error:
        raise ArcError("не получилось достать из архива") from error
    wanted = (safe(n.rstrip("/")) for n in names)
    found = [os.path.join(folder, *n.split("/")) for n in wanted if n]
    return [p for p in found if os.path.exists(p)]


def export(path, names, destination, password="", progress=None, cancel=None):
    """Выбранное кладётся прямо в destination, без папок из архива. → список того, что появилось.

    Если достались не все выбранные файлы, это ошибка: по этому списку решают, что можно убрать."""
    chosen = _chosen(entries(path, password), names)
    if not chosen:
        raise ArcError("распаковывать нечего")
    os.makedirs(destination, exist_ok=True)
    staging = tempfile.mkdtemp(prefix=".lovi-unpack-", dir=destination)
    try:
        got = pull(path, names, staging, password, progress, cancel)
        count = sum(1 if os.path.isfile(p) else sum(len(f) for _, _, f in os.walk(p)) for p in got)
        if not got or count < sum(not e.folder for e in chosen):
            raise ArcError("достались не все файлы")
        made = []
        for item in got:
            target = free_name(os.path.join(destination, os.path.basename(item)))
            os.replace(item, target)
            made.append(target)
        return made
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _spare(name, taken):
    """Имя в архиве, не занятое ни файлом, ни папкой: «фото.jpg» → «фото (2).jpg»."""
    head, _, base = name.rpartition("/")
    stem_, ext = os.path.splitext(base)
    number = 2
    while name.casefold() in taken:
        name = (head + "/" if head else "") + f"{stem_} ({number}){ext}"
        number += 1
    taken.add(name.casefold())
    return name


def append(path, sources, inside="", password="", progress=None, cancel=None):
    """Добавить файлы и папки в готовый архив (в его папку inside). Ничего не затирает.

    Работает с копией: если что-то пойдёт не так, исходный архив останется как был."""
    what = kind(path)
    if what not in ("zip", "7z", "tar"):
        raise ArcError("в этот формат добавить нельзя: подойдут ZIP, 7z и TAR")
    found = entries(path, password)
    if any(e.locked for e in found) and not password:
        raise NeedPassword("нужен пароль")
    taken = set()
    for entry in found:
        parts = entry.name.replace("\\", "/").rstrip("/").split("/")
        for depth in range(len(parts)):
            taken.add("/".join(parts[:depth + 1]).casefold())
    prefix = inside + "/" if inside else ""
    items, renamed = [], {}
    own = os.path.abspath(path)
    for full, name, size in gather([s for s in sources if os.path.abspath(s) != own]):
        top, slash, rest = name.partition("/")
        if top not in renamed:
            renamed[top] = _spare(prefix + top, taken)
        items.append((full, renamed[top] + slash + rest, size))
    if not items:
        raise ArcError("добавлять нечего")
    total = os.path.getsize(path) + sum(i[2] for i in items)
    if total > shutil.disk_usage(os.path.dirname(own)).free:
        raise ArcError("на диске не хватит места")
    meter = _Meter(sum(i[2] for i in items), progress, cancel)
    part = path + ".part"
    try:
        if what == "zip":
            _append_zip(path, part, items, password, meter, any(e.locked for e in found))
        elif what == "7z":
            _append_7z(path, part, found, items, password, meter)
        else:
            _append_tar(path, part, items, meter)
        os.replace(part, path)
        return path
    except ArcError:
        raise
    except Exception as error:
        raise ArcError("не получилось добавить в архив") from error
    finally:
        if os.path.exists(part):
            os.remove(part)


def _append_zip(path, part, items, password, meter, locked):
    with _zip(path) as box:
        old_names = any(not i.flag_bits & 0x800 and not i.filename.isascii()
                        for i in box.infolist())
    if old_names:  # старые русские имена (cp866) при дописывании портятся: собираем заново
        _rewrite_zip(path, part, password, locked, meter)
    else:
        shutil.copy2(path, part)
    with _zip_writer(part, "a", password, locked) as box:
        for full, name, size in items:
            if name.endswith("/"):
                box.writestr(name, b"")
                continue
            made = box.zipinfo_cls if locked else zipfile.ZipInfo
            info = made.from_file(full, name)
            info.compress_type = zipfile.ZIP_DEFLATED
            with open(full, "rb") as source, box.open(info, "w", force_zip64=True) as out:
                meter.pour(source, out)


def _zip_writer(path, mode, password, locked):
    if not locked:
        return zipfile.ZipFile(path, mode, zipfile.ZIP_DEFLATED)
    import pyzipper
    box = pyzipper.AESZipFile(path, mode, compression=zipfile.ZIP_DEFLATED,
                              encryption=pyzipper.WZ_AES)
    box.setpassword(password.encode("utf-8"))
    return box


def _rewrite_zip(path, part, password, locked, meter):
    quiet = _Meter(1, None, meter.cancel)
    with _zip(path, password) as old, _zip_writer(part, "w", password, locked) as box:
        made = box.zipinfo_cls if locked else zipfile.ZipInfo
        for info in old.infolist():
            fresh = made(_russian(info), info.date_time)
            if info.is_dir():
                box.writestr(fresh, b"")
                continue
            fresh.compress_type = zipfile.ZIP_DEFLATED
            with old.open(info) as source, box.open(fresh, "w", force_zip64=True) as out:
                quiet.pour(source, out)


def _append_7z(path, part, found, items, password, meter):
    """Дописывать в 7z библиотека не умеет без порчи, поэтому архив собирается заново."""
    import py7zr
    old = tempfile.mkdtemp(prefix=".lovi-add-", dir=os.path.dirname(os.path.abspath(path)))
    try:
        quiet = _Meter(1, None, meter.cancel)
        _unpack_into(path, old, found, password, quiet, True)
        top = [os.path.join(old, n) for n in sorted(os.listdir(old))]
        filters = [{"id": py7zr.FILTER_LZMA2, "preset": 5}]
        if password:
            filters.append({"id": py7zr.FILTER_CRYPTO_AES256_SHA256})
        with py7zr.SevenZipFile(part, "w", filters=filters, password=password or None,
                                header_encryption=bool(password)) as box:
            for full, name, size in gather(top) if top else []:
                meter.add(0)
                box.write(full, name.rstrip("/"))
            for full, name, size in items:
                meter.add(0)
                box.write(full, name.rstrip("/"))
                meter.add(size)
    finally:
        shutil.rmtree(old, ignore_errors=True)


def _append_tar(path, part, items, meter):
    with open(path, "rb") as file:
        head = file.read(6)
    how = "gz" if head.startswith(b"\x1f\x8b") else "bz2" if head.startswith(b"BZh") else \
        "xz" if head.startswith(b"\xfd7zXZ") else ""
    with tarfile.open(path) as old, tarfile.open(part, "w:" + how) as box:
        for member in old:
            meter.add(0)
            box.addfile(member, old.extractfile(member) if member.isreg() else None)
        for full, name, size in items:
            info = box.gettarinfo(full, name.rstrip("/"))
            if info.isfile():
                with open(full, "rb") as source:
                    box.addfile(info, _Counted(source, meter))
            else:
                box.addfile(info)


# --- правка готового архива: убрать, переименовать, переложить ------------------------
WRITABLE = ("zip", "7z", "tar")


def writable(path):
    try:
        return kind(path) in WRITABLE
    except (ArcError, OSError):
        return False


def _flat(name):
    return name.replace("\\", "/").strip("/")


def _folders(names):
    """Все папки, которые видны в архиве (и явные записи, и те, что угадываются по путям)."""
    found = set()
    for name, is_folder in names:
        parts = name.split("/")
        for depth in range(1, len(parts) + (1 if is_folder else 0)):
            found.add("/".join(parts[:depth]))
    return found


def _target(name, plan):
    """Новое имя записи; None — запись убирается."""
    for old, new in plan.items():
        if name == old or name.startswith(old + "/"):
            return None if new is None else new + name[len(old):]
    return name


def remove(path, names, password="", progress=None, cancel=None):
    """Убрать из архива файлы и папки (папку — со всем внутри)."""
    return _edit(path, lambda found: {_flat(n): None for n in names}, password, progress, cancel)


def move(path, names, into, password="", progress=None, cancel=None):
    """Переложить внутри архива в папку into ("" — корень). Одноимённое не затирается."""
    into = _flat(into)

    def plan(found):
        taken = {n.casefold() for n, _ in found} | {f.casefold() for f in _folders(found)}
        result = {}
        for name in sorted({_flat(n) for n in names}, key=len):
            parent, _, base = name.rpartition("/")
            if parent == into or _target(name, result) != name:
                continue  # уже на месте или переезжает вместе со своей папкой
            if into == name or into.startswith(name + "/"):
                raise ArcError("папку нельзя положить в саму себя")
            result[name] = _spare((into + "/" if into else "") + base, taken)
        return result

    return _edit(path, plan, password, progress, cancel)


def rename(path, name, fresh, password="", progress=None, cancel=None):
    name, fresh = _flat(name), fresh.strip()
    if not fresh or "/" in fresh or "\\" in fresh or safe(fresh) != fresh:
        raise ArcError("такое имя не подойдёт")

    def plan(found):
        parent = name.rpartition("/")[0]
        new = (parent + "/" if parent else "") + fresh
        if new == name:
            return {}
        taken = {n.casefold() for n, _ in found} | {f.casefold() for f in _folders(found)}
        if new.casefold() in taken and new.casefold() != name.casefold():
            raise ArcError("такое имя тут уже есть")
        return {name: new}

    return _edit(path, plan, password, progress, cancel)


def new_folder(path, inside, name, password="", progress=None, cancel=None):
    """Пустая папка в архиве."""
    name = name.strip()
    if not name or "/" in name or "\\" in name or safe(name) != name:
        raise ArcError("такое имя не подойдёт")
    holder = tempfile.mkdtemp(prefix="lovi-new-")
    try:
        made = os.path.join(holder, name)
        os.mkdir(made)
        return append(path, [made], _flat(inside), password, progress, cancel)
    finally:
        shutil.rmtree(holder, ignore_errors=True)


def _edit(path, make_plan, password, progress, cancel):
    """Собирает архив заново рядом и подменяет им старый только после удачи."""
    what = kind(path)
    if what not in WRITABLE:
        raise ArcError("этот формат менять нельзя: подойдут ZIP, 7z и TAR")
    found = entries(path, password)
    locked = any(e.locked for e in found)
    if locked and not password:
        raise NeedPassword("нужен пароль")
    names = [(_flat(e.name), e.folder) for e in found]
    plan = make_plan(names)
    if not plan:
        return path
    after = [(t, d) for t, d in ((_target(n, plan), d) for n, d in names) if t]
    still = _folders(after)
    # папка, из которой забрали всё, не должна исчезнуть сама
    emptied = sorted({old.rpartition("/")[0] for old in plan if "/" in old
                      and _target(old.rpartition("/")[0], plan) == old.rpartition("/")[0]
                      and old.rpartition("/")[0] not in still})
    if os.path.getsize(path) + sum(e.size for e in found) > shutil.disk_usage(
            os.path.dirname(os.path.abspath(path))).free:
        raise ArcError("на диске не хватит места")
    meter = _Meter(sum(e.size for e in found), progress, cancel)
    part = path + ".part"
    try:
        if what == "zip":
            _edit_zip(path, part, plan, emptied, password, locked, meter)
        elif what == "7z":
            _edit_7z(path, part, found, plan, emptied, password, meter)
        else:
            _edit_tar(path, part, plan, emptied, meter)
        os.replace(part, path)
        return path
    except ArcError:
        raise
    except RuntimeError as error:  # zip так сообщает о неверном пароле
        raise NeedPassword("пароль не подошёл") from error
    except Exception as error:
        raise ArcError("не получилось изменить архив") from error
    finally:
        if os.path.exists(part):
            os.remove(part)


def _edit_zip(path, part, plan, emptied, password, locked, meter):
    with _zip(path, password) as old, _zip_writer(part, "w", password, locked) as box:
        made = box.zipinfo_cls if locked else zipfile.ZipInfo
        for info in old.infolist():
            name = _russian(info)
            new = _target(_flat(name), plan)
            if new is None:
                meter.add(info.file_size)
                continue
            fresh = made(new + "/" if info.is_dir() else new, info.date_time)
            fresh.external_attr = info.external_attr
            if info.is_dir():
                box.writestr(fresh, b"")
                continue
            fresh.compress_type = (info.compress_type if info.compress_type == zipfile.ZIP_STORED
                                   else zipfile.ZIP_DEFLATED)
            with old.open(info) as source, box.open(fresh, "w", force_zip64=True) as out:
                meter.pour(source, out)
        for folder in emptied:
            box.writestr(made(folder + "/"), b"")


def _edit_tar(path, part, plan, emptied, meter):
    with open(path, "rb") as file:
        head = file.read(6)
    how = "gz" if head.startswith(b"\x1f\x8b") else "bz2" if head.startswith(b"BZh") else \
        "xz" if head.startswith(b"\xfd7zXZ") else ""
    with tarfile.open(path) as old, tarfile.open(part, "w:" + how) as box:
        for member in old:
            new = _target(_flat(member.name), plan)
            if new is None:
                meter.add(member.size)
                continue
            data = old.extractfile(member) if member.isreg() else None
            member.name = new
            member.pax_headers.pop("path", None)
            box.addfile(member, data)
            meter.add(member.size)
        for folder in emptied:
            info = tarfile.TarInfo(folder)
            info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, int(time.time())
            box.addfile(info)


def _edit_7z(path, part, found, plan, emptied, password, meter):
    """7z править на месте нельзя: распаковываем, перекладываем и собираем заново."""
    import py7zr
    where = os.path.dirname(os.path.abspath(path))
    old = tempfile.mkdtemp(prefix=".lovi-old-", dir=where)
    new = tempfile.mkdtemp(prefix=".lovi-new-", dir=where)
    try:
        quiet = _Meter(1, None, meter.cancel)
        _unpack_into(path, old, found, password, quiet, True)
        for full, name, size in gather([os.path.join(old, n) for n in os.listdir(old)]):
            target = _target(_flat(name), plan)
            if target is None:
                meter.add(size)
                continue
            spot = os.path.join(new, *safe(target).split("/"))
            if name.endswith("/"):
                os.makedirs(spot, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(spot), exist_ok=True)
                os.replace(full, spot)
        for folder in emptied:
            os.makedirs(os.path.join(new, *safe(folder).split("/")), exist_ok=True)
        filters = [{"id": py7zr.FILTER_LZMA2, "preset": 5}]
        if password:
            filters.append({"id": py7zr.FILTER_CRYPTO_AES256_SHA256})
        top = [os.path.join(new, n) for n in sorted(os.listdir(new))]
        with py7zr.SevenZipFile(part, "w", filters=filters, password=password or None,
                                header_encryption=bool(password)) as box:
            for full, name, size in gather(top) if top else []:
                meter.add(0)
                box.write(full, name.rstrip("/"))
                meter.add(size)
    finally:
        shutil.rmtree(old, ignore_errors=True)
        shutil.rmtree(new, ignore_errors=True)


def test(path, password="", progress=None, cancel=None):
    """Проверить целостность: распаковать во временную папку и выбросить."""
    folder = tempfile.mkdtemp(prefix="lovi-check-")
    try:
        extract(path, folder, None, password, progress, cancel)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def gather(sources):
    """[(путь на диске, имя в архиве, размер)] для файлов и папок; пустые папки тоже."""
    found, taken = [], set()
    for source in sources:
        source = os.path.abspath(source)
        base = os.path.basename(source.rstrip("/\\")) or "диск"
        top, number = base, 2
        while top.casefold() in taken:
            name, ext = os.path.splitext(base)
            top, number = f"{name} ({number}){ext}", number + 1
        taken.add(top.casefold())
        if os.path.isfile(source):
            found.append((source, top, os.path.getsize(source)))
            continue
        for root, folders, files in os.walk(source):
            inner = os.path.relpath(root, source).replace("\\", "/")
            prefix = top if inner == "." else f"{top}/{inner}"
            folders.sort()
            if not files and not folders:
                found.append((root, prefix + "/", 0))
            for name in sorted(files):
                full = os.path.join(root, name)
                if os.path.isfile(full) and not os.path.islink(full):
                    found.append((full, f"{prefix}/{name}", os.path.getsize(full)))
    return found


def create(sources, target, fmt="zip", level=5, password="", progress=None, cancel=None):
    """Создать архив; возвращает путь. level 0..9. Пароль: ZIP (AES-256) и 7z."""
    items = gather(sources)
    if not items:
        raise ArcError("класть в архив нечего")
    if password and fmt == "targz":
        raise ArcError("TAR.GZ не умеет пароль: выбери ZIP или 7z")
    target = free_name(target)
    part = target + ".part"
    items = [i for i in items if os.path.abspath(i[0]) not in (target, part)]
    meter = _Meter(sum(i[2] for i in items), progress, cancel)

    try:
        if fmt == "zip":
            how = zipfile.ZIP_STORED if level == 0 else zipfile.ZIP_DEFLATED
            if password:
                import pyzipper
                box = pyzipper.AESZipFile(part, "w", compression=how, compresslevel=level or None,
                                          encryption=pyzipper.WZ_AES)
                box.setpassword(password.encode("utf-8"))
            else:
                box = zipfile.ZipFile(part, "w", how, compresslevel=level or None)
            with box:
                for full, name, size in items:
                    if name.endswith("/"):
                        box.writestr(name, b"")
                        continue
                    if password:
                        info = box.zipinfo_cls.from_file(full, name)
                    else:
                        info = zipfile.ZipInfo.from_file(full, name)
                    info.compress_type = how
                    if not password:
                        info._compresslevel = level or None
                    with open(full, "rb") as source, box.open(info, "w", force_zip64=True) as out:
                        meter.pour(source, out)
        elif fmt == "7z":
            import py7zr
            filters = [{"id": py7zr.FILTER_LZMA2, "preset": level}] if level else \
                [{"id": py7zr.FILTER_COPY}]
            if password:
                filters.append({"id": py7zr.FILTER_CRYPTO_AES256_SHA256})
            with py7zr.SevenZipFile(part, "w", filters=filters, password=password or None,
                                    header_encryption=bool(password)) as box:
                for full, name, size in items:
                    meter.add(0)
                    box.write(full, name.rstrip("/"))
                    meter.add(size)
        else:
            with tarfile.open(part, "w:gz", compresslevel=level) as box:
                for full, name, size in items:
                    info = box.gettarinfo(full, name.rstrip("/"))
                    if info.isfile():
                        with open(full, "rb") as source:
                            box.addfile(info, _Counted(source, meter))
                    else:
                        box.addfile(info)
        os.replace(part, target)
        return target
    finally:
        if os.path.exists(part):
            os.remove(part)


class _Counted:
    def __init__(self, source, meter):
        self.source, self.meter = source, meter

    def read(self, size=-1):
        block = self.source.read(size)
        self.meter.add(len(block))
        return block
