"""Помощники LOVI со своими именами в диспетчере задач Windows (список — lovi/roles.py).

    python installer/roles.py build <версия>            LOVI-Dock.exe и другие в dist/LOVI
    python installer/roles.py engine <файл> <версия>    имя для llama-server.exe

Помощник — тот же LOVI.exe, только без вшитого кода программы (это десятки мегабайт на каждый):
при запуске он берёт код из соседнего LOVI.exe, а библиотеки из общей папки _internal."""
import marshal
import os
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi import roles  # noqa: E402

# Устройство архива PyInstaller: archive/readers.py, CArchiveReader
MAGIC = b"MEI\014\013\012\013\016"
COOKIE = struct.Struct("!8sIIII64s")
ENTRY = struct.Struct("!IIIIBc")
REDIRECT = "import sys, os\nsys._pyinstaller_pyz = os.path.join(os.path.dirname(sys.executable), {name!r}) + '?{offset}'\n"


def unpack(data):
    """(где начинается архив, [(вид, имя, сжат, полная длина, смещение, байты)], версия Python, его библиотека)."""
    at = data.rfind(MAGIC)
    if at < 0:
        raise SystemExit("в программе нет архива PyInstaller")
    _, length, toc, size, python, library = COOKIE.unpack_from(data, at)
    start = at + COOKIE.size - length
    entries, place, end = [], start + toc, start + toc + size
    while place < end:
        step, offset, packed, whole, flag, kind = ENTRY.unpack_from(data, place)
        name = data[place + ENTRY.size:place + step].rstrip(b"\0")
        entries.append((kind, name, flag, whole, offset, data[start + offset:start + offset + packed]))
        place += step
    return start, entries, python, library


def pack(entries, python, library):
    body, toc = bytearray(), bytearray()
    for kind, name, flag, whole, _, blob in entries:
        step = -(-(ENTRY.size + len(name) + 1) // 16) * 16
        toc += ENTRY.pack(step, len(body), len(blob), whole, flag, kind) + name.ljust(step - ENTRY.size, b"\0")
        body += blob
    return bytes(body + toc + COOKIE.pack(MAGIC, len(body) + len(toc) + COOKIE.size, len(body), len(toc), python, library))


def slim(data, name):
    """(программа без архива, архив помощника): вместо кода — указание, где он лежит в соседнем name."""
    start, entries, python, library = unpack(data)
    codes = [entry for entry in entries if entry[0] == b"z"]
    first = next((i for i, entry in enumerate(entries) if entry[0] == b"s"), None)
    if len(codes) != 1 or codes[0][2] or first is None or not codes[0][5].startswith(b"PYZ\0"):
        raise SystemExit("PyInstaller сложил программу по-новому: installer/roles.py надо поправить")
    guide = marshal.dumps(compile(REDIRECT.format(name=name, offset=start + codes[0][4]), "lovi_role.py", "exec"))
    made = [(*entry[:3], 4, 0, b"PYZ\0") if entry[0] == b"z" else entry for entry in entries]
    made.insert(first, (b"s", b"lovi_role", 0, len(guide), 0, guide))      # раньше всех: импорт ещё не настроен
    return data[:start], pack(made, python, library)


def sign(path, title, version):
    """Имя, которое покажет Windows."""
    from PyInstaller.utils.win32 import versioninfo as v
    four = tuple(([int(p) for p in version.split(".")] + [0] * 4)[:4])
    words = {"CompanyName": "BGASHEV", "FileDescription": title, "FileVersion": version,
             "InternalName": Path(path).stem, "OriginalFilename": Path(path).name,
             "ProductName": "LOVI Studio", "ProductVersion": version}
    v.write_version_info_to_executable(str(path), v.VSVersionInfo(
        ffi=v.FixedFileInfo(filevers=four, prodvers=four),
        kids=[v.StringFileInfo([v.StringTable("040904B0", [v.StringStruct(k, w) for k, w in words.items()])]),
              v.VarFileInfo([v.VarStruct("Translation", [1033, 1200])])]))


def build(version, folder=ROOT / "dist" / "LOVI"):
    from PyInstaller.utils.win32 import winutils
    base, archive = slim((folder / "LOVI.exe").read_bytes(), "LOVI.exe")
    for file, title in roles.ROLES.values():
        path = folder / file
        path.write_bytes(base)
        sign(path, title, version)
        with open(path, "ab") as out:       # архив последним: правка сведений о версии его бы потеряла
            out.write(archive)
        winutils.set_exe_build_timestamp(str(path), int(time.time()))
        winutils.update_exe_pe_checksum(str(path))
        print("ok", file, os.path.getsize(path) // 1024, "KB")


def engine(path, version):
    """llama-server.exe идёт без имени и без подписи: в диспетчере видно только файл."""
    from PyInstaller.utils.win32 import winutils
    sign(path, roles.ENGINE, version)
    winutils.update_exe_pe_checksum(str(path))
    print("ok", Path(path).name)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        build(sys.argv[2])
    else:
        engine(sys.argv[2], sys.argv[3])
