"""Скачивание большого файла несколькими соединениями сразу, с докачкой.

Один поток с Hugging Face часто идёт заметно медленнее канала: ограничение на соединение
обходится тем, что файл берётся кусками параллельно. Рядом с .part лежит карта готовых кусков,
поэтому «Пауза» и обрыв не теряют скачанное."""
import http.client
import json
import threading
import time
from collections import deque
from pathlib import Path

from ..toolwork import Cancelled, Failed

PIECE = 16 << 20       # размер куска
LINKS = 8              # соединений одновременно
TRIES = 5


def plan_path(part):
    return Path(str(part) + ".map")


def read_plan(part, size):
    try:
        plan = json.loads(plan_path(part).read_text(encoding="utf-8"))
        if plan["size"] == size and Path(part).is_file():
            return plan
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def new_plan(part, size):
    """Всё, что прошлый однопоточный заход успел записать подряд, остаётся готовым."""
    part = Path(part)
    have = part.stat().st_size if part.is_file() else 0
    if have > size or plan_path(part).exists():  # чужая карта: куски в файле с дырами
        part.unlink(missing_ok=True)
        have = 0
    return {"size": size, "base": have, "piece": PIECE, "done": []}


def span(plan, index):
    first = plan["base"] + index * plan["piece"]
    return first, min(plan["size"], first + plan["piece"])


def count(plan):
    left = plan["size"] - plan["base"]
    return -(-left // plan["piece"])


def ready(plan):
    return plan["base"] + sum(b - a for a, b in (span(plan, i) for i in plan["done"]))


def kept(part):
    """Сколько байт уже есть у недокачанного файла."""
    try:
        return ready(json.loads(plan_path(part).read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return Path(part).stat().st_size


def speed_text(bytes_per_second):
    return f"{bytes_per_second / 1e6:.1f} МБ/с".replace(".", ",")


def parallel(open_range, part, size, report, cancelled):
    """open_range(a, b) → ответ с байтами [a, b). report(готово_байт, скорость).

    False — сервер не отдаёт куски, качать надо одним потоком."""
    part = Path(part)
    plan = read_plan(part, size) or new_plan(part, size)
    queue = deque(i for i in range(count(plan)) if i not in set(plan["done"]))
    if not queue:
        return True
    part.parent.mkdir(parents=True, exist_ok=True)
    part.touch()
    lock, stop = threading.Lock(), threading.Event()
    state = {"got": ready(plan), "errors": [], "plain": False}

    def save():
        temp = Path(str(part) + ".map.tmp")
        temp.write_text(json.dumps(plan), encoding="utf-8")
        temp.replace(plan_path(part))

    def take(index, out):
        first, last = span(plan, index)
        at = first
        for attempt in range(TRIES):
            try:
                with open_range(at, last) as answer:
                    if answer.status != 206:
                        state["plain"] = True
                        stop.set()
                        return
                    out.seek(at)
                    while at < last and not stop.is_set():
                        chunk = answer.read(min(1 << 18, last - at))
                        if not chunk:
                            break
                        out.write(chunk)
                        at += len(chunk)
                        with lock:
                            state["got"] += len(chunk)
                if stop.is_set():
                    return
                if at >= last:
                    out.flush()
                    with lock:
                        plan["done"].append(index)
                        save()
                    return
            except (OSError, ValueError, http.client.HTTPException) as error:
                if attempt == TRIES - 1:
                    raise error
                stop.wait(1 + attempt)
        raise OSError("кусок не докачался")

    def worker():
        try:
            with open(part, "r+b") as out:
                while not stop.is_set():
                    with lock:
                        if not queue:
                            return
                        index = queue.popleft()
                    take(index, out)
        except Exception as error:  # поток не должен умирать молча
            state["errors"].append(error)
            stop.set()

    save()
    workers = [threading.Thread(target=worker, daemon=True)
               for _ in range(min(LINKS, len(queue)))]
    for thread in workers:
        thread.start()
    marks = deque([(time.monotonic(), state["got"])])
    try:
        while any(t.is_alive() for t in workers):
            if cancelled():
                raise Cancelled()
            time.sleep(.15)
            now, got = time.monotonic(), state["got"]
            marks.append((now, got))
            while len(marks) > 2 and now - marks[0][0] > 4:
                marks.popleft()
            report(min(got, size), (got - marks[0][1]) / max(.2, now - marks[0][0]))
    finally:
        stop.set()
        for thread in workers:
            thread.join(10)
    if state["plain"]:
        plan_path(part).unlink(missing_ok=True)
        part.unlink(missing_ok=True)
        return False
    if state["errors"]:
        raise Failed("связь оборвалась. Нажми «Продолжить»: докачаю с этого места") \
            from state["errors"][0]
    report(size, 0)
    return True
