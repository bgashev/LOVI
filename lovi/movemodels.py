"""Переезд нейросетей в другую папку или на другой диск.

Сначала копируем всё, сверяем размеры и только потом меняем адрес и стираем старое: если свет погаснет
посередине, прежние файлы на месте. Что занято и не стёрлось, дочищаем при следующем запуске."""
import json
import os
import shutil
from pathlib import Path

from . import store
from .convert import Failed
from .modelload import SPARE, words
from .pdfmaker import Cancelled

NAME, REST = "LOVI Models", "models.rest"
BLOCK = 4 << 20


def spot(folder):
    """Своя папка внутри выбранной: с чужими файлами модели не смешиваем."""
    folder = Path(folder)
    return folder if folder.name == NAME else folder / NAME


def drive(path):
    """Чем один диск отличается от другого."""
    path = Path(path)
    name = os.path.splitdrive(str(path))[0]
    if name:
        return name.upper()
    while not path.exists() and path != path.parent:
        path = path.parent
    return str(path.stat().st_dev)


def files(folder, items=None):
    """Относительные пути всех файлов: целиком или только из названных подпапок."""
    folder = Path(folder)
    roots = [folder] if items is None else [folder / name for name in items]
    return [f.relative_to(folder) for root in roots if root.is_dir() for f in sorted(root.rglob("*")) if f.is_file()]


def size(folder, items=None):
    total = 0
    for name in files(folder, items):
        try:
            total += (Path(folder) / name).stat().st_size
        except OSError:
            pass
    return total


def ai_items(folder):
    """Модели LOVI AI в папке: только свои, у каждой рядом паспорт. Чужое в этой папке не трогаем."""
    try:
        return [d.name for d in sorted(Path(folder).iterdir()) if d.is_dir() and (d / "model.json").is_file()]
    except OSError:
        return []


def _copy(source, target, step, cancelled):
    whole = source.stat().st_size
    if target.is_file() and target.stat().st_size == whole:
        return step(whole)
    target.parent.mkdir(parents=True, exist_ok=True)
    draft = target.with_name(target.name + ".move")
    try:
        with open(source, "rb") as a, open(draft, "wb") as b:
            while True:
                if cancelled():
                    raise Cancelled()
                block = a.read(BLOCK)
                if not block:
                    break
                b.write(block)
                step(len(block))
        if draft.stat().st_size != whole:
            raise Failed("файл скопировался не целиком, модели остались на прежнем месте")
        shutil.copystat(source, draft)
        draft.replace(target)
    finally:
        draft.unlink(missing_ok=True)


def move(source, target, settle, items=None, progress=lambda done, total: None, cancelled=lambda: False):
    """Перевезти. settle() запоминает новый адрес: зовём, когда всё уже на новом месте."""
    source, target = Path(source), Path(target)
    a, b = os.path.normcase(os.path.realpath(source)), os.path.normcase(os.path.realpath(target))
    if a == b:
        return
    if b.startswith(a + os.sep) and items is None:
        raise Failed("новая папка лежит внутри прежней, выбери другую")
    row = files(source, items)
    total = sum((source / f).stat().st_size for f in row)
    made = []
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".lovi"
        probe.write_bytes(b"1")
        probe.unlink()
    except OSError:
        raise Failed("в эту папку нельзя записывать, выбери другую") from None
    have = sum((source / f).stat().st_size for f in row if (target / f).is_file() and (target / f).stat().st_size == (source / f).stat().st_size)
    free = shutil.disk_usage(target).free
    if total - have and total - have + SPARE > free:
        raise Failed(f"на том диске мало места: нужно {words(total - have + SPARE)}, свободно {words(free)}")
    done = 0

    def step(n):
        nonlocal done
        done += n
        progress(done, max(1, total))
    try:
        for name in row:
            if not (target / name).exists():
                made.append(target / name)
            _copy(source / name, target / name, step, cancelled)
        settle()
    except BaseException as error:
        for path in made:                       # отменили или не вышло: на новом месте ничего не бросаем
            path.unlink(missing_ok=True)
        _hollow(target)
        if isinstance(error, OSError):
            raise Failed("диск не дал записать, модели остались на прежнем месте") from None
        raise
    left = []
    for name in row:
        try:
            if (target / name).stat().st_size == (source / name).stat().st_size:
                (source / name).unlink()
        except OSError:
            left.append([str(source / name), str(target / name)])
    _hollow(source)
    if left:
        store._write(REST, store._read(REST, []) + left)


def _hollow(folder):
    """Убрать пустые папки, вместе с самой."""
    folder = Path(folder)
    if not folder.is_dir():
        return
    for path in sorted((d for d in folder.rglob("*") if d.is_dir()), key=lambda d: -len(d.parts)) + [folder]:
        try:
            path.rmdir()                        # непустую система не отдаст
        except OSError:
            pass


def tidy():
    """При запуске: стереть то, что в прошлый раз было занято. Только если копия на новом месте цела."""
    rest = store._read(REST, [])
    if not rest:
        return
    left = []
    for old, new in rest:
        try:
            if os.path.isfile(old) and os.path.getsize(old) == os.path.getsize(new):
                os.unlink(old)
                _hollow(Path(old).parent)
        except OSError:
            if os.path.isfile(old) and os.path.isfile(new):
                left.append([old, new])
    if left:
        store._write(REST, left)
    else:
        (store.data_dir() / REST).unlink(missing_ok=True)


def settle_tools(target):
    """Новый адрес нейросетей инструментов; обычная папка — без записи."""
    where = store.data_dir() / "models.where"
    if os.path.normcase(str(target)) == os.path.normcase(str(store.data_dir() / "models")):
        return where.unlink(missing_ok=True)
    draft = where.with_suffix(".tmp")
    draft.write_text(str(target), encoding="utf-8")
    draft.replace(where)
