"""Что запускается вместе с Windows: программы, службы, задачи. Выключаем так же, как Диспетчер задач:
запись остаётся на месте и помечается выключенной, поэтому всё можно вернуть."""
import base64
import glob
import json
import os
import plistlib
import re
import subprocess
import sys
from dataclasses import dataclass

APP, SERVICE, TASK = 0, 1, 2
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN32 = r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved"
SERVICES = r"SYSTEM\CurrentControlSet\Services"
HIDDEN = 0x08000000     # без чёрного окна консоли


class Refused(Exception):
    """Не получилось: человек не дал прав или система отказала."""


@dataclass
class Item:
    kind: int
    name: str              # как показать
    key: str               # как зовёт система
    note: str
    on: bool
    where: str             # hkcu | hklm | hklm32 | folder | folder_all | service | путь задачи
    locked: bool = False   # нужно системе: не трогаем
    delayed: bool = False

    @property
    def admin(self):
        return self.kind != APP or self.where in ("hklm", "hklm32", "folder_all")


def registry():
    import winreg
    return winreg


def _open(reg, hive, path):
    try:
        return reg.OpenKey(hive, path, 0, reg.KEY_READ | reg.KEY_WOW64_64KEY)
    except OSError:
        return None


def _values(reg, hive, path):
    key = _open(reg, hive, path)
    if key is None:
        return
    with key:
        index = 0
        while True:
            try:
                name, value, _ = reg.EnumValue(key, index)
            except OSError:
                return
            yield name, value
            index += 1


def _value(reg, hive, path, name, default=None):
    key = _open(reg, hive, path)
    if key is None:
        return default
    with key:
        try:
            return reg.QueryValueEx(key, name)[0]
        except OSError:
            return default


def _flags(reg, hive, part):
    return {name.lower(): value for name, value in _values(reg, hive, APPROVED + "\\" + part)}


def _off(flags, name):
    """Диспетчер задач хранит 12 байт: нечётный первый байт значит «выключено»."""
    data = flags.get(name.lower())
    return bool(data) and bool(data[0] & 1)


def program_path(command):
    command = os.path.expandvars(str(command)).strip()
    if command.startswith('"'):
        return command[1:].split('"')[0]
    at = command.lower().find(".exe")
    return command[:at + 4] if at >= 0 else command


def apps(reg, folders=None):
    found = []
    for where, hive, path, part in (("hkcu", reg.HKEY_CURRENT_USER, RUN, "Run"), ("hklm", reg.HKEY_LOCAL_MACHINE, RUN, "Run"),
                                    ("hklm32", reg.HKEY_LOCAL_MACHINE, RUN32, "Run32")):
        flags = _flags(reg, hive, part)
        for name, value in _values(reg, hive, path):
            if name:
                found.append(Item(APP, name, name, program_path(value), not _off(flags, name), where))
    if folders is None:
        tail = r"Microsoft\Windows\Start Menu\Programs\Startup"
        folders = (("folder", os.path.join(os.environ.get("APPDATA", ""), tail), reg.HKEY_CURRENT_USER),
                   ("folder_all", os.path.join(os.environ.get("PROGRAMDATA", ""), tail), reg.HKEY_LOCAL_MACHINE))
    for where, folder, hive in folders:
        flags = _flags(reg, hive, "StartupFolder")
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if name.lower() != "desktop.ini":
                found.append(Item(APP, os.path.splitext(name)[0], name, "Папка «Автозагрузка»", not _off(flags, name), where))
    return found


def services(reg, windir=None, off=()):
    """Службы с автозапуском. off: те, что мы сами перевели на ручной запуск, их тоже показываем."""
    windir = (windir or os.environ.get("SystemRoot", r"C:\Windows")).lower()
    root = _open(reg, reg.HKEY_LOCAL_MACHINE, SERVICES)
    if root is None:
        return []
    names = []
    with root:
        while True:
            try:
                names.append(reg.EnumKey(root, len(names)))
            except OSError:
                break
    found = []
    for name in names:
        def get(value, default=None, path=SERVICES + "\\" + name):
            return _value(reg, reg.HKEY_LOCAL_MACHINE, path, value, default)
        start = get("Start")
        if not (get("Type", 0) & 0x30) or not (start == 2 or (name in off and start in (3, 4))):
            continue
        image = str(get("ImagePath", ""))
        low = image.lower().replace("%systemroot%", windir).replace("%windir%", windir).strip('"')
        system = low.startswith((windir, "\\systemroot", "system32", "\\??\\" + windir)) or "\\windows defender\\" in low
        title = str(get("DisplayName", "") or name)
        if title.startswith("@"):       # название лежит в библиотеке Windows: берём имя службы
            title = name
        found.append(Item(SERVICE, title, name, program_path(image), start == 2, "service", system, bool(get("DelayedAutostart", 0))))
    return found


def quoted(value):
    """Строка PowerShell в одинарных кавычках: он считает кавычками и «кудрявые»."""
    for mark in "'\u2018\u2019\u201a\u201b":
        value = value.replace(mark, mark * 2)
    return f"'{value}'"


def encoded(script):
    return ["-NoProfile", "-NonInteractive", "-EncodedCommand", base64.b64encode(script.encode("utf-16-le")).decode()]


ASK_TASKS = r"""[Console]::OutputEncoding = [Text.Encoding]::UTF8
$ProgressPreference = 'SilentlyContinue'
Get-ScheduledTask | Where-Object { $_.TaskPath -notlike '\Microsoft\*' -and ($_.Triggers | Where-Object { $_.CimClass.CimClassName -match 'Logon|Boot' }) } |
ForEach-Object { [pscustomobject]@{ name = $_.TaskName; path = $_.TaskPath; on = ($_.State -ne 'Disabled'); run = [string]($_.Actions | Select-Object -First 1).Execute } } |
ConvertTo-Json -Compress"""


