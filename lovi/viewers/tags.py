"""Название, исполнитель и обложка из файла. Без Qt."""
import base64
import os
from .. import journal

FOLDER_ART = ("cover.jpg", "cover.png", "folder.jpg", "folder.png", "front.jpg", "albumart.jpg")


def _first(value):
    if isinstance(value, (list, tuple)):
        value = value[0] if value else ""
    return str(value or "").strip()


def _cover(file):
    tags = file.tags
    pictures = getattr(file, "pictures", None)  # FLAC
    if pictures:
        return pictures[0].data
    if not tags:
        return None
    if hasattr(tags, "getall"):  # ID3: mp3, wav, aiff
        found = tags.getall("APIC")
        return found[0].data if found else None
    if "covr" in tags:  # m4a, mp4
        return bytes(tags["covr"][0])
    if "metadata_block_picture" in tags:  # ogg, opus
        from mutagen.flac import Picture
        return Picture(base64.b64decode(tags["metadata_block_picture"][0])).data
    return None


def read(path):
    """{"title", "artist", "length": секунды, "cover": байты или None}."""
    out = {"title": "", "artist": "", "length": 0.0, "cover": None}
    try:
        import mutagen
        file = mutagen.File(path)
        if file is not None:
            tags = file.tags or {}
            for key, names in (("title", ("TIT2", "\xa9nam", "title", "Title")),
                               ("artist", ("TPE1", "\xa9ART", "artist", "Author"))):
                for name in names:
                    try:
                        value = tags[name]
                    except (KeyError, ValueError):
                        continue
                    out[key] = _first(getattr(value, "text", value))
                    break
            out["length"] = float(getattr(file.info, "length", 0) or 0)
            out["cover"] = _cover(file)
    except Exception:  # битые теги не должны мешать слушать
        journal.note()
    if not out["cover"]:
        folder = os.path.dirname(os.path.abspath(path))
        try:
            names = {n.lower(): n for n in os.listdir(folder)}
            for name in FOLDER_ART:
                if name in names:
                    with open(os.path.join(folder, names[name]), "rb") as file:
                        out["cover"] = file.read(20_000_000)
                    break
        except OSError:
            pass
    return out
