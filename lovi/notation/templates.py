"""Заготовки: с чего начать новую партитуру. (название, партии, что сразу настроить)"""
from .model import Score

READY = (
    ("Рояль", (), {}),
    ("Голос и рояль", ("voice",), {}),
    ("Скрипка и рояль", ("violin1",), {}),
    ("Квартет и рояль", ("violin1", "violin2", "viola", "cello"), {}),
    ("Струнный квартет", ("violin1", "violin2", "viola", "cello"), {"solo": 1}),
    ("Хор", ("soprano", "alto", "tenor", "bassvoice"), {"solo": 1}),
    ("Хор и рояль", ("soprano", "alto", "tenor", "bassvoice"), {}),
    ("Гитара с табами", ("guitar",), {"solo": 1, "tabs": 1}),
    ("Рок-группа", ("voice", "guitar", "bassguitar", "drums"), {"solo": 1, "tabs": 1}),
    ("Джазовое трио", ("bassguitar", "drums"), {}),
)


def make(name):
    _, parts, setup = next(x for x in READY if x[0] == name)
    out = Score(bars=16)
    out.parts, out.setup = [(k, 1) for k in parts], dict(setup)
    return out