def system_program(name):
    """Полный путь: чужой sc.exe из соседней папки не подсунуть."""
    tail = r"WindowsPowerShell\v1.0" if name == "powershell.exe" else ""
    return os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", tail, name)


def read_tasks(text):
    try:
        data = json.loads(text.strip() or "[]")
    except json.JSONDecodeError:
        return []
    data = data if isinstance(data, list) else [data]
    return [Item(TASK, row["name"], row["name"], program_path(row.get("run") or ""), bool(row["on"]), row["path"]) for row in data if row.get("name")]


def tasks():
    try:
        done = subprocess.run([system_program("powershell.exe"), *encoded(ASK_TASKS)], capture_output=True, timeout=40, creationflags=HIDDEN)
    except (OSError, subprocess.SubprocessError):
        return []
    return read_tasks(done.stdout.decode("utf-8", "replace"))


# --- Mac: то, что launchd поднимает при входе человека --------------------------------
def agent_places():
    return [os.path.expanduser("~/Library/LaunchAgents"), "/Library/LaunchAgents"]


def launchctl(*args):
    made = subprocess.run(["launchctl", *args], capture_output=True, timeout=30)
    return made.returncode, made.stdout.decode("utf-8", "replace")


def domain():
    return f"gui/{getattr(os, 'getuid', lambda: 0)()}"      # на Windows его нет, а тесты разбора идут и там


def switched_off(listing):
    """Разбор `launchctl print-disabled`: метки, выключенные человеком. Старые системы пишут true, новые disabled."""
    return set(re.findall(r'"([^"]+)"\s*=>\s*(?:true|disabled)', listing))


def agents(places=None, run=launchctl):
    off = switched_off(run("print-disabled", domain())[1])
    found, seen = [], set()
    for place in places or agent_places():
        for path in sorted(glob.glob(os.path.join(place, "*.plist"))):
            try:
                with open(path, "rb") as file:
                    data = plistlib.load(file)
                label = str(data["Label"])
            except (OSError, plistlib.InvalidFileException, KeyError, TypeError, ValueError):
                continue
            if label in seen or label.startswith("com.apple."):
                continue
            seen.add(label)
            program = str(data.get("Program") or (data.get("ProgramArguments") or [""])[0])
            app = re.search(r"([^/]+)\.app/", program)
            name = app[1] if app else label.split(".")[-1].replace("-", " ").title()
            found.append(Item(APP, name, label, label, label not in off, "agent"))
    return found


def scan(off=()):
    if sys.platform == "darwin":
        return sorted(agents(), key=lambda item: item.name.lower())
    if sys.platform != "win32":
        return []
    reg = registry()
    found = apps(reg) + services(reg, off=off) + tasks()
    return sorted(found, key=lambda item: (item.locked, item.kind, item.name.lower()))


def command(item, on):
    """Какой программой и с какими доводами переключить то, что требует прав."""
    if item.kind == SERVICE:
        mode = ("delayed-auto" if item.delayed else "auto") if on else "demand"
        return "sc.exe", ["config", item.key, "start=", mode]
    if item.kind == TASK:
        verb = "Enable" if on else "Disable"
        script = f"$ErrorActionPreference='Stop'; {verb}-ScheduledTask -TaskName {quoted(item.key)} -TaskPath {quoted(item.where)} | Out-Null"
        return "powershell.exe", encoded(script)
    part = {"hklm": "Run", "hklm32": "Run32", "folder_all": "StartupFolder"}[item.where]
    data = ("02" if on else "03") + "00" * 11
    return "reg.exe", ["add", rf"HKLM\{APPROVED}\{part}", "/v", item.key, "/t", "REG_BINARY", "/d", data, "/f", "/reg:64"]


def elevated(program, args):
    """Запустить с правами администратора (Windows сама спросит) и дождаться."""
    import ctypes
    from ctypes import wintypes

    class Info(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                    ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIcon", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    info = Info(cbSize=ctypes.sizeof(Info), fMask=0x40, lpVerb="runas", lpFile=system_program(program), lpParameters=subprocess.list2cmdline(args), nShow=0)
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
        raise Refused("Без прав администратора это не переключить")
    kernel = ctypes.windll.kernel32
    kernel.WaitForSingleObject(wintypes.HANDLE(info.hProcess), 60_000)
    code = wintypes.DWORD(1)
    kernel.GetExitCodeProcess(wintypes.HANDLE(info.hProcess), ctypes.byref(code))
    kernel.CloseHandle(wintypes.HANDLE(info.hProcess))
    if code.value:
        raise Refused("Windows не дала изменить эту запись")


def switch(item, on, reg=None, raise_=elevated):
    if item.locked:
        raise Refused("Это нужно системе")
    if item.where == "agent":
        if launchctl("enable" if on else "disable", f"{domain()}/{item.key}")[0]:
            raise Refused("macOS не дала изменить эту запись")
        item.on = on
        return
    if item.admin:
        raise_(*command(item, on))
    else:
        reg = reg or registry()
        part = "StartupFolder" if item.where == "folder" else "Run"
        try:
            with reg.CreateKeyEx(reg.HKEY_CURRENT_USER, APPROVED + "\\" + part, 0, reg.KEY_SET_VALUE) as key:
                reg.SetValueEx(key, item.key, 0, reg.REG_BINARY, bytes([2 if on else 3]) + bytes(11))
        except OSError:
            raise Refused("Windows не дала изменить эту запись") from None
    item.on = on
