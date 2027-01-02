"""Проекты Cut на диске: сохраняются сами после каждой правки, последние стоят на стартовом экране."""
import json
import os
import time
import uuid

from ..store import data_dir
from .model import Project, write

EXT = ".lcut"
OLD = ".lovivideo"                          # так назывались проекты до .lcut; открываются по-прежнему
BOTH = (EXT, OLD)
KEEP = 40


def folder():
    box = data_dir() / "cut"
    box.mkdir(parents=True, exist_ok=True)
    for path in box.glob("*" + OLD):                        # свои недавние переименовываем, чтобы не пропали из списка
        if not path.with_suffix(EXT).exists():
            try:
                path.rename(path.with_suffix(EXT))
            except OSError:
                pass                                        # занят: переименуем в другой раз
    return box


def cache():
    return str(folder() / "cache")


def fresh(fmt):
    """Новый пустой проект: {"id", "name", "project", "library"}."""
    return {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4], "name": "", "project": Project(fmt), "library": {}}


def pack(one):
    return json.dumps({"name": one["name"], "project": json.loads(one["project"].to_json()), "library": list(one["library"].values())}, ensure_ascii=False)


def unpack(text, ident=""):
    """ValueError, если файл испорчен."""
    try:
        data = json.loads(text)
        project = Project.from_json(json.dumps(data["project"]))
        library = {str(i["path"]): {"path": str(i["path"]), "kind": str(i["kind"]), "length": float(i.get("length") or 0), "width": int(i.get("width") or 0), "height": int(i.get("height") or 0),
                                    "sound": bool(i.get("sound")), "hdr": str(i.get("hdr") or ""), "title": str(i.get("title") or os.path.basename(str(i["path"])))}
                   for i in data.get("library") or [] if i.get("kind") in ("video", "image", "audio")}
        return {"id": ident or fresh(project.fmt)["id"], "name": str(data.get("name") or "")[:80], "project": project, "library": library}
    except (KeyError, TypeError, AttributeError, ValueError):
        raise ValueError("файл проекта повреждён") from None


def place(ident):
    return folder() / (ident + EXT)


def save(one, shot=None):
    if not one["project"].clips and not one["library"] and not place(one["id"]).exists():
        return                                              # пустые проекты не копим
    write(str(place(one["id"])), pack(one))
    if shot is not None and not shot.isNull():
        shot.save(str(folder() / (one["id"] + ".jpg")), "JPG", 90)


def load(ident):
    return unpack(place(ident).read_text(encoding="utf-8"), ident)


def recent(count=8):
    """[(номер, имя, когда правили, картинка, длина, формат)], свежие первыми."""
    out = []
    files = sorted(folder().glob("*" + EXT), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files[KEEP:]:
        drop(path.stem)
    for path in files[:count]:
        try:
            one = unpack(path.read_text(encoding="utf-8"), path.stem)
        except (OSError, ValueError):
            continue
        out.append((path.stem, one["name"] or title(one), path.stat().st_mtime, str(folder() / (path.stem + ".jpg")), one["project"].duration(), one["project"].fmt))
    return out


def title(one):
    """Имя, пока человек не дал своего: по первому клипу."""
    first = next((c for c in one["project"].on("main")), None)
    info = one["library"].get(first.path) if first else None
    return os.path.splitext(info["title"])[0][:40] if info else "Новый ролик"


def drop(ident):
    for path in (place(ident), folder() / (ident + ".jpg")):
        try:
            os.remove(path)
        except OSError:
            pass
