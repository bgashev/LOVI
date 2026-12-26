"""Вход на этом компьютере: что помним между запусками. Пароль не хранится нигде.

Ключ входа на Windows шифруется средствами самой системы (DPAPI), на Mac и Linux
лежит в файле, который читает только владелец.
"""
import base64
import json
import os
import threading
import time

from .. import store
from . import api

FILE, PICTURE = "account.json", "avatar.jpg"
_lock = threading.RLock()
_access = ("", 0.0)  # живёт только в памяти


def _dpapi(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    work = ctypes.windll.crypt32.CryptProtectData if protect else \
        ctypes.windll.crypt32.CryptUnprotectData
    if not work(ctypes.byref(source), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("DPAPI")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        ctypes.windll.kernel32.LocalFree(out.data)


def _hide(text: str) -> str:
    if os.name == "nt":
        return "dpapi:" + base64.b64encode(_dpapi(text.encode(), True)).decode()
    return "plain:" + text


def _show(text: str) -> str:
    kind, _, value = str(text).partition(":")
    try:
        if kind == "dpapi" and os.name == "nt":
            return _dpapi(base64.b64decode(value), False).decode()
        return value if kind == "plain" else ""
    except (OSError, ValueError):
        return ""


def _load() -> dict:
    return store._read(FILE, {})


def _save(state: dict):
    target = store.data_dir() / FILE
    tmp = target.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    handle = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as file:
        json.dump(state, file, ensure_ascii=False)
    tmp.replace(target)


def signed_in() -> bool:
    state = _load()
    return bool(state.get("id") and _show(state.get("refresh", "")))


def who() -> dict:
    """{id, name, email, avatar}; пустой словарь, если не вошли."""
    if not signed_in():
        return {}
    state = _load()
    return {key: state.get(key) for key in ("id", "name", "email", "avatar")}


def picture_path():
    return store.data_dir() / PICTURE


def _forget_picture():
    picture_path().unlink(missing_ok=True)


def remember_user(user: dict):
    """Обновляет имя, почту и метку аватарки по ответу сервера."""
    with _lock:
        state = _load()
        if state.get("id") != user.get("id"):
            return
        meta = user.get("user_metadata") or {}
        state.update(email=str(user.get("email") or state.get("email") or ""),
                     name=str(meta.get("name") or "")[:60],
                     avatar=int(meta.get("avatar") or 0))
        _save(state)


def keep(answer: dict):
    """Запоминает ответ сервера на вход."""
    global _access
    user = answer["user"]
    with _lock:
        old = _load()
        if old.get("id") != user["id"]:
            _forget_picture()
            old = {}
        _save({**old, "id": user["id"], "refresh": _hide(answer["refresh_token"])})
        _access = (answer["access_token"], time.time() + float(answer.get("expires_in") or 3600))
        remember_user(user)


def clear():
    global _access
    with _lock:
        _access = ("", 0.0)
        (store.data_dir() / FILE).unlink(missing_ok=True)
        _forget_picture()


def token() -> str:
    """Действующий ключ доступа. Failure("signed_out"), если вход больше не действует."""
    global _access
    with _lock:
        if _access[0] and _access[1] - time.time() > 60:
            return _access[0]
        secret = _show(_load().get("refresh", ""))
        if not secret:
            raise api.Failure("signed_out")
        try:
            answer = api.refresh(secret)
        except api.Failure as error:
            if error.code in api.DEAD:
                clear()
                raise api.Failure("signed_out") from error
            raise
        keep(answer)
        return _access[0]


def sync() -> dict:
    """Спрашивает сервер, кто мы, и подтягивает аватарку. Из фонового потока."""
    with _lock:
        had = _load().get("avatar_have", 0)
    try:
        user = api.user(token())
    except api.Failure as error:
        if error.code in api.DEAD:
            clear()
            raise api.Failure("signed_out") from error
        raise
    remember_user(user)
    state = _load()
    stamp = state.get("avatar") or 0
    if not stamp:
        _forget_picture()
    elif stamp != had or not picture_path().exists():
        picture_path().write_bytes(api.get_avatar(token(), state["id"]))
    with _lock:
        state = _load()
        state["avatar_have"] = stamp
        _save(state)
    return who()


def set_name(name: str):
    remember_user(api.update(token(), data={"name": name}))


def set_avatar(jpeg: bytes):
    """Кладёт новую аватарку на сервер и у себя; None — удаляет."""
    uid = who().get("id")
    stamp = int(time.time()) if jpeg else 0
    if jpeg:
        api.put_avatar(token(), uid, jpeg)
        picture_path().write_bytes(jpeg)
    else:
        try:
            api.drop_avatar(token(), uid)
        except api.Failure as error:
            if error.status not in (400, 404):
                raise
        _forget_picture()
    remember_user(api.update(token(), data={"avatar": stamp}))
    with _lock:
        state = _load()
        state["avatar_have"] = stamp
        _save(state)


def sign_out():
    """Выходим даже без сети: свой ключ забываем в любом случае."""
    try:
        api.logout(token())
    except api.Failure:
        pass
    clear()


def delete(password: str):
    api.delete(token(), password)
    clear()
