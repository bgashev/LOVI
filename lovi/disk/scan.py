"""Что занимает место: обход диска, виды файлов, крупнейшие, одинаковые, удаление в корзину."""
import hashlib
import heapq
import os
import shutil
import stat
import sys
import time
from pathlib import Path

OWN = 512 * 1024   # файлы меньше складываются в одну строку «мелкие», чтобы не есть память
TOP = 300
REPARSE = 0x400    # ссылки и точки соединения Windows: по ним не ходим
CLOUD = 0x400000 | 0x40000  # файл лежит только в облаке (OneDrive): место не занимает

KINDS = (
    ("video", "Видео", "#FF5C39", "mp4 mov mkv avi webm m4v mts m2ts wmv flv mpg mpeg ts vob"),
    ("photo", "Фото", "#F2A93B", "jpg jpeg png gif webp heic heif tif tiff bmp raw cr2 cr3 nef arw dng"),
    ("design", "Макеты и проекты", "#9B6BF0", "psd psb ai cdr eps indd fig xd aep prproj flp als blend svg"),
    ("audio", "Музыка и звук", "#2F9E6E", "mp3 wav flac aac m4a ogg opus aif aiff wma mid"),
    ("docs", "Документы", "#3D8BEA", "pdf doc docx xls xlsx ppt pptx txt rtf csv odt pages key numbers"),
    ("archive", "Архивы и образы", "#B58863", "zip rar 7z tar gz bz2 xz iso img dmg cab"),
    ("apps", "Программы и игры", "#E5659A", "exe msi dll sys pak bin dat so dylib apk ipa jar app pkg"),
    ("other", "Остальное", "#6F7FA8", ""),
)
NAMES = {key: name for key, name, _, _ in KINDS}
COLORS = {key: color for key, _, color, _ in KINDS}
BY_EXT = {"." + e: key for key, _, _, extensions in KINDS for e in extensions.split()}


def kind_of(name):
    return BY_EXT.get(os.path.splitext(name)[1].lower(), "other")


def human(size):
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit in ("Б", "КБ") or size >= 100 else \
                f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.2f} ТБ"


class Node:
    __slots__ = ("name", "parent", "size", "files", "folder", "children", "mtime")

    def __init__(self, name, parent=None, folder=True, size=0, mtime=0):
        self.name, self.parent, self.folder = name, parent, folder
        self.size, self.mtime = size, mtime
        self.files = 0 if folder else 1
        self.children = [] if folder else None

    @property
    def path(self):
        parts, node = [], self
        while node:
            parts.append(node.name)
            node = node.parent
        return os.path.join(*reversed(parts))

    @property
    def real(self):
        """False у сборной строки «мелкие файлы»."""
        return self.mtime >= 0


_fresh = {}     # папка -> готовый разбор: чтобы чат и «LOVI Память» не считали одно дважды
KEEP = 2        # дерево большого диска занимает много памяти, держим только последние


def _spot(path):
    return os.path.normcase(os.path.abspath(path))


def remember(path, result):
    _fresh.pop(_spot(path), None)
    _fresh[_spot(path)] = result
    while len(_fresh) > KEEP:
        _fresh.pop(next(iter(_fresh)))


def recall(path):
    """Уже посчитанный разбор этой папки или None."""
    return _fresh.get(_spot(path))


class Result:
    def __init__(self, root):
        self.root = root
        self.kinds = {key: [0, 0] for key, _, _, _ in KINDS}  # байты, штуки
        self.heap = []
        self.denied = 0
        self.cancelled = False
        self.seconds = 0.0

    def top(self, kind=None):
        items = sorted(self.heap if kind is None else self.by_kind.get(kind, []),
                       key=lambda x: -x[0])
        return [node for _, _, node in items]


def _occupied(info):
    if getattr(info, "st_file_attributes", 0) & CLOUD:
        return 0
    blocks = getattr(info, "st_blocks", None)
    # на Mac/Linux считаем занятые блоки: сжатые и разреженные файлы не завышаются
    return min(info.st_size, blocks * 512) if blocks is not None else info.st_size


