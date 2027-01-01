"""Сквозное шифрование.

У каждой установки свой постоянный ключ X25519, имя собеседника в сети (id) — отпечаток этого ключа,
поэтому чужой под знакомым id не появится. Ключ переписки складывается из двух обменов: постоянных
ключей (это подтверждает, кто пишет) и разовых, живущих до закрытия программы (записанный трафик
потом не расшифровать). Значки сверки защищены от подбора: сначала инициатор показывает только
отпечаток своего случайного числа и раскрывает его уже после ответа.
"""
import hashlib
import json
import os
import secrets

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

RAW = serialization.Encoding.Raw
SHAPES, TINTS = 16, 4


def public(key):
    return key.public_key().public_bytes(RAW, serialization.PublicFormat.Raw)


def ident(pub):
    return hashlib.sha256(b"lovi-chat-id" + pub).hexdigest()[:16]


def load(path):
    """Постоянный ключ из файла; нет или испорчен — новый (для собеседников это новое устройство)."""
    try:
        with open(path, "rb") as source:
            raw = source.read()
        if len(raw) == 32:
            return X25519PrivateKey.from_private_bytes(raw)
    except OSError:
        pass
    key = X25519PrivateKey.generate()
    os.makedirs(os.path.dirname(str(path)), exist_ok=True)
    handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(handle, "wb") as out:
        out.write(key.private_bytes(RAW, serialization.PrivateFormat.Raw, serialization.NoEncryption()))
    return key


def session(static, once, peer_static, peer_once):
    """Общий ключ пары. Обе стороны получают одно и то же."""
    secret = static.exchange(X25519PublicKey.from_public_bytes(peer_static))
    secret += once.exchange(X25519PublicKey.from_public_bytes(peer_once))
    salt = b"".join(sorted((public(static) + public(once), peer_static + peer_once)))
    return HKDF(hashes.SHA256(), 32, salt, b"lovi-chat-1").derive(secret)


def seal(key, value, sender, receiver):
    nonce = secrets.token_bytes(12)
    body = json.dumps(value, ensure_ascii=False).encode()
    return nonce + ChaCha20Poly1305(key).encrypt(nonce, body, f"{sender}>{receiver}".encode())


def unseal(key, box, sender, receiver):
    """Словарь или ValueError: чужой ключ, подмена или мусор."""
    try:
        body = ChaCha20Poly1305(key).decrypt(box[:12], box[12:], f"{sender}>{receiver}".encode())
    except (InvalidTag, ValueError):
        raise ValueError("не расшифровалось")
    value = json.loads(body)
    if not isinstance(value, dict):
        raise ValueError("не то")
    return value


def chunk(key, number, data, fid, last=False):
    return ChaCha20Poly1305(key).encrypt(number.to_bytes(12, "big"), data, f"{fid}:{int(last)}".encode())


def unchunk(key, number, box, fid, last=False):
    try:
        return ChaCha20Poly1305(key).decrypt(number.to_bytes(12, "big"), box, f"{fid}:{int(last)}".encode())
    except InvalidTag:
        raise ValueError("файл повреждён")


def promise(nonce):
    return hashlib.sha256(b"lovi-sas-promise" + nonce).hexdigest()


def code(pub_a, pub_b, first, second):
    """Четыре значка: [(фигура, цвет)]. first — число инициатора, second — ответившего."""
    mix = hashlib.sha256(b"lovi-sas" + b"".join(sorted((pub_a, pub_b))) + first + second).digest()
    return [(mix[i] % SHAPES, (mix[i] // SHAPES) % TINTS) for i in range(4)]
