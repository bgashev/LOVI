"""Запросы к серверу аккаунтов (Supabase Auth, хранилище аватарок). Только сеть, без окон."""
import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from .. import journal

URL = "https://nszndchtspjtlravojda.supabase.co"
KEY = "sb_publishable_vFF6GL8gdKPUewkIgUV8Zg_5EejLV1g"  # публичный ключ, секрета в нём нет
LIMIT = 1024 * 1024  # больше сервер нам прислать не должен

WORDS = {
    "offline": "Нет связи с сервером. Проверь интернет.",
    "invalid_credentials": "Почта или пароль не подходят.",
    "exists": "Такая почта уже есть. Открой «Вход».",
    "weak_password": "Слишком простой пароль: придумай подлиннее.",
    "same_password": "Это твой прежний пароль, нужен новый.",
    "otp_expired": "Код не подошёл или устарел.",
    "over_email_send_rate_limit": "Письма отправляются слишком часто. Подожди минуту.",
    "over_request_rate_limit": "Слишком много попыток. Подожди немного.",
    "email_address_invalid": "Это не похоже на настоящую почту.",
    "email_address_not_authorized": "Сервер пока не может писать на эту почту.",
    "signup_disabled": "Регистрация сейчас закрыта.",
    "signed_out": "Вход устарел. Войди ещё раз.",
}
ALIASES = {"user_already_exists": "exists", "email_exists": "exists",
           "otp_disabled": "otp_expired", "validation_failed": "email_address_invalid"}
DEAD = {"refresh_token_not_found", "refresh_token_already_used", "session_not_found",
        "session_expired", "user_not_found", "user_banned"}  # входа больше нет


class Failure(Exception):
    def __init__(self, code, status=0):
        code = ALIASES.get(code, code)
        super().__init__(WORDS.get(code) or f"Не получилось ({code or status}). Попробуй позже.")
        self.code, self.status = code, status


def _context():
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(certifi.where())
    except Exception:
        journal.note()
    return context


def _send(request):
    """(статус, тело). Отдельно, чтобы тесты подменяли сеть."""
    try:
        with urllib.request.urlopen(request, timeout=20, context=_context()) as answer:
            return answer.status, answer.read(LIMIT)
    except urllib.error.HTTPError as error:
        return error.code, error.read(LIMIT)
    except Exception as error:  # нет сети, обрыв, проблемы с сертификатом
        raise Failure("offline") from error


def call(method, path, body=None, token="", data=None, headers=None, raw=False):
    head = {"apikey": KEY, "User-Agent": "LOVI", **(headers or {})}
    if token:
        head["Authorization"] = "Bearer " + token
    if body is not None:
        data = json.dumps(body).encode()
        head["Content-Type"] = "application/json"
    status, blob = _send(urllib.request.Request(URL + path, data, head, method=method))
    if status < 300 and raw:
        return blob
    try:
        value = json.loads(blob or b"{}")
    except ValueError:
        value = {}
    if status >= 300:
        code = value.get("error_code") or value.get("error") or value.get("code")
        if status == 429 and not isinstance(code, str):
            code = "over_request_rate_limit"
        raise Failure(str(code or status), status)
    return value


def online() -> bool:
    try:
        call("GET", "/auth/v1/health")
    except Failure as error:
        return error.code != "offline"  # ответил хоть чем-то — сеть есть
    return True


def signup(name, email, password):
    """Заводит аккаунт; дальше ждём код из письма."""
    answer = call("POST", "/auth/v1/signup",
                  {"email": email, "password": password, "data": {"name": name}})
    if answer.get("access_token"):
        return answer  # подтверждение почты на сервере выключено
    user = answer.get("user") or answer
    if user.get("identities") == []:  # так сервер отвечает про занятую почту
        raise Failure("exists")
    return None


def verify(kind, email, code):
    """kind: signup, recovery, email_change. Вернёт вход или None (ждёт второй код)."""
    answer = call("POST", "/auth/v1/verify", {"type": kind, "email": email, "token": code})
    return answer if answer.get("access_token") else None


def resend(kind, email):
    call("POST", "/auth/v1/resend", {"type": kind, "email": email})


def login(email, password):
    return call("POST", "/auth/v1/token?grant_type=password",
                {"email": email, "password": password})


def refresh(token):
    return call("POST", "/auth/v1/token?grant_type=refresh_token", {"refresh_token": token})


def recover(email):
    call("POST", "/auth/v1/recover", {"email": email})


def user(token):
    return call("GET", "/auth/v1/user", token=token)


def update(token, **fields):
    return call("PUT", "/auth/v1/user", fields, token=token)


def logout(token):
    call("POST", "/auth/v1/logout?scope=local", {}, token=token)


def delete(token, password):
    call("POST", "/functions/v1/lovi-account", {"password": password}, token=token)


def _picture(uid):
    return f"/storage/v1/object/lovi-avatars/{urllib.parse.quote(uid, safe='')}/avatar.jpg"


def put_avatar(token, uid, jpeg: bytes):
    call("POST", _picture(uid), token=token, data=jpeg,
         headers={"Content-Type": "image/jpeg", "x-upsert": "true"})


def get_avatar(token, uid) -> bytes:
    path = _picture(uid).replace("/object/", "/object/authenticated/")
    return call("GET", path, token=token, raw=True)


def drop_avatar(token, uid):
    call("DELETE", _picture(uid), token=token)
