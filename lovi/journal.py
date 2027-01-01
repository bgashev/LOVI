"""Журнал тихих ошибок.

Часть мест глотает ошибку нарочно: без этой мелочи программа работает дальше. Но если она ломается
всегда, об этом никто не узнает. Такие места зовут note(): каждая пишется в errors.log рядом
с настройками один раз за запуск, человеку ничего не показывается."""
import os
import sys
import time
import traceback

CAP = 300_000       # байт: разросшийся журнал начинается заново
_seen = set()


def note():
    """Звать из except. Сама не падает никогда."""
    try:
        kind, error, trace = sys.exc_info()
        if kind is None:
            return
        last = trace
        while last.tb_next is not None:
            last = last.tb_next
        here = (kind.__name__, trace.tb_frame.f_code.co_filename, trace.tb_lineno, last.tb_lineno)
        if here in _seen:
            return
        _seen.add(here)
        from . import store
        path = store.data_dir() / "errors.log"
        fresh = path.exists() and os.path.getsize(path) > CAP
        with open(path, "w" if fresh else "a", encoding="utf-8") as out:
            out.write(f"\n{time.strftime('%Y-%m-%d %H:%M:%S')}\n{''.join(traceback.format_exception(kind, error, trace))}")
    except Exception:       # журнал не должен ронять то, что сам записывает
        return
