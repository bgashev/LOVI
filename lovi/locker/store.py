"""Что заперто и в каком оно состоянии. Список лежит в locker/items.json, всё меняется под общим замком
(LOVI, сторож и повторный запуск не мешают друг другу) и переживает сбой на любом шаге.

Состояния записи:
  sealing  зашифровано и проверено, убираю оригиналы      → после сбоя доубираю
  locked   заперто
  opening  разворачиваю                                    → после сбоя стираю недоразвёрнутое
  open     открыто на время: обычные файлы на прежнем месте → запирается обратно без PIN

Перед любым удалением состояние сначала записывается на диск, и удаляется только то, что совпадает
с описью зашифрованного."""
import contextlib
import os
import sys
import time
import uuid

from .. import store as app_store
from . import vault
from .keys import Keys, read_json, write_json
from .vault import EXT, PART, Refused

OPEN_MINUTES = 10
USER_FOLDERS = ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "OneDrive", "Library")


def home():
    path = os.path.join(app_store.data_dir(), "locker")
    os.makedirs(path, exist_ok=True)
    return path


def inside(path, folder):
    path, folder = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def forbidden(path):
    """Почему это нельзя запирать, или None. Замок на системной папке сломал бы компьютер."""
    path = os.path.abspath(path)
    user = os.path.expanduser("~")
    if os.path.dirname(path) == path:
        return "Целый диск запирать нельзя: выбери папку"
    whole = [user, *(os.path.join(user, name) for name in USER_FOLDERS)]
    # сама папка пользователя и всё, внутри чего она лежит, тоже нельзя
    if inside(user, path) or any(os.path.normcase(path) == os.path.normcase(p) for p in whole):
        return "Эту папку целиком нельзя: выбери что-то внутри неё"
    systems = [os.environ.get(n) for n in ("WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData", "APPDATA", "LOCALAPPDATA")]
    if sys.platform == "darwin":
        systems += ["/System", "/Library", "/Applications", "/usr", "/bin", os.path.join(user, "Library")]
    systems.append(str(app_store.data_dir()))
    if getattr(sys, "frozen", False):
        systems.append(os.path.dirname(sys.executable))
    for place in filter(None, systems):
        if inside(path, place) or inside(place, path):
            return "Это системное место: замок на нём сломал бы программы"
    if path.lower().endswith((EXT, PART)):
        return "Это уже запертый файл"
    return None


def free_name(path):
    """path или «имя (2)», если занято."""
    if not os.path.lexists(path):
        return path
    stem, ext = (path, "") if os.path.isdir(path) else os.path.splitext(path)
    number = 2
    while os.path.lexists(f"{stem} ({number}){ext}"):
        number += 1
    return f"{stem} ({number}){ext}"


