"""Задача «сделать 3D-объект». Здесь же место, куда встанет настоящий движок (TripoSG и другие).

Пока движка нет, делается пробный объект по слову в просьбе, чтобы вся цепочка — плашка «Рой»,
сохранение, окно просмотра, экспорт — работала и проверялась. Движок подменяет одну функцию:
BUILD."""
import time
from pathlib import Path

from .. import store as appstore
from ..toolwork import Cancelled
from . import mesh3d

STAGES = ((.0, "Читаю описание"), (.18, "Рисую образец"), (.45, "Собираю объёмную форму"),
          (.8, "Уточняю поверхность"), (.95, "Сохраняю"))


def folder():
    path = appstore.data_dir() / "3d"
    path.mkdir(parents=True, exist_ok=True)
    return path


def stage_text(share):
    return [text for start, text in STAGES if share >= start][-1]


def demo_build(prompt, progress, cancelled):
    """Пробный объект: честно ждёт несколько секунд, чтобы плашка показала весь путь."""
    steps = 60
    for i in range(steps):
        if cancelled():
            raise Cancelled()
        progress(i / steps * .92, stage_text(i / steps * .92))
        time.sleep(.09)
    return mesh3d.sample(prompt)


BUILD = demo_build   # настоящий движок: функция (просьба, ход, отмена) → Mesh


def generate(prompt, progress, cancelled):
    mesh = BUILD(prompt, progress, cancelled)
    progress(.96, stage_text(.96))
    name = "".join(c for c in prompt[:24] if c.isalnum() or c in " -_").strip() or "объект"
    path = folder() / f"{name} {time.strftime('%H%M%S')}.glb"
    mesh3d.save(mesh, path)
    progress(1.0, "Готово")
    return str(path)
