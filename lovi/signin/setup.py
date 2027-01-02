"""Включить и выключить вход по лицу. Всё, что пишет в систему, делает копия LOVI с правами
администратора (LOVI.exe --signin-setup задание), обычная программа только готовит задание."""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .. import __version__
from . import store

CLSID = "{7C1B6A52-3E0D-4B8E-9C4A-1F6C2D7A9E31}"
PROVIDERS = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Authentication\Credential Providers" + "\\" + CLSID
CLASS = r"SOFTWARE\Classes\CLSID" + "\\" + CLSID
OFF_FILE = "Отключить вход по лицу.reg"


def off_text() -> str:
    return ("Windows Registry Editor Version 5.00\r\n\r\n"
            f"[-HKEY_LOCAL_MACHINE\\{PROVIDERS}]\r\n\r\n[-HKEY_LOCAL_MACHINE\\{CLASS}]\r\n")


def account() -> str:
    """ДОМЕН\\имя того, кто сейчас сидит за компьютером."""
    size = ctypes.c_ulong(512)
    name = ctypes.create_unicode_buffer(size.value)
    if not ctypes.WinDLL("secur32").GetUserNameExW(2, name, ctypes.byref(size)):
        raise OSError("Не узнал имя учётной записи")
    return name.value


def check_password(user: str, password: str) -> bool:
    from ctypes import wintypes
    domain, _, name = user.rpartition("\\")
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    token = wintypes.HANDLE()
    if not advapi.LogonUserW(name, domain or ".", password, 2, 0, ctypes.byref(token)):
        return False
    ctypes.WinDLL("kernel32").CloseHandle(token)
    return True


def sid_of(user: str) -> str:
    advapi, kernel = ctypes.WinDLL("advapi32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    sid, domain = ctypes.create_string_buffer(256), ctypes.create_unicode_buffer(256)
    size, length, kind = ctypes.c_ulong(256), ctypes.c_ulong(256), ctypes.c_ulong()
    if not advapi.LookupAccountNameW(None, user, sid, ctypes.byref(size), domain, ctypes.byref(length), ctypes.byref(kind)):
        raise OSError("Не нашёл учётную запись " + user)
    text = ctypes.c_wchar_p()
    if not advapi.ConvertSidToStringSidW(sid, ctypes.byref(text)):
        raise OSError("SID")
    value = text.value
    kernel.LocalFree(text)
    return value


# --- обычная программа ---------------------------------------------------------------------------

def elevate(job: dict, wait: float = 300.0) -> str:
    """Запустить настройку с запросом прав. Возвращает "" (получилось) или слова об ошибке."""
    from ctypes import wintypes
    folder = Path(tempfile.mkdtemp(prefix="lovi-face-"))
    task, answer = folder / "job.dat", folder / "result.txt"
    task.write_text(store.pack({**job, "answer": str(answer)}), encoding="ascii")

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("mask", ctypes.c_ulong), ("window", wintypes.HWND),
                    ("verb", wintypes.LPCWSTR), ("file", wintypes.LPCWSTR), ("params", wintypes.LPCWSTR),
                    ("folder", wintypes.LPCWSTR), ("show", ctypes.c_int), ("instance", wintypes.HINSTANCE),
                    ("idlist", ctypes.c_void_p), ("cls", wintypes.LPCWSTR), ("key", wintypes.HKEY),
                    ("hotkey", wintypes.DWORD), ("icon", wintypes.HANDLE), ("process", wintypes.HANDLE)]

    params = ["--signin-setup", str(task)]
    if not getattr(sys, "frozen", False):
        params.insert(0, str(Path(__file__).resolve().parents[2] / "main.py"))
    ctypes.WinDLL("ole32").CoInitializeEx(None, 0x2 | 0x4)      # мы в своём потоке: без этого запуск с правами капризничает
    # 0x40 — дать процесс, чтобы ждать его; 0x100 — запустить до возврата, поток после нас сразу кончается
    info = Info(size=ctypes.sizeof(Info), mask=0x140, verb="runas", file=sys.executable,
                params=subprocess.list2cmdline(params), show=0)
    try:
        if not ctypes.WinDLL("shell32", use_last_error=True).ShellExecuteExW(ctypes.byref(info)):
            return "Без разрешения администратора не включить"
        kernel = ctypes.WinDLL("kernel32")
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]

        def ended():
            """Код выхода, если настройка уже закончилась; None — идёт или Windows не дала за ней следить."""
            if not info.process or kernel.WaitForSingleObject(info.process, 0) != 0:
                return None
            code = wintypes.DWORD()
            kernel.GetExitCodeProcess(info.process, ctypes.byref(code))
            return code.value
        try:
            return _result(answer, ended, wait)
        finally:
            if info.process:
                kernel.CloseHandle(info.process)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _result(answer: Path, ended, wait: float, patience: float = 90.0, step: float = .25) -> str:
    """Дождаться ответа настройки. Главное — файл ответа: «процесс кончился с кодом 0» ещё не значит, что
    работа сделана, поэтому после этого ждём ответ ещё patience секунд."""
    until = time.monotonic() + wait
    code = None
    while time.monotonic() < until:
        try:
            words = answer.read_text(encoding="utf-8")
        except OSError:
            words = ""
        if words:
            return "" if words == "OK" else words
        if code is None:
            code = ended()
            if code is not None:
                if code:                       # упала: ждать нечего, только дочитать ответ
                    patience = 1.0
                until = min(until, time.monotonic() + patience)
        time.sleep(step)
    if code is None:
        return "Настройка идёт дольше пяти минут: загляни сюда чуть позже"
    return f"Настройка прервалась (код {code}). Нажми ещё раз"


