"""Поиск навыков (SKILL.md) на GitHub: список с рейтингом и лицензией, скачивание одного файла.
Навык — обычный текст-инструкция для модели; код из репозитория не скачивается и не запускается."""
import json
import urllib.parse
import urllib.request

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
LIMIT = 200_000
ALLOWED = False   # включает глобус в LOVI AI: без него в сеть не ходим
OFF = "Интернет выключен: включи глобус рядом с микрофоном"


def get(url, limit=LIMIT * 5):
    if not ALLOWED:
        raise OSError(OFF)
    request = urllib.request.Request(url, headers={"User-Agent": "LOVI-Studio",
                                                   "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(request, timeout=15) as answer:
        return answer.read(limit)


def search(query):
    """Популярные репозитории с навыками: [{full, stars, about, license, branch, url}]."""
    words = query.strip() or "skills"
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
