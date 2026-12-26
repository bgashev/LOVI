"""«Диктовка везде»: держишь клавишу, говоришь, текст печатается в любое поле."""


def Service(window):
    from .service import Service as made
    return made(window)
