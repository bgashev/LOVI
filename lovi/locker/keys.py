"""Ключи сейфа: пара X25519. Открытый лежит как есть, закрытый — под PIN и под кодом восстановления.

PIN короткий, поэтому запись под PIN ещё и привязана к учётной записи компьютера (DPAPI в Windows,
связка ключей на Mac): унесённый файл ключей перебором не открыть. Код восстановления — 120 случайных бит,
он открывает всё на любом компьютере."""
import hashlib
import json
import os
import secrets
import subprocess
import sys
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from .. import store as app_store
from .vault import Refused, b64, public_bytes, unb64

LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # без 0, O, 1, I: код переписывают на бумагу
PIN_LENGTH = (4, 8)             # как у замка LOVI: клавиши общие
FREE_TRIES, FIRST_WAIT, LONG_WAIT = 5, 30, 900


class Wait(Refused):
    def __init__(self, seconds):
        super().__init__(f"Слишком много попыток: подожди {seconds} с")
        self.seconds = seconds


def good_pin(pin):
    return pin.isascii() and pin.isdigit() and PIN_LENGTH[0] <= len(pin) <= PIN_LENGTH[1]


def new_code():
    return "-".join("".join(secrets.choice(LETTERS) for _ in range(4)) for _ in range(6))


def clean_code(code):
    return "".join(c for c in code.upper() if c.isalnum())


def _seal(key, data):
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, b"lovi-locker-key")


def _open(key, blob):
    return AESGCM(key).decrypt(blob[:12], blob[12:], b"lovi-locker-key")


def _pin_key(pin, salt):
    return Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(pin.encode())


def _code_key(code, salt):
    return HKDF(hashes.SHA256(), 32, salt, b"lovi-locker-code").derive(clean_code(code).encode())


def _raw(private):
    return private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())


# --- привязка к компьютеру ----------------------------------------------------------
def _dpapi(data, seal):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    buffer = ctypes.create_string_buffer(data, len(data))
    given, made = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), Blob()
    call = crypt.CryptProtectData if seal else crypt.CryptUnprotectData
    if not call(ctypes.byref(given), None, None, None, None, 1, ctypes.byref(made)):
        raise Refused("Windows не отдала ключ этого компьютера: открой кодом восстановления")
    try:
        return ctypes.string_at(made.data, made.size)
    finally:
        ctypes.WinDLL("kernel32").LocalFree(made.data)


SERVICE = "kz.voob.lovi.locker"


