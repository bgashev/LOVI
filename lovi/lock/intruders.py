"""«Кто пытался войти»: снимок и причина, когда по лицу не пустило. Включается хозяином; без этого
никаких снимков. Лежит только на этом компьютере, зашифрованное, не больше KEEP штук."""
import base64
import json
import time

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QImage

from .. import store
from ..account import session

KEEP = 30


def folder():
    path = store.data_dir() / "intruders"
    path.mkdir(parents=True, exist_ok=True)
    return path


def add(image, reason: str, now=None):
    """image — кадр камеры или None (PIN подбирали без камеры)."""
    now = now or time.time()
    picture = ""
    if image is not None and not image.isNull():
        data = QByteArray()
        into = QBuffer(data)
        into.open(QIODevice.WriteOnly)
        image.scaledToWidth(min(image.width(), 320), Qt.SmoothTransformation).save(into, "JPG", 82)
        picture = base64.b64encode(bytes(data)).decode("ascii")
    try:
        record = json.dumps({"at": now, "reason": reason, "picture": picture})
        (folder() / f"{int(now * 1000)}.bin").write_text(session._hide(record), encoding="ascii")
        for old in sorted(folder().glob("*.bin"))[:-KEEP]:
            old.unlink(missing_ok=True)
    except OSError:
        pass


def entries() -> list:
    """Новые сверху: [(когда, причина, QImage или None)]."""
    out = []
    try:
        for path in sorted(folder().glob("*.bin"), reverse=True):
            try:
                record = json.loads(session._show(path.read_text(encoding="ascii")))
                image = QImage.fromData(base64.b64decode(record["picture"])) if record["picture"] else None
                out.append((float(record["at"]), str(record["reason"]), image))
            except (OSError, ValueError, KeyError, TypeError):
                continue
    except OSError:
        pass
    return out


def count() -> int:
    try:
        return len(list(folder().glob("*.bin")))
    except OSError:
        return 0


def clear():
    try:
        for path in folder().glob("*.bin"):
            path.unlink(missing_ok=True)
    except OSError:
        pass
