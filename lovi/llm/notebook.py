"""Что в программе идёт и что не получилось — для чата, и тетрадь промахов («не то»).

Всё остаётся на компьютере: ошибки живут в памяти до выхода, промахи — в файле рядом с настройками."""
import collections
import json
import re
import time

_errors = collections.deque(maxlen=5)          # (когда, что) — только за этот запуск
MISSES = "llm_misses.jsonl"
ASK = re.compile(r"ошибк|не получ|не вышло|не скача|не работает|не открыва|не запуск|сломал|упал|завис|"
                 r"что (сейчас )?(идет|делаешь|делается|качается|грузится)|задач|сколько (еще|ждать)|готово ли|долго еще")
NOT_THAT = re.compile(r"\s*(это |ты )?(не то|не так понял[аи]?|не понял[аи]?( меня)?|я не это (просил|имел в виду)\w*)[\s.!]*$")


def error(line):
    line = " ".join(str(line).split())[:200]
    if line and (not _errors or _errors[-1][1] != line):
        _errors.append((time.time(), line))


def running(host):
    """Названия и ход того, что идёт прямо сейчас."""
    try:
        from .. import taskdock
        jobs = [job for job, _ in taskdock.collect(host)]
    except Exception:      # noqa: BLE001 — без полного окна спрашивать не у кого
        return []
    return [f"{job.name}" + (f" ({job.info})" if isinstance(job.info, str) and job.info else "") for job in jobs][:6]


def failed(host):
    loads = [f"{task.title}: {task.detail}"[:200] for task in list(getattr(host, "tasks", ()))[-20:]
             if getattr(task, "status", "") == "error"]
    return (loads + [line for _, line in _errors])[-4:]


def context(host, question):
    if not ASK.search(question.lower().replace("ё", "е")):
        return ""
    now, bad = running(host), failed(host)
    return ("СЕЙЧАС В LOVI (это правда, другого не придумывай):\n"
            + ("Идёт: " + "; ".join(now) if now else "Сейчас ничего не идёт.") + "\n"
            + ("Не получилось: " + "; ".join(bad) if bad else "Ошибок за этот запуск не было."))


def miss(question, files, did):
    """Записать промах. Только расширения файлов: ни имён, ни путей."""
    from .. import store
    row = {"q": str(question)[:500], "files": sorted({str(f).rsplit(".", 1)[-1].lower()[:8] for f in files if "." in str(f)}),
           "did": list(did), "when": time.strftime("%Y-%m-%d %H:%M")}
    path = store.data_dir() / MISSES
    with open(path, "a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path
