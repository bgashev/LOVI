"""LOVI STUDIO ID: кому показывать вход и сколько можно отложить его без сети."""
import os
import sys
import time

GRACE = 7 * 24 * 3600  # отсрочка тем, кто обновился и сидит без сети
CODE = 6               # цифр в коде из письма (Email OTP Length в Supabase)
PASSWORD = 8           # знаков в пароле не меньше


def enforced() -> bool:
    """Вход обязателен в собранной программе; из исходников и в тестах — по желанию."""
    forced = os.environ.get("LOVI_ACCOUNT")
    if forced in ("0", "1"):
        return forced == "1"
    return bool(getattr(sys, "frozen", False)) and not os.environ.get("CI")


def grace_left(since, now=None) -> int:
    """Сколько дней отсрочки осталось; 0 — её нет. since: когда обновились, 0 у новичков."""
    if not since:
        return 0
    left = GRACE - max(0.0, (time.time() if now is None else now) - since)
    return int(-(-left // 86400)) if left > 0 else 0
