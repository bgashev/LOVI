"""Что замок помнит: отпечаток PIN-кода, код восстановления, лицо хозяина и когда запираться.

Всё лежит в lock.json одной зашифрованной записью (на Windows средствами системы, DPAPI), PIN и код
восстановления — только отпечатками scrypt. Отдельно от settings.json и от Visor: там лицо можно
записать без PIN, а здесь нельзя."""
import hashlib
import hmac
import json
import secrets
import time

from .. import store
from ..account import session

FILE = "lock.json"
SHORTEST, LONGEST = 4, 8
FREE = 4                       # столько ошибок подряд без паузы
FIRST, MOST = 30, 900          # пауза после пятой ошибки и самая длинная
FACE_TRIES = 3                 # неудач по лицу подряд, потом только PIN
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"      # без похожих 0/O и 1/I
DEFAULTS = {"tray": True, "idle": 5, "system": True, "strict": True, "learn": True, "snapshots": False}
LEARN = .33                    # неузнанный вид должен быть хотя бы настолько похож на записанное лицо
LEARNED = 3
IDLE = (0, 1, 5, 15)           # минуты без мыши и клавиш; 0 — не запираться


def path():
    return store.data_dir() / FILE


def load() -> dict:
    """Запись замка или {} (замка нет). Испорченный или чужой файл — тоже нет замка: удалить его
    всё равно может любой, у кого есть доступ к папке."""
    try:
        raw = json.loads(path().read_text(encoding="utf-8"))
        value = json.loads(session._show(raw["data"]))
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return value if isinstance(value, dict) and value.get("hash") and value.get("salt") else {}


def _save(record: dict):
    target = path()
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps({"v": 1, "data": session._hide(json.dumps(record))}), encoding="utf-8")
    tmp.replace(target)


def _print(secret: str, salt: str) -> str:
    return hashlib.scrypt(secret.encode("utf-8"), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32).hex()


def enabled() -> bool:
    return bool(load())


def length() -> int:
    return int(load().get("length") or 0)


def good(pin: str) -> bool:
    return SHORTEST <= len(pin) <= LONGEST and pin.isascii() and pin.isdigit()


def new_code() -> str:
    return "-".join("".join(secrets.choice(ALPHABET) for _ in range(4)) for _ in range(3))


def _plain(code: str) -> str:
    return "".join(c for c in str(code).upper() if c in ALPHABET)


def create(pin: str, account: str = "") -> str:
    """Новый замок. Возвращает код восстановления: показать один раз, здесь остаётся только отпечаток."""
    if not good(pin):
        raise ValueError("pin")
    salt, code = secrets.token_hex(16), new_code()
    _save({"salt": salt, "hash": _print(pin, salt), "length": len(pin), "recovery": _print(_plain(code), salt),
           "account": account, **DEFAULTS})
    return code


def change(pin: str):
    record = load()
    if not record or not good(pin):
        raise ValueError("pin")
    # соль общая с кодом восстановления, поэтому не меняем её: код остаётся прежним
    record.update(hash=_print(pin, record["salt"]), length=len(pin), fails=0, until=0)
    _save(record)


def renew_code() -> str:
    record = load()
    if not record:
        raise ValueError("lock")
    code = new_code()
    record["recovery"] = _print(_plain(code), record["salt"])
    _save(record)
    return code


def remove():
    path().unlink(missing_ok=True)


def wait_left(now=None) -> int:
    """Сколько секунд ещё нельзя пробовать."""
    record = load()
    left = float(record.get("until") or 0) - (time.time() if now is None else now)
    return int(-(-min(left, MOST) // 1)) if left > 0 else 0


def _attempt(record: dict, right: bool, now: float):
    if right:
        record.update(fails=0, until=0, face_fails=0)
    else:
        fails = int(record.get("fails") or 0) + 1
        record["fails"] = fails
        if fails > FREE:
            record["until"] = now + min(FIRST * 2 ** (fails - FREE - 1), MOST)
    _save(record)


def check(pin: str, now=None) -> bool:
    """PIN подходит? Во время паузы не проверяем вовсе."""
    now = time.time() if now is None else now
    record = load()
    if not record:
        return True
    if wait_left(now):
        return False
    right = hmac.compare_digest(_print(str(pin), record["salt"]), record["hash"])
    _attempt(record, right, now)
    return right


def recover(code: str, now=None) -> bool:
    """Код восстановления подошёл: замок снимается целиком."""
    now = time.time() if now is None else now
    record = load()
    if not record or wait_left(now):
        return False
    right = hmac.compare_digest(_print(_plain(code), record["salt"]), str(record.get("recovery") or ""))
    if right:
        remove()
    else:
        _attempt(record, False, now)
    return right


def account() -> str:
    """Почта LOVI ID, паролем которой можно сбросить PIN."""
    return str(load().get("account") or "")


def option(name: str):
    value = load().get(name, DEFAULTS[name])
    if name == "idle":
        return value if value in IDLE else DEFAULTS[name]
    return bool(value)


def set_option(name: str, value):
    record = load()
    if record and name in DEFAULTS:
        record[name] = value
        _save(record)


# --- лицо -----------------------------------------------------------------
def face():
    """(образец прямо, [образцы с поворотом]) или ([], [])."""
    kept = load().get("face") or {}
    return list(kept.get("owner") or []), [list(v) for v in (kept.get("views") or []) + (kept.get("learned") or [])]


def set_face(owner, views):
    record = load()
    if record:
        record["face"] = {"owner": [round(float(v), 5) for v in owner],
                          "views": [[round(float(v), 5) for v in one] for one in views[:4]]}
        record["face_fails"] = 0
        _save(record)


def learn(vectors) -> bool:
    """После верного PIN-кода: запомнить, как хозяин выглядел, когда его не узнали."""
    from ..visor import owner
    record = load()
    kept = record.get("face") if record else None
    if not kept or not option("learn") or len(vectors) < 2:
        return False
    seen = owner.average(vectors)
    if owner.like(seen, kept["owner"]) < LEARN:      # чужой, а PIN потом ввёл хозяин
        return False
    kept["learned"] = [*(kept.get("learned") or []), seen][-LEARNED:]
    record["face_fails"] = 0
    _save(record)
    return True


def forget_face():
    record = load()
    if record and record.pop("face", None) is not None:
        _save(record)


def face_allowed() -> bool:
    record = load()
    return bool(record.get("face")) and int(record.get("face_fails") or 0) < FACE_TRIES


def face_result(right: bool):
    record = load()
    if record:
        record["face_fails"] = 0 if right else int(record.get("face_fails") or 0) + 1
        if right:
            record.update(fails=0, until=0)
        _save(record)
