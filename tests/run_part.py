"""Тесты для сборки: каждый файл в своём процессе, несколько сразу, часть K из N.

python tests/run_part.py 1 2 — первая половина. Упавший файл запускается ещё раз в тишине, один:
прошёл со второго раза — это случайность (занятая машина), сборка идёт дальше, но в отчёте он виден."""
import concurrent.futures
import glob
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIMIT = 420         # секунд на файл: дольше — завис
# самые долгие файлы, секунд: по ним части делятся поровну
LONG = {"test_notes_chat": 144, "test_compress": 50, "test_notes_screen": 40, "test_editor": 32, "test_docscan": 30,
        "test_convert": 15, "test_notation_signs": 14, "test_voice_piano": 14, "test_genfill": 14, "test_player_4k": 9,
        "test_scanner": 8, "test_photo_flow": 8, "test_soundlab": 20, "test_head_crowd": 30, "test_pindock": 25, "test_taskdock": 20, "test_notation": 7}
START = """import sys, unittest
sys.path[:0] = [{root!r}, {here!r}]
from PySide6.QtWidgets import QApplication
app = QApplication.instance() or QApplication([])
from lovi import typeface
typeface.load()     # без окна на экране у системы нет ни одного шрифта, а у программы свои есть всегда
# ran держим целиком: окна при разборе роняли Python уже после тестов
ran = unittest.main(module=None, argv=["x", "-v", {name!r}], exit=False)
sys.stdout.flush(); sys.stderr.flush()
# итог уже известен: выходим, как сама программа, — os._exit на Windows выгружает DLL и иногда падает после тестов
from lovi.selftest import _leave
_leave(0 if ran.result.wasSuccessful() else 1)
"""


def share(names, part, parts):
    """Файлы этой части: сначала раздаём долгие, каждый — туда, где пока меньше работы."""
    loads, mine = [0] * parts, []
    for name in sorted(names, key=lambda n: (-LONG.get(n, 3), n)):
        to = loads.index(min(loads))
        loads[to] += LONG.get(name, 3)
        if to == part - 1:
            mine.append(name)
    return mine


def run(name):
    began = time.monotonic()
    with open(os.path.join(HERE, name + ".py"), encoding="utf-8") as file:
        other = "import pytest" in file.read()
    code = f"import sys, pytest; sys.path[:0] = [{os.path.dirname(HERE)!r}, {HERE!r}]; sys.exit(pytest.main(['-q', 'tests/{name}.py']))" \
        if other else START.format(root=os.path.dirname(HERE), here=HERE, name=name)
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
    try:
        made = subprocess.run([sys.executable, "-X", "faulthandler", "-c", code], cwd=os.path.dirname(HERE), env=env, timeout=LIMIT,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        good, text = made.returncode == 0, made.stdout
    except subprocess.TimeoutExpired as late:
        good, text = False, (late.stdout or b"") + b"\n-- timeout --"
    return name, good, text.decode("utf-8", "replace"), time.monotonic() - began


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    part, parts = (int(a) for a in sys.argv[1:3]) if len(sys.argv) > 2 else (1, 1)
    names = [os.path.basename(p)[:-3] for p in glob.glob(os.path.join(HERE, "test_*.py"))]
    mine = share(names, part, parts)
    bad, slow = [], []
    with concurrent.futures.ThreadPoolExecutor(max(2, (os.cpu_count() or 2) - 1)) as pool:
        for got in concurrent.futures.as_completed([pool.submit(run, name) for name in mine]):
            name, good, text, spent = got.result()
            slow.append((spent, name))
            print(*(line[line.index('SNAP'):] for line in text.splitlines() if 'SNAP' in line), sep='\n')   # временно
            print(f"{'ok  ' if good else 'FAIL'} {name} {spent:.0f}s", flush=True)
            if not good:
                bad.append(name)
                print(text[-6000:], flush=True)
    broken = []
    for name in bad:
        _, good, text, spent = run(name)
        print(*(line[line.index('SNAP'):] for line in text.splitlines() if 'SNAP' in line), sep='\n')   # временно
        if good:
            print(f"::warning::{name}: прошёл только со второго раза")
        else:
            broken.append(name)
            print(text[-6000:])
            print(f"::error::{name}: упал дважды")
    print("Долгие:", ", ".join(f"{name} {spent:.0f}" for spent, name in sorted(slow, reverse=True)[:14]))
    print(f"Файлов {len(mine)}, упало {len(broken)}")
    sys.exit(bool(broken))


if __name__ == "__main__":
    main()
