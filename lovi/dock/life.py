"""Жизнь дока у края экрана: спрятан → появляется → показан или держится у мыши → прячется.

Здесь только решения, без окон и Windows, поэтому каждый переход проверяется тестом. Правило, на котором всё стоит:
где мышь док позвала, там она его и держит. Иначе он выезжает, видит, что мышь «не на нём», прячется и зовётся снова — дрожит на полпути."""

HIDDEN, COMING, SHOWN, HELD, LEAVING = "hidden", "coming", "shown", "held", "leaving"
WAIT = .12           # столько мышь стоит у края, прежде чем док выедет: пролетела мимо — не выскочит
GRACE = .35          # столько док ждёт, когда мышь ушла: соскользнула и вернулась — он на месте
GREET = 1.2          # столько виден док, который только что включили, даже если дальше ему положено прятаться


class Life:
    def __init__(self):
        self.called = False          # держится, потому что нужен мыши, а не сам по себе
        self.since = None            # с какой секунды мышь ждёт у края
        self.touched = -99.0         # когда мышь (или меню, перенос, миниатюры) держала док в последний раз
        self.wanted = True

    def greet(self, now):
        self.called, self.touched = True, now + GREET - GRACE

    def step(self, now, rest, banned=False, strip=False, hold=False, busy=False, allowed=True):
        """Быть ли доку на экране.

        rest — виден и без мыши; banned — впереди фильм или игра; strip — мышь в полоске у края, откуда зовут; hold — мышь на самом доке;
        busy — открыто меню, миниатюры, веер или что-то несут; allowed — можно ли сейчас звать и держать мышью."""
        if banned:
            self.called, self.since, self.touched, self.wanted = False, None, -99.0, False
            return False
        strip, hold = strip and allowed, hold and allowed
        self.since = (now if self.since is None else self.since) if strip else None
        if busy or hold or strip and (self.called or now - self.since >= WAIT):
            self.called, self.touched = True, max(self.touched, now)
        elif self.called and (now - self.touched >= GRACE or not allowed and self.touched <= now):
            self.called = False
        self.wanted = bool(rest or self.called)
        return self.wanted

    def phase(self, shown):
        """Этап: shown — насколько док выехал, 0…1."""
        if not self.wanted:
            return HIDDEN if shown <= 0 else LEAVING
        return COMING if shown < 1 else HELD if self.called else SHOWN


def zones(along, depth, *, start, end, length, size, tall, away, panel, rise, visible):
    """(полоска вызова, место удержания, мышь на видимой части). Всё в точках вдоль края и вглубь от него.

    start и end — края ряда; tall — высота дока; away — отступ от края вместе с панелью задач; visible — докуда док сейчас выехал."""
    if depth < -2:                                              # мышь на соседнем экране
        return False, False, False
    spread, near = max(120.0, length * .16), start - 40 < along < end + 40
    strip = start - spread < along < end + spread and (depth < 5 or bool(panel) and panel - 6 <= depth < panel + 16 + rise)
    return strip, near and depth < max(tall, size * 2) + 20 + away, near and depth < visible
