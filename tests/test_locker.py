"""Locker: шифрование и всё, что может пойти не так.

Всё происходит только во временной папке теста: домашняя папка и папка настроек тоже подменены,
а перед запиранием проверяется, что цель лежит внутри этой временной папки."""
import contextlib
import os

import pytest

from lovi.locker import keys as keymod
from lovi.locker import store, vault
from lovi.locker.vault import Refused


@pytest.fixture
def box(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    monkeypatch.setenv("LOVI_DATA", str(tmp_path / "data"))
    # на Windows временная папка теста лежит внутри LOCALAPPDATA: системные переменные убираем
    for name in ("APPDATA", "LOCALAPPDATA", "WINDIR", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(keymod, "protect", lambda d: d)
    monkeypatch.setattr(keymod, "unprotect", lambda d: d)

    real_pack = vault.pack

    def fenced_pack(source, *args, **kwargs):
        assert store.inside(source, str(tmp_path)), "тест полез за пределы временной папки"
        return real_pack(source, *args, **kwargs)

    monkeypatch.setattr(vault, "pack", fenced_pack)
    safe = store.Vault(str(tmp_path / "data" / "locker"))
    os.makedirs(safe.folder)
    safe.code, safe.private = safe.keys.create("123456")
    work = tmp_path / "work"
    (work / "Фото" / "лето" / "пусто").mkdir(parents=True)
    (work / "Фото" / "a.txt").write_bytes(b"secret-words" * 3)
    (work / "Фото" / "лето" / "big.bin").write_bytes(os.urandom(vault.CHUNK * 2 + 7))
    (work / "Фото" / "лето" / "zero").write_bytes(b"")
    safe.work = work
    return safe


def tree(root):
    out = {}
    for base, folders, files in os.walk(root):
        for name in folders + files:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root)
            if os.path.isdir(path):
                out[rel] = None
            else:
                with open(path, "rb") as src:
                    out[rel] = src.read()
    return out


def test_lock_open_relock_remove(box):
    folder = str(box.work / "Фото")
    before = tree(folder)
    ident, left = box.lock(folder)
    assert not left and not os.path.exists(folder)
    sealed = (box.work / "Фото.lovilock").read_bytes()
    assert b"secret-words" not in sealed and b"big.bin" not in sealed
    assert box.open(ident, box.private) == folder and tree(folder) == before
    assert box.relock(ident) and not os.path.exists(folder)
    assert (box.work / "Фото.lovilock").read_bytes() == sealed     # не менялось — не пересобирали
    box.open(ident, box.private)
    (box.work / "Фото" / "new.txt").write_text("new")
    (box.work / "Фото" / "a.txt").write_bytes(b"rewritten")
    after = tree(folder)
    box.relock(ident)
    assert not os.path.exists(folder)
    assert box.remove_lock(ident, box.private) == folder and tree(folder) == after
    assert not os.path.exists(folder + vault.EXT) and not box.items()


def test_single_file(box):
    path = box.work / "Фото" / "a.txt"
    ident, _ = box.lock(str(path))
    assert not path.exists()
    assert box.open(ident, box.private) == str(path) and path.read_bytes() == b"secret-words" * 3


def test_pin_and_recovery(box, tmp_path):
    with pytest.raises(Refused):
        box.keys.open_pin("000000")
    assert box.keys.open_pin("123456")
    for _ in range(keymod.FREE_TRIES):
        with pytest.raises(Refused):
            box.keys.open_pin("000000")
    with pytest.raises(keymod.Wait):
        box.keys.open_pin("123456")
    box.keys.reset_pin(box.code.lower().replace("-", " "), "9999")
    assert box.keys.open_pin("9999")
    ident, _ = box.lock(str(box.work / "Фото"))
    info, _raw = vault.read_header(box.item(ident)["box"])
    private = keymod.open_code(info["code"], box.code)          # файла и кода хватает без списка и ключей
    vault.unpack(box.item(ident)["box"], private, str(tmp_path / "elsewhere"))
    assert (tmp_path / "elsewhere" / "a.txt").read_bytes() == b"secret-words" * 3
    with pytest.raises(Refused):
        keymod.open_code(info["code"], keymod.new_code())


def test_renamed_and_moved(box):
    ident, _ = box.lock(str(box.work / "Фото"))
    renamed = str(box.work / "что-то другое")
    os.rename(box.item(ident)["box"], renamed)
    assert box.box_of(ident, box.item(ident)) == renamed       # переименовали — нашли по номеру на диске
    other = box.work / "унесли"
    other.mkdir()
    os.rename(renamed, other / "x.lovilock")
    assert box.adopt(str(other / "x.lovilock")) == ident       # перенесли — принесли мышью
    assert box.open(ident, box.private) == str(other / "Фото")


def test_renamed_while_open(box):
    folder = str(box.work / "Фото")
    ident, _ = box.lock(folder)
    box.open(ident, box.private)
    os.rename(folder, str(box.work / "Отпуск"))
    box.relock(ident)
    assert not (box.work / "Отпуск").exists() and box.item(ident)["state"] == "locked"


def test_damaged_and_truncated(box):
    ident, _ = box.lock(str(box.work / "Фото"))
    path = box.work / "Фото.lovilock"
    good = path.read_bytes()
    for bad in (good[:-1], good[:len(good) // 2], good + b"x", good[:-40] + bytes(40)):
        path.write_bytes(bad)
        with pytest.raises(Refused):
            box.open(ident, box.private)
        assert not (box.work / "Фото").exists() and not (box.work / ("Фото" + vault.PART)).exists()
        assert box.item(ident)["state"] == "locked"


def test_failed_check_keeps_original(box, monkeypatch):
    folder = str(box.work / "Фото")
    before = tree(folder)
    monkeypatch.setattr(vault, "_read", lambda *a, **k: {})      # копия «не сошлась»
    with pytest.raises(Refused):
        box.lock(folder)
    assert tree(folder) == before and not box.items()
    assert sorted(os.listdir(box.work)) == ["Фото"]


@pytest.mark.parametrize("survive", [0, 1, 3])
def test_power_cut_while_removing(box, monkeypatch, survive):
    """Выключили питание посреди удаления оригиналов: запертая копия цела, доубираем после запуска."""
    folder = str(box.work / "Фото")
    before = tree(folder)
    real, count, ident = os.remove, [0], None

    def cut(path):
        if count[0] >= survive:
            raise KeyboardInterrupt
        count[0] += 1
        real(path)

    for step in ("lock", "relock"):
        count[0] = 0
        with monkeypatch.context() as patch:
            patch.setattr(os, "remove", cut)
            with pytest.raises(KeyboardInterrupt) if survive < 3 else contextlib.nullcontext():
                box.lock(folder) if step == "lock" else box.relock(ident)
        box.recover()
        (ident,) = box.items()
        assert box.item(ident)["state"] == "locked" and not os.path.exists(folder)
        box.open(ident, box.private)
        assert tree(folder) == before


def test_changed_file_is_never_deleted(box):
    folder = str(box.work / "Фото")
    manifest = vault.pack(folder, str(box.work / "c.lovilock"), box.keys.public(), box.keys.code_blob(), "x")
    (box.work / "Фото" / "a.txt").write_bytes(b"changed after encryption")
    (box.work / "Фото" / "late.txt").write_bytes(b"late")
    assert sorted(vault.remove(folder, manifest)) == ["a.txt", "late.txt"]
    assert (box.work / "Фото" / "a.txt").read_bytes() == b"changed after encryption"


def test_emptied_folder_does_not_overwrite(box):
    folder = str(box.work / "Фото")
    ident, _ = box.lock(folder)
    box.open(ident, box.private)
    sealed = (box.work / "Фото.lovilock").read_bytes()
    for name in ("a.txt", "лето/big.bin", "лето/zero"):
        os.remove(os.path.join(folder, name))
    os.rmdir(os.path.join(folder, "лето", "пусто"))
    os.rmdir(os.path.join(folder, "лето"))
    with pytest.raises(Refused):
        box.relock(ident)
    assert (box.work / "Фото.lovilock").read_bytes() == sealed


def test_forbidden_places(box, tmp_path):
    """Только спрашиваем «можно ли», ничего не запирая."""
    user = os.path.expanduser("~")
    assert store.inside(user, str(tmp_path))
    for path in (os.path.abspath(os.sep), user, os.path.join(user, "Desktop"), str(tmp_path / "data" / "locker"), str(tmp_path)):
        assert store.forbidden(path), path
    assert not store.forbidden(str(box.work / "Фото"))


def test_unsafe_names(tmp_path):
    for rel in ("..", "a/../b", "/etc/passwd", "a//b", "a\\b"):
        with pytest.raises(Refused):
            vault.safe_join(str(tmp_path), rel)


def test_keeper_relocks_when_lovi_is_gone(box, monkeypatch):
    from lovi.locker import keeper
    said = []
    monkeypatch.setattr(keeper, "notify", said.append)
    folder = str(box.work / "Фото")
    ident, _ = box.lock(folder)
    box.open(ident, box.private)
    with store.guard_file(os.path.join(box.folder, "alive"), wait=False):
        assert keeper.step(box, set()) and os.path.exists(folder)      # LOVI жива, время не вышло
    assert not keeper.step(box, set()) and not os.path.exists(folder)   # LOVI убили
    box.open(ident, box.private, minutes=0)
    with store.guard_file(os.path.join(box.folder, "alive"), wait=False):
        assert not keeper.step(box, set()) and not os.path.exists(folder)   # вышло время
    box.open(ident, box.private, tied=False)                     # двойным щелчком, без LOVI
    assert keeper.step(box, set()) and os.path.exists(folder)    # сразу не запирает
    monkeypatch.setattr(keeper, "screen_locked", lambda: True)
    assert not keeper.step(box, set()) and not os.path.exists(folder)
    assert not said


def test_nothing_is_written_until_the_code_is_seen(tmp_path, monkeypatch):
    monkeypatch.setattr(keymod, "protect", lambda d: d)
    monkeypatch.setattr(keymod, "unprotect", lambda d: d)
    safe = keymod.Keys(str(tmp_path))
    code, _private, data = safe.make("2580")
    assert not safe.ready and len(code.replace("-", "")) == 24
    safe.write(data)
    assert safe.open_pin("2580")


def test_empty_folder_really_locks(box):
    """В 3.175 пустая папка «запиралась», но оставалась на месте открытой."""
    folder = box.work / "Test"
    folder.mkdir()
    ident, left = box.lock(str(folder))
    assert not left and not folder.exists() and box.exposed(ident, box.item(ident)) is None
    box.open(ident, box.private)
    (folder / "Insomnia.mp4").write_bytes(b"video")             # положили в открытую — запрётся вместе с ней
    box.relock(ident)
    assert not folder.exists()
    box.open(ident, box.private)
    assert (folder / "Insomnia.mp4").read_bytes() == b"video"


def test_broken_lock_from_3175_is_repaired(box):
    """Запись «Заперто, 0 Б», а рядом открытая папка с файлом: видно, что не заперто, и чинится одним замком."""
    folder = box.work / "Test"
    folder.mkdir()
    ident, _ = box.lock(str(folder))
    folder.mkdir()                                              # как осталось после 3.175
    (folder / "Insomnia.mp4").write_bytes(b"video")
    assert box.exposed(ident, box.item(ident)) == "beside"
    again, left = box.lock(str(folder))
    assert again == ident and not left and not folder.exists() and list(box.items()) == [ident]
    box.open(ident, box.private)
    assert (folder / "Insomnia.mp4").read_bytes() == b"video"


def test_never_locked_while_originals_remain(box, monkeypatch):
    """Не убралось — значит «не всё заперто», а не «заперто»."""
    folder = str(box.work / "Фото")
    real = os.rmdir

    def stuck(path):
        if os.path.basename(path) != "Фото":
            real(path)
        else:
            raise PermissionError(13, "занято")

    with monkeypatch.context() as patch:
        patch.setattr(os, "rmdir", stuck)
        ident, left = box.lock(folder)
    assert left == ["Фото"] and box.exposed(ident, box.item(ident)) == "left"
    assert box.finish(ident) == [] and not os.path.exists(folder)
    assert box.exposed(ident, box.item(ident)) is None
    os.mkdir(folder)                                       # новая папка с тем же именем не заперта
    assert box.exposed(ident, box.item(ident)) == "beside"


def test_cloud_folder_is_not_a_link(box, monkeypatch):
    real = os.lstat

    class Cloud:
        def __init__(self, info, tag):
            self.st_mode, self.st_reparse_tag, self.st_file_attributes = info.st_mode, tag, 0x400

    for tag, link in ((0x9000001A, False), (0xA0000003, True), (0xA000000C, True)):
        with monkeypatch.context() as patch:
            patch.setattr(os, "lstat", lambda path, tag=tag: Cloud(real(path), tag))
            assert vault.is_link(str(box.work / "Фото")) is link


@pytest.mark.skipif(os.name != "nt", reason="атрибут «только чтение» у папки мешает только в Windows")
def test_read_only_folder_is_removed(box):
    folder = box.work / "Фото"
    for path in (folder, folder / "лето", folder / "a.txt"):
        os.chmod(path, 0o444)
    ident, left = box.lock(str(folder))
    assert not left and not folder.exists()


@pytest.mark.skipif(os.name != "nt", reason="открытый файл нельзя удалить только в Windows")
def test_file_held_by_another_program_refuses(box):
    folder = box.work / "Фото"
    with open(folder / "a.txt", "rb"):
        with pytest.raises(Refused):
            box.lock(str(folder))
    assert (folder / "a.txt").exists() and not box.items()