# --- с правами администратора --------------------------------------------------------------------

def _lock_folder(folder: Path):
    """Новая папка только для системы и администраторов. Подложенную заранее ссылку не открываем."""
    if os.path.lexists(folder):
        if os.lstat(folder).st_file_attributes & 0x400:
            os.rmdir(folder)
        else:
            subprocess.run(["takeown", "/f", str(folder), "/r", "/a", "/d", "Y"], capture_output=True)
            shutil.rmtree(folder)
    folder.mkdir()
    for args in (["/setowner", "*S-1-5-32-544"],
                 ["/inheritance:r", "/grant:r", "*S-1-5-18:(OI)(CI)F", "*S-1-5-32-544:(OI)(CI)F"]):
        subprocess.run(["icacls", str(folder), *args], check=True, capture_output=True)


def _registry(helper: str, dll: str, sid: str, strict: bool):
    import winreg

    def put(path, name, value):
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, path, 0, winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    put(store.KEY, "Helper", helper)
    put(store.KEY, "Sid", sid)
    put(store.KEY, "Strict", "1" if strict else "0")
    put(store.KEY, "Version", __version__)
    put(CLASS, None, "LOVI Face")
    put(CLASS + r"\InprocServer32", None, dll)
    put(CLASS + r"\InprocServer32", "ThreadingModel", "Apartment")
    put(PROVIDERS, None, "LOVI Face")          # самым последним: пока его нет, экран входа не меняется


def _remove_keys():
    import winreg
    for path in (PROVIDERS, CLASS + r"\InprocServer32", CLASS, store.KEY):
        try:
            winreg.DeleteKeyEx(winreg.HKEY_LOCAL_MACHINE, path, winreg.KEY_WOW64_64KEY)
        except FileNotFoundError:
            pass


def install(job: dict):
    user, password = job["user"], job["password"]
    if not check_password(user, password):
        raise ValueError("Пароль Windows не подошёл")
    if not getattr(sys, "frozen", False):
        raise ValueError("Включается только из установленной LOVI")
    sid = sid_of(user)
    source, home = Path(sys.executable).parent, store.home_dir()
    module = next(source.rglob("lovisignin.dll"), None)
    if module is None:
        raise ValueError("В программе нет модуля входа: переустанови LOVI")
    _remove_keys()
    if home.exists():
        shutil.rmtree(home)
    shutil.copytree(source, home / "app")
    shutil.copy2(module, home / "lovisignin.dll")
    _lock_folder(store.data_dir())
    record = {"user": user, "password": store.pack({"password": password}), "owner": job["owner"],
              "views": job.get("views") or [], "camera": job.get("camera", ""), "strict": bool(job.get("strict"))}
    (store.data_dir() / "face.dat").write_text(store.pack(record), encoding="ascii")
    (home / OFF_FILE).write_text(off_text(), encoding="utf-16")
    _registry(str(home / "app" / Path(sys.executable).name), str(home / "lovisignin.dll"), sid, record["strict"])


def refresh():
    """Свежая копия программы и модуля для экрана входа; лицо и пароль остаются как были."""
    import winreg
    if not getattr(sys, "frozen", False):
        raise ValueError("Обновляется только из установленной LOVI")
    source, home = Path(sys.executable).parent, store.home_dir()
    module = next(source.rglob("lovisignin.dll"), None)
    if module is None:
        raise ValueError("В программе нет модуля входа: переустанови LOVI")
    app, fresh = home / "app", home / "app.new"
    shutil.rmtree(fresh, ignore_errors=True)
    shutil.copytree(source, fresh)
    shutil.rmtree(app, ignore_errors=True)
    fresh.rename(app)
    dll, old = home / "lovisignin.dll", home / "lovisignin.old"
    if dll.exists():                     # занятый файл переименовать можно, а перезаписать нет
        os.replace(dll, old)
    shutil.copy2(module, dll)
    try:
        old.unlink(missing_ok=True)
    except OSError:
        pass                             # ещё занят: уберётся в следующий раз
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, store.KEY, 0, winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as key:
        winreg.SetValueEx(key, "Version", 0, winreg.REG_SZ, __version__)


def set_strict(value: bool):
    """Только режим проверки: лицо и пароль остаются как были. Копию программы для экрана входа заодно
    обновляем: старая про этот выбор не знает."""
    import winreg
    record = store.load()
    if not record:
        raise ValueError("Вход по лицу не настроен: включи его заново")
    if getattr(sys, "frozen", False):
        refresh()
    record["strict"] = value
    (store.data_dir() / "face.dat").write_text(store.pack(record), encoding="ascii")
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, store.KEY, 0, winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as key:
        winreg.SetValueEx(key, "Strict", 0, winreg.REG_SZ, "1" if value else "0")


def uninstall():
    _remove_keys()                       # сперва реестр: экран входа сразу становится обычным
    for folder in (store.data_dir(), store.home_dir()):
        shutil.rmtree(folder, ignore_errors=True)


def main(path: str) -> int:
    job = store.unpack(Path(path).read_text(encoding="ascii"))
    answer = Path(job["answer"])
    try:
        if job.get("action") == "off":
            uninstall()
        elif job.get("action") == "refresh":
            refresh()
        elif job.get("action") == "strict":
            set_strict(bool(job.get("strict")))
        else:
            install(job)
        answer.write_text("OK", encoding="utf-8")
        return 0
    except Exception as error:          # слова уходят в окно LOVI
        answer.write_text(str(error) or type(error).__name__, encoding="utf-8")
        return 1
