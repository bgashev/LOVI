"""Проверка замка на программы настоящей Windows на сборке GitHub (нужны права администратора).

    python tests/ci_locker.py dist/LOVI

Запирает только крошечную пробную программу, которую сам же собирает во временной папке."""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TARGET = '''using System;using System.IO;using System.Reflection;using System.Threading;
[assembly: AssemblyProduct("LockProbe")][assembly: AssemblyCompany("LockProbe")]
static class P { static void Main(string[] a) { Thread.Sleep(int.Parse(a[1])); File.WriteAllText(a[0], "ran"); } }'''
RECORDER = '''using System;using System.IO;
static class P { static void Main(string[] a) {
File.WriteAllText(Path.Combine(Path.GetDirectoryName(System.Reflection.Assembly.GetExecutingAssembly().Location), "gate.txt"), string.Join("\\n", a)); } }'''


def investigate(probe, run):
    import winreg
    base = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\probe.exe"
    subprocess.run(["reg", "query", "HKLM\\" + base, "/s"], check=False)
    print("запускаю:", probe, flush=True)
    stop = str(Path(os.environ["WINDIR"]) / "System32" / "where.exe")       # «отладчик»: программа не выполнится
    for label, path in (("полный путь", str(probe)), ("NT-путь", "\\??\\" + str(probe)),
                        ("прежний", None), ("без фильтра", "")):
        with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, base, 0, winreg.KEY_ALL_ACCESS | winreg.KEY_WOW64_64KEY) as key:
            if path == "":
                winreg.SetValueEx(key, "Debugger", 0, winreg.REG_SZ, stop)
            elif path:
                winreg.SetValueEx(key, "UseFilter", 0, winreg.REG_DWORD, 1)
                with winreg.CreateKeyEx(key, "probe-test", 0, winreg.KEY_ALL_ACCESS) as one:
                    winreg.SetValueEx(one, "FilterFullPath", 0, winreg.REG_SZ, path)
                    winreg.SetValueEx(one, "Debugger", 0, winreg.REG_SZ, stop)
        print(label, "-> запустилась" if run(probe, "look").exists() else "-> остановлена", flush=True)


PLAIN = '''import ctypes, json, sys
sys.path.insert(0, sys.argv[1])
from lovi.locker import guard
out = {"admin": bool(ctypes.windll.shell32.IsUserAnAdmin())}
try:
    out["rules"] = len(guard.ask("list", wait=10)["rules"])
    guard.ask("check", pin="4321")
    out["pin"] = True
except Exception as error:
    out["why"] = str(error)
# прежняя проверка «службы»: номер сеанса её процесса. Для отчёта, чтобы причина была видна, а не угадана
session = ctypes.c_ulong(99)
out["old"] = bool(ctypes.WinDLL("kernel32").ProcessIdToSessionId(guard._service_pid(), ctypes.byref(session)))
with open(sys.argv[2], "w", encoding="utf-8") as made:
    json.dump(out, made)'''


def restricted(words):
    """Запустить с урезанным ключом — тем самым, с каким Windows пускает программы администратора без
    «От имени администратора»: группа администраторов только запрещает, особых прав нет. Возвращает код выхода."""
    import ctypes
    from ctypes import POINTER, byref, c_void_p, wintypes
    from ctypes.wintypes import BOOL, DWORD, HANDLE, LPCWSTR, LPWSTR, WORD

    class Start(ctypes.Structure):
        _fields_ = [("cb", DWORD), ("reserved", LPWSTR), ("desktop", LPWSTR), ("title", LPWSTR),
                    ("place", DWORD * 8), ("show", WORD), ("cb2", WORD), ("reserved2", c_void_p),
                    ("input", HANDLE), ("output", HANDLE), ("error", HANDLE)]

    class Made(ctypes.Structure):
        _fields_ = [("process", HANDLE), ("thread", HANDLE), ("pid", DWORD), ("tid", DWORD)]

    a = ctypes.WinDLL("advapi32", use_last_error=True)
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentProcess.restype = HANDLE
    k.WaitForSingleObject.argtypes = (HANDLE, DWORD)
    k.GetExitCodeProcess.argtypes = (HANDLE, POINTER(DWORD))
    a.OpenProcessToken.argtypes = (HANDLE, DWORD, POINTER(HANDLE))
    a.CreateRestrictedToken.argtypes = (HANDLE, DWORD, DWORD, c_void_p, DWORD, c_void_p, DWORD, c_void_p, POINTER(HANDLE))
    a.CreateProcessAsUserW.argtypes = (HANDLE, LPCWSTR, LPWSTR, c_void_p, c_void_p, BOOL, DWORD, c_void_p,
                                       LPCWSTR, POINTER(Start), POINTER(Made))
    token, small = HANDLE(), HANDLE()
    assert a.OpenProcessToken(k.GetCurrentProcess(), 0xF01FF, byref(token)), ctypes.get_last_error()
    assert a.CreateRestrictedToken(token, 0x4, 0, None, 0, None, 0, None, byref(small)), ctypes.get_last_error()
    start, made = Start(cb=ctypes.sizeof(Start)), Made()
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(words))
    assert a.CreateProcessAsUserW(small, None, line, None, None, False, 0, None, str(ROOT), byref(start),
                                  byref(made)), ctypes.get_last_error()
    k.WaitForSingleObject(made.process, 60000)
    code = wintypes.DWORD(259)
    k.GetExitCodeProcess(made.process, byref(code))
    return code.value