def scan(path, progress=None, cancel=None):
    """Обойти папку или диск. progress(байты, файлы, где сейчас)."""
    began = time.monotonic()
    path = os.path.abspath(path)
    root = Node(path)
    result = Result(root)
    result.by_kind = {key: [] for key in result.kinds}
    try:
        device = os.stat(path).st_dev
    except OSError:
        device = None
    stack, order = [(root, path)], []
    seen_links = set()
    total = count = 0
    told = 0.0
    serial = 0
    while stack:
        if cancel and cancel():
            result.cancelled = True
            break
        node, folder = stack.pop()
        order.append(node)
        try:
            entries = os.scandir(folder)
        except OSError:
            result.denied += 1
            continue
        small_size = small_count = 0
        try:
            with entries:
                for entry in entries:
                    try:
                        info = entry.stat(follow_symlinks=False)
                        mode = info.st_mode
                        if stat.S_ISDIR(mode):
                            if getattr(info, "st_file_attributes", 0) & REPARSE:
                                continue
                            # чужой диск (и второй вид того же в macOS) не считаем
                            if os.name != "nt" and (os.lstat(entry.path).st_dev != device
                                                    or entry.path == "/System/Volumes"):
                                continue
                            child = Node(entry.name, node)
                            node.children.append(child)
                            stack.append((child, entry.path))
                            continue
                        if not stat.S_ISREG(mode):
                            continue
                        if os.name != "nt" and info.st_nlink > 1:  # жёсткая ссылка: один раз
                            key = (info.st_dev, info.st_ino)
                            if key in seen_links:
                                continue
                            seen_links.add(key)
                        size = _occupied(info)
                    except OSError:
                        result.denied += 1
                        continue
                    total += size
                    count += 1
                    kind = kind_of(entry.name)
                    result.kinds[kind][0] += size
                    result.kinds[kind][1] += 1
                    if size >= OWN:
                        child = Node(entry.name, node, False, size, info.st_mtime)
                        node.children.append(child)
                        serial += 1
                        for heap in (result.heap, result.by_kind[kind]):
                            if len(heap) < TOP:
                                heapq.heappush(heap, (size, serial, child))
                            elif size > heap[0][0]:
                                heapq.heapreplace(heap, (size, serial, child))
                    else:
                        small_size += size
                        small_count += 1
        except OSError:
            result.denied += 1
        if small_count:
            rest = Node(f"Мелкие файлы ({small_count})", node, False, small_size, -1)
            rest.files = small_count
            node.children.append(rest)
        now = time.monotonic()
        if progress and now - told > .15:
            told = now
            progress(total, count, folder)
    for node in reversed(order):  # снизу вверх: размеры папок
        node.size = sum(c.size for c in node.children)
        node.files = sum(c.files for c in node.children)
        node.children.sort(key=lambda c: -c.size)
    result.seconds = time.monotonic() - began
    return result


def forget(result, node):
    """Убрать удалённое из дерева и поправить все размеры."""
    parent = node.parent
    if not parent or node not in parent.children:
        return
    parent.children.remove(node)
    up = parent
    while up:
        up.size -= node.size
        up.files -= node.files
        up = up.parent

    def inside(item):
        while item:
            if item is node:
                return True
            item = item.parent
        return False

    for heap in (result.heap, *result.by_kind.values()):
        heap[:] = [x for x in heap if not inside(x[2])]
        heapq.heapify(heap)
    gone = [node]
    while gone:
        item = gone.pop()
        if item.folder:
            gone += item.children
        elif item.real:
            kind = kind_of(item.name)
            result.kinds[kind][0] -= item.size
            result.kinds[kind][1] -= 1


def protected(path):
    """То, что удалять отсюда не даём: система и сами корни."""
    p = os.path.normcase(os.path.abspath(path))
    home = os.path.normcase(str(Path.home()))
    if p == os.path.dirname(p) or p == home or home.startswith(p + os.sep):
        return True
    if sys.platform == "win32":
        drive = os.path.splitdrive(p)[0] + "\\"
        guarded = ["windows", "program files", "program files (x86)", "programdata",
                   "$recycle.bin", "system volume information", "recovery", "boot",
                   "pagefile.sys", "hiberfil.sys", "swapfile.sys"]
        for name in guarded:
            full = os.path.normcase(drive + name)
            if p == full or p.startswith(full + os.sep):
                return True
        return p == os.path.normcase(os.path.join(home, "appdata"))
    for full in ("/system", "/library", "/bin", "/sbin", "/usr", "/private", "/etc", "/var",
                 "/boot", "/lib", "/applications"):
        if sys.platform == "darwin":
            low = p.lower()
        else:
            low = p
            if full == "/applications":
                continue
        if (low == full or low.startswith(full + "/")) and not low.startswith("/var/folders") \
                and not low.startswith("/private/var/folders"):
            return not (full == "/applications" and low.count("/") >= 2)
    return p == os.path.join(home, "Library")