@contextlib.contextmanager
def guard_file(path, wait=True):
    """Один процесс за раз. Замок отпускает сама система, если процесс убить."""
    handle = open(path, "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            handle.seek(0)
            while True:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if not wait:
                        raise Refused("Locker уже занят этим") from None
                    time.sleep(.2)
        else:
            import fcntl
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
            except OSError:
                raise Refused("Locker уже занят этим") from None
        yield
    finally:
        if sys.platform == "win32":
            import msvcrt
            with contextlib.suppress(OSError):
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        handle.close()


class Vault:
    def __init__(self, folder=None):
        self.folder = folder or home()
        self.path = os.path.join(self.folder, "items.json")
        self.keys = Keys(self.folder)

    # --- список ---
    def items(self):
        try:
            return read_json(self.path)
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            raise Refused("Список Locker повреждён: запертые файлы .lovilock целы, добавь их заново") from None

    def item(self, ident):
        found = self.items().get(ident)
        if found is None:
            raise Refused("Этой записи уже нет")
        return found

    # два замка: busy держат всё долгое дело (шифрование), write — только миг записи списка,
    # поэтому окно не замирает, пока в фоне идёт большая папка
    def _write(self):
        return guard_file(os.path.join(self.folder, "write"))

    def _save(self, ident, record):
        with self._write():
            data = self.items()
            if record is None:
                data.pop(ident, None)
            else:
                data[ident] = record
            write_json(self.path, data)

    def _patch(self, ident, **fields):
        """Поправить пару полей, не затирая то, что тем временем записал другой."""
        with self._write():
            data = self.items()
            if ident in data:
                data[ident].update(fields)
                write_json(self.path, data)

    @contextlib.contextmanager
    def _busy(self):
        with guard_file(os.path.join(self.folder, "busy")):
            yield

    def opened(self):
        return {i: r for i, r in self.items().items() if r["state"] != "locked"}

    # --- запереть ---
    def lock(self, source, progress=None):
        source = os.path.abspath(source)
        why = forbidden(source)
        if why:
            raise Refused(why)
        public, code = self.keys.public(), self.keys.code_blob()
        with self._busy():
            for record in self.items().values():
                for other in (record["box"], record["at"] if record["state"] != "locked" else None):
                    if other and (inside(other, source) or inside(source, other)):
                        raise Refused("Здесь уже есть запертое: сначала разберись с ним")
            busy = vault.held(source)
            if busy:
                raise Refused(f"Сначала закрой «{busy[0]}»: он открыт в другой программе")
            box, ident = free_name(source + EXT), uuid.uuid4().hex
            # пустой замок на это же место (в 3.175 папка после него оставалась открытой): не плодим второй
            for old, record in self.items().items():
                if (record["state"] == "locked" and not record.get("size")
                        and os.path.normcase(record["at"]) == os.path.normcase(source) and self._is_box(record["box"], old)):
                    box, ident = record["box"], old
            record = {"name": os.path.basename(source), "kind": "file" if os.path.isfile(source) else "dir",
                      "box": box, "at": source, "added": int(time.time()), "size": vault.size_of(source)}
            manifest = vault.pack(source, box, public, code, ident, progress)
            record.update(state="sealing", manifest=manifest, box_id=vault.file_id(box))
            self._save(ident, record)
            left = self._finish(ident, record)
        return ident, left

    def _finish(self, ident, record):
        """Из sealing в locked: убрать оригиналы, совпадающие с описью."""
        # пустая опись — тоже опись: пустую папку надо убрать
        left = vault.remove(record["at"], record["manifest"]) if record.get("manifest") is not None else []
        for extra in ("file_id", "until"):
            record.pop(extra, None)
        if not left:
            record.pop("manifest", None)        # остались файлы — опись нужна, чтобы доубрать
        record["state"] = "locked"
        record["left"] = left[:20]      # что не убралось и лежит незапертым
        self._save(ident, record)
        return left

    def finish(self, ident):
        """«Дозапереть»: ещё раз убрать то, что в прошлый раз не убралось."""
        with self._busy():
            record = self.item(ident)
            if record["state"] != "locked" or not record.get("left") or record.get("manifest") is None:
                return []
            return self._finish(ident, record)

    def exposed(self, ident, record):
        """Что лежит незапертым там, откуда забрали: None, "left" (не доубрано) или "beside" (новое)."""
        if record["state"] != "locked" or not os.path.lexists(record["at"]):
            return None
        if record.get("left"):
            return "left"
        return "beside"

    # --- найти уехавшее ---
    def box_of(self, ident, record):
        """Где сейчас запертый файл: переименовали или перенесли — находим и запоминаем."""
        box = record["box"]
        if self._is_box(box, ident):
            return box
        found = vault.find_by_id(record.get("box_id"), box)
        if found and self._is_box(found, ident):
            record["box"] = found
            self._patch(ident, box=found)
            return found
        return None

    @staticmethod
    def _is_box(path, ident):
        try:
            return vault.read_header(path)[0]["id"] == ident
        except Refused:
            return False

    def adopt(self, box):
        """Принести запертый файл: переехавший, переименованный или с другого компьютера."""
        box = os.path.abspath(box)
        info, _ = vault.read_header(box)
        ident = info["id"]
        record = self.items().get(ident)
        if record and record["state"] != "locked":
            return ident
        if record and self._is_box(record["box"], ident) and os.path.normcase(record["box"]) != os.path.normcase(box):
            return ident        # это копия уже известного: держим первый
        name = os.path.basename(info["name"]) or "Без имени"
        record = dict(record or {"added": int(time.time()), "size": os.path.getsize(box)},
                      name=name, kind=info["kind"], box=box, box_id=vault.file_id(box), state="locked",
                      at=os.path.join(os.path.dirname(box), name))
        self._save(ident, record)
        return ident

    def foreign(self, ident):
        """Заперт другим сейфом (принесли с другого компьютера): нужен его код восстановления."""
        box = self.box_of(ident, self.item(ident))
        if not box or not self.keys.ready:
            return False
        return vault.unb64(vault.read_header(box)[0]["pub"]) != self.keys.public()

    # --- открыть ---
    def open(self, ident, private, minutes=OPEN_MINUTES, progress=None, tied=True):
        """Развернуть на прежнее место на время. Возвращает путь.

        tied — открыли из самой LOVI: с её закрытием запереть. Двойной щелчок по файлу LOVI не держит."""
        with self._busy():
            record = self.item(ident)
            if record["state"] == "open":
                record["until"] = time.time() + minutes * 60
                self._save(ident, record)
                return record["at"]
            if record["state"] == "sealing":
                self._finish(ident, record)
            elif record["state"] == "opening":
                self._unfinished(ident, record)
            box = self.box_of(ident, record)
            if not box:
                raise Refused("Запертый файл не нахожу: перенеси его сюда мышью")
            parent = os.path.dirname(record["at"])
            if not os.path.isdir(parent):
                parent = os.path.dirname(box)
            dest = free_name(os.path.join(parent, record["name"]))
            record.update(state="opening", at=dest, tied=tied)
            self._save(ident, record)
            try:
                manifest = vault.unpack(box, private, dest, progress)
            except BaseException:
                record["state"] = "locked"
                self._save(ident, record)
                raise
            record.update(state="open", manifest=manifest, file_id=vault.file_id(dest), until=time.time() + minutes * 60)
            self._save(ident, record)
        return dest

    def keep_open(self, ident, minutes=OPEN_MINUTES):
        self._patch(ident, until=time.time() + minutes * 60)

    def where_open(self, ident, record):
        """Открытое сейчас — даже если его переименовали или перенесли."""
        ident_on_disk, at = record.get("file_id"), record["at"]
        if os.path.lexists(at) and (not ident_on_disk or vault.file_id(at) == ident_on_disk):
            return at
        found = vault.find_by_id(ident_on_disk, at)
        if found:
            record["at"] = found
            self._patch(ident, at=found)
            return found
        return at if os.path.lexists(at) else None

    # --- запереть обратно: PIN не нужен ---
    def relock(self, ident, progress=None, only_due=False):
        """True — заперто. Refused — пока нельзя (причина в тексте), открытое остаётся как есть."""
        with self._busy():
            record = self.item(ident)
            if record["state"] == "locked":
                return True
            if record["state"] == "sealing":
                self._finish(ident, record)
                return True
            if record["state"] == "opening":       # прервали на развёртывании
                self._unfinished(ident, record)
                if record["state"] == "locked":
                    return True
            if only_due and record.get("until", 0) > time.time():
                return False
            at = self.where_open(ident, record)
            box = self.box_of(ident, record)
            if at is None:
                if not box:
                    raise Refused("Не нахожу ни открытое, ни запертый файл")
                record["state"] = "locked"       # открытое унесли целиком: прежняя запертая копия цела
                record["lost"] = True
                self._save(ident, record)
                return True
            manifest = record.get("manifest")
            busy = vault.held(at)
            if busy:
                raise Refused(f"Закрой «{busy[0]}», и я запру «{record['name']}»")
            if box and manifest is not None and vault.same(at, manifest):
                record["state"] = "sealing"
                record["manifest"] = self._restat(at, manifest)
                self._save(ident, record)
                self._finish(ident, record)
                return True
            if manifest and box and not any(
                    os.path.lexists(os.path.join(at, *rel.split("/")) if rel else at) for rel in manifest):
                raise Refused(f"В открытой папке «{record['name']}» не осталось ничего из запертого: старую копию не трогаю")
            why = forbidden(at)
            if why:
                raise Refused(why)
            target = box or free_name(at + EXT)
            previous = vault.read_header(box)[0] if box else None
            public = vault.unb64(previous["pub"]) if previous else self.keys.public()
            code = previous["code"] if previous else self.keys.code_blob()
            manifest = vault.pack(at, target, public, code, ident, progress)
            record.update(state="sealing", manifest=manifest, box=target, box_id=vault.file_id(target),
                          size=vault.size_of(at), name=os.path.basename(at))
            record.pop("lost", None)
            self._save(ident, record)
            self._finish(ident, record)
        return True

    @staticmethod
    def _restat(at, manifest):
        """Содержимое то же — обновить времена, чтобы удаление не сверяло каждый файл второй раз."""
        fresh = dict(manifest)
        for rel, _path, folder, size, mtime in vault.scan(at):
            if not folder and rel in fresh:
                fresh[rel] = [size, fresh[rel][1], mtime]
        return fresh

    def relock_all(self, due=None):
        """Запереть открытое (все или те, для кого due(запись) истинно, и те, чьё время вышло).
        Возвращает причины по тем, что пока не получилось."""
        troubles = []
        for ident, record in list(self.opened().items()):
            try:
                self.relock(ident, only_due=due is not None and not due(record))
                after = self.items().get(ident) or {}
                if after.get("state") == "locked" and after.get("left"):
                    troubles.append(f"«{after['name']}»: заперто не всё, открой LOVI → Locker")
            except (Refused, OSError) as error:
                troubles.append(str(error))
        return troubles

    # --- снять замок насовсем ---
    def remove_lock(self, ident, private, progress=None):
        """Вернуть обычные файлы и стереть запертую копию. Копия стирается только после полной развёртки."""
        record = self.item(ident)
        dest = None
        if record["state"] == "open":
            at = self.where_open(ident, record)
            if at and record.get("manifest") is not None and vault.same(at, record["manifest"]):
                dest = at
            else:
                self.relock(ident)
        if dest is None:
            dest = self.open(ident, private, progress=progress)
        with self._busy():
            record = self.item(ident)
            box = self.box_of(ident, record)
            if box and os.path.lexists(dest):
                vault._unprotect(box)
                os.remove(box)
            self._save(ident, None)
        return dest

    def forget(self, ident):
        """Убрать из списка запись, чей файл пропал. Сам файл не трогаем."""
        record = self.item(ident)
        if record["state"] == "locked" and not self.box_of(ident, record):
            self._save(ident, None)

    def _unfinished(self, ident, record):
        """Развёртывание оборвали: недописанное стереть, дописанное считать открытым."""
        vault.wipe(record["at"] + PART)
        if os.path.lexists(record["at"]):      # успело развернуться целиком: переименование — последний шаг
            record.update(state="open", manifest=None, file_id=vault.file_id(record["at"]), until=0)
        else:
            record["state"] = "locked"
        self._save(ident, record)

    # --- после сбоя ---
    def recover(self):
        """Довести до конца то, что прервали: выключили питание, убили в диспетчере задач."""
        with self._busy():
            for ident, record in list(self.items().items()):
                try:
                    if record["state"] == "sealing":
                        self._finish(ident, record)
                    elif record["state"] == "opening":
                        self._unfinished(ident, record)
                    vault.wipe(record["box"] + PART)
                except (Refused, OSError):
                    pass
