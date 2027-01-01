"""Шаг «Команда» с правами администратора без вопроса при каждом запуске.

Разрешение даётся один раз: Windows спрашивает, и в Планировщик записывается задание \\LOVI\\ с высшими
правами. Вся команда лежит внутри самого задания: менять его может только администратор, а обычные
программы могут лишь запустить ровно то, что человек разрешил. Поэтому здесь нет файлов со сценариями,
подстановок из буфера и переменных LOVI_*. Поменял команду — имя задания другое, нужно новое разрешение."""
import base64
import csv
import hashlib
import io
import os
import re

from . import system

FOLDER = "\\LOVI\\"
LONGEST = 1500          # строка задания для CMD ограничена, берём с запасом
_known = {}             # имя задания → есть ли оно (чтобы панель не дёргала schtasks без конца)
# то, чем обычная программа может подсунуть свой код в процесс с правами админа
HIJACK = ("COR_ENABLE_PROFILING", "COR_PROFILER", "COR_PROFILER_PATH", "COR_PROFILER_PATH_32", "COR_PROFILER_PATH_64",
          "APPDOMAIN_MANAGER_ASM", "APPDOMAIN_MANAGER_TYPE", "COMPlus_Version")


def system32():
    if not system.WINDOWS:
        return r"C:\Windows\System32"
    import ctypes
    made = ctypes.create_unicode_buffer(260)
    ctypes.windll.kernel32.GetSystemDirectoryW(made, 260)   # переменную SystemRoot человек может подменить
    return made.value


def prefix(scenario):
    return "cmd-" + (re.sub(r"[^A-Za-z0-9]", "", str(scenario))[:24] or "x") + "-"


def name(scenario, args):
    """Имя задания: сценарий и отпечаток всего, что будет выполнено."""
    what = "\0".join(str(args.get(k, "")).strip() for k in ("shell", "line", "folder", "limit"))
    return prefix(scenario) + hashlib.sha256(what.encode()).hexdigest()[:20]


def action(args):
    """(программа, доводы) задания. conhost --headless: окно не появляется."""
    line = str(args.get("line", "")).strip()
    if not line:
        raise system.Trouble("команда пустая")
    if len(line) > LONGEST:
        raise system.Trouble(f"для запуска от админа команда должна быть короче {LONGEST} знаков")
    base = system32()
    root = base.rsplit("\\", 1)[0]
    path = f"{base};{root};{base}\\Wbem;{base}\\WindowsPowerShell\\v1.0"
    clean = "".join(f"set {name_}=&" for name_ in HIJACK)
    cmd = base + "\\cmd.exe"
    if args.get("shell") == "cmd":
        rows = " & ".join(row.strip() for row in line.splitlines() if row.strip())
        inner = f"{clean}set NoDefaultCurrentDirectoryInExePath=1&set PATH={path}&{rows}"
    else:
        script = (f"$env:Path='{path}'\n$env:PSModulePath=\"$PSHOME\\Modules;{base[:2]}\\Program Files\\WindowsPowerShell\\Modules\"\n"
                  + line + "\nif ($LASTEXITCODE) { exit $LASTEXITCODE }")
        code = base64.b64encode(script.encode("utf-16-le")).decode()
        inner = (f'{clean}"{base}\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -NonInteractive '
                 f"-ExecutionPolicy Bypass -EncodedCommand {code}")
    doves = f'--headless "{cmd}" /d /s /c "{inner}"'
    if len(doves) > 8000:
        raise system.Trouble("команда слишком длинная для запуска от админа")
    return base + "\\conhost.exe", doves


def packed(text):
    """Строка внутрь скрипта PowerShell так, что никакие кавычки в ней ничего не значат."""
    return f"([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{base64.b64encode(text.encode()).decode()}')))"


