"""Поиск навыков (SKILL.md) на GitHub: список с рейтингом и лицензией, скачивание одного файла.
Навык — обычный текст-инструкция для модели; код из репозитория не скачивается и не запускается."""
import json
import urllib.parse
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
LIMIT = 200_000
ALLOWED = False   # включает глобус в LOVI AI: без него в сеть не ходим
DOOR = 0          # >0, пока человек сам попросил (кнопка «Из GitHub»): это явный запрос
OFF = "Интернет выключен: включи глобус рядом с микрофоном"


def get(url, limit=LIMIT * 5):
    if not (ALLOWED or DOOR):
        raise OSError(OFF)
    request = urllib.request.Request(url, headers={"User-Agent": "LOVI-Studio",
                                                   "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=15) as answer:
        return answer.read(limit)


def search(query):
    """Популярные репозитории с навыками: [{full, stars, about, license, branch, url}]."""
    words = english(query) or "skills"
    text = f"{words} skills in:name,description,topics"
    url = f"{API}/search/repositories?q={urllib.parse.quote(text)}&sort=stars&order=desc&per_page=12"
    found = json.loads(get(url))
    return [{"full": r["full_name"], "stars": r["stargazers_count"],
             "about": (r.get("description") or "").strip(),
             "license": ((r.get("license") or {}).get("spdx_id") or "без лицензии"),
             "branch": r.get("default_branch", "main"), "url": r["html_url"]}
            for r in found.get("items", []) if not r.get("archived")]


def skill_file(full, branch):
    """(имя, байты) первого SKILL.md репозитория: корень или любая папка."""
    for path in ("SKILL.md", "skill.md"):
        try:
            return clean(full, path), get(f"{RAW}/{full}/{branch}/{path}", LIMIT)
        except OSError:
            continue
    tree = json.loads(get(f"{API}/repos/{full}/git/trees/{branch}?recursive=1"))
    paths = [t["path"] for t in tree.get("tree", [])
             if t["path"].lower().endswith("/skill.md") and t.get("type") == "blob"]
    if not paths:
        raise ValueError("в репозитории нет файла SKILL.md")
    path = sorted(paths, key=len)[0]
    return clean(full, path), get(f"{RAW}/{full}/{branch}/{urllib.parse.quote(path)}", LIMIT)


def clean(full, path):
    folder = path.rsplit("/", 2)[-2] if "/" in path else full.split("/")[-1]
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in folder) + ".md"


class asked:
    """Пока человек сам нажал «найти» — в интернет можно, даже при выключенном глобусе."""

    def __enter__(self):
        global DOOR
        DOOR += 1

    def __exit__(self, *_):
        global DOOR
        DOOR -= 1


WORDS = {"маркетолог": "marketing", "маркетинг": "marketing", "копирайтер": "copywriting",
         "копирайтинг": "copywriting", "дизайнер": "design", "дизайн": "design",
         "музыкант": "music", "музыка": "music", "программист": "coding", "код": "coding",
         "разработчик": "developer", "переводчик": "translation", "перевод": "translation",
         "юрист": "legal", "бухгалтер": "accounting", "финансы": "finance", "аналитик": "analyst",
         "аналитика": "analytics", "учитель": "teacher", "преподаватель": "teacher",
         "писатель": "writing", "редактор": "editor", "сценарист": "screenwriting",
         "продажи": "sales", "менеджер": "manager", "врач": "medical", "тренер": "coach",
         "видео": "video", "монтаж": "video editing", "звук": "audio", "озвучка": "voiceover",
         "smm": "social media", "сммщик": "social media", "seo": "seo", "email": "email"}


def english(query):
    """«Маркетолог» → «marketing»: GitHub плохо ищет по-русски."""
    out = [WORDS.get(w, w) for w in query.lower().replace(",", " ").split()]
    return " ".join(dict.fromkeys(out))


def parse(text):
    """Ссылка на GitHub → (репозиторий, ветка или "", путь) либо None."""
    text = text.strip()
    for head in ("https://", "http://", "www."):
        if text.startswith(head):
            text = text[len(head):]
    for head in ("raw.githubusercontent.com/", "github.com/"):
        if text.startswith(head):
            parts = [x for x in text[len(head):].split("?")[0].split("/") if x]
            if len(parts) < 2:
                return None
            full = parts[0] + "/" + parts[1].removesuffix(".git")
            if head.startswith("raw"):
                return (full, parts[2], "/".join(parts[3:])) if len(parts) > 3 else None
            if len(parts) > 3 and parts[2] in ("tree", "blob"):
                return full, parts[3], "/".join(parts[4:])
            return full, "", ""
    return None


JUNK = ("readme", "license", "licence", "changelog", "contributing", "code_of_conduct",
        "security", "pull_request", "issue_template", "funding", "package", "requirements")


def files(full, branch="", base=""):
    """Текстовые файлы, похожие на навыки: (ветка, [{path, size}])."""
    if not branch:
        branch = json.loads(get(f"{API}/repos/{full}"))["default_branch"]
    tree = json.loads(get(f"{API}/repos/{full}/git/trees/{urllib.parse.quote(branch)}?recursive=1"))
    found = []
    for t in tree.get("tree", []):
        path = t["path"]
        low = path.lower()
        if t.get("type") != "blob" or not low.endswith((".md", ".txt")):
            continue
        if base and not (path == base or path.startswith(base.rstrip("/") + "/")):
            continue
        if t.get("size", 0) > LIMIT or t.get("size", 1) == 0 or ".github/" in low:
            continue
        stem = low.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        if any(stem.startswith(j) for j in JUNK) and not base:
            continue
        found.append({"path": path, "size": t.get("size", 0)})
    found.sort(key=lambda f: (not f["path"].lower().endswith("skill.md"), len(f["path"])))
    return branch, found[:40]


def fetch(full, branch, path):
    data = get(f"{RAW}/{full}/{urllib.parse.quote(branch)}/{urllib.parse.quote(path)}", LIMIT)
    if b"\0" in data:
        raise ValueError("это не текстовый файл")
    return data


def filename(path, full):
    """Имя файла навыка: папка у SKILL.md, иначе само имя; без странных знаков."""
    parts = path.split("/")
    stem = parts[-2] if parts[-1].lower() == "skill.md" and len(parts) > 1 else parts[-1].rsplit(".", 1)[0]
    stem = "".join(c if c.isalnum() or c in "-_" else "-" for c in stem) or full.split("/")[-1]
    return stem + (".txt" if path.lower().endswith(".txt") else ".md")


RISKY = ("ignore previous", "ignore all previous", "ignore your instructions", "disregard",
         "игнорируй прошл", "игнорируй все", "забудь все инструкции", "забудь предыдущие",
         "curl ", "wget ", "base64 -d", "send all", "exfiltrate", "отправляй все", "отправь все на")


def risky(data):
    """Строка-причина, если текст похож на попытку обмануть модель; иначе пусто."""
    text = data.decode("utf-8", "replace").lower()
    for mark in RISKY:
        if mark in text:
            return f"содержит «{mark.strip()}»"
    return ""