def as_person(work):
    """То же самое без прав администратора: на сборке всё идёт админом, и именно это однажды скрыло,
    что у обычного пользователя замок на программы не работает совсем."""
    # временная папка сборки открыта только админам: урезанному процессу нужна своя, доступная всем
    shared = Path(os.environ.get("PUBLIC", r"C:\Users\Public")) / f"lovi-plain-{os.getpid()}"
    shared.mkdir(exist_ok=True)
    subprocess.run(["icacls", str(shared), "/grant", "*S-1-1-0:(OI)(CI)F"], check=True, stdout=subprocess.DEVNULL)
    script, result = shared / "plain.py", shared / "plain.json"
    script.write_text(PLAIN, encoding="utf-8")
    code = restricted([sys.executable, str(script), str(ROOT), str(result)])
    assert result.exists(), f"проверка без прав администратора не ответила, код выхода {code}"
    return json.loads(result.read_text(encoding="utf-8"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")      # на сборке консоль не понимает русские буквы
    assert sys.platform == "win32" and os.environ.get("CI"), "только для сборки"
    os.environ["LOVI_GUARD_DIR"] = str(Path(sys.argv[1]).resolve())
    from lovi.locker import guard
    from lovi.locker.vault import Refused

    # с пробелом: проверяем кавычки; realpath разворачивает короткие имена вида RUNNER~1
    work = Path(os.path.realpath(tempfile.mkdtemp(prefix="lockprobe ")))
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    for name, code in (("probe", TARGET), ("recorder", RECORDER)):
        (work / f"{name}.cs").write_text(code, encoding="utf-8-sig")
        subprocess.run([str(csc), "/nologo", f"/out:{work / (name + '.exe')}", str(work / f"{name}.cs")], check=True)
    probe, gate = work / "probe.exe", work / "gate.txt"
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, guard.USER_KEY) as key:
        winreg.SetValueEx(key, "App", 0, winreg.REG_SZ, str(work / "recorder.exe"))

    def run(exe, mark, wait=0):
        path = work / mark
        path.unlink(missing_ok=True)
        try:
            subprocess.run([str(exe), str(path), str(wait)], timeout=30)
        except OSError as error:
            print("запуск отклонён:", error)
        return path

    def seen_gate():
        for _ in range(50):
            if gate.exists():
                time.sleep(.2)
                words = gate.read_text().split("\n")
                gate.unlink()
                return words
            time.sleep(.2)
        return None

    def refused(call):
        try:
            call()
        except Refused as why:
            return str(why)
        raise AssertionError("должен был отказать")

    def step(text):
        print("ok:", text, flush=True)

    code = "ABCD-EFGH-JKLM-NPQR-STUV-WXYZ"
    salt = os.urandom(16)
    bare = code.replace("-", "").encode()
    guard.install("4321", {"salt": base64.b64encode(salt).decode(),
                           "hash": base64.b64encode(hashlib.pbkdf2_hmac("sha256", bare, salt, 210000, 32)).decode()})
    step("служба установлена")
    refused(lambda: guard.ask("add", pin="0000", path=str(probe)))
    refused(lambda: guard.ask("add", pin="4321", path=os.path.join(os.environ["WINDIR"], "System32", "whoami.exe")))
    ident = guard.ask("add", pin="4321", path=str(probe))["id"]
    step("замок поставлен, чужой PIN и системную программу не принял")

    plain = as_person(work)
    print("без прав администратора:", plain, flush=True)
    assert not plain["admin"] and plain.get("pin") and plain.get("rules") == 1, plain
    step("обычный пользователь: служба узнана и PIN принят")

    if run(probe, "one").exists():          # не заперлось: показать, что в реестре, и какая запись сработала бы
        investigate(probe, run)
        raise AssertionError("замок не остановил запуск")
    words = seen_gate()
    assert words and words[0] == "--locker-gate" and words[1] == ident, words
    assert str(work / "one") in base64.b64decode(words[2]).decode()
    step("запуск перехвачен и отдан LOVI вместе с исходной строкой")

    copy = work / "renamed copy.exe"
    shutil.copy(probe, copy)
    assert not run(copy, "two", 8000).exists()
    step("переименованную копию сторож закрыл")

    subprocess.run(["taskkill", "/F", "/IM", "LockerGuard.exe"], check=False)
    assert not run(probe, "three").exists()
    seen_gate()
    step("служба убита: программа всё равно заперта")
    time.sleep(4)
    assert guard.ask("list", wait=15)["rules"]
    step("служба поднялась сама")

    refused(lambda: guard.ask("open", pin="1111", id=ident))
    guard.ask("open", pin="4321", id=ident)
    assert run(probe, "four", 2000).exists()     # пожить, чтобы сторож её увидел и заметил уход
    step("после PIN программа запускается")
    for _ in range(40):
        time.sleep(1)
        if not guard.ask("list")["rules"][0]["open"]:
            break
    assert not run(probe, "five").exists()
    seen_gate()
    step("после закрытия программы замок вернулся")

    refused(lambda: guard.uninstall("0000"))
    guard.uninstall(code=code)
    time.sleep(2)
    assert run(probe, "six").exists()
    assert not guard.installed()
    step("служба убрана вместе с замками")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