def sid():
    code, out = system.quiet([system32() + "\\whoami.exe", "/user", "/fo", "csv", "/nh"])
    row = next(csv.reader(io.StringIO(out)), [])
    if code or len(row) < 2 or not re.fullmatch(r"S-1-[\d-]+", row[1]):
        raise system.Trouble("не получилось узнать пользователя Windows")
    return row[1]


def register_script(scenario, args, user, keep=()):
    program, doves = action(args)
    folder = os.path.expanduser(str(args.get("folder", "")).strip()) or system32()
    minutes = int(max(1.0, min(1440.0, float(args.get("limit") or 10))))
    mine = name(scenario, args)
    saved = ",".join(f"'{n}'" for n in (mine, *keep))
    return f"""$ErrorActionPreference = 'Stop'
$env:PSModulePath = "$PSHOME\\Modules"
if ([Security.Principal.WindowsIdentity]::GetCurrent().User.Value -ne '{user}') {{ exit 3 }}
$a = New-ScheduledTaskAction -Execute {packed(program)} -Argument {packed(doves)} -WorkingDirectory {packed(folder)}
$p = New-ScheduledTaskPrincipal -UserId '{user}' -LogonType Interactive -RunLevel Highest
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes {minutes})
Register-ScheduledTask -TaskPath '{FOLDER}' -TaskName '{mine}' -Action $a -Principal $p -Settings $s -Force | Out-Null
Get-ScheduledTask -TaskPath '{FOLDER}' | Where-Object {{ $_.TaskName -like '{prefix(scenario)}*' -and @({saved}) -notcontains $_.TaskName }} | Unregister-ScheduledTask -Confirm:$false
"""


def elevate(script):
    from ..analyzer import startup
    try:
        startup.elevated("powershell.exe", startup.encoded(script))
    except startup.Refused:
        raise system.Trouble("Windows не выдала разрешение (нужна учётная запись администратора)") from None


def allowed(task, fresh=False):
    if not system.WINDOWS:
        return False
    if fresh or task not in _known:
        code, _ = system.quiet([system32() + "\\schtasks.exe", "/query", "/tn", FOLDER + task])
        _known[task] = code == 0
    return _known[task]


def grant(scenario, args, keep=()):
    """Спросить Windows и записать задание. keep — задания других команд этого же сценария."""
    system.only_windows()
    elevate(register_script(scenario, args, sid(), keep))
    _known.clear()
    if not allowed(name(scenario, args), True):
        raise system.Trouble("задание не записалось")


def revoke(scenario):
    system.only_windows()
    elevate(f"""$env:PSModulePath = "$PSHOME\\Modules"
Get-ScheduledTask -TaskPath '{FOLDER}' | Where-Object {{ $_.TaskName -like '{prefix(scenario)}*' }} | Unregister-ScheduledTask -Confirm:$false
""")
    _known.clear()


def run(scenario, args, wait=True):
    """Запустить разрешённое. Вывод команды админа назад не передаётся."""
    system.only_windows()
    task = name(scenario, args)
    if not allowed(task, True):
        raise system.Trouble("нет разрешения на эту команду: открой сценарий и нажми «Разрешить»")
    base = system32()
    script = f"""$ErrorActionPreference = 'Stop'
$env:PSModulePath = "$PSHOME\\Modules"
Start-ScheduledTask -TaskPath '{FOLDER}' -TaskName '{task}'
"""
    if wait:
        script += f"""do {{ Start-Sleep -Milliseconds 400 }} while ((Get-ScheduledTask -TaskPath '{FOLDER}' -TaskName '{task}').State -eq 'Running')
exit (Get-ScheduledTaskInfo -TaskPath '{FOLDER}' -TaskName '{task}').LastTaskResult
"""
    limit = 60 * max(1.0, float(args.get("limit") or 10)) + 15 if wait else 30
    code, _ = system.quiet([base + "\\WindowsPowerShell\\v1.0\\powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], limit)
    if code:
        raise system.Trouble(f"команда от админа закончилась ошибкой (код {code})")