def _digest(path, limit=None, cancel=None):
    check = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as file:
        if limit:
            check.update(file.read(limit))
        else:
            for chunk in iter(lambda: file.read(1 << 20), b""):
                if cancel and cancel():
                    raise InterruptedError
                check.update(chunk)
    return check.hexdigest()


def duplicates(root, progress=None, cancel=None, least=1024 * 1024):
    """Одинаковые файлы: сначала по размеру, потом по началу, потом целиком.
    Возвращает группы [узлы], самые выгодные первыми."""
    sizes, stack = {}, [root]
    while stack:
        for child in stack.pop().children:
            if child.folder:
                stack.append(child)
            elif child.real and child.size >= least:
                sizes.setdefault(child.size, []).append(child)
    candidates = [nodes for nodes in sizes.values() if len(nodes) > 1]
    groups = []
    for limit in (65536, None):
        total = sum(n.size if limit is None else limit for g in candidates for n in g) or 1
        done, narrowed = 0, []
        for group in candidates:
            found = {}
            for node in group:
                if cancel and cancel():
                    return []
                try:
                    if os.path.getsize(node.path) < node.size:
                        continue
                    key = (os.path.getsize(node.path), _digest(node.path, limit, cancel))
                    found.setdefault(key, []).append(node)
                except InterruptedError:
                    return []
                except OSError:
                    pass
                done += node.size if limit is None else limit
                if progress:
                    progress(min(1.0, done / total))
            narrowed += [g for g in found.values() if len(g) > 1]
        candidates = narrowed
    groups = sorted(candidates, key=lambda g: -g[0].size * (len(g) - 1))
    return groups


def volumes():
    """Диски: (путь, имя, всего, свободно)."""
    found = []
    if sys.platform == "win32":
        import ctypes
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask >> i & 1]
        names = [f"Диск {r[0]}:" for r in roots]
    else:
        roots, names = ["/"], ["Этот Mac" if sys.platform == "darwin" else "Система"]
        if sys.platform == "darwin":
            for entry in sorted(Path("/Volumes").iterdir()) if os.path.isdir("/Volumes") else []:
                if os.path.ismount(entry) and not entry.is_symlink():
                    roots.append(str(entry))
                    names.append(entry.name)
    for path, name in zip(roots, names):
        try:
            usage = shutil.disk_usage(path)
        except OSError:
            continue
        if usage.total:
            found.append((path, name, usage.total, usage.free))
    return found


def squarify(values, x, y, w, h):
    """Прямоугольники «древовидной карты» для чисел по убыванию, близкие к квадратам."""
    total = float(sum(values))
    if not values or total <= 0 or w <= 0 or h <= 0:
        return []
    areas = [v / total * w * h for v in values]
    rects, row, i = [], [], 0

    def worst(items, side):
        s = sum(items)
        return max(side * side * max(items) / (s * s), s * s / (side * side * min(items)))

    while i < len(areas):
        side = min(w, h)
        item = max(areas[i], 1e-9)
        if not row or (side > 0 and worst(row + [item], side) <= worst(row, side)):
            row.append(item)
            i += 1
            if i < len(areas):
                continue
        s = sum(row)
        if w >= h:
            wide, at = s / h if h else 0, y
            for a in row:
                tall = a / wide if wide else 0
                rects.append((x, at, wide, tall))
                at += tall
            x, w = x + wide, w - wide
        else:
            tall, at = s / w if w else 0, x
            for a in row:
                wide = a / tall if tall else 0
                rects.append((at, y, wide, tall))
                at += wide
            y, h = y + tall, h - tall
        row = []
    return rects
