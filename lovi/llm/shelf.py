"""Полка моделей: свежий список и вести с серверов, не обновляя саму программу. Без Qt.

Список лежит файлом models.json в репозитории программы:
  add     — новые текстовые модели (поля как в catalog.KEYS);
  moved   — {ключ: {"repo", "quant"}}: модель переехала;
  retired — {ключ: {"successor", "note"}}: больше не раздаём, вот замена.
Качать из него можно только с Hugging Face: чужих адресов список подставить не может.
Серверы спрашиваем сами: пропала модель или вышла новая сборка."""
import json
import re
import time
import urllib.error

from . import catalog, hear, media, store

URL = "https://raw.githubusercontent.com/bgashev/LOVI/main/models.json"
EVERY = 6 * 3600  # четыре раза в сутки
GONE, UPDATE = "gone", "update"
_KEY = re.compile(r"[a-z0-9][a-z0-9.\-]{1,39}")
_REPO = re.compile(r"[A-Za-z0-9_][\w.\-]{0,95}/[A-Za-z0-9_][\w.\-]{0,95}")
_QUANT = re.compile(r"[A-Za-z0-9_]{2,16}")


class Gone(Exception):
    """Сервер ответил, что такого больше нет."""


def clean(data):
    """Из присланного берём только то, что прошло проверку."""
    out = {"add": [], "moved": {}, "retired": {}}
    if not isinstance(data, dict):
        return out
    known = {row[0] for row in catalog.MODELS}
    known |= {m["key"] for items in media.KINDS.values() for m in items} | {hear.KEY}
    text = lambda value, size: str(value or "")[:size].replace("\n", " ")
    for item in data.get("add") if isinstance(data.get("add"), list) else []:
        try:
            key, repo, quant = item["key"], item["repo"], item["quant"]
            gb = float(item["gb"])
            if key in known or not (_KEY.fullmatch(key) and _REPO.fullmatch(repo)
                                    and _QUANT.fullmatch(quant) and 0 < gb < 500):
                continue
            out["add"].append({"key": key, "name": text(item["name"], 40), "repo": repo,
                               "quant": quant, "gb": gb, "license": text(item.get("license"), 30),
                               "tag": text(item.get("tag"), 30), "about": text(item.get("about"), 90),
                               "thinks": bool(item.get("thinks"))})
            known.add(key)
        except (KeyError, TypeError, ValueError):
            continue
    moved = data.get("moved") if isinstance(data.get("moved"), dict) else {}
    for key, item in moved.items():
        if isinstance(item, dict) and _REPO.fullmatch(str(item.get("repo", ""))) \
                and _QUANT.fullmatch(str(item.get("quant", ""))):
            out["moved"][key] = {"repo": item["repo"], "quant": item["quant"]}
    retired = data.get("retired") if isinstance(data.get("retired"), dict) else {}
    for key, item in retired.items():
        if isinstance(item, dict):
            out["retired"][key] = {"successor": text(item.get("successor"), 40),
                                   "note": text(item.get("note"), 120)}
    return out


def read(folder):
    """Что узнали в прошлый раз: {"checked", "list", "state"}."""
    try:
        data = json.loads((folder / "shelf.json").read_text(encoding="utf-8"))
        return {"checked": float(data["checked"]), "list": clean(data["list"]),
                "state": dict(data["state"])}
    except (OSError, ValueError, KeyError, TypeError):
        return {"checked": 0.0, "list": clean({}), "state": {}}


def write(folder, data):
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / "shelf.json.part"
    part.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    part.replace(folder / "shelf.json")


def due(folder, now=None):
    return (now or time.time()) - read(folder)["checked"] >= EVERY


def fetch_list():
    """Свежий список или None, если его не достать (тогда живём прежним)."""
    try:
        with store._open(URL, timeout=20) as answer:
            return clean(json.loads(answer.read(200_000)))
    except (OSError, ValueError):
        return None


def tree(repo):
    url = f"{store.HOST}/api/models/{repo}/tree/main?recursive=true"
    try:
        with store._open(url, timeout=30) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        if error.code in (401, 404, 410):  # удалён или закрыт
            raise Gone() from error
        raise


def alive(url):
    try:
        with store._open(url, timeout=30, end=64):
            return True
    except urllib.error.HTTPError as error:
        if error.code in (404, 410):
            return False
        raise


def installed(models, key):
    """{имя файла: (размер, sha256 или "")} у скачанной модели."""
    if not models.path(key):
        return {}
    meta = models._meta(key) or {}
    sums = meta.get("sha") or {}
    return {name: (size, sums.get(name, "")) for name, size in meta.get("files", [])}


def changed(have, fresh):
    """fresh: [(путь, размер, sha256)]. Сравниваем с тем, что лежит на диске."""
    for path, size, digest in fresh:
        name = path.rsplit("/", 1)[-1]
        old = have.get(name)
        if old is None or (size and old[0] != size) or (digest and old[1] and old[1] != digest):
            return True
    return False


def look(models, model, seen):
    """GONE, UPDATE или "". Ошибка связи летит наружу: тогда прежнюю метку не трогаем."""
    have = installed(models, model["key"])
    if "archive" in model:
        return "" if alive(model["archive"][0]) else GONE

    def listing(repo):
        if repo not in seen:
            seen[repo] = tree(repo)
        return seen[repo]

    def entry(item):
        lfs = item.get("lfs") or {}
        return item["path"], int(lfs.get("size") or item.get("size") or 0), lfs.get("oid", "")

    try:
        if "parts" in model:
            fresh = []
            for repo, path, _ in model["parts"]:
                found = next((i for i in listing(repo) if i.get("path") == path), None)
                if not found:
                    return GONE
                fresh.append(entry(found))
        else:
            fresh = store.pick(listing(model["repo"]), model["quant"])
            if not fresh:
                return GONE
    except Gone:
        return GONE
    return UPDATE if have and changed(have, fresh) else ""


def everything():
    found = catalog.models() + [m for items in media.KINDS.values() for m in items] + [hear.MODEL]
    return [m for m in found if "archive" in m or "parts" in m or "repo" in m]


def check(models, say=lambda share, caption="": None, cancelled=lambda: False):
    """Свежий список и обход серверов. Возвращает то, что записано на полку.

    reached=False — не достучались ни до кого: метки и время проверки остаются прежними."""
    before = read(models.folder)
    listed = fetch_list()
    catalog.overlay(listed if listed is not None else before["list"])
    state, seen, reached = dict(before["state"]), {}, listed is not None
    found = everything()
    for number, model in enumerate(found):
        if cancelled():
            break
        say(number / len(found), "Проверяю модели")
        try:
            mark = look(models, model, seen)
        except (OSError, ValueError, KeyError):
            continue
        reached = True
        state.pop(model["key"], None)
        if mark:
            state[model["key"]] = mark
    result = {"checked": time.time() if reached else before["checked"],
              "list": listed if listed is not None else before["list"], "state": state}
    write(models.folder, result)
    return dict(result, reached=reached)


def ago(stamp, now=None):
    if not stamp:
        return "ещё не проверяли"
    minutes = int(((now or time.time()) - stamp) // 60)
    if minutes < 2:
        return "проверено только что"
    if minutes < 60:
        return f"проверено {minutes} мин назад"
    if minutes < 48 * 60:
        return f"проверено {minutes // 60} ч назад"
    return f"проверено {minutes // 1440} дн назад"
