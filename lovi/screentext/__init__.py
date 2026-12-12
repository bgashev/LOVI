"""«Текст с экрана»: обвёл кусок экрана, получил текст и содержимое QR-кода."""


def shared(host):
    from .service import shared as make
    return make(host)
