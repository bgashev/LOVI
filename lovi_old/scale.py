"""Масштаб всей программы. Qt узнаёт его один раз, до запуска, поэтому новый размер включается перезапуском."""
import os
import subprocess
import sys
import time

CHOICES = (80, 90, 100, 110, 125, 150)
KEY, AFTER = "app_scale", "LOVI_AFTER"
LEAST = 720, 620            # меньше этого окно программы не бывает


def clean(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return 100
    return value if value in CHOICES else 100


def alive(pid):
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x00100000, False, pid)          # SYNCHRONIZE
        if not handle:
            return False
        try:
            return kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 0x102
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def early(settings):
    """До создания QApplication: дождаться прежнюю копию и назвать Qt масштаб."""
    before = os.environ.pop(AFTER, "")
    until = time.monotonic() + 15
    while before.isdigit() and alive(int(before)) and time.monotonic() < until:
        time.sleep(.1)
    value = clean(settings.get(KEY))
    if value != 100 and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = str(value / 100)


def fits(value, now, wide, high):
    """Поместится ли окно программы. wide и high — свободное место экрана в нынешнем масштабе."""
    k = value / now
    return value <= now and value <= 100 or LEAST[0] * k <= wide and LEAST[1] * k <= high


def command():
    return [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(sys.argv[0])]


def relaunch():
    """Новая копия ждёт, пока эта закроется, и открывается в новом размере."""
    env = {k: v for k, v in os.environ.items() if k != "QT_SCALE_FACTOR"}
    env[AFTER] = str(os.getpid())
    if getattr(sys, "frozen", False):
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"      # свежая копия, а не дочерняя: распакует себя сама
    subprocess.Popen(command(), env=env, close_fds=True, creationflags=0x00000008 if os.name == "nt" else 0, start_new_session=os.name != "nt")
