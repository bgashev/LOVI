"""Имена программ для Windows: сведения о версии для LOVI.exe и запускатели просмотрщиков.

    python installer/launchers.py version <версия>   файл version.txt для PyInstaller
    python installer/launchers.py build <версия>     LOVI-Photo.exe и другие в dist/LOVI

Запускатель — несколько килобайт на C#: передаёт файл в LOVI.exe. Своё описание нужно,
чтобы в «Открыть с помощью» было «LOVI Плеер», а не «lovi.exe»."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lovi import shellmenu, viewers  # noqa: E402

SOURCE = '''using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;

[assembly: AssemblyTitle("@TITLE@")]
[assembly: AssemblyProduct("LOVI Studio")]
[assembly: AssemblyCompany("BGASHEV")]
[assembly: AssemblyVersion("@VERSION@")]
[assembly: AssemblyFileVersion("@VERSION@")]

static class Launcher
{
    [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int process);

    [STAThread]
    static void Main(string[] args)
    {
        string folder = AppDomain.CurrentDomain.BaseDirectory;
        var line = new StringBuilder("--view");
        foreach (string arg in args)
            line.Append(" \\"").Append(arg.Replace("\\"", "").TrimEnd('\\\\')).Append('"');
        AllowSetForegroundWindow(-1);  // уже запущенной LOVI можно выйти вперёд
        var start = new ProcessStartInfo(Path.Combine(folder, "LOVI.exe"), line.ToString());
        start.UseShellExecute = false;
        Process.Start(start);
    }
}
'''


def numbers(version):
    parts = [int(p) for p in version.split(".")]
    return (parts + [0, 0, 0, 0])[:4]


def version_file(version):
    four = tuple(numbers(version))
    strings = {"CompanyName": "BGASHEV", "FileDescription": "LOVI Studio",
               "FileVersion": version, "InternalName": "LOVI", "OriginalFilename": "LOVI.exe",
               "ProductName": "LOVI Studio", "ProductVersion": version}
    table = ", ".join(f"StringStruct('{k}', '{v}')" for k, v in strings.items())
    return (f"VSVersionInfo(ffi=FixedFileInfo(filevers={four}, prodvers={four}),\n"
            f" kids=[StringFileInfo([StringTable('040904B0', [{table}])]),\n"
            f"       VarFileInfo([VarStruct('Translation', [1033, 1200])])])\n")


def source(kind, version):
    return (SOURCE.replace("@TITLE@", f"LOVI {viewers.TITLES[kind]}")
            .replace("@VERSION@", ".".join(map(str, numbers(version)))))


def build(version):
    csc = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    out = ROOT / "dist" / "LOVI"
    work = ROOT / "build" / "launchers"
    work.mkdir(parents=True, exist_ok=True)
    for kind, exe in shellmenu.LAUNCHERS.items():
        code = work / f"{kind}.cs"
        code.write_text(source(kind, version), encoding="utf-8-sig")
        subprocess.run([str(csc), "/nologo", "/target:winexe", "/optimize+", "/codepage:65001",
                        f"/win32icon:{ROOT / 'lovi.ico'}", f"/out:{out / exe}", str(code)],
                       check=True)
        print("ok", exe)
    # обновлятор на случай, когда сама LOVI не запускается: отдельный, без Python
    subprocess.run([str(csc), "/nologo", "/target:winexe", "/optimize+", "/codepage:65001", f"/win32icon:{ROOT / 'lovi.ico'}",
                    "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", f"/out:{out / 'LOVI-Update.exe'}",
                    str(ROOT / "installer" / "rescue.cs")], check=True)
    print("ok", "LOVI-Update.exe")
    # замок на программы: служба и «привратник» в одном exe, ставится в Program Files из самой LOVI
    subprocess.run([str(csc), "/nologo", "/target:winexe", "/platform:anycpu", "/optimize+", "/codepage:65001",
                    f"/win32icon:{ROOT / 'lovi.ico'}", "/r:System.ServiceProcess.dll", "/r:System.Web.Extensions.dll",
                    f"/out:{out / 'LockerGuard.exe'}", str(ROOT / "installer" / "guard" / "LockerGuard.cs")], check=True)
    print("ok", "LockerGuard.exe")
    from PySide6.QtGui import QGuiApplication
    from lovi import fileicons
    QGuiApplication.instance() or globals().setdefault("_app", QGuiApplication([]))
    fileicons.write_all(out / "icons")
    print("ok", "icons")


if __name__ == "__main__":
    what, version = sys.argv[1], sys.argv[2]
    if what == "version":
        (ROOT / "version.txt").write_text(version_file(version), encoding="utf-8")
    else:
        build(version)
