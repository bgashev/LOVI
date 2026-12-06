"""Задача «сделать 3D-объект». Здесь же место, куда встанет настоящий движок (TripoSG и другие).

Пока движка нет, делается пробный объект по слову в просьбе, чтобы вся цепочка — плашка «Рой»,
сохранение, окно просмотра, экспорт — работала и проверялась. Движок подменяет одну функцию:
BUILD."""
import time
from pathlib import Path

from .. import store as appstore
from ..toolwork import Cancelled
from ..toolwork import Failed
from . import mesh3d, triposg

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


def span(progress, low, high):
    """Часть общей полосы: внутренний ход 0…1 ложится на low…high."""
    return lambda share, caption: progress(low + (high - low) * share, caption)


def file_name(prompt):
    name = "".join(c for c in prompt[:24] if c.isalnum() or c in " -_").strip() or "объект"
    return folder() / f"{name} {time.strftime('%H%M%S')}.glb"


def generate(prompt, progress, cancelled, plan=None):
    """plan: {"real": True, "install": bool, "image": путь или None, "make_image": функция}.
    Без плана — пробный объект."""
    plan = plan or {}
    path = file_name(prompt)
    if plan.get("real"):
        low = 0.0
        if plan.get("install"):
            triposg.install(span(progress, 0.0, .5), cancelled)
            low = .5
        image = plan.get("image")
        if not image:
            progress(low, "Рисую образец")
            image = plan["make_image"](span(progress, low, low + .15), cancelled)
            low += .15
        triposg.from_image(image, path, span(progress, low, .97), cancelled)
        progress(1.0, "Готово")
        return str(path)
    mesh = BUILD(prompt, progress, cancelled)
    progress(.96, stage_text(.96))
    mesh3d.save(mesh, path)
    progress(1.0, "Готово")
    return str(path)
