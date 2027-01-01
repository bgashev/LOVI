"""Проверка вызовов модели по схеме действия: что можно — поправить молча, остальное переспросить один раз."""
from . import skills


def _schema(name):
    if name == "open_tool":
        return skills.OPEN.params
    skill = skills.SKILLS.get(name)
    return None if skill is None else skill.params


def _value(value, rule):
    """(значение, годится ли). Модель часто шлёт «10» вместо 10 и «jpg» вместо JPG."""
    kind, choices = rule.get("type"), rule.get("enum")
    if choices:
        found = next((c for c in choices if str(c).lower() == str(value).strip().lower()), None)
        return (value, False) if found is None else (found, True)
    if kind in ("number", "integer"):
        if isinstance(value, bool):
            return value, False
        try:
            number = float(str(value).replace(",", ".").strip())
        except ValueError:
            return value, False
        return (int(number) if kind == "integer" or number.is_integer() else number), True
    if kind == "boolean":
        word = str(value).strip().lower()
        return (word == "true", True) if word in ("true", "false") else (value, False)
    return value, True


def check(calls):
    """(поправленные вызовы, список проблем словами). Негодные настройки из вызова убраны."""
    good, problems = [], []
    for name, args in calls:
        rules = _schema(name)
        if rules is None:
            problems.append(f"действия «{name}» нет")
            continue
        clean = {}
        for key, value in args.items():
            rule = rules.get(key)
            if rule is None or value in (None, ""):
                continue
            made, ok = _value(value, rule)
            if ok:
                clean[key] = made
            else:
                allowed = ", ".join(map(str, rule.get("enum", ()))) or rule.get("type", "")
                problems.append(f"{name}.{key}: «{value}» не подходит, нужно: {allowed}")
        good.append((name, clean))
    return good, problems


def again(problems):
    return ("Служебное: вызов не принят — " + "; ".join(problems[:4])
            + ". Повтори вызов действия с верными настройками, без пояснений.")


def ask(server, history, calls, think, emit, cancelled, offer):
    """Один повтор при кривом вызове. Вернёт вызовы, которые можно выполнять."""
    good, problems = check(calls)
    if not problems or cancelled():
        return good
    try:
        server.chat(history + [{"role": "user", "content": again(problems)}], think, emit, cancelled, tools=offer)
    except Exception:      # noqa: BLE001 — повтор не обязателен: делаем то, что уже поняли
        return good
    retried, still = check(list(getattr(server, "calls", ())))
    return retried if retried and len(still) < len(problems) else good