def _keychain(*words):
    """Ответ security или None: без открытой связки ключей она может молчать."""
    try:
        done = subprocess.run(["security", *words], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _file_secret(make):
    path = os.path.join(app_store.data_dir(), "locker", "machine")
    try:
        with open(path, "rb") as src:
            return src.read()
    except FileNotFoundError:
        if not make:
            raise Refused("Ключ этого компьютера пропал: открой кодом восстановления") from None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fresh = os.urandom(32)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(fresh)
    return fresh


def _mac_seal(data):
    ask = ("find-generic-password", "-a", "lovi", "-s", SERVICE, "-w")
    found = _keychain(*ask)
    if not found:
        _keychain("add-generic-password", "-a", "lovi", "-s", SERVICE, "-w", os.urandom(32).hex())
        found = _keychain(*ask)
    if found:
        return b"K" + _seal(bytes.fromhex(found), data)
    return b"F" + _seal(_file_secret(True), data)


def _mac_open(data):
    if data[:1] == b"K":
        found = _keychain("find-generic-password", "-a", "lovi", "-s", SERVICE, "-w")
        if not found:
            raise Refused("Связка ключей не отдала ключ Locker: открой кодом восстановления")
        secret = bytes.fromhex(found)
    else:
        secret = _file_secret(False)
    try:
        return _open(secret, data[1:])
    except InvalidTag:
        raise Refused("Ключ этого компьютера не подошёл: открой кодом восстановления") from None


def protect(data):
    """Зашифровать так, чтобы открылось только под этой учётной записью этого компьютера."""
    if sys.platform == "win32":
        return _dpapi(data, True)
    if sys.platform == "darwin":
        return _mac_seal(data)
    return data


def unprotect(data):
    if sys.platform == "win32":
        return _dpapi(data, False)
    if sys.platform == "darwin":
        return _mac_open(data)
    return data


# --- файл ключей --------------------------------------------------------------------
class Keys:
    def __init__(self, folder):
        self.path = os.path.join(folder, "keys.json")

    def read(self):
        try:
            return read_json(self.path)
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            raise Refused("Файл ключей Locker повреждён: запертое открывается кодом восстановления") from None

    def write(self, data):
        write_json(self.path, data)

    @property
    def ready(self):
        return os.path.exists(self.path)

    def create(self, pin):
        """Новый сейф. Возвращает (код восстановления, закрытый ключ)."""
        code, private, data = self.make(pin)
        self.write(data)
        return code, private

    def make(self, pin):
        """Ключи для нового сейфа, ещё не записанные: сначала человек должен увидеть и сохранить код."""
        if self.ready:
            raise Refused("Сейф уже создан")
        if not good_pin(pin):
            raise Refused("PIN — от 4 до 8 цифр")
        private, code, salt = X25519PrivateKey.generate(), new_code(), os.urandom(16)
        data = {"v": 1, "pub": b64(public_bytes(private)),
                "code": {"salt": b64(salt), "blob": b64(_seal(_code_key(code, salt), _raw(private)))}}
        self._put_pin(data, private, pin)
        # отпечаток кода для службы замка на программы (PBKDF2, как в LockerGuard.cs)
        salt = os.urandom(16)
        data["guard_code"] = {"salt": b64(salt), "hash": b64(hashlib.pbkdf2_hmac(
            "sha256", clean_code(code).encode(), salt, 210000, 32))}
        return code, private, data

    def _put_pin(self, data, private, pin):
        salt = os.urandom(16)
        data["pin"] = {"salt": b64(salt), "len": len(pin), "blob": b64(protect(_seal(_pin_key(pin, salt), _raw(private))))}
        data.pop("fails", None)
        data.pop("until", None)

    def guard_code(self):
        return (self.read() or {}).get("guard_code") or {}

    def public(self):
        return unb64(self._need()["pub"])

    def code_blob(self):
        return self._need()["code"]

    def pin_length(self):
        return self._need()["pin"].get("len", 4)

    def _need(self):
        data = self.read()
        if not data:
            raise Refused("Сначала придумай PIN")
        return data

    def open_pin(self, pin):
        data = self._need()
        left = int(data.get("until", 0) - time.time()) + 1
        if data.get("until", 0) > time.time():
            raise Wait(left)
        inner = unprotect(unb64(data["pin"]["blob"]))
        try:
            private = X25519PrivateKey.from_private_bytes(_open(_pin_key(pin, unb64(data["pin"]["salt"])), inner))
        except InvalidTag:
            data["fails"] = data.get("fails", 0) + 1
            extra = data["fails"] - FREE_TRIES
            if extra >= 0:
                data["until"] = time.time() + min(FIRST_WAIT * 2 ** extra, LONG_WAIT)
            self.write(data)
            raise Refused("Неверный PIN") from None
        if data.pop("fails", None) or data.pop("until", None):
            self.write(data)
        return private

    def reset_pin(self, code, pin):
        """Забыл PIN: код восстановления ставит новый."""
        data = self._need()
        private = open_code(data["code"], code)
        if not good_pin(pin):
            raise Refused("PIN — от 4 до 8 цифр")
        self._put_pin(data, private, pin)
        self.write(data)
        return private

    def change_pin(self, old, new):
        private = self.open_pin(old)
        if not good_pin(new):
            raise Refused("PIN — от 4 до 8 цифр")
        data = self._need()
        self._put_pin(data, private, new)
        self.write(data)
        return private

    # лицо — удобство: ключ под защитой учётной записи, отдаётся после проверки камерой
    @property
    def face(self):
        return bool((self.read() or {}).get("face"))

    def set_face(self, private, token=None):
        """token — пропуск для службы замка на программы: она лицо не видит, ей нужен свой секрет."""
        data = self._need()
        data["face"] = b64(protect(_raw(private))) if private else None
        data["token"] = b64(protect(token.encode())) if private and token else None
        self.write(data)

    def face_token(self):
        blob = (self.read() or {}).get("token")
        return unprotect(unb64(blob)).decode() if blob else None

    def open_face(self):
        """Звать только после того, как камера узнала хозяина."""
        blob = self._need().get("face")
        if not blob:
            raise Refused("Вход по лицу выключен")
        return X25519PrivateKey.from_private_bytes(unprotect(unb64(blob)))


def open_code(blob, code):
    """Закрытый ключ из записи под кодом восстановления (из файла ключей или из самого запертого файла)."""
    try:
        return X25519PrivateKey.from_private_bytes(
            _open(_code_key(code, unb64(blob["salt"])), unb64(blob["blob"])))
    except (InvalidTag, KeyError, ValueError, TypeError):
        raise Refused("Код восстановления не подошёл") from None


def read_json(path):
    """Прочитать. Windows не даёт открыть файл в тот миг, когда его заменяют: тогда чуть подождать."""
    for attempt in range(40):
        try:
            with open(path, encoding="utf-8") as src:
                return json.load(src)
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(.05)


def write_json(path, data):
    """Записать целиком или никак: сбой питания не оставит половину файла."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temp = path + ".tmp"
    with open(temp, "w", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=1)
        out.flush()
        os.fsync(out.fileno())
    for attempt in range(40):
        try:
            os.replace(temp, path)
            return
        except PermissionError:         # Windows: файл миг читает другой процесс
            if attempt == 39:
                raise
            time.sleep(.05)
